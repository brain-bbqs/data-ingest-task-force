"""What a dandiset holds on the archive, read from the archive's API rather
than from a local copy.

Dispatch uses this to find a project's sessions without downloading the
incoming dandiset, to pick the assets one session's conversion needs, and
to recognize the sessions whose outputs the standardized dandiset already
publishes (see sessions.json's ``context`` and ``outputs``).

Paths here are always dandiset-relative POSIX strings. Globs follow
``glob.glob`` semantics, one path segment at a time, so ``*`` never crosses
a ``/`` and never matches a name starting with ``.``.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import posixpath
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

DANDI_API_URL = "https://api-dandi.emberarchive.org/api"
DANDI_API_KEY_ENV_VAR = "EMBER_DANDI_API_KEY"
PAGE_SIZE = 1000


@dataclass(frozen=True)
class RemoteAsset:
    path: str
    size: int
    modified: str


@dataclass(frozen=True)
class OutputRule:
    """How a session's outputs are named in the standardized dandiset.

    ``pattern`` is searched in the session id. Its named groups fill the
    ``{...}`` fields of ``glob``. A session counts as published when at least
    ``count`` standardized assets match the filled glob.
    """

    pattern: str
    glob: str
    count: int = 1

    def output_glob(self, session_id: str, /) -> str | None:
        match = re.search(self.pattern, session_id)
        if match is None:
            return None
        filled = self.glob.format(**match.groupdict())
        return filled


@dataclass
class RemoteSession:
    """One session on the archive and every asset its conversion needs."""

    session_id: str
    path: str
    assets: list[RemoteAsset] = field(default_factory=list)
    download_paths: list[str] = field(default_factory=list)

    @property
    def size(self) -> int:
        return sum(asset.size for asset in self.assets)

    @property
    def modified(self) -> str:
        """When the newest of the session's assets last changed on the archive."""
        latest = max((asset.modified for asset in self.assets), default="")
        return latest

    def fingerprint(self, *, conversion_hash: str | None) -> str:
        """Changes whenever an input asset or the conversion's code does."""
        digest = hashlib.sha256(f"{conversion_hash}\n".encode())
        for asset in sorted(self.assets, key=lambda asset: asset.path):
            digest.update(f"{asset.path}\0{asset.size}\0{asset.modified}\n".encode())
        fingerprint = digest.hexdigest()
        return fingerprint


def list_assets(dandiset_id: str, /) -> list[RemoteAsset]:
    """Every asset in the draft version of *dandiset_id*, sorted by path.

    The archive's key comes from the same environment variable dandi-cli
    reads, since embargoed dandisets need it even to list.
    """
    headers = {"Accept": "application/json", "User-Agent": "bbqs-dispatch"}
    token = os.environ.get(DANDI_API_KEY_ENV_VAR)
    if token:
        headers["Authorization"] = f"token {token}"
    url = f"{DANDI_API_URL}/dandisets/{dandiset_id}/versions/draft/assets/?page_size={PAGE_SIZE}&order=path"
    assets = []
    while url:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:
            page = json.load(response)
        assets += [
            RemoteAsset(path=item["path"], size=item["size"], modified=item["modified"]) for item in page["results"]
        ]
        url = page.get("next")
    assets.sort(key=lambda asset: asset.path)
    return assets


def match_glob(*, pattern: str, path: str) -> bool:
    pattern_parts = pattern.strip("/").split("/")
    path_parts = path.strip("/").split("/")
    if len(pattern_parts) != len(path_parts):
        return False
    for pattern_part, path_part in zip(pattern_parts, path_parts):
        if path_part.startswith(".") and not pattern_part.startswith("."):
            return False
        if not fnmatch.fnmatchcase(path_part, pattern_part):
            return False
    return True


def directories(assets: list[RemoteAsset], /) -> set[str]:
    """Every folder that holds at least one asset, at any depth."""
    folders = set()
    for asset in assets:
        parts = asset.path.split("/")[:-1]
        folders.update("/".join(parts[: depth + 1]) for depth in range(len(parts)))
    return folders


def is_under(path: str, /, *, folder: str) -> bool:
    return path.startswith(folder.rstrip("/") + "/")


def resolve_context(*, session_path: str, context: list[str]) -> list[str]:
    """Each context glob as a dandiset-relative glob.

    A pattern starting with ``/`` is relative to the dandiset root. Any other
    is relative to the session folder and may climb out of it with ``..``.
    """
    resolved = []
    for pattern in context:
        if pattern.startswith("/"):
            joined = pattern.lstrip("/")
        else:
            joined = posixpath.normpath(posixpath.join(session_path, pattern))
        if joined == ".." or joined.startswith("../"):
            raise ValueError(f"context {pattern!r} of {session_path} climbs out of the dandiset")
        resolved.append(joined)
    return resolved


def session_inputs(
    *, session_path: str, context: list[str], assets: list[RemoteAsset], folders: set[str]
) -> tuple[list[RemoteAsset], list[str]]:
    """The assets one session's conversion reads, and the fewest folder or
    file paths that download exactly those. Folder paths end with ``/``."""
    wanted_folders = {session_path}
    wanted_files = set()
    for pattern in resolve_context(session_path=session_path, context=context):
        wanted_folders.update(folder for folder in folders if match_glob(pattern=pattern, path=folder))
        wanted_files.update(asset.path for asset in assets if match_glob(pattern=pattern, path=asset.path))
    outermost = sorted(
        folder for folder in wanted_folders if not any(is_under(folder, folder=other) for other in wanted_folders)
    )
    loose = sorted(path for path in wanted_files if not any(is_under(path, folder=folder) for folder in outermost))
    selected = [
        asset
        for asset in assets
        if asset.path in loose or any(is_under(asset.path, folder=folder) for folder in outermost)
    ]
    download_paths = [f"{folder}/" for folder in outermost] + loose
    return selected, download_paths


def discover_remote_sessions(
    assets: list[RemoteAsset], /, *, include: list[str], exclude: list[str], context: list[str]
) -> list[RemoteSession]:
    """The archive-side twin of sessions.discover_sessions: folders matched
    by any include glob and no exclude glob, keyed by basename, each with the
    assets its conversion needs."""
    folders = directories(assets)
    matched: dict[str, str] = {}
    for pattern in include:
        for folder in sorted(folders):
            if match_glob(pattern=pattern, path=folder):
                matched[posixpath.basename(folder)] = folder

    def is_excluded(name: str, path: str) -> bool:
        return any(fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(path, pattern) for pattern in exclude)

    sessions = []
    for name, path in sorted(matched.items()):
        if is_excluded(name, path):
            continue
        selected, download_paths = session_inputs(session_path=path, context=context, assets=assets, folders=folders)
        sessions.append(RemoteSession(session_id=name, path=path, assets=selected, download_paths=download_paths))
    return sessions


def published_sessions(session_ids: list[str], /, *, outputs: OutputRule, assets: list[RemoteAsset]) -> set[str]:
    """The sessions whose outputs the standardized dandiset already holds."""
    published = set()
    for session_id in session_ids:
        pattern = outputs.output_glob(session_id)
        if pattern is None:
            continue
        matches = sum(1 for asset in assets if match_glob(pattern=pattern, path=asset.path))
        if matches >= outputs.count:
            published.add(session_id)
    return published


def download_url(*, instance: str, dandiset_id: str, path: str) -> str:
    quoted = urllib.parse.quote(path, safe="/")
    url = f"dandi://{instance}/{dandiset_id}/{quoted}"
    return url
