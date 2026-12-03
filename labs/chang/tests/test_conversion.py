"""Golden integration coverage for the Chang partial-session converter."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
EXAMPLE_RAW = TESTS / "example_raw"
EXPECTED_OUTPUT = TESTS / "expected_output"
CONFIG = LAB / "code" / "config.yaml"
sys.path.insert(0, str(LAB / "code"))

import convert_raw_to_bids as conversion  # noqa: E402

pytestmark = pytest.mark.ai_generated


def relative_files(root: Path, /) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def assert_matches_golden(*, produced: Path, expected: Path) -> None:
    produced_files = relative_files(produced)
    expected_files = relative_files(expected)
    assert produced_files == expected_files
    for relative in sorted(expected_files):
        actual_path = produced / relative
        expected_path = expected / relative
        if relative.endswith(".json"):
            assert json.loads(actual_path.read_text()) == json.loads(expected_path.read_text())
        elif relative.endswith(".tsv") or Path(relative).name == "README":
            assert actual_path.read_text() == expected_path.read_text()
        else:
            assert actual_path.read_bytes() == expected_path.read_bytes()


def test_partial_sessions_match_golden_and_accept_later_modalities(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    shutil.copytree(EXAMPLE_RAW, raw_dir)
    output_dir = tmp_path / "standardized"
    converter = conversion.Converter(raw_dir=raw_dir, output_dir=output_dir, config_path=CONFIG)

    assert converter.run() == 0
    assert_matches_golden(produced=output_dir, expected=EXPECTED_OUTPUT)

    june_session = raw_dir / "20260623_Mew_Mele"
    september_session = raw_dir / "01_-_Self_Reward" / "20260924_Mele_Mew"
    september_video = september_session / "Mele_Mew_2026-09-24_11.04.27_AM-Camera_1_M122969.avi"
    source_video = next(june_session.glob("*.avi"))
    shutil.copy2(source_video, september_video)
    source_behavior = next(september_session.glob("*_bhv_data_*.json"))
    shutil.copy2(source_behavior, june_session / "20260623_Mew_Mele_bhv_data_20260623_171237.json")

    refreshed = conversion.Converter(raw_dir=raw_dir, output_dir=output_dir, config_path=CONFIG)
    assert refreshed.run() == 0
    june_beh = output_dir / "sourcedata" / "rawbids" / "sub-cohort1" / "ses-20260623" / "beh"
    september_beh = output_dir / "sourcedata" / "rawbids" / "sub-cohort1" / "ses-20260924" / "beh"
    assert len(list(june_beh.glob("*_events.tsv"))) == 1
    assert len(list(september_beh.glob("*_video.avi"))) == 1
