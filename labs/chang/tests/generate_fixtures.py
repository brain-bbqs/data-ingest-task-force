#!/usr/bin/env python3
"""Regenerate the committed partial-session input and golden BIDS output."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
EXAMPLE_RAW = TESTS / "example_raw"
EXPECTED_OUTPUT = TESTS / "expected_output"
CONFIG = LAB / "code" / "config.yaml"
sys.path.insert(0, str(LAB / "code"))

import convert_raw_to_bids as conversion  # noqa: E402


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def build_example_raw() -> None:
    if EXAMPLE_RAW.exists():
        shutil.rmtree(EXAMPLE_RAW)
    video_session = EXAMPLE_RAW / "20260623_Mew_Mele"
    event_session = EXAMPLE_RAW / "01_-_Self_Reward" / "20260924_Mele_Mew"
    video_session.mkdir(parents=True)
    event_session.mkdir(parents=True)

    (EXAMPLE_RAW / "SubjectRecord.csv").write_text(
        "Dyad,Animal 1 Name,Animal 1 Sex,Animal 1 DOB,Animal 2 Name,Animal 2 Sex,Animal 2 DOB,Relationship\n"
        "1,Mele,F,5/1/2019,Mew,F,6/23/2023,Mother - Daughter\n",
        encoding="utf-8",
    )
    video_path = video_session / "Mew_Mele_2026-06-23_05.12.37_PM-Camera_1_M122969.avi"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=64x48:rate=10:duration=0.2",
            "-c:v",
            "mjpeg",
            "-y",
            str(video_path),
        ],
        check=True,
    )
    (video_session / "Calibration_Wanding.csv").write_text("calibration fixture\n", encoding="utf-8")

    stem = "20260924_Mele_Mew"
    write_json(
        event_session / f"{stem}_TrialRecord_20260924_110427.json",
        [
            {
                "automated_lever_enabled_index": 0,
                "first_pull_id": 1,
                "first_pull_animal": "Mele",
                "pulltime_thres": 1.0,
                "rewarded": 2,
                "task_type": 1,
                "trial_number": 1,
                "trial_starttime": 2.0,
            },
            {
                "automated_lever_enabled_index": 0,
                "first_pull_id": 2,
                "first_pull_animal": "Mew",
                "pulltime_thres": 1.0,
                "rewarded": 2,
                "task_type": 1,
                "trial_number": 2,
                "trial_starttime": 4.5,
            },
        ],
    )
    write_json(
        event_session / f"{stem}_bhv_data_20260924_110427.json",
        [
            {"behavior_events": 0, "time_points": 0.0, "trial_number": 1},
            {"behavior_events": 1, "time_points": 2.0, "trial_number": 1},
            {"behavior_events": 5, "time_points": 2.0, "trial_number": 1},
            {"behavior_events": 9, "time_points": 3.0, "trial_number": 1},
            {"behavior_events": 0, "time_points": 0.0, "trial_number": 2},
            {"behavior_events": 2, "time_points": 1.5, "trial_number": 2},
            {"behavior_events": 6, "time_points": 1.5, "trial_number": 2},
            {"behavior_events": 9, "time_points": 2.5, "trial_number": 2},
        ],
    )
    write_json(
        event_session / f"{stem}_lever_reading_20260924_110427.json",
        [
            {
                "trial_number": 1,
                "readout_timepoint": 1.9,
                "strain_gauge": 1142,
                "potentiometer": 1423,
                "furthest_potentiometer": 1537,
                "lever_id": 1,
                "pull_or_release": 1,
            },
            {
                "trial_number": 2,
                "readout_timepoint": 1.4,
                "strain_gauge": 4095,
                "potentiometer": 2723,
                "furthest_potentiometer": 2624,
                "lever_id": 2,
                "pull_or_release": 1,
            },
        ],
    )
    write_json(
        event_session / f"{stem}_session_info_20260924_110427.json",
        [
            {
                "lever1_animal": "Mele",
                "lever2_animal": "Mew",
                "lever_animal_map": {"1": "Mele", "2": "Mew"},
                "levers_initial_force": 0,
                "levers_increased_force": 0,
                "experiment_date": "20260924",
                "task_type": 1,
                "pulltime_thres": 1.0,
                "first_pull_time": 2.0,
            },
            {
                "lever1_animal": "Mele",
                "lever2_animal": "Mew",
                "lever_animal_map": {"1": "Mele", "2": "Mew"},
                "levers_initial_force": 0,
                "levers_increased_force": 0,
                "experiment_date": "20260924",
                "task_type": 1,
                "pulltime_thres": 1.0,
                "first_pull_time": 4.5,
            },
        ],
    )
    write_json(
        event_session / f"{stem}_supp_data_20260924_110427.json",
        {
            "manual_reward_times": [{"pump": 1, "time_s": 0.5}],
            "teensy_port": "COM8",
            "pump_port": "COM4",
            "pump_system": 2,
        },
    )


def build_expected_output() -> None:
    if EXPECTED_OUTPUT.exists():
        shutil.rmtree(EXPECTED_OUTPUT)
    exit_code = conversion.Converter(
        raw_dir=EXAMPLE_RAW,
        output_dir=EXPECTED_OUTPUT,
        config_path=CONFIG,
    ).run()
    if exit_code != 0:
        raise SystemExit(f"fixture conversion failed with exit code {exit_code}")


if __name__ == "__main__":
    build_example_raw()
    build_expected_output()
    print(f"Fixtures written under {TESTS}")
