# Open questions

Questions retain the numbering from the approved conversion plan. `PROVISIONAL`
values keep partial conversion runnable but must be confirmed before the output
is treated as final.

| Question | Status | Current behavior |
| --- | --- | --- |
| Q2 | Implemented, unconfirmed | Uses `Callithrix jacchus` as the binomial for “marmosets” |
| Q3 | Implemented, unconfirmed | Normalizes trial clocks with cumulative terminal event times |
| Q4 | Waiting on lab | Preserves numeric codes without guessed meanings; root sessions use `task-unknown` |
| Q6 | Waiting on lab | Uses `America/New_York`; camera manufacturer and positions remain unknown |

## Waiting on the lab

### Q4 — Behavioral codebook and task labels

The meanings of `behavior_events`, `task_type`, `rewarded`, and
`pull_or_release` are unknown. The TSV uses neutral record types and retains
each numeric value. The sidecar explicitly marks their meanings unresolved.
Provide a codebook and the task name for root-level sessions. The answer lands
in `code/config.yaml` and adds documented labels without altering raw values.

### Q6 — Acquisition hardware and timezone

Confirm the camera manufacturer, model, camera positions, and acquisition
timezone. The converter currently writes the serial number from each filename,
marks manufacturer unknown, and interprets acquisition times in
`America/New_York`. The answer lands in `code/config.yaml` and video sidecars.

## Implemented as proposed but unconfirmed

### Q2 — Exact marmoset species

The common name “marmosets” is provisionally represented as *Callithrix
jacchus*. Confirm the exact Latin binomial. It is marked `PROVISIONAL Q2` in
`code/config.yaml`, `participants.json`, and normalized subject metadata.

### Q3 — Timestamp normalization

Trial-relative behavioral and lever timestamps are offset by cumulative
terminal behavior-event times; first-trial offset is zero, trial-record times
and manual rewards are session-relative. Original times and their reference are
retained in every row. Correct this interpretation if a later clock audit
finds a different relationship.

## Resolved

| Question | Decision | Source |
| --- | --- | --- |
| Q1 | Support sessions with video, events, or both and enrich them later | Request 2 |
| Q5 | Use `sub-cohort<id>` and link comma-separated individual IDs | Request 2 |
| Q6 (people) | Steve Chang; Taylor Wise and Jeffrey Walker; Taylor Wise contact; no prior code | Request 2 |
| Q7 | GitHub and Ubuntu package access supplied | Request 2 |
