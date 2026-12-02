#!/usr/bin/env python3
"""Convert Chang-lab dyadic recordings into a partial-friendly BEP047 tree."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime
import fractions
import json
import re
import shutil
import subprocess
import sys
import zoneinfo
from collections import defaultdict
from pathlib import Path
from typing import Any

import tqdm
import yaml

VERSION = "0.1.0"
SESSION_PATTERN = re.compile(r"^(?P<date>\d{8})_(?P<animal1>[^_]+)_(?P<animal2>[^_]+)$")
VIDEO_PATTERN = re.compile(r"Camera_(?P<camera>\d+)_(?P<serial>[^.]+)\.avi$", re.IGNORECASE)
EVENT_COLUMNS = [
    "onset",
    "duration",
    "trial_type",
    "trial_number",
    "value",
    "participant_id",
    "lever_id",
    "pull_or_release",
    "strain_gauge",
    "potentiometer",
    "furthest_potentiometer",
    "pump",
    "first_pull_id",
    "first_pull_animal",
    "rewarded",
    "task_type",
    "automated_lever_enabled_index",
    "pulltime_thres",
    "lever1_animal",
    "lever2_animal",
    "levers_initial_force",
    "levers_increased_force",
    "source_time",
    "time_reference",
    "source_file",
]


@dataclasses.dataclass(frozen=True)
class Participant:
    participant_id: str
    sex: str
    date_of_birth: str


@dataclasses.dataclass(frozen=True)
class Cohort:
    cohort_id: str
    participant_ids: tuple[str, ...]
    relationship: str


@dataclasses.dataclass(frozen=True)
class Session:
    cohort: Cohort
    session_label: str
    task_label: str
    source_paths: tuple[Path, ...]

    @property
    def subject_label(self) -> str:
        return self.cohort.cohort_id

    @property
    def prefix(self) -> str:
        return f"sub-{self.subject_label}_ses-{self.session_label}_task-{self.task_label}"


def sanitize_label(value: str, /) -> str:
    """Return a lowercase BIDS entity label containing only alphanumerics."""

    return re.sub(r"[^A-Za-z0-9]", "", value).lower()


def normalize_date(value: str, /) -> str:
    value = value.strip()
    for date_format in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unsupported date value: {value!r}")


def load_config(path: Path, /) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError(f"configuration must be a mapping: {path}")
    return config


def read_rows(*, path: Path, delimiter: str) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def load_participants(raw_dir: Path, /) -> tuple[dict[str, Participant], list[Cohort], Path | None]:
    normalized_path = raw_dir / "participants.tsv"
    legacy_path = raw_dir / "SubjectRecord.csv"
    participants: dict[str, Participant] = {}
    cohorts: list[Cohort] = []

    if normalized_path.exists():
        rows = read_rows(path=normalized_path, delimiter="\t")
        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            cohort_id = sanitize_label(row.get("cohort_id", ""))
            if not cohort_id:
                raise ValueError(f"missing cohort_id in {normalized_path}")
            grouped[cohort_id].append(row)
            participant_id = row.get("participant_id", "").removeprefix("sub-").strip()
            participants[participant_id] = Participant(
                participant_id=participant_id,
                sex=row.get("sex", "U").strip().upper() or "U",
                date_of_birth=normalize_date(row["date_of_birth"]),
            )
        for cohort_id, cohort_rows in sorted(grouped.items()):
            cohorts.append(
                Cohort(
                    cohort_id=cohort_id,
                    participant_ids=tuple(row["participant_id"].removeprefix("sub-").strip() for row in cohort_rows),
                    relationship=cohort_rows[0].get("relationship", "n/a").strip() or "n/a",
                )
            )
        return participants, cohorts, normalized_path

    if legacy_path.exists():
        for row in read_rows(path=legacy_path, delimiter=","):
            cohort_id = f"cohort{sanitize_label(row['Dyad'])}"
            member_ids: list[str] = []
            for position in ("1", "2"):
                participant_id = row[f"Animal {position} Name"].strip()
                member_ids.append(participant_id)
                participant = Participant(
                    participant_id=participant_id,
                    sex=row[f"Animal {position} Sex"].strip().upper(),
                    date_of_birth=normalize_date(row[f"Animal {position} DOB"]),
                )
                previous = participants.get(participant_id)
                if previous is not None and previous != participant:
                    raise ValueError(f"conflicting metadata for participant {participant_id}")
                participants[participant_id] = participant
            cohorts.append(
                Cohort(
                    cohort_id=cohort_id,
                    participant_ids=tuple(member_ids),
                    relationship=row.get("Relationship", "n/a").strip() or "n/a",
                )
            )
        return participants, cohorts, legacy_path

    return participants, cohorts, None


def derive_task_label(*, session_dir: Path, raw_dir: Path, default_task: str) -> str:
    if session_dir.parent == raw_dir:
        return sanitize_label(default_task) or "unknown"
    without_ordinal = re.sub(r"^\d+[^A-Za-z0-9]+", "", session_dir.parent.name)
    return sanitize_label(without_ordinal) or sanitize_label(default_task) or "unknown"


def discover_sessions(*, raw_dir: Path, cohorts: list[Cohort], default_task: str) -> tuple[list[Session], list[str]]:
    cohort_by_members = {frozenset(cohort.participant_ids): cohort for cohort in cohorts}
    grouped_paths: dict[tuple[str, str, str], list[Path]] = defaultdict(list)
    errors: list[str] = []

    for path in sorted(raw_dir.rglob("*")):
        if not path.is_dir():
            continue
        match = SESSION_PATTERN.fullmatch(path.name)
        if match is None:
            continue
        member_ids = frozenset((match.group("animal1"), match.group("animal2")))
        cohort = cohort_by_members.get(member_ids)
        if cohort is None:
            errors.append(f"no cohort metadata matches session {path.relative_to(raw_dir)}")
            continue
        session_label = match.group("date")
        task_label = derive_task_label(session_dir=path, raw_dir=raw_dir, default_task=default_task)
        grouped_paths[(cohort.cohort_id, session_label, task_label)].append(path)

    cohorts_by_id = {cohort.cohort_id: cohort for cohort in cohorts}
    sessions = [
        Session(
            cohort=cohorts_by_id[cohort_id],
            session_label=session_label,
            task_label=task_label,
            source_paths=tuple(paths),
        )
        for (cohort_id, session_label, task_label), paths in sorted(grouped_paths.items())
    ]
    return sessions, errors


def write_json(*, path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def format_cell(value: Any, /) -> str:
    if value is None or value == "":
        return "n/a"
    if isinstance(value, float):
        return f"{value:.9f}".rstrip("0").rstrip(".")
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return str(value)


def write_tsv(*, path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: format_cell(row.get(field)) for field in fieldnames})


def load_json(path: Path, /) -> Any:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def session_files(session: Session, /) -> list[Path]:
    return sorted(path for source_path in session.source_paths for path in source_path.iterdir() if path.is_file())


def classify_json(path: Path, /) -> str | None:
    name = path.name.lower()
    if "_trialrecord_" in name:
        return "trial_record"
    if "_bhv_data_" in name:
        return "behavior"
    if "_lever_reading_" in name:
        return "lever"
    if "_session_info_" in name:
        return "session_info"
    if "_supp_data_" in name:
        return "supplemental"
    return None


def trial_offsets(behavior_rows: list[dict[str, Any]], /) -> dict[int, float]:
    grouped: dict[int, list[float]] = defaultdict(list)
    for row in behavior_rows:
        grouped[int(row["trial_number"])].append(float(row["time_points"]))
    offsets: dict[int, float] = {}
    current_offset = 0.0
    for trial_number in sorted(grouped):
        offsets[trial_number] = current_offset
        current_offset += max(grouped[trial_number])
    return offsets


def empty_event(*, source_file: str, source_time: Any, time_reference: str) -> dict[str, Any]:
    row = dict.fromkeys(EVENT_COLUMNS)
    row.update(
        {
            "duration": 0,
            "source_file": source_file,
            "source_time": source_time,
            "time_reference": time_reference,
        }
    )
    return row


def build_events(
    *, session: Session, json_files: list[Path]
) -> tuple[list[dict[str, Any]], dict[str, Any], list[Path]]:
    files_by_role: dict[str, list[Path]] = defaultdict(list)
    ignored: list[Path] = []
    for path in json_files:
        role = classify_json(path)
        if role is None:
            ignored.append(path)
        else:
            files_by_role[role].append(path)

    loaded: dict[str, list[Any]] = defaultdict(list)
    for role, paths in files_by_role.items():
        for path in paths:
            loaded[role].append(load_json(path))

    behavior_rows = [row for document in loaded["behavior"] for row in document]
    offsets = trial_offsets(behavior_rows)
    session_info_by_trial: dict[int, dict[str, Any]] = {}
    for document in loaded["session_info"]:
        for index, row in enumerate(document, start=1):
            session_info_by_trial[index] = row

    events: list[dict[str, Any]] = []
    for path, document in zip(files_by_role["trial_record"], loaded["trial_record"], strict=True):
        for source in document:
            trial_number = int(source["trial_number"])
            row = empty_event(
                source_file=path.name,
                source_time=source["trial_starttime"],
                time_reference="session",
            )
            row.update(
                {
                    "onset": float(source["trial_starttime"]),
                    "trial_type": "trial_record",
                    "trial_number": trial_number,
                    "participant_id": source.get("first_pull_animal"),
                    "first_pull_id": source.get("first_pull_id"),
                    "first_pull_animal": source.get("first_pull_animal"),
                    "rewarded": source.get("rewarded"),
                    "task_type": source.get("task_type"),
                    "automated_lever_enabled_index": source.get("automated_lever_enabled_index"),
                    "pulltime_thres": source.get("pulltime_thres"),
                }
            )
            info = session_info_by_trial.get(trial_number, {})
            for field in (
                "lever1_animal",
                "lever2_animal",
                "levers_initial_force",
                "levers_increased_force",
            ):
                row[field] = info.get(field)
            events.append(row)

    if not loaded["trial_record"]:
        for path, document in zip(files_by_role["session_info"], loaded["session_info"], strict=True):
            for trial_number, source in enumerate(document, start=1):
                row = empty_event(
                    source_file=path.name,
                    source_time=source["first_pull_time"],
                    time_reference="session",
                )
                row.update(
                    {
                        "onset": float(source["first_pull_time"]),
                        "trial_type": "session_info",
                        "trial_number": trial_number,
                        "task_type": source.get("task_type"),
                        "pulltime_thres": source.get("pulltime_thres"),
                        "lever1_animal": source.get("lever1_animal"),
                        "lever2_animal": source.get("lever2_animal"),
                        "levers_initial_force": source.get("levers_initial_force"),
                        "levers_increased_force": source.get("levers_increased_force"),
                    }
                )
                events.append(row)

    for path, document in zip(files_by_role["behavior"], loaded["behavior"], strict=True):
        for source in document:
            trial_number = int(source["trial_number"])
            source_time = float(source["time_points"])
            row = empty_event(source_file=path.name, source_time=source_time, time_reference="trial")
            row.update(
                {
                    "onset": offsets.get(trial_number, 0.0) + source_time,
                    "trial_type": "behavior_event",
                    "trial_number": trial_number,
                    "value": source.get("behavior_events"),
                }
            )
            events.append(row)

    lever_animal_map: dict[str, str] = {}
    if session_info_by_trial:
        first_info = session_info_by_trial[min(session_info_by_trial)]
        lever_animal_map = {str(key): value for key, value in first_info.get("lever_animal_map", {}).items()}
    for path, document in zip(files_by_role["lever"], loaded["lever"], strict=True):
        for source in document:
            trial_number = int(source["trial_number"])
            source_time = float(source["readout_timepoint"])
            lever_id = source.get("lever_id")
            row = empty_event(source_file=path.name, source_time=source_time, time_reference="trial")
            row.update(
                {
                    "onset": offsets.get(trial_number, 0.0) + source_time,
                    "trial_type": "lever_sample",
                    "trial_number": trial_number,
                    "participant_id": lever_animal_map.get(str(lever_id)),
                    "lever_id": lever_id,
                    "pull_or_release": source.get("pull_or_release"),
                    "strain_gauge": source.get("strain_gauge"),
                    "potentiometer": source.get("potentiometer"),
                    "furthest_potentiometer": source.get("furthest_potentiometer"),
                }
            )
            events.append(row)

    supplemental_metadata: list[dict[str, Any]] = []
    for path, document in zip(files_by_role["supplemental"], loaded["supplemental"], strict=True):
        supplemental_metadata.append(
            {
                "SourceFile": path.name,
                "TeensyPort": document.get("teensy_port"),
                "PumpPort": document.get("pump_port"),
                "PumpSystem": document.get("pump_system"),
            }
        )
        for source in document.get("manual_reward_times", []):
            row = empty_event(
                source_file=path.name,
                source_time=source["time_s"],
                time_reference="session",
            )
            row.update(
                {
                    "onset": float(source["time_s"]),
                    "trial_type": "manual_reward",
                    "pump": source.get("pump"),
                }
            )
            events.append(row)

    events.sort(key=lambda row: (float(row["onset"]), str(row["trial_type"]), str(row["source_file"])))
    metadata = {
        "TaskName": session.task_label,
        "onset": {
            "Description": (
                "Event onset in seconds from session start. Trial-relative source clocks are normalized with "
                "cumulative terminal behavior-event times."
            ),
            "Units": "s",
        },
        "duration": {"Description": "Event duration. Source records are instantaneous.", "Units": "s"},
        "trial_type": {
            "Description": "Neutral source-record category; no unknown behavioral meaning is inferred.",
            "Levels": {
                "trial_record": "Trial summary from TrialRecord JSON.",
                "session_info": "Trial summary synthesized when only session_info JSON is available.",
                "behavior_event": "Raw coded behavioral event.",
                "lever_sample": "Sparse lever and sensor readout.",
                "manual_reward": "Manual reward record.",
            },
        },
        "value": {
            "Description": (
                "Raw behavior_events numeric code. Meanings are PROVISIONAL and will be added when the lab "
                "supplies a codebook."
            )
        },
        "source_time": {"Description": "Unmodified timestamp from the source JSON.", "Units": "s"},
        "time_reference": {
            "Description": "Whether source_time was session-relative or trial-relative before normalization."
        },
        "participant_id": {"Description": "Individual participant identifier when explicitly recoverable."},
        "trial_number": {"Description": "One-indexed source trial number."},
        "lever_id": {"Description": "Raw lever identifier."},
        "pull_or_release": {
            "Description": "Raw pull_or_release numeric value; meaning is PROVISIONAL pending the lab codebook."
        },
        "strain_gauge": {"Description": "Raw strain-gauge readout; units were not supplied."},
        "potentiometer": {"Description": "Raw potentiometer readout; units were not supplied."},
        "furthest_potentiometer": {"Description": "Raw furthest-potentiometer readout; units were not supplied."},
        "pump": {"Description": "Raw reward-pump identifier."},
        "first_pull_id": {"Description": "Raw first-pull lever identifier from TrialRecord."},
        "first_pull_animal": {"Description": "Individual identified as making the first pull."},
        "rewarded": {"Description": "Raw rewarded numeric value; meaning is PROVISIONAL pending the codebook."},
        "task_type": {"Description": "Raw task_type numeric value; meaning is PROVISIONAL pending the codebook."},
        "automated_lever_enabled_index": {"Description": "Raw automated-lever-enabled index from TrialRecord."},
        "pulltime_thres": {"Description": "Pull-time threshold from the source JSON.", "Units": "s"},
        "lever1_animal": {"Description": "Individual assigned to lever 1 for the trial."},
        "lever2_animal": {"Description": "Individual assigned to lever 2 for the trial."},
        "levers_initial_force": {"Description": "Raw initial lever-force setting; units were not supplied."},
        "levers_increased_force": {"Description": "Raw increased lever-force setting; units were not supplied."},
        "source_file": {"Description": "Incoming JSON filename from which the row was derived."},
        "ChangSessionMetadata": {
            "Description": "Lab-specific acquisition metadata retained from source JSON; not a BIDS-defined object.",
            "ParticipantIDs": list(session.cohort.participant_ids),
            "LeverAnimalMap": lever_animal_map,
            "SupplementalSystems": supplemental_metadata,
            "SourceFiles": [path.name for path in json_files if path not in ignored],
            "ProvisionalInterpretations": [
                "Trial-relative clocks are accumulated using the preceding trial terminal event.",
                "Manual reward timestamps are treated as session-relative.",
                "Numeric event, task, reward, and pull/release values are preserved without semantic labels.",
            ],
        },
    }
    return events, metadata, ignored


def parse_rate(value: str | None, /) -> float | None:
    if not value or value == "0/0":
        return None
    return float(fractions.Fraction(value))


def image_bit_depth(pixel_format: str | None, /) -> int | None:
    if not pixel_format:
        return None
    match = re.search(r"p(?P<bits>\d{2})", pixel_format)
    if match is not None:
        return int(match.group("bits"))
    return 16 if "16" in pixel_format else 10 if "10" in pixel_format else 8


def acquisition_time(*, source: Path, timezone_name: str) -> str:
    match = re.search(
        r"(?P<date>\d{4}-\d{2}-\d{2})_(?P<hour>\d{2})\.(?P<minute>\d{2})\.(?P<second>\d{2})_(?P<ampm>AM|PM)",
        source.name,
        re.IGNORECASE,
    )
    if match is None:
        date_match = re.search(r"(?P<date>\d{8})", source.name)
        if date_match is None:
            return "n/a"
        local_time = datetime.datetime.strptime(date_match.group("date"), "%Y%m%d")
    else:
        timestamp_text = (
            f"{match.group('date')} {match.group('hour')}:{match.group('minute')}:"
            f"{match.group('second')} {match.group('ampm')}"
        )
        local_time = datetime.datetime.strptime(
            timestamp_text,
            "%Y-%m-%d %I:%M:%S %p",
        )
    return local_time.replace(tzinfo=zoneinfo.ZoneInfo(timezone_name)).isoformat()


def probe_video(*, source: Path, ffprobe_bin: str, timezone_name: str) -> tuple[str, dict[str, Any]]:
    completed = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(source),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    probe = json.loads(completed.stdout)
    streams = probe.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"no video stream found in {source}")
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
    suffix = "audiovideo" if has_audio else "video"
    frame_rate = parse_rate(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    duration_value = video.get("duration") or probe.get("format", {}).get("duration")
    duration = float(duration_value) if duration_value is not None else None
    frame_count_value = video.get("nb_frames")
    frame_count = int(frame_count_value) if frame_count_value not in (None, "N/A") else None
    if frame_count is None and duration is not None and frame_rate is not None:
        frame_count = round(duration * frame_rate)
    pixel_format = video.get("pix_fmt")
    sidecar: dict[str, Any] = {
        "RecordingDuration": duration,
        "VideoCodec": video.get("codec_name"),
        "VideoFrameRate": frame_rate,
        "VideoFrameCount": frame_count,
        "ImageWidth": video.get("width"),
        "ImageHeight": video.get("height"),
        "ImagePixelFormat": pixel_format,
        "ImageBitDepth": image_bit_depth(pixel_format),
        "AcquisitionTime": acquisition_time(source=source, timezone_name=timezone_name),
    }
    return suffix, {key: value for key, value in sidecar.items() if value is not None}


class Converter:
    def __init__(
        self,
        *,
        raw_dir: Path,
        output_dir: Path,
        config_path: Path,
        ffprobe_bin: str = "ffprobe",
        overwrite: bool = False,
    ) -> None:
        self.raw_dir = raw_dir
        self.output_dir = output_dir
        self.config_path = config_path
        self.ffprobe_bin = ffprobe_bin
        self.overwrite = overwrite
        self.config = load_config(config_path)
        self.project = self.config["project"]
        self.bids_config = self.config["bids"]
        self.bids_dir = output_dir / self.bids_config["output_subdirectory"]
        self.normalized_raw_dir = output_dir / self.bids_config["normalized_participants_subdirectory"]
        self.converted = 0
        self.skipped = 0
        self.ignored: list[Path] = []

    def run(self) -> int:
        if not self.raw_dir.exists():
            print(f"Input directory does not exist; nothing to convert: {self.raw_dir}")
            return 0

        participants, cohorts, participant_source = load_participants(self.raw_dir)
        sessions, errors = discover_sessions(
            raw_dir=self.raw_dir,
            cohorts=cohorts,
            default_task=self.project["default_task"],
        )
        if not sessions and participant_source is None:
            print(f"No participant table or session directories found under {self.raw_dir}")
            return 0
        if errors:
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            return 1

        self._write_dataset_files(participants=participants, cohorts=cohorts)
        for session in tqdm.tqdm(sessions, desc="Chang sessions", unit="session"):
            self._convert_session(session)
        self._write_session_tables(sessions)
        self._write_scans_tables()
        self._report_ignored(participant_source=participant_source, sessions=sessions)
        print(
            f"Discovered {len(sessions)} session/task group(s); wrote {self.converted} file(s), "
            f"skipped {self.skipped} existing file(s), reported {len(self.ignored)} ignored file(s)."
        )
        return 0

    def _write_dataset_files(self, *, participants: dict[str, Participant], cohorts: list[Cohort]) -> None:
        dataset_description = {
            "Name": self.project["name"],
            "BIDSVersion": self.bids_config["version"],
            "DatasetType": "raw",
            "Authors": [self.project["principal_investigator"], *self.project["experimenters"]],
            "Funding": [self.project["grant_award_number"]],
            "GeneratedBy": [
                {
                    "Name": Path(__file__).name,
                    "Version": VERSION,
                    "Description": "Converts partial dyadic video and behavioral-event sessions to BIDS BEP047.",
                }
            ],
            "ReferencesAndLinks": [
                "https://github.com/bids-standard/bids-specification/pull/2231",
                "https://github.com/bids-standard/bids-examples/pull/523",
            ],
        }
        write_json(path=self.bids_dir / "dataset_description.json", data=dataset_description)
        readme = (
            "# Chang lab BEP047 dataset\n\n"
            "Partial-friendly standardization of dyadic marmoset video and behavioral records. "
            "Each session may contain video, events, or both; later uploads add missing modalities under the same "
            "cohort/session identity.\n"
        )
        (self.bids_dir / "README").parent.mkdir(parents=True, exist_ok=True)
        (self.bids_dir / "README").write_text(readme, encoding="utf-8")

        bids_rows = [
            {
                "participant_id": f"sub-{cohort.cohort_id}",
                "participant_ids": ",".join(cohort.participant_ids),
                "species": self.project["species"],
            }
            for cohort in cohorts
        ]
        write_tsv(
            path=self.bids_dir / "participants.tsv",
            fieldnames=["participant_id", "participant_ids", "species"],
            rows=bids_rows,
        )
        write_json(
            path=self.bids_dir / "participants.json",
            data={
                "participant_id": {"Description": "Cohort identifier used as the BIDS subject entity."},
                "participant_ids": {
                    "Description": "Comma-separated individual IDs matching sourcedata/raw/participants.tsv."
                },
                "species": {
                    "Description": "Latin binomial. PROVISIONAL Q2: Callithrix jacchus pending species confirmation."
                },
            },
        )

        normalized_rows: list[dict[str, Any]] = []
        for cohort in cohorts:
            for participant_id in cohort.participant_ids:
                participant = participants[participant_id]
                normalized_rows.append(
                    {
                        "participant_id": participant.participant_id,
                        "sex": participant.sex,
                        "date_of_birth": participant.date_of_birth,
                        "species": self.project["species"],
                        "cohort_id": cohort.cohort_id,
                        "relationship": cohort.relationship,
                    }
                )
        write_tsv(
            path=self.normalized_raw_dir / "participants.tsv",
            fieldnames=[
                "participant_id",
                "sex",
                "date_of_birth",
                "species",
                "cohort_id",
                "relationship",
            ],
            rows=normalized_rows,
        )
        write_json(
            path=self.normalized_raw_dir / "participants.json",
            data={
                "Description": (
                    "Semi-standardized individual-level metadata retained outside the cohort-level BIDS tree."
                ),
                "Source": "Incoming sourcedata/raw/participants.tsv or legacy SubjectRecord.csv.",
                "species": {"Provisional": True, "Question": "Q2"},
            },
        )

    def _convert_session(self, session: Session, /) -> None:
        files = session_files(session)
        videos = [path for path in files if path.suffix.lower() == ".avi"]
        json_files = [path for path in files if path.suffix.lower() == ".json"]
        beh_dir = self.bids_dir / f"sub-{session.subject_label}" / f"ses-{session.session_label}" / "beh"
        beh_dir.mkdir(parents=True, exist_ok=True)

        for index, source in enumerate(videos, start=1):
            match = VIDEO_PATTERN.search(source.name)
            camera = match.group("camera") if match is not None else str(index)
            serial = match.group("serial") if match is not None else "PROVISIONAL-unknown"
            recording_label = f"camera{sanitize_label(camera)}"
            suffix, sidecar = probe_video(
                source=source,
                ffprobe_bin=self.ffprobe_bin,
                timezone_name=self.project["timezone"],
            )
            output_name = f"{session.prefix}_recording-{recording_label}_{suffix}.avi"
            output_media = beh_dir / output_name
            source_stat = source.stat()
            output_is_current = False
            if output_media.exists():
                output_stat = output_media.stat()
                output_is_current = (
                    output_stat.st_size == source_stat.st_size and output_stat.st_mtime_ns == source_stat.st_mtime_ns
                )
            if output_is_current and not self.overwrite:
                self.skipped += 1
            else:
                shutil.copy2(source, output_media)
                self.converted += 1
            sidecar.update(
                {
                    "DeviceSerialNumber": serial,
                    "RecordedParticipants": list(session.cohort.participant_ids),
                    "TaskName": session.task_label,
                    "DeviceManufacturer": "PROVISIONAL Q6: unknown",
                    "SourceFile": source.name,
                }
            )
            write_json(path=output_media.with_suffix(".json"), data=sidecar)

        recognized_json = [path for path in json_files if classify_json(path) is not None]
        if recognized_json:
            events, sidecar, ignored_json = build_events(session=session, json_files=json_files)
            events_path = beh_dir / f"{session.prefix}_events.tsv"
            write_tsv(path=events_path, fieldnames=EVENT_COLUMNS, rows=events)
            write_json(path=events_path.with_suffix(".json"), data=sidecar)
            self.converted += 2
            self.ignored.extend(ignored_json)
        else:
            self.ignored.extend(json_files)

        supported = set(videos) | set(recognized_json)
        self.ignored.extend(path for path in files if path not in supported and path not in self.ignored)

    def _write_session_tables(self, sessions: list[Session], /) -> None:
        grouped: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        for session in sessions:
            entry = grouped[session.subject_label].setdefault(
                session.session_label,
                {
                    "session_id": f"ses-{session.session_label}",
                    "participant_ids": ",".join(session.cohort.participant_ids),
                    "tasks": set(),
                    "modalities": set(),
                },
            )
            entry["tasks"].add(session.task_label)
            files = session_files(session)
            if any(path.suffix.lower() == ".avi" for path in files):
                entry["modalities"].add("video")
            if any(path.suffix.lower() == ".json" and classify_json(path) is not None for path in files):
                entry["modalities"].add("events")

        for subject_label, by_session in grouped.items():
            rows = []
            for entry in by_session.values():
                rows.append(
                    {
                        "session_id": entry["session_id"],
                        "participant_ids": entry["participant_ids"],
                        "tasks": ",".join(sorted(entry["tasks"])),
                        "modalities": ",".join(sorted(entry["modalities"])),
                    }
                )
            subject_dir = self.bids_dir / f"sub-{subject_label}"
            stem = f"sub-{subject_label}_sessions"
            write_tsv(
                path=subject_dir / f"{stem}.tsv",
                fieldnames=["session_id", "participant_ids", "tasks", "modalities"],
                rows=rows,
            )
            write_json(
                path=subject_dir / f"{stem}.json",
                data={
                    "participant_ids": {"Description": "Comma-separated individuals in the cohort."},
                    "tasks": {"Description": "Comma-separated task labels currently available for the session."},
                    "modalities": {"Description": "Modalities currently available; later uploads may add values."},
                },
            )

    def _write_scans_tables(self) -> None:
        for session_dir in sorted(self.bids_dir.glob("sub-*/ses-*")):
            media = sorted((session_dir / "beh").glob("*.avi"))
            if not media:
                continue
            subject_dir = session_dir.parent
            rows = []
            for path in media:
                sidecar_path = path.with_suffix(".json")
                sidecar = load_json(sidecar_path) if sidecar_path.exists() else {}
                rows.append(
                    {
                        "filename": path.relative_to(session_dir).as_posix(),
                        "acq_time": sidecar.get("AcquisitionTime", "n/a"),
                    }
                )
            prefix = f"{subject_dir.name}_{session_dir.name}_scans"
            write_tsv(
                path=session_dir / f"{prefix}.tsv",
                fieldnames=["filename", "acq_time"],
                rows=rows,
            )
            write_json(
                path=session_dir / f"{prefix}.json",
                data={
                    "filename": {"Description": "Media path relative to the session directory containing scans.tsv."},
                    "acq_time": {
                        "Description": (
                            "ISO 8601 acquisition time derived from the source filename; timezone PROVISIONAL Q6."
                        )
                    },
                },
            )

    def _report_ignored(self, *, participant_source: Path | None, sessions: list[Session]) -> None:
        session_paths = {path for session in sessions for path in session.source_paths}
        for path in self.raw_dir.rglob("*"):
            if not path.is_file() or path == participant_source:
                continue
            if any(parent in session_paths for parent in path.parents):
                continue
            self.ignored.append(path)
        unique = sorted(set(self.ignored))
        self.ignored = unique
        for path in unique:
            print(f"IGNORED: {path.relative_to(self.raw_dir)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Incoming sourcedata/raw directory.")
    parser.add_argument("--output", type=Path, required=True, help="Standardized Dandiset directory.")
    parser.add_argument("--config", type=Path, required=True, help="Project YAML configuration.")
    parser.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable.")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing media outputs.")
    return parser


def main(argv: list[str] | None = None, /) -> int:
    args = build_parser().parse_args(argv)
    converter = Converter(
        raw_dir=args.input,
        output_dir=args.output,
        config_path=args.config,
        ffprobe_bin=args.ffprobe,
        overwrite=args.overwrite,
    )
    try:
        return converter.run()
    except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
