"""Check that every skill under skills/ is a well-formed APM package and is published.

The rules are the ones under "Skill versions" in AGENTS.md.
"""

import json
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST_ONLY_FIELDS = ("version", "author", "license")


def _read_frontmatter(skill_file: pathlib.Path, /) -> dict:
    parts = skill_file.read_text().split("---\n", maxsplit=2)
    frontmatter = yaml.safe_load(parts[1]) if len(parts) == 3 and parts[0] == "" else None
    return frontmatter if isinstance(frontmatter, dict) else {}


def _check_skill(skill_directory: pathlib.Path, /) -> list[str]:
    name = skill_directory.name
    manifest_file = skill_directory / "apm.yml"
    if not manifest_file.is_file():
        return [f"{name}: missing apm.yml"]
    manifest = yaml.safe_load(manifest_file.read_text())
    frontmatter = _read_frontmatter(skill_directory / "SKILL.md")

    errors = []
    if manifest.get("name") != name:
        errors.append("apm.yml name must equal the directory name")
    if frontmatter.get("name") != name:
        errors.append("SKILL.md name must equal the directory name")
    version = manifest.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        errors.append(f'apm.yml version must be a quoted "MAJOR.MINOR.PATCH" string, got {version!r}')
    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip() or "\n" in description or len(description) > 100:
        errors.append("apm.yml description must be one line of at most 100 characters")
    elif description.strip() == str(frontmatter.get("description", "")).strip():
        errors.append("apm.yml description must not copy the SKILL.md description")
    for field in ("author", "license"):
        if not isinstance(manifest.get(field), str) or not manifest[field].strip():
            errors.append(f"apm.yml {field} must be a non-empty string")
    if manifest.get("type") != "skill":
        errors.append("apm.yml type must be skill")
    for dependency in (manifest.get("dependencies") or {}).get("apm") or []:
        dependency = dependency if isinstance(dependency, dict) else {}
        path = dependency.get("path", "")
        is_pinned_external = "git" in dependency and re.fullmatch(r"[0-9a-f]{40}", str(dependency.get("ref", "")))
        is_sibling = (
            "git" not in dependency and path.startswith("../") and (skill_directory / path / "apm.yml").is_file()
        )
        if not (is_pinned_external or is_sibling):
            errors.append(
                f"apm.yml dependency {dependency!r} must be path: ../<skill> or a git source with a full SHA ref"
            )
    metadata = frontmatter.get("metadata") if isinstance(frontmatter.get("metadata"), dict) else {}
    for field in MANIFEST_ONLY_FIELDS:
        if field in frontmatter or field in metadata:
            errors.append(f"SKILL.md frontmatter must not carry {field}, it belongs in apm.yml")
    return [f"{name}: {error}" for error in errors]


def main() -> int:
    skill_directories = sorted(path.parent for path in (ROOT / "skills").glob("*/SKILL.md"))
    errors = [error for skill_directory in skill_directories for error in _check_skill(skill_directory)]

    names = {skill_directory.name for skill_directory in skill_directories}
    root_manifest = yaml.safe_load((ROOT / "apm.yml").read_text())
    installed = {
        pathlib.PurePosixPath(dependency["path"]).name
        for dependency in root_manifest["dependencies"]["apm"]
        if "git" not in dependency
    }
    if installed != names:
        errors.append(f"apm.yml installs {sorted(installed)}, skills/ holds {sorted(names)}")

    marketplace = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    published = set()
    for plugin in marketplace["plugins"]:
        plugin_root = ROOT / plugin["source"]
        for entry in plugin.get("skills", ["./skills"]):
            scanned = plugin_root / entry
            found = [scanned] if (scanned / "SKILL.md").is_file() else [p.parent for p in scanned.glob("*/SKILL.md")]
            published.update(path.resolve().name for path in found)
    if published != names:
        errors.append(f"marketplace.json publishes {sorted(published)}, skills/ holds {sorted(names)}")

    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
