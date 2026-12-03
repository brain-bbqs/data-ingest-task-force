# chang-U01DA063534-ingest

Conversion pipeline for Steve Chang's Yale project, “Toward comprehensive
models of naturalistic cooperation and competition in primates.” It converts
partial dyadic sessions from incoming Dandiset `000517` into a cohort-oriented
[BEP047](https://github.com/bids-standard/bids-specification/pull/2231) tree in
standardized Dandiset `000556`. See the repository [README](../../README.md) for
how lab pipelines are organized.

## Layout

```text
labs/chang/
├── code/                 converter, configuration, and mapping documentation
├── containers/           reproducible runtime image recipe
├── envs/                 loose Python dependency declaration
├── tests/                partial-session input and golden BIDS output
├── prompts/              verbatim requests and decisions
├── OPEN_QUESTIONS.md     provisional metadata and interpretations
└── README.md
```

Sessions may initially contain AVIs, behavioral JSON, or both. Cohort and
session identities do not depend on which modality arrived first. A later run
adds missing videos and rebuilds events from the currently available JSON.

The individual metadata requested for provenance is written under
`sourcedata/raw/participants.tsv`. The BIDS `participants.tsv` contains one
`sub-cohort<id>` row per dyad and a comma-separated `participant_ids` column
linking back to those individuals.

## Environment

`envs/pyproject.toml` is intentionally unpinned. The container build resolves
it, and the resulting image digest is the reproducibility lock. Python 3.13 is
provided by the `neurodebian:trixie` base image. FFmpeg supplies `ffprobe`.

Build and run locally:

```bash
docker build -f labs/chang/containers/chang.Dockerfile \
  -t ghcr.io/brain-bbqs/chang-u01da063534-ingest:latest labs/chang

docker run --rm \
  -v /data:/data \
  -v "$PWD":/repo \
  ghcr.io/brain-bbqs/chang-u01da063534-ingest:latest \
  python3 /repo/labs/chang/code/convert_raw_to_bids.py \
    --input /data/000517/sourcedata/raw \
    --output /data/000556 \
    --config /repo/labs/chang/code/config.yaml
```

Run locally without the container after installing FFmpeg and the environment:

```bash
python3 -m pip install './labs/chang/envs[test]'
python3 labs/chang/code/convert_raw_to_bids.py \
  --input /data/000517/sourcedata/raw \
  --output /data/000556 \
  --config labs/chang/code/config.yaml
```

## Tests

The AI-generated integration test converts committed video-only and JSON-only
sessions, compares the complete result with the golden output, adds the missing
modality to both inputs, and confirms that a second run enriches the existing
sessions.

```bash
python3 -m pytest labs/chang/tests -q
```

Regenerate fixtures only after intentional output changes:

```bash
python3 labs/chang/tests/generate_fixtures.py
```

## Provisional metadata

The exact marmoset species, behavioral code meanings, root-session task,
camera details, and timezone remain provisional. See
[OPEN_QUESTIONS.md](OPEN_QUESTIONS.md). Values are visibly marked and should be
replaced before the standardized output is treated as final.
