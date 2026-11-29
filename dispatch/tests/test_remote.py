import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # dispatch/

import remote  # noqa: E402
from remote import OutputRule, RemoteAsset  # noqa: E402

pytestmark = pytest.mark.ai_generated


def asset(path: str, *, size: int = 1, modified: str = "2026-01-01T00:00:00Z") -> RemoteAsset:
    return RemoteAsset(path=path, size=size, modified=modified)


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("raw/*", "raw/ses-1", True),
        ("raw/*", "raw/ses-1/inner", False),  # * never crosses a /
        ("raw/*", "raw/.transfer", False),  # nor matches a hidden name
        ("raw/.*", "raw/.transfer", True),
        ("raw/*/*.rec", "raw/day/a.rec", True),
        ("raw/[Ss]ess*/*.rec", "raw/Session_1/a.rec", True),
        ("raw/*.REC", "raw/a.rec", False),
    ],
)
def test_match_glob_follows_glob_semantics_per_segment(pattern, path, expected):
    assert remote.match_glob(pattern=pattern, path=path) is expected


def test_discover_remote_sessions_finds_folders_and_applies_excludes():
    assets = [
        asset("raw/ses-1/a.bin"),
        asset("raw/ses-2/a.bin"),
        asset("raw/ses-skip/a.bin"),
        asset("raw/notes.txt"),
    ]

    sessions = remote.discover_remote_sessions(assets, include=["raw/*"], exclude=["*-skip"], context=[])

    assert [(session.session_id, session.path) for session in sessions] == [
        ("ses-1", "raw/ses-1"),
        ("ses-2", "raw/ses-2"),
    ]
    assert sessions[0].download_paths == ["raw/ses-1/"]
    assert [a.path for a in sessions[0].assets] == ["raw/ses-1/a.bin"]


def test_context_pulls_sibling_folders_and_root_files_but_nothing_else():
    assets = [
        asset("raw/day1/rec1.rec/rec1.rec", size=10),
        asset("raw/day1/Videos/cam1.avi", size=100),
        asset("raw/day1/other.rec/other.rec", size=10),
        asset("raw/day2/Videos/cam1.avi", size=100),
        asset("raw/skeleton.toml", size=1),
        asset("raw/sessions.csv", size=1),
    ]

    sessions = remote.discover_remote_sessions(
        assets, include=["raw/*/*.rec"], exclude=[], context=["../Videos", "/raw/*.toml", "../missing"]
    )

    session = {session.session_id: session for session in sessions}["rec1.rec"]
    assert session.download_paths == ["raw/day1/Videos/", "raw/day1/rec1.rec/", "raw/skeleton.toml"]
    assert session.size == 111


def test_context_may_not_climb_out_of_the_dandiset():
    with pytest.raises(ValueError, match="climbs out"):
        remote.resolve_context(session_path="raw/ses-1", context=["../../../x"])


def test_fingerprint_changes_with_inputs_and_code():
    session = remote.RemoteSession(session_id="s", path="raw/s", assets=[asset("raw/s/a")])
    changed = remote.RemoteSession(
        session_id="s", path="raw/s", assets=[asset("raw/s/a", modified="2026-02-01T00:00:00Z")]
    )

    base = session.fingerprint(conversion_hash="h1")

    assert session.fingerprint(conversion_hash="h1") == base
    assert session.fingerprint(conversion_hash="h2") != base
    assert changed.fingerprint(conversion_hash="h1") != base


@pytest.mark.parametrize(
    ("published", "count", "expected"),
    [
        (["sub-1/sub-1_ses-20260101T101010.nwb", "sub-2/sub-2_ses-20260101T101010.nwb"], 2, {"a_20260101_101010.rec"}),
        (["sub-1/sub-1_ses-20260101T101010.nwb"], 2, set()),
        (["sub-1/sub-1_ses-20260101T101010.nwb"], 1, {"a_20260101_101010.rec"}),
    ],
)
def test_published_sessions_need_the_rules_count_of_matches(published, count, expected):
    rule = OutputRule(
        pattern=r"_(?P<date>\d{8})_(?P<time>\d{6})\.rec$", glob="sub-*/sub-*_ses-{date}T{time}.nwb", count=count
    )

    actual = remote.published_sessions(
        ["a_20260101_101010.rec", "unrecognized"], outputs=rule, assets=[asset(path) for path in published]
    )

    assert actual == expected


def test_list_assets_pages_through_the_api_with_the_archive_key(monkeypatch):
    monkeypatch.setenv("EMBER_DANDI_API_KEY", "secret-value")
    pages = {
        "first": {"results": [{"path": "b", "size": 2, "modified": "m"}], "next": "https://example.org/second"},
        "https://example.org/second": {"results": [{"path": "a", "size": 1, "modified": "m"}], "next": None},
    }
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        key = "first" if "page_size" in request.full_url else request.full_url
        return io.BytesIO(json.dumps(pages[key]).encode())

    monkeypatch.setattr(remote.urllib.request, "urlopen", fake_urlopen)

    assets = remote.list_assets("000001")

    assert [a.path for a in assets] == ["a", "b"]
    assert requests[0].full_url.startswith("https://api-dandi.emberarchive.org/api/dandisets/000001/versions/draft/")
    assert requests[0].get_header("Authorization") == "token secret-value"
