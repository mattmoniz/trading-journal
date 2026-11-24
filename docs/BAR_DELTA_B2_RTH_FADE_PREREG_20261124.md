# Pre-Registration: B2 RTH short signal, traded as a FADE (one cell, untouched data)

Written 2026-11-24 (from `date`) BEFORE the fade script exists and before any outcome of this cell on untouched data is read. Family `bar_delta_b2_rth_fade_20261124`; claim slug `bar_delta_b2_rth_fade_20261124`. Parent: `docs/BAR_DELTA_B1_B2_PREREG_20261124.md` (run 1, look 502, explore only). User go 2026-11-24 ("go for it") to the single-cell follow-up Claude proposed.

## 1. Why this cell and what it is NOT
- Run 1 (explore 2023-04-10..2025-05-16) found no lead in 8 cells. One cell, B2 RTH short (N 55, 49 days), had GROSS -6.64 points at h = 15, i.e. the opposite trade (buy after the B2 short signal) would have grossed +6.64 and netted about +4.6 points at the 2.0-point cost. It was spotted AFTER seeing the results, it is 1 of 8 cells, and its explore CI was wide. Its explore number is therefore biased upward (winner's curse); it is the reason to test, not evidence.
- This test is ONE counted test. Nothing else (B1, B2 long, Globex, other horizons, brackets) is tested. The B1/B2 explore verdicts stand as NOT SHOWN.

## 2. Definition (frozen; no parameter changes)
- Signal: exactly the B2 RTH signal logic in `scripts/lib/barDeltaB1B2.mjs` (the parent prereg, sections 2-3, with its de-overlap rule where long AND short signals both block the next 15 bars), RTH arm, taking only signals with side = short (a sweep above the prior 20-bar high at a VWAP z >= +1.5 with heavy buying that closed in the lower 45 percent, then a down flip bar).
- Trade: the OPPOSITE side, i.e. LONG at `O[t+1]`, exit at `C[t+15]`, no stop or target (directional test only, as in the parent). Net = `(C[t+15] - O[t+1]) - 2.0` points ($2/pt MNQ, cost from `server/config/instruments.js` plus 1.0 point assumed slippage); `rNet = net / ATR14[t]`.
- Contract rolls, bad-bar dates and missing exit bars: dropped by the same code as the parent (roll / bad-date / no-exit counters printed).

## 3. Data (both untouched by any outcome read of this idea)
- SEALED window 2025-05-17..2026-06-14: spent ONCE through `spendSealedLook()` under this family (hr-023). The NQ bar repair of 2026-11-10 means the 2025-05..08 bars are tick-verified; the script still drops signals touching `bad_dates` (2025-06-15, 2025-09-17/18, 2025-11-27).
- FORWARD window 2026-06-15..2026-11-23 (last complete day; 2026-11-24 partial, excluded): read in the SAME run as a second window and logged as a FORWARD look. Baselines for early signals use up to 20 earlier sessions' prices and volume only.
- Expected N BEFORE any outcome (a signal COUNT only, no outcome computed, 2026-11-24): sealed window B2 RTH shorts = 30 on 24 days (long 37). The forward window adds about 15 more. So N is about 45 in total.
- Pooling is by design: ONE counted test over sealed + forward, with each window also reported alone.

## 4. Statistic, test and power
- Counted statistic: `sum(rNet)/N` over the pooled fade trades (hr-062); inference by day-block bootstrap, 10,000 draws, seed 20261124, one-sided (mean > 0), alpha 0.10, a single test so no Holm. Also reported in points and dollars.
- POWER STATEMENT (co-025): with N about 45 the MDE will be about 8 points, above the 7-point (0.015 ADR20) bar, so this test is UNDERPOWERED by design. A null here can PARK the fade, never retire it, and does not count toward the two-nulls retirement rule. A pass would be a lead that is already shrunk for selection by requiring the placebo and the two-window check below.

## 5. Lead / park rules
- LEAD requires ALL of: one-sided p < 0.10; day-block 95 percent CI lower bound above zero; N >= 20 on >= 10 distinct days; mean `rNet` > 0 in BOTH the sealed window and the forward window; mean without the 3 best days > 0 (the N is too small for 5); observed mean above the 95th percentile of the random-direction placebo (same signal bars, 1,000 draws, cv-029).
- LEAD -> a forward SHADOW log of the B2 RTH short fade (log only, no Sim1 orders), a bracket addendum prereg, a stated re-read; hr-003: every fixed threshold in B2 is replaced by a rolling-distribution rule before any live use.
- NOT SHOWN -> PARKED. No further B2 RTH reads before about 2027-06 (a year of new signals, ~30 more). Recorded with the exact N, CI and MDE.
- Sensitivities (uncounted): cost 3.0 points; RTH sessions with volume above 2x the median of the previous 20 sessions removed (hr-070); decay h = 1, 3, 5, 10, 15, 20.

## 6. Procedure (cv-111: check and sealed run are SEPARATE commands)
1. `node scripts/bar_delta_b2_fade_20261124.mjs --check`: on the EXPLORE window only; must reproduce run 1 exactly (55 B2 RTH shorts; fade gross +6.64 points = minus the run-1 gross; one `logLook` EXPLORE row with tests = 0, a pipeline check). Must pass before step 2.
2. `node scripts/bar_delta_b2_fade_20261124.mjs --run`: `spendSealedLook()` for the sealed window, `logLook` FORWARD for the forward window, then the report. Run once; never re-run to "fix" a number.
3. After the run: `recordClaim()`, register row 153 (next test + retire rule), research-index rebuild (co-023), and an independent re-derivation of two or three trades from raw SQL (cv-020).
