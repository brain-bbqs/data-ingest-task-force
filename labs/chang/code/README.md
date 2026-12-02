# Chang conversion code

`convert_raw_to_bids.py` converts the Chang lab's dyadic recordings into a
BIDS `beh` tree following BEP047. A session may contain AVIs, behavioral JSON,
or both. Re-running after new files arrive retains existing media, adds missing
media, and regenerates events from the complete set of JSON then available.

The implementation follows the open BEP047 specification PR and the example
dataset added by bids-standard/bids-examples PR 523 at commit
`ef0a1be0f314af89c6740622e17f3c94ec3a4b84`.

## Source mapping

| Source | Output |
| --- | --- |
| `SubjectRecord.csv` or `participants.tsv` | individual `sourcedata/raw/participants.tsv` and cohort-level BIDS `participants.tsv` |
| `YYYYMMDD_<animal1>_<animal2>/` | `sub-cohort<id>/ses-YYYYMMDD/` |
| `01_-_Self_Reward/` | `task-selfreward` |
| root-level session directory | `task-unknown` (`PROVISIONAL`, Q4) |
| `*Camera_<number>_<serial>.avi` | unchanged `_recording-camera<number>_video.avi` plus measured JSON sidecar |
| `*_TrialRecord_*.json` | `trial_record` rows in the common `_events.tsv` |
| `*_bhv_data_*.json` | `behavior_event` rows with unmodified numeric codes |
| `*_lever_reading_*.json` | `lever_sample` rows with sensor values |
| `*_session_info_*.json` | trial metadata merged into trial rows and the events sidecar |
| `*_supp_data_*.json` | manual reward rows plus acquisition-system metadata in the sidecar |
| calibration files, `.transfer/`, `.DS_Store` | reported and ignored |

Trial-relative event and lever clocks are normalized to session time by adding
the cumulative terminal time of preceding trials. `source_time` and
`time_reference` preserve the original clock for later correction. Unknown
numeric meanings are not guessed: their raw values remain in the TSV, and a
future codebook can add labels without losing provenance.

## Input

```text
sourcedata/raw/
├── SubjectRecord.csv
├── YYYYMMDD_AnimalA_AnimalB/                  # may contain AVIs only
│   └── ...-Camera_1_SERIAL.avi
└── 01_-_Self_Reward/
    └── YYYYMMDD_AnimalA_AnimalB/              # may contain JSON only
        ├── *_TrialRecord_*.json
        ├── *_bhv_data_*.json
        ├── *_lever_reading_*.json
        ├── *_session_info_*.json
        └── *_supp_data_*.json
```

The legacy `SubjectRecord.csv` is accepted during intake. Future uploads may
instead provide `participants.tsv` with `participant_id`, `sex`,
`date_of_birth`, `cohort_id`, and `relationship` columns.

## Output

```text
<standardized>/
└── sourcedata/
    ├── raw/
    │   ├── participants.tsv
    │   └── participants.json
    └── rawbids/
        ├── dataset_description.json
        ├── README
        ├── participants.tsv
        ├── participants.json
        └── sub-cohort1/
            ├── sub-cohort1_sessions.tsv
            └── ses-20260924/
                └── beh/
                    ├── sub-cohort1_ses-20260924_task-selfreward_events.tsv
                    ├── sub-cohort1_ses-20260924_task-selfreward_events.json
                    ├── sub-cohort1_ses-20260924_task-selfreward_recording-camera1_video.avi
                    └── sub-cohort1_ses-20260924_task-selfreward_recording-camera1_video.json
```

`sanitize_label`, `derive_task_label`, and `discover_sessions` are the single
implementation points for entity sanitization, task naming, and session/cohort
identity respectively.

## Run

```bash
python3 labs/chang/code/convert_raw_to_bids.py \
  --input /data/000517/sourcedata/raw \
  --output /data/000556 \
  --config labs/chang/code/config.yaml
```

Use `--overwrite` to replace existing media after a corrected source upload.
Without it, existing media are skipped, newly available media are copied, and
events are refreshed. FFmpeg's `ffprobe` must be on `PATH`.
