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

## Amendment: FORWARD TRACKER (T2 Open-Noise-Band Breakout Held to 15:55 ET, frozen 2026-11-23)

Status: **FROZEN** at commit `hydrogen/J39-noiseband-forward` (2026-11-23), written before any forward session (`>= 2026-11-24`) exists.

- **Scope & setup (Register row 139, claim `mm4_followups_2026_20261123`):** Test T2 (`scripts/msm/run_mm4_followups_2026.py` after the 11-23 entry fix, imported by `scripts/msm/noise_band_hold_forward.py`, `hr-022`). Look-279 open-noise-band breakout confined to `09:30-11:00` ET, at most one fire per clean RTH session, MARKET entry (`(-1e9, 1e9)` open entry zone, `cv-126`) at the LIVE band using the frozen `acd` lag (`scripts/lib/data/live_lag_frozen_20261122.json`, `by_source.acd.p50 = 90.19 s`), hold to `15:55` ET, stop `1.5 x ATR15` from the signal close.
- **Forward window:** Clean RTH sessions (excluding NQ roll weeks) starting `2026-11-24`. The trailing 20-session `|close - open_0930|` band is seeded causally from clean RTH sessions strictly prior to `2026-11-24` (from `2026-06-15`, never reading the sealed window `2025-05-17..2026-06-14`).
- **Primary statistic:** LIVE-band `$ / fire` (`pnl_live`), plus direction-placebo excess `S1_live = (pnl_live - pnl_live_flip) / 2`.
- **Interim futility (J25 rule, no early success):** Checked at `n = 20` (Look 1, `t_1 = 1/3`) and `n = 40` (Look 2, `t_2 = 2/3`) accrued fires using 1-day day-block bootstrap (`B = 10,000`, seed `20261123`) on `pnl_live` to compute `Z_k = mean_k / SE_k` (if `SE_k = 0` and `mean_k <= 0`, `Z_k = -inf`). Stop for futility iff one-sided conditional power `CP_obs(Z_k, t_k) = Phi((Z_k / sqrt(t_k) - 1.960) / sqrt(1 - t_k)) < 0.10` (`Z_1 < 0.527` at `n = 20`; `Z_2 < 0.996` at `n = 40`), yielding `STOPPED FOR FUTILITY at look k`; otherwise `CONTINUE`. No early-success stop.
- **Final read & six-week cap:** Read at `n = 60` forward fires OR the six-week calendar cap `2027-01-04` (`docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md`), whichever comes first. At `2027-01-04` if `n < 60`: blind futility-only sorting (`n < 20` -> `TOO RARE TO JUDGE IN SIX WEEKS`; `n >= 20` -> blind J25 futility check `CONTINUE` / `STOPPED FOR FUTILITY`). At the `n = 60` final read, **pass** requires: one-sided 95% day-block bootstrap lower bound > 0 on `pnl_live`, positive in both forward halves, and beats direction placebo (`S1_live > 0`).
- **Blindness:** Counts only (`fires`, `days`, `last_date`, `futility_status`) are written to `forward_variants_counts.json` until the read; P&L, means, CIs, `Z_k`, and `CP_obs` stay hidden.
