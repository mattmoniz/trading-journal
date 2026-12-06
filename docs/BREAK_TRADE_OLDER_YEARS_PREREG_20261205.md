# The cash-hours break trade on the older years (2010-2016): one look

Register row 325. Family / claim `break_trade_older_years_20261205`. Runner `scripts/edge_plan/older_years_checks.py` (family A).
Drafted 2026-12-05 19:48 ET. User, about 19:42 ET: "Can we use it effectively and trade it / Go both", in reply to "Reply "go"
for the break trade alone, or "go both" to add the quiet-night test." Sections 1 to 8 are FROZEN at the commit that adds this
file, before any bar of 2010-03-11..2016-09-08 is opened for this trade. Section 9 (the code check on 2016-2025 and the power)
is added and committed before the look. The result goes in section 10.

## 1. The question

Going with the first break of the overnight range, and of the first cash hour's range, with a stop a quarter the size of the
target, read +22 to +28 dollars a trade on one MNQ in 2016-2025. Did the same trade pay in 2010-2016?

## 2. What has already been seen (disclosed)

- Row 322 (range traverse) counted the FADE of these breaks and found a coin flip. The with-the-break side at the quarter stop
  was its mirror, described and never a counted cell.
- Row 323 rigor (look 934), fills on the tick grid, NQ 2016-09-09..2025-05-16, one MNQ at ADR20 910.4 after a 1-point cost:
  overnight range (ON_BO) +27.76 [+9.57, +46.05], one-sided p 0.0055, halves +33.44 / +22.40, 2023-25 +26.92, without the best
  20 trades +8.61, n 2,031. First hour (IB_BO) +22.30 [+6.67, +38.19], p 0.0109, halves +25.86 / +18.90, 2023-25 +6.31, without
  the best 20 +6.14, n 2,032.
- Row 324 (looks 935-938): the trade pays the same after busy and quiet nights, so it is taken ungated here. On ES the
  equal-risk reading was weaker (ON_BO +0.016 R, IB_BO +0.061 R).
- Selection: this side and this stop are the best of three stop shapes, two sides and several ranges looked at on 2016-2025 in
  rows 322 to 324. That is why 2016-2025 cannot judge it and unread years are needed.
- The 2010-2016 bars have been read four times, for other rules: the opening rule (look 865), its tight form (883), the
  prior-day high / low overnight break and the Globex flush continuation (899), the monthly open overnight (921). None of them
  used the overnight range or the first hour's range in cash hours.

## 3. Data

NQ full-history stitched 1-minute bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), trade dates 2010-03-11..2016-09-08. ES,
same window, is the second market. Thin-front sessions (roll calendar) are excluded. The first 20 sessions have no ADR20 and
drop out. No bar after 2016-09-08 is read except the 2016-2025 years already read (the code check of section 9).

## 4. The trade (frozen; identical to rows 322 and 323)

- **Ranges.** ON = the high and low of 18:00-09:29 (at least 300 bars). IB = the high and low of 09:30-10:29 (all 60 bars).
  The cash session must be full (at least 385 bars), on one contract. A range under 1 point wide is not used.
- **Break.** The first bar in cash hours (ON: from 09:30; IB: from 10:30) that trades a tick beyond an edge while the prior
  close was inside the range. It must come before 15:00. A bar that does two things at once is not used. Only breaks count
  (cells ON_BO and IB_BO); a first event that is a re-entry is not traded.
- **Entry.** The open of the next bar, WITH the break. D = the distance from the entry back to the far edge of the range.
- **Target and stop.** Target = D beyond the entry. Stop = 0.25 x D back toward the range. Both are moved away from the entry
  to the 0.25 tick grid. Stop and target inside one bar = the stop. A bar that opens beyond a barrier fills at its open.
- **Exit by time.** The close of the 15:59 bar.
- **Units.** Points with the trade divided by that day's ADR20, less a 1.0-point round trip at today's range (ADR20 910.4).
  Dollars on one MNQ = 2 x 910.4 x the mean.

## 5. The counted test and the rule (frozen)

ONE test: **the book** = every ON_BO and IB_BO trade on NQ in the window, taken together. Mean above zero, one-sided. p = the
larger of the day-block and the month-block bootstrap (a day's two trades stay in one block).

- **CONFIRMED** = p under 0.05, AND the book's dollars above zero, AND both halves of the window above zero (split at
  2013-06-10), AND each range's own dollars above zero, AND the ES book above zero. This is the bar the first look at these
  years used (the opening rule, 2026-12-04), with "each range above zero" added because the book is two ranges.
- **SAME DIRECTION, UNDER THE BAR** = the book is above zero and a condition fails.
- **NOT SUPPORTED** = the book is at or under zero.

No size floor is set: a p under 0.05 already needs a dollar figure well above zero (section 9 gives it).

## 6. Described, no verdict

Each range alone; the exit mix; long and short; each year; without the best 20 trades; a fill 0.5 point worse; fills off the
tick grid (row 322's original walker); the fade side with the same shape (a placebo); the same trades at their own years' range
with a 1-point cost; 2010-2025 joined. Not read on these years: the night-volume groups, other stop shapes, other ranges, other
exits.

## 7. Next steps

- **CONFIRMED.** The trade is a registered candidate. Next, in order: (1) one look at the bars after 2025-05-16, on a separate
  go, to answer "is it true now"; (2) a paper log (counts only) and a seat on the Sim1 roster through the weekly review; (3) the
  Lucid race arithmetic on its own trade stream.
- **SAME DIRECTION, UNDER THE BAR.** Not a tested edge. Parked as described. The look at 2010-2016 is spent, so only new bars
  (the bars after 2025-05-16 on a separate go, or a forward log of two to four years) can add evidence.
- **NOT SUPPORTED.** Parked. The 2016-2025 reading is put down to selection among the shapes of rows 322 to 324.
- Whatever the outcome, no variant of this trade (stop, range, exit, gate) is read on 2010-2016 afterwards.
- A failure gets its autopsy in the register row.

## 8. Limits

- 2010-2016 answers "was it true then". It does not answer "is it true now" (the user, 2026-12-05: edges fade).
- The index traded between about 1,800 and 4,800 in those years, so a tick was a larger share of the range than it is now. The
  tick-grid rule therefore costs more there than today. This leans against the trade and is accepted.
- The dollar figures are today's dollars (ADR20 910.4, 1-point cost). At those years' own range a 1-point cost was a far larger
  share of a trade, so the own-years line of section 6 is expected to be negative and says nothing about today.
- One-minute bars: a stop and a target inside one bar are scored as the stop.

## 9. Code check and power (before the look; no bar of 2010-2016 opened)

Check (look 939, logged 2026-12-05 19:49:46 ET, `check A`): the older-years code path run on 2016-2025 reproduces the saved figures of
look 934 exactly: 2,031 and 2,032 trades, +27.76 and +22.30 on the tick grid, +28.66 and +23.13 off it, and the same break
bars as row 322's saved events. The look refuses to run unless this check passed on the same file (hash stored).

The book on 2016-2025 (in-sample, the reference; not a test):

| | N | $ a trade | 90% interval | one-sided p | halves | years above zero | without best 20 | fade side |
|---|---|---|---|---|---|---|---|---|
| NQ book | 4,063 on 2,131 days | +25.03 | +11.71, +38.37 | 0.0007 | +29.63 / +20.66 | 9 of 10 | +14.96 | -5.36 |
| ES book | 4,026 on 2,133 days | +13.14 | -0.55, +26.91 | 0.057 | +16.33 / +10.17 | 8 of 10 | +1.63 | -8.39 |

Expected in 2010-2016 (scaled by the length of the window): about 3,040 trades, standard error about 9.4 dollars. A p under
0.05 needs about +15.4 dollars a trade, 62% of the seen size.

| If the true edge is | the look finds it |
|---|---|
| the seen size (+25) | 85% |
| three quarters of it (+19) | 64% |
| half of it (+12.5) | 38% |
| a quarter of it (+6) | 16% |
| nothing | under 5% |

Odds given to the user before the go: about 1 in 3 to pass, because a figure picked as the best of several shapes usually
shrinks by half or more on new data, and the pass also needs both halves, both ranges and ES above zero.
