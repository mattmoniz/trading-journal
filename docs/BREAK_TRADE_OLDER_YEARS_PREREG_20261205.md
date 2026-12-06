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

## 10. RESULT (look 941, logged 2026-12-05 19:50:42 ET, after commits 25142b46, bcf332f4, ecb78c09; descriptions 943, 944, 945): CONFIRMED on 2010-2016; too large a swing for an evaluation race at one MNQ

User go: "Can we use it effectively and trade it / Go both". One look, the frozen trade, nothing changed. Recounts after the
look: 600 of 600 trades equal the bar-by-bar recount, 400 of 400 session ranges and first breaks equal the plain recount.

NQ 2010-03-11..2016-09-08, dollars a trade on one MNQ at ADR20 910.4 after a 1-point cost:

| | N | $ a trade | 90% interval | one-sided p | halves | years above zero | without best 20 | fade side | long / short |
|---|---|---|---|---|---|---|---|---|---|
| **Book (counted)** | 2,987 on 1,577 days | **+20.03** | +5.45, +35.12 | **0.0192** | +31.09 / +9.49 | 6 of 7 | +8.48 | -4.22 | +35.43 / +2.04 |
| Overnight range | 1,518 | +18.54 | -2.25, +39.52 | 0.109 | +29.07 / +8.42 | 5 of 7 | -2.85 | +2.54 | +44.76 / -10.83 |
| First hour (IB) | 1,469 | +21.57 | +3.13, +40.29 | 0.025 | +33.19 / +10.58 | 5 of 7 | +1.69 | -11.21 | +26.17 / +15.96 |
| ES book | 2,993 | +7.28 | -7.85, +22.81 | 0.219 | +8.17 / +6.43 | 4 of 7 | -5.11 | -11.18 | +30.64 / -18.50 |

**Verdict by the frozen rule: CONFIRMED.** p under 0.05, the book above zero, both halves above zero, each range above zero,
the ES book above zero.

- Exits (book): targets 15.8% (+840 on average), stops 71.1% (-232), time 13.0% (+398). Median risk 215 a trade.
- By year: 2010 +24.9, 2011 +58.3, 2012 +10.0, 2013 +25.6, 2014 +11.9, 2015 -4.1, 2016 +12.8.
- A fill 0.5 point worse: +19.03. Off the tick grid: +22.80. At those years' own range with a 1-point cost: -1.152% of a
  day's range a trade (ADR20 median 42.9 points, so a point of cost was 2.3% of a day's range; expected, says nothing about
  today).
- 2010-2025 joined (described): 7,050 trades, +22.91 [+12.82, +32.94], p 0.0001, 14 of 16 years above zero, +16.92 without
  the best 20. 2016-2025 alone +25.03. The most recent read stretch, 2023 to May 2025: +32.00 a day, about +17 a trade (2023
  -11.5, 2024 +49.4, 2025 +4.0).

**What is weaker than the headline**

- The second half (+9.49) is a third of the first (+31.09), and 2015 is below zero.
- On NQ nearly all of it shows on the long side (+35.43 against +2.04), in years when the index rose. Longs and shorts are
  about equal in number (1,609 and 1,378), so the book is not the market's rise alone: the average of the two sides is +18.7.
  On 2016-2025 both sides were above zero (+33.55 / +14.80).
- ES is above zero as the rule requires, and weak (+7.28, p 0.22); its overnight-range leg is flat (-1.28).
- The overnight-range leg alone is not significant (p 0.109) and is below zero without its best 20 trades. The book carries it.

**Can it be traded in an evaluation? (looks 943-945, descriptions, no verdict)**

One MNQ at ADR20 910.4, 2010-2025 joined: 1.90 trades a day, +43.56 a day, day-to-day spread 703, losing days 61.9%, longest
run of losing days 15, deepest drawdown on the history 16,618, median daily stop 422. The race is +3,000 before a 2,000 loss
limit trailing the best end-of-day balance (20,000 paths of 20-day blocks; "strict" does not start a day when the room left is
under the daily stop):

| | Pass | Pass (strict) | No edge (strict) | Typical days to pass |
|---|---|---|---|---|
| Break book, 1 MNQ, 2010-2025 | 38.4% | 29.9% | 20.4% | 12 |
| Break book, 1 MNQ, 2023-25 | 37.4% | 27.5% | 21.2% | 12 |
| Break book, 2 MNQ, 2010-2025 | 38.0% | 23.9% | 18.9% | 4 |

On one calendar (3,535 sessions, 2011-02..2025-05) with the strong open's registered form, one MNQ each (day-to-day link +0.24):

| Plan (loss limit / target) | Strong open alone | Break book alone | Both |
|---|---|---|---|
| 50K (2,000 / 3,000) | 54.9% (strict 40.8%) | 37.9% (29.6%) | 40.0% (22.5%) |
| 100K (3,000 / 6,000) | 57.5% (47.0%) | 30.2% (24.4%) | 33.3% (20.3%) |
| 150K (4,500 / 9,000) | 74.6% (67.7%) | 35.1% (29.3%) | 40.1% (29.0%) |

Per session: strong open +21.12 against a spread of 265; break book +40.15 against 697; both +61.27 against 804. 2023-25 reads
the same (strong open 54.7%, break book 37.3%, both 41.1% on the 50K plan).

**Reading.** The edge held on years it was never fitted to. It earns more dollars a session than the strong open and swings
2.6 times as much, so against a fixed loss limit it passes less often, and adding it to the strong open lowers the pass odds on
every plan size. At one MNQ and today's range it is not an evaluation passer. Its use is where the swing can be carried: a
paper log and Sim1 now, an account with more room later, or a narrower form of the trade.

**Next steps (section 7's tree, CONFIRMED branch, with the pass arithmetic added)**

1. One look at the bars after 2025-05-16, on a separate go: is it true now?
2. A paper log (counts only), then a Sim1 roster seat through the weekly review. Building the live detector is a live change
   and needs the user's go (hr-031, hr-073, cv-131).
3. A smaller-swing form (a nearer target with the same quarter stop, or one range only) is a NEW registered test on bars it has
   not seen. It is not read on 2010-2016 or 2016-2025.
4. Not added to an evaluation at one MNQ while the range is this wide.
