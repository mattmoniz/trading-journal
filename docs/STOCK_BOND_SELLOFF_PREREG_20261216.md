# Row 611: stocks and bonds fall together -> balanced / risk-parity funds forced to sell the next days (FROZEN before any outcome was read)

**The user, 2026-12-16 ~12:25:** "are there any that are not scheduled that we can anticipate? Like, is there ever a situation where ETF or a mutual fund needs to do something ... because of some market condition."

**Who is forced, and when:**
- Risk-parity, target-risk and balanced funds size their stock holding to the portfolio's volatility, and count on bonds to cushion stocks.
- A day when stocks AND bonds both fall is a loss with no cushion. Portfolio risk jumps, and the rules make them cut over the following sessions.
- Row 400 tested the stock-volatility version of this family (volatility-control funds, shown on history). This row adds the bond leg, which row 400 does not use.

## 1. Rule (daily panel `scripts/quant/panel.py`; script `scripts/edge_plan/stock_bond_selloff.py`)

- **Inputs on day t:**
  - ES daily return (15:59 ET mark to mark) and ZN daily return (14:59 ET mark to mark), each divided by its own standard deviation over the prior 60 sessions (needs 40 or more; causal).
  - z = the mean of the two.
- **SIGNAL day:** both returns negative AND z <= minus one standard deviation of z over the prior 60 sessions. No fixed cutoff (hr-003). Known at 16:00 ET on day t.
- **STATE:** sessions t+1, t+2 and t+3 after a signal day (one position a session, however many signals overlap).
- **Trade:** on a state session, SHORT from the session open (18:00 ET the evening before) to the 15:59 mark. One MES (ES) and one MNQ (NQ). Flat inside the session (prop-compatible).
- **Excluded sessions:** roll / contract-break sessions, thin-front sessions and early closes.
- **Cost:** 3 ticks ES, 6 ticks NQ a trade.
- **Unit:** the short's session return divided by the market's own prior-60-session standard deviation of daily returns (x). Dollars are quoted at today's price and volatility, before cost and after the real cost (cv-147).

## 2. Window

- **Read:** 2016-09-09..2025-05-16. These years are already heavily read for other ideas; this is a mechanism-first idea, not a mined one.
- **Not read:** the sealed year and 2026-06-15 onward.
- **Older history:** 2010-2016 needs the user's go per use, and is asked for ONLY on a pass.

## 3. Tests (2: ES, NQ; Holm, alpha 0.05)

- (a) mean x > 0, one-sided stationary-bootstrap p (`validate.stationary_boot_p`), Holm over the 2;
- (b) circular-shift placebo p <= 0.05 (`validate.placebo_p`: the same number and clustering of state days, random timing);
- (c) both calendar halves > 0.

PASS = all three. LEAN = (a) unadjusted p <= 0.10 with (c). Otherwise NOT SHOWN.

**Power, stated before the run:**
- About 300 state sessions are expected. That finds a mean of about 0.2 own-sigma a session (roughly $70 a MES session at today's size) 8 times in 10.
- Row 400's effect was about a fifth of that. A clear pass is therefore unlikely (about 1 in 8).
- A NOT SHOWN here is under-powered and does not count toward retirement (co-025).

## 4. Shown beside (not counted)

- The mirror: both up -> long.
- The cushion control: stocks down 1 sigma or more with bonds UP, where the mechanism says no forced selling.
- t+1, t+2 and t+3 separately.
- The night part (18:00 -> 09:30) against the cash part is not split here, because the daily panel has no 09:30 mark.
- Context splits (described only): VIX9D above / below VIX at the signal close, and ES volume on the signal day against its 20-day median.

## 5. If it passes / if not

- **PASS** -> ask for the 2010-2016 look.
- **LEAN** -> a forward paper log on the Leads card (no orders).
- **NOT SHOWN** -> parked.

Family / claim: `stock_bond_selloff_20261216`.

## 6. Result (12:31 ET)

RUN 12:31 (look 1643): **NOT SHOWN x2.** 215 signal days, 557 state sessions. Short net ES -0.055 own-sigma a session (p 0.86, placebo 0.20, halves -0.02 / -0.07), NQ -0.073 (p 0.94, placebo 0.49): no better than a short on any day (ES -0.088, NQ -0.072). Under-powered null (no retirement count). **DESCRIBED LEAD (look 1644, post-hoc, the control arm; claim dip_with_bond_cushion_lead_20261216): LONG the 3 sessions after stocks fell >= 1 sigma while bonds ROSE: NQ +0.161 own-sigma a session net (CI90 +0.057..+0.266, 390 sessions / 146 signals, 60% winners, 8 of 9 full years), ES +0.134; other sessions +0.011 / +0.017.** Plain bounce after a big down close failed on 2010-2016 (row 404 idea 5). Next: registered one look at 2010-2016 on the user's go (decision dip_with_bond_cushion_vault_look_20261216) + forward paper log.

Dollar scale note: the run printed dollars at the May 2025 price and volatility (ES 5975, 2.06% a day). At the 2026-12-15 values (ES 6958.5 / 1.30%, NQ 26003.5 / 1.98%) the described lead is about +$61 a MES session and +$166 a MNQ session, against a one-sigma session swing of about $450 (MES) and $1,030 (MNQ).
