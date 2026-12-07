# More size on the two proven trades: plan written before any new number (register row 347)

Written 2026-12-06, after 12:21 ET. Family `size_on_proven_20261206`. Script `scripts/edge_plan/size_on_proven.py`.

User, 2026-12-06 about 12:15: "But maybe we can figure a way to get more size on with the trades with good edge?"

## 1. Question

Two trades held on years they were not chosen on: the strong open (09:59 entry after a one-sided opening half hour) and break and run
(row 325). Sim1 trades one MNQ on each. Can more contracts go on them, and if so on which trade and inside which loss limit?

This is arithmetic on trades already confirmed. It is not a test of a new trade, a new filter or a new sorting rule, and it makes no
significance claim.

## 2. What is on file already (not re-read here)

From row 325's description runs (looks under family A of `older_years_checks.py`; saved history 2011-2025, one MNQ at ADR20 910.4,
the evaluation race = reach the target before the loss limit that trails the best end-of-day balance; "strict" = no day is started
with less room than that size's median daily stop):

| On file | $ a session | Spread a session | 50K pass (strict) | 100K | 150K |
|---|---|---|---|---|---|
| Strong open alone, 1 MNQ | +21.1 | 265 | 54.9% (40.8%) | 57.5% (47.0%) | 74.6% (67.7%) |
| Break book alone, 1 MNQ | +40.1 | 697 | 37.9% (29.6%) | 30.2% (24.4%) | 35.1% (29.3%) |
| Both, 1 MNQ each | +61.3 | 804 | 40.0% (22.5%) | 33.3% (20.3%) | 40.1% (29.0%) |

Break book alone on the 50K plan at 1 / 2 / 3 MNQ: 38.4% / 38.0% / 36.7% (strict 29.9% / 23.9% / 19.3%; with no edge about 20%).

Never computed: the strong open at more than one MNQ, mixes that put more contracts on one trade than on the other, and the drawdown
a year that each mix brings.

## 3. Data

The two saved NQ books that row 337 read: `scratch/edge_plan/opening_half_hour_vault/calib_NQ_IN_BEFORE.parquet` (the registered
opening rule, its `fifth` sessions: 926 trades) and `scratch/edge_plan/older_years_checks/calib_trades_NQ.parquet` (4,063 break
trades), cut to 2016-11-18..2025-05-16. Nothing after 2025-05-16 is opened. The saved 2010-2016 trade files are NOT opened (their
figures above are quoted from file). Dollars: MNQ at ADR20 910.4 after a 1-point round trip (`2 x (gross / ADR20 x 910.4 - 1)`).
One calendar: every session with a trade in either book; a book with no trade that session counts 0.

## 4. The size mixes (frozen)

Contracts on (strong open, break book): (1,0) (2,0) (3,0) (4,0) (0,1) (0,2) (1,1) (2,1) (3,1) (2,2). Ten mixes. Plans from
`opening_half_hour_prop_plans.PLANS` (Lucid's help-page sizes, unconfirmed by the user): 50K = 2,000 loss limit / 3,000 target,
100K = 3,000 / 6,000, 150K = 4,500 / 9,000.

## 5. What is computed for each mix (whole window, and 2023-01..2025-05 beside it)

- Dollars a session, spread a session, reward per unit of swing over a year (mean / spread x square root of 252), dollars a year.
- The deepest drawdown on the history; the worst drawdown inside one year (252 sessions drawn in 20-session blocks, 10,000 draws):
  median and 9-in-10 value; the share of losing years.
- The room the mix asks for at full Kelly (spread squared / mean): the loss room at which this size is the growth-best bet; a
  cautious desk uses about twice that.
- The evaluation race of `opening_half_hour_prop` (unchanged; 4,000 paths, so a pass rate carries about +-0.8 point of noise) on each
  plan: plain, strict, and strict with the edge removed and costs still paid. Strict stop of a mix = contracts x (457 dollars for the
  strong open's fixed stop + the break book's median daily stop).

## 6. Reading rule (frozen before the run)

- "Best for passing" = the highest strict pass odds over all mixes and plans.
- A larger mix is "worth it" only if, on its best plan, its strict pass odds are within 5 points of the best-for-passing figure AND its
  dollars a session are higher, on the whole window AND on 2023-25.
- Otherwise the answer is: size comes from loss room, not from contracts; say how much room each mix needs.

## 7. What I expect, said before the run

- No mix with more contracts beats the strong open alone at 1 MNQ on the 150K plan for passing: about 9 in 10.
- A mix weighted to the strong open gives more reward per unit of swing than equal contracts: about 4 in 5 (on file the strong open
  earns 21 on a spread of 265, the break book 40 on 697).
- Any mix that averages 100 dollars a session shows a typical worst drawdown in a year above 4,500 dollars: about 9 in 10.

Limits of this arithmetic: both trades were chosen on this window, so the edge used is the in-sample one (2011-2016 on file is about
the same: strong open +0.098 against +0.089, break trade +20 against +25 a trade). The strong open was weaker on May 2025 to
December 2026 (roster design, section 2). Pass odds with a faded edge are lower than every figure here.

## 8. What each outcome means (next-step tree)

- **A larger mix is worth it:** it is put to the user as the planning default with its plan size. A Sim1 size change is a live change:
  only on the user's go, with a flat restart, and the paper logs keep one-contract units so the forward reads stay comparable.
- **No larger mix is worth it:** the answer is given as the room each size needs, a size-up rule tied to the cushion above the loss
  limit for a funded account (described, not tested), and breadth (the same trades on unrelated markets) as the way to earn more room.
- Either way: no Sim1 change, no roster change, no new test without the user's word.

## 9. Amendment log

- 2026-12-06, before the run: self-test 6 of 6 on made-up numbers. A coin-flip walk of 100-dollar steps passes the 2,000 / 3,000 race
  23.2% of the time against the exact (20/21)^30 = 23.1%; doubling contracts, room and target together leaves the odds unchanged;
  doubling contracts in the same room lowers the strict odds. The first version of that check drew its sample at random, and the
  sample's own small drift moved the answer by a point; the sample is now exactly balanced. No real number had been read.

## 10. Result (look 990, 2026-12-06 after 12:29 ET; `scratch/edge_plan/size_on_proven/result.json`, `run.log`)

By the frozen rule: NO larger mix is worth it. Size comes from loss room, not from contracts.

NQ 2016-11-18..2025-05-16, 2,114 sessions, MNQ at ADR20 910.4 after cost. Strong open 926 trades, +48.30 a trade, fixed stop 457;
break book 4,007 trades, +24.66 a trade, median stop 211 a trade and 417 a day. Day-to-day link between the two: +0.28.

| Contracts (strong open + break) | $ a session | $ a year | Reward per unit of swing (2023-25) | Worst drawdown in a year: typical / 9 in 10 | Kelly room | 50K pass (strict) | 100K | 150K |
|---|---|---|---|---|---|---|---|---|
| 1 + 0 | +21.2 | 5,331 | 1.27 (1.42) | 2,864 / 4,746 | 3,315 | 56% (42%) | 59% (49%) | 77% (70%) |
| 2 + 0 | +42.3 | 10,662 | 1.27 (1.42) | 5,727 / 9,492 | 6,629 | 46% (30%) | 38% (26%) | 48% (33%) |
| 3 + 0 | +63.5 | 15,994 | 1.27 (1.42) | 8,591 / 14,238 | 9,944 | 45% (18%) | 37% (21%) | 40% (26%) |
| 4 + 0 | +84.6 | 21,325 | 1.27 (1.42) | 11,455 / 18,984 | 13,259 | 52% (24%) | 34% (9%) | 36% (22%) |
| 0 + 1 | +46.7 | 11,778 | 1.04 (0.71) | 6,919 / 11,284 | 10,908 | 37% (31%) | 33% (26%) | 39% (36%) |
| 0 + 2 | +93.5 | 23,556 | 1.04 (0.71) | 13,838 / 22,568 | 21,816 | 40% (23%) | 31% (22%) | 30% (22%) |
| 1 + 1 (Sim1 now) | +67.9 | 17,109 | 1.30 (1.08) | 7,115 / 11,291 | 10,079 | 39% (23%) | 35% (20%) | 44% (33%) |
| 2 + 1 | +89.1 | 22,441 | 1.41 (1.27) | 8,582 / 13,645 | 11,219 | 41% (15%) | 33% (13%) | 41% (23%) |
| 3 + 1 | +110.2 | 27,772 | 1.45 (1.37) | 10,681 / 17,162 | 13,194 | 40% (10%) | 34% (8%) | 36% (18%) |
| 2 + 2 | +135.8 | 34,219 | 1.30 (1.08) | 14,230 / 22,581 | 20,158 | 39% (14%) | 30% (10%) | 30% (16%) |

- **Best for passing:** the strong open alone at 1 MNQ on the 150K plan, 76.8% (strict 70.3%); on 2023-25 75.8% (68.3%). Typical time
  to pass 314 sessions (62 on the 50K plan at 55.6%). With the edge removed the same race passes about 11%.
- **No larger mix comes within 5 points.** The closest: two strong-open contracts on the 150K plan 48% (33%), one of each 44% (33%).
  A second strong-open contract costs about 29 points of pass odds on that plan. Plain odds at 3 and 4 contracts are a few coin flips
  (one stop is 1,372 to 1,829 dollars); the strict figures are the sober ones.
- **Which trade deserves the size:** the strong open. Per unit of swing it earns 1.27 a year against 1.04 for the break book (2023-25:
  1.42 against 0.71). Weighting to it lifts the pair from 1.30 (1 + 1) to 1.41 (2 + 1) and 1.45 (3 + 1); on 2023-25 from 1.08 to 1.27
  and 1.37. The room one contract asks for at full Kelly: strong open 3,315 dollars, break book 10,908 (16,103 on the 2023-25 edge).
- **What 100 dollars a session costs:** 3 + 1 averages +110 a session and its typical worst drawdown inside a year is 10,681 dollars,
  17,162 one year in ten; 4% of years lose. No evaluation plan read here has that room (the largest is 4,500).
- The three expectations of section 7 all held.
- Against the figures on file (2011-2025): strong open 55.6% / 59.1% / 76.8% here against 54.9% / 57.5% / 74.6%; break book 37% / 33% /
  39% against 37.9% / 30.2% / 35.1%; both 39% / 35% / 44% against 40.0% / 33.3% / 40.1%. Same picture on the two windows.
- Audit: 300 of 300 sampled sessions equal a row-by-row recount; the per-trade means equal row 337's table (+48.30, +27.20, +22.12);
  4,014 of 4,014 drawn paths end the same way in a rewrite of the race written from this document.

Limits: in-sample edge (section 7). The strong open's weaker stretch since May 2025 is not in these figures; on file, its pass odds
on the 150K plan with the last 18 months' edge were 21% to 36%. Plan sizes and the lock rule are from Lucid's help pages and are not
confirmed by the user. The race breaches on end-of-day balances only.

Next (section 8, "no larger mix is worth it"):
- Evaluation: one MNQ, strong open only, the largest plan. Adding the break book or a second contract lowers the odds.
- More size is paid for with room. A size-up rule for a funded account, described and not tested: add a strong-open contract for each
  6,600 dollars of cushion above the loss limit (twice the Kelly room), a break-book contract for each 22,000 (32,000 on the 2023-25 edge).
- Breadth is what turns into size: reward per unit of swing is 1.3 to 1.45 here; holding 100 dollars a session inside a 4,500 room
  needs about 3, which is about four more independent trades as good as these.
- No Sim1 change. Nothing further is run on this row without the user's word.

## 11. Addendum, 2026-12-06 after 13:39: the anatomy of the break book's drawdown (written before its numbers)

User, 2026-12-06 about 13:38: "How do i prevent $9800 in drawdown? Thsts alot? Do you just let the setup trade through it?"

Same data and dollars as section 3 (NQ 2016-11-18..2025-05-16, one MNQ, the break book's P&L a session). Script
`scripts/edge_plan/drawdown_anatomy.py`. Described: the five deepest drawdowns (depth, from, low, back at a new high, sessions);
the share of sessions spent more than 2,000 / 3,500 / 7,000 under the high; the P&L of a session that STARTS more than 3,500 / 7,000
under the high against all other sessions; the link between the last 20 (60) sessions and the next 20 (60); the strong open and
both trades together beside it.

One counted comparison (ledger tests = 1): is the deepest drawdown deeper than the same sessions give in a shuffled order (10,000
shuffles of whole sessions; p = the share of shuffles at least as deep)? Under 5% = losing stretches cluster beyond chance and an
off-switch has something to work with. Otherwise the drawdowns are what a trade that wins 28% of the time gives by the luck of the
order, and a pause can only remove trades, good and bad alike.

My expectation: not deeper than shuffled (about 2 in 3): 80 sorting inputs found nothing that tells good break days from bad ones.
No pause rule is tested here; if the comparison says there is clustering, an off-switch test gets its own registration.

**Addendum result (look 995, 2026-12-06 13:41 ET; `scratch/edge_plan/size_on_proven/anatomy.json`).** Break book, one MNQ,
2,114 sessions, +46.7 a session, 11,778 a year, spread a session 714.

- The five deepest drawdowns: 9,784 (from 2023-01-09, low 2024-04-10, new high 2024-07-11: 312 sessions down, 374 under);
  9,011 (2021-06-18 / 2021-10-13 / 2022-02-28); 7,330 (2020-09-04 / 2021-02-26 / 2021-05-04); 6,675 (2018-08 to 2018-11);
  6,480 (2019-10 to 2020-02). By year: 2017 +14,942, 2018 +16,067, 2019 +13,683, 2020 +10,734, 2021 +7,421, 2022 +16,786,
  2023 -5,484, 2024 +23,612.
- Share of sessions more than 2,000 / 3,500 / 7,000 under the high: 52% / 29% / 3%. Strong open: 16% / 2% / 0% (deepest 4,476).
  Both together: 51% / 26% / 4% (deepest 10,697) on 17,109 a year.
- **The counted comparison, the other way round from my expectation:** the real deepest drawdown (9,784) is SHALLOWER than the
  same sessions in a shuffled order: shuffled median 16,600 (5th to 95th 11,728 to 25,772); 99.7% of 10,000 shuffles are at least
  as deep. Losses do not cluster; the P&L pulls back toward its trend. First half: real 6,675 against a shuffled median 13,042
  (every shuffle deeper); second half 9,784 against 13,931 (93.5% deeper).
- Sessions that START more than 3,500 under the high: 614, +112.4 a session, against +19.9 for the other 1,500 (difference +92.5;
  shuffled order gives +6.3, 5th to 95th -44 to +58; 0.5% of shuffles as high). More than 7,000 under: 68 sessions, +332.
- After-the-run checks (same look): one session against the next, link -0.111 (lags 2 and 5: -0.009, -0.003); the swing of
  5 / 20 / 60 / 120-session sums is 0.80 / 0.71 / 0.50 / 0.44 of what independent sessions give (shuffled bands 0.92-1.08,
  0.83-1.18, 0.69-1.30, 0.58-1.39). Last 20 against the next 20: -0.15.

Reading. (1) A pause triggered by losses would have removed the trade's best sessions on these years: no off-switch test is
registered. (2) 9,784 is a kind ordering of this history; the plain expectation for a trade with this mean and spread is about
16,600 over eight and a half years, and 2010-2016 had 16,618 (row 350). Plan room on the larger figure. (3) A LEAD, after the fact,
on the window the trade was chosen on: the break book's day after a losing day is better than its day after a winning day. Not among
the 80 sorting inputs (none used the trade's own previous result). Not tested as a rule; needs its own registration and an
independent look (2010-2016 on the user's go, or forward) before any build.

## 12. Addendum 2, 2026-12-06 after 14:09: a walk-away line for the break trade (written before its numbers)

User, 2026-12-06 about 14:08: "I guess i dont wantnto trust a system that had made me $20k and trust it all the way back to zero".

Planning arithmetic, no significance claim (ledger tests = 0). Script `scripts/edge_plan/walk_away_line.py`. NQ 2016-11-18..2025-05-16,
the break book's 4,007 trades in order, dollars on one MNQ after costs.

- **Paths:** 4,000 five-year paths (2,350 trades, 470 a year) drawn in blocks of 38 trades (about 20 sessions). ALIVE = the trades as
  they are. DEAD = every trade less the book's mean (the edge gone, costs still inside). HALF = less half the mean.
- **Rule 1, a dollar line:** stop for good when the running P&L is L below its high. L is not picked by hand: it is the 95th (and
  the 99th) percentile of the worst drop a healthy book shows inside its first year.
- **Rule 2, the app's own statistical stop** (`evidence.cusum_vs_zero`, the trade's own mean as the alive reference, its default
  trailing spread), with its bar set to the same 5% false-stop rate in the first year.
- **Reported for each:** ALIVE: stopped by mistake within 1 / 3 / 5 years. DEAD: stopped within 6 / 12 / 24 months, the median
  months to the stop, and the dollars given back from the high at the stop (median and 9-in-10). HALF: stopped within 2 / 5 years.

What I expect: no line separates cleanly. A line a healthy book rarely touches (1 year in 20) sits near 13,000 dollars and takes
about a year to catch a dead edge; the statistical stop is somewhat faster for the same false-stop rate (about 2 in 3).

**Addendum 2 result (look 997, 2026-12-06 14:11 ET; `scratch/edge_plan/size_on_proven/walk_away.json`).** 4,007 trades, mean
+24.66, spread a trade 463. Worst drop of a healthy book inside one year: median 6,867, 90th 11,076, 95th 12,830, 99th 16,777.

| Rule | Healthy book stopped by mistake within 1 / 3 / 5 years | Dead edge stopped within 6 / 12 / 24 months | Median months to the stop (dead) | Given back from the high at the stop | Half the edge stopped within 2 / 5 years |
|---|---|---|---|---|---|
| Dollar line 12,830 (95th) | 5% / 20% / 34% | 8% / 31% / 63% | 18 | 12,953 | 36% / 72% |
| Dollar line 16,777 (99th) | 1% / 6% / 10% | 1% / 13% / 39% | 30 | 16,897 | 15% / 40% |
| The app's statistical stop, same 5% in year one | 5% / 27% / 45% | 4% / 29% / 69% | 17 | 12,339 (9 in 10 under 14,754) | 40% / 81% |

Reading. No line separates a healthy break book from a dead one quickly: the trade's swing is large against what it earns (reward
per unit of swing about 1). A line a healthy book touches 1 year in 20 sits near 12,800 dollars and takes about a year and a half
to catch a dead edge. The statistical stop is no faster here (my expectation was "somewhat faster": wrong). From 20,000 made, the
line keeps about 7,000. What would tighten it is a better ratio (row 351's rule, if it holds: 1.04 -> 1.77 on the years it was
found on), money taken out as it is made, and not carrying this trade alone. A line is described here, not installed.

## 13. Addendum 3, 2026-12-06 after 14:41: paying yourself from the two trades (written before its numbers)

User, 2026-12-06, after the walk-away line and three failed attempts to tighten the break trade: "But what if i withdraw money to
pay myself at somepoint".

**What withdrawing can and cannot do (arithmetic, no data).** At a fixed one contract the trade's own P&L does not depend on where
the money sits, so a withdrawal changes nothing about what the trade gives back later. It changes whose money that is: money paid
out cannot be lost, and it needs no decision in a drawdown. What is left in the account must still carry the next bad stretch.

**What is measured (a description; one EXPLORE look, tests = 0; `scripts/edge_plan/payout_calendar.py`).** NQ 2016-11-18..2025-05-16,
one MNQ, session dollars of the saved books (`size_on_proven.days`): break and run alone, the strong open alone, both together.
A plain pay-yourself rule: at each calendar month end, if the book's total is above its highest earlier month-end total, pay out
a share of the gain over that mark (shares 0, one half, all). Reported, on the real order and on 2,000 shuffles of the same
sessions (the break trade's real order was kinder than chance on these years and that kindness was not there on 2010-2016, so the
shuffled figures are the ones to plan on):

- how many months end at a new high (the months that pay), and the longest run of months with no payout;
- the money paid out in a paying month (median) and a month over all months, the total paid, and what is left in the account;
- the account's lowest point against the starting stake: how much of the trader's own money the worst stretch reaches into.

These are in-sample earnings (the window the trades were chosen on); the pay figures are an upper guide, the gaps and the cushion
are the planning numbers. Nothing here is a rule to install.

**Result (look 1001, 2026-12-06 after 14:41; `scratch/edge_plan/size_on_proven/payout.json`, `payout.log`).** 2,114 sessions, 103
months, one MNQ, dollars at ADR20 910.4 after costs. Earnings are those of the window the trades were chosen on (an upper guide).

| | Break and run | Strong open | Both |
|---|---|---|---|
| Made in all | 98,805 | 44,723 | 143,529 |
| Months ending at a new high (the months that pay) | 44 of 103 (43%) | 42 (41%) | 51 (50%) |
| Longest run of months with no payout: real / shuffled median (5th-95th) | 18 / 17 (9-34) | 11 / 14 (8-28) | 17 / 14 (8-27) |
| Pay half: a paying month (median) / a month over all months | 951 / 484 | 471 / 219 | 1,051 / 703 |
| Pay all: a paying month / a month over all months | 1,903 / 969 | 943 / 438 | 2,103 / 1,406 |
| Lowest point against the starting stake, pay nothing: real / shuffled median (5th pct) | -2,729 / -3,314 (-12,944) | -1,171 / -941 (-4,340) | -3,900 / -2,928 (-12,828) |
| Same, pay half | -3,328 / -4,963 (-14,236) | -1,954 / -1,486 (-4,971) | -5,014 / -4,363 (-14,472) |
| Same, pay all | -8,861 / -15,005 (-24,196) | -3,639 / -5,362 (-8,670) | -9,269 / -15,522 (-24,266) |

- **Paydays are lumpy.** Only four to five months in ten end at a new high, and a run of more than a year with no payout is the
  normal expectation over eight years (typical longest 14 to 17 months; it happened in 2023-24).
- **Taking everything leaves no cushion.** With every new high paid out the account sits at its starting stake at each high, so
  the next bad stretch comes out of the trader's own money: about 15,000 typically (1 in 20: about 24,000) on break and run or on
  both; about 5,400 (8,700) on the strong open.
- **Taking half builds the cushion.** The retained half absorbs most of it: the typical worst reach into own money is about
  4,400 to 5,000 on break and run or both (1 in 20: about 14,400), about 1,500 (5,000) on the strong open.
- **The "made 20,000, then it dies" case.** With half paid out as it was made, 10,000 is the trader's for good whatever happens
  next and whether or not anyone acts; the other 10,000 is the cushion in the account and is what is at risk. With the walk-away
  line of addendum 2 (12,830 under the high) on top, the total kept is still about 7,200 at the stop: the withdrawal does not
  change the total, it changes how much of it depends on stopping in time.
- **Prop account (Lucid help pages read 2026-12-06 by a web fetch; NOT confirmed by the user).** 50K funded account: a payout
  request is at least 500 and at most 2,000 (LucidFlex: "50% of Profit up to $2,000", after 5 days of at least 150 each in the
  cycle; LucidPro: 2,000 on the first, 2,500 after, a 52,100 balance must stay, largest day at most 40% of the cycle's profit);
  the trader keeps 90%; LucidFlex moves the account to live after 5 payouts and sets the loss limit at 50,100 once a payout is
  requested. Pages: support.lucidtrading.com/en/articles/12945796-lucidflex-payouts, .../12890092-lucidpro-payouts. In a funded
  account the firm's loss limit is the walk-away line and profit left in the account is lost with the account, so payouts are the
  only money that is the trader's.

Described, not installed. No rule on Sim1 or any account changes.

## 14. Addendum 4, 2026-12-06 after 14:49: paying yourself from a 50K funded account, LucidFlex against LucidPro (written before its numbers)

User, 2026-12-06, asked which Lucid plan: "50k". (Size only; Flex or Pro not said, so both are run.)

**Rules used (Lucid help pages read 2026-12-06 by a web fetch; NOT confirmed by the user).** 50K funded account, both plans:
maximum loss 2,000, end-of-day trailing from the best end-of-day balance; it locks at 50,100 once the end-of-day balance exceeds
52,100. Trader keeps 90% of a payout; minimum request 500.
- **LucidFlex:** 5 days of at least 150 each since the last payout, and a net gain since the last payout; at most "50% of Profit up
  to $2,000" (the page does not define Profit: taken here as the balance above 50,000; the other reading, the gain since the last
  payout, is shown as a second line); no buffer; requesting a payout sets the loss limit to 50,100; 5 payouts, then the account
  "moves to live" (terms not stated: the run stops there).
- **LucidPro:** at least 500 gained since the last payout; the largest day at most 40% of that gain; the balance must stay at or
  above 52,100 after the payout; at most 2,000 on the first payout and 2,500 after; no payout count stated.
- Not known: the evaluation price, any activation fee, processing delays, what "live" pays. An optional daily loss limit is not used.

**What is run (a description; one EXPLORE look, tests = 0; `scripts/edge_plan/funded_payouts.py`).** The strong open alone (the
trade that fits a 2,000 limit, section 10), 1 and 2 MNQ, session dollars of the saved book 2016-11-18..2025-05-16 at ADR20 910.4,
block bootstrap (20-session blocks, 4,000 paths, 2 years from the day the funded account starts). Strict account rule as in
section 10: the account counts as lost when its room above the loss limit is smaller than the day's stop, or when an end-of-day
balance is at or under the limit. Request rule: ask as soon as the plan allows it AND the balance after the payout keeps a chosen
cushion above 50,100 (Flex 1,000 / 2,000 / 3,000; Pro 2,000, which the plan forces, / 3,000), taking the most the plan allows.
Three worlds: the edge as on these years (in-sample, an upper guide), half of it, none.

Reported for each: the chance of a first payout within 2 years and the typical months to it; dollars to the trader in the first
12 and 24 months (the average over all accounts, lost ones included); the number of payouts; the share of accounts lost. The
evaluation in front of it is on file (section 10: the strong open at 1 MNQ passes the 50K evaluation 56%, strict 42%).
Nothing here is a rule to install; the choice of plan and of a request rule is the user's.

**Amendment to section 14, 2026-12-06 after 14:49, written after the first run was seen (look 1003; 50K only, strict rule only).**
The first run showed most 50K funded accounts lost within a year even with the edge as on these years (with no payout ever
requested: 44% lost in 3 months, 61% in 12), because the funded account starts with the same 2,000 trailing limit as the
evaluation. A plain per-path recount written from section 14 equals the run on 4,000 of 4,000 path-by-rule results. Because the
room, not the request rule, drives the result, the run is extended, with these choices fixed before the extended numbers:
- **Plan sizes 50K, 100K, 150K** (help pages, unconfirmed by the user): loss limit 2,000 / 3,000 / 4,500; it locks at start + 100
  once a close exceeds start + limit + 100; Flex qualifying day 150 / 200 / 250 and cap 2,000 / 2,500 / 3,000; Pro goal 500 / 750 /
  1,000, buffer start + limit + 100, caps 2,000 then 2,500 / 2,500 then 3,000 / 3,000 then 3,500; minimum request 500 on all.
- **Both account rules side by side:** plain (lost on an end-of-day balance at or under the limit) and strict (also lost when the
  room is smaller than the day's stop), as in section 10.
- **Cushion kept above the locked limit:** 0.5 (Flex only), 1.0 and 1.5 times the plan's loss limit.
- Evaluation pass odds are taken from section 10 (50K 56%, strict 42%; 100K 59%, 49%; 150K 77%, 70%), not re-simulated.

**Result of section 14 (look 1003, 2026-12-06 14:55; `scratch/edge_plan/size_on_proven/funded_payouts.json`, `funded_payouts.log`).**
The strong open alone, 1 MNQ, block bootstrap of 2016-11..2025-05 (in-sample earnings, an upper guide), 4,000 paths, 2 years
from the day the funded account starts. Each cell: plain account rule (strict rule in brackets). Dollars to the trader after the
90% split, the average over ALL funded accounts, lost ones included.

| Edge as on these years, 1 MNQ | 50K | 100K | 150K |
|---|---|---|---|
| Account lost within 12 months with no payout ever requested | 46% (61%) | 28% (39%) | 10% (15%) |
| **LucidPro, keep the plan's forced buffer:** first payout within 2 years | 61% (47%) | 74% (64%) | 85% (81%) |
| typical month of the first payout | 2.5 | 4.6 | 7.9 |
| to the trader, first 12 months / 24 months | 2,642 (1,847) / 3,778 (2,214) | 2,875 (2,585) / 5,878 (4,663) | 2,143 (2,126) / 6,344 (6,068) |
| account lost within 24 months | 92% (99%) | 61% (78%) | 22% (32%) |
| **LucidPro, keep 1.5 x the loss limit:** to the trader 24 months | 4,573 (3,136) | 5,574 (4,806) | 4,762 (4,635) |
| account lost within 24 months | 72% (86%) | 38% (52%) | 15% (21%) |
| **LucidFlex, keep 1 x the loss limit:** first payout / to the trader 24 months | 61% (47%) / 2,028 (1,404) | 74% (64%) / 2,879 (2,362) | 85% (81%) / 3,449 (3,268) |
| lost within 24 months / reached its fifth payout ("moved to live") | 66% (81%) / 34% | 43% (57%) / 56% | 19% (26%) / 67% |
| Evaluation pass odds (section 10) x best LucidPro 24-month figure | 2,561 (1,317) | 3,468 (2,355) | 4,885 (4,248) |

- **The room decides.** The funded account starts with the same trailing limit as the evaluation. With 2,000 of room about half
  of 50K accounts are lost within a year before a dollar is requested, even with the edge as on these years; with 4,500 of room
  one in seven to ten.
- **Reference.** The trade itself earns 5,331 a year at 1 MNQ on these years: 9,600 over two years after the 90% split if no
  account were ever lost. A 50K funded account delivers a third to a half of that, a 150K about two thirds.
- **Pro against Flex.** LucidPro pays about twice what LucidFlex does in this arithmetic. Flex pays at most half the profit a
  request and its run ends at the fifth payout (what "live" pays is not stated), so the Flex figures are a floor. Flex with a
  small cushion pays sooner (50K, keep 1,000: first payout 72% (61%), month 1.5) but the account is then lost within two years
  82% (93%). If "Profit" means the gain since the last payout, Flex pays about 30% less.
- **Cushion on a 50K.** Keeping 3,000 instead of the forced 2,000 above the locked limit raises the two-year take
  (4,573 against 3,778; strict 3,136 against 2,214) and cuts the loss rate (72% against 92%).
- **Two contracts.** On a 50K, 2 MNQ is worse under the strict rule (LucidPro keep 3,000: 1,989 against 3,136; lost 99%). On a
  150K with 6,750 kept, 2 MNQ pays more (9,958; strict 7,476) with 63% (78%) lost: more money, more accounts burned.
- **If the edge is half:** account lost within 12 months with nothing requested 66% (76%) / 50% (61%) / 24% (31%); best LucidPro
  24-month take 2,010 (1,402) / 2,698 (2,127) / 2,963 (2,757). **No edge:** 769 (523) / 1,078 (807) / 1,027 (958): a funded
  account pays a little on luck alone because the firm carries the loss.
- **Time (section 10).** One micro typically passes the 50K evaluation in about 62 sessions, the 150K in about 314.
- **Audit.** A plain per-path loop written from this section equals the run on 18,000 of 18,000 path-by-rule results (three sizes,
  both plans, both account rules, 1 and 2 MNQ); self-test 9 of 9 by hand.

Limits. Rules are from Lucid's help pages (read 2026-12-06), not confirmed by the user; evaluation and activation prices could
not be read; no processing delay, no daily loss limit, no scaling plan; payouts requested the first day the rule allows. The
evaluation odds are multiplied in from section 10, not simulated end to end. Earnings are in-sample. Described, not installed.

## 15. Addendum 5, 2026-12-06 after 15:54: the whole prop program, the break trade against the strong open (written before its numbers)

User, 2026-12-06, after being told that only the strong open fits a prop plan: "The break was the best trade!" They are right in
dollars (11,778 a year at 1 MNQ against 5,331, section 10), and sections 10 and 14 never put the break trade through the funded
stage: I compared pass odds, not money. In a prop account the firm carries the loss past the limit, so a trade with larger swings
can be worth more to the trader than its pass odds suggest. This addendum measures that. Script `scripts/edge_plan/prop_program.py`.

**Question.** Over a fixed three years of running a prop program (buy an evaluation; when it fails buy another; when it passes
trade the funded account and request payouts by the rule; when the funded account is lost buy another evaluation), how many
dollars reach the trader and how many evaluations are bought, for each of four ways of trading one MNQ?

**Arms (frozen).** (1) the strong open alone; (2) break and run alone; (3) both; (4) the strong open in the evaluation, both once
funded. One MNQ each. Session dollars from `size_on_proven.days()` (one calendar, the same blocks for both books, so their
day-to-day link is kept).

**Program rules (frozen).** The evaluation as in section 5 (`opening_half_hour_prop.run_path`: the plan's target before the loss
limit that trails the best end-of-day balance). The funded account as in section 14 (`funded_payouts.run`, same rules and
help-page sizes). A new account starts the session after the old one ends; no activation delay; no fees are counted (the number
of evaluations bought is reported so prices can be applied). LucidFlex: after the fifth payout the account "moves to live" and is
counted no further; the program buys a new evaluation. Payouts are requested the first day the rule allows. Payout rules: LucidPro
keeping the forced buffer, LucidPro keeping 1.5 x the loss limit, LucidFlex keeping 1 x. Plain and strict account rules as before;
the strict stop is 457 (strong open), the break book's median stop a day (417), their sum when both trade. Horizon 756 sessions,
4,000 paths, blocks of 20 sessions.

**Worlds.** The edge as on 2016-11..2025-05; sessions of 2023-01..2025-05 only; half the edge (half of each book's mean a trade
taken off every trade); no edge.

**Reported.** Dollars to the trader in three years (mean, median, share of paths paid anything), evaluations bought and passed,
dollars per evaluation bought (the evaluation price at which the program breaks even), and for each arm against the strong open
the evaluation price below which it nets more.

**Reading rule (frozen; no counted test, ledger tests 0).** Judged under the strict account rule, each arm on its best size and
payout rule. An arm with the break trade "clearly belongs" if it pays more total dollars AND more dollars per evaluation bought
than the strong open's best, in both the all-years world and the 2023-25 world. "Pays more, buys more" (more total dollars, fewer
dollars per evaluation) depends on the price: the tie price is reported and the prices are asked. Otherwise the strong open stays
the prop trade.

**What I expect, said before the run.** The break trade alone pays fewer dollars per evaluation bought than the strong open on
every size (about 4 in 5). Over three years with re-buys, an arm with the break trade pays the most total dollars on the 150K
plan (about even odds) while buying two to three times as many evaluations. On 2023-25 sessions the break trade's figures fall
the most (its reward per unit of swing there is 0.71 against 1.04). LucidPro's rule that the largest day be at most 40% of the
cycle's profit will slow the break trade's payouts; LucidFlex may suit it better.

**Limits known in advance.** In-sample earnings. Help-page rules, unconfirmed by the user. Not modelled: LucidPro's daily loss
limit in the evaluation (1,200 on a 50K), LucidFlex's evaluation consistency rule (its definition is not on the page), any
activation fee or delay. Prices unknown.

**Next-step tree.** Clearly belongs: tell the user with the 2023-25 figures beside; the plan choice stays the user's. Price-
dependent: give the tie price and ask the prices. Strong open stays best: say so with the table. In every case nothing is
installed and Sim1 is unchanged.

**Amendment to section 15, 2026-12-06, before the run.** Self-test 9 of 9 on made-up numbers: five hand cases of the chain
(pass then first payout; fail and buy again; the strict rule; LucidFlex to its fifth payout; arm 4), the fast version against a
plain per-path loop on 300 made-up paths x 18 rules (0 mismatches), a planted edge pays more and buys fewer evaluations than
none, and the tie price by hand. One hand case of mine was wrong and was corrected before any real number: with 2,000 kept, the
first LucidFlex payout comes on day 6 (630 dollars), not day 5. No real session has been read by this script yet.

**Result of section 15 (look 1007, 2026-12-06 16:00; `scratch/edge_plan/size_on_proven/prop_program.json`, `prop_program.log`).**
By the frozen reading rule: **break and run alone = PAYS MORE, BUYS MORE (the price decides); both trades = PAYS MORE, BUYS MORE;
the strong open in the evaluation and both once funded = THE STRONG OPEN STAYS BEST.** No arm clears both bars.

One MNQ each, three years of the program, 4,000 paths; the strict account rule (plain in brackets); dollars to the trader after
the 90% split, before any evaluation price; each cell on the payout rule that paid most for that arm and size in that world.

| Arm, plan | Paid in 3 years | Evaluations bought | Paid per evaluation | Paid in year 1 | 2023-25 sessions: paid / bought | Half the edge | No edge |
|---|---|---|---|---|---|---|---|
| Strong open, 50K | 7,249 (8,744) | 7.2 (4.2) | 1,006 | 1,130 | 9,046 / 7.4 | 3,105 / 10.3 | 1,242 / 14.4 |
| Strong open, 100K | 5,293 (6,191) | 3.6 (2.6) | 1,486 | 419 | 6,706 / 3.3 | | |
| Strong open, 150K | 3,943 (4,106) | 1.7 (1.5) | 2,372 | 42 | 5,505 / 1.8 | 973 / 2.4 | 117 / 3.4 |
| Break and run, 50K | 12,730 (16,239) | 43.7 (30.3) | 291 | 3,894 | 9,073 / 48.7 | 8,730 / 50.1 | 5,866 / 56.9 |
| Break and run, 100K | 8,158 (9,994) | 20.4 (16.1) | 400 | 2,284 | 6,064 / 23.8 | | |
| Break and run, 150K | 7,782 (8,650) | 6.5 (5.2) | 1,202 | 1,181 | 5,481 / 8.4 | 3,367 / 11.6 | 1,417 / 14.1 |
| Both, 50K | 13,262 (22,468) | 74.4 (34.8) | 178 | 4,171 | 11,348 / 78.9 | 8,762 / 85.3 | 5,345 / 98.3 |
| Both, 100K | 9,968 (13,316) | 20.5 (8.3) | 487 | 2,041 | 9,755 / 36.4 | | |
| Both, 150K | 11,588 (13,753) | 7.9 (4.6) | 1,476 | 1,960 | 9,798 / 10.1 | 4,453 / 16.7 | 1,609 / 21.1 |
| Strong open, then both once funded, 150K | 4,549 (5,702) | 2.3 (2.0) | 1,947 | 240 | 4,643 / 2.6 | 1,210 / 3.0 | 249 / 3.7 |

- **The user's point holds in total dollars.** With the firm carrying the loss past the limit, an arm with the break trade pays
  more over three years than the strong open alone on every plan size: on the 150K plan both trades pay 11,588 against 3,943 (on
  2023-25 sessions 9,798 against 5,505). My "only the strong open fits" rested on pass odds and left the money out.
- **The price is accounts burned.** Both on a 150K buy 7.9 evaluations in three years against 1.7 (10.1 against 1.8 on 2023-25).
  Both on the 150K net more than the strong open on the 150K while an evaluation costs under 1,235 dollars (under 519 on 2023-25).
  Break and run alone on the 150K: under 798 on all years; on 2023-25 it nets less at any price.
- **On the 50K the break trade is churn.** 44 evaluations in three years alone, 74 with the strong open (one every two to four
  weeks), 291 and 178 dollars paid per evaluation bought. It nets more than the strong open there only while an evaluation costs
  under 150 dollars (both: under 90; on 2023-25 under 1 and under 32).
- **A large part of the big-swing money is not edge.** With no edge at all the break trade on a 50K still pays 5,866 in three
  years while buying 57 evaluations (103 an evaluation); on a 150K about 100 an evaluation; the strong open with no edge 86 (50K)
  and 34 (150K). A program is worth running only where it pays well above those figures at the real price.
- **If the edge is half:** both on a 150K pay 4,453 for 16.7 evaluations (266 each), the strong open on a 50K 3,105 for 10.3
  (300 each), on a 150K 973 for 2.4 (406 each). At half the edge every program is near break-even or worse at ordinary prices.
- **Passing with the strong open and adding the break trade once funded** is worse than either pure plan on 50K and 100K and
  about level on the 150K: the funded account starts with the same limit as the evaluation, so the break trade gets no extra room.
- **Speed.** The strong open on a 150K pays 42 dollars in year one (the evaluation takes about 15 months); both on a 150K 1,960.
- **Against what I expected:** per evaluation the strong open pays most on every size (held); an arm with the break trade pays
  the most total dollars on the 150K (held; it buys four to five times as many evaluations, I had said two to three); the break
  trade's figures fall most on 2023-25 (held: 7,782 to 5,481 while the strong open's rise); LucidFlex paid the break trade most on
  the 50K and 100K, LucidPro on the 150K.
- **Audit.** A plain per-path loop written from this section equals the run on 10,800 of 10,800 path-by-rule results; the funded
  stage equals `funded_payouts.run` on 144,000 of 144,000; the first evaluation equals `run_path` on 5,400 of 5,400; first
  evaluations passed (strict) 40% / 46% / 69% for the strong open against section 10's 42% / 49% / 70%. Self-test 9 of 9.

Limits. In-sample earnings. Help-page rules, unconfirmed by the user. Prices unknown, so no net figure can be given. Not modelled:
LucidPro's daily loss limit and LucidFlex's consistency rule in the evaluation, any activation fee or delay, any cap on how often
an evaluation may be bought, and what "live" pays after LucidFlex's fifth payout. The loss limit is read at the end of the day;
the strict rule (no day started with less room than the day's median stop) stands in for dips inside the day. Described, not
installed; Sim1 unchanged.

Next (section 15's tree): price-dependent. The user is asked the evaluation prices (50K, 150K), any activation fee, and how often
an evaluation may be bought; with those the net figures follow from the table without a new look.

## 16. Addendum 6, 2026-12-06 after 16:05: the same program on LucidDirect (written before its numbers)

User, 2026-12-06, after the table of section 15: "What about a lucid direct plan". LucidDirect is on Lucid's help pages (read
2026-12-06 by a web fetch, collection https://support.lucidtrading.com/en/collections/16780869-luciddirect; NOT confirmed by the
user). Script `scripts/edge_plan/prop_program.py`, stages `direct` and `direct_audit`.

**Rules as read (50K / 100K / 150K).** Straight to funded, no evaluation. Loss limit 2,000 / 3,500 / 5,000, trailing the best
end-of-day balance; once a close exceeds 52,100 / 103,600 / 155,100 it locks at start + 100. Payout: the cycle's profit must reach
3,000 / 6,000 / 9,000 for the first payout and 2,500 / 3,500 / 4,500 for later ones; the largest single day may be at most 20% of
the cycle's profit; minimum request 500; maximum 2,000 / 2,500 / 3,000 for payouts 1 to 3 and 2,500 / 3,000 / 3,500 after; 90% to
the trader; after the sixth payout the account moves to live. The daily loss limit (1,200 / 2,100 / 3,000) only stops trading for
the day, so it is not modelled.

**Choices where the pages are silent (frozen).** The cycle's profit is the sum of the sessions since the last payout. A payout
may not take the balance closer to the locked limit than a cushion the trader keeps: 0.5, 1.0 and 1.5 times the loss limit are
each run. The cap of the sixth payout is that of payouts 4 and 5. A payout is requested the first day the rule allows. After the
sixth payout the account is counted no further and a new account is bought the next session, as is done after a loss.

**Arms, worlds, paths.** The strong open, break and run, both; one MNQ each; the four worlds, the 4,000 paths of 756 sessions and
the two account rules of section 15, on the same drawn paths, so the tables can be laid side by side.

**Reported.** Dollars to the trader in three years, accounts bought, dollars per account bought (the account price at which the
program breaks even), year one, and the no-edge figures. No counted test (ledger tests 0). Prices are not on the pages, so no
net figure and no verdict between LucidDirect and the evaluation route is possible here: LucidDirect nets more for an arm when
its paid minus accounts x its price exceeds the evaluation route's paid minus evaluations x that price.

**What I expect, said before the run.** Per account bought LucidDirect pays more than an evaluation does, because the profit that
would only have passed an evaluation is paid out instead (strong open on a 50K: more than 1,500 an account, about 3 in 5). The
20% rule bites the break trade (one winning day is about 800 dollars against a 3,000 goal), so its payouts come late and its
advantage over the strong open shrinks or reverses on the 50K (about 3 in 5); on the 150K (20% of 9,000 is 1,800) it bites less.

**Limits known in advance.** In-sample earnings; help-page rules, unconfirmed; the choices above; no prices; the on-demand
intraday payouts and the scaling daily loss limit are not modelled. Described, not installed; Sim1 unchanged.

**Amendment to section 16, 2026-12-06, before the run.** Self-test 7 of 7 on made-up numbers: four hand cases of the account
(six payouts then live; the 20% rule holding a payout back; loss and re-buy; the strict rule), a 150K hand case, the fast version
against a plain per-path loop on 300 made-up paths x 18 rules (0 mismatches), and a planted edge. One hand case of mine was wrong
and corrected before any real number: in 40 days of +455 a 150K account is paid three times (days 20, 30, 40), not twice. No
real session has been read by these stages yet.

**Result of section 16 (look 1008, 2026-12-06 16:07; `scratch/edge_plan/size_on_proven/prop_direct.json`, `prop_direct.log`).**
One MNQ each, three years, 4,000 paths (the same drawn paths as section 15); strict account rule (plain paid is within 1%;
plain accounts bought in brackets); dollars to the trader after the 90% split, before any account price. The smallest cushion
(0.5 x the loss limit kept above the locked limit) paid most in every cell and is shown.

| LucidDirect | Paid in 3 years | Accounts bought | Paid per account | Year 1 | 2023-25 sessions: paid / bought | Half the edge | No edge |
|---|---|---|---|---|---|---|---|
| Strong open, 50K | 13,699 | 8.1 (5.0) | 1,685 | 4,154 | 15,624 / 8.5 | 9,788 / 10.8 | 6,587 / 13.9 |
| Strong open, 100K | 8,972 | 1.9 (1.6) | 4,745 | 1,897 | 10,514 / 2.1 | 5,098 / 2.8 | 2,384 / 4.4 |
| Strong open, 150K | 6,654 | 1.2 (1.2) | 5,389 | 801 | 8,142 / 1.3 | 3,106 / 1.7 | 1,008 / 2.6 |
| Break and run, 50K | 3,968 | 5.5 (3.9) | 719 | 1,174 | 3,655 / 7.3 | 2,473 / 9.8 | 1,459 / 17.9 |
| Break and run, 100K | 4,882 | 3.1 (2.6) | 1,558 | 1,410 | 4,500 / 4.2 | 3,023 / 5.4 | 1,699 / 9.8 |
| Break and run, 150K | 5,758 | 2.3 (2.0) | 2,558 | 1,596 | 5,353 / 3.0 | 3,504 / 3.8 | 1,900 / 6.7 |
| Both, 50K | 5,203 | 6.9 (3.4) | 757 | 1,522 | 5,051 / 8.9 | 2,951 / 13.3 | 1,501 / 30.3 |
| Both, 100K | 6,420 | 3.4 (2.3) | 1,872 | 1,856 | 6,257 / 4.2 | 3,649 / 6.8 | 1,854 / 14.4 |
| Both, 150K | 7,608 | 2.2 (1.8) | 3,389 | 2,161 | 7,446 / 2.8 | 4,277 / 4.2 | 2,112 / 8.9 |

- **LucidDirect suits the strong open and not the break trade.** The 20% rule holds a payout back until the cycle has made five
  times its largest day. A strong-open win (about 455 dollars) clears that at the 3,000 goal; a break-trade win (about 800, two
  on some days) does not, so the break arms are paid about 2 to 3 times in three years against 7 for the strong open on a 50K.
  On LucidDirect the strong open alone pays more than break and run alone on every size and more than both on the 50K and 100K.
- **Against the evaluation route (section 15).** The strong open pays about twice as much on LucidDirect as through an evaluation
  (50K 13,699 against 7,249; 150K 6,654 against 3,943), because the first 3,000 made is paid out instead of only passing a test.
  The break arms pay less than through evaluations (both on a 150K: 7,608 against 11,588).
- **Cushion.** Keeping more buys fewer accounts and pays less in total: strong open on a 50K keeping 1,000 / 2,000 / 3,000 =
  13,699 with 8.1 accounts / 11,671 with 5.5 / 10,199 with 4.4 (1,685 / 2,107 / 2,325 an account).
- **Luck is paid here too.** With no edge the strong open on a 50K LucidDirect still collects 6,587 for 13.9 accounts (473 each;
  100K 542, 150K 382). The account price is what stands against that, and it is not on the pages.
- **Where the edge counts most** is the larger sizes: per account 4,745 (100K) and 5,389 (150K) against 542 and 382 with no edge,
  and 1,844 and 1,835 at half the edge; but the first payout waits for 6,000 or 9,000 of profit (year one pays 1,897 and 801).
- **Against what I expected:** the strong open above 1,500 an account on the 50K (held: 1,685); the 20% rule reverses the break
  trade's advantage on the 50K (held) and bites less on the 150K (it reversed there as well for the break trade alone; both
  together still pay a little more than the strong open on the 150K, with twice the accounts).
- **Audit.** A plain per-path loop written from section 16 equals the run on 8,100 of 8,100 path-by-rule results; self-test 7 of 7.

Limits. In-sample earnings. Help-page rules, unconfirmed by the user, and my choices where the pages are silent (what must stay
in the account after a payout, the cycle's profit, the sixth payout's cap). No prices, so no net figure and no verdict against
the evaluation route. The soft daily loss limit and intraday payouts are not modelled. Described, not installed; Sim1 unchanged.

Next: the user is asked the LucidDirect account prices beside the evaluation prices; the nets then follow from the two saved
tables without a new look. No other cushion, rule reading or arm on these years.

## 17. Addendum 7, 2026-12-06 after 22:05: the model's three faults fixed and ONE re-run, the strong open alone (written before its numbers)

The user, 2026-12-06 evening: "Go" (to the four decisions after the outside review J218; this is the prop re-run). The review
found, and I verified, three faults in sections 15 and 16: (1) the "half the edge" and "no edge" worlds took the edge off the
trades' results AFTER costs, so a no-edge trader paid no costs; (2) LucidDirect's headline used the 0.5x cushion (payouts from
a balance of 51,100); (3) no world had the strong open at the level of its held-back read. Since register row 358 the break
trade is out of every prop figure, so this re-run has one arm. Script `scripts/edge_plan/prop_program.py`, stage `rerun7`.

**Frozen.**
- **Arm:** the strong open, one MNQ, the saved 2016-2025 book (the same sessions, paths and seed as sections 15 / 16, so the
  first world must reproduce the saved figures to the dollar).
- **Worlds** (the mean a trade after costs, at today's range; every trade shifted by a constant, as before):
  A as on 2016-2025 (+48.30); B the sessions of 2023-25 only; C at its held-back level (+18.32: row 298's read of the 164 trades
  after 2025-05-16 at today's range; the published figure, no held-back row is read here); D half the edge BEFORE costs, then
  the 1-point cost (+23.15); E no edge, pays the 1-point cost (-2.00); F no edge, pays 2.5 points (-5.00).
- **Plans:** LucidDirect with payouts only above 52,100 on the 50K (cushion 1.0x; 0.5x and 1.5x printed beside); the evaluation
  route on LucidPro (keep 1.0x) and LucidFlex. Sizes 50K, 100K, 150K. The strict reading throughout (an account with less room
  than one stop is treated as lost), rules as read from Lucid's help pages, NOT confirmed by the user.
- **Net of the price:** (paid to the trader over three years, less accounts or evaluations bought x the price) / 3 = dollars a
  year on one seat. Prices are third-party snapshots of September to November 2026 that disagree (low = with a code, high =
  list): Direct 50K 312 to 549, 150K 425 to 899; Pro 50K 172 to 215, 150K 222 to 370; Flex 50K 115 to 150, 150K 210 to 420.
- **Reading rule, set now (the coin-flip test):** a plan passes only if world E nets below zero a year at the LOW price. A
  plan that pays a no-edge trader says nothing about the strong open: it means the plan's rules as I read them hand out
  money, and no figure of that plan is to be trusted until Lucid's real rules and prices are confirmed.
- Planning arithmetic: no significance claimed, ledger look with tests 0. One re-run; no other cushion, rule reading, world
  or arm afterwards (the user's exception to the park of sections 15 / 16 covers this one).

**Said before the numbers.** The cost fix is small beside the strong open's stop (2 dollars a trade against about 455), so I
expect LucidDirect to still pay a coin flip at the low price and to be flagged by the rule above; I expect world C to pay
roughly half of world A.

### 17.1 Result (2026-12-06 22:19 ET, look 1015, tests 0; run once; audit passed)

World A reproduced the saved figures of sections 15 and 16 to the dollar on every plan and size. Audit (stage `audit7`): the four new
worlds path by path against the plain loops written from the rules' words, 7,200 of 7,200 equal; each world's mean a trade by plain pandas
equals its target (+18.32, +23.15, -2.00, -5.00); the nets and flags recomputed from the saved file. Output
`scratch/edge_plan/size_on_proven/prop_rerun7.json`, log `rerun7.log`.

Dollars a year on ONE seat, one MNQ, net of the account or evaluation price (low price / high price), strict reading:

| World (mean a trade) | Direct 50K, payouts above 52,100 | Pro 50K | Flex 50K | Direct 150K | Pro 150K |
|---|---|---|---|---|---|
| A as on 2016-2025 (+48.30) | +3,314 / +2,877 | +1,598 / +1,468 | +1,236 / +1,121 | +2,043 / +1,848 | +1,191 / +1,109 |
| B 2023-25 only (+55.16) | +3,859 / +3,391 | +2,078 / +1,943 | +1,650 / +1,529 | +2,532 / +2,328 | +1,703 / +1,615 |
| C held-back level (+18.32) | +1,418 / +751 | +122 / -52 | +229 / +83 | +564 / +266 | +19 / -110 |
| D half the edge (+23.15) | +1,714 / +1,091 | +294 / +126 | +355 / +213 | +751 / +478 | +122 / +1 |
| E no edge, 1-point cost (-2.00) | +289 / -627 | -451 / -660 | -208 / -380 | -85 / -517 | -230 / -404 |
| F no edge, 2.5 points (-5.00) | +141 / -811 | -510 / -724 | -256 / -431 | -159 / -616 | -250 / -431 |

Behind the Direct 50K column (paid to the trader over three years / accounts bought / paid per account): A 11,671 / 5.5 / 2,107;
C 6,889 / 8.4 / 816; E 4,487 / 11.6 / 387. Pro 50K (paid / evaluations bought / per evaluation): A 6,347 / 9.0 / 702; C 2,467 / 12.2 / 202;
E 1,155 / 14.6 / 79. The other LucidDirect cushions on the 50K, world A / C / E at the low price: 0.5x +3,721 / +1,786 / +653;
1.5x +2,944 / +1,113 / +4.

**The coin-flip test (set before the numbers).** LucidDirect 50K FAILS it at the low price: a trader with no edge who pays costs nets
+289 dollars a year (an account is worth about 387 to a coin flip; it loses 627 a year at the list price of 549). Every other plan passes:
Pro 50K -451, Flex 50K -208, Direct 150K -85 (barely), Pro 150K -230, Flex 150K -218. As said before the numbers, the cost fix is small
(387 a no-edge account against 414 before).

**What this says, and what it does not.**
- No figure for LucidDirect 50K is to be trusted until Lucid's real rules and prices are confirmed: as I read the help pages, a cheap
  account pays out to anyone, which usually means a rule is missing from my reading (what must stay after a payout, a consistency or
  minimum-days rule, a fee). The big Direct numbers are partly the plan's rules, not the trade.
- On the plans that pass the test (the evaluation route), what the strong open nets depends almost entirely on which strong open shows
  up: at its 2016-2025 level about +1,100 to +1,600 a year a seat on a 50K; at the level of its held-back read about zero (+122 to -52
  on Pro, +229 to +83 on Flex). The model cannot tell which is true; that is what the 40 to 60 live Sim1 trades with measured costs are for.
- Above a coin flip on the same plan and price, the strong open adds about 3,000 a year a seat at its history level and about 1,100 at its
  held-back level (Direct 50K, low price); on Pro 50K about 2,000 and about 570.
- Limits: the worlds differ only by a constant shift of every trade (the shape of the results is history's); earnings are in-sample for
  A, B and D; prices are third-party snapshots that disagree; rules unconfirmed; one seat, one micro.
- **Closed.** No other cushion, rule reading, world or arm. The nets are redone only with the user's real prices and confirmed rules.
