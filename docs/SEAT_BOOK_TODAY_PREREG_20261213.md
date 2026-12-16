# The whole seat book at today's range with range-scaled stops: plan (register row 509)

**Frozen 2026-12-13 23:24 ET, before any figure of the four-seat book was computed.** Family / claim `seat_book_today_20261213`. Script `scripts/edge_plan/seat_book_today.py`. Described only: **0 counted tests**. In-sample years only; nothing after 2025-05-16 is read.

## 1. Why

- The prop mirror on Sim1 (strong open, the close rule, the opening-range break) carries a fixed 200-dollar stop cap per trade. At today's range that cap benches strong open (stop about 445 dollars on MNQ) and the close rule (about 267) on every event, and the opening-range break on almost all of its trades (row 508: 0.5% keep a 200-dollar risk on MNQ). Found and told to the user 2026-12-13; cv-145.
- Row 508 named this as its next step: the same replay with strong open and the close rule once their caps let them fire.
- The user lifted the 200-dollar cap for the trend seat ('Wire it in with the optimal stop'). The open question for the challenge is what the other three seats would add, on paper, if their stops were range-scaled too: more edge, or only more swing against the 2,000-dollar limit.

## 2. Data (in-sample only)

- Sessions: the 2,132 sessions of row 508 (`scratch/edge_plan/combined_book_nb_oob/sessions.parquet`, 2016-10-10..2025-05-05), NQ.
- **Trend seat (NB)** and **opening-range break (OOB, every trade, no cap)**: row 508's per-session points under its pair rule (`nb_pts_rule`, `oob_pts_rule`, trade counts), read from that file. Nothing is recomputed for these two.
- **Strong open (SO)**: `context_exits.trades(X)` rows `setup == 'SO'` re-walked with `context_exits.walk` (stop and target 0.25 x the book's ADR20 from the entry, out after 120 bars), gross points; the walk must reproduce each row's saved `book` points first (parity count printed).
- **Close rule (VCC)**: side from `vol_control_held.rule(E, Bn, '2016-10-01', '2025-05-16')` loaded exactly as its `check()` stage does (ES with `held=False`); points = side x `last10` x `adr` from `vol_control_selling.windows` (the rule's own inputs); the rule's own summary must reproduce look 1086 first (the `check()` comparison). Its 0.15 x ADR20 stop inside the last ten minutes is not modelled (count printed of sessions where the ten-minute move against the side exceeded 0.15 ADR20).
- A session where a seat has no trade counts as zero for that seat. The close rule needs about six months of warm-up, so its first sessions are zeros (count printed).

## 3. One dollar basis

- Today's dollars per session and seat = points x (today's cash-hours ADR20 / that session's cash-hours ADR20) x 2 dollars a point, minus the per-trade cost, with row 508's own conversion (same reference value `rth_adr20_next` = 651.2 and the same `adr` column), so the NB and OOB series reproduce row 508's `today` figures exactly (printed check, to the cent).
- One micro (1 MNQ) per seat. A second line shows the whole book at 2 MNQ per seat (dollars and costs doubled).

## 4. The busy rule across seats (first holder keeps, an opposite-side arrival is skipped, the same side stacks)

- NB and OOB already carry row 508's exact pair rule.
- SO enters before the first trend check, so it never yields.
- Approximation for the rest, printed with its counts: an NB leg or an OOB trade that starts while SO holds the opposite side is dropped; a VCC trade (enters 15:50) is dropped when NB, OOB or SO holds the opposite side at 15:50. A dropped NB leg is not re-tried at the next check (the real seat would look again). The book is reported both ways: plain sum of the four seats, and with these drops; the gap between the two bounds the approximation.

## 5. What is reported (described, in-sample)

- Per seat: sessions with a trade, mean dollars a session over all 2,132 sessions (today's dollars), HAC t, first half / second half, standard deviation, worst session.
- Correlation of session dollars between every pair of seats; share of sessions with two or more seats open on the same side at once.
- Books: NB alone; the three mirror seats without NB (caps lifted); all four. For each: mean, sd, worst session, deepest fall, and the 63-session evaluation race (pass / fail / undecided; `noise_band_prop.race`, target 3,000, limit 2,000), three ways: as measured; every seat's average cut to a quarter (row 508's method, applied per seat); no edge (every seat's average removed).
- The same race lines for each single mirror seat added to NB alone (NB + SO, NB + VCC, NB + OOB).

## 6. Fixed reading rule (set before the numbers)

- Lifting a seat's cap is **supported on paper** only if adding that seat (1 MNQ, range-scaled stop) to NB alone raises the pass share in BOTH the as-measured and the quarter rows, and in both rows the pass share rises by more than the fail share rises.
- Otherwise: **not supported**; the seat stays capped on the mirror (benched at this range) or is offered on the S&P micro instead, the user's call.
- Either way nothing is changed on Sim1 from this replay: caps and seats are the user's decisions. In-sample, the years these rules were built on; the fresh-months reads of these seats were weaker (rows 358, 400, 502).

## 7. Result

Appended 2026-12-13 23:31 ET. ONE run (`scripts/edge_plan/seat_book_today.py run`, look 1404; self-test 24 of 24 first). The script was built by a Sonnet (medium) worker and read line by line by Claude; the key book figures were re-derived by a separate short script from the saved per-session file (`scratch/edge_plan/seat_book_today/sessions.parquet`) and agree. In-sample, described, 0 counted tests: 2,132 sessions 2016-10-10..2025-05-05, 1 MNQ a seat, today's dollars at the cash-hours ADR20 of 651.2, 2 dollars a round trip.

- **Reproduction gates, all PASS.** Trend seat alone 45.2619 = 45.2619 and opening-range seat alone 14.0339 = 14.0339 and their busy book 58.9796 = 58.9796 against row 508's saved result; the 1,940 trend legs sum to the saved sessions (largest gap 0); the strong-open walk matches 888 of 888 stored trades (3 rows outside the window dropped); the close rule has 813 = 813 trades against look 1086 (dollar gap 0.020).
- **Counts.** Trend legs 1,940; strong-open trades 888; close-rule trades 801 (133 leading sessions before its first eligible day); opening-range trades 543. Busy drops: trend legs 0, opening-range 11 (they summed to -690 dollars), close rule 158 (they summed to +4,153 dollars).
- **Per seat (mean dollars a session over all 2,132 sessions; t; first half / second half; sd; worst session).** Trend +45.06 (t 5.45; +47.42 / +42.71; sd 430; worst -1,081). Strong open +17.22 (t 3.56; +13.22 / +21.21; sd 227; worst -536). Close rule +7.49 (t 2.77; +5.03 / +9.94; sd 125; worst -1,365 on 2020-02-28; with the busy drops +5.54). Opening-range break +13.92 (t 2.17; +14.48 / +13.36; sd 307; worst -1,357).
- **How they move together.** Trend with strong open +0.277; trend with the opening-range break +0.231; strong open with the opening-range break +0.124; the close rule about 0 with all three (-0.004, -0.011, -0.016). Two or more seats were open on the same side on 36% of sessions.
- **Books, 63-session evaluation race (pass % / fail %): as measured | every seat's average cut to a quarter | no edge.**
  - Trend seat alone: 49.9 / 35.9 | 26.1 / 63.0 | 21.3 / 70.0 (worst session -1,081, deepest fall 4,444).
  - The three mirror seats without the trend seat (caps lifted): mean +38.6, sd 420, worst -1,743, deepest fall 7,440: 48.9 / 43.3 | 31.0 / 59.9 | 25.4 / 66.1.
  - All four: mean +83.7 (with drops +82.1), sd 690, worst -2,398 (2017-10-19; one session beyond the whole 2,000-dollar limit), deepest fall 10,791: 56.0 / 43.8 | 31.9 / 67.8 | 24.7 / 75.1 (with drops 55.2 / 44.5).
  - Trend + strong open: 54.7 / 43.0 | 29.5 / 68.7.
  - Trend + close rule: 56.0 / 33.6 | 29.6 / 61.3 (with drops 54.4 / 35.4 | 29.3 / 61.5).
  - Trend + opening-range break: 50.2 / 47.6 | 29.9 / 67.9.
  - All four at 2 MNQ a seat: 49.0 / 51.0.
- **The fixed reading rule (section 6).**
  - Strong open: **NOT SUPPORTED** (pass +4.7 points but fail +7.1; quarter row pass +3.5, fail +5.8).
  - Close rule: **SUPPORTED ON PAPER** (with drops: pass +4.4, fail -0.5; quarter row pass +3.3, fail -1.5; plain: pass +6.0, fail -2.3).
  - Opening-range break: **NOT SUPPORTED** (pass +0.3, fail +11.8).
  - All three added together: **NOT SUPPORTED** (pass +5.3, fail +8.7).
- **What it means.** Against a 2,000-dollar limit, a seat helps only if its money arrives on different days from the trend seat's. Strong open and the opening-range break make their money on the same kind of day the trend seat does (they move together, +0.28 and +0.23), so they add more swing than they add pass odds. The close rule trades the last ten minutes and is unrelated to the other three (about 0), so its small edge adds cleanly: it is the only seat whose cap lift the frozen rule supports.
- **Limits.** In-sample, the years these rules were built on; the fresh-months reads were weaker (close rule row 400: NQ +19.25 a trade on 148, p 0.086, not clear; S&P micro +13.4 a trade, p 0.035, gain bunched in 2026-06..12). The close rule's own 0.15 stop is NOT modelled here: 57 sessions had an adverse ten-minute move beyond it, and its worst session (-1,365 in today's dollars, 2020-02-28, a range 4.25 times today's) is an unstopped figure; 45 sessions lost more than 267 dollars and 57 made more than 267. The no-edge row says a book of seats with no edge fails more often the more seats it has (70 -> 75%).
- **Decisions made in the audit (recorded, not hidden).** The close rule's points use its own range, then the one cash-hours dollar factor (kept as built). The three-mirror-seat book uses row 508's pair-rule series for the opening-range break (1 trade yields to the trend seat). The 0.15 stop is not modelled (above).
- **Addendum 2026-12-14 01:22 ET (look 1406, described, same saved sessions; the close rule's NQ series rescaled, so the S&P micro line is an approximation):** how much close rule beside the trend seat, pass / fail as measured (quarter edge): trend alone 49.9 / 35.9 (26.1 / 63.0); + 0.45x, about one S&P micro: 51.6 / 35.6 (27.8 / 61.7); + 1x, one MNQ: 53.9 / 36.1 (29.5 / 61.8); + 1.45x, both: 56.0 / 35.9 (30.9 / 61.6); + 2x: 57.4 / 36.3 (32.6 / 61.6); + 3x: 57.4 / 39.6. The pass share rises to about 2x with the fail share flat; the S&P micro alone adds little. Worst-session figures in this table are unstopped and not used.
- **Nothing changes on Sim1 from this replay.** Caps and seats are the user's call: flagged as decision `close_rule_seat_cap_at_todays_range_20261213`.
- **Next step tree.** If the user lifts the close-rule cap (or moves it to the S&P micro): its forward Sim1 fills judge it on the seat's own pay bar (40-60 live trades). If they leave it benched: it keeps logging its events and returns on its own when the full-session ADR20 falls under about 667 points. Strong open and the opening-range break: no cap change proposed; they stay on their present rules.

## 8. Addendum 2, written 2026-12-14 01:44 ET BEFORE its look (described, in-sample, 0 counted tests; script `scripts/edge_plan/seat_book_plans.py`)
Two planning questions for the challenge, on the same saved per-session dollars as look 1404 (with drops). No new price data. Both worlds are shown every time: the edge as measured, and a quarter of each seat's edge (the level the trend rule showed on its fresh months).
- **A. One seat per evaluation account.** Each seat alone on its own 50K evaluation at 1 / 2 / 3 / 4 / 6 / 8 contracts: pass / fail / undecided in 63 sessions. For each seat the contract count with the best as-measured pass odds is kept (an in-sample pick, said so). Then the chance that AT LEAST ONE account passes inside 63 sessions for the sets {trend, close rule}, {trend, close rule, strong open} and all four, drawn with the SAME session blocks on every account so the seats keep their real day-to-day link. Beside it: the same seats on one account (row 509).
  - Reading rule, fixed now: splitting is "worth putting to the user" if, at a quarter of the edge, the two-account set beats the best one-account figure by 10 points or more.
  - Not known and not assumed: whether the firm allows several evaluations run with different rules at once; each account costs its own fee. Nothing here is a hedge between accounts (every account trades a rule with a positive measured mean).
- **B. A size plan by where the account stands, on ONE account.** Each session the plan picks trend contracts (0 to 3) and close-rule contracts (0 to 3) from the balance, the best end-of-day balance so far and the sessions left, to make "pass inside 63 sessions" as likely as possible. Fitted by backward induction on the as-measured pairs of (trend, close rule) session dollars drawn independently; then scored with the usual block race (streaks kept) in both worlds; the plan fitted at a quarter of the edge is scored the same way. Compared with the fixed one trend + one close rule.
  - Parity first: the plan runner with a fixed (1, 0) and a fixed (1, 1) plan must reproduce looks 1404 / 1406 (49.9 / 35.9 and 53.9 / 36.1).
  - Reading rule, fixed now: a plan is "worth using" if it lifts the pass odds by 5 points or more in BOTH worlds over the fixed 1 + 1 and raises the fail odds by no more than 5 points in either.
  - Said before the look: such a plan mostly buys speed with risk near the deadline; the three-month deadline is the challenge's own, the evaluation itself has none that we know of.

### 8a. Three checks on addendum 2, written after its first numbers were seen and BEFORE these are run (script `scripts/edge_plan/seat_book_plans_check.py`; described, 0 counted tests)
The first numbers (look 1408) showed large gains from several accounts and from a size plan. Before they are believed or shown as a result:
1. **A third world with NO edge** (each seat's sessions minus their own mean). Large bets on an account with a fixed fail line pass a fair share of the time on luck alone. Every figure of A and B is recomputed with no edge, so the part that is luck and the part that is edge can be told apart. The plan is also fitted on the no-edge world.
2. **A second derivation of "at least one account passes"** with separate code (its own race loop, a different seed, 10,000 paths): it must land within about one point of look 1408.
3. **The plan on sessions it was not fitted on:** fitted on the first half of the sessions and scored on paths drawn from the second half, and the other way round, against the fixed one trend + one close rule on the same paths.
Reading added now: a gain counts as coming from the EDGE only to the extent it exceeds the same arrangement's no-edge figure.


### 8b. Result of addendum 2 and its three checks (written 2026-12-14 02:05 ET; looks 1408 and 1411; described, in-sample, 0 counted tests)
Outputs: `scratch/edge_plan/seat_book_today/plans.json`, `plans_check.json` (+ the two stdout files). Self-test 11 of 11. Parity exact: the plan runner with a fixed (1, 0) and (1, 1) plan gives 49.9 / 35.9 / 14.2 and 53.9 / 36.1 / 10.1, the same as `run_path`. The separate race in the check script equals `run_path` on the same paths; its fresh-seed, 10,000-path figures land within a point of look 1408 (74.9 / 86.2 / 92.2 against 75.7 / 86.7 / 92.3 as measured; 56.4 / 72.9 / 82.7 against 57.8 / 73.0 / 82.5 at a quarter).

**A. One seat per evaluation account** (pass / fail / undecided inside 63 sessions).

| Seat alone | Contracts kept (in-sample pick) | Edge as measured | A quarter of it | NO edge |
|---|---|---|---|---|
| Trend | 1 | 49.9 / 35.9 / 14.2 | 26.1 / 63.0 / 11.0 | 20.2 / 70.7 / 9.2 |
| Strong open | 8 | 49.7 / 50.3 / 0.0 | 38.5 / 61.5 / 0.0 | 37.0 / 63.0 / 0.0 |
| Close rule | 8 | 51.3 / 47.3 / 1.4 | 42.2 / 57.2 / 0.6 | 38.0 / 61.6 / 0.4 |
| Opening-range break | 8 | 44.5 / 55.5 / 0.0 | 39.0 / 61.0 / 0.0 | 37.4 / 62.6 / 0.0 |

| At least one account passes | Edge as measured | A quarter of it | NO edge |
|---|---|---|---|
| Trend + close rule, kept sizes | 75.7 (check 74.9) | 57.8 (check 56.4) | 50.8 |
| + strong open, kept sizes | 86.7 (86.2) | 73.0 (72.9) | 69.0 |
| All four, kept sizes | 92.3 (92.2) | 82.5 (82.7) | 79.9 |
| Trend + close rule, ONE contract each | 49.9 | 25.7 | 20.2 |
| + strong open, ONE contract each | 58.7 | 32.3 | 25.9 |
| All four, ONE contract each | 66.5 | 41.8 | 35.4 |
| For comparison, ONE account, one trend + one close rule | 53.9 | 28.3 to 29.5 | 22.2 to 23.5 |

- **Frozen reading rule A: MET** (at a quarter of the edge the two-account set gives 56.4 to 57.8 against the best one-account figure of 31.6: more than 10 points).
- **The reading added in 8a cuts it down.** The same two accounts with NO edge pass at least once 50.8% of the time. So of the 56.4 at a quarter, about 6 points come from the edge and about 50 from the size of the bets: eight contracts against a 2,000-dollar limit is close to a coin toss whatever the rule is (37 to 38% a pass with no edge at all). At one contract each, the two-account set is no better than one account (25.7 against 28.3 to 29.5).
- **What it is.** Several accounts at big size raise the chance that SOME account passes, and they do it with or without an edge (four coin-toss accounts: about 80%). A pass bought this way says nothing about the rule, and the funded account that follows has the same thin edge. It costs one fee per account, and (CORRECTED 2026-12-14 03:56 ET, see the correction under Claude's call) whether the firm allows several evaluations run this way is not known and not assumed.

**B. A size plan by where the account stands, ONE account** (trend 0 to 3 contracts, close rule 0 to 3; pass / fail / undecided).

| Scored in the world | Fixed 1 + 1 | Fixed 3 + 3 | Plan fitted as measured | Plan fitted at a quarter | Plan fitted on no edge |
|---|---|---|---|---|---|
| Edge as measured | 53.9 / 36.1 / 10.1 | 46.1 / 53.9 / 0.0 | 62.4 / 36.5 / 1.1 | 56.4 / 42.4 / 1.1 | 54.2 / 44.0 / 1.8 |
| A quarter of it | 29.5 / 61.8 / 8.8 | 30.9 / 69.2 / 0.0 | 38.9 / 60.5 / 0.5 | 39.9 / 59.0 / 1.1 | 37.8 / 61.0 / 1.2 |
| NO edge | 23.5 / 69.4 / 7.0 | 27.6 / 72.4 / 0.0 | 31.3 / 68.1 / 0.6 | 33.4 / 65.8 / 0.8 | 33.1 / 65.7 / 1.1 |

- Across halves (plan fitted on one half of the sessions, scored on paths from the other; fixed 1 + 1 on the same paths): as measured 57.9 / 31.6 -> 64.8 / 34.1 and 51.1 / 39.4 -> 58.5 / 40.4; at a quarter 29.3 / 58.8 -> 38.3 / 61.0 and 30.1 / 63.2 -> 35.9 / 62.8. The lift holds on sessions the plan was not fitted on.
- Shape of the plan fitted as measured: one trend + one close rule almost everywhere (average 0.96 and 1.14 contracts); the close rule only when about 1,500 down from the best balance; the maximum 3 + 3 when about 1,900 down (one bad session from failing), and bigger sizes as session 63 nears.
- **Frozen reading rule B: MET** (plan fitted as measured: pass +8.5 as measured and +9.4 at a quarter over the fixed 1 + 1; fail +0.4 and -1.3).
- **The reading added in 8a cuts it down.** With NO edge the same plan lifts the pass odds by the same amount (23.5 -> 31.3). Pass odds above the no-edge figure, the part that is edge: fixed 1 + 1 30.4 points as measured and 6.0 at a quarter; the plan 31.1 and 7.6. So the plan adds about 1 to 2 points of edge and 8 points of luck. Where the luck comes from: the fixed plan leaves 9 to 10% of accounts undecided at session 63; the plan turns nearly all of them into a pass or a fail by betting bigger near the deadline and when the account is nearly lost.
- **What it is.** It buys speed with risk, as said before the look. The 63-session deadline is the challenge's own; the evaluation has none that we know of, and an account still alive at session 63 with a real edge is worth more left alone than gambled.

**Claude's call (the user: "Its your challenge").** Neither is used. One account, one contract a seat, as approved. Reasons: (1) both gains are there with no edge at all, so they are not edge; (2) the size plan needs 2 to 3 contracts a seat and the seats run 1; (3) several accounts cost fees and, as drawn, can break a firm rule (correction below). Kept on file as the honest map of how a "pass" can be bought: decision `eval_several_accounts_or_size_plan_20261214` (LOW) records it for the user, with this default.

**CORRECTION 2026-12-14 03:56 ET (the firm's rules were on file; section 4's 'not known and not assumed' and the line above were incomplete).** The help pages read on 2026-12-06 (memory `reference_prop_account_rules_20261102.md`; read from the firm's help centre, not confirmed by the user) say: up to 10 active evaluations per household; trade copiers allowed; **hedging is prohibited, including across one user's own accounts** (no long in one account and short in another, in the same contract or correlated ones). Tables A and B put a DIFFERENT seat on each account. On a day when the trend seat is short and the close rule or strong open is long, two of the user's accounts would hold opposite positions in the same index: that is the prohibited pattern, whatever the intent. So the several-accounts plan is not only bet size, it can breach a firm rule as drawn. The only compliant forms are the same seat copied to every account (which at one contract each gains nothing, table A's bottom rows) or seats that can never be opposite at the same time. The numbers in tables A and B stand as arithmetic; the reading 'neither is used' is strengthened. Decision `eval_several_accounts_or_size_plan_20261214` carries the same correction.
- **Limits.** In-sample sessions (the years the rules were built on); contract picks are in-sample; the close rule's 0.15 stop is not modelled (section 7); the "quarter" world is one assumption about how much of the edge is real, not a measurement.
- **Next step tree.** If the user wants the several-account route: read the firm's rule on simultaneous evaluations and the fee first, then judge it on net dollars (row 347's method), not pass odds. If a real edge shows on the forward months (trend seat's Sim1 fills at its pay bar): rerun B's table with the forward mean in place of the quarter world. Otherwise nothing changes.
