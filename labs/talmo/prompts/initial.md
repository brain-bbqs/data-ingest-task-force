# Session: BIDS study conversion for the Talmo lab LUC3D deposits

Setting up the Talmo lab conversion. One incoming dandiset (`000641`) holds two LUC3D collections, `MouseDyad-10M` and `SLAP-2M`. Each becomes its own standardized BIDS study dataset, with the behavioral videos as a BEP047 raw BIDS dataset and the pose products under `derivatives/`. The session runs the new-conversion skills in order and stops for plan review before any code is written.

---

## Request 1 — Set up the conversion

> ```
> Please set up a new conversion for the Talmo lab, working through the
> new-conversion skills in .agents/skills/ in order: lab-intake, then
> lab-conversion-plan, then stop for my review of the plan before running
> lab-scaffold and lab-register. Finish with lab-lessons, encoding anything
> this conversion taught back into the skills.
> ```
>
>
> its one incoming dataset, 000641, two folders (luc3d/MouseDyad-10M, SLAP-2M)
>
> each folder to a separate standardized dataset (000643 and 000642) respectively
>
> BIDS-Study with the sourcedata being the BEP047 valid behavioral videos with as much metadata extracted as possible (similar to Kemere lab); then the pose and other details go to `derivatives/`

(No files were attached. The source tree and its metadata files were read from the archive, see the plan's "Evidence actually inspected".)

### What happened

- lab-intake: listed all 4,402 assets of `000641` through the archive API and read the lab's own READMEs, manifests, master sheets, QC tables, skeleton, calibration files, and one representative file of every other kind.
- lab-conversion-plan: drafted [`conversion-plan.md`](conversion-plan.md) and stopped for review, as asked.

---

## Request 2 — Plan decisions

> rawbids; an way to add ID to unique dyad based on unique combinations of subject IDs?; first pass less keep native .slp and other, will deal with NWB in the future; I assume via luc3d all cameras are on the same time stream but keep an eye on the supplementary file contents to see if they have anything like timestamps or offsets; yes, derivatives/models unless each is one to one with the .slp output in which case bundle it closer to the `derivatives/pipeline-SLEAP` entry; talmo is fine

### What happened

- Raw BIDS dataset moved to a top-level `rawbids/`.
- MouseDyad-10M subjects are now one per unique pair of animal IDs.
- Looked for timestamps and offsets in every kind of supplementary file: the SLEAP `.slp` files, the analysis and 3D `.h5` files, the calibration files, the QC tables and the video containers. None holds per-frame timestamps or per-camera offsets, and video timestamps are evenly spaced. `StartTime` stays 0.
- Each collection has one model pair behind its SLEAP output, so the models went to `derivatives/sleap/models/`. This reading of the request is recorded as Q13.

---

## Request 3 — The paper

> are oyu able to read the corresponding paper to get any of that other info?

### What happened

- Found the preprint, "LUC3D: Multi-animal 3D pose tracking in the browser" (bioRxiv, doi:10.64898/2026.11.17.767188). It could not be read, because `biorxiv.org`, `doi.org` and `crossref.org` are outside the sandbox's network allowlist.
- Read the lab's public dataset cards on Hugging Face instead (`talmolab/mouse-dyad-10M`, `talmolab/slap-2m`). They supplied strains, sexes, the animal ID format, the hardware synchronization of MouseDyad-10M, the license and the recording labs. Each value in `code/config.yaml` cites its source.
- lab-scaffold, lab-register and lab-lessons then ran. What is still missing is in [`../OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md).

---

## Request 4 — One derivative dataset, and per-subject information

> maybe put both under derivatives/pipeline-luc3d?
>
> did you get all the per subject info you needed?

### What happened

- The 2D pose, the 3D pose, the calibration and the models now sit in one derivative dataset, `derivatives/pipeline-luc3d/`. This resolves Q13.
- Per-subject information is incomplete. What is known and missing per animal is recorded as Q14 in [`../OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md).

---

## Request 5 — Genotype

> you don't think all mice are wildtypes?

### What happened

- Agreed that they almost certainly are. The dataset cards name only standard strains and no transgenic line. Q14 now records genotype as presumed wild type, not as missing. It is not written into `participants.tsv`, since no source states it.

---

## Request 6 — Partial information from the lab

> some partial information from them ATM
>
> Proceed and we will backfill any updates
>
>
> ```
> 9 CD-1 mice, 4 male and 5 female, recorded in 18 male–female pairings over 55 sessions (Aug 27 – Sep 8, 2025)
> • Males: 178621, 181321, 181322, 181323
> • Females: 164332, 177397, 181312, 181313, 181315
> • Track 0 is always the male and track 1 the female. Track names like 181321_0 are <animal ID>_<number of tail marks>, so the ID is the part before the underscore.
> • Ages: not in our records. I’m checking with the experimenter (Bartul) for birth dates and will send them when I have them.
> • Attached: a per-subject table and a session → subject map.
>
> SLAP-2M
> • 16 mice in total: 8 CD-1 (Charles River 022), 4 C57BL/6J (Jackson 000664) and 4 BALB/c (Taconic BALB/cAnNTac)
> • Individual animals weren’t given IDs in the SLAP-2M metadata. Per session we only have counts of white, agouti and black mice (columns white_mice, agouti_mice and black_mice in data_sheet.csv). I’m checking with the people who ran the recordings whether per-animal sex, age and coat color can be recovered.
>
> Genotype
> • As far as I know, all are wild type, with no genetic modifications. CD-1 is outbred, and C57BL/6J and BALB/c are inbred stock strains. I’m confirming with the experimenters.
>
> Session 20250904_183921
> • Yes. One camera (21369048) swapped the two animals’ identities in its raw 2D tracking, and that swap went into the 3D, so the 3D is corrupted over frames ~42,000–115,000. We excluded the session from the paper and from the release, which is why MouseDyad-10M has 55 sessions. It’s listed under “Known issues” in the dataset card.
> ```

(Attached: `slap2m_sessions_animals.csv`, `mousedyad10m_subjects.csv` and `mousedyad10m_sessions_subjects.csv`, relayed from the lab. Committed verbatim under `code/`.)

### What happened

- The three tables are committed beside the converter and copied into each study's `sourcedata/`. The session map agrees with the 3D files of the deposit for all 55 sessions.
- `participants.tsv` gained `genotype` (`wild type`), and for MouseDyad-10M `male_age` and `female_age`, which are `n/a` until birth dates arrive. The SLAP-2M strains carry their suppliers, and its `sessions.tsv` gained an `animal_ids` column, also `n/a` for now.
- The lab's subject table is now checked against the track order of every session.
- Session `20250904_183921` is no longer converted, and is excluded from dispatch discovery.

---

## Request 7 — Hash the lab tables, and track the backfill

> name the lab tables in the registered command
>
> raise issue so we dont forget to update

### What happened

- The converter takes `--tables`, and both registered commands pass the lab tables through it. Dispatch hashes them, so a backfilled table reprocesses its dataset on the next run.
- Opened an issue listing what the lab still owes and where each value lands.

---

## Request 8 — Run the BIDS validator, and ages in the paper

> run the BIDS validator on a converted sample session (remotely ofc, just using a mock of file content but actual sidecar content)
>
> also do the papers say generally, 'adult mice' or anything like that

### What happened

- Converted one real session of each collection, replaced the video and pose bytes with placeholders, and ran validator 3.0.2 against the schema built from BEP047 PR head `61fdc19`.
- It found one error. `scans.tsv` listed each video as `ses-<label>/beh/<file>`, and the validator resolves those paths from the directory of the `scans.tsv` itself. They are now `beh/<file>`.
- The derivative dataset gained a `.bidsignore`, since its `_pose` and `_calibration` files and `models/` are outside the schema.
- With both changes, `rawbids/`, the study root and the derivative each validate without errors. The results table is in `code/README.md`.
- The preprint is still unreadable from the sandbox. Neither dataset card nor the lab's figures repository states an age or says "adult".

---

## Request 9 — How a study is validated

> obviously bidsignore does that but why are you saying that cant go under derivatives? anything can go under derivatives

> well there is validating the study root then validating each other subdataset from its root

### What happened

- Agreed. Anything may sit under `derivatives/`, and the study root validated cleanly before the `.bidsignore` existed. The `.bidsignore` is what lets the derivative pass when it is validated from its own root, so it stays.
- The validation notes now describe that two-step procedure and no longer treat `--recursive` as a concern.

---

## Request 10 — The preprint

> thought I added the PDF previously... here you go

(Attached: `2026.11.17.767188v1.full.pdf`, the bioRxiv preprint, version 1. Not committed.)

### What happened

- Read the methods, Table 1, the acknowledgments and the author contributions.
- The preprint gives no age and never calls the animals adult. On housing it says only "All mice were kept on a reverse 12/12 dark/light cycle."
- Now taken from it, and cited in `code/config.yaml`: the 16 authors in order, the funding list, the Princeton and Salk IACUC approvals, the recording lab of each collection (Murthy for MouseDyad-10M, Falkner for SLAP-2M, both at the Princeton Neuroscience Institute), the camera model (FLIR Blackfly S) in every video sidecar, and Anipose as the calibration tool.
- It confirms what the dataset cards and the lab's reply said about strains, suppliers, sexes and track order. It does not name the triangulation tool (Q11).

---

## Request 11 — No `.bidsignore`

> explain why we need
>
>
> ```
> /models
> *_pose.*
> *_calibration.*
> ```

> you dont need a pose suffix if its in derivatives. no bidsignore should be necessary

### What happened

- Removed the `.bidsignore`. The derivative is a non-compliant derivative, which BIDS allows under `derivatives/`, and the study root validates without it.
- Recorded what the validator does when pointed at the derivative's own root with no `.bidsignore`: 27 `NOT_INCLUDED` errors, one per pose, calibration and model path. The derivative is therefore documented as not being a validation target.

---

## Request 12 — Flat derivative sessions

> once again, derivatives can contain nearly anything

> where di you get the DeviceSerialNumber

> uhhh are you sure it was anipose not luc3d? used in the luc3d paper?

> OH maybe the problem is those derivatives as you have them try to claim they are beh/ modality; you can drop that and just use sub/ses organization but flat contents otherwise in each

### What happened

- `DeviceSerialNumber` is the MouseDyad-10M camera folder name, which the lab README, the dataset card and the preprint all call the camera serial.
- The preprint says the calibrations of both collections "were performed in Anipose" (4.6). It names no triangulation tool, and says the MouseDyad-10M 3D "was not made with LUC3D". Nothing changed.
- The derivative no longer has a `beh/` folder. Its files sit flat in each `sub-*/ses-*/` folder.
- Checked whether that changes the validator's verdict on the derivative root. It does not: the files are still `NOT_INCLUDED`. The study root and `rawbids/` still pass.

---

## Request 13 — `.bidsignore` back, where it is needed

> i dont see a dataset_description with dataset type 'derivative' at https://github.com/brain-bbqs/data-ingest-task-force/tree/claude/lucid-franklin-razop9/labs/talmo/tests/expected_output/mouse-dyad-10m/derivatives

> is it because you named with like _pose.*? maybe it doesnt like you attempting to label that entity

> is that how openneuroderivatives does it

> ok put the bidsignore back but only at the relevant levels where its needed

### What happened

- The derivative's `dataset_description.json` sits in `derivatives/pipeline-luc3d/`, one level below the folder linked.
- Tested the naming idea on a minimal derivative. The validator rejects any file it has no rule for, whether it is named `sub-01_ses-01_desc-arena_pose.h5`, `points3d.h5` or `calibration.toml`, so the suffix is not the cause.
- OpenNeuroDerivatives datasets (`ds000001-fmriprep`, `ds000001-mriqc`, `ds000102-fmriprep`) each pair a derivative `dataset_description.json` with a `.bidsignore` at the dataset root.
- Restored the `.bidsignore`, at the root of `derivatives/pipeline-luc3d/` only. The validator reads it at a dataset's root, and that is the one dataset with files outside the schema. The study root and `rawbids/` have none. The flat session folders stay.

---

## Request 14 — Keep the LUC3D name

> "The preprint does not name the triangulation tool, PROVISIONAL (Q11)" WDYM is that not luc3d itself?

> should we rename it to derivatives/pipeline-sleap-anipose then

> idk man I guess just call it luc3d and drop the anipose for confusion? this is bizarre

### What happened

- The preprint says of the MouseDyad-10M 3D, "The reference was not made with LUC3D", and names no triangulation tool for either collection. `sleap-anipose` would have been a guess.
- The folder stays `derivatives/pipeline-luc3d/`, named after the project. `GeneratedBy` now lists SLEAP and LUC3D. The Anipose entry is gone. The LUC3D description says what was done to the 3D without claiming the LUC3D tool did it.

---

## Request 15 — `rawbids` under `sourcedata`, documents under `derivatives`

> rawbids should be under sourcedata
>
> all these random files under sourcedata should be under derivatives

### What happened

- The raw BIDS dataset moved from a top-level `rawbids/` to `sourcedata/rawbids/`, where the original request and Kemere have it.
- The lab's README, manifest, quality tables, master sheets, skeleton and subject tables moved from `sourcedata/` to `derivatives/pipeline-luc3d/docs/`. A subfolder keeps the lab's `README.md` apart from the derivative's own `README`.
- `sourcedata/` now holds only `rawbids/`. The derivative's `.bidsignore` gained `/docs`.
- The study root, `sourcedata/rawbids/` and the derivative each still validate without errors.

> the slap2m_sessions_animals.csv should be
>
> let go with sub-cohort-<id> for each unique combination of individuals as indicated by the provided approximate subjects table

> also convert all csv to tsv

- SLAP-2M no longer uses `sub-multi`. Each session's subject comes from its white, agouti and black counts in the lab's session table, for example `sub-cohortW1A0B1`. The 74 sessions fall into 9 cohorts. A BIDS label cannot contain a hyphen, so the label is `cohort...` and not `cohort-...`. The first line of that message arrived cut off.
- The three lab tables under `code/` are now TSV. The CSV tables of the deposit (`manifest`, `qc_sessions`, `qc_views`) are written as TSV in `docs/`. The standardized output holds no CSV.

> all recordings occur on unique days right, no overlap?

> ok; what I think we will do is in the main participants.tsv is do that treatment of cohorts, then provide a second mice.tsv and mice.json file in sourcedata (above rawbids/) explaining each day it was different mice and mice were not coregistered by ID across days, so it is possible that the same color mouse is the same mouse across days

- Recordings do not fall on unique days. MouseDyad-10M has 55 sessions on 7 days and SLAP-2M has 74 on 5. None overlap in time.
- `participants.tsv` keeps the cohort treatment. `sourcedata/mice.tsv` and `mice.json` now list the individual mice. For SLAP-2M each row is a per-day placeholder, and `mice.json` explains that mice were not matched across days. For MouseDyad-10M it is the lab's nine animals.

> what did you determine previously about strains?

> well, so that would mean that the white coat subjects are either CD-1 or BALB/c, and the other coat colors are the third?

> so you're saying they forgot to mention a strain?

> ```
> The SLAP-2M dataset was created with eight CD-1 mice (Charles River
> Strain Code 022), four C57BL/6J mice (Jackson Laboratory Strain Number 000664), and four BALB/c mice
> (Taconic Biosciences BALB/cAnNTac)
> ```

> leave strain as n/a for now but include these details in the description of its json

- The three strains give two coat colors, since CD-1 and BALB/c are albino and C57BL/6J is black. The lab's session table has three: white, agouti and black. No source says which is which.
- `strain` stays `n/a` in the SLAP-2M `mice.tsv`. Its description in `mice.json` now gives the strains with their suppliers, the mismatch with the three coat labels, and the likely reading, marked as an inference.

> ok the mouse_skeleton.toml is great for the derivatives/pipeline/docs
>
> but the sessions_subjects/subjects ones move to general outer level BIDS-Study docs since it applied to both source and derivatives; ditto for qc

> and manifest too I'd say

- The lab's subject and session tables, the quality tables and the manifest moved to `docs/` at the study root. By the same reasoning the lab's `README.md` and the SLAP-2M master sheets went there too, since they describe the videos and the pose alike.
- `mouse_skeleton.toml` stays in `derivatives/pipeline-luc3d/docs/`.

> although if its the only file under derivatives/pipeline/docs then maybe just pop out as a single file next the dataset description

- `mouse_skeleton.toml` now sits at the root of `derivatives/pipeline-luc3d/`, beside its `dataset_description.json`. The derivative has no `docs/` folder.

> you can trim down the number of sessions in expected output to only a handful (and enforce that in agents rules going forward; there is rarely a reason to use more than is necessary to understand repeated structure)

- The mock had three sessions already, but the expected output carried the lab's full tables: 55 and 74 session rows, and a mice table built from all of them. The tests now use cut-down copies under `tests/tables/` with only the rows the mock sessions need.
- `AGENTS.md` and the scaffold layout contract now say to keep fixtures and expected output to a handful of sessions and rows.
