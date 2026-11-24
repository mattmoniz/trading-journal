# Pre-Registration: bar-delta models B1 (compressed breakout + delta) and B2 (absorption reversal at a VWAP extreme), directional test only

Written 2026-11-24 13:3x ET (from `date`), BEFORE any script exists and before any outcome is read. Origin: an outside review of the liquidity-pull work (pasted by the user 2026-11-24) proposed three bar-level models; the user asked for this pre-registration after Claude's review of the spec (z-score floor, time-of-day baselines, multiplicity, cost basis). Family `bar_delta_b1b2_20261124`. Claim slugs: `bar_delta_b1_20261124`, `bar_delta_b2_20261124`. This is an EXPLORE test: a pass is a LEAD, never a promotion (co-024).

## 0. What is NOT tested and why
- **Model A (signed range-to-depth):** not run. It is the original vacuum Ratio idea; the real-depth version already failed (order-book Stage 1a NOT PASSED, look 415; direction 50.2 percent on 9,116 onsets; claim `vacuum_direction_vs_magnitude`). A bar-level depth proxy would be weaker than what exists.
- **OFI (order-flow imbalance) over a short window:** not run here; parked as a separate possible test (needs live BBO logging, alpha decays in seconds).
- **The inversion diagnostic (fade B1):** NOT part of this family. A significantly negative net mean is reported as a lead; testing the opposite sign needs its own prereg on an untouched window (no post-hoc sign flip).
- **Brackets / stop / target:** not part of the counted tests. They run only for a cell that passes section 6, under a short addendum written before that run.

## 1. Data and causality
- **Bars:** `price_bars_primary`, symbol NQ 1-minute bars, stamped at bar START (close at ts+59s, cv-118). Signals are evaluated at bar `t` close and enter at `O[t+1]`. Every `price_bars_primary` query carries BOTH ts bounds (cv-009). Dates via `etDateOf()` / `dayEq()` (cv-116), not `ts::date`.
- **Delta:** `Delta = ask_volume - bid_volume` from the same bar row. Checked 2026-11-24: for every month 2023-04..2025-05 `bid_volume + ask_volume = volume` exactly and no bar has a zero split, so delta is a real aggressor split, not an up/down-close estimate. `DeltaPct = Delta / max(volume, 1)`.
- **Volume validity (hr-070):** `price_bars_primary` RTH volume is inflated ~2.7x on some mid-2025 dates. The explore window ends 2025-05-16, but the script first lists any explore date whose RTH volume is above 2x the median of the previous 20 sessions and runs every counted test a second time without those dates (reported, not counted). Volume and delta z-scores below use a same-time-of-day baseline, which already dampens this.
- **Contract rolls:** a signal is dropped if the contract code changes anywhere in `[t-60, t+h]` (use the stitch table `scripts/lib/data/nq_roll_stitches.json` / `nqRollStitch.mjs`); no indicator is carried across a roll.
- **Cost:** `CostPts = 2.0` points per round trip, taken from the MNQ ground truth (`server/config/instruments.js`: $2/pt, $2 round-trip commission) plus 1.0 point assumed slippage ($2), i.e. $4. Bars are NQ-priced, P&L is MNQ. The cost is an explicit parameter; a 3.0-point sensitivity is reported (not counted). hr-005 checked: no NQ $/pt or commission constant is used.

## 2. Shared definitions (all strictly causal)
- `TR`, `ATR14 = EMA(TR,14)`, `Eff = |C-O| / max(TR, 1 tick)`, `ClosePos = (C-L)/max(H-L, 1 tick)`, as in the review text.
- **Same-time-of-day z-score** (replaces the review's 50-bar z-score, which mostly flags the open and close): for a quantity `X` at minute-of-session `m` on day `d`, `ZTOD(X) = (X - median) / (1.4826 * MAD)`, median and MAD taken over the SAME minute-of-session `m` (plus or minus 2 neighbouring minutes) on the previous 20 sessions of the same session type (strictly earlier dates). Needs at least 15 prior sessions with data, else no signal (warm-up is skipped, not filled).
- **VWAP z-score:** `TP = (H+L+C)/3`; VWAP and the volume-weighted SD of TP around VWAP accumulate from the session anchor (RTH: 09:30 ET; Globex: 18:00 ET). Floor on the SD (replaces the review's 1-tick floor): `SD_eff = max(SD_VWAP, median over the previous 20 sessions of SD_VWAP at the same minute-of-session)`. `ZV = (C - VWAP) / SD_eff`. No fixed warm-up clock time; the minute-of-session median floor does that job.
- Thresholds from the review (compression ratio 0.85, Eff 0.65, ClosePos 0.55/0.45, |ZV| 0.5 and 1.5, |ZTOD(Delta)| 1.5, ZTOD(volume) 1.0, DeltaPct 0.15, 20-bar extreme) are kept AS SPECIFIED for this one test because the point is to test that spec, not to tune it. They are NOT recalibrated, NOT swept, and any change is a new prereg. hr-003 is acknowledged: if a cell passes, the forward arm must replace each with a rolling-distribution rule before any live use.

## 3. Signals (exactly the review's rules with the section-2 substitutions)
- **B1 long, at bar t:** `AvgTR5 <= 0.85 * AvgTR50` (bars t-5..t-1 vs t-50..t-1); `C > max(H[t-20..t-1])`; `ZV >= +0.5`; `Eff >= 0.65` and `1.0*ATR14[t-1] <= TR <= 2.0*ATR14[t-1]`; `ZTOD(Delta) >= +1.5` and `DeltaPct >= +0.15`; `ZTOD(Volume) >= +1.0`. Short = mirror (low break, ZV <= -0.5, ZTOD(Delta) <= -1.5, DeltaPct <= -0.15; compression, Eff/TR band and volume conditions identical).
- **B2 long, at bar t (trap on t-1, flip on t):** `L[t-1] <= min(L[t-21..t-2])` and `ZV[t-1] <= -1.5`; `ZTOD(Delta)[t-1] <= -1.5` and `ZTOD(Volume)[t-1] >= +1.0`; `ClosePos[t-1] >= 0.55`; `C[t] > O[t]`, `C[t] > C[t-1]`, `L[t] >= L[t-1]`, `Delta[t] > 0`. Short = the review's mirror.
- **Session windows:** RTH arm: new signals only when bar close is 09:35..15:30 ET (09:30-09:34:59 is also the standing dead zone, cv-057). Globex arm: its own VWAP anchored 18:00 ET, signals 18:30..08:30 ET (cv-056 first-30-minute rule); RTH-only and Globex-only quantities are never mixed. Assume Globex may reverse (hr-039): it is tested from scratch with the same sign convention, not loosened from RTH.
- **One signal at a time (matches the later bracket sim):** after a signal at `t`, no further signal of the same model and arm until bar `t + h_primary`. The same de-overlap rule is used for the directional test and any later bracket run, so the populations match.

## 4. Counted tests (8) and primary horizon
Cells = model {B1, B2} x session {RTH, Globex} x side {long, short} = 8 counted tests, Holm alpha 0.10 over all 8. Side and session are separate cells (not pooled, cv-033, hr-002). Primary horizon fixed now, inherited from the review text and not chosen from data: **B1 h = 10 bars, B2 h = 15 bars**. Other horizons (1, 3, 5, 20) are a descriptive decay curve, not gates.

Metric per signal: `r_net = (Sig * (C[t+h] - O[t+1]) - CostPts) / ATR14[t]` and the same in points and dollars (`pts * 2`). The counted statistic is `sum(r_net) / N` over the cell's signals (hr-062, not a day-weighted point estimate); inference is a day-block bootstrap (resample trading days, 10,000 draws, seed 20261124), one-sided for mean `r_net > 0` in the pre-stated direction, then Holm.

## 5. Controls and descriptive outputs (uncounted)
- **Placebo (cv-029):** same signal bars, direction drawn at random (fixed seed, 1,000 draws), reported as the distribution of the placebo mean `r_net`; the observed mean is placed against it.
- **Gross vs net:** `sum(Sig * dC)` before cost, so the friction share is visible.
- Per cell: N, distinct days, top-5-days share of N, mean and median (cv-075), three chronological terciles, mean without the 5 best days, signals per day, hold-bar overlap check, delta/volume warm-up skips, dropped-for-roll count, and the share of signals in the first hour (to show whether the VWAP floor still leaves an opening concentration).
- **Power (co-025):** before reading any mean, the script prints each cell's SD of `r_net` and N and the minimum detectable effect at the day-block level (in ATR units and points). A cell with N below 20 is called not decisive (hr-008); a cell whose MDE exceeds 0.015 ADR20 (~7 points) is "underpowered", which can never count toward retirement.

## 6. Pass / park / retire rules
- **LEAD (per cell):** Holm p < 0.10 AND day-block 95 percent CI above zero AND positive in all three chronological terciles AND positive without the 5 best days AND N >= 20 on >= 10 distinct days AND the observed mean above the 95th percentile of the placebo. A lead gets only a forward SHADOW log (no Sim1 orders), a bracket addendum prereg, and a stated re-read.
- **NOT SHOWN (cell or model):** reported with exact estimate, N, days and CI. One powered null = PARK with a written next step (never retired on one test). Retire only after two pre-registered nulls each with MDE <= 0.015 ADR20 (co-025), and only the user revives.
- **Negative result:** a cell with a CI entirely below zero is logged as a lead for a SEPARATE fade prereg on untouched data; it does not count here.

## 7. Windows and ledger
- Explore only: 2023-04-10..2025-05-16. The sealed window 2025-05-17..2026-06-14 is NOT touched and no `spendSealedLook()` is called. Forward dates are not read.
- Before any script reports numbers: `logLook({ family: 'bar_delta_b1b2_20261124', kind: 'EXPLORE', tests: 8, ... })` (hr-023); results via `recordClaim()` (hr-024), a register row with next test and retire rule, and a research-index rebuild (co-023). A candidate-queue line is not needed (user-requested). A next-step tree goes on the card (co-022): lead -> forward shadow + bracket addendum; not shown -> parked with MDE.
- Script: `scripts/bar_delta_b1b2_20261124.mjs`, with unit tests for the causal baselines (a shuffled-future placebo that must fail if any feature peeks ahead, cv-007 label permutation preferred) and an `await`-everything exit (hr-060). The script reuses the repo's own bar loader and roll-stitch helper (hr-022) and does not re-implement them.

## 8. Next steps
1. Build the script and unit tests; run the lookahead check first as its own passing command.
2. Run the counted tests once (one look, 8 tests), record the claim and register row.
3. Report plainly: per-cell table, what could not be shown, and the next step from section 6.

## 9. Build addendum (2026-11-24, written after the script and the lookahead tests passed, BEFORE any outcome was computed)
- Files: `scripts/lib/barDeltaB1B2.mjs` (signal logic), `scripts/bar_delta_b1b2_20261124.mjs` (`--signals-only` prints counts only; `--run` logs the ledger look first), `scripts/test_bar_delta_b1b2.mjs` (11 causality/unit checks, all PASS).
- Missing minutes: a signal needs every bar in its lookback windows (50 bars of TR, 20-21 of high/low) to exist. Minutes with no trades have no bar in the store; they are NOT filled. This removes many Globex candidates (the thin hours), so Globex cells describe continuously traded stretches only. Counted per cell as `missing`.
- Baseline seed bars (2023-03-20..2023-04-09) are read for prices and volume only, to seed the 20-session baselines; signals start 2023-04-10.
- Bootstrap p is the percentile form: share of 10,000 day-block resampled means at or below zero (plus one). Terciles are 3 chronological groups of the cell's own signals. MDE = 2.123 x the bootstrap SD of the mean (one-sided 0.10, 80 percent power).
- Signal counts seen before any outcome (counts only): B1 RTH 447, B1 Globex 754, B2 RTH 120, B2 Globex 536 (long+short). Thin cells (B2 RTH, about 55-65 per side) will be underpowered and are reported as such.
