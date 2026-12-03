# Quant toolkit plan: hunting hours-to-days edges across markets, the way a fund would (design, register row 261)

Status: PLAN 2026-12-03 for the user (asked: "add all of these in ... how to use them either for me personally or for the models
themselves ... write me a plan"). Each strategy family below gets its own frozen prereg before any look. Nothing here places an order;
anything live needs hr-031 + hr-073 + the user's go. Author: Claude (Gemini paused).

## 1. The short version
- The edge does not come from a library. Funds use mostly free tools. What they do differently is (a) test many markets and slower
  horizons, where costs stop mattering, and (b) refuse to fool themselves: every idea tried is counted, every result is discounted for it.
- We already own most of (b). It is scattered across three folders; step 1 joins it into one kit every test must use.
- What we lack is (a): a multi-market, hours-to-days research setup. That is steps 2-5.
- Your instinct fits the evidence: fewer, longer trades (a couple of hours to a couple of days) are where the documented, durable
  edges live, and where $3 of costs is noise instead of most of the profit.

## 2. What we already have (more than it looks)
| Fund tool | What it stops | Where it lives now |
|---|---|---|
| Purged + embargoed walk-forward splits (Lopez de Prado 2018) | Training on information from the test period | `scripts/msm/cv.py`, `scripts/stat_model/htf_direction.py` |
| Deflated Sharpe ratio (Bailey & Lopez de Prado 2014) | A good-looking result that is just the best of many tries | `scripts/stat_model/train.py` `deflated_sharpe()` |
| Probability of backtest overfitting, CSCV (Bailey et al. 2017) | Picking the best parameter set from a sweep | `train.py` `pbo_cscv()` |
| Stationary / block bootstrap | Treating clustered days as independent | `train.py`, `scripts/edge_plan/intraday_momentum.py` |
| Placebo (random side / random timing) | Crediting a rule for what any rule of that shape gets | `scripts/mining/evidence.py`, every recent prereg |
| Anytime e-values, e-BH, CUSUM | Peeking at forward results until they look good | `scripts/mining/evidence.py`, `outcome_gate.py` |
| Trial ledger | Forgetting how many ideas were tried | `research_looks` (every look, with its test count) |
| GARCH volatility (`arch`), hidden-Markov regimes (`hmmlearn`), change points (`ruptures`), fast sweeps (`vectorbt`) | (tools) | installed in `scratch/.venv`; `arch` and `hmmlearn` already used |
Not bought: mlfinlab (Hudson & Thames, now paid). Every piece of it we need is already above or small to write.

## 3. What is missing
| Gap | Why it matters | Step |
|---|---|---|
| One shared validation module | Today each script re-implements its own checks (cv-077, hr-022); one copy, tested once, used by all | 1 |
| Deflated Sharpe fed by the REAL trial count from the ledger | The discount is only honest if it counts every idea tried, automatically | 1 |
| A multi-market hourly / daily panel with roll-adjusted prices | Multi-day trades cross contract rolls; today's stitched series is raw per contract | 2 |
| Costs and specs for micro contracts beyond MNQ (MES, M2K, FX / rates micros) | Never copy a $/pt constant without checking (hr-005); verify from CME before use | 2 |
| Strategy families at hours-to-days horizons | Everything tested so far was minutes-to-hours on NQ alone | 3-5 |
| A sizing layer that uses the size forecast | The one proven skill (size) gets the job it is good at: risk per trade | 6 |

## 4. How it gets used
**For the models.**
- Every model and test (stat model, setup tests, new families) runs through the step-1 kit, so results are comparable and honest.
- A new model family: slower, multi-market strategies (section 5), judged the same way.
- The size forecast becomes the sizing engine: more contracts when moves are forecast small, fewer when large (volatility
  targeting; Moreira & Muir 2017 showed it improves risk-adjusted returns of plain market exposure). Your evaluation allows up to ~30
  micros at once, so this lever exists.

**For you personally.**
- One phone card at 18:00 and 09:00 with only what changes a decision: each market's trend state, the risk regime, the size forecast,
  and event days ahead (FOMC, CPI, month-end). Paper-only labels until a family is proven.
- Before you ever buy an evaluation: the pass-odds simulator (row 243's engine) run on the exact proven book, so you see the odds and
  the expected fees per pass first.

**For the research process.**
- New ideas are screened on 2016-2022, confirmed on 2023-01..2025-05-16, and (when it arrives) confirmed again on 2010-2016. Survivors
  go to forward paper slots scored by the e-value engine. The sealed year stays sealed unless you say so.

## 5. Strategy families to test first (hours to days), in order
Each one is a published, mechanism-backed effect. Our own test decides if it still works on our markets after costs.
| # | Family | What the research says | Our markets | Trades / year (rough) |
|---|---|---|---|---|
| F1 | Trend with volatility targeting | Moskowitz, Ooi, Pedersen 2012: a market's own past return predicts its next, across 58 futures; works best diversified | NQ, ES, RTY, ZN, 6E | many (daily stance) |
| F2 | Calendar: pre-FOMC drift, turn of month | Lucca & Moench 2015: US stocks rose in the 24 h before scheduled FOMC announcements; turn-of-month returns (Ariel 1987; Lakonishok & Smidt 1988) | NQ, ES | ~8 FOMC + 12 month-ends |
| F3 | Risk regime from the VIX futures curve | Contango = calm, backwardation = stress; your own read 'falling VIX = calm = up' (grind-up x falling VIX lead, p 0.026) | NQ, ES stance by VX curve | daily stance |
| F4 | Busy down days, held longer | Row 259's lead (busy sell-offs keep falling into the close), extended into the next session | NQ, ES | ~40 |
Not repeated (already tested or parked): overnight drift (C1, ~0 since 2021), intraday ES-vs-VIX divergence (row 246), style routing
(row 256), size filters on setups (row 241).
Speed check before each prereg: the family must be decidable on the history in one run at an effect that matters (plan rule, 12-03).

## 6. The account rules shape the design
- Flat during the 17:00-18:00 break, re-open at 18:00: a multi-day hold = close at 16:59 and re-enter at 18:00 every day. Every test
  charges those two extra trades and the reopen gap.
- $2,000 trailing floor that counts intraday dips: a multi-day position needs a stop sized to the current cushion. Families are judged
  on pass odds (row 243 engine), not on Sharpe alone.
- Products: whether the evaluation allows micros other than MNQ (MES, M2K, FX / rates micros) is NOT known. Until you confirm, the
  other markets serve as signals for NQ (cross-market) rather than as things to trade.

## 7. Steps, effort, and what each one delivers
1. **One validation kit** (~half a day). `scripts/quant/validate.py`: purged / embargoed walk-forward splits, stationary + block
   bootstrap, placebo helpers, deflated Sharpe with the trial count read from `research_looks` by family, PBO by CSCV, re-exported
   e-values. Lifted from the existing code (one copy), with synthetic tests: a no-edge series must fail at the stated rate, a planted edge
   must pass (cv-120). New scripts must import it; old ones stay as they are.
2. **Multi-market panel** (~1 day). `scripts/quant/panel.py`: hourly and daily bars for NQ, ES, RTY, ZN, 6E and the VX front / second
   month from the 1-minute files; ratio-adjusted continuous prices at the causal roll; the 17:00 break built in; costs per contract
   verified from CME. Arrival checks only (coverage, price scale, rolls). No returns read.
3. **F1 trend screen** (~1 day). Frozen prereg -> one look on 2016-2022 -> confirm on 2023-2025 if it survives.
4. **F2 calendar screen** (~half a day). Same path; power check first (few events a year).
5. **F3 / F4** (~1 day each). Same path. F3 also tests the HMM / change-point regime tools against the plain VX-curve rule.
6. **Sizing layer** (~1 day). Volatility targeting with the size forecast on every survivor; judged on pass odds.
7. **Forward and stack.** Survivors go to forward paper slots (the evidence engine scores them nightly, counts only). Survivors are
   combined with equal risk weights (no weight optimizer on short data). Sim1 only via hr-031 + hr-073 + your go.
8. **The 2010-2016 vault** (when the data arrives). One batch confirmation of every survivor, your go per use.

## 8. Ground rules (what keeps this honest)
- Every look logged before it runs; every family frozen before its look; one look per window.
- Deflated Sharpe counts every trial in the family. Any parameter sweep also reports PBO; a sweep winner with PBO > 0.5 is not a result.
- No more than 8 families queued at once (co-024). Each gets a next-step tree and a retire rule (co-022, co-025).
- No hindsight: decisions use only data before the decision time (hr-020); minute bars are stamped at their start (cv-118).

## 9. Honest expectations
- These are the most durable edges funds know, but each is modest per market. Trend in particular earns from diversification, and five
  markets is a small book. A realistic good outcome is one or two small, proven pieces, not a big single edge.
- A family failing on our markets is useful: it closes a door cheaply, in an hour, instead of after months live.

## 10. Your decisions
- D1: may the evaluation trade micros other than MNQ (MES, M2K, FX / rates micros)? If not, other markets are signals only.
- D2: multi-day holds with the daily 16:59 close / 18:00 re-open: OK to design around?
- D3: order of families (proposed F1 -> F2 -> F3 -> F4)?
- D4 (pending already): the 2010-2016 data source.

## 11. Register and links
Register row 261. Builds on: `docs/EDGE_FACTORY_DESIGN_20261202.md` (find / ride / retire loop), the mining registry
(`scripts/mining/registry.mjs`), row 243 (pass odds), rows 259 / 260 (this morning's tests).

## 12. AMENDMENTS after the J212 Hydrogen High critique (2026-12-03 08:45, Claude-audited; these SUPERSEDE sections 4-7 where they conflict)
Report `scratch/hydrogen_queue_reports/J212.md` (READY AFTER EDITS, 8 edits). Claude re-checked the key claims before accepting:
- CONFIRMED by synthetic re-run: `train.py` `pbo_cscv()` returns PBO 1.0 for 2 configs when the in-sample winner wins out of sample
  every time, and 0.72 (not ~0.5) on 20 pure-noise configs: it overstates overfitting (rank never reaches (K-1)/K + the `<= 0` count).
  `deflated_sharpe()` returns 1.0 for a NEGATIVE-Sharpe series when n_trials = 1 (sr0 = -inf) and divides by zero at 0; it assumes
  independent days. Past impact: none decided a verdict (v1 stat model reported both, its PASS gate used neither; called with 36 configs).
  A second copy, `scripts/ml_meta_labeling/deflated_sharpe.py` (used, reported-only, by msm evals), was not audited: the kit picks ONE.
- CONFIRMED: RTY data starts 2017-06-08; the 2026 VX files start only weeks before the prior contract's expiry (second month missing in
  stretches; mostly inside the sealed year anyway); power arithmetic for F2 (50 scheduled FOMC in the screen -> 80% MDE ~0.45%).
- CONFIRMED (math): under the trailing $2,000 floor, pass odds depend on mean / variance of daily P&L; scaling size up by k divides it
  by k, pulling P(pass) toward the zero-edge 0.22. With a real edge and no deadline (time is free), SMALLER size passes MORE often.
Amended plan:
1. **Kit (step 1)**: one deflated Sharpe (n_trials clamped >= 1 with PSR at sr0 = 0 for 1; optional cross-trial SR variance; effective
   sample size for autocorrelated P&L); PBO with midranks / (K + 1), strict `< 0`, a risk-adjusted metric, purged block edges; trial count
   summed over a `domain_group` (related families on the same history), not one prereg's family. Synthetic tests exactly as J212 section 2.
2. **Panel (step 2)**: store BOTH ratio-adjusted series (signals, % returns) and raw contract prices with explicit rolls (points / $ P&L,
   roll cost charged); monthly VX roll parsing; root-specific session clocks (no 16:15 halt in ZN / 6E; VX sampled 16:00-16:14 ET);
   `vx_pair_valid` flag; RTY from 2017-06-08; decisions read only bars that closed before the decision (cv-118).
3. **Families**: F1 trend is the ONLY first screen (lookbacks 5 / 20 / 60 / 120 / 250 days, daily stance, per market + correlation-aware
   equal risk: equities as ONE bucket, ZN, 6E). It is marginal on 2016-2022 alone (~51% power at a per-market Sharpe of 0.4) and cannot be
   confirmed on 2023-2025 alone: the 2010-2016 data (D4) is what makes it decidable. F2 calendar: DEFERRED (fails the speed check) unless
   pooled across NQ / ES / RTY / ZN. F3: DEFERRED (VX-on-NQ/ES already screened, rows 245 / 246); only a VX roll / carry form later.
   F4: DROPPED until the 2010-2016 vault (row 259 speed check).
4. **Controls** on every family: a random-timing placebo with the SAME long / short / flat shares (circular block shift), and causally
   demeaned returns, so a pass is timing, not 2016-2025's rise.
5. **Sizing (step 6)**: no leverage-up vol targeting. Size only DOWN (0 or 1 micro when the forecast move is large against the current
   cushion); every sizer judged on P(pass) and fees per pass with `scripts/fire_sim/risk_of_ruin_2k.py`, never on Sharpe alone.
6. **Multiple testing**: Holm within a family AND across all families screened on the same history; forward survivors join the ONE
   co-024 queue (max 8) scored with e-BH; no second queue.
7. **Phone card**: no display-only lines. Each line maps to a frozen action (event blackout, size cap, cushion pause) with a logged tag;
   strategy lines only after a forward confirmation.
8. Any pass on 2016-2025 is a LEAD until confirmed on 2010-2016 or forward.
