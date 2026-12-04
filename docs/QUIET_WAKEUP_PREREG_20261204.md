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

## 8. RESULT (2026-12-04 15:23 ET, look 841; `scratch/edge_plan/quiet_wakeup/result.json`): T1 LEAD in BOTH parts, T2 not passed
| Test | Effect [90%] | Holm | Halves | ES | Recent | QUIET net $ / trade (N) | LEAD |
|---|---|---|---|---|---|---|---|
| T1 RTH: wake-ups out of quiet carry on | +0.086 [+0.043, +0.128] | 0.003 | +0.093 / +0.080 | +0.054 | +0.043 (23) | +$8.46 (595) | yes |
| T1 Globex | +0.128 [+0.066, +0.191] | 0.002 | +0.142 / +0.114 | +0.103 | -0.250 (12) | +$13.53 (257) | yes |
| T2 RTH: quiet carries further than busy | +0.086 [-0.005, +0.177] | 0.126 | +0.118 / +0.052 | +0.047 | -0.033 | QUIET +$8.46 vs BUSY -$3.48 | no |
| T2 Globex | +0.031 [-0.087, +0.148] | 0.327 | -0.046 / +0.100 | +0.061 | -0.472 | QUIET +$13.53 vs BUSY -$7.31 | no |

Breakdown by origin, RTH:
- ride score: QUIET +0.086, MID 0.000, BUSY 0.000;
- the exact zeros were checked: 106 / 106 and 143 / 143, no duplicate rows, and the up / down splits do not mirror (coincidence).

Breakdown by origin, Globex: QUIET +0.128, MID +0.131, BUSY +0.097. In Globex, straight bursts carry on whatever the origin.

**Audit (hr-045, before reporting):**
- Without the 5 best days: RTH +0.077 ($5.00), Globex +0.111 ($8.87).
- Median $ per trade: RTH +2.50, Globex +8.00.
- Entry vs trigger close: within 1 point (the 1st to 99th percentile).
- QUIET up and down bursts both carry on: RTH down +0.098 / up +0.063; Globex +0.132 / +0.125. So it is not NQ's upward drift.
- **CHRONOLOGY (the key caveat): the RTH effect is mostly 2020-2022.**

| QUIET ride score | 2016-19 | 2020-22 | 2023-25 |
|---|---|---|---|
| NQ RTH | +0.069 | +0.188 | **0.000** (186, -$3.87) |
| ES RTH | +0.028 | +0.114 | +0.017 |
| NQ Globex | +0.121 | +0.145 | **+0.122** (74, +$15.86) |
| ES Globex | +0.091 | +0.042 | +0.203 |

The pre-set halves (split at 2021-01-01) hid this, because 2021-22 carried the second half.

- Globex is steady across all three eras and on ES. Its 2026 recent window is -0.25 on only 12 triggers.
- Globex QUIET wake-ups cluster at 08:00-09:00 ET (69 of 257: the 08:30 data releases) and 20:00 ET.
- Volatility clustering alone cannot make this: with barriers set in ADR units, any symmetric volatility process gives zero direction.
  The remaining question is whether it lasts, and whether it is economic-release timing.

**Reading:** the Globex wake-up ride is the real lead. RTH was a 2020-22 effect, about zero since 2023.

**Size, at 1 MNQ:**
- Globex: about 28 trades a year at about +$13.5, roughly +$380 a year.
- RTH: about 66 a year at +$8.5 in total, but about $0 since 2023.

It is a building block, not the $100-a-day answer on its own.

**Next (co-022, per section 5):**
1. The sealed year 2025-05-17..2026-06-14 once (spendSealedLook, this family) on T1 Globex and T1 RTH: the user's go.
2. The rocket-scientist stage (user 2026-12-04):
   - a surrogate null model;
   - a CUSUM early detector, since the 99th-percentile trigger fires late;
   - quiet-stretch warning signs, including book depth;
   - splitting Globex wake-ups at the 08:30 releases from the rest.

## 9. SEALED-YEAR CONFIRMATION (frozen 2026-12-04 ~15:35 ET, BEFORE the spend; user go: "Spend it now on the frozen rule")
- **Window:** 2025-05-17 .. 2026-06-14, spent ONCE via `spendSealedLook` (family `quiet_wakeup_20261204`).
  - It uses the exact rule and code of look 841 (`evaluate()` = triggers -> ride). The rolling references come from the sessions before
    the window.
- **Order (cv-111):**
  1. `check`, a separate command: the same code path on the explore window must reproduce look 841's T1 numbers exactly (RTH 595 / +0.0857,
     Globex 257 / +0.1284). It records the script's hash.
  2. `sealed`, run separately; it refuses unless the hash matches.
- **Tests:** T1 RTH and T1 Globex on NQ, Holm m = 2. ES is reported as replication.
- **Verdict per part:**
  - **CONFIRMED:** ride score > 0, net $ per trade > 0, and Holm p < 0.10.
  - **CONSISTENT:** ride score > 0 and net $ > 0, not significant. The part goes to a forward shadow log, and forward decides.
  - **CONTRADICTED:** ride score <= 0 or net $ <= 0. The part is parked; for RTH this would agree with its 2023-25 zero.
- **Power, stated before looking:** at the explore rates the sealed year holds about 70 RTH and 30 Globex QUIET wake-ups.
  - The standard errors are about 0.11 (RTH) and 0.17 (Globex), so the explore effects (+0.086 / +0.128) cannot reach significance here.
  - The realistic best outcome is CONSISTENT. This look can contradict the explore result; it can rarely prove it.
- **Also reported:** N, rides / fails, 90% interval, median $, up / down, Globex 08:00-09:00 vs the rest, and origins (QUIET / MID / BUSY).

## 10. SEALED RESULT (2026-12-04 15:27 ET, sealed look 842, `scratch/edge_plan/quiet_wakeup/sealed_result.json`): CONTRADICTED in both parts
- The check ran first as its own command (15:2x). The sealed code path reproduced look 841 exactly on the explore rows (RTH 595 /
  +0.0857, Globex 257 / +0.1284).

| NQ, QUIET wake-ups | N (days) | Rides / fails / neither | Ride score [90%] | Holm | Net $ / trade (median) | ES | Verdict |
|---|---|---|---|---|---|---|---|
| RTH | 67 (61) | 14 / 10 / 43 | +0.060 [-0.062, +0.188] | 0.49 | **-$13.67** (-$26) | +0.043, -$3.75 | CONTRADICTED (net $ <= 0) |
| Globex | 25 (25) | 7 / 7 / 11 | 0.000 [-0.24, +0.24] | 0.55 | +$0.34 (+$16) | +0.034, -$3.53 | CONTRADICTED (score = 0) |

**Autopsy:**
- RTH still rode slightly more often than it failed (14 vs 10). But the 43 trades that reached neither barrier, about 108 points at a 434
  ADR20, lost -$37.5 each at the 120-minute exit. In explore that group was flat (-$0.6).
- In the sealed year, QUIET was the WORST origin in RTH: MID +0.167, BUSY +0.104, QUIET +0.060. In Globex, BUSY scored +0.273. That is
  the opposite of the idea.
- Globex 08:00-09:00 wake-ups: 6, scoring -0.33.
- This agrees with the explore chronology: RTH about 0 in 2023-25. The steadier explore Globex result did not carry into 2025-26, but on
  25 triggers (interval +-0.24) that look could not have confirmed it either way.

**Verdict:** both parts PARKED.
- It is not a powered null: the MDE was far above 0.015 ADR20, so co-025's retire count is not touched.
- The sealed year is now spent for this family. Any version of this idea, including the rocket-scientist stage (CUSUM early detector,
  surrogate null, quiet-stretch warning signs, depth), can only be judged FORWARD from here.

## 11. Autopsy: "how can we dial it in" (user 2026-12-04; look 843, descriptive, tests 0; `scripts/edge_plan/quiet_wakeup_impulse.py`, `impulse.csv`)
**Average path after a QUIET wake-up, in the burst's direction** (gross NQ points from the entry, at +5 / +15 / +30 / +60 / +120 min):

| QUIET, NQ | 2016-19 | 2020-22 | 2023-25 | sealed 25-26 |
|---|---|---|---|---|
| RTH | +0.4 / +0.9 / +1.9 / +0.7 / +0.8 | +2.1 / +3.9 / +7.4 / +12.6 / +13.4 | +1.3 / +0.9 / +2.2 / +2.9 / +1.2 | -2.5 / -8.1 / -9.6 / +2.4 / -3.1 |
| Globex | +1.8 / +2.3 / +3.1 / +3.0 / +3.2 | +6.0 / +12.7 / +16.3 / +14.6 / +3.0 | +5.3 / +4.7 / +4.2 / +6.1 / +10.7 | +0.5 / +3.5 / -7.7 / -8.8 / -8.0 |

- No exit horizon rescues 2023-26. The push after a quiet wake-up is about flat at every horizon from 1 to 120 minutes, outside 2020-22.
- In the sealed year, BUSY-origin bursts carried on (RTH +15.7 at 15 min, +36 at 60; Globex +19 to +23), and QUIET ones did not. That is
  the opposite of the idea.
- **By prior-day VIX (explore only):**
  - RTH QUIET ride score: VIX < 15 +0.05 ($1), 15-20 +0.13 ($15), 20-25 +0.05 ($3), 25+ +0.15 ($24).
  - Globex: < 15 +0.09 ($5), 15+ +0.11 to +0.18 ($19).
  - That is a hint, not monotonic.
  - The sealed year cannot be split: the Lab store's VIX has the sealed window removed by design, and a forward-fill gave every sealed
    trigger the 2025-05-16 value. That column was discarded.
- **Reading:** the follow-through was a regime feature, strongest in the 2020-22 high-volatility trend years. Tuning the trigger or the exit
  on 2016-2026 would fit that history and cannot be validated (sealed spent).
- **The honest dial:** a causal on/off switch, "are wake-ups carrying on lately?". For example, trade only while the rolling ride score of
  the last N wake-ups is positive (the user's fluid-edge rule).
  - It is judged FORWARD only, because the eras are already known.

## 12. Forward log + tournament slot B8 (2026-12-04 ~16:00 ET; user: "Yea and add it to tournament")
- **Live log:** `scripts/edge_plan/quiet_wakeup_live.py` (systemd `quiet-wakeup-live.service`, health 127.0.0.1:8911) runs the frozen rule of
  sections 3-4 every closed minute through the SAME code (`quiet_wakeup.triggers`, `drop_anticipation.minutes_frame`).
  - The input is the last 35 sessions of `stitched_1m_NQ` plus today's live Sierra .scid bars.
  - **Replay parity** (`--replay D --source scid`): on 2026-11-19, 11-20, 11-24, 12-02 and 12-03 the live-feed bars equal the research bars
    (1,380 / 1,380, close difference 0.0), and the triggers equal the research trigger file.
  - **First live pass (2026-12-04):** it logged the 12-03 21:38 ET Globex QUIET short (z -5.19, straightness 0.79). That one reached neither
    barrier in 120 minutes, frozen-rule outcome +$164 at the time exit. It also logged a 15:04 RTH QUIET short. Both were inserted late at
    start-up, so neither gets a SHADOW row.
- **SHADOW rows:** `server/services/quietWakeupShadow.js` turns each fresh event into one `QUIET_WAKEUP_LONG` / `_SHORT` row.
  - Market entry at the next bar's open; stop / target = trigger close -/+ 0.25 x ADR20; expiry +120 min, capped at 16:55 ET (Lucid flat by
    16:59).
  - The forward record in `quiet_wakeup_events` keeps the uncapped research outcome.
  - It is never an order: refused first by `isOrderEligible`, GUARD_SHADOW_ONLY, demoted in B0.
- **Tournament slot B8** (`docs/SHADOW_TOURNAMENT_PREREG_20261125.md` Amendment 9): B0 plus these candidates.
  - Each wake-up unit (QUIET_WAKEUP|DIR|RTH / GLX) runs under B0's own S2 day switch. That switch is the causal on/off "are wake-ups carrying
    on lately?" rule of section 11.
  - Forward from 2026-12-07, judged ONLY by the tournament's frozen kill / promote / Holm rules on forward data. Sim1 is untouched unless B8
    is promoted AND the user says go.
- **Live from the next server restart** (the server service, resolver branch and refusal). The logger runs now.
