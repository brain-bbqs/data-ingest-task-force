# dispatch

Cron entrypoint for the `ember-incoming` → `ember-standardized` ingest pipeline, invoked on a schedule by the self-hosted runner in [`data-ingest-runner`](https://github.com/CodyCBakerPhD/data-ingest-runner) (see that repo's `.github/workflows/cron_ingest.yml`).
It is repo-level infra, not a lab — it doesn't do any conversion itself, it just drives each registered project's own conversion script.

## What one run does, per registered project

Dispatch never downloads a whole incoming dandiset. It works from the archive's asset listing and holds at most one session's data on the runner at a time.

1. List the incoming dandiset's assets through the archive API (`remote.py`) and find its sessions there, with `sessions.json`'s globs applied to the listed folders exactly as they would be on disk. Each session's inputs are its own folder plus any `context` globs (siblings the converter reads, such as Zhang's date-level `Videos/`).
2. Load the project's manifest from the tracking dataset (`state/<project key>.json`, see "Tracking dataset" below). A manifest still at the older location, `<ember-standardized>/<standardized_dandiset_id>/.ingest_state.json`, is adopted from there. With neither, as on a freshly set up runner, the manifest is rebuilt from the standardized dandiset's asset listing. Each session matching one of the project's `outputs` rules counts as converted by the current code, so published work is never redone. A project with no `outputs` rule starts with every session unconverted.
3. Pick the sessions to convert. These are the ones never converted (newest first, by when their assets last changed on the archive), then those converted by different code. "Code" covers the conversion script and every repository file `convert_command` names as `{repo_root}/...`, such as a batch driver or a config (sha256, recorded per session). A session an earlier run left pending or failed is skipped until its inputs or the code change. `--limit <n>` caps how many are converted per project this run.
4. For each picked session, in turn:
   1. Empty the local incoming copy, check that the disk has room for the session, and `dandi download --preserve-tree` just its input folders and files into `<ember-incoming>/<incoming_dandiset_id>/`. Files matching the project's `seed` globs are also fetched from the standardized dandiset, for converters that merge into them (Talmo's `participants.tsv`).
   2. Run the lab's conversion command over that one-session tree, writing into `<ember-standardized>/<standardized_dandiset_id>/`. `overwrite_flag` is appended when the session is being reconverted after a code change.
      If the project names a `container_image`, this step runs inside it (through Apptainer) instead of directly on the runner host. The image holds only the lab's runtime environment (e.g. FFmpeg for Kemere), not the code or data, which are bind-mounted in at run time from the same host paths. Otherwise it runs directly on the runner host, which must then already have whatever the conversion script needs installed.
      A command can report a session it couldn't convert through the `{results}` placeholder. That is a JSON file of `{"pending": {session_id: reason}, "failed": {session_id: reason}}`, keyed by the same session ids `sessions.json` discovers. `pending` sessions are waiting on inputs not uploaded yet. They are logged as a warning and the run still passes. `failed` sessions fail the project once every other session has been tried. Either kind is recorded with a fingerprint of its inputs and code, so it is not downloaded again until one changes. A nonzero exit without a results file fails the whole project, since a broken converter would fail every session alike.
   3. `dandi upload` the standardized directory, also inside `--dandi-image`. Dispatch first fetches just that dandiset's `dandiset.yaml`, since `dandi upload` needs one on disk to know where it is uploading. The manifest marks the session as not yet uploaded before the upload starts, and clears the mark only once `dandi upload` exits cleanly.
   4. Delete the local incoming and standardized copies.

An upload that failed or was skipped with `--skip-upload` leaves its output on disk, and the next run uploads it before converting anything else. If that output is gone, as on a new runner, the sessions it held are converted again. A project whose output keeps failing validation fails every run until it is fixed.

`--skip-download` keeps the older whole-dandiset mode for a full local copy already in `--incoming-root`. Sessions are found on disk, every new session is converted in one invocation of the conversion command, and the output is uploaded once. Nothing local is deleted in that mode.

Every external tool dispatch drives runs in a container, not directly on the runner host — downloads and uploads in `--dandi-image` (default: this repo's own `dispatch/containers/dandi.Dockerfile`, published as `ghcr.io/brain-bbqs/dandi-cli`), conversions in the project's own `container_image`. The runner host itself needs `python3` (to run `dispatch.py` — see the top-level docstring for why that part stays native), `apptainer`, `git-annex`, `datalad`, `datalad-container`, and `con-duct`.

Every dandi invocation also sets `DANDI_CACHE=ignore`, disabling dandi-cli's on-disk checksum cache: it buys nothing here, since every `--dandi-image` container starts from a fresh environment anyway, and a fresh cache dir has a known joblib race that can fail an upload outright (`failed to compute digest: ... func_code.py`).

Each project needs one entry in `projects.json` (dandiset ids, conversion command) and one in `sessions.json` (how to discover its sessions) — see each file for the field reference, and the Kemere entries as a worked example.
Most labs contribute a single project and are keyed by the lab name alone. A lab running several data collections names each one with the optional `project` field, and the pair keys it everywhere dispatch refers to it (`--only`, `sessions.json`, log lines): `suthana/in-lab`.

Sibling projects of one lab may point at the same `incoming_dandiset_id` and/or `standardized_dandiset_id` — nest each one under its own subdirectory (a `convert_command`'s `{incoming_dir}`/`{standardized_dir}` tokens, and a matching `sessions.json` include glob) rather than the dandiset root, so their raw and standardized data don't collide. Only the project key (`lab`, or `lab/project`) has to stay unique; dispatch gives each project sharing a `standardized_dandiset_id` its own conversion-state manifest, so their "what's already been converted" records don't collide either (see `state.py`'s `manifest_filename`).

## Layout

```
dispatch/
  dispatch.py       CLI entrypoint / orchestration (run this)
  registry.py       Loads + validates projects.json
  sessions.py        Loads + validates sessions.json, discovers sessions on disk
  remote.py          Asset listings from the archive API: sessions, their inputs, published outputs
  state.py           Per-project manifest read/write (kept in the tracking dataset)
  projects.json      The project registry: dandiset ids + conversion command, one entry per project
  sessions.json       The session-discovery registry: one entry per project
  schemas/           JSON Schemas for both registry files (editor validation, see below)
  tracking.py        The tracking dataset: container images and run records (see below)
  images.py          Resolves an image tag to the digest it currently points at
  record_run.py      Runs a conversion inside its container and writes its output manifest
  commands.py        The one subprocess runner, honoring --dry-run
  containers/        dandi.Dockerfile -- the portable dandi CLI runtime the
                       download/upload steps run inside (see container_images.yml)
  envs/              Python env declaration (pytest) for dispatch.py itself
  tests/             Unit tests (no DANDI/network access needed)
```

`sessions.json` is deliberately a separate file from `projects.json`.
Session discovery doesn't reduce to a single glob in general — a project may need several raw subtrees (multiple `include` patterns) or exclusions (stray non-session directories) — and that shape can evolve independently of its dandiset ids or conversion command.

### `projects.json` fields

| Field | Meaning |
| --- | --- |
| `lab` | Must match the `labs/<lab>/` directory. Alone, it is also the project's `sessions.json` key and `--only` value; with `project` set, that key becomes `<lab>/<project>`. |
| `project` | Optional project name, for a lab contributing more than one data collection (e.g. `in-lab`). Must match the `labs/<lab>/<project>/` directory, unless one lab codebase converts several datasets. Then it names the dataset, and `script_path` and `convert_command` point at that shared code (Sanes). Omit for a lab with a single project. |
| `incoming_dandiset_id` | Six-digit dandiset id on the ember archive holding the raw upload. |
| `standardized_dandiset_id` | Six-digit dandiset id the converted/standardized output is uploaded to. May equal `incoming_dandiset_id` if raw and standardized data share one dandiset (as with Kemere). |
| `script_path` | Path (repo-root-relative) to the conversion script, hashed to detect when it changes. |
| `convert_command` | Argv list to run the conversion. Tokens may use `{repo_root}`, `{incoming_dir}`, `{standardized_dir}`, `{results}` (see below), plus any key from `metadata` (e.g. `{species}`) — rarely needed, since `metadata` entries are auto-appended as flags (see below); only reach for a placeholder when a value needs to land somewhere other than a trailing flag. |
| `overwrite_flag` | Optional single flag appended to `convert_command` when `script_path`'s hash has changed, so the script reprocesses sessions it would otherwise skip. |
| `track_source_changes` | Optional boolean, default `false`. When enabled, files below known session directories are fingerprinted by relative path, size, and modification time, and a changed session is scheduled again. Use for partial sessions expected to gain modalities later. |
| `container_image` | Optional image (e.g. `ghcr.io/brain-bbqs/kemere-r34da059514-ingest:latest`) to run `convert_command` inside (through Apptainer), rather than directly on the runner host. Holds only the lab's runtime environment — code and data are bind-mounted in at run time, not baked into the image. Must be public and provide `python3`, which runs `record_run.py` around the conversion. Omit to run directly on the host. |
| `upload_validation` | Optional, one of `require` (the default), `ignore` or `skip`, passed straight to `dandi upload --validation` when it is not `require`. `require` refuses to upload output that fails DANDI validation. dandi gates each file on its own, though, so the files that pass still upload. A video an NWB file references as external is uploaded even when that NWB is refused. The run then fails, and the next run retries the upload (step 4.3). `ignore` still validates and logs the errors, then uploads anyway. Under `ignore` or `skip`, dispatch first runs `dandi validate` as its own recorded step, so the full report is kept in the tracking dataset as `records/<project>/<stamp>-validate/`. `skip` does not validate at all. Set it only for a project knowingly publishing output that does not validate yet, and record why below. |
| `metadata` | Optional object of project-wide string values (e.g. `{"species": "Ovis aries"}`). Each entry is automatically appended to `convert_command` as its own `--<key> <value>` flag (underscores in the key become dashes) — a lab's own command template doesn't need to name it. Keys may not reuse the reserved `repo_root`/`incoming_dir`/`standardized_dir`/`results` placeholder names. |

### `sessions.json` fields

Keyed by project key, under a top-level `"labs"` object — the `lab` name alone, or `<lab>/<project>` when that `projects.json` entry also sets `project`. Each entry has:

| Field | Meaning |
| --- | --- |
| `include` | Non-empty list of globs (relative to the incoming project dir) whose directory matches are sessions. Matches from all patterns are unioned; only directories count (stray files alongside them are ignored). |
| `exclude` | Optional list of globs to drop from that union, matched against either the session's basename or its path relative to the incoming project dir. |
| `context` | Optional list of globs naming inputs the converter reads outside the session folder, downloaded along with it. Each is relative to the session folder (`../Videos`) or, starting with `/`, to the dandiset root. A matched folder is downloaded whole. |
| `outputs` | Optional list of rules recognizing a session already published in the standardized dandiset, used only to rebuild a missing manifest. `pattern` is a regular expression searched in the session id. Its named groups fill the `{...}` fields of `glob`, matched against standardized asset paths. The session counts as published once `count` (default 1) assets match. |
| `seed` | Optional list of globs over standardized asset paths that the converter merges into rather than rewrites, such as BIDS `participants.tsv`. They are downloaded into the output before each session converts, so a one-session run does not shrink them. |

A session's id is its directory's basename.

When adding a project, read its converter for any file it opens outside the session folder, and list it under `context`. Otherwise a one-session download misses it. Write an `outputs` rule whenever the output names follow from the session id, and check it against the published dandiset.

### Schemas, and editing the registry outside this repo

Both files carry a `"$schema"` pointer (`dispatch/schemas/projects.schema.json` / `sessions.schema.json`) so editors with JSON Schema support (VS Code's built-in one, for example) give inline validation and autocomplete while you edit — required fields, the six-digit dandiset id pattern, unknown-field typos, etc.
`dispatch/tests/test_schema.py` validates the committed files against these schemas in CI, and exercises each schema against a few known-bad shapes so a schema edit that silently stops catching something gets caught too.

`dispatch.py --registry`/`--sessions` accept any path, not just these committed files — a self-hosted runner can point them at a `projects.json`/`sessions.json` living outside the repo (e.g. on the runner host) so the registry can be edited without a commit/PR.
See `data-ingest-runner`'s README (`REGISTRY_PATH`/`SESSIONS_PATH`) for how the cron workflow wires that up.
A relative `"$schema"` pointer only resolves for editors when the file is opened from its committed location in this repo, so an externally-hosted copy should either point `"$schema"` at this repo's raw GitHub URL for the schema file, or drop it — dispatch.py itself doesn't require or read `"$schema"`.

## Running it

```bash
pip install "./dispatch/envs"

python3 dispatch/dispatch.py --dry-run   # or drop --dry-run to actually run
```

`--incoming-root`/`--standardized-root` default to `ember-incoming`/`ember-standardized` siblings of `--repo-root`, created as needed — no path required for the common case. Pass them explicitly to put the data somewhere else. Whatever is supplied or defaulted is always resolved to an absolute path before use (a relative one would reach `APPTAINER_BIND` as a relative host path). `--tracking` likewise defaults to an `ember-tracking` sibling, which must already be a clone of the tracking dataset (see below) for anything but `--dry-run`.

Useful flags: `--only <project key>` (repeatable, restrict to specific projects — a lab name, or `<lab>/<project>`), `--limit <n>` (convert at most `n` sessions per project, newest first), `--skip-download` (convert a full local copy in one pass instead), `--skip-upload`, `--dry-run` (log every action, touch nothing), `--repo-root` (defaults to this checkout), `--registry` (defaults to `dispatch/projects.json`), `--sessions` (defaults to `dispatch/sessions.json`), `--dandi-image` (defaults to `ghcr.io/brain-bbqs/dandi-cli:latest`, this repo's own `dispatch/containers/dandi.Dockerfile`), `--tracking` (defaults to `ember-tracking`).

A run is safe to repeat: with nothing new and an unchanged conversion script, every project costs two asset listings and nothing else. The only exception is a project whose last upload never succeeded, which retries it.

Projects and their sessions are processed one at a time. The disk must hold one session's inputs plus its output, which for Zhang is a recording's videos twice unless the incoming and standardized roots share a filesystem (the converter then hard-links them). A session larger than the free space is skipped and fails the project.

## Tracking dataset

Every container image and every conversion and upload is tracked in a DataLad dataset, [`data-ingest-runner-tracking`](https://github.com/brain-bbqs/data-ingest-runner-tracking), cloned once on the runner (`--tracking`, an `ember-tracking` sibling of the checkout by default). See `tracking.py` for the details.

- **Images.** Each image tag is resolved to the digest it points at every run. When that digest is new, `datalad containers-add` builds `envs/<image name>.sif` from the digest-pinned `docker://` URL, so an image change is its own commit. The `.sif` files are annexed and stay on the runner. Only git history goes to GitHub, and the pinned URL (`datalad.containers.<name>.updateurl`) rebuilds any image on a fresh clone.
- **Runs.** Conversions and uploads run through `datalad containers-run` with the call format `duct --fail-time 0 apptainer exec --cleanenv {img} {cmd}`. Each lands as one commit holding `records/<project key>/<UTC stamp>-<convert|upload>/`, with `context.json` (project, dandisets, pinned image, task-force commit, sessions), con-duct's `info.json`, `usage.jsonl`, `stdout`, and `stderr`, and for conversions `manifest.json` (every output file written, with its sha256, from `record_run.py`). A failed step is saved too, with `(failed)` in its commit message.
- **State.** Each project's manifest, `state/<project key>.json` (`/` becomes `__`), is committed to git whenever it changes. A `state/.gitattributes` keeps it out of the annex, so it reaches GitHub, and a new runner's clone starts from it.
- **Push.** Dispatch only commits. The runner workflow pushes the dataset's git history to GitHub after each run.

Downloads aren't recorded as steps of their own. Each conversion's `context.json` lists the paths downloaded for it.

## Credentials

`dispatch.py` does not manage DANDI or container-registry credentials itself:

- `dandi` runs only inside `--dandi-image`, never on the bare runner host, so its credentials come entirely from an env var already present in dispatch's own environment (e.g. set by the calling workflow — see `data-ingest-runner`'s README). The var is `EMBER_DANDI_API_KEY`, named by dandi-cli's own convention (not this script's): the instance name, upper-cased, `-` → `_`, suffixed `_API_KEY` (see `DANDI_API_KEY_ENV_VAR`) — there is no generic `DANDI_API_KEY` that authenticates every instance. Dispatch forwards that variable into every container it starts through the environment only (as `APPTAINERENV_EMBER_DANDI_API_KEY`, which survives `--cleanenv`), never as a literal value on an argv. This same key is also forwarded into a project's `container_image` when one's set, so a lab's conversion step can use it too, without the secret ever appearing in a logged command line or a tracking-dataset run record;
- container images, which dispatch resolves and pulls anonymously. Every image it names, `--dandi-image` or a project's `container_image`, must be public (GHCR packages default to private).

## Adding a project

1. Add an entry to `projects.json` (see the field reference above). Set `project` if the lab already has, or will have, more than one. If the project publishes a container image (see its own `containers/<name>.Dockerfile` and `.github/workflows/container_images.yml`), set `container_image` to it so the conversion step doesn't need its runtime dependencies installed directly on the runner host.
2. Add a matching entry (same project key) to `sessions.json` describing how to discover its sessions.
3. Make sure `convert_command` uses `{repo_root}` / `{incoming_dir}` / `{standardized_dir}` to reach the right paths.
4. If reprocessing on a script change should pass a flag (like Kemere's `--overwrite`), set `overwrite_flag`; otherwise the script's own default behavior on already-existing output applies.

Note: Chang's registration (incoming `000517`, standardized `000556`) runs
`labs/chang/code/convert_raw_to_bids.py` over the whole incoming
`sourcedata/raw` tree. Its two session globs cover date/dyad directories both
at the raw root and one task directory below it. Sessions may contain video,
events, or both. `track_source_changes` is enabled so an already converted
session is scheduled again when later uploads add or replace files beneath its
source directory; unchanged projects retain the default session-id-only
tracking. The command adds missing media without recopying unchanged AVIs and
regenerates events from all JSON currently present. It is ready for a real cron
run after `ghcr.io/brain-bbqs/chang-u01da063534-ingest:latest` is first
published on merge. Output metadata still marked provisional is tracked in
[`labs/chang/OPEN_QUESTIONS.md`](../labs/chang/OPEN_QUESTIONS.md).

Note: Kemere's `incoming_dandiset_id` in `projects.json` is still a placeholder (`000477`) — fill it in with the real assigned id before relying on a cron run against it. (`standardized_dandiset_id` is the real assigned id, `000525`.)

Note: Inman's registration (incoming `000519`, standardized `000638`, which replaced `000526`) runs `labs/inman/code/batch_convert.py` (as `python3 -m labs.inman.code.batch_convert`, so its relative import of the core module resolves), which converts every `.mat` walk file found under the incoming dandiset in one invocation (skipping walks whose output NWB already exists, unless dispatch appends `--overwrite`). Its `script_path` deliberately stays pointed at `_inman_to_nwb.py`, since that is where the conversion logic that determines output content lives. The incoming dandiset currently holds a single sample session folder (`sourcedata/raw/sample-1`) with one `.mat` file, which doubles as the end-to-end smoke test for runner runs. The session metadata in `labs/inman/code/config.yaml` is still provisional (marked PROVISIONAL in the file). Replace it with the real lab metadata before treating the standardized output as final.

Note: Shepherd's registration (incoming `000528`, standardized `000529`) is **not yet ready for a real cron run**, and its `convert_command` is a placeholder.
`labs/shepherd/code/shepherd_to_nwb.py` is a verbatim port of the original conversion work and converts one session per invocation, taking `--subject` and `--session` on the command line, so it cannot process a whole incoming dandiset the way Kemere's and Inman's commands do.
The committed command names a single `sourcedata/raw/sample-1` session with placeholder subject and session values, mirroring how Inman was first registered before `batch_convert.py` existed.
Before enabling this project on the runner it needs a batch driver (see `labs/inman/code/batch_convert.py` for the shape of one), real metadata in `labs/shepherd/code/config.yaml`, and the converter's known rough edges fixed — all listed in `labs/shepherd/README.md`.
Until then, restrict runner runs with `--only kemere --only inman --only suthana/in-lab`, or leave `000528` empty so session discovery finds nothing and the conversion step is skipped.

Note: the Sanes lab registers four datasets, all converted by the one Sanes codebase in `labs/sanes/` with the `sanes-r34da059513-ingest` image. The converter reads `idx_*` chunks and manifest-backed media in `concatenated_data_cam_mic_sync/`. Each entry supplies its own dandisets, `--input` folder, and dataset config in `labs/sanes/code/`.

| Key | Incoming | Standardized | Config | Sessions |
| --- | --- | --- | --- | --- |
| `sanes` (R34) | `000522` | `000523` | `config.yaml` | `sourcedata/raw/*` |
| `sanes/ssa-gt` | `000524` | `000606` | `config_ssa_gt.yaml` | `sourcedata/raw/ssa_gt_data/experiment_*` |
| `sanes/big-arena-2024-12` | `000601` | `000629` | `config_big_arena_2024_12.yaml` | `experiment_*` directly under `sourcedata/raw/` or one folder below |
| `sanes/big-arena-2025-03` | `000602` | `000630` | `config_big_arena_2025_03.yaml` | same as above |

Every entry runs `labs/sanes/code/batch_convert.py`, which converts each session folder (holding `idx_*` chunks or `concatenated_data_cam_mic_sync/`) found directly under `--input` or one folder below it. It skips sessions whose multisubject NWB already exists unless dispatch appends `--overwrite`, and exits 0 when it finds none. Other folders are reported and left alone. An `experiment_*` folder with neither layout is listed as `pending` in the `{results}` file, so it is retried next run without failing the project. Colliding sanitized session labels fail the batch.
All four `script_path`s point at `labs/sanes/code/_sanes_to_nwb.py`, so a converter change reprocesses every Sanes dataset, the live R34 one included.
Only one BIG_ARENA_2024_12 session has been seen, and no BIG_ARENA_2025_03 one, so their session glob accepts both depths (Q6 in `labs/sanes/OPEN_QUESTIONS.md`).

R34's config nests its output under `autogenerated/`, since `000523` already holds earlier, hand-made work at its root. That makes DANDI report `NON_DANDI_FOLDERNAME`, so `sanes` stays at `upload_validation: ignore`. The errors are still validated and logged on every run.
Moving R34 onto the shared converter changed its output from `autogenerated/ses-<session>/...` to `autogenerated/sub-*/...`. The first run after the change re-converts every R34 session. The old `autogenerated/ses-*` files in `000523` are not removed by dispatch and need deleting by hand.

`sanes/ssa-gt` is set to `upload_validation: ignore` too, as its requester decided. Its multisubject NWB files cannot validate yet, since DANDI's `check_subject_exists` stays CRITICAL on a multisubject file even with a full animal roster, and its subject age is still a placeholder. Because validation does not gate its upload, every upload is preceded by a recorded `dandi validate` whose full report lands in `records/sanes/ssa-gt/<stamp>-validate/` of the tracking dataset. Problems there raise a warning, not a failure.

The two BIG_ARENA entries keep the default `upload_validation`, so a refused NWB file's external videos still upload (see `upload_validation` above) and the upload is retried every run (step 4.3). On the runner, each of them would publish its MP4s without the NWB that references them and then fail on every run. Keep `sanes/big-arena-2024-12` and `sanes/big-arena-2025-03` off real cron runs with `--only` the ready projects. A session whose `sync.csv` disagrees with its files (a listed file missing, a malformed name, media timing outside `sync.tolerance`) is reported as pending, not failed, until the lab fixes the source data.

Every dataset config is still marked PROVISIONAL. See `labs/sanes/README.md` and `labs/sanes/OPEN_QUESTIONS.md` before treating any Sanes output as final.

Note: Suthana's registration (incoming `000530`, standardized `000531`) is this repository's first entry to name a `project` (`in-lab`), so its key is `suthana/in-lab` rather than a bare lab name.
It runs `labs/suthana/in-lab/code/batch_convert.py`, which converts every `.mat` file found under the incoming dandiset in one invocation (skipping subjects whose output NWB already exists, unless dispatch appends `--overwrite`).
Its `script_path` deliberately stays pointed at `_suthana_in_lab_to_nwb.py`, since that is where the conversion logic that determines output content lives.
An empty incoming dandiset is fine: the batch driver reports that it found no `.mat` files and exits 0, so the first pass converts nothing and succeeds rather than failing the run.
Its session is the `Suthana-R61MH135106_In-Lab` folder itself, since the `.mat` files are converted together with `Trajectories_runtimes.csv` beside them.
The institution in `labs/suthana/in-lab/code/config.yaml` is still marked PROVISIONAL (the original conversion says Duke University, while the lab is at UCLA). Confirm it with the lab before treating the standardized output as final.
Suthana's second project, `suthana/seeber-2024`, shares this same dandiset pair (see "Sibling projects" above): its raw and standardized data are nested under their own subdirectories rather than the dandiset root, so the two projects' data never mix.

`suthana/in-lab` is also set to `upload_validation: ignore`, for the same reason as Sanes: its output is nested under `in-lab_autogenerated/` (`labs/suthana/in-lab/code/batch_convert.py`'s `OUTPUT_SUBDIRECTORY`) because `000531` already holds earlier, hand-made work at its root, so every file reports `NON_DANDI_FOLDERNAME`. The errors are still validated and logged on every run.

`suthana/seeber-2024` is set to `upload_validation: ignore` for the same reason: its single group-level NWB file is written under `sourcedata/nwb/Seeber_etal_2024_data_code/` rather than a `sub-<id>/` folder at the `000531` root, so it reports `NON_DANDI_FOLDERNAME` too. Since `dandi upload` validates the whole shared dandiset directory (not just one project's files), any project sharing `000531` needs `ignore` for its own upload step to get past `suthana/in-lab`'s pre-existing errors as well.

Note: Zhang's registration (incoming `000480`, standardized `000547`) is keyed `zhang/ferret-hyperscanning`, the lab's first project.
It runs `labs/zhang/ferret-hyperscanning/code/batch_convert.py`, which converts every recording found under the incoming dandiset in one invocation (skipping recordings already converted, unless dispatch appends `--overwrite`), and exits 0 on an empty dandiset.
Its `script_path` deliberately stays pointed at `_zhang_ferret_hyperscanning_to_nwb.py`, since that is where the conversion logic that determines output content lives.
Its `sessions.json` glob selects the `.rec` directory rather than the date directory it sits in, since date directories repeat across animal pairs and dispatch keys sessions by basename.
Each recording downloads with the sibling `Videos/` folder (`context`), all of it, since the converter picks each camera's video nearest the recording's timestamp. The `RecordingTest` recording is excluded, since the converter does not recognize its name. A recording counts as published once both animals' NWB files are in `000547`.
It uses the default `upload_validation`. Whether DANDI accepts the `.avi` assets written next to the NWB files is unconfirmed until the first real upload; set `ignore` if it does not.
Open questions that still affect the output are tracked in `labs/zhang/ferret-hyperscanning/OPEN_QUESTIONS.md`.

Note: the Talmo lab registers two datasets, both read from incoming `000641` and converted by the one codebase in `labs/talmo/` with the `talmo-u01da063581-ingest` image.
`talmo/mouse-dyad-10m` writes to `000643` and `talmo/slap-2m` to `000642`. Each entry passes its key as `--dataset`, and the standardized dandiset root is the BIDS study root, with the videos under `sourcedata/rawbids/` and everything else under `derivatives/pipeline-luc3d/`.
The two collections sit side by side under `sourcedata/raw/luc3d/`, so each project's `sessions.json` glob reaches only its own `sessions/` folder. SLAP-2M nests sessions under date folders, hence its extra `*`. MouseDyad-10M excludes session `20250904_183921`, which the lab left out of its release for corrupted 3D.
Each command names the lab's subject tables in `labs/talmo/code/*.tsv` through `--tables`, so dispatch hashes them. Backfilling one reprocesses every session of that dataset on the next run.
Each session downloads with its collection's root files and `models/` (`context`), which the converter copies into the output. `participants.tsv` and each `sessions.tsv` are fetched first (`seed`), since the converter merges new rows into them. Each standardized dandiset receives a full copy of its videos (105.5 GB and 188.9 GB).
Both use the default `upload_validation`. Whether DANDI accepts a BIDS study dataset with native-format pose derivatives is unconfirmed until the first real upload, so the projects are **not yet proven for a real cron run**. Keep the runner off them with `--only` until someone has watched one upload. The image exists on GHCR only after the first merge to main.
Open questions that still affect the output are tracked in `labs/talmo/OPEN_QUESTIONS.md`.

## Tests

```bash
pip install "./dispatch/envs[test]"
python3 -m pytest dispatch/tests -q
```

These are unit tests only (registry/session-spec validation, manifest read/write, command templating/dry-run with `subprocess.run` mocked out, and the committed registry files against their JSON Schemas) — no DANDI, network, or self-hosted runner needed to run them, and they run in `test.yml` CI alongside the lab tests.
