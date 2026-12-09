# The closing-auction minute: does the 15:50 jolt in the stocks say where NQ / ES finish? (register row 409; family / claim `breadth_close_auction_20261209`)

The user, 2026-12-09: "I downloaded a lot of data for you to decipher ... Let's find some edge, baby. Any edge, entry, exit, hang onto a
trade something, some mathematical concept that works for us." Written BEFORE any outcome is read. Script
`scripts/edge_plan/breadth_close_auction.py`.

## Mechanism (why here)
Row 407 found breadth is a mirror of NQ, with one exception: the open, where the information starts in the stock market (the opening
auction). The other time that is true is the close: at 15:50 ET the exchanges publish the closing-auction imbalances, and the orders
behind them must trade by 16:00. Row 407's grid stopped at 15:35, so this window was never asked. Outcome-blind check (breadth only): the
NYSE TICK's minute-to-minute change at 15:50 is 1.2-1.5 times its 15:41-15:47 level in every year 2016-2025 (and at 15:45 in 2016-2018);
the Nasdaq TICK shows no such jolt. Entry is 60 seconds after the publication and the hold is 9 minutes: not a speed trade.
Not the same as row 361 (the day's direction into the last ten minutes) or row 400 (volatility-control selling, known the night before).

## Hypotheses (pre-specified)
- H1: the NYSE TICK jolt in the 15:50 minute (its minute average minus the average of 15:45-15:49, as a robust z against the same minute
  of the prior 20 sessions) -> NQ from the 15:51 open to the 15:59 close, in ADR20, after NQ's own 15:50-minute return, its 15:45-15:49
  return and its day return.
- H2 (the plain baseline, same pass): NQ's OWN 15:50-minute return (same z) -> the same outcome, after the 15:45-15:49 and day returns.
- H3: H1's reading -> ES.
Two-sided at discovery (drift with the imbalance, or a snap back, are both possible).

## Method
- Discovery half 2016-10-03..2020-12-31 (full cash sessions only), one row a day: 72 cells shown (event minutes 15:45 / 15:50 / 15:55,
  placebo minutes 15:30 / 15:35 / 15:40 with no publication, readings NYSE jolt / Nasdaq jolt / own, NQ / ES, raw / controlled). Slope
  with a heteroskedasticity-robust t.
- Freeze (mechanical): a pre-specified cell is frozen only if |t| >= 2.5 on the discovery half and both parts (split 2019-01-01) have its
  sign with |t| >= 1. Only H1 / H2 / H3 can be frozen; the other cells are context (do the placebo minutes look the same?).
- Confirmation: ONE look at 2021-01-01..2025-05-16, one-sided in the frozen sign, Holm over the frozen cells at 0.05, a 2,000-permutation
  different-session placebo (p < 0.05) and both parts (split 2023-03-01) the same sign. `confirm --dry` must reproduce discovery first.
- Dollars (descriptive): |z| >= 1, one MNQ, 4 dollars a round trip, with the total without its five best trades and by year.

## Power and odds, before the look
About 1,045 discovery and 1,100 confirmation sessions. Detectable correlation at 80% power (one-sided 0.05): about 0.075. To clear costs
at |z| >= 1 the link must be about 0.10 or more. My odds that a cell freezes AND confirms at a size worth trading: about 15%
(the imbalance feed itself is public at 15:50 and fast traders read it directly; what is left a minute later may be small). If nothing
freezes on the discovery half, the 2021-2025 half is NOT read.

## Next-step tree
- PASS: paper log from the next session beside the volatility-control close seat (same window), counts only; then a Sim1 proposal to the
  user. Check first whether it and the volatility-control side agree or conflict.
- LEAN (right sign, p <= 0.05 uncorrected, misses Holm or a part): WATCH bar, paper log only (the user's two bars, 2026-12-09).
- FAIL / nothing frozen: NOT SHOWN with numbers; autopsy = the placebo-minute table (is 15:50 different from 15:35 at all?).
Globex: does not apply (the auction is a cash-session event; hr-002 recorded).

## Discovery result and FREEZE (look 1119, 2016-10-03..2020-12-31, 1,059 sessions; candidates.json sha256 `717d6ea549e86f0d6450cb39ea29befce94051ff536b360aba147f2379387af9`)
- H1 (NYSE TICK jolt at 15:50 -> NQ): t +0.35 (parts +0.22 / -0.23). NOT frozen. H3 (-> ES): t -0.53. NOT frozen. The Nasdaq jolt: +1.78.
  After NQ's own reaction is counted, the stocks' jolt adds nothing.
- H2 (NQ's OWN 15:50-minute return -> 15:51 open to 15:59 close): t +3.12 (parts +1.89 / +2.43), ES +3.23; to the 15:54 close +2.74.
  FROZEN, sign +, the only candidate (Holm over 1).
- The fingerprint: the same own-return reading at the placebo minutes gives +1.76 (15:30), -0.04 (15:35), +0.86 (15:40), +0.84 (15:55);
  at 15:45 (the NYSE publication minute before 2019) +2.57. The continuation sits on the publication minutes.
- Dollars on the discovery half (descriptive, |z| >= 1, one MNQ, 4 dollars): 389 trades, +2.69 a trade, median -2.50, winners 43%, without
  the five best trades +217 in total; by year 2016 -1.4, 2017 -2.8, 2018 +3.4, 2019 -4.4, 2020 +17.1. The link is there in day-range units
  but at 2016-2019 ranges nine minutes barely cover the cost. `confirm --dry` reproduced t +3.1236 exactly (look 1120).

## Result: the ONE confirmation look (look 1121, 2021-01-01..2025-05-16, 1,091 sessions; Holm over 1)
H2, NQ's own 15:50-minute return -> the 15:51 open to the 15:59 close: **PASS.** t +4.05 (discovery +3.12; slope 0.0131 against 0.0114, no
shrinkage), one-sided p 0.00003, different-session placebo p 0.000, parts +4.51 (2021-01..2023-02) / +1.58 (2023-03..2025-05).
Rule |z| >= 1, one MNQ, 4 dollars (2 commission + 2 ticks each way): 407 trades (0.37 a session), +8.78 a trade, median +8.00, winners
58%, total +3,575, without the five best trades +2,360; by year 2021 +17.7, 2022 +7.0, 2023 -3.9, 2024 +13.0, 2025 +14.7 (34 trades).

Second method and diagnostics (`scripts/edge_plan/breadth_close_auction_recheck.py`, look 1122; raw bars, its own median / MAD, group
means, day bootstrap; descriptive):
- Reproduced: 408 trades, +8.86 a trade (one extra trade: the runner has no warm-up sessions before 2021-01-01), bootstrap 90% range
  +3.56..+14.27, p 0.0026; search half 389 trades, +2.69 (identical). Before cost 6.43 points a trade = 2.67% of the day range
  (search half 3.34 points = 2.16%). With 5 dollars cost: +7.86.
- Dose-response (points to the close by the size of the 15:50 move): z <= -2: -3.7; -2..-1: -5.3; middle: +0.4; 1..2: +6.6; z >= 2: +12.1.
- Not a speed effect: the average signed move after entry builds through the hold (+0.8, +0.9, +1.8, +2.6, +2.9, +4.6, +5.1, +6.5, +6.4
  points at the closes of 15:51..15:59); entering a minute later (15:52 open) still pays +7.34. Leaving early does not pay: out at the
  15:54 close +1.20, at 15:57 +6.16.
- Only the publication minute: the same rule at 15:30 / 15:35 / 15:40 / 15:45 / 15:55 gives -0.27 / +1.15 / -4.09 / +0.55 / -0.15 a trade
  on 2021-2025. On 2016-2020 it paid at 15:45 (+4.44) and 15:50 (+2.69) and lost at the others: the NYSE TICK is jolted at 15:45 in
  2016-2018 as well.
- Longs +12.42 (197), shorts +5.54 (211). Thresholds 0.5 / 1 / 1.5 / 2: +4.12 / +8.86 / +9.01 / +10.92.
- Against the volatility-control close seat (same minutes): vol-control flat that day +8.91 (223 trades); same side +11.44 (108); against
  +5.12 (77). It does not depend on that seat.
- By year in % of the day range before cost: 2016 2.5, 2017 1.2, 2018 2.8, 2019 -0.1, 2020 5.1, 2021 6.4, 2022 1.9, 2023 -0.2, 2024 3.2,
  2025 2.0.
H1 / H3 (the stocks' jolt itself): NOT SHOWN on the discovery half, not read on 2021-2025. The breadth data located the minute; NQ's own
reaction in that minute carries the information.

NOT KNOWN: 2025-05-17..2026-12-08 (held back; needs the user's go; same statistic: about 78% to show at p <= 0.05 if the link is as strong
as on 2021-2025, 34% if it has halved, 5% if it is gone), live fills at 15:51:00 and 15:59:59, ES / MES (the ES own-return cell was not
pre-specified: t +3.23 on the discovery half only).

## Forward paper log (frozen 2026-12-09 before that session's 15:50 bar; `scripts/edge_plan/close_auction_forward.py` parity | log | read)
No orders. The frozen rule: NQ's own return in the 15:50 bar / ADR20 as a robust z against the same minute of the prior 20 full sessions;
z >= +1 LONG, z <= -1 SHORT, else no trade; in at the 15:51 open, out at the 15:59 close; one MNQ, 4 dollars. About 0.37 trades a session.
Wiring: `parity` against the runner's own panel on 2025-03-10..2025-05-16: 49 / 49 sessions equal (reading, side, points).
Counted from 2026-12-09; `log` by hand after each close prints COUNTS ONLY; a blind stream until a read.
Reads, odds first (per-trade strength 0.135 from 2021-2025; simulation, 200,000 runs; confirm / continue / fail):
| if the link is | 40 trades (about 5 months, tracking only) | 80 trades | 160 trades |
|---|---|---|---|
| as strong as 2021-2025 | 31% / 49% / 20% | 44% / 45% / 11% | 63% / 33% / 4% |
| half | 18% / 48% / 34% | 23% / 50% / 27% | 31% / 49% / 20% |
| gone | 9% / 41% / 50% | 9% / 41% / 50% | 9% / 41% / 50% |
CONFIRM (mean > 0 net, one-sided p <= 0.10, both halves positive): supports a Sim1 seat (the user's call). CONTINUE: log on. FAIL (mean <= 0
at a verdict read): park; autopsy = by year in range units, long against short, the 15:45 / 15:55 neighbours, a change in the publication time.
The paper log is slow by itself; the held-back look (the user's go) is the fast evidence.

## The held-back look (written and committed BEFORE the look; the user 2026-12-09: "And yes, take a look at the 19 months")
Runner `scripts/edge_plan/breadth_close_auction_held.py` (cover | check | spend | recheck). ONE look, never repeated.
- **Window, pinned:** 2025-05-17..2026-12-08 (the sealed year to 2026-06-14 plus the months after; the paper log starts 2026-12-09).
  Coverage counted WITHOUT reading a price: 388 sessions have the 09:30 / 15:45 / 15:50 / 15:51 / 15:59 bars, every month complete.
- **The one test:** H2 exactly as frozen. y = NQ 15:51 open to 15:59 close / ADR20 on x = NQ's own 15:50-minute return / ADR20 as a
  robust z (prior 20 full sessions, clipped at 6), controls = the 15:45-15:49 move and the day's move to 15:45, HC1 slope t, one-sided.
  Rows come from the paper log's builder (so the reading has its normal 20 prior sessions from the first day, as live would).
- **Verdict words, fixed now:** SHOWN = one-sided p <= 0.05 and the rule's net dollars a trade > 0 (abs z >= 1, one MNQ, 4 dollars).
  STATISTIC SHOWN, DOES NOT COVER COSTS = p <= 0.05 and net dollars <= 0. LEAN = slope > 0 and net dollars > 0, p > 0.05. NOT SHOWN = the rest.
- **Reported, not gated:** the different-session placebo p; the two parts (sealed year / months after); dollars a trade, median, winners,
  total, total without the five best, bootstrap 90% range; longs and shorts; by quarter; the second method (`recheck`: raw bars, its own
  range / median / MAD) with the dose-response, the path through the nine minutes and the 0.5 / 1 / 1.5 / 2 thresholds as DESCRIPTION.
  No other threshold, exit, minute or filter is tested on these months.
- **Odds, before the look.** On 388 sessions the expected t is 2.43 if the link is as strong as on 2021-2025 (78% to show), 1.21 if it
  has halved (34%), 0 if it is gone (5%). Claude's own blended guess: about 45%. Reasons: this program's history figures have usually
  kept a third to two thirds of their strength at the next read, and the yearly strength on 2021-2025 ran 6.4 / 1.9 / -0.2 / 3.2 / 2.0
  percent of the day range. The dollars-a-trade figure will be noisy (about 145 trades; roughly plus or minus 15 dollars at 90%): the
  verdict is the slope test, the dollars are the description.
- **Tree.** SHOWN: the Sim1 seat proposal (three phases: design critique, the build, a review-only pass; the user's call), the paper
  log runs on. LEAN: WATCH bar; the paper log runs to its reads; a Sim1 trial only as the user's explicit choice. NOT SHOWN or does not
  cover costs: no Sim1 seat; the paper log runs to its 80-trade read and is then judged; autopsy = quarter by quarter in range units,
  longs against shorts, the path, whether the publication time changed. Either way these months are SPENT for this family.
- **Ledger:** a SEALED look for 2025-05-17..2026-06-14 (tests 1) and an EXPLORE look for 2026-06-15..2026-12-08 (tests 0, the same read),
  as row 400 did.
- **Wiring (`check`, explore rows only, a separate command before the spend):** the builder's rows equal the row 409 runner's panel on
  all 1,091 sessions of 2021-01..2025-05 (outcome, both controls, ADR20: difference 0; the reading: difference 0 after the runner's
  first 20 sessions, which had no earlier sessions to refer to), and the runner's statistic on them is reproduced to the last digit
  (t 4.054037540969697, n 1,081, 407 trades, +8.7838 a trade). With the builder's own warm-up sessions the same half reads t +4.14,
  408 trades, +8.86 (equal to the second method of look 1122).

## Result of the held-back look (2025-05-17..2026-12-08; looks 1131 sealed year + 1132 months after; run 2026-12-09 about 09:06 ET)
Before the run: a review-only pass by a Sonnet agent (no held-back data; truncation and same-day perturbation tests on explore rows: no
lookahead; statistic and verdict logic match the frozen ones; SAFE TO SPEND yes). Its three safety notes were applied (print before the
result file exists, a 388-session guard before any outcome, the marker written after each ledger row) and `check` re-run as its own command.

**Verdict word (fixed before the look): LEAN. In plain words: NOT SHOWN at the bar; right sign, about break-even after costs.**
- The frozen slope: t +1.39 on 388 sessions, one-sided p 0.082 (needed 0.05); different-session placebo p 0.109; sealed year t +1.17,
  months after +0.84. The slope itself is 0.0072 against 0.0131 on 2021-2025: about 55% of it.
- The rule on one MNQ: 152 trades (0.39 a session), **+0.30 dollars a trade** (history +8.78), median +4.00, winners 51%, total +46,
  without the five best trades -1,082; bootstrap 90% range -12.2..+11.7. Before cost 2.15 points a trade = 0.79% of the day range
  (history 2.67%; the day range averaged 347 points here against about 240 on 2021-2025).
- By quarter (trades, dollars a trade): 2025Q2 11, +18.09; Q3 23, -7.63; Q4 21, -6.24; 2026Q1 26, +0.13; Q2 25, -1.84; Q3 27, +26.20;
  Q4 19, -26.92. Longs -8.05 (74), shorts +8.23 (78); on 2021-2025 it was longs +12.42, shorts +5.54.
- Second method (`recheck`: raw bars, its own range / median / MAD): the same 152 trades and +0.30 a trade, bootstrap p 0.49.
  DESCRIPTION ONLY: points to the close by the size of the 15:50 move: z <= -2: -8.7 (27 days); -2..-1: -4.8 (51); middle -1.2 (236);
  1..2: -4.8 (51, the wrong way); z >= 2: +4.2 (23). The path after entry no longer builds steadily (+1.6, +0.4, 0.0, -0.2, +3.5, +3.4,
  +2.5, +1.8, +2.2 points at the closes of 15:51..15:59); entering at 15:52 gives -3.00 a trade. By threshold 0.5 / 1 / 1.5 / 2:
  -0.73 / +0.30 / +4.94 (93 trades) / +9.22 (50). None of these was a test; no threshold is adopted from them.
- Against the odds written before the look (78% if as strong, 34% if halved, 5% if gone; blended guess 45%): the result sits where
  'about halved' would put it.

**What is true now.** The closing-minute continuation was real on 2021-01..2025-05 (history) and is weaker on the newest 19 months:
half the slope, a third of the move in range units, nothing after costs. By the tree: NO Sim1 seat. The paper log
(`close_auction_forward.py`) runs on to its 40 / 80 / 160-trade reads (WATCH bar). These months are SPENT for this family; nothing else
is tested on them.

**Autopsy items from the tree.** (1) Publication time: unchanged. NYSE's fact sheet (copyright 2024) has the MOC / LOC cutoff and the
significant-imbalance publication at 15:50; Nasdaq's crosses FAQ (copyright 2025) says it begins disseminating closing imbalance
information at 15:50 (every 10 seconds, every second from 15:55; MOC cutoff 15:55). The user's reading ('15:50 every day is the MOC
announcement') is right for both exchanges. (2) Longs against shorts: the long side lost here and carried 2021-2025. (3) The path: no
steady build. (4) Quarter by quarter: two good quarters, one bad, four flat or negative; no clean decay line.
