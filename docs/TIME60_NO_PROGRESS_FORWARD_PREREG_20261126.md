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

## Amendment 1 (2026-11-26 ~18:00 ET, before the first forward session): add the volatility-clock rules from J115

User idea 2026-11-26: "it might need to be a triggered standard deviation time." J115 (look 565, register row 194, docs/SIGMA_TIME_EXIT_PREREG_20261126.md) tested it; the volatility clock beat the fixed 60 minutes on the same history:
- B_K20_M010 (PRIMARY): exit when the market has moved >= 2.0 'normal trade lifetimes' of 1-minute path length since entry (sigma_elapsed = S(t) / D(u,d), scripts/fire_sim/sigma_time_engine.py) AND the trade's best favourable move < 0.10 x risk. History 2026-07-09..11-25: 45 exits, +$4,280 vs B0 (H1 +$1,872 / H2 +$2,408, H2 93.5th pct vs matched random exits), max DD -$3,611 beating 200/200 random-exit DD draws, RTH +$1,494 / GLX +$2,786, 9 winners cut (-$1,753) vs 36 losers saved (+$6,181). CAN'T TELL YET (H2 exits 16 < 20; Holm 0.71 over 14 tests).
- B_K10_M010 (secondary): sigma_elapsed >= 1.0, same traction condition (78 exits, +$3,891, H2 95th pct).
- CAVEAT recorded up front: the 0.10 x risk traction condition was chosen in J113 on the SAME history, so J115's second half is not fully independent of that choice. Only the forward read counts.
Read: same date / trigger as above, ONE FORWARD look with tests = 3 (L60_NO_FAV_010, B_K20_M010, B_K10_M010), Holm across the 3; same PASS rule per rule, plus head-to-head on shared exits. Before ANY live or Sim1 use of a passing rule: an independent recompute of its forward numbers (not the J115 engine), then the user's go.

## Amendment 2 (2026-11-26 ~20:20 ET, before the first forward session; user: "I want to keep an eye on it against all setups as we go")
- The rule stays applied to ALL eligible setups (no family exemptions now).
- The read reports the volatility-clock rules PER SETUP FAMILY and per session (RTH / Globex): exits, winners cut, losers saved, $ effect. This split is DESCRIPTIVE; families with fewer than 20 forward exits are labelled "too few to judge".
- Watched in advance because history pointed to it (J116 recheck, 2026-07-09..11-25): OPEN_DRIVE (3 exits, -$641, 2 winners cut: a momentum setup that can need time after the open). A family exemption (e.g. momentum setups designed to wait) may only be adopted from FORWARD data, by a later pre-registered amendment, never from this history.
- The Monitor keeps showing counts only (blind) until the read.

## Amendment 3 (2026-11-26 ~20:25 ET, before the first forward session): read trigger made exact
- The early-read trigger counts forward exits of the PRIMARY rule B_K20_M010 on the B0 book (tournament DEFAULT_CHAMPION_SPEC replay over 2026-11-27 onward, AMT_TELL excluded), counted from prices only (no P&L). Checks: on the first trading day of each month. Read when that count reaches 40, or on 2027-05-28 at the latest; all three rules are read together at that single look.
- Expected timing from the history rate (45 exits in 100 sessions = ~0.45 per session): ~89 sessions -> roughly late March / early April 2027.

## Amendment 4 (2026-11-26 ~20:45 ET, before the first forward session; user chose "Fast check on all fires")
FAST CHECK (secondary, mechanism check; does not replace the primary read):
- Population: EVERY eligible fire (non-blind, non-demoted, filled, AMT_TELL excluded), each fire scored on its own (no book / position interaction), rule B_K20_M010 only, via scripts/fire_sim/vol_clock_all_fires_20261126.py with the window set to 2026-11-27 .. read date (same engine as J115, hr-022).
- History context (look 570, 2026-07-09..11-25): 9,244 eligible fires, 130 exits (1.30 per session), +$2,886 vs holding (+$22.20 per exit, CI80 [-$198, +$5,738]), H1 +$690 / H2 +$2,196, Globex +$3,254 on 18 exits, RTH -$368 on 112; worst RTH STRUCTURE continuation (-$1,612 on 24) and OPEN_DRIVE (-$640 on 3).
- Trigger: 40 forward exits (counted weekly from prices only) -> expected ~31 sessions, about early-to-mid January 2027.
- Verdict at the fast read: MECHANISM HOLDS = delta vs holding > 0 AND >= 80th pct vs a matched-count random close at matched sigma-time moments (200 seeds) AND positive after dropping the best day; report RTH / Globex and per family (descriptive). MECHANISM HOLDS -> the user may choose a Sim1 trial before the primary read (after hr-031 review steps); otherwise the primary read decides. Its p-value is recorded in docs/forward_portfolio_results.json.
