# Does a thick order book help VALUE_FADE setups (and a thin book hurt them)? (2026-12-17; explore, ONE counted test)

**Motivation (written before any outcome read):**
- Row 670 (`book_thickness_range`, PASS explore, p < 0.001) proved that a thin NQ order book for the time of day (`low z40`) predicts a **1.37x larger next-hour range** even after controlling for recent range, volume, and ADR20.
- Row 671 (`book_thickness_brk`, explore lean, p = 0.030) showed Break-and-Run trades leaned **+$115/trade better in thin books** (+$72 vs -$43; 20% vs 8% targets; 61% vs 71% stops), limited by small N (132 trades).
- Mean-reversion fades (`VALUE_FADE`) have the exact opposite payoff structure: they profit from **containment** and suffer stop-outs during expansion. With ~6,600 real non-blind RTH `VALUE_FADE` fires across ~105 depth sessions, this gives ~50x the sample size of Row 671 to test the mirror hypothesis.

**Data & Universe (strictly non-blind, non-sealed):**
- `scratch/lab/store/fires.parquet`: `win == 'RECENT'`, `is_cluster_primary == True` (hr-007), `~blind` (zero blind outcomes read), `filled_LIVE == True`, `dollars_LIVE.notna()`, `session == 'RTH'`, `bet_class == 'VALUE_FADE'`, `fired_sec` in `09:45:00..15:59:59 ET` (full 15 min of prior book; cv-051 flood excluded).
- Per-second NQ RTH depth `scratch/depth_persec_20261021` (same front-month matched files as Row 670), sessions `2026-07-23..2026-12-16` with >= 10 prior depth sessions.

**Causal Book Reading (hr-003, hr-020, cv-118):**
- For each fire at `fired_sec`, compute `d40 = median(b40 + a40)` over strictly prior seconds `[fired_sec - 900, fired_sec - 1]`.
- `z40 = log(d40)` minus the causal prior-20-session (>= 10) mean log book over that same 15-minute clock window.
- Causal rolling terciles (`Thin 1/3`, `Mid 1/3`, `Thick 1/3`) cut against the prior 20 depth sessions' `z40` distribution (no static cutoff, no full-sample leakage).

**Counted Test (ONE test):**
- `Thick 1/3` minus `Thin 1/3` mean `dollars_LIVE` (`sum(pnl)/N`, hr-062) > 0, day-blocked bootstrap (2,000 session resamples, one-sided `p <= 0.05`), AND positive in BOTH halves split at the `2026-10-12` confound boundary (hr-061). PASS = all.

**Described (not counted):**
- Stop-hit / target-hit / time-expired shares, MFE/MAE, Long vs Short, ACTIVE vs SHADOW, near-book `z10` (15m) and fast `z10_30s` (30s shock), quoted spread, structural contrast on `CONTINUATION_LEGACY` (expect sign flip: thin better than thick), and B0 live-book replay (`simulate_book`, hr-073) skipping `Thin 1/3` `VALUE_FADE` fires.
- Globex untouched here (depth extract is RTH-only, hr-002).

## Result 2026-12-17 (look 1756): NOT SHOWN
- 95 sessions (`2026-08-06..2026-12-16`), 6,332 non-blind primary filled RTH `VALUE_FADE` fires.
- **Counted test (`Thick 1/3 - Thin 1/3`):** **-$3.16/trade** (90% day-blocked CI `-$7.27..+$0.82`, one-sided `p = 0.908`), halves pre/post `2026-10-12`: `-$10.10 / +$0.50`.
  - `Thin 1/3`: N=2,926 (64d), `-$0.12/tr`, WR `39.9%`, stop `58.1%`, tgt `37.8%`, MFE `24.6` / MAE `21.0`
  - `Mid 1/3`: N=2,080 (76d), `-$2.41/tr`, WR `38.8%`, stop `58.9%`, tgt `35.9%`, MFE `23.6` / MAE `20.1`
  - `Thick 1/3`: N=1,326 (63d), `-$3.28/tr`, WR `38.7%`, stop `58.5%`, tgt `36.2%`, MFE `23.7` / MAE `20.8`
- Near-book `z10` median split (`+$0.06/tr`) and fast 30s `z10_30s` (`-$0.09/tr`): flat zero. Wide spread (`spr_30s > 0.75 pt`, N=1,088): `-$4.04` vs `-$1.01/tr` (fill cost drag).
- `CONTINUATION_LEGACY` contrast (N=909): `Thick - Thin = +$7.45/tr` (halves `+$35.96 / -$18.11`, not shown), but confirms Row 670's two-sided range expansion — `Thin 1/3` avg MFE `44.3` / MAE `47.2` pts vs `Thick 1/3` MFE `32.3` / MAE `31.3` pts.
- B0 replay skipping `Thin 1/3 VALUE_FADE`: changed 61 trades, `+$916` (`p_boot = 0.113`, jackknife `+$434`) — not shown.

