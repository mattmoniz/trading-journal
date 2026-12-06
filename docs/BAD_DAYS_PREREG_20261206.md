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

## 9. Result (look 1004, 2026-12-06 after 15:15 ET; `scratch/edge_plan/bad_days/result.json`, `run.log`, `probe.log`)

**NOT SHOWN on all six.** No reading known by 09:30 tells the bad days of either trade from the good ones. Every gap is smaller
than what this look could find, and none has a raw p under 0.30.

Session dollars on one MNQ at ADR20 910.4 (averages over all sessions in the group, winning and losing days together, after costs):

| Counted test | HIGH third / flagged | LOW third / other | Gap (90% band) | p (slid) | Halves; 2023-25 | Found 4 in 5 at |
|---|---|---|---|---|---|---|
| Strong open by VIX level | +52.4 (307) | +30.9 (382) | +21.5 (-29 to +72) | 0.48 (0.47) | -19 / +60; +76 | 86 |
| Strong open by yesterday's range | +68.8 (305) | +35.6 (335) | +33.2 (-19 to +86) | 0.33 (0.30) | +33 / +36; +43 | 89 |
| Strong open by the night's range | +47.4 (325) | +18.7 (294) | +28.7 (-23 to +83) | 0.36 (0.37) | +17 / +40; +63 | 90 |
| Strong open by the night's volume | +50.9 (313) | +36.4 (331) | +14.5 (-37 to +67) | 0.65 (0.67) | +38 / -8; +20 | 89 |
| Strong open on CPI / payroll / Fed days | +49.5 (112) | +48.1 (814) | +1.3 (-65 to +67) | 0.99 (0.98) | -87 / +75; +81 | 113 |
| Break and run on CPI / payroll days | +106.8 (198) | +40.8 (1,903) | +66.0 (-41 to +174) | 0.31 (0.24) | +92 / +42; -6 | 182 |

Holm p 1.0 on each. The strong open's middle thirds: VIX +71.0, yesterday's range +40.8, the night's range +77.9, the night's
volume +59.4. **No group of the strong open is below zero**: calm or stressed, after a big or small day, after a busy or quiet
night, on a news day or not, it earned.

Described, not counted (break and run by the bench's readings, laid out as thirds on NQ; each release type alone):

- Break and run by VIX level: HIGH +51.5 / MID +104.6 / LOW +8.0 (gap +43, p 0.22). By yesterday's range: +2.6 / +77.4 / +66.3
  (gap -64, p 0.10; halves +5 / -125). By the night's range: +54.7 / +32.1 / +57.4 (gap -3). By the night's volume: +69.7 / -1.3 /
  +69.7 (gap 0). None is a new test; all were in the bench or the picker and none passed there.
- Release types alone, break and run: CPI days +2.5 (100) against +49.3; payroll days +213.3 (98) against +38.9 (raw p 0.065,
  slid 0.038; halves +334 / +15: mostly the first half, one of 27 described cuts, not a lead); Fed days -34.2 (67) against +49.7
  (p 0.28; this look could only find a gap of about 217). Strong open: CPI +33.5 (42), payrolls +35.3 (51), Fed +115.7 (21); none
  differs from the other days.

Anatomy of a bad day (a session at or under the trade's own 25th percentile):

| | Strong open | Break and run |
|---|---|---|
| Sessions; share up | 926; 56% | 2,101; 38% |
| An up day / a down day | +381 / -372 | +770 / -402 |
| A bad day | the full stop, -457 | at or under -423, mean -583 |
| Worst tenth of days | -457 each, 28% of all losing dollars | mean -729, 29% of all losing dollars |
| The day's range over its 20-day average, bad / middle / best quarter (hindsight) | 0.92 / 0.87 / 1.18 | 1.04 / 0.75 / 1.23 |
| Share of the day's range kept from open to close (hindsight) | 0.40 / 0.57 / 0.69 | 0.38 / 0.42 / 0.72 |
| Two break trades that day, bad / other days | | 99% / 88% |

- **What a bad day is.** Not a quiet day. On the break trade it is a day of ordinary size (1.04 of the average range) that went
  both ways and kept only 38% of its range: both breaks failed (99% of bad days held two break trades). The quiet days (0.75 of
  the average) are the middle ones, small either way. The best quarter are the days that kept going (72% of the range kept). The
  strong open's bad day is the same picture in small: a day that kept 40% of its range after a one-sided first half hour.
- **Bad days spread over the groups (LOW / MID / HIGH) against all traded days.** Strong open: VIX 38/24/38 against 41/26/33,
  yesterday's range 34/31/35 against 36/30/33, the night's range 28/31/40 against 32/33/35, the night's volume 33/25/41 against
  36/30/34; news days 10.8% of bad days against 12.1% of all. Nothing. Break and run: VIX 38/27/35 against 41/25/33; but
  **yesterday's range 20/28/52, the night's range 4/34/61 and the night's volume 12/30/58, against about a third each.** The
  break trade's bad days in dollars sit after wide, busy nights, although its average after a wide night equals its average after
  a narrow one (+54.7 against +57.4). The likely reason is mechanical (the stop is a quarter of the broken range, so a wide night
  stakes more dollars); the addendum below shows it instead of assuming it.
- **Audit.** Self-test 9 of 9; the trades as they are reproduce the saved books (+48.30 on 926; 2,101 break sessions); the
  readings are recounted another way by `audit` (result in the addendum's note).
- **Against section 6.** I gave SHOWN about 1 in 10 and a lean on at least one about 1 in 4: neither happened.

Limits. The window is the one both trades were chosen on. The look could only find large effects (about 86 to 113 dollars a
session on the strong open, 182 on the break trade's release days). CPI days before 2021 often did not move this market
(section 8). Not a retiring null (co-025): parked.

### Addendum planned 2026-12-06 after the result, before its numbers (a description; its own look, no counted test)

Why: the break trade's bad days in dollars sit after wide nights (61% against 35%) while the average is the same. To be shown:
by the night's-range third, the stop in dollars a trade and the stake a session (the sum of that day's stops), the session
average and spread, the share of bad days, what an up day and a down day are worth, the session result in units of its own
stake, and each third's share of all losing dollars, all winning dollars and the net. The same by the trade's own stop in dollars
(thirds of the whole book: a description, the cut-offs are fitted to the window). The strong open beside it as the contrast (its
stop is a fixed quarter of ADR20). Expected: the result per unit of stake about equal across the thirds, the stake two to three
times larger in the HIGH third. If the result per unit of stake were clearly lower after wide nights, that would be an
after-the-fact split needing its own test, not a finding.

### Addendum result (look 1005, 2026-12-06 15:18 ET; `scratch/edge_plan/bad_days/stakes.json`, `stakes.log`)

**How many dollars a break-trade day puts at risk is known before the open. Whether the day will be good is not.**

Break and run by the night's range, session dollars on one MNQ (a bad day = at or under -423):

| Night's range | Sessions | Stop a trade | Stake a session | A session (spread) | Up day / down day | Bad days | Share of losing dollars / winning dollars / the net |
|---|---|---|---|---|---|---|---|
| LOW third (quiet night) | 668 | 156 | 308 | +57.4 (473) | +544 / -287 | 3% | 22% / 24% / 39% |
| MID | 673 | 216 | 420 | +32.1 (658) | +764 / -389 | 27% | 32% / 30% / 22% |
| HIGH third (wide night) | 737 | 295 | 570 | +54.7 (926) | +1,011 / -514 | 44% | 46% / 45% / 41% |

- **As expected, it is the stake.** After a wide night the trade stakes almost twice the dollars of a quiet night (570 against 308
  a session), so a down day costs almost twice as much (-514 against -287) and an up day pays almost twice as much (+1,011 against
  +544). The average is the same (+54.7 against +57.4). The wide-night third holds 46% of all losing dollars and 45% of all
  winning dollars.
- **Per unit of stake** the quiet nights look better (LOW +0.122, MID +0.031, HIGH +0.016; HIGH minus LOW -0.106, 90% -0.236 to
  +0.021, p 0.17; halves -0.134 / -0.087; 2023-25 +0.030). Not shown, an after-the-fact split, and the cut by the trade's own stop
  in dollars does not agree with it (small stops, median 142: +7.6 a trade, +0.042 per unit of stop; middle, 211: +31.1, +0.147;
  large, 322: +35.3, +0.093). Not a lead.
- **Strong open, the contrast.** Its stop is a fixed quarter of ADR20, and its figures do not move with the night: LOW +18.7
  (spread 377, bad days 22%), MID +77.9 (395, 24%), HIGH +47.4 (418, 28%).
- **What it means for improving.** Leaving out the break trade after wide nights would be a SIZE choice, not an edge: it removes
  46% of the losing dollars and 41% of the net together. Rough arithmetic from the table (not a run): reward per unit of swing
  over the window about 2.9 without the wide third against 3.0 with it. Its use would be to fit a small loss room, since one micro
  cannot be made smaller: the stake after quiet and middle nights is 308 to 420 dollars a session against 570. Whether that form
  fits a 2,000-dollar room is planning arithmetic of the row 347 kind, to be run only on the user's word; it is not claimed that
  those days are better.
- **Audit.** `audit`: the night and cash figures of 300 sessions recounted by clock masks, the ranks by scipy, the flags of all
  2,238 sessions from the raw date file: 0 mismatches. The addendum's session sums equal the saved session series.

Next (section 7): PARKED (co-025). Sim1 and the paper logs are unchanged. No other cut-off, reading or second split of these on
2016-2025; no look at 2010-2016 is asked.
