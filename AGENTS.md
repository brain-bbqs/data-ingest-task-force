# Agent instructions

Instructions for AI coding agents working in this repository, whatever the tool (Claude Code, Codex, or others). `CLAUDE.md` is a symlink to this file, so Claude Code loads the same instructions natively.

## Commits and PRs

- Always run `pre-commit` before committing and pushing changes
- Always link PRs to issues when possible
- PR titles should be human-readable and in the past tense. They should NOT use conventional commit style.
- Keep PR descriptions as short and concise as possible: the fewest words that describe the change accurately
- End every PR description with a `<details>` dropdown holding the prompts that asked for the work, quoted verbatim and in order: the original request first, then each follow-up as the branch grows. The prose above it stays a description of the change, not of the conversation
- Every commit must include a `Co-Authored-By` trailer identifying your tool name and version and your underlying model and version. Format (replace all `<…>` placeholders with actual values): `Co-Authored-By: <Tool> <tool-version> / <Model> <model-version> <noreply@vendor-domain>`

## Code style

- Require keyword-only arguments `(*, ...)` for multi-input functions. For any function with exactly one caller-supplied parameter (excluding `self` and `cls`), require positional-only usage with the `/` designator.
- Always add new imports at the top of the file. The only exception is when a local import is needed to avoid a circular dependency.
- For external dependencies, use the full module import style (e.g., `import xyz; xyz.abc`) rather than `from xyz import abc`.
- For internal imports, always use relative style (e.g., `from .foo import bar`).
- Prefer assigning return values to named locals before `return` when this improves readability and debugger breakpoint placement.
- Avoid excessive em-dashes, colons, and semicolons in written text such as documentation. Prefer breaking into separate, shorter sentences instead.
- Favor defining one-word names for CLI flags, then map those onto longer, more explicit keyword arguments at the API level.
- Keep inline comments sparse. Only explain non-obvious "why", not "what" the code does. Prefer self-documenting code and clear names over narration; do not annotate routine logic.

## Tests

- To the best of your ability, ensure tests are passing before pushing
- Follow assertion style: actual on left, expected on right
- Always mark AI-generated tests with the `ai_generated` pytest marker
- Use `pytest.mark.parametrize` wherever appropriate to reduce duplication in test cases
- Keep committed fixtures and expected output to a handful of sessions, subjects and table rows. Use only as many as it takes to show the repeated structure and each distinct case. When a converter reads a large lab table, give the tests a cut-down copy holding just the rows the mock sessions need, not the production table

## Skills

- This repository's own skills are tracked under `skills/`, one directory per skill, in the open [Agent Skills](https://agentskills.io) format: a `SKILL.md` with `name` and `description` frontmatter, an `apm.yml` manifest beside it, plus a `references/` directory where needed.
- Agents read installed copies from `.agents/skills/` (Codex and others) and `.claude/skills/` (Claude Code). Both are generated and ignored by git. A fresh clone has neither until you run `apm install --frozen` (get the tool with `pip install apm-cli`). That restores the five skills and the external skills from `apm.lock.yaml` into both places. If the install fails, report it rather than claiming the skills were loaded.
- Without the install, any tool can still read the `SKILL.md` under `skills/` whose description matches the task and follow it, loading its reference files when it says to.
- All of `.claude/` is ignored. A file that must be shared from there, such as project settings, needs the ignore rule narrowed first.
- When a task matches a skill's description, read its `SKILL.md` and follow it, even if automatic skill discovery did not surface it.
- Edit skills only under `skills/`, never the installed copies. The lockfile records a hash of every installed file, so after any edit under `skills/` run `apm install` and commit the refreshed `apm.lock.yaml` with it. CI fails when the two disagree.
- `.claude-plugin/marketplace.json` also publishes the five skills as the `lab-conversion` plugin of the `data-ingest-task-force` marketplace, straight from `skills/`. Other checkouts get them with `/plugin marketplace add brain-bbqs/data-ingest-task-force` and then `/plugin install lab-conversion@data-ingest-task-force`. The plugin carries no version of its own, so it follows the commits of this repository.

### Skill versions

- Every skill is its own [APM](https://microsoft.github.io/apm/) package. `skills/<name>/apm.yml` declares its `name` (the directory name) and `version: "MAJOR.MINOR.PATCH"`. This is the only place a skill's version lives, and APM records it in `apm.lock.yaml`.
- Whoever changes a skill's procedure or bundled reference files bumps its `apm.yml` version in the same commit. Use MINOR for a changed or added step or section, PATCH for a clarification that changes nothing a run does, and MAJOR when a conversion in progress must change how it uses the skill. Typo and pure wording fixes do not bump.
- Counting starts at the first merge. A new skill stays at `0.1.0` while its introducing pull request is open.
- Each `apm.yml` also carries a one-line `description` of at most 100 characters written for people (not a copy of the `SKILL.md` description), `author` (the people who contributed significantly, crediting agent-written commits to the person whose pull request they came in), `license`, `type: skill`, and `dependencies` only for skills its procedure requires. A sibling is `{path: ../<skill>}`. An external skill is `{git: <owner>/<repo>, path: <dir>, ref: <full commit SHA>}`. Both go under `apm:`. Keep `version`, `author` and `license` out of the `SKILL.md` frontmatter. Changing this metadata alone does not bump the version. Adding or removing a dependency is a PATCH bump.- A new skill also needs an entry in the root `apm.yml`.
- The skills are MIT licensed, as the root `LICENSE` and each `apm.yml` say.

### The new-conversion skills

Setting up a new lab or project runs through these skills, in order:

1. `lab-intake` normalizes the provided description (papers, source-data tree, metadata, target standard, dandiset ids, prior scripts) into a structured intake record, and starts the verbatim prompt record under `labs/<lab>/prompts/`.
2. `lab-conversion-plan` pins down the requester's data-standard decision (NWB, or BIDS BEP047) and drafts the source-to-output mapping plus an example of how the expected output appears, for sign-off before any code is written. The requester owns the strategy. The plan exists so the scripts get written correctly.
3. `lab-scaffold` builds the self-contained `labs/<lab>/` codebase following the established layout.
4. `lab-register` wires the lab into the dispatch registries, CI, and the READMEs.
5. `lab-lessons` closes the loop: what the conversion taught gets generalized back into these skills, with strategy-level changes marked for the requester's sign-off. The skill set is expected to improve with every conversion.

The top-level `README.md` section "Starting a new conversion" holds the default prompt developers use to kick this off.

### External skills

- `nwb-convert` comes from [catalystneuro/claude-skills](https://github.com/catalystneuro/claude-skills). The root `apm.yml` pins it to a full commit SHA, and `apm install --frozen` installs it to `.agents/skills/nwb-convert`. It carries deep NWB conversion know-how (NeuroConv and PyNWB usage, data inspection, synchronization, metadata phases).
- `suggest-skill-fixes` comes from [con/skills](https://github.com/con/skills), pinned the same way in `skills/lab-lessons/apm.yml`. `lab-lessons` reads it for the generic step of spotting where a skill fell short. It installs with `lab-lessons` and is never invoked directly.
- To move to a newer upstream commit, edit the `ref` in that `apm.yml` and run `apm install`. Commit the manifest and `apm.lock.yaml` deliberately, on their own or as part of closing out a conversion, not as a stowaway in an unrelated commit.
- External skills are guidance, not authority. Where nwb-convert's instructions differ from this repository's conventions (for example, it builds standalone pip-installable repos, while conversions here live in `labs/<lab>/`), this file and the lab skills win.
