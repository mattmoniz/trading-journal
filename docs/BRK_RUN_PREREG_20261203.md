# After a high Brk, does price RUN past the edge? Prereg FROZEN (2026-12-03 16:31 ET)

Family `brk_run_20261203`, register row 269. The user (2026-12-03) saw Brk at 100% around 10:00 ET and NQ then ran ~340 pts. Claude offered
"does a high Brk run past the edge?"; the user: "Yes test it". Runner `scripts/edge_plan/brk_run.py`, selftest 6/6
(`scratch/edge_plan/brk_run_selftest.log`). Gemini paused: the critique is Claude's own (section 6).

## 1. Question
Brk only says an edge (the part's high or low so far) will be traded through, even by one tick. The user's question is whether, after a high
reading, the break carries on. Asked the way a trader would act on it: if you put a buy stop just above the high and a sell stop just below the low
when Brk >= 95%, does the side that fills make money after costs?

## 2. Definitions (fixed)
- Readings, H / L and the break label are row 249's own (`t5a_break_inside.py`, imported; hr-022); the population is `brk_swing.points` (sealed
  year 2025-05-17 .. 2026-06-14 removed). p = model B rebuilt walk-forward for the test years 2021-2026 (each year fit only on earlier years).
- Trade at a reading with p >= 0.95: buy stop H + 1 tick, sell stop L - 1 tick, live for the reading's 2-hour window. The first edge traded through
  fills at the stop price, or at the bar's open if it opened past the stop (cv-030), plus 1 tick of slippage; the other stop is cancelled. Both
  edges in the same 1-minute bar: no trade (counted).
- Exit at the close of the bar 59 minutes after the fill bar (a ~60-minute hold), capped at the part's last bar, minus 1 tick of slippage.
  Commission: MNQ $2 round trip = 1.0 pt (NQ); MES $2 at $5/pt = 0.4 pt (ES).
- One trade at a time per part (RTH, Globex): a reading is used only after the previous trade has exited.
- Outcome c = net points in the break direction / ADR20.

## 3. Counts (outcome-blind; frozen live p, readings only; `scratch/edge_plan/brk_run_counts.json`)
NQ 41,976 readings 2021-2026 without the sealed year; p >= 0.95: 14,998 on 1,229 days (RTH 10,796, Globex 4,202); made 10:00-11:59: 4,113 on
1,164 days. ES 14,603 (4,194 in the morning). After the one-at-a-time rule the trade count is a fraction of this (not computable without bars).

## 4. Tests (ONE look; Holm m = 2 on NQ; one-sided)
- T1 all high readings (RTH + Globex). T2 high readings made 10:00-11:59 ET (the user's peak-liquidity window, row 267).
- Null: mean c <= 0. Under a random walk a stop entry has zero expected follow-through (selftest: 3 seeds, gross -1.4..+0.6 pts, all within
  1.4 SE), so zero is the right null and a placebo is not needed for the sign. Stationary bootstrap over trades in time order (`validate`).
- PASS per test: Holm p <= 0.05 AND NQ mean c >= 0.010 ADR20 (~3-4 pts net per trade) AND ES mean c > 0.
- Reported, never gating: MFE / MAE in points and MFE vs the 2h size forecast; share of trades back inside the old range at the exit; up vs down
  breaks; RTH vs Globex (hr-002); the hold to the end of the reading's own 2-hour window; by year; the same rule from readings with 0.50 <= p < 0.80
  (do high-Brk breaks follow through more than ordinary ones?).

## 5. Next-step tree
- PASS: a display line on the phone ("after a 95%+ Brk the break has historically carried on N pts net in the next hour"), from the result file
  (hr-019), plus a forward SHADOW count on live readings; no Sim1 orders without the user's go and the trade-prevention review (hr-073).
- NOT SHOWN: the popup keeps saying Brk says nothing about follow-through, with the number. PARKED (co-025, first null).

## 6. Claude's own critique
1. 1-minute bars cannot show whether a stop filled exactly at the stop price in a fast move: the cv-030 open rule plus 1 tick of slippage per side
   is the standard approximation; a pass smaller than ~2 ticks would not survive real fills and is below the floor anyway.
2. Most high readings are high BECAUSE price sits on an edge (row 249), so many fills come within minutes; this tests "breakout at a pressed edge",
   which is the user's 10:00 picture.
3. Breakout continuation on NQ was tested in other forms before (e.g. row 255 T3 breakout hold, the IB / level fade work, mostly NOT SHOWN), never
   conditioned on the model's break chance. A null here is consistent with those; a pass would be new.
4. Up breaks carry NQ's small upward drift; the up / down split is reported so a pass driven by one side is visible.
5. T1 and T2 overlap (T2 is a subset): Holm over both.

## 7. Change log
- 16:31 ET: FROZEN on the user's "Yes test it" after the 6/6 selftest (the toy was rebuilt as a continuous path after its first version showed a
  wick artifact of +2.9 pts at 3.0 SE; the runner's trade code did not change) and the outcome-blind counts. No outcome read before the freeze.
