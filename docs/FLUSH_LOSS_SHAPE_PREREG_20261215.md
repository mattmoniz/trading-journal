# Prereg: `RTH_FLUSH` & `GLOBEX_FLUSH` — 9-Year Loss-Shape, Stop-Width & Vol-Context Audit (2026-12-15)

Frozen 2026-12-15 15:48 ET, before any 9-year outcome is read. Family / claim `flush_loss_shape_20261215`. Script `scripts/edge_plan/flush_loss_shape.py`. **6 counted tests** (Holm 0.10 across all 6).

## Why this test exists
Live `SHADOW` triage (`2026-08-01..2026-12-15`) flagged two high-signal candidates:
1. **`RTH_FLUSH` (`n = 56`, 56 days):** `61%` win rate, `61%` green days, `exW3 = +$31.1/tr`, but mean only `+$2.9/tr` because winners only pull back `34 / 71 pts` (med / p75 MAE) while the structural opposite-balance-edge stop averaged **`232 pts`** (rare `-$464` stop bombs wiping out 10 winners).
2. **`GLOBEX_FLUSH` (`n = 42`, 42 nights):** `+$44.1/tr` (`exW3 = +$78.1`), `50%` WR, `100%` green months, clean stop geometry (`120 pt` stop vs `37 / 72 pt` winner MAE).

## Data (Calibration Only — Held-Back Untouched)
- `V.frame('NQ', 'calib')`: NQ stitched 1-min bars `2016-09-09 .. 2025-05-16`. Held-back (`2025-05-17+`) is NOT touched.
- Costs: 1 MNQ (`$2/pt`, `$2` round-trip cost, `Q.COST = 1.0 pt`), priced at ADR 637.9 (primary) and 910.4 (today's scale).

## Exact Mechanics (Parity-Checked Against `server/services/flushMechanics.js`)
- `BALANCE_ESTABLISH_BARS = 30`.
- `RESOLUTION_THRESHOLD = 0.08 × ADR20` (volatility-scaled equivalent of live `50 pts` at ADR `638` so `2016–2025` is scale-consistent; fixed `50 pts` on `2021–2025` also described).
- **`RTH_FLUSH` trigger:** First RTH bar (`09:30–15:59 ET`) closing beyond ONH/ONL (from `18:00–09:29 ET`) or IB high/low (`>= 10:30 ET`, using `09:30–10:29 ET` IB), whichever comes first. Entry at next bar's open after the resolution bar closes.
- **`GLOBEX_FLUSH` trigger:** First overnight bar (`18:00–09:29 ET`) closing beyond prior-day RTH Value Area (`PD_VAH` / `PD_VAL`, volume-spread profile per `hr-021`). Continuation = resolution direction agrees with departure direction; Reversal = opposite (described beside). Entry at next bar's open after resolution bar closes.
- **Zero-contiguity-lookahead exit walker:** Walks real bars up to `H` wall-clock minutes (same contract only, stops before any `> 30m` maintenance halt or RTH close `15:55` for RTH / `09:25` for Globex).

## 6 Counted Tests (Holm 0.10 over all 6)
**RTH_FLUSH:**
1. `RTH_STRUCT_60m`: Two-sided day-blocked bootstrap of `mean(Y) != 0` using structural opposite-edge stop, `60m` hold.
2. `RTH_TIGHT_60m`: Two-sided day-blocked bootstrap of `mean(Y) != 0` using tighter `0.10 ADR20` stop (capped at structural stop if tighter), `60m` hold.
3. `RTH_C4_SPLIT`: Top vs bottom causal tercile of `C4_IMPLIED_WIDE = prior_VXN / 100 / sqrt(252) * entry / ADR20` on `RTH_TIGHT_60m`.

**GLOBEX_FLUSH (Continuation):**
4. `GBX_STRUCT_120m`: Two-sided day-blocked bootstrap of `mean(Y) != 0` using structural opposite-edge stop, `120m` hold.
5. `GBX_TIGHT_120m`: Two-sided day-blocked bootstrap of `mean(Y) != 0` using `0.10 ADR20` stop (capped at structural stop), `120m` hold.
6. `GBX_C4_SPLIT`: Top vs bottom causal tercile of `C4_IMPLIED_WIDE` on `GBX_TIGHT_120m`.

## Survival Bar (Frozen)
- Holm `q < 0.10` across all 6 counted tests;
- Same sign in both halves (`< 2021-01-01` vs `>= 2021-01-01`), both halves positive;
- `top5_share < 50%`;
- Net USD at ADR 637.9 `>= +$5.00/trade` (after `$2` MNQ RT cost).

## Beside (Described)
- `GLOBEX_FLUSH_REVERSAL` (continuation vs reversal comparison).
- Full Stop × Hold grid (`0.06 / 0.08 / 0.10 / 0.12 / structural` × `30m / 45m / 60m / 120m / session-end`).
- Loss anatomy (instant losers vs worked-first vs green-unstopped; winner median & p75 MAE vs stop).
- Long vs Short, Trade / Day / Month / Year win %, `ex-worst-3d`, Max DD, and correlation with NQ `POC_JOIN C4`.
