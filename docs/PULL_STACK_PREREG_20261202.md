# Order-book pulling / stacking (Sierra's definition, rebuilt from .depth): does it tell size or direction? Pre-registration (row 255)

Status: FROZEN 2026-12-03 01:20 ET (J207 + J209 build validated; no outcome computed before this line). RESULT: all 5 NOT SHOWN (look 800). Was DRAFT 2026-12-02 22:15, amended 22:20 (T3-T5).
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
  definition, accumulated over the prior 5 minutes (reset rules applied); negative = pulled, positive = stacked. The same over the prior
  2 minutes (PULL_*_5_2m, for T3 / T4) and over a forward 5-minute window from a given minute (for T5, built from the same minute rows).
- IMB = PULL_BID_5 - PULL_ASK_5 (bids stacking while asks pull = up-pressure), standardised by the same 30-minute ET bucket over the prior
  20 sessions (time-of-day z, as row 254).
- ACT = |PULL_BID_5| + |PULL_ASK_5| (total book churn), time-of-day z.

## 4. Tests (m = 5, Holm at 0.10, 5-session block bootstrap 3,000; T3-T5 added 2026-12-02 22:20 ET while DRAFT, before any outcome)
- **T1 (size):** T5A 2-hour residual (log realised range / ADR20 - log forecast; the model's own target code, as row 252 T3), mean in the
  top tercile of ACT minus the bottom tercile > 0 (one-sided).
- **T2 (direction):** OLS coefficient of IMB on NQ's next-60-minute return / (ADR20 / price), with NQ's own 15-minute delta and 30-minute
  return in the regression; two-sided.
- **T3 (breakout vs fakeout, user's 2nd paste idea 1):** moments where NQ's last completed bar makes a new 30-minute high with its 1-minute
  delta in the top tercile (time-of-day z) - aggressive buying into a breakout - or the mirror (new 30-minute low, delta bottom tercile).
  Split by the pull / stack of the side being hit (asks for an up-break, bids for a down-break) over the prior 2 minutes, 5 levels:
  HOLDING = that value's top tercile (stable / stacking), PULLED = bottom tercile (heavily pulled). Outcome: continuation = break
  direction x NQ return over the next 15 minutes / (ADR20 / price). Test (one-sided, as the claim states): HOLDING minus PULLED > 0.
- **T4 (support that holds vs evaporates, idea 2):** real level-fade fires in `active_setups` (origin ACTIVE or SHADOW, cluster primaries,
  hr-006 / hr-007; RTH) in the window. Pull / stack of the DEFENDING side (bids for a long fade, asks for a short) over the 2 minutes
  before the fire, 5 levels from the inside: STACKED = top tercile, PULLED = bottom tercile. Outcome: the fade direction x NQ return over the
  next 30 minutes / (ADR20 / price) (bars, not the row's own P&L, so every fire is scored the same way). Test: STACKED minus PULLED > 0.
- **T5 (exit on support dropping off, idea 4):** the same fires, 5 minutes after the fire: the defending side's pull / stack over those 5
  minutes, HELD = top tercile, PULLED = bottom tercile. Outcome: fade direction x NQ return from +5 to +35 minutes. Test: HELD minus
  PULLED > 0 (if support drops off, the rest of the trade is worse: an exit signal). Prior: exits have not been the edge here (11-26).
- Idea 3 (bid-vs-ask imbalance as a short-term trend indicator, normalised) IS T2.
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

## 7. Built and validated (J207 + J209, merged; Claude audit)
- scripts/pull_stack/pull_stack.py: Sierra's rules (doc examples pass: 100 -> 50 = -50; 50 -> 40 with a trade of 5 = -5; best-price reset;
  reconnect reset); .depth file chosen by the FRONT contract of the stitched bars / tick store (Claude's audit found the 'largest file'
  rule picked the outgoing contract on the 09-15 roll: 0% of closes inside the rebuilt quote; fixed: 95%).
- Per-date check (share of RTH minutes whose close lies inside the rebuilt bid / ask +- 1 tick at minute end): median 0.929, min 0.815
  over the 104 usable dates (scratch/pull_stack/manifest.csv); 06-16, 06-17 (depth prices ~310 pt off) and 11-05 (0.795) excluded;
  06-18..07-09 have no front-contract .depth file. The lower dates are fast / wide sessions (outside by 2-3 ticks), not outages.
- Per-minute pull / stack is strongly negative on both sides (reset of new best levels to 0 + pulls), IMB ~0 centred, ACT shrinks ~7x from
  09:30 to 15:00: the time-of-day z in section 3 is required. ACT correlates 0.79 with 5-minute NQ volume (a size test must beat volume:
  T1 uses the T5A residual, which already has NQ volume inputs).

## 8. Result (look 800; dry group counts checked first, all groups >= 407)
All 5 NOT SHOWN at Holm 0.10 (ADR20 log units; MDE = 2.5 x bootstrap SE):
| Test | N | Effect (claimed sign > 0) | p | Holm | MDE |
|---|---|---|---|---|---|
| T1 churn (ACT) top - bottom tercile, T5A 2h residual | 692 / 407 | +0.040 | 0.16 | 0.80 | 0.102 (under-powered) |
| T2 bid - ask pull imbalance -> next 60 min (two-sided) | 1,716 | -0.001 per z | 0.81 | 1.0 | 0.013 (powered null) |
| T3 breakout, hit side HOLDING - PULLED, next 15 min | 347 / 547 | +0.004 | 0.28 | 1.0 | 0.016 |
| T4 level fade, defenders STACKED - PULLED before, 30 min | 1,498 / 2,095 | -0.008 | 0.95 | 1.0 | 0.012 (powered null) |
| T5 level fade, defenders HELD - PULLED first 5 min, +5..+35 | 1,473 / 2,170 | -0.001 | 0.56 | 1.0 | 0.014 (powered null) |
Reading: Sierra-style pull / stack, rebuilt and validated on 104 days, adds no direction, breakout, level-hold or exit information here; the
only hint is size (T1, same sign as ABVDIFF and the earlier book work, under-powered; churn tracks NQ volume at 0.79, which T5A has).
Consistent with every earlier order-book result (activity, not direction). No ACSIL live build is warranted. Powered nulls #1 for T2, T4, T5.
