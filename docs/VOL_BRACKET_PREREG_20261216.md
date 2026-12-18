# Row 609: the volatility bracket (FROZEN before any outcome was read)

**User, 2026-12-16 ~12:08 ET:** "Yeah, I'm fine with that try it".

**Background:**
- Look 1640 found that how far price travelled in the last 30 bars strongly predicts how far it goes in the next 30. The calmest fifth travelled 0.10 ADR20 next; the busiest fifth travelled 0.19.
- Pull flurries add nothing to that.

**Question:** in a FAST market, does a bracket's triggered side keep going far enough to pay? This is a side-free trade on the volatility alone.

## 1. Rule (NQ 1-minute bars, `scripts/edge_plan/vol_bracket.py`)

- **Decision times:** every bar starting at :00 or :30 ET, from 18:30 to 15:30. A decision needs 30 bars of the same session before it.
- **Recent range:** R = high minus low of the 30 bars before the decision bar (bars t-30..t-1; minute bars are stamped at their start, cv-118).
- **FAST:**
  - Ratio = R divided by the median R at the same half-hour over the prior 20 sessions (needs 10 or more).
  - FAST means that ratio is at or above the 80th percentile of the same half-hour's ratios over the prior 60 sessions (needs 30 or more).
  - ORDINARY (the control) is the 20th to 80th percentile.
  - Everything is causal, with no fixed cutoff (hr-003).
- **Bracket:**
  - P = the decision bar's open; d = 0.5 x R, rounded to the tick.
  - A buy stop at P + d and a sell stop at P - d, working for 30 bars (t..t+29).
  - The first side traded is the entry. A stop fills at its price, or at the bar's open if the bar opens beyond it (cv-030).
  - If one bar trades both sides, the trade counts as entered and stopped on that bar: -2d, the worse case.
- **Trade:**
  - Stop = the other bracket side (risk 2d).
  - Target = 2d beyond the entry. The bar's touch decides; if a bar touches both stop and target, the stop wins.
  - Time exit: the close of the 60th bar after entry, or of the 16:54 bar, whichever is first.
- **Cost:** 6 ticks (1.5 pt) a trade on NQ. Results are net, in ADR20 units (full-session ADR20, prior 20 sessions). Today's dollars use today's full-session ADR20 x $2 / pt (MNQ).

## 2. Windows

- **PICK:** 2016-09-09..2020-12-31.
- **CHECK:** 2021-01-04..2025-05-16. Spent ONLY if PICK passes, and only on the user's word.
- **Not read:** the sealed years and 2025-05-17 onward.

## 3. Tests (2, Holm, alpha 0.05)

The cash-hours FAST bracket (decision 09:30-15:30) and the overnight FAST bracket (18:30-09:00), each:

- (a) the FAST net mean > 0, one-sided p (the larger of the day-block and month-block bootstrap), Holm over the 2;
- (b) the FAST net mean minus the ORDINARY net mean > 0, p <= 0.05 (`diff_boot`, months resampled together);
- (c) both calendar halves of PICK > 0.

PASS = all three. Otherwise NOT SHOWN. Shown beside, not counted:
- the gross (before cost) result;
- the target / stop / clock exit mix;
- the share of trades where both sides traded in one bar;
- the CALM fifth (below the 20th percentile);
- the result without the best 10 trades;
- context splits (VIX-family and relative volume) are not available on these bars and are reported as not run.

## 4. If it passes / if not

- **PASS** -> ask the user to spend CHECK. If CHECK passes as well -> a Sim1 paper design (orders only on the user's word).
- **NOT SHOWN** -> parked. Under co-025 a second null with an adequate MDE would retire it.

Family / claim: `vol_bracket_20261216`.

## 5. PICK result (look 1641, 12:12 ET): NOT SHOWN x2, CHECK unread

NQ 2016-09-09..2020-12-31: 26,200 brackets in all.

| | FAST n (days) | Before cost (ADR20) | Net (ADR20) | p / Holm | vs ORDINARY |
|---|---|---|---|---|---|
| Cash hours | 1,804 (562) | +0.0048 (se 0.0058) | -0.0122 | 0.99 / 1.00 | +0.0061 (p 0.12) |
| Overnight | 2,617 (620) | -0.0015 (se 0.0027) | -0.0182 | 1.00 / 1.00 | -0.0010 (p 0.67) |

- **Before cost:** the cash-hours FAST result is about +4 pts a trade at today's ADR20 (864.8). The real MNQ cost is 1.5 pts ($3). That leaves about +$5 a trade inside a +-$10 standard error, which is noise.
- **Old-era ADR units:** they inflate the fixed cost (cv-147), so the net row reads worse than the real cost. The verdict holds either way, because the before-cost mean is not distinguishable from zero.
- **Exits (cash hours):** clock 56%, target 23%, stop 21%. Both sides traded in one bar 0.1%.
- **Reading:** the last 30 bars' speed forecasts how FAR price moves next (look 1640), but not that the side the bracket catches keeps going.
- **Status:** first null (co-025); parked.
