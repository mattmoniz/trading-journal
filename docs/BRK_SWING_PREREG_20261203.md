# Do big swings in the break chance mean a bigger move or a change in behavior? Prereg FROZEN (2026-12-03 14:47 ET)

Family `brk_swing_20261203`, register row 268. The user (2026-12-03, looking at the 10-session Brk charts): "intrigued by the larger spikes that go
from 100% to 25-30% and 25-30% spiked up to 100, and if those pronounced changes ... imply a change in behavior or a larger movement. Go".
No direction. Runner `scripts/edge_plan/brk_swing.py`, selftest 2/2 (`scratch/edge_plan/brk_swing_selftest.log`). Critique is Claude's own.

## 1. Definitions (fixed)
- Points and the break label are row 249's own (`scripts/stat_model/next_tests/t5a_break_inside.py` load / population / labels_fast / design,
  imported, hr-022). The break chance p is model B rebuilt walk-forward for the test years 2021-2026 (each year fit only on earlier years).
- The sealed year 2025-05-17 .. 2026-06-14 is removed from the fitting AND the scoring (row 249's own population had all years: the stat-model
  line declared every year already read; this test does not lean on that).
- Swing = two consecutive readings in the same part (RTH or Globex) of the same session: JUMP prev p <= 0.40 then p >= 0.90; DROP prev p >= 0.90
  then p <= 0.40 (the user's "25-30% <-> 100%", widened so there are enough).
- Outcomes, each against what the model already expected at the swing reading:
  size residual = log(realized next-120-min range / ADR20) - the T5A size forecast (a larger movement than forecast?);
  break residual = break in the next 120 min (1 / 0) - p (did it behave differently than the model said?).
- Comparison: each swing reading minus the mean residual of NON-swing readings in the same part and 0.05-wide p bin.

## 2. Counts (outcome-blind, frozen live model p; `scratch/edge_plan/brk_swing_counts.json`)
NQ: 41,976 points; DROP 729 (Globex 687, RTH 42) on 575 days; JUMP 152 (Globex 147, RTH 5) on 142 days. ES: DROP 695, JUMP 143. Swings are
almost all Globex (RTH readings come closer together). Walk-forward p will move these counts a little.

## 3. Tests (ONE look; 4 tests, Holm m = 4 on NQ; two-sided)
S_JUMP, S_DROP (size residual), B_JUMP, B_DROP (break residual); stationary bootstrap over the swing readings in time order.
PASS per test: Holm p <= 0.05 AND ES the same sign AND |mean difference| >= 0.05 for size (~5% bigger / smaller range than forecast) or >= 0.03
for the break rate (3 points of probability).
Power (selftest, synthetic): a 0.10 size effect passes 0.98, 0.05 passes 0.51; false pass 0.025. The p-bin matching left a 0.028 artifact under
a steep synthetic level effect: below the 0.05 floor, so it cannot pass a test by itself.

## 4. Reported, never gating
Break rate and median realized/forecast range for JUMP / DROP / other; RTH share; a sensitivity with any |change| >= 0.5 either way.

## 5. Next-step tree
- PASS: a swing marker on the phone Brk chart with the historical meaning from this result file (hr-019); forward check on live readings.
  Display only.
- NOT SHOWN: the swing is fully explained by where price sits (the model already knows); say so in the popup. PARKED (co-025).

## 6. Claude's own critique
1. A swing is just price moving between an edge and the middle; the model already prices both ends. That is why the outcomes are residuals
   against the model's own expectation, compared within the same p bin: a pass means the swing adds information the levels do not.
2. Swings cluster on volatile nights; the bootstrap keeps the time order and the floors stop tiny effects.
3. Globex dominates; RTH swings are too few to judge separately (reported).

## 7. Change log
- 14:47 ET: FROZEN on the user's "Go" after the 2/2 selftest and outcome-blind counts. No outcome read before the freeze.

## 8. Result (post-freeze; nothing above was changed)
- Look 822 (14:48), \`scratch/edge_plan/brk_swing.json\`. NOT SHOWN: 0 of 4 tests pass. Walk-forward counts: NQ JUMP 146, DROP 705 (ES 121 / 640).
- Size after a JUMP: +7.2% vs same-p readings (two-sided p 0.045, Holm 0.13); ES +6.5% (p 0.09). Too few jumps to decide; same sign on both.
- Size after a DROP: -4.3% (p 0.003, Holm 0.011) but under the pre-set 5% floor; ES -2.7% (p 0.10).
- Break rate after a JUMP: -0.9 points (Holm 0.61); ES +1.8. Nothing.
- Break rate after a DROP: +3.6 points more breaks than p says (Holm 0.13); ES +5.5 (p 0.006). The model's low reading after a drop is a
  little too pessimistic.
- Reported: any |change| >= 0.5 (1,657 NQ readings): size residual +0.008 vs +0.004 for the rest; nothing.
- Reading: a swing is mostly explained by where price sits, which the model already uses. Two weak leads, both with the user's intuition's sign
  for jumps (a somewhat bigger move) and a small correction for drops (breaks slightly more likely than the chart shows). PARKED (co-025).

