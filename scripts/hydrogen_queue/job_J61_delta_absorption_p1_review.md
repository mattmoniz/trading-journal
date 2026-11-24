JOB J61 (Hydrogen HIGH, REVIEW ONLY, no new look, Claude 2026-11-24). Review Claude's Phase 1 run of docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md (read the whole prereg incl. the RESULT section).
Code: scripts/delta_absorption_p1.py (Phase 1; pass rule frozen in its header) on top of scripts/delta_absorption_p0.py (your J60 detector, merged to main). Outputs: scratch/delta_absorption_20261124/phase1_result.json and phase1_trades.json (already computed; you MAY read them, they are the result under review). Look 490 is spent; do NOT re-run the test with any changed parameter and do NOT log a new look.
Check, and report each as OK / DEFECT (with file:line and the expected size of the effect on the verdict):
1. Lookahead or sealed-window leakage anywhere in p1 (entry, stop, target, flat time, ADR20, percentile windows).
2. The exit simulator sim(): gap-aware stop (+1 tick), stop wins a same-bar tie, target fill semantics, hard flat (close of last bar ending <= 15:55; early close - 5 min), costs $2/pt and $2 round trip.
3. take(): max-1-open and the 30-min cooldown applied to ENTRIES (the detector's own cooldown is disabled by setting p0.COOLDOWN_SEC = 0 around the call): correct, and does it collapse same-moment multi-level siblings (cv-025)?
4. Placebo 1 (breakout on the same entries, same stop distance, 2R) and Placebo 2 (midrange_cands: same D3 + stall + pace + delta flip with the 3-bar range > 0.05 ADR20 from every level): faithful to the prereg, and is the Placebo 2 population comparable?
5. The day-block bootstrap (boot_days) and the gate logic P1-P4 and the verdict (MDE80 0.0197 ADR20 > 0.015 -> PARKED thin, not a powered null): correct per prereg C5 / co-025?
6. Is there any defect that could plausibly turn this FAIL into a PASS? If none, say so plainly.
Write your report to scratch/hydrogen_queue_reports/J61.md: a plain-English verdict first (3-5 lines), then the numbered checks. No code changes, no commits, no DB writes.
