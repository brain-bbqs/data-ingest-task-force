# Session: BEP047 conversion setup for the Chang lab

This session sets up the Chang lab conversion from incoming Dandiset 000517 to
standardized Dandiset 000556, beginning with source-data intake and a BEP047
source-to-output mapping for review before any conversion code is written.

## Request 1 — Set up the Chang lab conversion

> Please set up a new conversion for the Chang lab, working through the
> new-conversion skills in .agents/skills/ in order: lab-intake, then
> lab-conversion-plan, then stop for my review of the plan before running
> lab-scaffold and lab-register. Finish with lab-lessons, encoding anything
> this conversion taught back into the skills.
>
> - Lab / PI: Chang, Yale University
> - Grant award number: U01DA063534
> - Project name: Toward comprehensive models of naturalistic cooperation and competition in primates
> - Incoming dandiset: https://dandi.emberarchive.org/dandiset/000517
> - Standardized output dandiset: https://dandi.emberarchive.org/dandiset/000556
> - Data standard: BIDS (BEP047) for video (.avi) files and map the json file contents to a common events.tsv and json sidecar
> - Metadata: See the folder Code/data-ingest-task-force/temp_data/chang/000517 for the unstandardized dataset. There are data for 3 sessions with each session consisting of 2 subjects (dyadic interactions). Each session should have video (.avi) files that are paired with event and other session metadata information (.json) files.
> - Expected output example: Please see the BEP047 examples on this PR to help format the output: https://github.com/bids-standard/bids-examples/pull/523/changes.

## Request 2 — Approve and refine the conversion plan

> 1. The reason is because the data that has been shared with us is incomplete as it does not have all modalities for all sessions. Some modalities only have video data (.avi), while others only have behavioral events (.json). Can we please make things work so that for now each session may have different modalities but once additional data is shared in the future we can standardize the more complete set of data?
>
> 2. The species is marmosets
>
> 3. Yes, those interpretations seem correct for now. Let's proceed with that and I may need to update later.
>
> 4. These specific labels are not known right now. Please suggest how we can standardize the data for now and add those at a later point.
>
> 5. For handling dyadic interactions, let's use `sub-cohort<id>` (e.g., `sub-cohort1`, `sub-cohort2`, etc.). In participants TSV refer to single ID as 'cohort' and minimal metadata values; use BIDS study structure and under sourcedata/raw contain semi-standardized participants.tsv of actual listing of individual subject metadata (standardized cohort values and data streams will be under sourcedata/rawbids). In the sourcedata/rawbids/participants.tsv add a new column along the lines of particpant_ids which can be comma-separated string of participant IDs from the sourcedata/raw/participants.tsv.
>
> 6. Full PI name is Steve Chang. Experimenters let's list Taylor Wise and Jeffrey Walker. For metadata contact we can put Taylor Wise. No prior conversion code exists. I don't have camera manufacturer information yet.
>
> 7. I provided access to these URLs, so let me know if you have trouble
