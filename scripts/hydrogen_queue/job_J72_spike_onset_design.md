(Hydrogen HIGH) JOB J72: DESIGN CRITIQUE ONLY of the draft VIX spike-onset event study. Claude 2026-11-25. Under 45 minutes. No worktree; write only the report. Do NOT compute any NQ outcome; you may inspect VX data (no NQ outcomes) to estimate onset counts for power.

Draft: docs/VX_SPIKE_ONSET_EVENT_STUDY_PREREG_20261125.md (your J69 section 3b / 3c turned into a prereg). Context: J69.md, J70.md, J71.md; descriptive lead-lag claim vx_nq_leadlag_descriptive_20261124 (VX moves with or ~1 min after NQ on average; scripts/vx_flow/vx_nq_leadlag.py). Code to reuse: scripts/vx_flow/vx_flow_lead_explore.py (vx_front(confirm_days=2) now fixes the Juneteenth roll), vx_triggers_explore.py (trailing, cooldown), vx_boogie_1a.py (events_days).

Report (/home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J72.md):
1. Plain-English summary for the user (4-6 lines).
2. Answer the draft's 4 questions; keep / change / drop each element, concretely (exact formulas).
3. Power: estimated onsets per session (from VX alone) and the MDE of each primary vs a meaningful effect (0.10 x median range for arm A; 2 pts net for arm B).
4. Any lookahead / overlap / matching trap you see (incl. the J69 point that 1a's control windows overlapped boogie windows).
5. A frozen-ready final spec (bullet list) Claude can paste into the prereg.
