"""Per-project session discovery spec (dispatch/sessions.json).

Entries are keyed by the project key registry.Project.key builds: the lab
name for a lab with a single project ("kemere"), "<lab>/<project>" for a lab
running several ("suthana/in-lab").

Kept separate from projects.json's dandiset/command config because
discovering "what counts as a session" doesn't reduce to a single glob in
general -- a project may need multiple include patterns (several raw
subtrees) and exclusions (stray non-session directories), and that shape can
evolve independently of its dandiset ids or conversion command.
"""

from __future__ import annotations

import fnmatch
import glob
import json
from dataclasses import dataclass, field
from pathlib import Path

from remote import OutputRule


class SessionSpecError(ValueError):
    pass


@dataclass
class SessionSpec:
    """Which folders are sessions, plus what a lazy run needs to treat each alone.

    ``context`` globs name the inputs a session's conversion reads outside
    its own folder. ``outputs`` rules recognize a session already published
    in the standardized dandiset. ``seed`` globs name standardized files a
    conversion merges into rather than rewrites, fetched before it runs.
    """

    include: list[str]
    exclude: list[str] = field(default_factory=list)
    context: list[str] = field(default_factory=list)
    outputs: list[OutputRule] = field(default_factory=list)
    seed: list[str] = field(default_factory=list)


def load_session_specs(path: Path) -> dict[str, SessionSpec]:
    payload = json.loads(path.read_text()) or {}
    raw_labs = payload.get("labs", {})
    if not raw_labs:
        raise SessionSpecError(f"{path} defines no labs")

    specs: dict[str, SessionSpec] = {}
    for project_key, raw in raw_labs.items():
        include = raw.get("include")
        if not include or not isinstance(include, list):
            raise SessionSpecError(f"sessions.json entry for {project_key!r} needs a non-empty 'include' list")
        outputs = [
            OutputRule(pattern=rule["pattern"], glob=rule["glob"], count=rule.get("count", 1))
            for rule in raw.get("outputs", [])
        ]
        specs[project_key] = SessionSpec(
            include=list(include),
            exclude=list(raw.get("exclude", [])),
            context=list(raw.get("context", [])),
            outputs=outputs,
            seed=list(raw.get("seed", [])),
        )
    return specs


def discover_sessions(incoming_dir: Path, spec: SessionSpec) -> list[Path]:
    """Session directories matched by any of spec.include and none of
    spec.exclude. A session is a directory (stray files alongside them are
    ignored); the session id is its basename (Path.name).

    Exclude patterns are matched against either the basename or the path
    relative to incoming_dir, so a project can exclude by name ("*-ignore*")
    or by location ("sourcedata/raw/tmp-*").
    """
    matched: dict[str, Path] = {}
    for pattern in spec.include:
        for match in glob.glob(str(incoming_dir / pattern)):
            path = Path(match)
            if path.is_dir():
                matched[path.name] = path

    def is_excluded(name: str, path: Path) -> bool:
        relative = path.relative_to(incoming_dir).as_posix()
        return any(fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(relative, pat) for pat in spec.exclude)

    return sorted((p for name, p in matched.items() if not is_excluded(name, p)), key=lambda p: p.name)
