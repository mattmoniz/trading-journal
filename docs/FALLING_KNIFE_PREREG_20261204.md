# Falling-knife gate: skip a fire when price just moved fast against it. WITHDRAWN 2026-12-04 before any look (was frozen the same day)

> **WITHDRAWN 2026-12-04, no look logged, no outcome read.** The user: "Dont run it off our level fades". The falling-knife idea moved to the
> market itself, as reading V3 (fast drop) of `docs/DROP_ANTICIPATION_PREREG_20261204.md` (register row 283), next to the user's
> volatility / volume idea. The fires-based runner `scripts/edge_plan/falling_knife.py` stays in the repo (no look family spent); its nightly
> forward count and board item were removed. Nothing below was run.

Family / claim `falling_knife_20261204`, register row 282. Runner `scripts/edge_plan/falling_knife.py` (selftest 7/7). Gemini is paused, so
the critique in section 7 is Claude's own.

## 1. Where it came from
On 2026-12-04, NQ fell about 850 points from last night's high. Most of the drop came in the 21:00 ET hour, when it fell about 480 points.
The user asked why the system kept firing longs. The level fades buy at support, and a fast drop runs through one level after another.
On the shadow book:
- Longs fired DURING the drop (18:00-24:00 ET): 17 longs, -$1,105.
- Longs fired after it, once the market chopped: +$411.
So the rule worth testing is "don't buy INTO a fast move", not "don't buy AFTER a drop". The user: "Yes write up the falling knife".

## 2. The flag (fixed now; nothing below was tuned on outcomes)
- **move15** = close of the last COMPLETE 1-minute bar before the fire minus the close 15 bars earlier.
  - Bars are stamped at their start (cv-118), so only bars starting at or before floor(fired_at) - 1 minute are used.
  - The selftest checks that nothing at or after the fire minute changes the reading.
- **against** = -direction x move15. It is positive when price moved against the trade: down into a long, up into a short.
- **fast** = |move15| is at or above the **90th percentile** of every 1-minute reading of |move15| over the **prior 20 sessions**, in the same
  session part.
  - The parts are RTH 09:30-16:00 ET and Globex (the rest of the 18:00-17:00 session).
  - The reference uses the same frequency as the reading (cv-028) and is rolling, so there are no fixed point thresholds (hr-003).
- **FLAG** = against > 0 AND fast.
- **UNKNOWN** (in neither group): fewer than 10 prior sessions, or the 15-bar window would cross the 18:00 session start.
- The flag applies to every setup, not only fades. A breakdown in fades vs the rest is reported but not counted.

## 3. Population and outcome
- The tournament's own B0 context (`scratch/lab/b0_context.pkl`, written nightly by `tournament.py build()`): real cluster-primary ACTIVE +
  SHADOW fires, LIVE-filled.
  - The blind streams (13 SIM_FORWARD_TEST types, ODTE_ORB) are not in it; the runner asserts this and refuses otherwise.
- Outcome y = fire_sim LIVE band dollars per MNQ, net of the $2 round trip. This is the tournament's and the Lab's own measure (hr-022).
- **History window:** session dates 2026-07-09 .. 2026-12-03, the whole context.
  - 2026-12-04, the day the idea came from, is not in it.
  - The sealed year and the vault are not touched.
- Counts (outcome-blind, `count` stage, 2026-12-04):

| Part | Fires | Days | Flagged | Flagged days | Long / short | Unknown |
|---|---|---|---|---|---|---|
| RTH | 7,902 | 104 | 1,132 (14.3%) | 92 | 642 / 490 | 0 |
| Globex | 2,375 | 103 | 321 (13.5%) | 74 | 129 / 192 | 73 |

Fires bunch into fast moves: about 14% of fires are flagged, against about 5% of all minutes (half of the top 10%).

## 4. Tests (ONE look; T1 RTH, T2 Globex; Holm m = 2 at 0.10; one-sided)
- **Statistic:** the mean y of the flagged fires. Skipping them adds money if that mean is negative.
- **Placebo:** the flag pattern circularly shifted over the part's fires in time order (`validate.circular_shift_placebo`), 1,000 copies,
  seed 20261204.
  - The minimum shift is the busiest day's fire count, so a shifted flag never lands on the same day's neighbours.
  - p = share of shifted patterns whose flagged mean is at or below the real one.
  - This tests "is it the timing", not "is the market bad that day".
- **LEAD (per part):** all of the following:
  - Holm p < 0.10;
  - flagged mean < 0, with its 90% day-block interval (10,000 draws) entirely below 0;
  - flagged mean < 0 in both halves (before / after 2026-10-12, hr-061);
  - flagged mean still < 0 without the 5 days with the worst flagged sum, so the result does not rest on a few crash days like 12-04.
- **Reported but not part of the rule:**
  - unflagged mean;
  - long / short and fade / non-fade splits;
  - overlap with the live level lock (`l2_blocked`);
  - MDE (2.49 x bootstrap sd);
  - **the money check:** B0 replayed through the tournament's `simulate_book` with the flagged fires skipped (`strategy_run._replay`,
    every live gate in place, hr-073): gain vs B0, trades changed, and Lucid $2k / $3k evaluation passes, B0 vs rule.
- **Not computed on purpose:** a 30-minute window, and the 80th or 95th percentile cut. On this heavily mined window (setups_recent has
  2,163+ tries) each would be another try. They can only enter as a forward amendment.

## 5. Next-step tree (co-022)
- **LEAD in a part:** propose a tournament challenger slot "B0 + falling-knife skip" for that part, scored forward from its start (the user's
  go). Sim1 is untouched until it beats B0 forward.
- **NOT SHOWN:** parked with its MDE (co-025: counted as a null only if the MDE is at most 0.015 ADR20, about 7 points, about $14).
  - The forward read below still runs: the history window is mined, and forward is the decider either way.
- **FORWARD READ (frozen now):** fires from session date **2026-12-07**.
  - The same flag is recomputed from bars at read time with this exact code (`run --from 2026-12-07`, logs a FORWARD look).
  - The read happens ONCE per part, when it has **150 flagged fires on at least 15 days**, or at **2027-06-01** with whatever it has
    (MDE stated).
  - Same rule as section 4.
  - Counts only until then: nightly `count --from 2026-12-07 --write` in `run_daily_calibration.sh` writes
    `scratch/edge_plan/falling_knife/forward_counts.json`, and the research board shows the counts.
- **Failure autopsy:** if flagged fires are not worse, report whether the drop CONTINUED after the fire (MFE / MAE of the flagged fires) or
  reversed. That says whether the fades are being bought too early or the bounces are real.

## 6. Live wiring
None. No gate, order or server change. Any live use needs a LEAD, a forward tournament slot and the user's go.

## 7. Critique (Claude's own; Gemini paused)
1. **Mined window.** Every setups-recent test has used these fires. The single frozen definition, the timing placebo and the forward read are
   the defence. The Lab's deflated-Sharpe view would be harsher, and the history read is a LEAD at most.
2. **A neighbouring result points the other way.** The mechanics map (row 200) measured UNSIGNED 30-minute velocity. There SLOW markets hurt
   fades and fast ones did not. This flag is signed (a fast move against the trade), which is a different reading. The prior is not in its
   favour, and that is reported, not hidden.
3. **Clustering.** One fast move flags many fires in a few minutes. The day-block interval and the day-sized minimum placebo shift handle
   this. The "without the 5 worst days" check guards against a few crash days carrying the result.
4. **Fill realism.** In a fast move a resting limit fills more readily, so the fire_sim LIVE band (delay-modelled) is the right measure. Real
   slippage could still be worse than modelled. The money check uses the same sim as B0, so the comparison stays fair (hr-041).
5. **Gate family (hr-073).** Judged on the combined B0 replay with every live gate. Overlap with the level lock (which stops a level after it
   is blown through) is reported.
6. **Both sessions (hr-002 / hr-039).** RTH and Globex are separate counted tests, and Globex is not assumed to behave like RTH.
