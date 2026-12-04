# Quiet market wakes up: does a burst out of quiet carry on? Prereg FROZEN (2026-12-04, before any outcome is read)

Family / claim `quiet_wakeup_20261204`, register row 284. Runner `scripts/edge_plan/quiet_wakeup.py` (selftest 7/7). Gemini is paused,
so the critique in section 7 is Claude's own.

## 1. Where it came from
The user, looking at the 12-03 / 12-04 overnight drop on the break-chance card:
- "maybe in that stillness is where the signal is before the break";
- "a quiet Globex ... then it's quieter and quieter and then this goes takes off ... prices sort of moving laxily and then eventually it just
  picks up relative to what it was doing just before that";
- "measure it ... through standard deviation so that you can just measure that type of signal in any condition".

On that night, measured in the units below:
- the noise level fell from 9.9 to 8.2 points a minute between 18:45 and 20:00;
- the move score stayed inside +-2 until 21:00;
- from 21:00 it read -2.8, then -3.6 with a dead-straight 15 minutes (straightness 1.00), then -4.4 at 21:35;
- about 390 more points of the drop came after that last reading.

That is one night: an illustration, not evidence. This test asks whether it holds in general.

## 2. Data
- NQ (primary) and ES (replication), stitched front-contract 1-minute bars (`scratch/stat_model/stitched_1m_<ROOT>.parquet`).
- **Explore window:** 2016-09-09 .. 2025-05-16, which is everything before the sealed year.
- **Recent window:** 2026-06-15 .. 2026-12-03, descriptive only.
- Not used: the sealed year (2025-05-17 .. 2026-06-14) and the 2010-2016 vault.
- RTH (09:30-16:00 ET) and Globex are separate parts and separate tests (hr-002 / hr-039).
- This is the market itself, not setup fires (hr-057; the user: "Dont run it off our level fades").

## 3. Readings (each in units of the market's own current noise)
- **Noise** sigma = square root of an exponentially weighted average of squared 1-minute close changes (half-life 60 minutes).
  - It uses bars up to 15 minutes before the decision, so a burst never inflates its own yardstick.
  - It is reset at each session part, needs at least 30 bars, and is computed within one contract only.
- **Move score** z15 = last 15 minutes' move / (sigma x sqrt 15).
  - The selftest shows it is about N(0,1) on both quiet and busy random-walk days: the "any condition" property the user asked for.
- **Straightness** = |15-minute move| / the sum of the 15 one-minute moves. A random walk scores about 0.26; a straight line scores 1.
- **Quiet ratio** q = sigma / its median at the same clock minute over the prior 20 sessions (at least 10).
- **WAKE-UP (trigger)** at the close of a bar, when both hold:
  - |z15| is at or above the 99th percentile of the prior 20 sessions' 1-minute readings in that part;
  - straightness is at or above their 90th percentile.

  All cuts are rolling (hr-003). After a trigger, the same part has no new trigger for 60 minutes (one trigger per burst).
- **ORIGIN** at the trigger: QUIET = q in the bottom third of the prior 20 sessions' q readings (same part), BUSY = the top third, MID
  otherwise.
- **Pin drop** (descriptive only): QUIET, and the noise was still lower than 45 minutes earlier.
- **Outcome-blind counts** (`count` stage):

| | Triggers | Days | QUIET | MID | BUSY | Up / down | Pin drop |
|---|---|---|---|---|---|---|---|
| NQ RTH explore | 1,325 | 1,073 | 595 | 356 | 374 | 441 / 884 | 442 |
| NQ Globex explore | 569 | 515 | 262 | 169 | 138 | 259 / 310 | 128 |
| ES RTH explore | 1,418 | 1,153 | 606 | 395 | 417 | 495 / 923 | 393 |
| ES Globex explore | 655 | 590 | 265 | 193 | 197 | 303 / 352 | 115 |

NQ recent: RTH 74, Globex 36.

## 4. Outcome and tests (ONE look; T1 / T2 x RTH / Globex = 4 tests; Holm at 0.10; one-sided)
- **Ride:** enter at the next bar's open in the burst's direction.
  - First passage within 120 minutes: +0.25 x ADR20 in that direction = RIDE (+1); -0.25 x ADR20 = FAIL (-1); a tie or neither = 0.
  - Dollars: the barrier price (or the bar's open if it gapped past, cv-030) or the 120-minute close, minus 1 tick each side and Lucid's $1.
  - This uses `drop_anticipation.first_passage` (hr-022).
- **T1:** mean RIDE score of QUIET-origin wake-ups > 0. Under a random walk this is 0; the selftest gave +0.027 on 300 synthetic days.
- **T2:** QUIET minus BUSY > 0, i.e. bursts out of quiet carry further than bursts out of a busy market. This is the user's core claim.
- **Statistics:** event-weighted means with day-block bootstrap, 10,000 draws (`zlookback.boot_diff` for T2). p = the share of draws at
  or below 0.
  - Per-day averaging is NOT used: row 283 showed it biases toward bounces when continuing moves create more events.
- **LEAD:** all of the following:
  - Holm p < 0.10;
  - effect at least +0.05;
  - positive in both halves (before / after 2021-01-01) and on ES;
  - money check: T1 net $ per trade > 0; T2 QUIET net $ > BUSY net $.
- **Reported:** by origin (N, $ per trade, ride score), QUIET up vs down bursts, the pin-drop subset, the recent window, the 90%
  interval and the MDE.
- **Power, stated now:**
  - T1 RTH has a standard error of about 0.037, so the MDE is about 0.09.
  - T1 Globex about 0.14; T2 about 0.15.
  - An effect around the 0.05 floor cannot be seen. A null here is NOT a powered null.

## 5. Next-step tree (co-022)
- **LEAD:** ask the user to spend the sealed year once (spendSealedLook, this family) on the passing test(s).
  - If it confirms: a PROP rule ("ride a wake-up out of quiet", 1 MNQ, flat by 16:59) built as a forward shadow log, and a Strategy Builder /
    tournament entry. Orders only on the user's go.
- **NOT SHOWN:** parked with its MDE (not a powered null). Autopsy:
  - Did quiet-origin bursts at least run further in SIZE (both barriers) than busy ones? Up vs down bursts?
  - Was the 99th-percentile trigger too late, i.e. was most of the move already in the 15 minutes before the trigger?

## 6. Live wiring
None.

## 7. Critique (Claude's own)
1. **Fat tails.** The cuts are percentiles of the market's own readings, never normal-table values.
2. **The trigger is late by design.** It fires after 15 straight minutes. On 12-03 the first |z| >= 4 came at 21:35, after about 240 points
   of the drop. The ride starts there; only the rest of the move counts.
3. **Selection.** About 1.2 triggers a day in RTH and fewer in Globex, so the sample is smaller than the T5A tests and the power is limited
   (section 4).
4. **Downs are faster.** Down bursts outnumber up bursts about 2 to 1 in RTH. Up and down are reported separately so a pooled result is
   not just "down moves continue" (cv-033).
5. **Same idea family as the falling knife (row 283 V3).** That test found fast drops continue only 3-4 points more often. The new
   elements are the QUIET origin and the straightness. T2 is what separates them from row 283's general fast-drop tilt.
