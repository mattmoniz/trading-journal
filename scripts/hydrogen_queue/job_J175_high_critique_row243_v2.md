(Hydrogen HIGH) JOB J175: REVIEW ONLY. Critique the redesigned row-243 prereg, docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md (DRAFT v2), before it is frozen. Under the user's 2026-12-02 rule, routine design critiques go to Hydrogen High and Opus is kept for the final gate. No repo edits, no commits. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J175.md. Under 90 minutes. FOREGROUND only.

Context:
- v1 of this prereg was critiqued by Opus xhigh (/tmp/claude-1000/-home-mmoniz-trading-journal/0ab997bd-ba06-4f3a-8659-98dfe707c14b/scratchpad/opus_critique_rows242_243.md, the row 243 part) and by you (scratch/hydrogen_queue_reports/J173.md, item 3). v2 claims to address both: check each point.
- The B0 card was corrected today (J174: Sim1 refusals mirrored; scratch/onoff_journal/unified_account.json has both lines).
- The account rules (user): $2k trailing floor from the best EOD balance, fixed intraday, any intraday dip incl. open P&L busts; it stops trailing at +$3k; one-time fee, no deadline; multiple micros may be open at once (up to ~30).
- Reuse target: scripts/lib/pass_race.race_intraday.

HARD RULES: read-only.
- If you read B0 P&L, log a tests = 0 look first (scripts/stat_model/next_tests/common.log_look(..., extra={'family': 'b0_risk_of_ruin_2k_20261202', 'prereg': 'docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md'})).
- Do NOT run the candidate-rule evaluation.
- Blind streams: counts only.

Check:
1. The open-P&L bound (b), "realized + sum of MAEs of open trades": is it a valid conservative bound? Is it too conservative (MAEs of overlapping trades rarely coincide)? Is a better, still causal construction available from the stored data (per-trade minute paths? check what fire_sim stores)?
2. Engine-exact per-rule session sequences, then a stationary block bootstrap: valid for E1 / E2 (day-local) and P1-P3 (path rules)? Are there cross-day state leaks (the day switch, off-for-day, BUSY) that resampling breaks?
3. The choice rule (highest P(pass) under (b) in BOTH edge cases, on the as-of baseline, a >= 0.05 improvement): sound? Is the 0.05 threshold meaningful given the Monte Carlo and edge uncertainty? Is the as-of baseline the right one for a forward-looking decision (the forward rules = today's)?
4. The rule set and its parameters (0.25 / 0.15 x cushion, $600): fixed before the run, but P1 / P2 came from the 11-02 simulation on other data. Is that fine, or a forking path?
5. Anything that makes the answer misleading for the user (who may buy a $2k evaluation), and what to state.

REPORT:
- First line: freeze as is / freeze with amendments / redesign.
- MUST-FIX, SHOULD-FIX.
- An exact amendment text block Claude can append as a binding section 5.
