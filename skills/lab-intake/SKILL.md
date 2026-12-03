---
name: lab-intake
description: Normalize a new BRAIN-BBQS lab or project description into a structured intake record before any conversion work starts. Use this first whenever someone asks to set up, add, port, or convert data for a new lab or project in this repository, or pastes a description of lab data such as associated papers, a source-data file tree, metadata, dandiset ids, a target data standard, or prior conversion scripts. Runs before lab-conversion-plan, lab-scaffold, and lab-register.
---

# Lab intake

Turn a free-form description of a new lab's data into a structured intake record, record the request verbatim, and surface what is still missing. This is the first of the new-conversion skills. The chain is lab-intake, then lab-conversion-plan, then lab-scaffold, then lab-register.

Nothing in this skill converts data or writes conversion code. Its products are the started `prompts/` record, the filled intake record, and an honest list of open questions.

## Run settings

The new-conversion skills run only on the most capable model the agent offers, at its highest reasoning effort. A conversion rests on judgment that no validator makes: reading an unfamiliar source tree, mapping it onto a standard, and telling confirmed metadata from a guess. A weaker model or a lower effort produces a conversion that looks complete and is not.

Check this before Step 1, and again at the start of each later skill, since a session can change between them. Read the model and the effort from what the session itself shows, such as its configuration or its status command. Do not go by what you believe you are. Compare the model with the ones the agent lists as available.

A skill cannot change either setting. Only the person can, usually by starting a new session. So when a setting falls short, do no work yet. Name the setting, its value and the required one, say how to change it in this agent, and ask whether to stop or to continue as set. Recommend stopping. Continue only on an explicit answer to do so, and quote that answer into `prompts/initial.md` like any other request. When the session does not show a setting, or whether a more capable model exists, say so and ask the person to confirm it. A run with nobody to ask stops and reports the same.

Subagents are held to the same settings. Do not hand any part of the work to one on a cheaper model or a lower effort.

## Step 1: Record the request verbatim

Every lab directory preserves the prompts that drove its conversion under `labs/<lab>/prompts/` (`labs/kemere/prompts/initial.md` is the fullest example). Start that record now, in the working tree, so it lands with the eventual scaffold.

1. Create `labs/<lab>/prompts/README.md` with a `# Prompts` heading and the standard line "Collection of AI agent prompts given for this conversion."
2. Create `labs/<lab>/prompts/initial.md` containing
   - a `# Session: <short description of this setup>` title,
   - a one-paragraph summary of what the session is doing,
   - a `Skills:` line giving the version of each new-conversion skill in use, read from the `apm.yml` beside its `SKILL.md` (for example `lab-intake 0.1.0`), and for an NWB conversion the `nwb-convert` commit recorded in `apm.lock.yaml`,
   - one `## Request N — <short label>` section per request so far, quoting the request verbatim in `>` blockquotes,
   - a note like `(Attached: <file names> from <origin>.)` after a quote when files were attached.
3. Append each later follow-up as a new `## Request N` section as the session continues. Decisions and corrections from the requester belong here too, quoted, so the record explains the final shape of the lab.

A lab expected to contribute more than one distinct data collection nests one directory per project, so the path becomes `labs/<lab>/<project>/prompts/` (see `labs/suthana/in-lab/`). If the description hints at sibling collections, ask before choosing the flat layout. Renaming later means churn across the dispatch registry and CI.

A new collection with the same source structure as one the lab already converts is a new dataset, not a new project, even when its sessions hold a different mix of data types. Record it as a dataset of the existing codebase: the converter is extended to convert whatever each session holds, and the dataset gets its own config and dispatch entry. Do not scaffold a sibling directory with a copy of the converter (Sanes precedent: R34 and SSA GT share `labs/sanes/`). A collection with a different source layout can also join the existing codebase as a dataset, when its output follows the same conventions and the converter gains a reader for the new layout beside the old one (Sanes precedent: BIG_ARENA_2024_12's `sync.csv` manifest layout has no `idx_*` chunks).

## Step 2: Extract the facts

Fill in `references/intake-template.md` with everything the description answers. Read any attached papers, trees, metadata files, and scripts before filling it in. Paste source-data trees verbatim rather than paraphrasing them.

Rules while filling it in:

- Do not guess. A field the description does not answer stays open.
- Say which sources were actually read. Try the archive first: `https://api-dandi.emberarchive.org/api/dandisets/<id>/versions/draft/assets/?page_size=1000` lists every path and size, and `/api/assets/<asset_id>/download/` fetches a file. When it answers, read the deposit's own README, manifest and metadata tables in full, and open one small file of every other kind. When it does not, the pasted tree is the only view of the data. Never describe the dandiset as inspected when it was not.
- Before recording metadata as not supplied, search for the collection by name. A public dataset card or a preprint often states strain, sex, synchronization and license (Talmo: the Hugging Face cards answered most of the metadata questions, and the requester had to ask for that search). Cite the source of each such value in `config.yaml`, and say which sources the sandbox could not reach.
- Check identifier counts against any count the lab states. A label that looks like an ID can carry a second field (Talmo's track names are `<animal ID>_<tail marks>`, so 15 distinct names were 9 animals).
- For an existing lab or registered dataset, compare the supplied tree and synchronization metadata against actual reader and session-discovery assumptions. Shared modality names or an existing dispatch entry do not prove support for the source layout. Record mismatches for the plan before changing code.
- Sanity-check file sizes against durations, rates and channel counts before trusting a file's role. A `.rec` far too small for its channel count at its sampling rate is how the Zhang intake found that the upload held only the sync stream, not the ephys.
- A value needed to keep work moving but not confirmed by the lab gets the house marker `PROVISIONAL`, with a note of what would confirm it. The marker must survive into whatever file the value lands in later, so nobody mistakes a placeholder for real metadata. `labs/inman/code/config.yaml` shows the pattern.
- Record who authored any prior conversion code, what form it is in (scripts, or a notebook), and whether it should be ported verbatim as provenance or improved on the way in. Original authors are credited in the lab README (see `labs/shepherd/README.md`), and the port mode changes how lab-scaffold treats the files.
- Distinguish an incomplete upload from a malformed session. Record which modalities each session currently has, whether known sessions are expected to gain files later, and whether those additions land in the same session directory. Chang showed why this is operational, not just descriptive: a converter can be additive while dispatch still misses later files unless registration tracks source changes.

The filled record itself is a working document for this session. It is not committed as a separate file. Its facts get folded into the lab's READMEs and `config.yaml` by lab-scaffold, while `prompts/initial.md` preserves the verbatim inputs.

## Step 3: Gap check

Compare the filled record against the "Minimum to proceed" checklist at the bottom of the template, then split what is missing into two lists.

- Blocking. The conversion plan cannot be drafted without it. Examples: no source tree at all, no idea what the recordings contain, no species.
- Deferrable. Work proceeds with a `PROVISIONAL` placeholder or an open question. Examples: unassigned dandiset ids, exact session start times, electrode coordinates, unconfirmed institution.

## Step 4: Deliver

Present the filled intake record and a numbered list of open questions, blocking ones first. If nothing blocks, continue with the lab-conversion-plan skill. If something blocks, stop and ask. When answers arrive, quote them into `prompts/initial.md` like any other request.

## Closing step

At the end, if `../suggest-skill-fixes/SKILL.md` exists relative to this skill's directory, follow it. It applies whenever this run showed the skill's guidance to be wrong, stale or incomplete, or a strategy worked out better than the one recommended here. "Changing the skills" in `AGENTS.md` decides what lands and who signs off.
