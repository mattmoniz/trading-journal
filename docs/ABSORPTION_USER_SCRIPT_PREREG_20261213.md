# The user's "Causal Institutional Absorption" backtest, run as given (register row 488), 2026-12-13

**Status:** FROZEN 13:21 ET 2026-12-13, before any result on our data was seen. The random-walk demo had already been run (it reads no market data).

## What
The user pasted a complete script on 2026-12-13 ~13:17: "Can you run this in the meantime for me and tell me what you find". It is saved VERBATIM as `scripts/mining/absorption_backtest_user_20261213.py` (789 lines, sha256 prefix `d32b67daf0075730`). Its own `Config` is labelled "Pre-Registered Frozen Configuration", and we change none of it.

The strategy is a long-only, MNQ, RTH-entry trade:
- a bounded sweep below a level (prior-day RTH low, the overnight low, a 5-bar swing low, or session VWAP);
- selling effort that does not move price (absorption);
- a positive-delta lift back above the level;
- entry at the next bar's open, stop below the sweep low, target 1.5R, flat at 16:45 ET.

The script includes two controls:
- PLACEBO_LOCATION: the same absorption trigger away from any level;
- CONTROL_DELTA_BLIND: the sweep and reclaim with no delta.

## Data
- 1-minute NQ bars with bid and ask volume from our Sierra tick files (`scratch/stat_model/bars_1m/NQ*.parquet`), front contract by the causal roll calendar (`scratch/stat_model/roll_NQ.parquet`). delta = ask_volume - bid_volume.
- Windows:
  - **explore** 2016-09-09..2025-05-16;
  - **recent** 2026-06-15..2026-12-11, reported separately.
- The sealed 2025-05-17..2026-06-14 stays out. Pre-2016 (the vault) is not read and not available in this cache.
- The driver `scripts/mining/absorption_backtest_run.py` runs the script's own `prepare_causal_arrays` + `run_backtest` one calendar year at a time, because the script's per-day mask loop is quadratic in the number of days. It then pools the trades and calls the script's own `print_report`. Each year loses only its first ~100 bars of warm-up.

## Costs
- As written: $1.24 round trip plus 1 tick of slippage on market entries and stops.
- House cost (hr-005): $2.00 round trip, the same slippage.
- The verdict uses the HOUSE cost.

## Reading rules (one counted test: MAIN, market entry, 1.5R, explore window, house cost)
- **WORKS:** all three of:
  - MAIN mean R > 0, with the 90% block CI of daily net P&L (`scripts/quant/validate.py` `block_ci`) above 0 and `stationary_boot_p` < 0.05;
  - MAIN beats BOTH controls in the script's paired day-blocked bootstrap (p < 0.05 each);
  - recent window the same sign.
- **LEAN:** MAIN is positive with p < 0.10 but a control is not beaten, or recent is the other sign.
- **NOT SHOWN:** anything else.
- Described only (no verdict): passive_retest entry, the as-written cost, by level type, by year.
- hr-002: the script allows RTH entries only, so Globex is NOT tested here; recorded as an open gap if MAIN works.
- Next-step tree:
  - WORKS: a forward paper log (no orders), and a Globex run under its own prereg.
  - LEAN: report it and park it with its MDE.
  - NOT SHOWN: park it. Related rows 144 / 145 (delta-absorption sweep reversal at levels, 2026-11-24) were negative too. This is a different, fully specified rule, so it is not a co-025 retirement count without the user.

## Addendum A, 13:22 ET: the author's own pass/fail gates (the user pasted them before any result on our data was seen)

These REPLACE the WORKS rule above as the primary verdict. A setup is kept only if it passes ALL four, read at the HOUSE cost (hr-005). The as-written cost is reported beside.

| Gate | Pass condition |
|---|---|
| G0, null test | `--demo` on a random walk: mean R near or below 0. Already run: MAIN -0.023 R, PASS. |
| G1, edge after costs | MAIN's day-blocked 95% CI lower bound for mean R (the script's own `summarize_trades`) is strictly above 0. |
| G2, the location filter | MAIN - PLACEBO_LOCATION daily P&L difference is positive with p < 0.05 (the script's `paired_day_bootstrap`). |
| G3, order flow beats price | MAIN - CONTROL_DELTA_BLIND is positive. If the delta-blind sweep-and-reclaim ties or beats MAIN, the delta part is dropped. "Positive" is read as a mean difference above 0; its p is reported. |
| G4, asymmetric drift | At +5 and +15 bars, MAIN's mean MFE exceeds |MAE| "meaningfully". The author gave no number, so it is set here before seeing results: **MFE / |MAE| >= 1.2 at both horizons**. |

- The validate.py block CI and stationary p stay as a cross-check (cv-020). If they disagree with G1, both are reported.
- The recent window (2026-06-15..12-11) is reported against the same gates. It is not a gate.

## Addendum B, 13:23 ET: the author's bidirectional version (v2), written before ANY v1 or v2 result on our data was seen

The user pasted v2 at ~13:23 with "You can run this too". Its additions:
- long AND short (resistance distribution at PDH / ONH / swing highs / VWAP, mirrored);
- a `--side both|long|short` switch;
- `--export-trades`.

It is saved VERBATIM as `scripts/mining/absorption_backtest_user_v2_20261213.py`. The same data, windows, costs and driver approach are used (`scripts/mining/absorption_backtest_run_v2.py`). Its PostgreSQL loader is NOT used: our `price_bars` has no bid/ask volume, and its volume is unreliable on some dates (hr-070). The same .scid-built minute bars feed it instead.

**Counted:**
- The `--side both` run.
- Gates G1-G4 (Addendum A) are applied to MAIN overall AND to each side separately. For the per-side G2 / G3, the paired day bootstrap compares MAIN::side with the SAME side of each control.
- Two sides means Holm over 2 on G1's one-sided p (the script's own day-blocked p).
- A side is kept only if it clears all four gates on its own, after Holm.

**Described, confirming only:**
- The isolated `--side long` and `--side short` runs, as the author advises for a side that clears.
- Positions in the both-sides run block each other (one position at a time), so the isolated runs can differ.
- Null check G0 for v2: `--demo --side both`, read on both sides.

**Honesty note:** v1 (long only) and v2's long side are almost the same rule. If v1's result is read before v2's, v2's long side is not new information. Only v2's short side is new.

Chart audit: the MAIN trades of the explore and recent windows are exported to CSV (`scratch/absorption_user_20261213/v2_main_trades_*.csv`) for checking against charts. They include signal_idx, entry_price, level_name, exit_reason and the entry timestamp.

## Result 1, v1 (long only), 13:29 ET: FAILS the author's gates (look 1366)

Run: `scripts/mining/absorption_backtest_run.py`, exit 0. Output: `scratch/absorption_user_20261213/{run.log,summary.json,trades.parquet}`. Read at HOUSE cost ($2.00 RT); the as-written $1.24 figures are in the log and tell the same story.

| | Explore 2016-09..2025-05 | Recent 2026-06-15..12-11 |
|---|---|---|
| MAIN trades | 13,740 (2,220 trade days) | 547 (124 days) |
| Win rate / PF | 39.0% / 0.85 | 38.2% / 0.85 |
| Mean R, day-blocked 95% CI | -0.174 [-0.195, -0.153] | -0.117 [-0.218, -0.013] |
| $ per day (validate.py), 90% block CI | -16.45 [-19.66, -13.13] | -19.35 [-38.17, -1.52] |
| G1 edge after costs (CI lower bound > 0) | **fail** | fail |
| G2 vs placebo location ($/day, p) | -3.83, p 0.93: **fail** (placebo mean R -0.180, the same) | +3.90, p 0.39: fail |
| G3 vs delta-blind ($/day, p) | +19.92, p 0.0000: passes as written, see note | +36.22, p 0.015 |
| G4 MFE / abs(MAE), +5b / +15b | 0.89 / 0.90: **fail** (needs 1.2) | 0.98 / 0.92: fail |

- **G3 note:** the "pass" is losing less by trading less, not an order-flow edge. Delta-blind takes about twice the trades (27,898 vs 13,740), and both lose: per trade, -0.192 R for delta-blind vs -0.174 R for MAIN. A losing rule that fires half as often loses about half as much per day.
- **Every year 2016-2025 is negative** (-0.08 to -0.39 R), and so is every level (ONL -0.10, PDL -0.14, swing lows -0.18, VWAP -0.19). Exits: 8,209 stops, 5,148 targets, 365 at the session flat. Median risk 11.3 pts.
- **Passive retest (described):** explore -0.145 R; recent -0.024 R (+0.012 at $1.24). Nothing.
- **G4 shape:** after the signal, price went further against the long than for it (ratio about 0.9). The placebo entries show the same ratio, so the location and the absorption read add nothing to what any entry there sees.
- **Verdict v1: NOT SHOWN, a clean null on 8.7 years plus the recent half year.** It agrees with rows 144 / 145 (delta absorption at levels, negative 2026-11-24).

## Addendum C, 13:36 ET: the same v2 script on bars built from every trade (500 contracts), written before any result on these bars was seen

**Why.** The user, ~13:33: "Here's some self-criticism from Gemini, apparently this needed to be run on tick level data. Can you run it on tick level data?" Gemini's text itself was not in the paste.
- The script's own Config says so too: `use_vol_spike_filter: False  # Set True for time bars; False for volume bars`. The author wrote it for VOLUME bars. The minute-bar runs above fed it time bars, with that filter left off (the frozen default), which is not how the author said to run time bars.
- The house note of 2026-12-04 agrees: order-flow ideas are built from every trade; bars only score the trade.

**Input.**
- `scratch/volbars500_10y/<date>.bars.tsv`: 500-contract bars built from the 10-year tick store by `scripts/fire_sim/build_volbars_500.py`, the live tell sidecar's own rule (`barbuilder.SessionBars('split')`). 500 contracts is the size of the user's own Sierra chart; not chosen for this test.
- 12-02..12-11 were built today (all trades had a known side).
- delta = volume traded at the ask minus volume traded at the bid, per bar, from the aggressor side of each trade.
- Timestamp = the bar's END: the moment the bar is complete and known, from the seconds since 18:00 ET open.
- Windows unchanged: explore 2016-09-09..2025-05-16, recent 2026-06-15..12-11; sealed out (the cache skips it).

**Script.** v2 unchanged, Config defaults. Every bar-count parameter (100-bar medians, ATR 14, swings k 5, VWAP cooldown 20, retest 3, MFE / MAE at +5 / +15 / +30 bars) now counts 500-contract bars, as designed. The volume-spike filter stays off, as the author specifies for volume bars. House cost $2.00 RT beside the as-written $1.24.

**Counted.** A NEW look with tests = 2: a new input to the same rules counts as a new test. Same rules as Addendum B:
- side=both;
- G1-G4 overall and per side, per-side controls on the same side;
- Holm over 2 sides on G1's one-sided p;
- isolated `--side long` / `--side short` runs described only;
- MAIN trades exported to `scratch/absorption_user_20261213/v2_vol500_main_trades_{explore,recent}.csv`, with signal / entry / exit times.

**Disclosed, not excluded.**
- 22 roll evenings: the builder drops the 18:00-24:00 evening when the previous day's file is another contract, so that night's overnight low covers only the hours after midnight.
- On a roll day, the prior-day low comes from the previous contract (one day per quarter; the level is then far from price).

**Honest prior.** Two related tests already used these bars or these ticks:
- Row 144 (500-contract bars, a delta-absorption sweep reversal at major levels): NOT SHOWN. Row 145's variant search left a thin SHORTS-only lead.
- Rows 286-291 (12-04, tick-level absorption read four ways): no information.

The prior is low. v2's short side is the one place a result would be new, and it matches row 145's lead.

## Result 2, v2 bidirectional, 1-minute bars (Addendum B): FAILS on both sides

`scripts/mining/absorption_backtest_run_v2.py`; log `scratch/absorption_user_20261213/v2_run.log`. House cost; explore 2016-09..2025-05-16.

| | MAIN both | LONG | SHORT |
|---|---|---|---|
| Trades | 22,892 | 11,628 | 11,264 |
| Mean R, 95% CI | -0.193 [-0.210, -0.177] | -0.176 [-0.199, -0.154] | -0.211 [-0.234, -0.187] |
| G1 / G2 / G3 / G4 | fail / fail / pass* / fail | fail / fail / pass* / fail | fail / fail / pass* / fail |

- *G3 is the same trade-count effect as v1: delta-blind takes about twice the trades at about the same per-trade loss.
- Recent 2026-06-15..12-11: LONG -0.116 R; SHORT +0.011 R (CI -0.097..+0.122, p 0.42, Holm 0.84); placebo shorts -0.014. No edge.
- Every explore year is negative on both sides.

## Result 3, v2 on tick-built 500-contract bars (Addendum C, look 1368): FAILS on both sides

`--bars vol500`; log `scratch/absorption_user_20261213/v2_vol500_run.log`. House cost.

| | MAIN both | LONG | SHORT |
|---|---|---|---|
| Trades (explore) | 35,874 | 17,972 | 17,902 |
| Mean R, 95% CI | -0.179 [-0.193, -0.165] | -0.166 [-0.184, -0.147] | -0.192 [-0.212, -0.173] |
| Placebo mean R | -0.227 | -0.232 | -0.222 |
| Delta-blind mean R | -0.216 | -0.207 | -0.226 |
| G4 MFE / abs(MAE), +5b / +15b | 0.93 / 0.97 | 0.92 / 0.95 | 0.94 / 0.98 |
| Gates | G1 fail, G2 fail (p 1.0), G3 pass*, G4 fail | same | same |

- On volume bars the absorption read is slightly LESS bad per trade than the delta-blind version (by about 0.04 R) and than the placebo. It is still a loss of about -0.17 to -0.19 R a trade after costs. The order-flow part trims the loss; it does not make a winner.
- Recent: LONG -0.057 R; SHORT -0.005 R (CI -0.081..+0.073); MAIN -0.032 R. No edge.
- Isolated `--side long` / `--side short` runs agree (-0.166 / -0.196 R).

**Verdict row 488: NOT SHOWN on every input** (1-minute bars long-only, 1-minute two-sided, 500-contract bars from every trade). Nothing to forward-test.
