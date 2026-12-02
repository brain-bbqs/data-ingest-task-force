"""The lazy path: sessions found on the archive, converted one at a time."""

import json
import sys
import urllib.parse
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # dispatch/

from registry import Project  # noqa: E402
from remote import OutputRule, RemoteAsset  # noqa: E402
from sessions import SessionSpec  # noqa: E402
from state import IngestState  # noqa: E402
from tracking import TrackedImage, TrackingDataset  # noqa: E402

import dispatch  # noqa: E402

pytestmark = pytest.mark.ai_generated

DANDI_IMAGE = "ghcr.io/example/dandi-cli:test"
SPEC = SessionSpec(include=["raw/*"])


def asset(path: str, *, modified: str = "2026-01-01T00:00:00Z", size: int = 1) -> RemoteAsset:
    return RemoteAsset(path=path, size=size, modified=modified)


def fake_image(self, *, image: str, dry_run: bool) -> TrackedImage:
    name = image.rsplit("/", 1)[-1].split(":")[0]
    return TrackedImage(name=name, path=self.root / "envs" / f"{name}.sif", url=f"docker://{image}@sha256:abc")


def make_project(**overrides) -> Project:
    defaults = dict(
        lab="test-lab",
        incoming_dandiset_id="000001",
        standardized_dandiset_id="000002",
        script_path="labs/test-lab/code/convert.py",
        convert_command=[
            "python3",
            "{repo_root}/labs/test-lab/code/convert.py",
            "{incoming_dir}",
            "{standardized_dir}",
            "--results",
            "{results}",
        ],
        overwrite_flag="--overwrite",
    )
    defaults.update(overrides)
    return Project(**defaults)


def files_under(root: Path, /) -> list[str]:
    found = sorted(
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(root).parts)
    )
    return found


class Runner:
    """Stands in for every external command: downloads create the files their URLs name, a conversion
    writes one output per session it sees (or the results it is told to), and uploads are logged."""

    def __init__(self, tmp_path: Path):
        self.tmp_path = tmp_path
        self.events: list[tuple] = []
        self.results: dict[str, dict] = {}
        self.fail_uploads = 0

    def __call__(self, cmd, **kwargs):
        if "download" in cmd and "dandi" in cmd:
            root = Path(cmd[cmd.index("-o") + 1])
            for url in (token for token in cmd if token.startswith("dandi://")):
                parts = url.split("/", 4)
                if len(parts) < 5:
                    continue  # the dandiset.yaml fetch ahead of an upload
                dandiset_id, path = parts[3], parts[4]
                path = urllib.parse.unquote(path)
                target = root / dandiset_id / path
                target = target / "data.bin" if path.endswith("/") else target
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("x")
                self.events.append(("download", dandiset_id, path))
        elif cmd[:2] == ["datalad", "run"]:
            script_index = next(i for i, token in enumerate(cmd) if token.endswith("convert.py"))
            incoming, standardized = Path(cmd[script_index + 1]), Path(cmd[script_index + 2])
            results_path = Path(cmd[cmd.index("--results") + 1])
            seen = files_under(incoming)
            self.events.append(("convert", tuple(seen), "--overwrite" in cmd))
            sessions = sorted({Path(path).parts[1] for path in seen if path.startswith("raw/")})
            results = {"pending": {}, "failed": {}}
            for session in sessions:
                kind = self.results.get(session)
                if kind:
                    results[kind][session] = f"{kind} reason"
                else:
                    (standardized / f"sub-{session}.nwb").parent.mkdir(parents=True, exist_ok=True)
                    (standardized / f"sub-{session}.nwb").write_text("nwb")
            results_path.parent.mkdir(parents=True, exist_ok=True)
            results_path.write_text(json.dumps(results))
            if results["pending"] or results["failed"]:
                raise dispatch.subprocess.CalledProcessError(1, cmd)
        elif cmd[:2] == ["datalad", "containers-run"] and "upload" in cmd:
            standardized = Path(kwargs["env"]["APPTAINER_PWD"])
            self.events.append(("upload", tuple(files_under(standardized))))
            if self.fail_uploads:
                self.fail_uploads -= 1
                raise dispatch.subprocess.CalledProcessError(1, cmd)

    def kinds(self) -> list[str]:
        return [event[0] for event in self.events]


@pytest.fixture
def setup(tmp_path, monkeypatch, archive):
    monkeypatch.setattr(TrackingDataset, "image", fake_image)
    monkeypatch.setattr(dispatch, "free_bytes", lambda path: 10**15)
    repo_root = tmp_path / "repo"
    script = repo_root / "labs" / "test-lab" / "code" / "convert.py"
    script.parent.mkdir(parents=True)
    script.write_text("# v1\n")
    runner = Runner(tmp_path)
    monkeypatch.setattr(dispatch.subprocess, "run", runner)
    tracking = TrackingDataset(root=tmp_path / "tracking")
    archive["000001"] = [
        asset("raw/ses-old/a.bin", modified="2026-01-01T00:00:00Z"),
        asset("raw/ses-new/a.bin", modified="2026-03-01T00:00:00Z"),
    ]

    def run(*, project=None, spec=SPEC, skip_upload=False, dry_run=False, max_sessions=None):
        dispatch.process_project(
            project or make_project(),
            repo_root=repo_root,
            incoming_root=tmp_path / "incoming",
            standardized_root=tmp_path / "standardized",
            session_spec=spec,
            tracking=tracking,
            dandi_image=DANDI_IMAGE,
            skip_download=False,
            skip_upload=skip_upload,
            dry_run=dry_run,
            max_sessions=max_sessions,
        )

    return run, runner, tracking, tmp_path, archive


def test_sessions_are_converted_one_at_a_time_newest_first(setup):
    run, runner, tracking, tmp_path, _ = setup

    run()

    assert runner.events == [
        ("download", "000001", "raw/ses-new/"),
        ("convert", ("raw/ses-new/data.bin",), False),
        ("upload", ("sub-ses-new.nwb",)),
        ("download", "000001", "raw/ses-old/"),
        ("convert", ("raw/ses-old/data.bin",), False),
        ("upload", ("sub-ses-old.nwb",)),
    ]
    assert files_under(tmp_path / "incoming") == []
    assert files_under(tmp_path / "standardized") == []
    state = tracking.load_state("test-lab")
    assert set(state.converted_sessions) == {"ses-new", "ses-old"}
    assert all(entry["uploaded"] for entry in state.converted_sessions.values())
    assert state.upload_pending is False


def test_a_second_run_converts_nothing(setup):
    run, runner, _, _, _ = setup
    run()
    runner.events.clear()

    run()

    assert runner.events == []


def test_limit_converts_only_the_newest_sessions(setup):
    run, runner, tracking, _, _ = setup

    run(max_sessions=1)

    assert [event for event in runner.events if event[0] == "download"] == [("download", "000001", "raw/ses-new/")]
    assert set(tracking.load_state("test-lab").converted_sessions) == {"ses-new"}


def test_a_fresh_runner_skips_sessions_the_standardized_dandiset_already_publishes(setup):
    run, runner, tracking, _, archive = setup
    archive["000002"] = [asset("sub-old/sub-old_ses-old.nwb")]
    spec = SessionSpec(
        include=["raw/*"], outputs=[OutputRule(pattern=r"^ses-(?P<label>\w+)$", glob="sub-*/sub-*_ses-{label}.nwb")]
    )

    run(spec=spec)

    assert [event for event in runner.events if event[0] == "download"] == [("download", "000001", "raw/ses-new/")]
    entry = tracking.load_state("test-lab").converted_sessions["ses-old"]
    assert entry["uploaded"] is True
    assert entry["script_sha256"] == tracking.load_state("test-lab").script_sha256


def test_context_downloads_the_siblings_a_converter_reads(setup):
    run, runner, _, _, archive = setup
    archive["000001"] = [
        asset("raw/day1/rec1.rec/rec1.rec"),
        asset("raw/day1/Videos/cam1.avi"),
        asset("raw/day2/rec2.rec/rec2.rec", modified="2025-01-01T00:00:00Z"),
        asset("raw/day2/Videos/cam1.avi", modified="2025-01-01T00:00:00Z"),
    ]
    spec = SessionSpec(include=["raw/*/*.rec"], context=["../Videos"])

    run(spec=spec, max_sessions=1)

    downloads = [event[2] for event in runner.events if event[0] == "download"]
    assert downloads == ["raw/day1/Videos/", "raw/day1/rec1.rec/"]


def test_seed_fetches_merged_standardized_files_before_converting(setup):
    run, runner, _, _, archive = setup
    archive["000002"] = [asset("rawbids/participants.tsv"), asset("rawbids/sub-a/sub-a_ses-1.mp4")]
    spec = SessionSpec(include=["raw/*"], seed=["rawbids/participants.tsv"])

    run(spec=spec, max_sessions=1)

    assert runner.events[:2] == [
        ("download", "000001", "raw/ses-new/"),
        ("download", "000002", "rawbids/participants.tsv"),
    ]


def test_a_pending_session_is_retried_only_once_its_inputs_change(setup):
    run, runner, tracking, _, archive = setup
    runner.results["ses-new"] = "pending"

    run()

    state = tracking.load_state("test-lab")
    assert set(state.converted_sessions) == {"ses-old"}
    assert state.unconverted["ses-new"]["kind"] == "pending"

    runner.events.clear()
    run()
    assert runner.events == []  # inputs and code unchanged: not downloaded again

    archive["000001"].append(asset("raw/ses-new/merged.rec", modified="2026-04-01T00:00:00Z"))
    del runner.results["ses-new"]
    run()
    assert [event[2] for event in runner.events if event[0] == "download"] == ["raw/ses-new/"]
    assert "ses-new" not in tracking.load_state("test-lab").unconverted


def test_a_failed_session_fails_the_project_after_the_rest_convert(setup):
    run, runner, tracking, _, _ = setup
    runner.results["ses-new"] = "failed"

    with pytest.raises(dispatch.ConversionIncomplete, match="ses-new: failed reason"):
        run()
    assert set(tracking.load_state("test-lab").converted_sessions) == {"ses-old"}

    runner.events.clear()
    with pytest.raises(dispatch.ConversionIncomplete, match="ses-new"):
        run()  # still reported, without downloading it again
    assert runner.events == []


def test_an_unexplained_conversion_failure_stops_the_project(setup, monkeypatch):
    run, runner, tracking, tmp_path, _ = setup

    def broken(cmd, **kwargs):
        runner(cmd, **kwargs)
        if cmd[:2] == ["datalad", "run"]:
            raise dispatch.subprocess.CalledProcessError(2, cmd)

    monkeypatch.setattr(dispatch.subprocess, "run", broken)

    with pytest.raises(dispatch.subprocess.CalledProcessError):
        run()
    assert runner.kinds() == ["download", "convert"]
    assert files_under(tmp_path / "incoming") == []


def test_a_conversion_code_change_reconverts_each_session_with_overwrite(setup):
    run, runner, tracking, _, _ = setup
    run()
    state = tracking.load_state("test-lab")
    for entry in state.converted_sessions.values():
        entry["script_sha256"] = "old-code"
    tracking.save_state(state=state, project_key="test-lab", dry_run=False)
    runner.events.clear()

    run(max_sessions=1)

    converts = [event for event in runner.events if event[0] == "convert"]
    assert converts == [("convert", ("raw/ses-new/data.bin",), True)]
    hashes = {sid: entry["script_sha256"] for sid, entry in tracking.load_state("test-lab").converted_sessions.items()}
    assert hashes["ses-old"] == "old-code"  # left for the next run
    assert hashes["ses-new"] != "old-code"


def test_a_failed_upload_keeps_the_output_and_is_retried_first(setup):
    run, runner, tracking, tmp_path, _ = setup
    runner.fail_uploads = 1

    with pytest.raises(dispatch.subprocess.CalledProcessError):
        run(max_sessions=1)
    assert files_under(tmp_path / "standardized" / "000002") == ["sub-ses-new.nwb"]
    assert tracking.load_state("test-lab").upload_pending is True

    runner.events.clear()
    run(max_sessions=1)

    assert runner.events[0] == ("upload", ("sub-ses-new.nwb",))
    assert [event[2] for event in runner.events if event[0] == "download"] == ["raw/ses-old/"]
    state = tracking.load_state("test-lab")
    assert all(entry["uploaded"] for entry in state.converted_sessions.values())


def test_output_that_never_reached_the_archive_is_converted_again_when_gone(setup):
    run, runner, tracking, tmp_path, _ = setup
    run(skip_upload=True, max_sessions=1)
    assert tracking.load_state("test-lab").upload_pending is True
    dispatch.clear_dir(tmp_path / "standardized" / "000002", keep_hidden=True)  # a fresh runner
    runner.events.clear()

    run(max_sessions=1)

    assert [event[2] for event in runner.events if event[0] == "download"] == ["raw/ses-new/"]
    assert tracking.load_state("test-lab").converted_sessions["ses-new"]["uploaded"] is True


def test_a_session_too_big_for_the_disk_is_not_downloaded(setup, monkeypatch):
    run, runner, tracking, _, _ = setup
    monkeypatch.setattr(dispatch, "free_bytes", lambda path: 0)

    with pytest.raises(dispatch.ConversionIncomplete, match="GB of disk"):
        run()
    assert runner.events == []
    assert tracking.load_state("test-lab").unconverted == {}  # retried next run


def test_dry_run_downloads_converts_and_records_nothing(setup):
    run, runner, tracking, tmp_path, _ = setup

    run(dry_run=True)

    assert runner.events == []
    assert not (tmp_path / "incoming").exists()
    assert not (tmp_path / "standardized").exists()
    assert not tracking.has_state("test-lab")


def test_an_older_manifest_beside_the_output_is_adopted(setup):
    run, runner, tracking, tmp_path, _ = setup
    project = make_project()
    legacy = IngestState(script_sha256=dispatch.conversion_hash(project, repo_root=tmp_path / "repo"))
    legacy.mark_converted(
        "ses-new", source_path="x", converted_at="t", script_sha256=legacy.script_sha256, uploaded=True
    )
    legacy.save(tmp_path / "standardized" / "000002")

    run()

    assert [event[2] for event in runner.events if event[0] == "download"] == ["raw/ses-old/"]
    assert set(tracking.load_state("test-lab").converted_sessions) == {"ses-new", "ses-old"}


def test_a_project_converting_in_place_is_refused(setup):
    run, runner, _, _, _ = setup

    with pytest.raises(ValueError, match="distinct"):
        run(project=make_project(standardized_dandiset_id="000001"))
    assert runner.events == []
