# Passing a $2,000-trailing evaluation with B0: which simple risk rule gives the best pass odds? (register row 243)

Status: FROZEN 2026-12-02 07:41 EST (DRAFT v2 + Hydrogen High J175 Amendment 1, section 5, BINDING and superseding sections 1-4 where they conflict; user go 2026-12-02 "Both"). Family `b0_risk_of_ruin_2k_20261202`. Nothing here changes Sim1. Opus xhigh gives the final check on the build before the one run (user rule: Opus for major checks). Append only from here.

## Facts that shape the design
**The evaluation's rules** (memory reference_prop_account_rules_20261102):
- $3,000 target.
- The floor = best END-OF-DAY balance minus $2,000. It is fixed during the day, and ANY intraday dip below it busts, open P&L included.
- It stops trailing at +$3,000.
- No daily loss limit. One-time fee, no deadline.
- More than one micro may be open at once (user, 2026-12-02: "up to 30/40 micros").
- So the objective is **P(pass)**, i.e. expected fees per pass = 1 / P(pass). It is not survival over a fixed horizon.

**B0**, with the card corrected on 2026-12-02 (J174, Sim1 refusals mirrored), 2026-07-09..12-01:
- today's-rules line: +$4,181 over 575 trades, max EOD drawdown -$6,358;
- as-of line: -$2,480 over 775 trades, drawdown -$9,886.
- Both breach a $2k EOD trailing floor in August.
- The window mean is known only to about +-$60 a day, so the edge is uncertain. Results are shown with the edge as is AND with the edge
  removed (demeaned).

**What a rule can do:** with an edge near zero, a rule cannot create profit. It changes the pass odds by shaping volatility relative to the
floor (memory, 11-02 simulation: no stop 20 %, a cushion-scaled stop about 36 %). Trading less at random leaves P(pass) unchanged.

## 1. Baselines and per-day trade sequences (engine-exact)
- For each baseline (today's-rules line and as-of line) and each IN-ENGINE rule, the card's live-like engine
  (unified_account.build / j146 run_live_like_book, hr-022 / hr-073) is run ONCE over the window.
- Each session gives an ordered list of taken trades with:
  - net $ (LIVE fills, $2 round trip);
  - planned risk $ (entry to stop);
  - side;
  - entry / exit times;
  - the trade's MAE $.
- In-engine rules (day-local, so re-running the engine is exact; the day switch is untouched, as live):
  - **E1:** an intraday daily loss limit of $400 replaces the $1k DLL;
  - **E2:** the same at $250.

## 2. The race (path-dependent, reuses and extends scripts/lib/pass_race.race_intraday)
- **Sessions:** drawn by a STATIONARY BLOCK bootstrap (mean block 5 sessions) instead of iid days. This is the extension, behind a
  parameter: the iid output stays byte-identical.
- **Paths:** 20,000; horizon 1,500 sessions; common random numbers across rules.
- **Intraday breach, two bounds, both reported:**
  - (a) realized only: the balance after each closed trade vs the floor (race_intraday as is);
  - (b) open-P&L bound: at each trade's worst point, the realized balance plus the SUM of the MAEs of all trades open at that moment
    (conservative when positions overlap).
  - The primary is (b) (the rule counts open P&L); (a) is reported.
- **Account-level rules** (need the path's cushion; applied on the path):
  - **P1:** day stop: no new entry once the day's realized loss is >= 0.25 x the cushion at the day's start (race_intraday 'day_stop');
  - **P2:** risk cap: skip a trade whose planned risk is > 0.15 x the current cushion (race_intraday 'risk_cap');
  - **P3:** cushion stand-down: no new entry while the cushion is < $600.
- **The rule set:** R0 (none), E1, E2, P1, P2, P3, each alone. Six rules x two baselines x two edges (as is, demeaned).

## 3. What is reported and how a rule is chosen (fixed now)
- **Per cell:** P(pass), P(bust), P(unresolved at 1,500), fees per pass, median sessions to finish, trades per day.
- **Uncertainty:** an outer bootstrap of the window mean (200 draws) gives a 90 % interval for P(pass).
- **Choice:** the rule with the highest P(pass) under bound (b) in BOTH edge cases (as is AND demeaned), on the as-of baseline. The as-of
  line is the honest one, because today's-rules carries hindsight.
  - A rule is RECOMMENDED only if its P(pass) beats R0's by >= 0.05 (absolute) in both edge cases.
  - Otherwise the answer is "no simple rule materially improves the pass odds", reported with every number.
  - If the ranking differs between the edge cases, the answer is "it depends on the edge", with both shown.
- **Honesty:** the window is the one already read. This is a risk description; the recommended rule is then followed FORWARD as a paper arm
  before any live proposal.

## 4. Build (Hydrogen)
- Extend pass_race.race_intraday:
  - add the block bootstrap option and the open-P&L bound (b) with overlapping positions;
  - prove that the iid / realized output is byte-identical to today's.
- Export per-day trade sequences for each baseline and in-engine rule from the card engine. The R0 identity reproduces the card's taken set
  and P&L exactly.
- Write scratch/fire_sim/risk_of_ruin_2k.json and a short table.

## 5. Amendment 1 (binding, 2026-12-02, Hydrogen High J175 critique; supersedes Sections 1–4 where they conflict)

5.1 Account & PASS/BUST definitions.
- Floor = min(+1000.0, best_eod_balance - 2000.0), where best_eod_balance = max(0.0, max over prior EOD balances). Fixed during the session.
- BUST: any intraday moment (or trade close) where equity(t) = realized(t) + open_pnl(t) <= floor. (Does not include the prop firm's ~$20-40 tolerance; conservative by ~$20-40.)
- PASS: EOD realized balance >= +$3,000 without any prior intraday or EOD bust (or, equivalently in event mode, realized balance >= +$3,000 while flat with zero open positions and no prior bust). Intraday unrealized touches at +$3,000 without flattening do not lock a pass.
- Horizon: 1,500 sessions (~6 calendar years), 20,000 paths, common random numbers across rules. Report also P(pass within 60 / 120 / 250), median sessions and calendar months to finish, and the continuous diffusion benchmark exp(-3000 / m), m = sigma^2 * (exp(2 * mu * 2000 / sigma^2) - 1) / (2 * mu).

5.2 Engine passthrough, filled-trade export, and planned risk.
- Add `dll` passthrough kwarg (default T.DAILY_LOSS_LIMIT_USD = 1000.0) to j146.simulate_arm, j146.run_live_like_book, and unified_account.build. E1 (dll=400.0) and E2 (dll=250.0) run once over the real calendar with C['day_mask'] (S2), L1, and SIM1_REFUSED untouched. E1/E2 block only NEW entries once sess_realized <= -dll (AMT_TELL_* included; open positions NOT flattened; single-day loss can still exceed dll).
- Export only FILLED taken trades (filled_LIVE == True and valid geometry) into per-session pass_race sequences; verify that dropping unfilled taken=True rows (eff_pnl=0.0) leaves daily/total P&L unchanged.
- Planned risk per fire (for P2): planned_risk_usd = abs(entry_ref - stop_level) * 2.0 + 2.0, where entry_ref = price_at_detection (if wants_market_entry == 1 or setup_type starts with 'ODTE_ORB_', else fallback to zone mid) and entry_ref = (entry_zone_low + entry_zone_high) / 2.0 for limit entries; never entry_LIVE (hr-020).
- Assert 0 taken trades cross 17:00-18:00 ET, and report max simultaneous open positions including AMT_TELL_* (confirming << 30).

5.3 Intraday open-P&L & event-ordered pass_race extension (supersedes Section 2 bound (b)).
- Extend scripts/lib/pass_race.race_intraday behind new parameters (`block_days=None`, `open_pnl_mode=None`): when both are None, output MUST remain byte-identical to today's race_intraday.
- Circular stationary block bootstrap: at each session step k >= 1, start a new random index Uniform(0, nd) with probability 1 / mean_block, else (prev + 1) % nd. Primary mean_block = 5; mandatory sensitivities at mean_block = 10 and 20.
- Chronological realized updates (fixes fired_at lookahead): in extended mode, track open positions by actual (t_entry, t_exit) timestamps so realized balance updates ONLY when a trade closes (t_exit <= t), never at fired_at while overlapping trades remain open.
- Three intraday breach evaluations (all reported; (c) is PRIMARY):
  - (c) Synchronous open-P&L MTM (PRIMARY): construct each filled trade's causal MTM path on [t_entry, t_exit] from stored ticks (scratch/msm/ticks/NQ/{session_date}.parquet via fire_sim._build_mtm_path) or 1-min bars (NQ_minutes.parquet), using the locked exit path and eff_exit_et for OVERNIGHT_ORDERFLOW_SHORT (PC.simulate_timed_profit_lock TRAIL_LOCK, NOT unlocked parquet mae_pts_LIVE). Evaluate equity(t) = realized(t_exit <= t) + sum_{t_entry <= t < t_exit} open_mtm_k(t) across all MTM checkpoints and entry/exit events.
  - (a) Realized-only (optimistic sensitivity): realized(t_exit <= t) vs floor at every trade close.
  - (b) Causal sum-of-MAEs (pessimistic sensitivity): min_t [ realized(t_exit <= t) - sum_{t_entry <= t < t_exit} (mae_pts_k * 2.0 + 2.0) ] (fixing the sign error, adding $2 RT commission, and enforcing t_exit <= t).

5.4 Exact path rules (P1-P3).
- All of P1, P2, P3 include AMT_TELL_* (consistent with E1/E2 and live GUARD_DLL).
- P1 (day_stop = 0.25): LATCHED per session — once (day_start_bal - realized_bal(t)) >= 0.25 * (day_start_bal - floor), stop all new entries for the rest of that session (open trades stay open).
- P2 (risk_cap = 0.15): skip a fire at t_fired if cu <= 0 or planned_risk_usd > 0.15 * cu, where cu = realized_bal(t_fired) - floor. Disclose that running P2 on R0's taken list does not unblock later R0 fires blocked by BUSY_OPPOSITE / OFF_FOR_DAY / DLL_1K; if P2 meets 5.7, confirm with an in-engine check.
- P3 (cushion < $600): check day_start_bal - floor < 600 at session start (and report per-trade check sensitivity). Explicitly classify P3 as a permanent-freeze control (once cushion < $600, no trade can raise cushion above $600).

5.5 Baselines, demeaning, and outer window bootstrap (supersedes Sections 1 & 3).
- Evaluate all 6 rules (R0, E1, E2, P1, P2, P3) on BOTH baselines:
  - `today's-rules` (refusal_mode='today'): matches tomorrow's live Sim1 roster/concurrency, but its as-is P&L (+$4,181) carries +$5,897 of post-hoc step-down hindsight plus backdated L1 / VACUUM / OVN / S2. Its as-is P(pass) is reported ONLY with a HINDSIGHT banner and NEVER as expected forward odds; its `own-demeaned` stream is the primary shape test on today's book.
  - `as-of` (refusal_mode='as_of'): causal step-downs (still carrying L1 / VACUUM / OVN / S2 hindsight and 200 trades from 47 types Sim1 now refuses). Both `as-is` and `own-demeaned` are evaluated.
- Fix constant-shift demeaning: report `own-demeaned` (centering each rule's own kept trade/session stream to zero mean so subset-selection EV cannot leak into P(pass)) alongside `R0-demeaned` (subtracting R0's constant per-trade mean). Use `own-demeaned` in the Choice Rule.
- Outer block bootstrap: B_outer = 500 draws resampling the 104-session window in 5-session circular blocks, with M_inner = 2,000 CRN paths per outer draw, under both `as-is` and `own-demeaned`. Compute 90% intervals for BOTH P(pass) and paired delta P(pass) = P(pass, rule) - P(pass, R0).

5.6 Choice rule & user disclosures (supersedes Section 3).
- A rule is RECOMMENDED only if, under primary synchronous open-P&L MTM (c) on common paths:
  1. delta P(pass) >= +0.05 (absolute) against R0 AND the outer 90% CI of paired delta P(pass) excludes 0 (lo90 > 0) in ALL THREE primary cells: `today's-rules (own-demeaned)`, `as-of (as-is)`, and `as-of (own-demeaned)`; AND
  2. P(unresolved at 1,500) < 0.50 in all three cells.
- If multiple qualify, choose the rule maximizing min(delta P(pass)) across those three cells.
- If a rule only reduces P(bust within 60) or fails (1)-(2), report it as "slower, not safer" / "unproven". Otherwise report: "no simple rule materially improves the pass odds; at zero edge B0 passes about X in 100 attempts (~Y attempts per pass)."
- Report both `1 / P(pass)` and `expected attempts per pass = (1 - P(unres)) / P(pass)`, plus mandatory user warnings before any $2k evaluation purchase: (i) `server/services/sierraChart/dllGate.js` currently uses calendar CURRENT_DATE and ignores open trades and must be fixed before live E1/E2/P1 use; (ii) E1/E2/P1 do not flatten open trades so single-day losses can still exceed $400/$250; (iii) forward validation (60 paper sessions) tests mechanics only (trades/day, intraday MTM trough quantiles inside the 90% predictive band), never P(pass).

5.7 Identity & unit tests (build).
- R0 reproduces unified_account.py's mainMetrics (`today`) and asOf (`as_of`) daily/total P&L identically.
- j146.run_live_like_book(..., dll=T.DAILY_LOSS_LIMIT_USD) matches existing j146 identically; dll=None removes DLL_1K.
- pass_race.race_intraday(..., block_days=None, open_pnl_mode=None) is byte-identical to existing race_intraday.
- Synthetic unit tests pass for: circular stationary block bootstrap (`block_days=1` == iid); chronological `t_exit <= t` realized updates (no fired_at lookahead); bound ordering `(b) <= (c) <= (a)` on overlapping synthetic trades; P1 latching, P2 planned-risk/cushion check, P3 permanent freeze; `own-demeaned`; and `0` trades spanning 17:00-18:00 ET.

## 6. Result (look 808, 2026-12-03 ~07:15 ET; user revived the parked row 2026-12-03 'run the 2k odds check'; built and run by Claude, Gemini paused; the planned Opus final check of the build was NOT done; `scratch/fire_sim/risk_of_ruin_2k.json`, script `scripts/fire_sim/risk_of_ruin_2k.py` 6b455063)
**Verdict (5.6): no simple rule materially improves the pass odds.** No rule reaches +0.05 with an outer CI above 0 in all three primary cells.

Identities: R0 reproduces the card exactly (today's rules +$4,181.05 / 556 filled trades; as-of -$2,480.45 / 756); 0 trades span 17:00-18:00;
every trade has bars; at most 4 trades open together. Synthetic tests 8/8. Bound (c) primary, mean block 5, 20,000 paths, horizon 1,500.

| P(pass) (bound c) | R0 | E1 $400 DLL | E2 $250 DLL | P1 day stop | P2 risk cap | P3 cushion < $600 |
|---|---|---|---|---|---|---|
| today's rules, as is (HINDSIGHT, not forward odds) | 0.381 | 0.374 | 0.413 | 0.409 | 0.202 | 0.219 |
| today's rules, own-demeaned (zero edge) | 0.249 | 0.257 | 0.264 | 0.276 | 0.262 | 0.191 |
| as-of, as is | 0.220 | 0.212 | 0.246 | 0.216 | 0.099 | 0.150 |
| as-of, own-demeaned (zero edge) | 0.268 | 0.275 | 0.261 | 0.259 | 0.252 | 0.203 |
- Outer bootstrap (500 x 2,000, paired delta vs R0, 90%): every rule's interval includes 0 except P3 as-of as-is (-0.12 .. -0.003, worse).
  Best showings: E2 +0.026 (as-of as is, CI -0.008 .. +0.096), P1 +0.027 (today own-demeaned, CI -0.02 .. +0.11). Window uncertainty is
  large: R0 as-of as-is P(pass) 90% 0.03 .. 0.44.
- Attempts resolve fast: median 12-18 sessions; P(bust within 60 sessions) 0.61-0.78 for R0 / E / P1. Unresolved at 1,500: 0 for R0 / E / P1.
- P2 and P3 are "slower, not safer": once the cushion is small they stop trading (P2's cap falls below every trade's planned risk), so 62-77%
  of attempts never finish; they cut busts by freezing, not by surviving.
- Bounds (as-of as is, R0): P(pass) realized-only 0.233 / sum-of-MAEs 0.214 / synchronous 0.220. Mean block 5 / 10 / 20: 0.220 / 0.229 / 0.228.
- Diffusion benchmark (daily mean, SD): today's +$40 / $593 -> 0.31; as-of -$24 / $614 -> 0.18 (same order as the race).
- In words: at zero edge B0 passes about 25-27 attempts in 100 (about 4 attempts, i.e. 4 fees, per pass); as-of as traded about 22 in 100
  (~4.5). Daily swings (~$600 SD) are large against a $2,000 trailing floor, so most attempts end within 3-4 weeks.
- Warnings that stand before any evaluation purchase (5.6): `dllGate.js` uses calendar CURRENT_DATE and ignores open trades (fix before
  any live E1 / E2 / P1); E1 / E2 / P1 do not flatten open trades; a forward paper check tests mechanics only, never P(pass).
