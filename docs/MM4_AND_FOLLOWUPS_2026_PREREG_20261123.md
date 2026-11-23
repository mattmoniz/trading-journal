# Pre-registration: MM4 2026 check + two ledger follow-ups (written 2026-11-23 before any 2026 outcome is read)

Origin: J36 (claim mm_candidates_design_20261123): MM4 morning impulse pullback-resume +$8.92 / fire on explore (LIVE +$11.07) but halves split, n 235. Hydrogen's follow-up suggestions 2026-11-23, Claude-validated: (A) the T3 open-noise-band breakout (FABLE battery prereg, look 279) whose autopsy showed hold-to-15:55 GROSS +9.64 pt vs net +1.30 with the VWAP exit (post hoc exit choice); (B) register row 94 (look 310): RTH open outside the overnight value area marks likelier trend days (efficiency, not direction; mostly 2024). (C) fading MM1's failed 2nd-bar breakouts is DROPPED: flipping a -$4.68 net trade is about +$0.68 net after the cost hits both sides, and it overlaps FAILED_SWEEP_REVERSAL.

All three ideas were shaped by explore results, so explore (2023-03-09..2025-05-16) is NOT used to judge them. Judging block: 2026-06-15..2026-11-20 only (about 110 clean RTH sessions ex roll weeks); halves H1 2026-06-15..10-10 / H2 10-13..11-20 (hr-061; 2026-10-12 out of the split). Sealed 2025-05-17..2026-06-14 never read.

## Tests (Holm m = 3, day-block bootstrap B = 10,000, seed 20261123, one-sided alpha 0.025 before Holm)
- T1 MM4 exactly as in docs/MM_CANDIDATES_PREREG_20261123.md and scripts/msm/mm_candidates.py (J36 code, unchanged; same causal displacement quantile as the J36 run). Statistic: LIVE-band $ / fire (90.8 s lag, acd-style bar detection), plus the direction-placebo excess S1.
- T2 (A) T3 trigger unchanged (first 1-minute close outside the trailing-20-day same-minute |close - open_0930| band; reuse the look-279 code in scripts/fable_review_20261111/, grep it, hr-022), confined to fires 09:30-11:00 ET, one per day, exit = hold to 15:55 ET with a structural stop of 1.5 x ATR15 from entry (fixed now, not tuned). Statistic: LIVE-band $ / fire; placebo = random direction same entry/exit.
- T3 (B) MM4 restricted to days whose 09:30 open is outside the overnight value area (ONVAH / ONVAL exactly as scripts/day_regime_onva.mjs / look 310 define it, causal). Statistic: $ / fire on those days, AND the paired contrast outside-minus-inside reported (informational).
MDE80 for each test printed BEFORE any result. A test "holds up" only if: Holm 95% lower bound > 0, positive in both 2026 halves, beats its placebo. Expect low power (about 110 days, one fire a day at most): MDE80 likely $12-20 / fire; say so.

## Next steps (co-022)
- Holds up: a frozen forward shadow tracker (counts only, no orders), six-week cap 2027-01-04, then the sealed-window spend (spendSealedLook) only on the user's go.
- Positive but not significant: stays a lead; forward shadow tracker if positive in both halves.
- Negative: parked (second powered null retires MM4 only if MDE80 <= 0.015 ADR20).
