# The burst on the 500-volume tape: initiation, capitulation and the grind after it (register row 415; family / claim `tape_burst_20261209`)

The user, 2026-12-09, from two screenshots of their Sierra 500-volume chart (Bar Time Duration, UpTick Volume, DownTick Volume):
"when the bar rate gets really low there seems to be a drop in the down tick and a quick move in the uptick the trade pivoted ... the
general volume on the uptick is higher overall then the general volume of the down tick and the price moves up" and then "the burst,
it can either be initiation or capitulation of the prior move. I feel like the aggregate amount of selling vs buying matters too. more
aggregate buying might be that grind up effect after an initial burst". And: "is there anywhere to use trin here?"
Written BEFORE any outcome is read. Script `scripts/edge_plan/tape_burst.py`. The user's idea is tested as described; the numbers
below only make it countable.

## What is measured (all known at a bar close; nothing faster than a bar)
- Bars: 500 contracts each, the full session, built from the 10-year tick store with the repo's volume-bar rule. Checked against the
  existing bar cache on three days: open / close 100% equal, at-ask volume identical, high / low 99.8%+.
- UpTick / DownTick volume: Sierra's documented rule (studies 250 / 251): a trade above the previous trade is an uptick; a trade at
  the same price takes the direction of the last change. This is NOT at-bid / at-ask volume (the two correlate 0.91 per bar).
- **Burst** at the close of bar i: the last 3 bars formed faster than 95% of the previous 100 three-bar windows, AND their uptick
  share is further from one half than 80% of them. Rolling references only (hr-003). Direction d = the heavy side.
- **Context** from the 30 bars before those 3: CAPITULATION = the burst goes WITH a prior move in the top third (by size) of the
  previous 100 bars' prior moves; INITIATION = the burst goes AGAINST the prior move, or the prior move is in the bottom third;
  MIXED = the rest (not tested).
- **After-burst aggregate**: (uptick minus downtick volume) / volume over the next 20 bars, signed with d.
- **TRIN**: minus d times the change in log TRIN (Nasdaq) over the 15 completed minutes before the burst (falling TRIN on an up
  burst = stock volume flowing into advancers = the stocks confirm).
- Entry = the open of the next bar; outcome = the move over the next 30 minutes, signed, in ADR20. One event per 30 minutes.
  Primary population: cash hours, entries 10:00 to 15:30 ET. Search half 2016-10-03..2020-12-31.

## The four tests (one-sided, Holm at 0.05 over the four)
- **T1 initiation continues**: the mean signed move after INITIATION bursts is above zero.
- **T2 capitulation reverses**: the mean signed move after CAPITULATION bursts is below zero.
- **T3 buying after the burst = the grind**: among all bursts, the more the next 20 bars' up-minus-down volume agrees with the
  burst, the further price goes in the following 30 minutes (entry after those 20 bars), after controlling for how far price moved
  during the 20 bars.
- **T4 TRIN confirms**: among all bursts, the more TRIN confirms, the larger the signed 30-minute move, after controlling for the
  prior move.
- Statistic: sessions as the unit, Newey-West lag 5 (`scripts/quant/validate.py`). A test PASSES THE SEARCH HALF only if Holm p <
  0.05, both parts (before / from 2019-01-01) have the right sign, the placebo (each session's directions flipped at random, T1 / T2)
  gives p < 0.05, AND the money hurdle holds: T1 / T2 mean at least 0.02 ADR20; T3 / T4 top third at least 0.02 ADR20.
  0.02 ADR20 = about 6.7 points = $13 before the $4 cost at the May 2025 range (335 points); in 2017 (43 points) it is under the
  cost, so the hurdle is judged in range units and the dollars are shown at each period's own range.
- Reported as description, not verdicts: lopsided-but-not-fast windows (does speed add anything to the lopsidedness?), entry 15
  seconds late, up bursts against down bursts, Globex (20:00 to 09:00, from scratch, hr-002 / hr-039).

## Verdict words and what follows
- A pass on the search half = a LEAD, frozen exactly as written, then ONE look at 2021-01-01..2025-05-16 with the same script
  (`confirm --go`). A pass there = a paper log (WATCH bar), not a trade. No pass on the search half = NOT SHOWN for 2016-10..2020-12
  as written; the 2021-2025 half is not opened for that test.
- Anything that stands out in the description is a new idea needing its own registration, not a result.

## Facts before the look (outcome-blind)
- 2,206 sessions of bars (2016-10-03..2025-05-16), 997 bars a session, median bar 28 seconds. Search half: 1,056 sessions with a
  range reference, 12,515 burst bars in cash hours on 1,008 sessions: 5,478 capitulation, 4,346 initiation, 2,691 mixed; 44% of
  bursts are up bursts (down bursts are more common, which fits the user's read that falls are fast).
- Fake tape (prices independent of speed and of the tick split; 40 runs of 250 sessions): false positives at a stated 5% were
  T1 1/40, T2 4/40, T3 0/40 (4 of 40 is inside the binomial range for 5%). A planted +0.03 ADR20 continuation was found (T1 t +7.8).
- Power: a 30-minute move has an SD of about 0.12 ADR20; with roughly 1,500 events a context the smallest effect seen 80% of the
  time at the Holm level is about 0.01 ADR20, half the hurdle. So a null here would be a real null for this shape.
- Odds stated before the look: a pass on the search half for at least one test about 20%; a pass that then also holds on 2021-2025
  about 8-10%. Earlier relatives (bar speed, delta absorption, rows 144-146) did not show an edge; what is new here is the
  initiation / capitulation split and the after-burst aggregate. TRIN alone about 10%.

## Limits
- The uptick rule and the bar's own price change are partly the same thing ("more upticks, price went up" is true by construction
  inside the bar); every test here is about the move AFTER the bars that define the signal.
- First-passage: the burst is defined on closed bars and the entry is the next bar's open, so nothing of the burst's own move is
  credited.
- Rows 412-414's readings are not re-tested here; TRIN enters only as a 15-minute change at a new kind of event.

## Result (2026-12-09 about 10:35, search half 2016-10-03..2020-12-31, cash hours; look 1140)
3,720 bursts on 1,006 sessions: 1,640 initiation, 1,219 capitulation, 861 mixed. Signed 30-minute move in ADR20:
- **T1 initiation continues: NOT SHOWN.** Mean -0.004 (it leaned the wrong way), t -1.23, 46% went the burst's way; parts -0.016 / +0.004; placebo p 0.79.
- **T2 capitulation reverses: NOT SHOWN.** Session t -0.06; pooled, capitulation bursts leaned to carry ON by 0.010 (not a reversal), 49% reversed; placebo p 0.95.
- **T3 buying after the burst: NOT SHOWN.** Slope t -0.49 after the control; the third with the most agreeing flow made +0.001, the least +0.004.
- **T4 TRIN confirms: NOT SHOWN.** Slope t +0.85 (Holm p 0.79); top third +0.013 against -0.009, under the 0.02 hurdle, and the sign flips between the parts (+1.53 / -0.79).
- Description: lopsided-but-not-fast windows: 0.000 and -0.003 (speed adds nothing visible); entry 15 seconds late: the same. Globex
  (1,247 bursts): initiation +0.005 (t +1.08), capitulation carried on by 0.024 (t -1.28 as a reversal), nothing passes. Without the
  price control, after a DOWN burst the side of the next 20 bars' flow went with the next 30 minutes (+0.019 against -0.014), and
  after an UP burst it did not; the control (price already moved that way) takes it away, so it is momentum already in the price.
- Second method (per-bar loop, 1-minute-bar outcomes, plain t; look 1143; looks 1141 and 1142 were crashed runs that read no
  outcome): 3,683 events; T1 mean -0.008, t -1.79; T2 session t +0.47. Agrees.
- Verdict for 2016-10..2020-12 as written: NOT SHOWN on all four. The 2021-2025 half was NOT opened. Nothing frozen.
- What this does and does not say: a fast, one-sided burst on the 500-volume tape is real and visible, but for the 30 minutes after
  it price did not lean either way, whichever way the prior move pointed. It was not tested with a longer hold (the grind is slow),
  or with the burst at a level the day already marked.

## Addendum, row 416 (2026-12-09 10:38, written BEFORE this look): the same bursts on the chart's own scale
The user, after the result above: "I don't know what 15-minute bars are gonna tell you if I'm looking at 500 volume bars." Correct:
the pivot was seen on 500-volume bars (a median 31 seconds each in cash hours on 2016-2020; 50-59 s in 2016-17, 26-32 s in 2018-20)
and the result above scored it on a 30-minute clock. Same bursts, same contexts, same search half, nothing else changed:
- Entry = the open of the bar after the burst; outcome = the signed move to the close of bar 10 and of bar 20 after the burst
  (20 bars is roughly 10 minutes), in ADR20. One event per 40 bars.
- Four one-sided tests, Holm 0.05: initiation continues (10, 20 bars), capitulation reverses (10, 20 bars). Sessions as the unit,
  both parts the right sign, flip placebo p < 0.05, and the money hurdle: a mean of at least 0.012 ADR20 (about 4 points = $8 before
  the $4 cost at the May 2025 range).
- Description: the average signed price path from 30 bars before to 40 bars after the burst by context (left of the burst is partly
  by construction), up against down bursts, lopsided-not-fast, Globex.
- This is a SECOND look at the same half for the same family (the ledger counts it); the first look was a clean null, so the horizon
  was not picked from a result that favoured it. A pass = a LEAD, then the one look at 2021-2025. Odds stated first: a pass about
  15%; a visible but sub-cost lean (real, too small to trade) about 30%.
- The user cannot trade on speed: decisions here are at a bar close and the hold is minutes, not seconds.

### Row 416 result (2026-12-09 about 10:40, look 1144; search half, cash hours)
4,438 bursts on 1,005 sessions (1,941 initiation, 1,455 capitulation, 1,042 mixed); 20 bars = a median 532 seconds.
- Initiation continues: 10 bars -0.0001 ADR20 (t -0.70, 52% the burst's way), 20 bars -0.0014 (t -1.31, 50%). NOT SHOWN.
- Capitulation reverses: 10 bars it carried on by 0.0025 (t -1.81 as a reversal), 20 bars by 0.0016 (t -0.74). NOT SHOWN.
- The path: in the 3 burst bars price moves about 0.06-0.07 ADR20 in the burst's direction (in the initiation kind price had been
  drifting the other way: this IS the pivot the user sees). From the burst's close on: +0.002 by bar 3, 0.000 by bar 10, -0.001 by
  bar 20, -0.005 by bar 40 (noise band about 0.003 a side). Capitulation: +0.002 by bar 20. Lopsided-not-fast and Globex: nothing
  (Globex capitulation carried on by 0.016 at 20 bars, t 1.34, 260 events: thin).
- Verdict for 2016-10..2020-12: NOT SHOWN on all four at the bar scale. The pivot is real but it is finished inside the burst bars;
  nothing is left for an entry at the close of the burst. The 2021-2025 half was not opened. No independent second method was run
  for row 416 (same code path as row 415, whose second method agreed); stated as a limit.
- Not tested: catching the burst while it forms (that is a seconds-level entry, outside what the user can trade), and where the
  burst happens (at a level).

## Addendum, row 417 (2026-12-09 10:42, written BEFORE this look): the user's four trades around the burst
The user, after row 416: "I have a few ideas, a hold to close, a hold till 12 PM, and also maybe a buy-limit and a sell limit on
either side of that burst. I don't know how far out it should be, and lastly also burst and then waiting for a move and a retest and
then getting in on the retest." Tested as described; same bursts, same search half (2016-10..2020-12, cash hours), nothing tuned.
R = the high-to-low height of the 3 burst bars (the distances scale with the burst itself, hr-003).
- **Hold to the close**: in the burst's direction from the next bar's open to the 15:59 close; bursts up to 14:00.
- **Hold to 12:00**: the same to the 12:00 price; bursts up to 11:30.
- **Limits either side**: a buy limit at the burst's close minus k x R and a sell limit at plus k x R, k = 0.5, 1, 2. The first one
  price trades THROUGH within 40 bars fills, the other is cancelled (both in one bar = skipped); exit 20 bars after the fill. The
  mirror trade (stop orders = a breakout bracket at the same prices) is exactly minus this before costs, so one number answers both.
- **Retest**: price first runs on by R beyond the burst's close within 40 bars, then trades back through the burst's close within 80
  bars of the burst; limit entry there, with the burst; target +R, stop -R (about where the burst began); a bar that touches both
  counts as the stop; a gap through the stop fills at the open; out after 60 bars or at 15:59.
- Six tests, Holm 0.05. The two holds and the three limit distances are two-sided (the user did not say which way; the side that
  passes is the one frozen); the retest is one-sided. Sessions as the unit; both parts (before / from 2019) the same sign; hurdle:
  holds 0.03 ADR20, limits and retest 0.012 ADR20 (about $8 before the $4 cost at the May 2025 range).
- Fake tape (a true random walk inside every bar, 40 runs): false positives at a stated 5% were 4, 2, 3, 3, 2 and 0 of 40. The
  retest rule reads slightly negative on a random walk (about -0.008 ADR20 there) because ties go to the stop: a small negative
  retest result is "nothing", not "it loses". A first fake tape with made-up wicks gave 11-20 false alarms of 40 on the limit and
  retest tests; that was the fake wicks (they mean-revert by construction), not the trade logic; the real bars' highs and lows are
  the traded path.
- This is the THIRD look at the search half for this family (the ledger counts it). A pass = a LEAD, then the one look at
  2021-2025. Odds stated first: at least one of the six passes about 15-20%; passes and then holds on 2021-2025 about 7%.
  Power: holds can see about 0.03 ADR20; limits and retest about 0.006-0.01.

### Row 417 result (2026-12-09 about 10:45, look 1145; search half, cash hours)
3,728 bursts on 1,008 sessions; the burst's height is a median 0.078 ADR20. Mean per trade in ADR20, in the burst's direction:
- Hold to the close (2,710): +0.005, session t -0.28, 50% right. NOT SHOWN.
- Hold to 12:00 (1,347): -0.011, t -1.90 (two-sided p 0.057, Holm 0.34), 50% right. NOT SHOWN; the lean is against the burst.
- Limits either side, fade: 0.5 heights +0.001 (t +0.09; fills on 99.5% of bursts), 1 height -0.001 (t -0.38; 94%), 2 heights
  -0.003 (t -0.98; 54%). The parts disagree in sign for 0.5 and 1. NOT SHOWN for the fade AND for its mirror, the breakout bracket.
- Retest (1,516 = 41% of bursts got the run-on and the retest): 0.000, t -0.15, 50% winners. NOT SHOWN.
- Description only: by the close, price went with the PRIOR move, not with the burst: capitulation bursts (with a big prior move)
  +0.035, initiation bursts (against it) -0.018. That is intraday momentum in the prior move (the break-and-run family's ground),
  not something the burst adds; it was not a test here. Globex: nothing (limits at 1 height t -1.61 as a fade).
- No independent second method was run for row 417 (limit stated). 2021-2025 NOT opened.

## Addendum, row 418 (2026-12-09 10:47, written BEFORE this look): the burst at a level the day already marked
The user, after row 417: "you can register that test as well." The one shape left that adds NEW information (where the burst
happens) rather than another exit. Same bursts, same search half (2016-10..2020-12, cash hours 10:00-15:30). Built and run by
Hydrogen (job J274) to this spec, audited by Claude before it is reported.
- Levels, all known before the burst: the overnight high and low and yesterday's cash high and low
  (`breadth_xray.session_levels`: onh, onl, pdh, pdl; a missing level is skipped). R = the height of the 3 burst bars; s = the open
  of the first burst bar; e = the close of the last; d = the burst's direction.
- **BREAK** burst: s and e are on opposite sides of a level and d points through it.
- **BOUNCE** burst: s and e are on the same side of a level, the burst bars' extreme on the level's side came within 0.25 R of the
  level (or pierced it), and d points away from the level.
- A burst that qualifies at more than one level counts once (BREAK wins over BOUNCE). Every other burst = NO LEVEL (the baseline).
- Outcome: entry = the open of the next bar; the signed move to the close of bar 20 after the burst, in ADR20. One event per 40 bars.
- Two one-sided tests, Holm 0.05: T1 BREAK bursts continue; T2 BOUNCE bursts continue. Sessions as the unit
  (`tape_burst.mean_test`), both parts (before / from 2019) the right sign, flip placebo p < 0.05, a mean of at least 0.012 ADR20,
  AND the mean must beat the NO LEVEL bursts' mean (reported with its difference).
- Description: 10 bars, 30 minutes, the close; lopsided-but-not-fast windows at the same levels (does the burst add to the level?);
  by level; up against down.
- This is the FOURTH look at the search half for this family (the ledger counts it). A pass = a LEAD, then the one look at
  2021-2025. Odds stated first: a pass about 15%; with a few hundred events a kind the test sees about 0.02 ADR20, so a small real
  lean could be missed. After this look the burst family is closed on 2016-2020 whatever it shows.

### Row 418 result (2026-12-09 about 10:52, look 1146; Hydrogen J274 built and ran it; Claude audit: 300 of 300 sampled events re-derived to the same kind and outcome)
4,438 bursts: 566 BREAK, 200 BOUNCE, 3,672 at no level (next 20 bars: +0.0004 ADR20). Hydrogen's fake tape: 0 and 3 of 40.
- T1 BREAK bursts continue: +0.003 (t +0.48), parts -0.002 / +0.007. NOT SHOWN.
- T2 BOUNCE bursts continue: NOT SHOWN, and the sign is the OTHER way: -0.0205 at 20 bars (session t -2.3 to -2.55), 44% went
  the burst's way, both parts negative (-0.023 / -0.019), both directions (-0.020 / -0.022), growing to -0.032 at 30 minutes and
  -0.034 by the close; strongest at yesterday's high / low (-0.040 / -0.046, 40 events each), weak at the overnight ones.
  In words: when a burst bounces OFF a level, price tended to come back at the level afterwards.
- This opposite reading was NOT a registered test (one-sided the other way), it has 200 events and it is the fourth look at this
  half: a lead to check once, nothing more. Frozen as row 419 below. The burst family is otherwise closed on 2016-2020.

## Addendum, row 419 (2026-12-09 10:53, written BEFORE its one look): fade the bounce burst at a level, 2021-01-01..2025-05-16
Frozen exactly from row 418: the same BOUNCE definition (`tape_burst_levels.classify_burst`), all four levels, cash hours. The trade
is AGAINST the burst (back toward the level): entry = the open of the next bar, exit = the close of bar 20. One test, one-sided:
the mean of minus y20 is above zero. PASS only if p < 0.05 (sessions as the unit), both parts (before / from 2023-03-01) positive,
flip placebo p < 0.05, the mean is at least 0.012 ADR20 (about $8 before the $4 cost at the May 2025 range), and it beats the same
fade on no-level bursts. A pass = a paper log (WATCH bar), not a trade. A fail = NOT SHOWN; the 2021-2025 half is then spent for
this family either way. Odds stated first: about 20% (a surprise sign from a fourth look usually shrinks; if the true lean is the
full 0.02 the test sees it about 85% of the time, at 0.012 about half the time).

### Row 419 result (2026-12-09 about 10:55, look 1147; 2021-01-01..2025-05-16, the family's one look at this half)
336 bounce bursts on 276 sessions. Fading them: +0.006 ADR20 at 20 bars, t +0.53, p 0.30, 49% winners, parts +0.008 / +0.004,
placebo p 0.15, -$0.46 a trade after cost; other horizons slightly negative. **NOT SHOWN.** The 2016-2020 reading (0.0205) did not
hold. Description only, not tests: break bursts +0.0085 at 20 bars on this half (t +2.71, 929) against +0.003 (t +0.48) on
2016-2020, under the 0.012 hurdle and about -$0.30 a trade after cost; bursts away from any level reversed by 0.003 (t 3.5), far
under cost. The burst family is closed on 2016-10..2025-05-16: five looks at the search half, one at the second half, nothing
passed. Parked (co-025).

## Addendum, row 420 (2026-12-09 10:56, written BEFORE this look): the burst by time of day and by how busy the day is
The user, after rows 418 / 419: "considering bursts at different times of the day and seeing if they hold for the day, or how they
are reflected throughout the day, and also what is relative volume on certain days where maybe the burst helps dictate the move ...
then maybe we just trade this on or use this on higher relative volume days or vice versa." Two new conditions on the same bursts.
Built and run by Hydrogen (J275) to this spec; Claude audits.
- Window: ONE pass over 2016-10-03..2025-05-16, cash hours. Both halves of this archive have already been read for this family
  (five looks at 2016-2020, one at 2021-2025), so there is no unspent history: a pass here = a paper log going forward (WATCH bar),
  nothing more, and the ledger counts the look.
- Bursts exactly as row 415 (`tape_burst.signals`: fast AND lopsided, `ok`), one per 30 minutes, entry = the open of the next bar.
  Outcomes signed with the burst, in ADR20: y20 = the close of bar 20; yclose = the 15:59 close.
- **Time of day** (4 tests, two-sided): the mean of yclose for bursts in 10:00-11:00, 11:00-12:30, 12:30-14:00, 14:00-15:00.
  Does a burst in that window hold to the close, or get undone? (09:35-10:00 is shown as description only: the reference bars
  there are pre-market ones, so almost everything looks fast.)
- **Relative volume** (2 tests, two-sided): RVOL at the burst = cash-session volume so far today (bars closed since 09:30 by the
  burst's time) over the median of the same count at the same clock time in the prior 20 sessions (at least 10). HIGH / LOW = above
  the two-thirds / below the one-third point of RVOL over all bursts in the previous 120 sessions (strictly earlier dates, at least
  40 sessions; hr-003). Tests: mean(HIGH) minus mean(LOW) for y20, and for yclose.
- Six tests, Holm 0.05. Sessions as the unit (`tape_burst.mean_test` for the bucket means; for the differences a Welch t on
  per-session means). A test PASSES only if Holm p < 0.05, both halves (before / from 2021-01-01) have the same sign as the whole,
  and the size is at least 0.03 ADR20 for yclose or 0.012 for y20 (the winning bucket's own mean for the RVOL tests).
- Description: y20 by time bucket; the mid RVOL third; time x RVOL means; up against down bursts; the mean ABSOLUTE yclose by
  RVOL third (a busy day moves more either way; that is size, not direction, and is not a result).
- Odds stated first: any pass about 10-15%. Six shapes of this burst were flat; a condition can still split a flat average, which
  is the reason to look once.

### Row 420 result (2026-12-09 about 11:00, look 1148; Hydrogen J275 built and ran it; Claude audit: 200 of 200 sampled events re-derived, outcomes and RVOL)
8,733 bursts, 2016-10..2025-05-16. Burst-to-close move in the burst's direction, ADR20 (session t; halves):
- 10:00-11:00: +0.0062 (t +0.18; -0.0146 / +0.0194). 11:00-12:30: +0.0018 (t +0.30).
  12:30-14:00: +0.0188 (t +1.67, two-sided p 0.09, Holm 0.56; both halves positive, under the 0.03 hurdle). 14:00-15:00: +0.0036 (t -0.37).
- Relative volume, HIGH minus LOW days: next 20 bars -0.0030 (t -0.85); to the close -0.0241 (t -1.51, p 0.13): if anything the burst held better on QUIET days, not busy ones.
- Hydrogen's noise check passed before the run. **NOT SHOWN on all six** (lowest Holm p 0.56). Busy days move more either way after a
  burst (size, not direction). The burst family stays closed on this archive for cash hours.

## Addendum, row 421 (2026-12-09 11:01, written BEFORE this look): the burst overnight (Globex)
The user: "Are you checking Globex as well?" and "drops in bar rate should be easier to spot in Globex as bars take much longer
to complete. And it should help in identifying tick spikes." Rows 418-420 were cash hours only (hr-002 gap). Tested from scratch
overnight (hr-039), never by loosening the cash-hours numbers. Hydrogen J276 builds and runs; Claude audits.
- Bursts as row 415, with `sec` from 20:00 to 09:00 ET (7200..54000), one per 30 minutes, entry = the open of the next bar; bar 20
  and the entry must both close before 09:30. ONE pass 2016-10-03..2025-05-16; a pass = a paper log going forward only.
- Outcomes signed with the burst, in ADR20: y20 = the close of bar 20; y0930 = the last price before 09:30.
- **Level** (2 tests, two-sided): yesterday's cash high and low only (the overnight high / low are still forming);
  BREAK and BOUNCE exactly as row 418 (`tape_burst_levels.classify_burst`); the mean of y20 for each.
- **Window** (4 tests, two-sided): the mean of y0930 for bursts in 20:00-00:00, 00:00-03:00, 03:00-07:00, 07:00-09:00.
- **Relative volume** (2 tests, two-sided): bars closed since 18:00 by the burst's time over the median of the same count in the
  prior 20 sessions; HIGH / LOW thirds against bursts of the previous 120 sessions; HIGH minus LOW for y20 and for y0930.
- **The sharpest bursts** (1 test, two-sided): contrast = the `speed` column (log of the usual 3-bar time over the burst's);
  SHARP = above the median contrast of overnight bursts in the previous 120 sessions; the mean of y20 for SHARP bursts
  (SHARP minus the rest shown beside it).
- Nine tests, Holm 0.05; sessions as the unit; both halves (before / from 2021) the same sign; size at least 0.03 ADR20 for y0930
  or 0.012 for y20. Odds stated first: any pass about 10%; three earlier overnight readings of this burst were flat.

### Row 421 result (2026-12-09 about 11:06, look 1149; Hydrogen J276 built and ran it; Claude audit: 200 of 200 sampled events re-derived, outcomes and level kind)
3,471 overnight bursts, 2016-10..2025-05-16. In the burst's direction, ADR20:
- Level (yesterday's cash high / low), next 20 bars: BREAK -0.010 (t -0.86, 269); BOUNCE -0.007 (t -0.35, 115).
- Window, to 09:30: 20:00-00:00 +0.088 (46 events, too thin to read); 00:00-03:00 -0.004 (190); 03:00-07:00 -0.002 (1,327);
  07:00-09:00 -0.001 (1,908).
- Relative volume, HIGH minus LOW: 20 bars -0.004 (t -0.52); to 09:30 -0.027 (t -1.78, p 0.076, Holm 0.68): quiet overnights
  slightly better, as in cash hours, not significant.
- The sharpest half: +0.002 at 20 bars (t +0.51) against -0.001 for the mild half.
- **NOT SHOWN on all nine** (lowest Holm p 0.68). Hydrogen worked in a worktree (tj-hydrogen-J276); its script and outputs were
  copied to the main tree and the worktree removed (hr-026).

## Addendum, row 422 (2026-12-09 11:08, written BEFORE this look): STANDOUT bursts only
The user: "8000 bursts sounds like a lot. I don't see 8000 huge bar completions with obvious confirmation on up or down ticks ... I
feel like there are only a few per day ... how are you defining bursts?" Outcome-blind check (2019-2020): the row 415 burst is
typically 2.7 times faster than the usual pace with 61% of the volume on the heavy side: a local quickening, not the standout the
user sees; tightening the 100-bar cuts barely changes it. So the user's own observation has not yet been tested as they see it.
- STANDOUT burst at the close of bar i (same 3-bar window, same columns from `tape_burst.signals`): its `speed` (log of the usual
  3-bar time over this one) is at or above the 99th percentile, AND its tick tilt abs(`share`) is at or above the 95th percentile,
  of ALL bars of the same segment (cash 09:30-16:00, or overnight 18:00-09:30) in the previous 5 sessions (strictly earlier dates;
  hr-003). Direction = the heavy side. One per 30 minutes; entry = the open of the next bar.
- Four tests, two-sided, Holm 0.05, ONE pass 2016-10..2025-05-16: cash hours (10:00-15:30) mean y20 and mean yclose; overnight
  (20:00-09:00) mean y20 and mean y0930. Both halves (before / from 2021) the same sign; size at least 0.012 (y20) or 0.03 ADR20.
- Description: how many a day, how many times faster and how one-sided they are (so the user can say whether this matches the
  chart); initiation against capitulation; the average path 30 bars before to 40 after.
- A pass = a forward paper log only. Odds stated first: about 10%. If the count is under 0.2 or over 3 a session in cash hours the
  job stops before any outcome is read and the rule is discussed with the user instead.

### Row 422 amendment (2026-12-09 11:11, BEFORE any outcome was read: Hydrogen J277 stopped at the count guard, no look logged)
The 1% / 5% cut gave 0.13 standouts a cash session (88% of sessions none; a median 26 times faster, 69% one-sided): rarer than the
"few per day" the user sees. The user then described what they look for: obvious drops in bar time on a one-day chart, away from
the 09:30 open and the 16:00 close, holding two or three bars, with one tick side dropping as the other jumps. Outcome-blind ladder
(2018-06..2021-06, cash 10:00-15:30): speed top 2% / tilt top 10% = 0.23 a session (21x); 3% / 10% = 0.32 (15x); 5% / 10% = 0.63
(7.4x faster, 65% one-sided, 60% of sessions none); 10% / 10% = 2.06 (3.5x). Chosen on the counts alone: **speed top 5%, tilt top
10%** (the 0.95 and 0.90 quantiles): clearly visible (about 7 times faster) and, with the overnight ones, about one to two a day.
Everything else in the row 422 addendum stands (four tests, Holm 0.05, one pass, both halves, hurdles, the 0.2-3 guard). Added as
description: standouts within 2 minutes of 08:30, 10:00 or 14:00 ET (scheduled releases) against all the others.

### Row 422 result (2026-12-09 about 11:18, look 1150 Hydrogen J278; audit look 1151 Claude: own rebuild gives the same 1,727 events, mean and t)
Standout = speed top 5% and tick tilt top 10% of the previous 5 sessions: cash hours 1,727 bursts on 1,008 of 2,149 sessions (0.8 a
session, 53% of sessions none; a median 7.3 times faster, 66% one-sided); overnight 1,104 (0.6 a session; 6.6x, 62%).
- Cash, next 20 bars: -0.002 ADR20 (t -0.97). NOT SHOWN. The average path after the burst is flat for 40 bars again.
- **Cash, held to the close: +0.0265 ADR20, session t +2.58, two-sided p 0.0098, Holm 0.039, both halves positive (+0.024 /
  +0.0275), 51% right. It FAILS the size hurdle fixed beforehand (0.03), so by the rule it is NOT a pass: a LEAN.**
- Overnight: 20 bars +0.001, to 09:30 +0.001 (halves disagree). NOT SHOWN.
- Audit of the lean: (a) the control with the same tick tilt but NOT fast: -0.001 (11,371 events); paired on the same sessions the
  standout beats it by 0.037 (t +2.42): here the speed does matter. (b) It is a fat-tail payoff: the session median is -0.004, 49%
  of sessions are positive, the top 5 days are 44% of the total and without the top 10 days the mean is +0.008; winsorised at 1%
  the session t is still +2.59. (c) It sits in bursts that go WITH the move already under way (+0.034, 1,379) and not in those
  against it (-0.005, 346). (d) By year: 2018 +0.051, 2019 +0.006, 2020 +0.011, 2021 -0.008, 2022 +0.065, 2023 +0.005, 2024
  +0.019, 2025 +0.050. (e) By time: 10:00-11:00 +0.028, 11:00-12:30 +0.037, 12:30-14:00 +0.037, 14:00-15:30 +0.007. (f) Bursts
  at scheduled release times (119): -0.016; the others +0.030.
- Multiple looks: this family has had about 40 tests today; one p of 0.01 among them is roughly what chance alone gives. The Holm
  figure covers only this look's four tests.
- Verdict: NOT SHOWN x3; cash hold-to-close = a LEAN (WATCH bar at most), not an edge. No unspent history is left to confirm it; the
  held-back months (after 2025-05-16) would need the user's go and have about a 25% chance of seeing an effect this size.

## Addendum, row 423 (2026-12-09 12:19, written BEFORE this look): burst, let it settle, then an anchored delta and VWAP give the direction
The user, after looking at four standout examples on their own chart ("you're in the right area ... it looks like you're catching
all the capitulation ... it's kind of the end of this move and possibly the beginning of the next"): "wait for the burst, wait for
things to shake out for five minutes, and then start aggregating a delta ... I'm not even sure if we should wait on time or if
there's a way to tell that the dust has settled mathematically ... By cumulative, I mean rotational delta or rotational VWAP."
One shape, fixed now. Hydrogen J280 builds and runs; Claude audits.
- Burst = the row 422 standout as amended (speed top 5% and tick tilt top 10% of the previous 5 sessions' cash bars), cash hours,
  one per 30 minutes.
- SETTLED = the first bar j after the burst whose `speed` (log of the usual 3-bar time over the last 3 bars' time) is back to zero
  or below, i.e. the pace is back to what it was before the burst. Not settled within 40 bars = skipped (counted).
- ANCHOR at the settle bar: over the next K = 20 bars, AD = the sum of (at-ask minus at-bid volume) and AV = the mean of
  (high + low + close) / 3 (bars are equal volume, so this is the anchored VWAP). D = the sign of AD.
- Entry = the open of the bar after those 20 (not after 15:30); outcome = D x (15:59 close minus entry) / ADR20.
- Three one-sided tests, Holm 0.05, ONE pass 2016-10-03..2025-05-16:
  R1 trade the anchored delta's side; R2 the same only when the 20th bar's close is on that side of AV; R3 the delta against
  price: only events where the sign of AD and the sign of the price move over the 20 bars DISAGREE, trading the delta's side.
- PASS: Holm p < 0.05, both halves (before / from 2021) positive, mean at least 0.03 ADR20. A pass = a forward paper log only.
- Description: the next 40 bars; best move against worst move to the close; price-only arm (direction = the 20-bar price move);
  the same anchor procedure at a no-burst time (the same clock time on the previous session, no standout within 30 minutes);
  D with the burst against D opposite to it; K = 10 and 40; how many bars the settle takes; overnight (hold to 09:30) as
  description only (hr-002: recorded, not tested as a trade here).
- Closest earlier test: row 415 T3 (tick-rule volume over the 20 bars after a mild burst; flat after the price control). New here:
  true at-bid / at-ask volume, the settle wait, the standout bursts, the hold to the close. Odds stated first: a pass about 10-15%.

### Row 423 result (2026-12-09 about 12:25, look 1152; Hydrogen J280 built and ran it; Claude audit: 200 of 200 sampled events re-derived: anchored delta, anchored VWAP, outcome)
1,727 cash standouts; 173 (10%) never settled within 40 bars; 1,494 trades. The settle takes a median 11 bars (7 to 19): about
five to six minutes, so the user's "five minutes" was about right.
- R1 trade the anchored delta's side to the close: -0.009 ADR20, session t +0.08, 49% right. NOT SHOWN.
- R2 with price on that side of the anchored VWAP (1,083): -0.009, t +0.13. NOT SHOWN.
- R3 delta against price (301): +0.006, t +0.33, halves -0.030 / +0.022. NOT SHOWN.
- Description: next 40 bars about zero for all three; median best move 0.209 against median worst move 0.212 (ratio 0.99);
  price-only arm -0.012; 10 bars of delta -0.002, 40 bars +0.005 (t +1.07); the same procedure at a no-burst time -0.007;
  overnight +0.006 (464). When the delta's call was on the burst's side: +0.014 (730); opposite to the burst: -0.030 (764): the
  small lean stays with the burst's own direction (row 422), and the anchored delta does not improve on it.
- Verdict: NOT SHOWN on all three for 2016-10..2025-05-16. A review sheet of 24 random standouts was published for the user to
  mark (start / end / turn / nothing, before and after seeing what followed) so the next shape is built from their labels.

## Row 424: FORWARD PAPER LOG of cash standout bursts (frozen 2026-12-09 ~14:10 ET, before any forward day)

The user (2026-12-09, after marking the 24-burst review sheet): option 2 'for sure' = paper-trade the current leans; their notes
read most standouts as the END of a move, especially bursts that run into a price from earlier ('almost wonder if ... stop sweeps',
B18 'up against a 5 day high, I would short'), and longer bursts (bar rate down for several bars) as easier to read.
- Script `scripts/edge_plan/tape_burst_forward.py` (Sonnet build, Claude audit: parity 126/126 events, entries/exits = research
  yclose on all 126, ADR20 diff 0.0, overnight / prior-day levels = session_levels 0 mismatches). FORWARD_FROM = 2026-12-10;
  refuses any window touching 2025-05-17..2026-06-14. Events = row 422 cash standouts, reused functions (day_bars, signals,
  collect_events, REF_SESS 5). Entry = open of the bar after the flagged bar; exit = close of the 15:59 bar; 1 MNQ, 4 dollars.
- Trade A (row 422 lean): WITH the burst, every cash standout.
- Trade B (the user's read): AGAINST the burst, only AT_LEVEL events: an earlier level L (overnight high/low, prior cash
  high/low, first-hour high/low after 10:30, 5-prior-session high/low; 1-minute bars stamped <= floor(burst) - 1 min) with, for
  an UP burst, max high of the 3 flagged bars >= L - band and the flagged bar's close <= L + band (DOWN mirrored); band =
  0.05 ADR20. History rate: 54 of 126 events (Jan-May 2025).
- Duration tags (the user's 'the longer the bar rate stayed down, the easier'): run of fast bars (dur <= 0.5 x median of bars
  i-102..i-3, one reference at bar i), run_bars, run_secs, entry_run_end = open of the bar after the run (history median 6
  bars, 39 s). DESCRIPTIVE at the reads: A and B split at the forward events' own median run_bars, both entries shown.
- Reads: counts only until 40 / 80 / 160 trade-A events (40 = tracking, no verdict; 80 = interim; 160 = verdict). Verdict at
  160: A and B each PASS if session-clustered one-sided p <= 0.05 after Holm over the two AND net dollars > 0; else NOT SHOWN.
  Each read logs a forward look first.
- Power, stated before any data (per-event sd about 0.34 ADR20 from row 422's history): at 160 events the log detects about
  0.067 ADR20 at 80% (roughly 25-30 points, 50-60 dollars a trade at a ~400-point ADR20); row 422's history lean (0.0265)
  would be caught only about 1 time in 6. B gets fewer events (~43%), so it detects only a larger effect. Plain odds: the log
  can confirm a big effect within about 9-10 months of cash sessions, not a small one.
