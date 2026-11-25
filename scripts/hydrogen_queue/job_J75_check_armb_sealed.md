(Hydrogen HIGH) JOB J75: PRE-SPEND CHECK of a one-shot sealed confirmation. Claude 2026-11-25. Under 35 minutes. No worktree; write only the report. Do NOT read the sealed window (2026-01-27..2026-06-14) outcomes: you may read code, the prereg and explore outputs, and dry-run the script on the EXPLORE window only.

Context: your J74 fixes were applied (amendment 1, look 539). One secondary cell survived: Arm B (VIX spike onset during an NQ drop -> rebound), Globex, L15: +0.303 stratified, and a caliper-matched diagnostic +0.308 (CI90 0.14..0.47, p 0.003, balanced R_pre); L0 +0.106 (n.s.), RTH null. See docs/VX_SPIKE_ONSET_EVENT_STUDY_PREREG_20261125.md (amendment 1 result + amendment 2) and scripts/vx_flow/vx_spike_onset_armb_caliper.py, scripts/vx_flow/vx_spike_onset.py.

Check (report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J75.md):
1. Plain-English: should the sealed look be spent on this cell, yes or no, and why (4 lines).
2. Correctness of the caliper script, file:line: causal controls (no future conditioning), matching within prior-VIX tercile and |dR_pre| <= 0.25 on OTHER days only, day-block bootstrap, that `--window sealed` sets LO / HI before any data is loaded and warms up inside the sealed window (no explore data used), that `--frozen` restricts to the one cell.
3. Is the L15-positive / L0-weaker pattern plausible (spike has peaked 15 min later) or a red flag? Is matching on other days only right?
4. Exact pass rule review (CI90 lower > 0 and >= 0.25 x median): right bar? Any change MUST be made before the spend.
