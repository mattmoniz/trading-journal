# Pre-registration: 60-minute "no progress" exit, forward read (2026-11-26)

Written 2026-11-26 ~17:40 ET by Claude (user: "Do what you think needs to happen"), BEFORE any forward session (first: 2026-11-27).
Read-only, no orders, no live change. No new nightly code: every input (B0 take set, fire_sim outcomes, 1-minute bars) is already
recorded, so the forward test is ONE pre-registered read later with the same code that produced the lead.

## Lead (explore, already spent)
J113 (look 563, register row 193, `docs/TIME_IN_TRADE_PREREG_20261126.md`): rule `L60_NO_FAV_010` = at 60 minutes after entry, close a
still-open B0 trade at the next 1-minute bar's open if its best favourable move so far is < 0.10 x its own risk (stop distance).
2026-07-09..11-25: 31 exits, first half +$1,158.50 (17), second half +$1,347.90 (14), 77.5th pct vs a matched-count random close at the
same checkpoint, Holm p 1.0 -> CAN'T TELL YET. Descriptive support: trades with no favourable move at 60 min lost -$79/trade when held
(N=31, all three thirds negative). AMT_TELL excluded (frozen rules).

## Frozen rule and code
`scripts/fire_sim/time_in_trade_engine.py` (`eval_trigger`, trigger `NO_FAV_010`, landmark 60) and the evaluation in
`scripts/fire_sim/time_in_trade_analysis.py` (`_eval_rule` for `L60_NO_FAV_010`, pooled RTH + Globex), B0 = tournament DEFAULT_CHAMPION_SPEC.
No parameter changes, ever, in this test.

## Read (once)
When: 2027-05-28, or earlier on the first monthly count check that finds >= 40 forward exits (counting exits uses prices, not P&L).
Window: 2026-11-27 .. read date. Log ONE FORWARD ledger look (scripts/msm/log_look.mjs, family time60_no_progress_forward_20261126,
tests = 1) BEFORE computing P&L.
- PASS (candidate for a shadow exit book, user decides): delta vs B0 > 0 AND >= 90th pct vs 200-seed matched-count random closes at
  60 min AND positive after dropping the best day AND max drawdown not worse than B0.
- NOT SHOWN: anything else; report the realized MDE. Park with a next step (co-025); one more read at 80 exits only if the MDE was
  larger than the explore effect (+$80/exit).
- Power note: ~0.3 exits/session on explore -> ~40 exits takes roughly 6 months; a null at 40 is weak evidence, report it that way.
