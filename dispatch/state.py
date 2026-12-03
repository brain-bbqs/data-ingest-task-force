"""Conversion-state manifest: tracks which sessions of a project have already
been converted, and with which revision of the conversion script, so cron runs
only redo work that's actually new.

The manifest lives in the tracking dataset, at ``state/<project key>.json``
("/" becomes "__"), and is committed there whenever it changes. The runner
pushes that dataset to GitHub after every run, so a freshly set up runner
clones its predecessor's manifests rather than starting from nothing.

Manifests used to live at ``<standardized_dir>/.ingest_state.json``, next
to the standardized output. dispatch.py still reads one from there when the
tracking dataset has none yet, so a runner with such a copy keeps its
history. Each converted session records the conversion hash it was
converted with and whether its output was uploaded. ``unconverted`` records
the sessions a lazy run left pending or failed, with a fingerprint of their
inputs and code, so they are retried only once either changes.

That bare filename only works when a project has ``standardized_dir`` to
itself. When two or more projects share a ``standardized_dandiset_id``
(sibling projects of one lab, nested under their own subdirectories --
see registry.py), each needs its own manifest file in that same directory,
or they'd overwrite one another's ``script_sha256`` and
``converted_sessions``. ``manifest_filename`` picks the right name for
either case; dispatch.py is the only caller that knows, from the full
registry, whether a project's standardized_dandiset_id is shared.

``upload_pending`` is set before every upload and cleared only once it
succeeds, so the next run retries an upload that failed, was interrupted,
or was skipped, even when it has nothing new to convert.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

STATE_FILENAME = ".ingest_state.json"


def state_filename(project_key: str, /) -> str:
    """The manifest's filename in the tracking dataset's state/ folder."""
    name = f"{project_key.replace('/', '__')}.json"
    return name


def manifest_filename(project_key: str, *, shared: bool) -> str:
    """The manifest filename for *project_key*.

    Unshared (the common case) keeps the original bare name, so existing
    single-project standardized directories are unaffected. Shared gives
    each project its own file, named after its key ("/" becomes "__" since
    a project key is not a path).
    """
    if not shared:
        return STATE_FILENAME
    return f".ingest_state.{project_key.replace('/', '__')}.json"


@dataclass
class IngestState:
    """In-memory view of a project's manifest."""

    script_sha256: str | None = None
    converted_sessions: dict[str, dict] = field(default_factory=dict)
    last_run_at: str | None = None
    upload_pending: bool = False
    unconverted: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def load(cls, standardized_dir: Path, *, manifest_name: str = STATE_FILENAME) -> "IngestState":
        path = standardized_dir / manifest_name
        if not path.is_file():
            return cls()
        payload = json.loads(path.read_text())
        state = cls(
            script_sha256=payload.get("script_sha256"),
            converted_sessions=payload.get("converted_sessions", {}),
            last_run_at=payload.get("last_run_at"),
            upload_pending=payload.get("upload_pending", False),
            unconverted=payload.get("unconverted", {}),
        )
        # Older manifests kept one hash for every session, and one pending mark for the whole upload.
        for entry in state.converted_sessions.values():
            entry.setdefault("script_sha256", state.script_sha256)
            entry.setdefault("uploaded", not state.upload_pending)
        return state

    @classmethod
    def exists(cls, directory: Path, *, manifest_name: str = STATE_FILENAME) -> bool:
        return (directory / manifest_name).is_file()

    def save(self, standardized_dir: Path, *, manifest_name: str = STATE_FILENAME) -> bool:
        """Write the manifest, returning whether its content changed."""
        path = standardized_dir / manifest_name
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "script_sha256": self.script_sha256,
            "converted_sessions": self.converted_sessions,
            "last_run_at": self.last_run_at,
            "upload_pending": self.upload_pending,
            "unconverted": self.unconverted,
        }
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        changed = not path.is_file() or path.read_text() != text
        if changed:
            path.write_text(text)
        return changed

    def mark_converted(
        self,
        session_id: str,
        *,
        source_path: str,
        converted_at: str | None,
        script_sha256: str | None = None,
        uploaded: bool = False,
        source_fingerprint: str | None = None,
    ) -> None:
        record = {
            "source_path": source_path,
            "converted_at": converted_at,
            "script_sha256": script_sha256,
            "uploaded": uploaded,
        }
        if source_fingerprint is not None:
            record["source_fingerprint"] = source_fingerprint
        self.converted_sessions[session_id] = record
        self.unconverted.pop(session_id, None)

    def mark_uploaded(self) -> None:
        for entry in self.converted_sessions.values():
            entry["uploaded"] = True
        self.upload_pending = False

    def forget_unuploaded(self) -> list[str]:
        """Drop the sessions whose output never reached the archive, so they are converted again."""
        forgotten = sorted(sid for sid, entry in self.converted_sessions.items() if not entry.get("uploaded", True))
        for session_id in forgotten:
            del self.converted_sessions[session_id]
        self.upload_pending = False
        return forgotten

    def needs_conversion(self, session_id: str, /, *, conversion_hash: str | None) -> bool:
        """Whether a session was never converted, or was converted by different code."""
        entry = self.converted_sessions.get(session_id)
        if entry is None:
            return True
        stale = conversion_hash is not None and entry.get("script_sha256") != conversion_hash
        return stale

    def new_sessions(self, discovered_session_ids: list[str]) -> list[str]:
        """Sessions discovered on disk that have no manifest record yet."""
        return [sid for sid in discovered_session_ids if sid not in self.converted_sessions]


def hash_file(path: Path) -> str:
    """sha256 of a single file's contents, used to etag a conversion script."""
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def fingerprint_tree(path: Path, /) -> str:
    """Cheap source-tree fingerprint for detecting added or replaced files.

    Content hashing multi-gigabyte raw sessions every cron pass is too costly.
    Relative paths, sizes, and nanosecond mtimes detect the upload changes this
    opt-in mechanism targets without reading file bodies.
    """

    digest = hashlib.sha256()
    for child in sorted(candidate for candidate in path.rglob("*") if candidate.is_file()):
        stat = child.stat()
        relative = child.relative_to(path).as_posix()
        digest.update(f"{relative}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode())
    return digest.hexdigest()
