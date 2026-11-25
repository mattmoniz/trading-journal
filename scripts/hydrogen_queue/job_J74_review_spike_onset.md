(Hydrogen HIGH) JOB J74: REVIEW-ONLY check of Claude's VIX spike-onset event study (your J72 design). Claude 2026-11-25. Under 45 minutes. No worktree; write only the report. You may rerun scripts/vx_flow/vx_spike_onset.py functions on the SAME explore window to verify (no sealed reads, no new windows).

User: "have it check your work".
- Prereg: docs/VX_SPIKE_ONSET_EVENT_STUDY_PREREG_20261125.md (FROZEN SPEC section; look 538 logged before the run).
- Code: scripts/vx_flow/vx_spike_onset.py. Log: scratch/vx_spike_onset.log. JSON: reports/vx_spike_onset_explore_2026-11-25.json.
- Headline (L15 primaries, same-day): Arm A 'spike before a move' RTH +0.048 x median (CI90 -0.09..0.18, p 0.55, placebo p 0.76, 52 onsets / 32 paired days); Globex +0.019 (-0.05..0.09, p 0.66, 137 onsets / 71 days). Pooled onset vs control means (not same-day): Globex 1.096 vs 0.970. Arm B 'spike when a move finishes' (secondary): RTH -0.27 (p 0.14), Globex -0.18 (p 0.24) = LESS rebound than matched drops without a VIX onset; R_pre balance poor (onset -1.42 vs control -0.88 RTH). Collapse onsets (secondary): RTH +0.106 expansion (CI90 0.03..0.18, p 0.02, thirds all > 0, top-5 share 0.64), Globex 0.000.

Check (report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J74.md):
1. Plain-English verdict for the user (4-6 lines), answering their question: does VIX spike BEFORE a move, or WHEN a move finishes?
2. Correctness vs your J72 spec, file:line: onset (sd floor, uptick, activity, cooldown), windows, contract checks, trailing statistics warmed only on >= 2026-06-15, Rng_pre / R_pre normalisation, G(h) / S(h) normalisation and session-end validity, Arm A controls (>= 60 min from ANY onset both sides, cooldown), Arm B controls / strata / weighting, the placebo (pseudo-onsets from each day's control pool), Holm and gatekeeper. Note why only 32 RTH paired days remain from 177 RTH onsets.
3. Arm B: is the poor R_pre balance (deeper drops among onsets) enough to explain the negative estimate? Is 'VIX spike during a drop -> continuation, not exhaustion' a fair reading or an artifact?
4. Collapse RTH +0.106: lead or noise, given ~10 secondary cells and top-5 share 0.64? If a lead, the cleanest single forward / sealed test.
5. Anything else Claude got wrong; what (if anything) is left to test on VIX intraday.
