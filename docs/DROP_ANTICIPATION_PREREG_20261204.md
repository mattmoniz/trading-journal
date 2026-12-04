# Do volatility and volume anticipate a large drop? Prereg FROZEN (2026-12-04, before any outcome is read)

Family / claim `drop_anticipation_20261204`, register row 283. Runner `scripts/edge_plan/drop_anticipation.py` (selftest 9/9). Gemini is
paused, so the critique in section 7 is Claude's own.

## 1. Where it came from
On 2026-12-04, NQ fell about 850 points overnight; about 480 of it came in the 21:00 ET hour.
- The user: "There might be something related to volatility and volume anticipating a large drop. Dont run it off our level fades".
- So this test is on the market itself (hr-057), not on setup fires.
- The falling-knife idea (row 282, withdrawn before any look) joins as reading V3: after a fast drop, does the drop keep going?
- We already know the size of the next 2 hours can be forecast (T5A, rows 233 / 267). The open question is whether volatility and volume also
  tell a big DROP from a big RALLY.

## 2. Decision points and data
- **Decision points:** the T5A size-forecast events, i.e. the walk-forward out-of-sample predictions in
  `scratch/stat_model/v3/t5a_preds_<ROOT>.parquet`.
  - Each yearly fold was predicted by a model trained only on earlier windows.
  - They are loaded with row 267's own `frame()` (hr-022). The sealed year is dropped and asserted.
  - These events are CUSUM-triggered, so they sit right after moves. They are not a clock grid.
- **Windows:**
  - Explore 2019-12-16 .. 2025-05-16 (the counted tests).
  - Recent 2026-06-15 .. 2026-11-30 (descriptive only).
  - The vault (2010-2016) and the sealed year are not used.
- **Markets:** NQ is primary; ES is the replication.
- **Bars:** `scratch/stat_model/stitched_1m_<ROOT>.parquet` (front contract, with volume). The readings use only the bar that closed at the
  decision and earlier ones (cv-118); the selftest checks that later bars never change a reading.
- **Session parts:** RTH 09:30-16:00 ET and Globex. They are tested separately (hr-002 / hr-039).

## 3. Readings (fixed now)
- **V1 volatility expected:** the T5A forecast of the next 2 hours' size. HIGH = top third within (calendar year, part).
- **V2 volume surge:** volume of the 30 bars before the decision, divided by its median at the same clock minute over the prior 20 sessions (at
  least 10). This is rolling and clock-adjusted (hr-003, cv-028). HIGH = top third within (calendar year, part).
  - Row 267's `vol30` sums 31 bars; this test uses 30 for both the reading and its reference. Correlation 0.9996, harmless there.
- **V3 fast drop (the falling knife):** the 15-minute move before the decision at or below the 10th percentile of the prior 20 sessions'
  1-minute readings in the same part (at least 10 sessions).

## 4. Outcome and tests (ONE look; Holm m = 6 at 0.10; one-sided H1 = more drops)
- **Outcome:** first passage within 120 minutes of the decision close.
  - DROP = price reaches -0.25 x ADR20 first. RALLY = +0.25 x ADR20 first.
  - Both in one bar = tie (neither). A contract change ends the window.
  - a = +1 for DROP, -1 for RALLY, 0 otherwise.
- **V1, V2:** per day with both groups, d = mean a (HIGH) - mean a (rest).
- **V3:** per day, d = mean a over the fast-drop events, tested against 0.
  - V3 is NOT compared with "the rest": the outcome-blind counts showed the flag is mostly the CUSUM down-trigger events (Globex 8,431 of
    11,519), so its "rest" is mostly the up-triggers. That contrast would be a general momentum test.
  - Under a driftless random walk the two barriers are equally likely, so 0 is the right null. NQ's upward drift only works against H1.
  - This was fixed after the counts and before any outcome.
- **p:** `validate.stationary_boot_p` on the daily d (5,000 draws).
- **LEAD (per test):** all of the following:
  - Holm p < 0.10;
  - pooled effect at least **+0.05**, i.e. 5 percentage points more drops than rallies (V1 / V2: than in the rest);
  - positive in both halves (2019-12..2022 and 2023..2025-05);
  - positive on ES.
- **Reported but not part of the rule:**
  - drop and rally rates;
  - the recent window;
  - MDE;
  - V3's mirror: after a fast RALLY, do rallies continue too?
  - the money translation: short 1 MNQ at the decision, out at the first barrier (or the bar open if it gapped past, cv-030) or at 120
    minutes, minus 1 tick each side and Lucid's $1.
- **Outcome-blind counts (2026-12-04, `count` stage, no outcome):**

| NQ | Events | Days | V1 HIGH | V2 HIGH | V3 fast drops |
|---|---|---|---|---|---|
| RTH explore | 33,824 | 1,364 | 11,275 | 11,275 | 7,306 (21.6%) |
| Globex explore | 23,384 | 1,364 | 7,794 | 7,794 | 8,834 (37.8%) |
| RTH recent | 2,507 | 116 | 836 | 836 | 636 |
| Globex recent | 2,620 | 116 | 873 | 873 | 854 |

ES explore: RTH 32,542 events, Globex 26,287, with the same shares.

## 5. Next-step tree (co-022)
- **LEAD:** ask the user to spend the sealed year once (spendSealedLook, family `drop_anticipation_20261204`) on the passing reading(s) only.
  - If it confirms: design a PROP rule in the Strategy Builder / tournament ("skip longs" or "short-only" while the reading is high), judged
    forward.
- **NOT SHOWN:** parked with its MDE. co-025 counts it as a powered null only if the MDE is at most 0.015 ADR20 in money terms.
- **Failure autopsy:** split by hour and by VIX level (the Lab factors). Say whether the readings forecast SIZE only (both barriers hit more)
  rather than direction.

## 6. Live wiring
None.

## 7. Critique (Claude's own)
1. **Selection by trigger.** The decision points come right after moves, so the results describe what happens after a move. That fits a
   "large drop starting" question, but it does not cover quiet clock times.
2. **V1 / V2 are unsigned.** In equities volatility rises as price falls (the leverage effect), so HIGH-volatility moments sit more often after
   drops. The V1 / V2 test asks about the NEXT 2 hours, so a recent drop alone does not pass it. A bounce after a drop counts against it.
3. **Thirds within the calendar year** use the whole year's spread of the reading (row 267's convention). This cut uses no outcome or
   direction; it is reported, not hidden.
4. **Floor:** 5 percentage points. Below that, a "short when high" rule cannot cover its costs at 0.25 ADR20 barriers.
5. **One-sided H1 for drops.** The opposite finding (volume surges anticipate rallies) is reported but cannot pass.

## 8. RESULT (2026-12-04 15:00 ET, look 840; `scratch/edge_plan/drop_anticipation/result.json`): NOT SHOWN, 0 of 6
| Test | NQ effect (pooled, by event) | Per-day stat (counted) | Holm | Halves | ES | Recent | Short 1 MNQ when flagged |
|---|---|---|---|---|---|---|---|
| V1 size forecast, RTH | -0.030 | -0.150 | 1.00 | -0.028 / -0.032 | -0.021 | -0.051 | -$2.44 |
| V1 size forecast, Globex | -0.024 | -0.014 | 1.00 | -0.014 / -0.041 | -0.043 | -0.088 | -$2.29 |
| V2 volume surge, RTH | -0.024 | -0.165 | 1.00 | -0.066 / +0.028 | -0.012 | +0.028 | -$3.22 |
| V2 volume surge, Globex | -0.022 | -0.050 | 1.00 | -0.007 / -0.045 | -0.018 | -0.066 | -$4.56 |
| V3 fast drop, RTH | +0.032 | -0.142 | 1.00 | +0.038 / +0.025 | +0.039 | +0.028 | -$0.53 |
| V3 fast drop, Globex | +0.039 | -0.014 | 1.00 | +0.043 / +0.033 | +0.035 | +0.026 | -$2.21 |

- **Design flaw found in the run (stated, not hidden).** The counted per-day statistic weights days equally. A drop that keeps going creates
  more triggered events (and more fast-drop readings) on that day, so the days where a drop bounced are many and small. The per-day average
  is pulled toward bounces: the day mean is -0.142 against an event mean of +0.032 for V3 RTH.
  - Sorting fast drops by how many came that day looked dramatic: the 1st-of-1 bounced (5% drop vs 46% rally), and days with 9+ kept falling
    (56% vs 37%). That is hindsight and circular, because the count is made by the outcome.
  - Counted causally (how many fast drops came BEFORE each one), the pattern is gone: +0.01 to +0.07 in every bucket.
- **The fair read, event-weighted with a day-block 90% interval (descriptive, outside the frozen rule):**
  - V1: RTH -0.030 [-0.064, +0.004], Globex -0.024 [-0.055, +0.007].
  - V2: RTH -0.024 [-0.056, +0.008], Globex -0.022 [-0.048, +0.004].
    - So a high size forecast or a volume surge comes with slightly MORE rallies than drops (bounces), if anything.
  - V3 fast drop: RTH +0.032 [+0.006, +0.057], Globex +0.039 [+0.022, +0.055].
    - It is positive in both halves, on ES and in the recent window.
    - The mirror after a fast RALLY is -0.004 / +0.009, i.e. no continuation. Fast drops carry on slightly more often; fast rallies don't.
- **Verdict:** NOT SHOWN for all six. Every effect is under the +0.05 floor, and a short after the flag loses after costs.
  - The verdict is the same under the per-day and the event-weighted reading.
- **Lead kept (parked):** after a fast 15-minute drop, the next 0.25 ADR20 move is a drop about 3-4 points more often than a rally. It is
  real-looking but too small to trade on its own. It also fits the user's read that downs are fast and ups grind.
  - Next step only if the user wants it: use it as context (for example, to size down a long bought into a fast drop), never as a short signal.
- **Fix for any later test of this kind:** weight by event, with day-block resampling (zlookback.boot_diff), not by day.
