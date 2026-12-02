import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # dispatch/

from remote import RemoteAsset  # noqa: E402

import dispatch  # noqa: E402


@pytest.fixture(autouse=True)
def archive(monkeypatch) -> dict[str, list[RemoteAsset]]:
    """The archive as tests see it: dandiset id -> its assets, empty unless a test fills it in.

    Stands in for the archive API, so no test reaches the network.
    """
    dandisets: dict[str, list[RemoteAsset]] = {}
    monkeypatch.setattr(
        dispatch, "list_assets", lambda dandiset_id: sorted(dandisets.get(dandiset_id, []), key=lambda a: a.path)
    )
    return dandisets
