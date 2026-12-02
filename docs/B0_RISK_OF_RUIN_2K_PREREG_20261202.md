# How long does a $2,000 account survive B0, and which simple risk rule helps most? (register row 243)

Status: **DRAFT 2026-12-02**. Needs an Opus xhigh critique before it is frozen. The user gave the go on 2026-12-02 ("Both"). Family
`b0_risk_of_ruin_2k_20261202`. Nothing here changes Sim1. A chosen rule needs hr-031, hr-073 and the user's go before any live use.

## Why
- B0 (today's Sim1 rules replayed by the card's engine) over 2026-07-09..12-01: -$1,303 over 805 trades, max drawdown -$10,048.
- A $2k end-of-day trailing loss rule (the user's prop rules, memory reference_prop_account_rules_20261102: $2k EOD trailing loss from
  the start, $3k target) would have been breached on 2026-08-17.
- Risk per trade: median $98, p90 $335, p99 $802. Trades risking more than $400 netted +$3,205, so a per-trade risk cap alone cuts
  profit.
- With an edge near zero, a risk rule cannot create profit; it can only change how long the account survives and how deep the holes are.
  This test measures that honestly.
- The account can only trade 1 MNQ or nothing (cv-064). Every rule is therefore a STAND-DOWN, never a smaller size.

## 1. Candidate rules (fixed now; each one at a time on top of B0; reused engine, hr-022 / hr-073)
- **R0:** B0 as is (current $1k intraday DLL).
- **R1:** tighter intraday daily loss limit: $400.
- **R2:** tighter intraday daily loss limit: $250.
- **R3:** per-trade risk cap: skip a fire whose initial risk (entry to stop) is above $400.
- **R4:** equity drawdown throttle.
  - The account stands down for the rest of the week once its EOD equity is $1,000 below its running peak.
  - It resumes at the next week's open.
- **R5:** max 4 taken trades per day.

## 2. Method: risk of ruin by resampling days (not the one realised path)
- **Resampling:** stationary block bootstrap of trading DAYS from the window, mean block length 5 sessions, 5,000 paths of 60 trading
  days each.
  - Each day carries its full intraday sequence of B0 candidate fires and their outcomes, so path-dependent rules (DLL, throttle) are
    re-applied on every path.
  - The 2026-11-25+ forward days are included; blind streams are excluded upstream.
- **Per rule, reported:**
  - P(breach): the $2k EOD trailing loss is hit within 60 days;
  - P(target): +$3k is reached before a breach;
  - median days to breach;
  - expected 60-day P&L with its 90 % interval;
  - median max drawdown;
  - trades per day.
- **Choice rule (fixed now):** the rule with the LOWEST P(breach), among rules whose expected 60-day P&L is not below R0's by more than
  one bootstrap SE.
  - If none beats R0's P(breach) by at least 0.05 (absolute), the answer is "no simple rule materially changes survival".
- **Honesty:** the window is the same one that was read; this is a risk description, not an edge test. The chosen rule is then followed
  FORWARD as a paper arm (as row 242), counts only, before any live proposal.

## 3. Build (Hydrogen)
- A script that reuses unified_account.build and j146 run_live_like_book, and implements R1-R5 as stand-down masks or day gates inside
  the engine.
- Identity: R0 reproduces the card's B0 path exactly.
- A unit test of each rule on a synthetic day.
- The bootstrap and the table above, written to scratch/fire_sim/risk_of_ruin_2k.json.
