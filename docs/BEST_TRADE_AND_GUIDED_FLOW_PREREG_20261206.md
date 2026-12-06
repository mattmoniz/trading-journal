# Best trade wins, and the proven trades as a guide for the pull and the tell (prereg, register rows 337 and 338)

Registered 2026-12-06 after 07:21 ET, before any result of either test is read.

The user, 2026-12-06 about 07:12: "What about guiding the liquidity pull or only firing the tell when its going to be
successful ... Check whatever you want ... Change the rules if you need to, if it works ... I want preference for best
trades, so if one trade is destined to make more money by the nature of it, I want that trade to succeed in making us
the most money ... Keep testing which ever setups you think have something".

Both tests: NQ only, minute bars, 2016-11-18 to 2025-05-16 (the explore window; the held-back year 2025-05-17 to
2026-06-14 and 2010-2016 are not loaded: `opening_half_hour_vault.frame('NQ', 'calib')` refuses them). Dollars are one
MNQ at ADR20 910.4 (a move as a share of the day's own ADR20, times 910.4, times 2 dollars a point), with 1.0 point a
round trip. Every pooled figure is printed beside its 2023-2025 figure (edges fade). Statistics from
`scripts/quant/validate.py` with the session as the unit.

## 1. Row 337: when two roster trades disagree, which one should hold the position (family `roster_priority_20261206`)

**Question.** Sim1 holds one direction at a time: an open trade blocks an opposite entry from another roster trade
(first in wins). The user wants the better trade to win. Does history say that switching to the later trade beats
keeping the earlier one, for any pair of roster trades?

**Trades (saved books, nothing re-fitted).** Strong open (SO): the 926 fifth-of-sessions events of
`scratch/edge_plan/opening_half_hour_vault/calib_NQ_IN_BEFORE.parquet` (in at 09:59, +-0.25 ADR20, 120 minutes). Break
and run (BR_ON, BR_IB): the 4,063 trades of `scratch/edge_plan/older_years_checks/calib_trades_NQ.parquet` (the book
Sim1 trades). Grind-up (GU, a trial that has not passed a test): the day's first on-time signal of
`scratch/grind_up/events_10y.parquet` (long, quiet tape, second or later higher low, 10:00-15:00; out 15:55; stop 4 U).
Exit times are rebuilt on the bars and checked against each book's saved result (parity is printed; a book under 99%
parity is not judged).

**A collision.** At the entry time of a trade (the challenger), one or more roster trades of the opposite direction
are open (the incumbents). Same-minute entries are counted and left out.

**Two policies.** KEEP (today's rule): the challenger is skipped. SWITCH: the incumbents are closed at the challenger's
entry price and the challenger is taken. Per collision, SWITCH minus KEEP = sum over incumbents of (their marked result
at that price minus their final result) + the challenger's result minus one round trip. First order only: later
collisions the same day are scored as if the earlier ones had not changed anything.

**Bar (frozen).** A pair (incumbent set -> challenger) switches only if it has at least 30 collision sessions, the mean
of SWITCH minus KEEP is above zero with a one-sided bootstrap p under 0.10 after Holm across all pairs with 30 or more
sessions, and the 2023-2025 mean is above zero too. Otherwise first in stays for that pair.

**Power and odds, said before the look.** A collision changes about two trades' worth of result, so one collision's
spread is about 300 to 400 dollars. With 50 collisions the test sees a true gap of about 125 dollars a collision four
times in five; a gap of 20 or 30 dollars will read as not shown. My estimate that any pair passes: about 1 in 6.

**Next step.** A pair passes: design note for a rank table in `server/services/setupEligibility.js` and an early close
through `sweepExits()` (cv-078), order-path harness (cv-115), hr-031 and hr-073, the user's go for the restart. No pair
passes: first in stays; the table of each trade's dollars a trade and the collision counts go to the user as the answer
to "which trade is better by nature"; the weekly review keeps counting blocked entries.

**Limits.** NQ only; the grind-up's re-entry after a stop-out is ignored; half days are not removed; the Globex VWAP
fade short is not in the test (it trades outside cash hours).

## 2. Row 338: the strong open and break and run as the guide for the pull and the tell (family `guided_orderflow_20261206`)

**Question.** The pull and the tell fire when the tape is busy, and about sixty tests found no way to pick their side.
None of them used the two trades that held on history as the guide (the compile of 2026-12-06 found no such row). While
a strong open or a break and run trade is open, does a fire in that trade's direction make money?

**Not new, said plainly.** Row 67 (pull after 10:30 with the day's structure side: +0.70 point, p 0.29) and row 143
(pull with the trend: worse in cash hours) are neighbours. New here: the guide is a trade that is OPEN (so its side is a
rule that held on a period it was not chosen on), the tell is included, and the first half hour is included.

**Fires.** `orderflow_universe.load_orderflow_candidates('2017-01-01', '2025-05-16')` (row 248's rebuilt fires, live
code, outcome-blind): PULL = `VACUUM_EXP`, TELL = `AMT_TELL_V1`; `VACUUM_EXP_TURN` is described only. Entry = the open
of the first minute bar that starts at or after the fire (cv-118), 09:31 to 15:29.

**Guide.** At that entry time: the side of an open strong open trade (SO guide), and the side of an open break and run
trade (BR guide; the earliest entered if two are open). WITH = the fire's own side equals the guide's; AGAINST = not.

**Outcome.** The move over the next 30 minutes in the guide's direction, net of one round trip. Described: 10 and 60
minutes; the same from 20 random minutes inside the same open trade (fixed seed) as the placebo; WITH minus AGAINST.

**Tests (4, Holm 0.10).** WITH fires earn more than zero: PULL x SO, PULL x BR, TELL x SO, TELL x BR (one-sided
bootstrap p on session sums).

**Bar (frozen).** A cell passes only if its Holm p is under 0.10, its 2023-2025 mean is above zero, and it beats its own
random-minute placebo (mean excess above zero). A cell that makes money but does not beat the placebo is the guide's own
edge entered a second time: that is a size question, not a pull or tell edge, and is reported as such.

**Power and odds, said before the look.** About 2,500 to 4,000 pull fires and 500 to 900 tell fires fall inside an open
guide trade. A 30-minute move spreads about 150 dollars, so the pull cells see about 8 to 12 dollars a fire four times
in five and the tell cells about 20. The guide's own drift is about 40 dollars over two hours, so a fire that adds
nothing would read about +5 before the 2-dollar cost. My estimate that a cell passes the whole bar: about 1 in 10.

**Next step.** A cell passes: the exact trade (the fire's own stop and exit, tick fills, `attach_real_outcomes`) on the
same fires as a wiring check, a SHADOW tag on live fires, and the user is asked for the one held-back-year look. No cell
passes: parked with what could not be shown; no more guide slices on these fires (the pull's note of 2026-11-24 asks for
a higher bar on every new gate). Either way the fires stay SHADOW on Sim1.

**Limits.** A 30-minute hold is not the fire's own trade (its own stop and exit are tighter); the screen asks whether
the guide gives the fire a side at all. NQ only.

## 3. Row 339: a pull fire while an open break and run trade is under water (family `brk_underwater_flush_20261206`)

Registered 2026-12-06 after 07:27 ET, after look 977 and its audit were read, before this test is run.

**Where it comes from (a lead from an audit split, said plainly).** The audit of look 977 split the fires by whether the
open break trade was losing at that minute: pull fires of either side then showed about +24 to +26 dollars over 30
minutes in the trade's direction, against +2.63 for all under-water minutes of open break trades. A split found after
the fact shrinks; this test asks whether it survives a fair comparison. It is the SAME data as the lead, so a pass here
is not a confirmation.

**Rule R1 (one entry a trade).** While a break and run trade is open and under water (the entry bar's open is on the
losing side of the trade's entry), at the first pull fire of either side: one MNQ in the trade's direction at the open
of the first minute bar starting at or after the fire, out 30 minutes later. Described: out with the trade's own exit.

**Control C1 (does the pull matter).** Under-water minutes of open break trades with no pull entry within 2 minutes,
in the same clock bucket (09:31-10:00, 10:00-11:00, 11:00-13:00, 13:00-15:29) and the same third of depth (the thirds of
the R1 entries' depth as a share of ADR20). R1 minus the matched control mean, sessions as the unit.

**Rule R2 (bars only, so other markets and periods can test it).** The first under-water minute of a trade whose
range over the previous 5 minutes (share of ADR20) is at or above the 90th percentile of that reading among the
under-water minutes of open break trades in the prior 60 sessions that had any (rolling, causal; hr-003).

**Tests (3, Holm 0.10).** R1 above zero; R1 above C1; R2 above zero (one-sided bootstrap p on session sums, net of one
round trip, dollars on one MNQ at ADR20 910.4). **Bar:** the lead stands only if R1 passes BOTH of its tests and its
2023-2025 mean is above zero. R2 is judged by itself the same way.

**Power and odds, said before the look.** Roughly 700 to 1,000 R1 entries; a 30-minute move spreads about 170 dollars,
so the test sees about 15 dollars an entry four times in five. My estimate that R1 passes both tests: about 1 in 3.

**Next step.** R1 passes: independent data decides, in this order: R2 on ES 2016-2025 if R2 also passed (bars only, no
new permission); a SHADOW tag on live pull fires inside open break trades (forward); the held-back year only with the
user's go. Nothing is ordered on Sim1 from this row. R1 fails: parked with what could not be shown; the plain reading of
row 338 stands (the fire adds nothing to the guide's own drift).

## 4. Results (2026-12-06, runs between 07:25 and 07:35 ET; nothing after 2025-05-16 and none of 2010-2016 was loaded)

All dollars: one MNQ at ADR20 910.4, net of 1.0 point a round trip, NQ.

### 4.1 Row 337 (look 976): NO PAIR SWITCHES; FIRST IN STAYS

Parity with each saved book 100% (strong open, break and run, grind-up). Window 2016-11-18 to 2025-05-16.

| Trade by itself | Trades (a year) | $ a trade | 2023-25 | $ a year | 2023-25 |
|---|---|---|---|---|---|
| Strong open | 926 (109) | +48.30 | +55.16 | +5,268 | +6,003 |
| Break and run, overnight range | 2,003 (236) | +27.20 | +26.92 | +6,417 | +6,438 |
| Break and run, first-hour range | 2,004 (236) | +22.12 | +6.31 | +5,220 | +1,498 |
| Grind-up as Sim1 takes it (trial; first signal of the day) | 1,084 (128) | +29.39 | +75.22 | +3,752 | +9,550 |

Collisions (a trade's entry while an opposite roster trade is open): 251 on 220 sessions, about 26 sessions a year. No
same-minute opposite entries.

| Incumbent -> challenger | Sessions | Switch minus keep | 2023-25 (n) | Switch better | 90% | Verdict |
|---|---|---|---|---|---|---|
| Grind-up long -> first-hour break (short) | 68 | -189.31 | -193.22 (21) | 25% | [-337, -36] | keep (p 0.99) |
| Strong open -> first-hour break | 37 | -42.99 | -44.62 (6) | 24% | [-102, +19] | keep (p 0.86) |
| Overnight break -> grind-up | 28 | +80.39 | +622.98 (8) | 68% | | too few |
| Overnight break -> first-hour break | 26 | -12.53 | +132.87 (9) | 42% | | too few |
| First-hour break -> grind-up | 21 | -31.90 | -83.69 (5) | 43% | | too few |
| Strong open -> grind-up | 19 | +154.86 | +1,041.78 (5) | 63% | | too few |
| Grind-up -> overnight break | 17 | +89.74 | +178.04 (7) | 47% | | too few |
| Strong open -> overnight break | 10 | +79.12 | +197.77 (4) | 70% | | too few |
| the six remaining mixes | 2 to 6 each | | | | | too few |

Plain reading: in the one collision that happens often (a first-hour break short while a grind-up long is open), the
blocked short lost money (-65.26 a trade on those sessions), so the block is doing the right thing. Nothing says a later
trade should push an earlier one out. First in stays; the weekly review keeps counting blocked entries. What could not be
shown: any pair with under 30 collision sessions (eight years give too few).

### 4.2 Row 338 (look 977): NOT SHOWN; THE FIRE'S OWN SIDE ADDS NOTHING, EVEN WITH A PROVEN GUIDE

28,531 fires with a cash-hours entry bar; inside an open guide trade: pull x break and run 9,042, pull x strong open
2,045, tell x break and run 2,323, tell x strong open 987. The 30-minute move in the GUIDE's direction:

| Cell | Fires | $ a fire | 2023-25 (n) | p (Holm) | 90% |
|---|---|---|---|---|---|
| Pull WITH an open break trade | 3,644 | +8.90 | +20.18 (1,255) | 0.036 (0.146) | [+0.9, +17.0] |
| Pull WITH an open strong open | 942 | +5.08 | +4.09 (319) | 0.292 (0.585) | [-11.2, +21.4] |
| Tell WITH an open break trade | 585 | +1.17 | -18.38 (171) | 0.460 (0.585) | [-19.1, +20.7] |
| Tell WITH an open strong open | 438 | +18.53 | +68.28 (141) | 0.168 (0.505) | [-10.2, +48.8] |
| (described) Pull AGAINST an open break trade | 5,396 | +11.32 | +8.40 (1,863) | | [+4.7, +17.9] |
| (described) Pull AGAINST an open strong open | 1,103 | +5.71 | +12.06 (357) | | |
| (described) Tell AGAINST an open break trade | 1,738 | +2.64 | +7.64 (647) | | |
| (described) Tell AGAINST an open strong open | 549 | -6.21 | -10.64 (191) | | |

No cell passes. A fire against the guide earns as much in the guide's direction as a fire with it, so the fire's side
carries nothing. With no guide open the fire's own side loses its costs: pull -3.09 (right 49.1% of the time, 11,948
fires), tell -6.08 (49.1%, 3,051).

**A fault in my own design, found in the audit.** The registered placebo drew random minutes from each fire's own trade.
Trades that host a fire against them are already losing, so that placebo was skewed (-6.11 for against-fires, +12.00 for
with-fires) and cannot judge anything. Clean baseline, same outcome and window: every eligible minute inside every open
guide trade earns +7.07 in the break trade's direction (2023-25 +5.51; 347,866 minutes) and +9.71 in the strong open's
(2023-25 +13.05). So a fire inside an open break trade (+8.90 / +11.32) is about the guide's own drift.

The same audit split the fires by whether the open trade was losing at that minute: pull fires inside an under-water
break trade showed +23.96 (with) and +25.73 (against) against +2.63 for all under-water minutes. That split was made
after the fact; it became row 339.

### 4.3 Row 339 (look 978): R1 STANDS ON ITS REGISTERED BAR (A LEAD ON THE SAME DATA, NOT A CONFIRMATION); THE BARS-ONLY TWIN NOT SHOWN

3,953 break trades, 22,104 pull entry bars, 347,895 open-trade minutes of which 65,138 under water.

| Test | Entries (sessions) | $ an entry | 2023-25 (n) | Halves | Win | p (Holm) | 90% |
|---|---|---|---|---|---|---|---|
| R1: first pull fire while under water, 30 minutes with the trade | 1,526 (1,221) | +20.77 | +21.84 (497) | +19.48 / +22.07 | 51.8% | 0.0085 (0.0255) | [+7.4, +34.3] |
| R1 minus matched under-water minutes without a pull | 1,526 | +20.72 | +21.93 | +19.32 / +22.12 | | 0.0090 (0.0255) | [+7.3, +34.1] |
| R2: bars-only twin (top-tenth 5-minute range) | 1,611 (1,203) | +6.17 | -10.63 (483) | +18.96 / -6.57 | 51.3% | 0.277 (0.277) | [-9.9, +23.3] |
| (described) R1 held to the break trade's own exit | 1,526 | +46.84 | +32.99 | +50.59 / +43.09 | 24.4% | 0.0005 | [+27.6, +65.8] |
| (described) R2 to the exit | 1,611 | +21.83 | -3.26 | +38.26 / +5.45 | 20.1% | 0.0545 | |
| (described) the first under-water minute of a trade, 30 minutes | 3,516 | -4.17 | -5.10 | | 48.4% | 0.78 | |
| (described) the same, to the exit | 3,516 | +16.67 | +5.98 | +23.27 / +10.08 | 23.4% | 0.0145 | |

Matched control: 54,709 minutes, +0.05 an entry at R1's mix (smallest cell 1,201 minutes). 301 of R2's entries fall
within 2 minutes of the same trade's R1 entry.

**Stress checks (same look, same entries, nothing new chosen).** Entry 1 / 2 / 5 minutes later: 30 minutes +19.04 /
+18.33 / +14.07, to the exit +50.91 / +51.82 / +54.19. Three more points of slippage: +14.77 and +40.84. By year, 30
minutes / to the exit: 2017 (n 32) +28 / -25; 2018 +43 / +105; 2019 +16 / +19; 2020 +6 / +49; 2021 +20 / +46; 2022
+17 / +60; 2023 -4 / -18; 2024 +42 / +78; 2025 (n 77) +34 / +49. Positive for both ranges (first-hour +31 / +46,
overnight +11 / +47), both sides (long +18 / +55, short +24 / +37), every clock bucket and every depth third.
Concentration: the best 5 sessions are 29% of the 30-minute total and 22% of the to-exit total; without the best 1% of
entries +8.97 and +26.83; the median entry is +14.12 (30 minutes) and -105.25 (to the exit: one entry in four wins, the
winners are large). The break trade itself earned -44.34 on the trades that got an R1 entry and +68.45 on the rest; the
R1 entry sits a median 74 dollars better than the trade's own entry, a median 11 minutes after it.

**What this is and is not.** It is a lead that met a bar written before the run: a second entry into the proven break
trade, at a better price, when the pull fires while the trade is losing. It is NOT confirmed: the lead came from an
audit split of the same fires, so the p-values overstate it (taking it as the best of about 8 cells, 0.0085 is about
0.07); 2023 was negative; a quarter of the money came from 5 sessions; the bars-only twin failed, so only the pull
detector shows it and ES cannot check it.

**Next step (the user's calls are marked).** (1) A forward paper log of R1 on live pull fires and live break trades
(about 180 entries a year: a verdict by itself takes about two years). (2) USER: one look at the held-back year plus
2026-06-15..11-30 (about 285 entries; the pull fires of the held-back year must be rebuilt first, outcome-blind). If
the effect is the size measured here the look confirms it about 55 times in 100; my estimate that it passes: about 1 in
4. (3) USER: a Sim1 trial seat (one more MNQ with an open break trade at the first under-water pull fire, out with the
break trade), results hidden, like the grind-up. Failure autopsy if it does not hold: the audit split (selection), the
5-session concentration, and 2023.

## 5. Row 339 forward: the read rule, frozen 2026-12-06 after 07:36 ET, before any forward session

The paper log script is not built yet. It will be built from stored rows (the live detector's pull fires and the break
trades' paper book are both kept), so the start date below holds whenever it is built. Until it exists nothing reads
these outcomes.

- **Sessions:** from 2026-12-07, NQ. **Pull fires:** the live detector's stored rows (`VACUUM_EXP_LONG` / `_SHORT` in
  `active_setups`, real origins, by `fired_at`; a row inserted late is left out, hr-013). **Break trades:** the paper book
  of `scripts/edge_plan/break_run_forward.py` (the judged record of row 328). **Rule:** R1 exactly as section 3.
- **Measure:** one MNQ with the trade from the open of the R1 entry bar to the break trade's own exit, net of 1.0 point
  (primary: it is what a Sim1 seat would hold); the 30-minute version beside it.
- **One read** at 240 entries or 2028-06-30, whichever comes first. A harm check at 60 entries, for the user only (a mean
  under -40 dollars an entry is flagged). Counts only until the read.
- **PASS:** the mean is above zero with a one-sided session-block p under 0.05 and both halves are above zero.
- **Power, said now:** at the size measured in section 4.3 (+46.84 an entry, spread 440) the read passes about 1 time in
  2; a true zero passes 1 time in 20. About 180 entries a year, so the read comes in about 16 months.
- **Next step:** PASS -> the seat rule of the roster design (section 5 there) applies. NOT PASSED -> off any trial seat,
  parked with the autopsy of section 4.3.

## 6. Row 339: the ONE look at the held-back year plus 2026-06-15..11-30 (frozen 2026-12-06 after 07:45 ET, before the check and before the spend)

**The user's go** (question dialog, about 07:40): chose "Both: Sim1 trial + one look (Recommended)", whose text was "I
build it today as a hidden-results trial on Sim1 (one extra MNQ per break trade, out with that trade, one restart while
flat), AND spend one look at the held-back year plus June to November 2026 (about 285 trades it has never seen). My
honest odds the look confirms it: about 1 in 4. If it fails, the trial comes off."

- **Rule:** R1 exactly as section 3 and look 978. Nothing is re-fitted. NQ.
- **Data:** sessions 2025-05-17 to 2026-11-30. Pull fires are rebuilt outcome-blind by the live detector's own batch
  script (`scripts/vacuum_sim/history_10y_fires.py`) on the 500-contract bars: the 10-year cache outside the held-back
  year, and inside it the bars built on 2026-11-03 under an earlier approved look
  (`scratch/volbars500_holdout_20261103`). Reading those bars is part of this spend, so the spend is logged first. Minute
  bars only through `opening_half_hour_sealed.load(..., held=True)`. Break trades by row 325's own functions.
- **Primary:** one MNQ with the trade from the open of the R1 entry bar to the break trade's own exit, net of 1.0 point,
  dollars at ADR20 910.4. **PASS** only if its mean is above zero with a one-sided session-block p under 0.05 AND the
  30-minute mean is above zero. The two parts (the held-back year, the months after) are printed, not judged.
- **Power and odds, said before the look:** about 285 entries with a spread near 440 dollars, so the look sees about 65
  dollars an entry four times in five; at the size measured in section 4.3 (+46.84) it passes about 55 times in 100. My
  estimate that it passes: about 1 in 4.
- **What follows:** PASS -> the Sim1 trial seat is built and goes on at one flat restart (the go above); it stays a trial
  and the forward read of section 5 decides. NOT PASSED -> no Sim1 seat; the forward paper log only; parked with the
  autopsy of section 4.3. One look: no second read and no variant on this window.
- **Limits:** the held-back year's bars come from another builder than the 10-year cache (the check compares the two on
  the dates both hold outside the held-back year); held-back sessions have no manifest, so all count as live-comparable;
  the break trade's own results on the held-back year are neither printed nor stored (its family has not spent that
  year): only R1's entries are.
- **cv-111:** the `check` stage runs the spend's own code path on explore rows (2024-09-03 to 2025-05-16) as a separate
  command and must reproduce the saved fires, the saved break book and look 978's R1 rows exactly before the spend.
- **Amendment before the spend (2026-12-06, after 07:46 ET; no held-back bar or result read).** The dry check's first run
  compared the two bar builds file by file on the 89 dates both hold outside the held-back year: 70 identical; 4 of the
  other 19 are roll-week sessions (another contract; the cache already flags them as not live-comparable), 15 differ
  slightly from some point in the session on (another tick source). Two rules follow, set now: (a) the held-back year's
  roll-week sessions (Monday to Wednesday after the second Friday of March, June, September and December: 12 dates) are
  left out, as the cache leaves out its own; (b) the check now compares the pull FIRES of the two builds on the shared
  dates and refuses the spend unless at least 85% of the cache's fires have a twin (same track and side, within 60
  seconds) and the two counts are within 10%. A difference of this kind adds noise to the look, not a direction.
- **Amendment 2 before the spend (2026-12-06, after 07:47 ET; no held-back bar or result read).** The dry check matched
  look 978 on every entry minute, side and 30-minute result, but 4 of 137 to-exit results differed: when two break trades
  of the same side are open and under water at the same fire, look 978 let row order pick which trade's exit the entry
  follows. Written out now: the entry belongs to the trade entered FIRST. The check prints look 978's whole-window figures
  under this rule beside the originals.

## 7. Row 339, the one look (sealed look 980 + post-sealed look 981, run 2026-12-06 at 07:50 ET): NOT PASSED; THE LEAD DID NOT HOLD; NO SIM1 SEAT

Dry check first, as its own command (look 979, explore rows 2024-09-03 to 2025-05-16): rebuilt pull fires 2,882 = the
saved 2,882; entry bars 2,073 = the registered loader's; break trades 331 = the saved book; R1's 137 entries the same
minutes, sides and 30-minute results as look 978 (1 follows another trade under the written tie rule). The two bar
builds on the 89 shared dates: 1,040 against 1,008 pull fires, 94.8% of the cache's fires have a twin within 60 seconds.
Look 978's whole window under the written tie rule: to the exit +46.68 (was +46.84), 30 minutes +20.77 (unchanged).

The look: 444 bar files, 6,000 pull fires on 374 sessions, 708 break trades, 309 R1 entries on 229 sessions
(2025-05-17 to 2026-11-30). One MNQ at ADR20 910.4, net:

| | Entries | $ an entry | Win | p | 90% |
|---|---|---|---|---|---|
| Primary: held to the break trade's own exit | 309 | -23.11 | 20.1% | 0.86 | [-58.2, +14.3] |
| 30 minutes | 309 | -6.59 | 47.6% | 0.67 | [-36.3, +23.1] |
| The held-back year only (described) | 203 | to the exit -0.91; 30 minutes -25.00 | | | |
| The months after it (described) | 106 | to the exit -65.63; 30 minutes +28.67 | | | |

**Verdict by the frozen bar: NOT PASSED.** The figure measured on 2017-2025 (+46.68) lies outside the look's 90% range,
so this is a failure to repeat, not a look too small to see it. The two parts disagree with each other and with the
history in every pairing, which is what noise looks like.

**What could not be shown:** that a pull fire while an open break trade is under water marks a better second entry.
**Autopsy:** the lead came from splitting one data set after the fact (flagged in section 4.3: about 0.07 as the best
of 8 cells), and its bars-only twin had already failed on the same data. The stress checks all ran on that same data,
so they could not catch a selection effect. The months after the held-back year were built by the same bar builder as
the history and are the most negative part, so the other builder is not the reason.

**What follows (as frozen in section 6):** no Sim1 seat is built; Sim1 is unchanged. Parked, not retired (co-025): the
forward read of section 5 is the one remaining test, built from stored rows when someone wants it; no variant of R1 may
be read on 2025-05-17 to 2026-11-30 again. The held-back year is now spent for this family.

