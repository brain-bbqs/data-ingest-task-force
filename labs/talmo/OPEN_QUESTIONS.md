# Open questions

The questions this conversion still depends on, and where their answers land. Numbers match the conversion plan in [`prompts/conversion-plan.md`](prompts/conversion-plan.md), so they stay citable from follow-up PRs, commit messages and the `PROVISIONAL` comments in `code/config.yaml`. Q11 to Q14 were added after the plan.

The metadata the lab still owes is also tracked in [issue 66](https://github.com/brain-bbqs/data-ingest-task-force/issues/66).

When a question is answered, quote the answer into `prompts/initial.md` as a new request, make the change, and move the entry to "Resolved" below.

## Status at a glance

| # | Question | Status | Blocks |
| --- | --- | --- | --- |
| [Q6](#q6-camera-timing-in-slap-2m) | Are the SLAP-2M cameras hardware-triggered? | Implemented as assumed, unconfirmed | `StartTime` of SLAP-2M videos |
| [Q8](#q8-three-stray-analysis-files) | What are the three `.slpanalysis.h5` files? | Implemented as proposed, unconfirmed | Three files left out |
| [Q9](#q9-metadata-nobody-supplied) | License, timezone, `experimental_code`, acquisition software | Waiting on the lab | DANDI-ready metadata |
| [Q10](#q10-2d-track-identity) | Which 2D track is which mouse in MouseDyad-10M? | Waiting on the lab | Per-animal use of the 2D files |
| [Q11](#q11-triangulation-tool) | Which tool made the 3D? | Waiting on the lab | `GeneratedBy` of the derivative dataset |
| [Q14](#q14-per-animal-metadata) | Age and identity of each animal | Waiting on the lab | A complete per-animal record |
| [Q12](#q12-dandi-upload-not-yet-tried) | DANDI upload behavior | Deferred to the first real run | Upload |

## Waiting on the lab or the preprint

### Q9. Metadata nobody supplied

The preprint (Request 10) answered most of this. Authors, funding, ethics approvals, recording labs, camera model and housing now come from it, each cited in `code/config.yaml`.

- **Still open:** the license for the EMBER deposit. The dataset cards say MIT and the preprint itself is CC-BY 4.0, so `license` stays `PROVISIONAL`. The timezone of the timestamps. The meaning of `experimental_code` (`ACL2MSFSd/e/m/p`). Which acquisition software (SpinView or campy) recorded which collection.
- **Ask the lab:** those four.

### Q10. 2D track identity

The 3D files name their tracks by animal. The 2D files say `track_0` and `track_1`.

- **Ask the lab:** is 2D `track_0` always the male, as in the 3D?
- **Current handling:** the 2D sidecars state that the order is unconfirmed.

### Q11. Triangulation tool

The preprint says MouseDyad-10M was triangulated from its five cameras and smoothed over time, and that this 3D "was not made with LUC3D". It says SLAP-2M was manually proofread in 3D. It names no triangulation tool for either. It does say both were calibrated in Anipose.

- **Current handling:** the requester named the pipeline after the LUC3D project (Request 14). The derivative is `derivatives/pipeline-luc3d/` and its `GeneratedBy` lists SLEAP and LUC3D, with a description of what was done to the 3D and no tool claim. Anipose is not listed, to avoid suggesting it triangulated the data.
- **Ask the lab:** which tool and version triangulated and smoothed each collection's 3D? This is for completeness and changes no paths.

### Q14. Per-animal metadata

The lab sent a subject table, a session map and a SLAP-2M session sheet (Request 6), and is collecting the rest.

- **MouseDyad-10M, known:** the 9 animal IDs, each animal's sex, strain (CD-1, supplier not recorded), coat color, and the animals of every session. The lab's session map agrees with the 3D files for all 55 sessions.
- **Ages:** the preprint gives no age for either collection and does not call the animals adult. It says only that all mice were kept on a reverse 12/12 dark/light cycle.
- **MouseDyad-10M, waiting:** birth dates. The lab is asking the experimenter. Until then `male_age` and `female_age` in `participants.tsv` are `n/a`.
- **SLAP-2M, known:** 8 CD-1 (Charles River 022), 4 C57BL/6J (Jackson 000664) and 4 BALB/c (Taconic BALB/cAnNTac).
- **SLAP-2M, waiting:** animal IDs, sex, age and coat color per animal. The lab is checking whether they can be recovered. Until then SLAP-2M subjects are cohorts named by coat-color counts (`sub-cohortW1A0B1`), which cannot tell two animals of one color apart, and `animal_ids` in each `sessions.tsv` is `n/a`, and which coat color is which strain is unstated. The listed strains are two albino and one black, yet the session table has white, agouti and black mice, so what 'agouti' refers to is a question for the lab. `strain` is `n/a` per mouse in `sourcedata/mice.tsv`, and its description in `mice.json` sets this out.
- **Genotype:** `wild type` in both `participants.tsv` files, as the lab reports it "as far as I know". They are confirming with the experimenters.
- **Where the animals are listed:** subjects are pairs (MouseDyad-10M) or cohorts (SLAP-2M), so the individual mice are in `sourcedata/mice.tsv`. For SLAP-2M it holds per-day placeholders, since those mice have no IDs and were not matched across days.
- **Backfill:** edit the tables in `code/`. Dispatch hashes them, so the next run reprocesses the dataset.

## Implemented, unconfirmed

### Q6. Camera timing in SLAP-2M

BEP047 requires `StartTime` on every file with a `recording` entity. The requester assumes all cameras share one time stream. The MouseDyad-10M card says "hardware-synchronized". The SLAP-2M card says only "synchronized".

- **Checked:** no file in the deposit holds per-frame timestamps or per-camera offsets. Video timestamps are evenly spaced in both collections. SLAP-2M cameras of a session have identical frame counts. The per-camera timestamps in SLAP-2M file names differ by 6 to 18 s within a session, which reads as file creation order.
- **Current handling:** `StartTime: 0` everywhere, with the source timestamp kept in each sidecar's `Synchronization` block.
- **Ask the lab:** were the SLAP-2M cameras hardware-triggered, so that frame N is simultaneous across cameras?

### Q8. Three stray analysis files

SLAP-2M sessions `10212022175626` (top, topL) and `10212022181154` (back) each hold a `*.predictions.proofread.slpanalysis.h5` beside the regular `*.predictions.proofread.slp.analysis.h5`.

- **Current handling:** reported in the run summary and not converted.

## Deferred

### Q12. DANDI upload not yet tried

The BIDS validator has been run (Request 8, results in [`code/README.md`](code/README.md)). The study root, `sourcedata/rawbids/` and the derivative each validate without errors from their own roots. The derivative relies on the `.bidsignore` at its root.

- Whether `dandi upload` accepts a study dataset with these derivatives is unknown. Both projects are registered with the default `upload_validation`, so a refused upload fails the run visibly. Switching to `ignore` is the requester's call.

## Resolved

| # | Question | Answer | Where |
| --- | --- | --- | --- |
| Q1 | Where the raw BIDS dataset sits | `sourcedata/rawbids/`. The lab's documents sit in the study's `docs/`, and the pose skeleton at the root of `derivatives/pipeline-luc3d/`. | Request 15 |
| Q2 | Subject model | One subject per unique pair of animal IDs in MouseDyad-10M. One subject per combination of coat-color counts in SLAP-2M, `sub-cohortW<n>A<n>B<n>`. | Requests 2 and 15 |
| Q3 | Pose format | Native `.slp` and others for now. NWB later. | Request 2 |
| Q4 | One derivative dataset or several | One, `derivatives/pipeline-luc3d/` | Request 4 |
| Q5 | Models | Kept, in `derivatives/pipeline-luc3d/models/` | Requests 2 and 4 |
| Q7 | Lab key | `talmo` | Request 2 |
| Q13 | Derivative dataset names and where the models sit | Everything under `derivatives/pipeline-luc3d/` | Request 4 |
| Q12 (part) | Should session `20250904_183921` be converted? | No. The lab excluded it from the paper and the release. | Request 6 |
