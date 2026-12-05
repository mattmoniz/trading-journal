# Cumulative bought-at-ask versus sold-at-bid before a break

Family / claim `cum_before_break_20261204`, register row 293. Runner `scripts/edge_plan/cum_before_break.py`. Drafted 2026-12-04 19:49 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04), after row 292's one-day window showed nothing and the next step offered was a different signal: "No we need to
follow up on it. Look at it cumulatively all the cumulative aggregate bid size vs ask sizes before it breaks. Something".

## 1. What is different from what has been run

- Row 292 read a fixed clock window (the previous day) at the session open. The user's picture is anchored on the BREAK: add up
  everything bought at the ask and sold at the bid over the whole build-up, and look at it just before it goes.
- What has already been seen on these breaks (row 284's wake-up triggers), so nobody is fooled by a re-read:
  - row 289: the side of the net flow over the 60 minutes before the burst matched the break 51.3% (RTH) / 50.9% (Globex); in the
    most one-sided third (a pooled, untested cut) 55.5% (N 400) / 58.2% (N 165);
  - row 291: graded 30-second pushes over the prior hour: "who moved it easily" matched 56.6% / 60.1%, "who got nowhere" 47.1% / 48.0%.
- Not yet looked at: the LONGER cumulative totals (two hours, four hours, the whole trade date so far), one-sidedness judged by a
  rolling rule, the quiet build-ups on their own, and a trade that acts on the cumulative total before anything has broken.
- Because the 60-minute version has been seen and the longer windows contain it, a pass on this history is a lead to confirm on fresh
  data (the sealed year has ticks; the user's go), not a finding on its own.

## 2. Data

- Row 284's minute frame with row 290's per-minute sums of contracts bought at the ask and sold at the bid (`ease_asym.frame`,
  unchanged). **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. NQ primary, ES replication.
- Breaks: `quiet_wakeup.triggers`, unchanged (a 15-minute move in the top 1 percent for the current noise and unusually straight; one
  per 60 minutes), with their direction, origin (QUIET / MID / BUSY by the quiet ratio) and burst size.

## 3. Readings (data up to the read time only; selftest S2)

- Read time for a break = the close of the bar 15 minutes before its trigger bar: before the burst's own 15-minute window began.
- **CD** over a lookback ending there = (contracts bought at the ask - contracts sold at the bid) / (both): the cumulative aggregate, as
  a share of everything traded. Lookbacks: 60, 120 and 240 minutes by the clock (they run across the Globex / RTH boundary; a window
  needs half its minutes), and **the whole trade date so far** (since the 18:00 reopen; at least 60 minutes).
- **ONE-SIDED** = |CD| at or above the 66.7th percentile of the prior 20 sessions' minute-by-minute readings for that lookback in the
  same part (hr-003).
- PX = price change over the same lookback in ADR20 (was price already going that way, or was the flow absorbed).

## 4. Tests (ONE explore look, tests = 6, two-sided, Holm 0.10)

- **H240_RTH, H240_GLX, HSES_RTH, HSES_GLX: does the build-up call the break?** Among breaks whose 240-minute (H240) or
  trade-date-so-far (HSES) reading is ONE-SIDED: how often CD's side equals the break's direction, against 50 percent.
  PASS = Holm p < 0.10 AND |hit - 50%| >= 3 points AND the same side in each era (2016-19, 2020-22, 2023-25) AND ES.
- **RIDE_RTH, RIDE_GLX: a trade before anything has broken.** Any minute where the 240-minute CD is at or above the 99th / at or below
  the 1st percentile of the prior 20 sessions (same part) AND the market is QUIET (row 284's quiet ratio at or below the 33.3rd
  percentile of the prior 20 sessions): ride CD's side at the next bar's open, row 284's ride (+-0.25 ADR20 first passage, 120 minutes,
  1 tick each side + Lucid fee); one event per 120 minutes per (trade date, part). Effect = mean ride.
  LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era AND ES AND $/trade > 0 after costs in the effect's direction.
- p = the larger of the day-block and the month-block bootstrap (10,000).
- Reported (no p): every lookback (60 / 120 / 240 / trade date), for all breaks and for the one-sided third; by origin (out of a QUIET,
  MID or BUSY market); the largest third of bursts against the rest; whether price had already gone the flow's way or the flow had been
  absorbed; up-breaks against down-breaks; the RIDE in a BUSY market (comparison), by side, and by whether price had gone with the flow.
- A picture (descriptive): the average cumulative bought-minus-sold and the average price path over the four hours before a break,
  signed toward the way it broke, for all breaks, quiet-origin breaks, one-sided build-ups and the largest bursts.
- Globex is tested from scratch (hr-039).

**What to expect (stated before looking).** About 1,300 RTH and 550 Globex breaks have readings; if a third are one-sided the H tests
can see a hit rate of about 57 percent in RTH and about 60 percent overnight. The 60-minute hint was 55-58 percent, so this is at the
edge of what the history can show. Knowing the side of a break only pays if you are positioned before it; that is what RIDE tests, and
its cousins so far (rows 286, 289) rode about +0.02 to +0.04, below costs.

## 5. Next-step tree (co-022)

- **H PASS**: one sealed-year confirmation on the user's go (ticks exist), then the cumulative side becomes the direction input of the
  quiet wake-up logger and the big-day forecasts, forward.
- **RIDE LEAD**: live SHADOW logger from the tick feed (cumulative totals are cheap to keep live), tournament slot, forward only.
- **NOT SHOWN**: parked with its MDE. What is left of "something builds before it breaks" is then outside trade flow: resting orders
  (about 100 order-book sessions), positioning, and the user's Market Profile structure (rows 81-83).
- Retire rule (co-025): a second pre-registered null of the same power on the cumulative-side call retires it.

## 6. Selftests (synthetic only, before any real read)

S1 cumulative totals and price change exact against a brute-force recount. S2 no reading at t moves when later bars change. S3 random
flow: one-sided breaks matched 37.5% (N 40), quiet rides -0.312 (N 32), inside 3.5 standard errors; six more seeds pooled: matched 47.2%
(N 218, se 3.4), rides -0.047 (N 193, se 0.058): no built-in bias. S4 planted (four quiet hours of one-sided flow that price does not
follow, then a burst that way): matched 100% (N 110), quiet rides +0.979 (N 47, p 0.0002), average build-up +18 percent of volume. 4/4.

## 7. RESULT (look 856, 2026-12-04 19:52 ET; written 19:59): overnight the build-up calls the side (H PASS x2); in the US session riding an extreme total is a LEAD; the rest not shown

Breaks NQ: RTH 1,325 (433 / 423 with a one-sided 240-minute / trade-date reading), Globex 569 (180 / 161). RIDE events: RTH 317 quiet
(145 busy), Globex 853 quiet (511 busy).

| test | N | result | 90% interval | p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | verdict |
|---|---|---|---|---|---|---|---|---|
| H240 RTH: one-sided 4-hour total vs the break | 433 | matched 53.6% | -0.3, +7.7 pts vs a coin | 0.146 | 0.44 | +10.1 / -1.3 / +1.2 pts | +1.2 pts | not passed |
| HSES RTH: trade date so far | 423 | 47.5% | -6.5, +1.7 pts | 0.33 | 0.66 | +4.7 / -5.8 / -7.1 pts | -0.3 pts | not passed |
| **H240 Globex** | 180 | **61.1%** | +5.1, +17.0 pts | 0.011 | **0.042** | +16.7 / +2.1 / +11.4 pts | +4.5 pts | **PASS** |
| **HSES Globex** | 161 | **62.1%** | +5.6, +18.7 pts | 0.005 | **0.023** | +14.6 / +7.4 / +13.3 pts | +6.8 pts | **PASS** |
| **RIDE RTH**: extreme 4-hour total, quiet market, ride its side | 317 / 261 days | **+0.095** | +0.048, +0.142 | 0.0010 | **0.006** | +0.136 / +0.029 / +0.115 | +0.020 | **LEAD** (+$7.99 / trade; against -$11.99) |
| RIDE Globex | 853 / 604 days | -0.006 | -0.023, +0.011 | 0.62 | 0.66 | -0.006 / -0.007 / -0.004 | +0.015 | not shown (-$2.39; MDE 0.029) |

**Every lookback (matched the break; one-sided third / all breaks).** RTH: 60 min 54.5% (N 459) / 51.5%; 120 min 54.7% (448) / 52.7%;
240 min 53.6% (433) / 51.3%; trade date 47.5% (423) / 48.2%. Globex: 60 min 58.2% (177) / 49.8%; 120 min 56.4% (165) / 52.8%; 240 min
61.1% (180) / 56.2% (N 536); trade date 62.1% (161) / 55.0% (N 533). The longer cumulative totals read better overnight, as the user
expected; in RTH no lookback does.

**Overnight detail (H240, one-sided).** By the flow's side: buying had led -> broke up 54.9% (N 113; 45.5% of all Globex breaks are
up); selling had led -> broke down 71.6% (N 67; 54.5% are down). ES the same way, smaller: 50.8% / 59.8%. By origin: out of a QUIET
market 55.6% (N 90), MID 68.6% (51), BUSY 64.1% (39): the quiet build-ups are not the special ones. Largest third of bursts 58.3% (36)
vs 61.8% (144). By year: 7 of 9 years above 50% (2020 and 2023 below). No single hour carries it (20:00, 02:00-03:00 and 08:00 have the
most breaks).

**RTH detail.** Buying had led -> broke up 37.0% (N 216); selling had led -> broke down 70.0% (N 217); but 66.5% of these RTH breaks
are down whatever the flow, so the build-up adds about 3.5 points: nothing. The trade-date total leans slightly the wrong way.

**The picture** (`scratch/edge_plan/cum_before_break/build_up_before_breaks.png`; averages, signed toward the break; the last minute
is left out because a break is defined from that bar's close, which distorts it). Overnight: bought-minus-sold leans the way of the
break and builds steadily, +0.2% of everything traded three hours out, +0.3% two hours, +0.45% one hour, +0.68% at the start (+1.79%
for one-sided build-ups), and price drifts the same way by about 2.6% of a day's range. US session: the flow lean stays at +0.1%, and
price drifts AGAINST the coming break by 2-3% of a day's range about two hours before: US-session breaks tend to reverse the earlier
drift rather than complete a build-up.

**Audit of RIDE RTH (same look; hr-045).**
- Targets 57, stops 27, neither 233 (three in four trades reach neither barrier in a quiet market). Median +$2.50. Without the 5 best
  days: +0.084, +$3.71 (those days are 55% of the dollars; the ride score does not lean on them).
- By year: none negative (2020, 2022 and part-2025 at 0.00; the other seven +0.09 to +0.18). Long +0.069 (+$9.47, N 175), short +0.127
  (+$6.17, N 142): both sides, so not the market's drift.
- 130 of the 317 fire in the 10 o'clock hour (+0.146, +$19.0); the noon hour is -0.054; afternoons +0.05 to +0.07.
- Only 9% follow a wake-up trigger: these are not the quiet wake-up events. In 284 of 317 price had already moved the flow's way
  (median 0.27 ADR20 over the four hours), so the test does not separate "extreme flow" from "the move is already under way".
- The same extreme in a BUSY market: +0.048 (N 145, -$2.36). Overnight the busy arm is +0.076 (N 511, -$0.12) while the quiet arm is
  zero: the quiet condition helps in RTH and not overnight; no test was pre-set on that.

**Robustness (look 857, descriptive, `scripts/edge_plan/cum_before_break_sens.py`; neighbouring settings, not a test and not a
selection).** RTH ride of an extreme cumulative total at lookbacks 60 / 120 / 240 minutes x 98th / 99th / 99.5th percentile x market
state. NQ: positive in 33 of 36 cells (+0.04 to +0.10; the three negatives are busy-market cells with N <= 183), e.g. 60 min / 99th /
any state N 1,086 +0.072 (+$3.34); 120 min / 98th / any state N 1,159 +0.067 (+$4.40); before noon +0.07 to +0.17, after noon +0.01 to
+0.07. ES: positive in 30 of 36 (+0.02 to +0.09; three zero, three negative, all busy-market), e.g. 120 min / 99th / quiet N 392
+0.089; the frozen cell (240 / 99th / quiet, +0.020) is ES's weakest quiet cell. So the frozen result is not a one-cell accident, and
ES shows the same thing at about half the size.

**Reading.**
1. Overnight, the cumulative bought-versus-sold total does lean the way it breaks, more so over four hours or the whole session so far
   than over one, and most clearly when selling has led. It passed the frozen bar on two lookbacks, in every era, with ES agreeing at
   a smaller size. Caveats as stated in section 1: the 60-minute version had been seen (58%), N is 160-180, and the true rate may be
   nearer ES's 55-57% than NQ's 61-62%.
2. Overnight that knowledge does not become a trade by itself: riding an extreme total without knowing a break is coming earns nothing.
3. In the US session the build-up does not call the break, but an extreme cumulative total tends to keep going for the next two
   hours, mostly in the morning: a LEAD by the frozen rule, robust to nearby settings, present on ES at half size. Per trade it is
   small (+$4 to +$8 on one MNQ, about 36 trades a year at the frozen setting, more at looser ones) and half its dollars come from a
   handful of days.

Status: H240 / HSES Globex PASS and RIDE RTH LEAD, all on explore data only. Per section 5 the next steps need the user's go: one
sealed-year look for this family (about 20 one-sided overnight breaks and 36 RTH rides a year: it can contradict, it can hardly
confirm) and a live SHADOW log of both readings from the tick feed, judged forward. H RTH, HSES RTH and RIDE Globex: parked.


## 8. Amendment A1 (2026-12-04 20:26 ET; FROZEN at the commit that adds this section, before the re-read): the read time moves from 15 to 30 minutes before the trigger bar

- **What was wrong.** A break (row 284's trigger) is the FIRST bar whose 15-minute move is extreme. If the minutes just before that
  15-minute window had gone the same way as the burst, the rule would have fired earlier. So, by construction, the minutes just before
  the window lean AGAINST the burst. Section 3 read the build-up at the start of that window (t-15), so every reading contained those
  minutes and was pulled toward the wrong side. This is a property of the measurement, not of the market.
- **How it was found.** On synthetic data with no signal in it, while building row 294's selftest: there the side of a four-hour
  reading and the direction of the next burst must be unrelated, and they were not. 24 no-signal seeds of trade-level noise
  (`ratio_stack.rsynth`): this file's one-sided total "matched" 45.6% of breaks (N 1,308) read at t-15, 50.9% (N 1,300) read at t-30,
  50.2% (N 1,206) at t-45. On this file's own generator (`csynth`, GARCH noise with flow only loosely tied to price, 24 seeds): 48.8% of
  one-sided / 48.1% of all breaks (N 813 / 2,421) at t-15, 50.1% / 50.3% at t-30. Section 6's S3 had shown 47.2% on six seeds and was
  read as noise. No market outcome was read to find or to size this.
- **Why 30 minutes fixes it.** The selection only involves 15-minute windows that overlap the burst's own window, that is returns after
  t-30. A reading that ends at the close of the bar 30 minutes before the trigger bar contains none of them.
- **Direction of the error: against the hypothesis.** Section 7's hit rates were judged against 50% when their no-signal level was
  below 50%. The overnight PASSes were understated; a US-session call may have been hidden; the sentence "US-session breaks tend to
  reverse the earlier drift" is at least partly this artifact. Shorter lookbacks suffer more (15 of 60 minutes against 15 of 240).
- **The amendment.** The four H tests are re-run with the read time at t-30 and NOTHING else changed: the same breaks, readings,
  one-sided rule, statistic and bootstrap (`h_stat`, unchanged), the same PASS rule, Holm over the same six p-values (the four new ones
  and the two RIDE p-values of look 856; the RIDE has no before-the-break reading and is not re-read). ONE look (tests 4),
  `scripts/edge_plan/cum_before_break_amend.py`. The outcomes have been seen at t-15, so this is the correction of a known error and
  not a fresh test. The sealed-year confirmation (the user's go) is unaffected and will use the corrected read time.
- Reported with it (no p): buying-led and selling-led build-ups separately, next to the share of up-breaks among all breaks; the
  association (share of up-breaks after buying-led minus after selling-led build-ups); every lookback.
- **Also carrying this bias, not re-read here:** row 289's 60-minute flow lean before a burst (51%) and row 291's scorecard before a
  burst (52-54%; halves 57-60% and 47-48%). The 60-minute total in this amendment's every-lookback table is the clean version of row
  289's lean.

## 9. Amendment A1 RESULT (look 858, 2026-12-04 20:31 ET; written 20:40): at the corrected read time no H test passes; the two overnight PASSes of section 7 are WITHDRAWN and become a lead

| test | N | matched, read 30 min before | 90% interval vs a coin | p | Holm (same six) | eras 2016-19 / 2020-22 / 2023-25 | ES | was, read 15 min before | verdict |
|---|---|---|---|---|---|---|---|---|---|
| H240 RTH | 433 | 52.7% | -1.4, +6.7 pts | 0.31 | 0.62 | +10.0 / -5.3 / +3.1 pts | +2.4 pts | 53.6% | not passed |
| HSES RTH | 440 | 46.1% | -7.9, +0.2 pts | 0.13 | 0.52 | +3.2 / -9.4 / -5.6 pts | -2.4 pts | 47.5% | not passed |
| H240 Globex | 203 | 56.2% | +0.5, +11.9 pts | 0.13 | 0.52 | +10.8 / -4.9 / +8.2 pts | +8.5 pts | 61.1% (N 180) | **not passed (was PASS)** |
| HSES Globex | 174 | 58.0% | +1.7, +14.2 pts | 0.043 | 0.21 | +10.5 / +2.9 / +9.6 pts | +4.4 pts | 62.1% (N 161) | **not passed (was PASS)** |

RIDE RTH keeps Holm 0.006 and stays a LEAD (it has no before-the-break reading); RIDE Globex unchanged.

**Overnight by the flow's side (H240).** Buying had led -> broke up 53.4% (N 133; 45.5% of all overnight breaks are up); selling had
led -> broke down 61.4% (N 70; 54.5% are down). ES: 52.9% (N 119) / 66.3% (N 86). Share of up-breaks after buying-led minus after
selling-led build-ups (0 if unrelated, whatever the mix of up- and down-breaks): NQ +0.148 [90% +0.030, +0.261], ES +0.192
[+0.080, +0.307]; trade date so far NQ +0.183 [+0.053, +0.308], ES +0.099.

**Every lookback at the corrected read time** (one-sided third; matched / association; unadjusted, not tests):

| lookback | RTH NQ | RTH ES | Globex NQ | Globex ES |
|---|---|---|---|---|
| 60 min | 57.7% / +0.106 [+0.033, +0.178] (was 54.5%) | 58.1% / +0.135 | 54.2% / +0.106 (was 58.2%) | 57.9% / +0.161 |
| 120 min | 58.2% / +0.132 [+0.059, +0.204] (was 54.7%) | 54.2% / +0.085 | 56.2% / +0.177 | 64.3% / +0.302 |
| 240 min | 52.7% / +0.054 | 52.4% / +0.061 | 56.2% / +0.148 | 58.5% / +0.192 |
| trade date so far | 46.1% / -0.034 | 47.6% / +0.014 | 58.0% / +0.183 | 54.4% / +0.099 |

RTH 60 min: every era positive in NQ (+0.138 / +0.110 / +0.082) and ES (+0.203 / +0.149 / +0.018). Overnight one-sided 240-minute
total by year: 7 of 10 years at or above 50% (2020 32%, 2023 41%).

**Reading.**
1. The correction did not raise the overnight figures, as the no-signal runs alone would suggest; it lowered NQ's (61.1% -> 56.2%,
   62.1% -> 58.0%) and raised ES's (54.5% -> 58.5% over 240 minutes). The two markets now agree at about 56-58%. NQ's earlier figure
   was on the high side: partly which breaks counted as one-sided at that read time (N 180 against 203), partly the 15 minutes just
   before the burst's window, where the flow already leans with the coming burst. Section 7's own caveat ("the true rate may be nearer
   ES's 55-57%") was the right one.
2. Under the frozen rule no H test passes at the corrected read time. **The two overnight PASSes of section 7 are withdrawn.** What
   is left is a LEAD: the one-sided total is on the break's side in NQ and ES, in 5 of 6 era cells, by about 6-8 points.
3. US session: the flaw hit the short lookbacks hardest. Read correctly, the one- and two-hour totals match the break about 58% of
   the time in NQ (they read 54.5% / 54.7% before), 58% / 54% in ES, positive in every era. They were reported, not tested: a lead.
   The four-hour and trade-date totals still say nothing in the US session (the trade-date total leans the other way). So section
   7's "in RTH no lookback does" is corrected to: the short lookbacks lean the right way, the long ones do not.
4. The sealed-year look for this family (the user's go) will use the corrected read time.
