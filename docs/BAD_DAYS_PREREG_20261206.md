# Bad days of the two proven trades: volatility, busy or quiet nights, scheduled news. Plan written before any result (register row 354)

Written 2026-12-06, after 15:07 ET. Family / claim `bad_days_known_before_20261206`. Script `scripts/edge_plan/bad_days.py`.

User, 2026-12-06: "Hmm on bad days is there anything we can tell about volatility or busy vs quiet nights? New announcements? What
is it about bad days that we can learn from or improve?"

## 1. What is already known (so this test asks something new)

- **Break and run.** The signal bench (rows 329-335; NQ + ES + RTY, 7,730 trades, 80 inputs in 5 batches, none passed) already held
  the volatility readings (yesterday's range against the 20-day average, the VIX level, its 1- and 5-day change: together +3.5
  dollars a trade, p 0.41), the Fed-day flag (its +33.8 was the long-against-short gap, not a Fed-day effect), the 08:30 release
  footprint (+10.5, p 0.23) and the bond and currency night moves. The frozen picker (row 327) held the night's own move and volume
  rank and did not hold on 2010-2016. Those are NOT tested again here; they are only laid out as plain thirds on NQ so the user can
  see them. Missing from the bench: CPI and payroll days as dated lists (batch 1 could not get the dates).
- **Strong open.** Never sorted by any of these.
- A bad day of the break trade is mostly two failed breaks (70% of its trades stop, a typical stop about 211 dollars); a bad day of
  the strong open is one full stop (about 457 dollars) after a one-sided first half hour reverses.

## 2. Question

Can anything known by 09:30 (how volatile the market is, how big yesterday was, how busy the night was, whether a scheduled
release falls on the day) tell the bad days of these two trades from the good ones? And, described: what does a bad day look like
afterwards?

## 3. Data

NQ 1-minute bars 2016-09-09..2025-05-16 and the two saved books (strong open 926 trades, break and run 4,007), as session dollars
on ONE MNQ in today's dollars (ADR20 910.4) after costs (`size_on_proven.days`). The unit is the whole session. Nothing after
2025-05-16 and nothing before 2016 is read.

Release dates: CPI and the employment report from the St. Louis Fed's ALFRED lists (releases 10 and 50; fetched 2026-12-06; saved
as `scripts/quant/data/us_cpi_empsit_release_dates_2016_2025.csv`, 115 and 111 dates over 108 months). The lists also hold a few
revision dates, so one rule is fixed here: **CPI = the later date when a month holds two** (the earlier one is the yearly
seasonal-factor revision), **payrolls = the first date of the month**. That leaves 108 and 108. The rule is checked without any
price or outcome by the volume of the 08:30 minute on the kept and on the dropped dates. Fed days: the calendar on file
(`scripts/quant/data/fomc_scheduled_2010_2025.csv`).

## 4. The readings (frozen; all known by 09:30 of the session)

| Reading | What it is | Groups |
|---|---|---|
| `vix` | the last VIX close before the session, ranked among the 250 closes before it (the bench's own function) | LOW = rank at or under 1/3, HIGH = at or over 2/3 |
| `yr` | yesterday's cash range over the average cash range of the 20 sessions before today, ranked among the previous 250 sessions (at least 60) | same |
| `nr` | the night's range (18:00-09:29) over that same average, ranked the same way | same |
| `nv` | the night's volume ranked among the previous 60 nights that were not thin holiday sessions (at least 30) | same |
| `news` | a CPI day, a payroll day or a Fed day | flagged / other |
| `rel` | a CPI day or a payroll day | flagged / other |

All ranks look backward only. No cut-off is fitted to the results.

## 5. Counted tests (one EXPLORE look, ledger tests = 6, Holm across the six, two-sided)

Session dollars, HIGH third minus LOW third (or flagged minus other), by the house difference test
(`overnight_busy_quiet.diff_test`: days, then months, resampled whole; the larger p):

1. strong open by `vix`; 2. strong open by `yr`; 3. strong open by `nr`; 4. strong open by `nv`; 5. strong open by `news`;
6. break and run by `rel` (the two release lists the bench did not have).

Beside each: a slid-calendar placebo (the labels are moved together by every whole number of sessions around the calendar; the
share of slides with a gap at least as far from zero).

- **SHOWN:** Holm p < 0.05, the slid-calendar p < 0.05, both halves (split 2021-01-01) and 2023-25 on the same side as the whole.
- **LEAN:** raw p < 0.05 and both halves on the same side.
- **NOT SHOWN:** anything else.

Described, not counted: break and run and both trades together by every reading (the bench inputs laid out as thirds); each release
type alone; and the anatomy of bad days (a bad day = a session at or under the trade's own 25th percentile): how much a bad day
costs, what share of all losses the worst tenth carries, the day's own range and how much of it the day kept (hindsight, not usable
before the day), and how the bad days spread over the groups of each reading against all traded days.

## 6. Power and odds, said before the run

Counts and power go in section 8 from the counts-only step. Rough figures now: the strong open has 926 sessions, about 310 a
third, a spread near 420 dollars a session, so a third-against-third gap has a standard error near 34 dollars and is found 4 times
in 5 only at about 95 dollars or more (the trade's whole average is 48). News days: about 270 of 2,130 sessions, about 120 with a
strong open, a standard error near 41. This look can only find a large effect: a group that earns nothing or loses while the other
earns about double.

My odds: SHOWN on any of the six about 1 in 10. A LEAN on at least one about 1 in 4, and six two-sided tests give one raw p under
0.05 by luck alone about 1 time in 4, so a lone lean is close to worthless. Nothing has sorted the break trade so far (80 inputs).
Stated for the record: two leads found on this window failed their looks at 2010-2016 today (rows 350, 352), and a third added
nothing (row 353).

## 7. What each outcome means (next-step tree)

- **SHOWN on a reading:** it is a lead from the window both trades were chosen on. The user is asked for ONE look at 2010-2016
  for that one reading (VIX, ranges, volume and the Fed calendar exist there; the release lists would be fetched for those years),
  with its power and with odds shaded for today's failures. Nothing changes on Sim1 or the paper logs before that holds.
- **LEAN:** recorded; read forward only (the paper logs), on the user's word; no look asked.
- **NOT SHOWN:** parked (co-025) with the autopsy (the size of each gap and what this look could have found). The practical answer
  to bad days then stays what rows 347 and 349 gave: they cannot be picked out ahead, so they are sized for (one micro, the room
  above the loss limit, a walk-away line, money taken out as it is made).
- Either way: no other cut-off, no other reading from these three groups and no second split of these six on 2016-2025.

## 8. Amendment log

- 2026-12-06 15:15, before the run. Self-test 9 of 9 on made-up data (the rank by hand, the thirds, the release rule on the real
  file, made-up bars for the night and cash figures and the flags, a planted 150-dollar effect found by both tests and no effect
  not found, the verdict rule). One self-test line was corrected before any result: its made-up flags fell on every 8th day, which
  repeats under the slide; they now fall on random days. Counts-only step (`probe`, no result split by any reading):
  - 2,238 sessions with readings, 2,188 on the calendar of traded days, none of the traded days missing. Strong open 926 sessions,
    break and run 2,101. Spread of session dollars: 399 and 716.
  - **The release rule holds.** The 08:30 minute's volume against its 20-session median: payroll days a median 7.7 x, none of 102
    under 1.5 x; CPI days a median 6.8 x; the 10 dates the rule dropped a median 1.0 x; ordinary sessions 0.92 x. Sixteen CPI days
    show no jump: all in 2016-2020 (7 of 11 in 2020), none from 2021 on (median 9 to 14 x). So before 2021 a CPI release often did
    not move this market at all; the flag pools those days with the later ones. The dates themselves are right. Eleven kept dates
    have no session: seven before the bars begin and four Good Fridays.
  - Groups, strong open: by VIX 307 HIGH / 382 LOW; yesterday's range 305 / 335; the night's range 325 / 294; the night's volume
    313 / 331; news days 112 of 926 (CPI 42, payrolls 51, Fed 21). Break and run: CPI / payroll days 198 of 2,101.
  - Power: a third-against-third gap on the strong open has a standard error near 31 dollars a session and is found 4 times in 5
    at about 86 to 90 dollars (about 106 to 112 at Holm's hardest step); news days 113 (140); break and run on release days 150
    (186). The strong open's whole average is 48 and the break trade's 47 a session, so only a group that loses outright while the
    other earns double would be found.
  - The night's range and the night's volume are close to one reading (rank link 0.67); VIX is linked 0.15 to 0.30 with the rest.
  - Odds of section 6 unchanged.

## 9. Result
