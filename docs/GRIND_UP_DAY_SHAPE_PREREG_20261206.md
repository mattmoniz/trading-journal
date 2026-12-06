# Grind-up on the right day shape: plan written before any result (register row 340)

Written 2026-12-06, after 07:58 ET. Family `grind_up_day_shape_20261206`. Script `scripts/grind_up/day_shape.py`.

User, 2026-12-06: "Is grind up worth trading with as is if its not proven?? Should we change it to make it more affective against the
right shape?"

## 1. Question

The plain grind-up (long at the second or later higher low in a quiet tape, held to the close) beat its baseline on 2023-03..2025-05
(+0.226 U) and on the held-back year (+0.201 U), and showed nothing on 2016-10..2022 (+0.049 U, row 247). Row 247 read the VIX trend on
the older years (difference +0.08, no pass). No day shape has ever been read for the grind-up (rows 221, 224, 225, 247 checked).

Does the shape of the day at the signal minute pick the entries that work, in the older years too?

## 2. Data

- NQ stitched 1-minute bars to 2025-05-16 only, through `history_10y.minutes_from_stitch('2025-05-16')` (open and volume joined from the
  same file by bar time). The held-back year, the months after it and 2010-2016 are not loaded.
- Events: `scratch/grind_up/events_10y.parquet`; rows dated after 2025-05-16 are dropped before anything else. Entries are the family's
  own: long, second or later higher low, quiet, every signal 10:00 to 15:00, NYSE sessions.
- Two periods, read side by side: OLDER 2016-10-03..2022-12-30 (row 247's window) and RECENT 2023-01-03..2025-05-16.

## 3. Outcome

The family's own measure through its own function (`read.attach_outcomes`, clean baselines; hr-022): the move from the signal bar's close
to the RTH close in U, minus the average of the same move at the same clock minute over all NYSE sessions of the period ("excess").
Each period uses its own baseline.

## 4. The five shape signs (each known at the signal bar's close; bars that start after it are never used)

1. OVN_UP: the last close before 09:30 is above the session's first open at 18:00 (row 225's lead on 2023-25; never read on the older years).
2. UP_ON_DAY: the signal close is above the 09:30 open and above the volume-weighted average price of the RTH session so far.
3. VALUE_HIGH: the middle (time median) of the RTH minute closes so far sits in the upper third of the RTH range so far (a "P" shape).
   The thirds are the shape's own definition, not a tuned cutoff.
4. ABOVE_YDAY: the signal close is above the prior NYSE session's RTH high.
5. RANGE_EXT_UP: the signal close is above the high of the first RTH hour (09:30 to 10:30); false until 10:30.

Counts-only step before the look: a sign that is true for under 15% or over 85% of the entries (both periods together) is dropped,
because it cannot split them. RIGHT SHAPE = more than half of the kept signs are true. The kept list is written into section 8 and
committed before the look.

## 5. Tests (one EXPLORE look, ledger tests = 1)

Primary, one test: the mean excess of RIGHT SHAPE entries on the OLDER period is above zero, one-sided, sessions as the unit
(`scripts/quant/validate.py` `stationary_boot_p` on the per-session sums).

PASS needs all of:
- (a) the primary at p < 0.05;
- (b) RIGHT SHAPE excess above zero on the RECENT period;
- (c) RIGHT SHAPE minus the other entries above zero in both periods;
- (d) the signal adds to the shape: RIGHT SHAPE entries minus the same-clock average of every RIGHT SHAPE minute (signal or not) is above
  zero in both periods. Without this the trade is "long on an up day", not the grind-up;
- (e) at least 150 RIGHT SHAPE entries in each period.

LEAN: (b), (c), (d), (e) hold and the older-period excess is above zero, but p is 0.05 or more. NOT SHOWN: anything else.

Reported, not gating: each kept sign by itself (true, false, difference, both periods); the ladder by number of true signs; a slid-calendar
placebo (the shape of the session 20 sessions earlier at the same clock minute; a real day-shape effect should not survive it); by year;
the share of the total from the best 5 sessions; and the form Sim1 would trade (the day's first RIGHT SHAPE signal, out at 15:55, stop
4 U, one MNQ at ADR20 910.4, cost 1 point a round trip) in dollars a trade, trades a year and worst trade, by period.

## 6. Power and odds, said before the read

Row 247's plain read had 1,563 entries on the older period with a 90% band of about +/-0.17 U. A RIGHT SHAPE half (about 700 entries)
has a standard error near 0.14 U, so the primary passes only if that half shows about +0.24 U or more, where the whole sample showed
+0.05. My odds: PASS about 15 in 100, LEAN about 30 in 100, NOT SHOWN about 55 in 100.

The recent period is not a clean confirmation for sign 1 (its lead came from there). The older period has never been read for any of
the five signs. The grind-up family's held-back year is spent (look 656), so no held-back check is available: after this read the
forward log decides.

## 7. What each outcome means (next-step tree)

- PASS: put to the user: the Sim1 trial takes only RIGHT SHAPE signals (their go; a restart when truly flat; the plain signals keep
  their SHADOW rows, so the forward read can compare both). No change before that go.
- LEAN: no Sim1 change. Next step: a shape column on the live grind-up log (built only on the user's go), so the forward read at 120
  signals can be split by shape.
- NOT SHOWN: shape does not rescue the older years. The grind-up stays a trial as is and its forward read at 120 signals decides. This
  row is parked, not retired (co-025); revived only by a forward split or a new shape idea from the user.
- Autopsy if it fails: the write-up says which of (a) to (e) failed and by how much.

## 8. Amendment log

- 2026-12-06, after 08:05 ET, counts-only step (no price after a signal read): all five signs are kept (true on the 2,095 entries:
  OVN_UP 66%, UP_ON_DAY 81%, VALUE_HIGH 37%, ABOVE_YDAY 58%, RANGE_EXT_UP 49%). RIGHT SHAPE = at least 3 of the 5. Entries: older 1,563
  on 804 sessions (row 247's own count), 986 RIGHT SHAPE; recent 532 on 304 sessions, 313 RIGHT SHAPE. Of all RTH minutes from 10:00
  to 15:00, 30% are RIGHT SHAPE. Power restated on the real counts: 986 entries give a standard error near 0.13 U, so the primary passes
  at about +0.21 U or more. Odds unchanged. Before the look, the five signs are re-computed independently (a Sonnet helper working from
  the written definitions only) and compared entry by entry.
- 2026-12-06, before the look: the independent re-computation agrees on 2,095 of 2,095 entries for OVN_UP and ABOVE_YDAY, and on all but
  2, 4 and 3 entries for UP_ON_DAY, VALUE_HIGH and RANGE_EXT_UP. Every difference is on a Monday after a daylight-saving change, where
  the helper's own clock picked a bar one hour off (its bar price differs from the event's price there). The script's signal bar carries
  the event's own price on 2,095 of 2,095 entries, those Mondays included, and the session open matches the first bar of the session on
  those days. No change to the script.

## 9. Result (look 982, 2026-12-06 after 08:09 ET; `scratch/grind_up/day_shape/result.json`)

By the frozen rule: LEAN. In substance the shape filter does not improve the grind-up, and no change is proposed.

| Excess in U (entries; one-sided p) | Older 2016-10..2022 | Recent 2023..2025-05 |
|---|---|---|
| All entries | +0.049 (1,563; p 0.29) | +0.273 (532; p 0.032) |
| RIGHT SHAPE | +0.104 (986; p 0.158; 90% band -0.07..+0.27) | +0.323 (313; p 0.029) |
| Other entries | -0.045 (577) | +0.201 (219) |
| RIGHT SHAPE minus other | +0.149 (p 0.18) | +0.122 (p 0.32) |
| The signal on top of the shape, condition (d) | +0.008 (p 0.46) | +0.303 (p 0.037) |
| The shape alone, any minute at the same clock | +0.099 | +0.033 |
| Slid-calendar placebo (difference) | +0.097 | -0.323 |

- (a) failed: the primary is positive but p is 0.158. (b), (c) and (e) hold. (d) holds only by the letter on the older period (+0.008 U,
  which is zero): there the small plus came from being long on an up-shaped day, not from the grind-up signal.
- Most of the older-period difference survives the slid calendar (+0.097 of +0.149): it marks the stretch of months, not that day's shape.
- No ladder. By number of true signs, 0 to 5: +0.14, -0.19, +0.02, +0.16, +0.00, +0.22 (older) and +0.06, +0.58, -0.06, +0.28, +0.35,
  +0.34 (recent).
- Signs one at a time (true minus false, older / recent): OVN_UP +0.06 (p 0.35) / +0.41 (p 0.059), so row 225's lead does not repeat on
  the older years; UP_ON_DAY +0.08 / +0.22; VALUE_HIGH +0.15 / -0.29 and ABOVE_YDAY +0.11 / -0.08 change sign; RANGE_EXT_UP +0.03 / +0.01.
- By year, RIGHT SHAPE (other): 2016 -0.73 (-0.08), 2017 -0.18 (+0.19), 2018 -0.22 (-0.47), 2019 +0.20 (+0.09), 2020 +0.19 (-0.62),
  2021 +0.20 (+0.22), 2022 +0.57 (+0.22), 2023 +0.43 (+0.26), 2024 +0.29 (+0.08), 2025 to May +0.06 (+0.38).
- The best 5 sessions hold 85% (older) and 81% (recent) of the RIGHT SHAPE total.
- The form Sim1 would trade (the day's first RIGHT SHAPE signal, one MNQ at ADR20 910.4, after cost): older +$15.23 a trade on 79 trades
  a year ($1,198 a year) against the plain +$11.76 on 128 ($1,507 a year); recent +$58.13 on 74 a year ($4,276) against the plain
  +$75.22 on 127 ($9,572). Worst trade -$1,536 / -$1,840 (plain -$1,679 / -$1,840). The filter earns less a year in both periods and
  does not shrink the worst day.
- Parity: the all-entries older figure equals row 247's (+0.049 on 1,563 entries); the plain dollar form equals look 976's (783 trades
  at +11.76, 301 at +75.22); the signal bar carries the event's own price on every entry.

What it does show: on 2023-25 the signal earns +0.30 U on top of the day's shape (p 0.037), and +0.22 U on the other days too, so the
recent result is the signal's own and not "long on an up day". On 2016-2022 the signal added nothing to the shape.

Autopsy: these five signs describe an up day, and an up day by itself carried the older years' small plus. None of them separates the
years where the signal works from the years where it does not.

Next step (section 7, LEAN), simplified: no live column is needed. The five signs come from stored bars, so the forward read at 120
signals can be split by shape at that time (reported, not gating). The Sim1 trial stays as is.
