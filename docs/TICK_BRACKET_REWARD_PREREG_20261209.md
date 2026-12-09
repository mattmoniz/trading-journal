# TICK bracket and TICK 'reward' (register row 425) — FROZEN 2026-12-09 ~14:15 ET, before any look

Family `tick_bracket_reward_20261209`. Claim `tick_bracket_reward_20261209`. One look, SEARCH HALF ONLY: 2016-10-03..2020-12-31,
NQ cash decisions 10:00-15:30 ET (exits by 15:45). The 2021-2025 half is spent for the breadth readings (rows 405-414), so a PASS
here is a LEAD that goes to a forward paper log, never a verdict. Holm over the two tests at 0.05.

Origin (the user 2026-12-09): (1) after hearing TICK predicts the next 5-15 minutes' SIZE, not direction: 'what if we traded it
like that and then reassess at that point' -> the only direction-free futures form is a bracket; (2) 'a way to weigh price based on
the net move of the tick and see how much that tick got rewarded in price movement ... quant finance' -> a rolling price-impact
coefficient (price per unit of TICK, the Kyle-lambda idea) and the residual = price move not explained by TICK. Row 407 found a
crude form of (2) at 09:50 only (d_nq15_minus_tick15, right sign both halves, Holm fail); this test is the weighted version,
all day 10:00-15:30.

Inputs (reuse, hr-022): `scratch/breadth/features_minute.parquet` (built by `scripts/edge_plan/breadth_features.py`; TICK-NQ =
`t_*`), joined only as of its `avail_et` (`breadth_features.asof_join`); NQ 1-minute bars via `breadth_xray.nq_raw()` (start-stamped,
cv-118: a decision at minute t uses bars stamped <= t-1); ADR20 = `breadth_xray.session_levels(...).adr20`. Cost 4 dollars a round
trip, 1 MNQ, 2 dollars a point.

## T1 — the bracket (size without direction)
- TICK trigger: first minute `t_std_zc` >= 2.0 (from below), at most one trigger per 30 minutes per session.
- NQ-own control trigger: NQ's own last-5-minute high-low range as a z-score against the same clock minute of the prior 20 sessions
  (min 10 present), threshold chosen OUTCOME-BLIND so its trigger count over the window equals the TICK trigger count (same
  one-per-30-minutes rule). This control matters: row 407 showed TICK adds about 0.1% beyond NQ's own last minutes.
- At the trigger (decision after bar t-1 closes, C = that close): buy stop at C + k and sell stop at C - k, k = 0.015 ADR20,
  working from bar t for 15 bars. First side traded fills at its level plus 1 tick against the trade; the other level becomes
  the stop (risk 2k), filled at the stop plus 1 tick, or at the bar's open if the bar opens beyond it (cv-030). If both levels
  are inside the same first bar: count it as entry then stop-out (worst case). Exit at the close of bar t+14 (15 minutes). No
  fill in 15 bars = no trade.
- Test: TICK bracket net dollars a trade > 0 (session-clustered one-sided p) AND TICK minus NQ-own net a trade > 0 (session
  block bootstrap of the difference, one-sided p). PASS = both p <= 0.05 after Holm (T1 uses the larger of its two p).

## T2 — the TICK 'reward' (price impact per unit of TICK)
- Decision minutes: :00 / :15 / :30 / :45 from 10:00 to 15:15 (limits overlap).
- beta = OLS slope with intercept over the previous 60 one-minute pairs: y = NQ 1-minute close-to-close change / ADR20, x = TICK-NQ
  minute mean (`t_mean`). Need >= 45 valid pairs, else skip.
- expected = beta x (sum of x over the last 15 minutes); resid = NQ's actual last-15-minute change / ADR20 - expected.
- z = resid / sd of resid over the previous 500 decision points (expanding until 100 exist; fewer than 100 = skip).
- Trade: |z| >= 1 -> direction = sign(z) (price ahead of what TICK paid for continues; TICK not rewarded by price fades). Entry =
  open of the next bar, exit = close 30 bars later, 1 MNQ, 4 dollars.
- Test: net dollars a trade > 0, session-clustered one-sided p <= 0.05 after Holm.
- Descriptive only (no test): the same rule on the crude row-407 reading `d_nq15_minus_tick15` (|z| >= 1), and T2 split 10:00-11:59
  vs 12:00-15:15.

## Controls before the look (the build runs these first; neither reads an outcome of the real rule)
- Fake tape: a random walk inside every bar (as row 417) with the real TICK series: T1 and T2 must be about zero after costs
  (report the share of 40 seeds with one-sided p <= 0.05; expect about 2 of 40).
- Placebo for T2: x taken from a different random session at the same clock minute: report its result next to T2.

## Odds stated before the look
T1 about 1 in 10 (follow-through after breaks has been a coin flip; stop fills are worse in fast markets). T2 about 1 in 8 (the crude
version was a lean at one window only). A pass on either goes to a forward paper log; two NOT SHOWN here park the family.

## Result
**NOT SHOWN on both (look 1153, 2016-10..2020-12 cash; Sonnet built and ran to the frozen spec, Claude audit: gross and net re-derived from the trade lists, no date past 2020-12-31).** T1 bracket: 7,372 trades, -5.09 dollars a trade net (gross -1.09; 17.5% winners), every year -4.7 to -5.4; the NQ-own bracket -4.67 (gross -0.67); TICK minus NQ-own -0.42 (90% -0.88..+0.06, p 0.92). T2 reward (rolling 60-min price per unit of TICK, follow the residual 30 min): 5,509 trades, -4.24 net = gross -0.24, every year negative, 10:00-11:59 -3.78 / after noon -4.69; other-day placebo -4.14, crude row-407 reading -4.04 (gross -0.04). Holm p 1.0 both. Plain: weighting price by TICK leaves nothing beyond costs (gross about zero, same as a placebo); a TICK bracket loses its costs plus a dollar, and does no better than NQ's own range. Parked (1st powered null each, co-025). Selftest: fake tape 0-3 of 40 seeds; a 20-step fake walk overstated bracket fills (+1.6 on noise), so 400 steps were used.
