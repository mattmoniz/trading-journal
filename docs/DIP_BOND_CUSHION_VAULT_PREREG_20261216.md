# Row 612: buy after a flight to safety (stocks down hard, bonds up): the ONE look at 2010-2016 (FROZEN before the look)

**The user, 2026-12-16 ~12:40:** "Yes, and tell me how we use it". This was the answer to: "Do you want me to spend the one look at 2010-2016 on this buy-after-a-flight-to-safety lead?"

**Where the lead came from:**
- It is the control arm of row 611 (look 1644, described after the run, post-hoc), on 2016-09..2025-05.
- NQ made +0.161 own-sigma a session net (CI90 +0.057..+0.266, 390 sessions, 146 signal days). ES made +0.134.

**Mechanism (stated after seeing it, so it carries no weight on its own):**
- A stock drop with bonds bid is a risk-off scare, not a forced liquidation: the cushion works and nobody is forced to sell more.
- The dip is then bought back over the next sessions.
- When bonds fall too (row 611's signal) the same buy made about nothing.

## 1. Rule (identical to the row 611 control arm; `scripts/edge_plan/stock_bond_selloff.py` function `lead`)

- **SIGNAL day t:**
  - the ES daily return (15:59 ET mark to mark) is at or below minus one of its own standard deviations over the prior 60 sessions (needs 40 or more; causal);
  - AND the ZN daily return (14:59 ET mark to mark) is above zero.
  - Known at 16:00 ET.
- **STATE:** sessions t+1, t+2, t+3 (one position a session).
- **Trade:** LONG from the session open (18:00 ET) to the 15:59 mark. One MNQ (NQ) and one MES (ES).
- **Excluded sessions:** roll, thin-front, early-close and missing-mark sessions.
- **Cost:** 6 ticks NQ, 3 ticks ES.
- **Unit:** x = the session return divided by the market's own prior-60-session standard deviation of daily returns, minus the cost in the same unit.

## 2. Window

- **VAULT:** 2010-03-11..2016-09-08 (the daily panel with `allow=('vault',)`). Signals start once 60 sessions of history exist.
- **One look.**
- **Not pristine:** rows 296, 352, 404 and others have read these years for other rules. Row 404 idea 5 (buy after any big down close) lost on them. The bond condition is the only new element.

## 3. Tests (2: NQ, ES; Holm, alpha 0.05), verdict words fixed now

- (a) mean x > 0: one-sided stationary-bootstrap p, Holm over the 2;
- (b) circular-shift placebo p <= 0.05 (the same number and clustering of long sessions at random times: this is the "beats being long on any day" check);
- (c) both halves > 0 (split at 2013-06-10).

**Verdicts:**
- **CONFIRMED** = (a), (b) and (c) on NQ (the judged market). ES is reported beside.
- **LEAN** = NQ mean > 0 with unadjusted p <= 0.10 and (c).
- **NOT CONFIRMED** = anything else.

**Odds, stated before the look:**
- About 280 state sessions are expected; the standard error is about 0.075.
- At the full 2016-25 size (0.16) a pass is about 4 in 10; at half size, about 1 in 7.
- Told to the user: about 1 in 3.

## 4. Shown beside (not counted)

- The same buy after both-down days, and all other sessions.
- t+1 / t+2 / t+3 separately; years.
- Context splits (VIX9D against VIX from 2011; signal-day volume), described only.

## 5. After

- **CONFIRMED** -> forward paper log + a Sim1 seat DESIGN for the user (three-phase; orders only on the user's word; never the prop account from this).
- **LEAN** -> paper log only.
- **NOT CONFIRMED** -> parked; the paper log still runs (user rule 12-13).

Family / claim: `dip_bond_cushion_vault_20261216`.

## 6. Before the look (12:44 ET)

- **Rehearsal (look 1645):** the spend's code path on 2016-25 reproduced look 1644 exactly (NQ +0.1609 on 390 sessions; ES +0.1344).
- **Independent review-only pass (Sonnet):** NO BLOCKING ISSUES. Lookahead, rule fidelity, window bounds, placebo alignment, the Holm direction and the guards were all OK.
- **Its notes:**
  - The warm-up needs 40 prior sessions (the code's minimum) where section 2 says 60. The code stands: it is the same rule as the rehearsal.
  - A crash between the read and the result file would leave no file guard. The ledger look is logged first, so a spend stays visible.
  - An excluded session inside t+1..t+3 is dropped, not replaced.
- **Unverified item closed by Claude:** the roll / thin_front / ret_break columns are bool with 0 gaps in the 2010-2016 panel (types and counts only, no outcomes).
- **The user's word:** "Yes, and tell me how we use it" (~12:40).

## 7. Result (12:44 ET)

VAULT LOOK 12:44 (look 1647, the one look, spent on the user's 'Yes'; review-only pass clean, rehearsal equal): **NOT CONFIRMED.** 2010-03..2016-09, 181 signal days, 455 long sessions: NQ +0.025 own-sigma a session net (p 0.33, CI90 -0.074..+0.127, placebo 0.32, halves +0.039 / +0.011, winners 51%, without best 5 -0.012; 2016-25 was +0.161); ES +0.064 (p 0.16, Holm 0.32, placebo 0.045, halves +0.102 / +0.028). Other sessions NQ +0.004 / ES -0.033; after both-down +0.035 / +0.037 (no separation by the bond leg on these years). Same pattern as rows 350 / 352 / 404: a 2016-25 lead that shrinks to near nothing on 2010-2016. Parked; forward paper log owed (prereg section 5).

Usage description on the read years (look 1646, 2016-25, before cost): NQ whole session +0.176 = night 18:00-09:30 +0.061 + cash 09:30-15:59 +0.115; worst point inside a session median -0.67 sigma, worst tenth -2.25 sigma, worst sessions -4.5 sigma (about -$4,700 on one MNQ at the 2026-12-15 size): not holdable on the prop account without a stop even had it confirmed.

## 8. Amendment (12:55 ET): no paper log

The user, asked whether to build the forward paper log: "I feel like I got the impression that it wasn't worth it. because there was nothing there". Section 5's "the paper log still runs" is withdrawn on the user's word. Row 612 is parked with no forward log; the cash-hours / first-session description stays a description.
