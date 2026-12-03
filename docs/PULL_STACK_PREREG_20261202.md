# Order-book pulling / stacking (Sierra's definition, rebuilt from .depth): does it tell size or direction? Pre-registration (row 255)

Status: DRAFT 2026-12-02 22:15 ET (no pull / stack outcome computed yet). Freeze after the build passes its validation (section 5).
Family: `pull_stack_20261202`. Claim: `pull_stack_20261202`.
User (2026-12-02 ~22:10 ET, before bed): "Pullstack stuff", pointing at Sierra's ACSIL sc.Get{Bid,Ask}MarketDepthStackPull{Sum,ValueAtPrice},
and "keep working after each wakeup, dont wait for me".

## 1. Definition (Sierra docs, GlobalTradeSettings, read 2026-12-02)
Per price level: a running sum, starting at 0, of each depth update's quantity change, with traded volume at that price ADDED BACK
(so a fill is not a pull: bid 50 -> 40 with a trade of 5 = -5). Reset to 0 when the best bid / ask changes (for the best levels) and on a
feed reconnect. There are NO historical values: Sierra computes them live or in Chart Replay from .depth. So the research rebuilds them
offline from the recorded `.depth` files + the tick trades. The live ACSIL functions would matter only if something here passes.

## 2. Data
- `.depth` NQ sessions 2026-06-15..2026-12-02 (outside the sealed year; /mnt/c/SierraChart/Data/MarketDepthData and
  /mnt/c/SierraChart-DTC/Data/MarketDepthData, the largest NQ file per date as in scripts/vacuum_sim/depth_cache.py), ~110-120 RTH dates;
  trades from the NQ tick store. RTH only for the tests (Globex depth exists but is thin; Globex is reported descriptively, hr-002).
- Decision points: the v3 / T5A RTH event times (as rows 252-254).

## 3. Features (causal: book state and trades strictly before the decision t)
- PULL_BID_5 / PULL_ASK_5 = the summed pull / stack values over the 5 price levels from the inside bid down (ask up), from Sierra's
  definition, accumulated over the prior 5 minutes (reset rules applied); negative = pulled, positive = stacked.
- IMB = PULL_BID_5 - PULL_ASK_5 (bids stacking while asks pull = up-pressure), standardised by the same 30-minute ET bucket over the prior
  20 sessions (time-of-day z, as row 254).
- ACT = |PULL_BID_5| + |PULL_ASK_5| (total book churn), time-of-day z.

## 4. Tests (m = 2, Holm at 0.10, 5-session block bootstrap 3,000)
- **T1 (size):** T5A 2-hour residual (log realised range / ADR20 - log forecast; the model's own target code, as row 252 T3), mean in the
  top tercile of ACT minus the bottom tercile > 0 (one-sided).
- **T2 (direction):** OLS coefficient of IMB on NQ's next-60-minute return / (ADR20 / price), with NQ's own 15-minute delta and 30-minute
  return in the regression; two-sided.
- Descriptive (0 tests): 15- and 120-minute horizons, 1 and 10 levels, halves, Globex.
- Prior (stated before running): book features carried activity, not direction (Stage 1a look 415, Head 3 parked) and ABVDIFF did the
  same (rows 252-254), so T1 is the likelier pass.

## 5. Build and validation before freeze
Hydrogen Medium: reconstruct pull / stack per level with Sierra's rules from .depth + trades, reusing scripts/vacuum_sim/depth_cache.py
and scripts/depth_absorption/reconstruct_and_validate.py (hr-022). Validation: (a) synthetic update sequences hand-checked against the
doc's examples (100 -> 50 = -50; 50 -> 40 with a trade of 5 = -5; best-price change resets); (b) the rebuilt book matches the existing
reconstruct_and_validate checks; (c) optional user check: one session in Sierra Chart Replay with the Pulling / Stacking column.
Outcome-blind features first (counts, coverage per date), then FREEZE, then ONE EXPLORE look (tests 2).

## 6. Decision
Pass with the same sign in both halves -> a FORWARD prereg (fresh days); size -> a 2h chip input candidate; direction -> a lean input
candidate, never an order alone; live use would then need the ACSIL functions. Otherwise NOT SHOWN with MDE, parked.
