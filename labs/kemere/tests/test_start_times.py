"""Tests for the ``StartTime`` the converter writes into audio and video sidecars."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "code"))

import convert_raw_to_bids as conv  # noqa: E402

pytestmark = pytest.mark.ai_generated


@pytest.mark.parametrize(
    ("creation_times", "expected"),
    [
        (["2026-07-10T14:23:01"], [0]),
        (["2026-07-10T14:23:05", "2026-07-10T14:23:01"], [4, 0]),
        ([None], [0]),
        ([None, "2026-07-10T14:23:01"], [0, 0]),
    ],
)
def test_start_time_is_offset_from_earliest_recording(creation_times, expected, tmp_path):
    converter = conv.Converter(raw_dir=tmp_path, bids_dir=tmp_path / "out", ffprobe_bin="ffprobe", species="Ovis aries")
    sidecars = []
    for index, creation_time in enumerate(creation_times):
        sidecar = tmp_path / f"sub-multi_ses-1_recording-cam{index}_video.json"
        sidecar.write_text(json.dumps({"RecordingDuration": 1.0, "VideoCodec": "h264"}))
        sidecars.append(sidecar)
        converter._timed_recordings.setdefault("1", []).append((sidecar, creation_time))

    converter.write_start_times()

    written = [json.loads(sidecar.read_text()) for sidecar in sidecars]
    assert [entry["StartTime"] for entry in written] == expected
    assert list(written[0]) == ["RecordingDuration", "StartTime", "VideoCodec"]
