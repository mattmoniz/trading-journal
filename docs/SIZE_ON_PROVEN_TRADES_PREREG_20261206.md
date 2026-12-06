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

(none yet)
