# F1 trend (time-series momentum) across NQ / ES / RTY / ZN / 6E: prereg DRAFT (2026-12-03 11:23 ET)

Family `f1_trend_20261203`, quant toolkit step 4 (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 5, 12.3, 14, 19; register row 261).
Status: DRAFT for the user's approval. NOTHING is frozen, no outcome has been read, and no look is logged. Freezing = the user's go;
then the look is logged, the claim is recorded and the register row is added BEFORE the first run (co-023, hr-023).

## The question
Does a market's own past return (5 to 250 trading days) predict its next day's direction in our five futures, after costs, beyond
(a) the same long / short / flat mix placed at random times and (b) the markets' general rise? Published basis: Moskowitz, Ooi and
Pedersen 2012 (58 futures, decades). Bucket: PERSONAL (multi-day holds). PROP is NOT read here: a daily stance cannot be flat by 16:59.
A same-day form would be its own prereg.

## Data (all through scripts/quant/panel.py `load()` / `asof()`; no local copies)
- Daily panel per root: `px_ratio` (ratio-adjusted, causal) for signals; same-contract `ret` for returns; `pts` + `roll` for $ P&L.
- Marks: NQ / ES / RTY 16:00 ET, ZN / 6E 15:00 ET. Rows with `ret_break` or no mark: flat, return not scored (counted and reported).
- Windows (each opened ONCE, in this order):
  | Window | Dates | Opened by | Role |
  |---|---|---|---|
  | Screen | 2016-09-09 .. 2022-12-31 | the freeze (one look) | futility check + secondary cells |
  | Confirm | 2023-01-01 .. 2025-05-16 | a second look after the screen | out-of-time |
  | Vault | 2010-03-11 .. 2016-09-08 (RTY none) | the user's go (one frozen-test use) | out-of-time, older era |
  | Sealed | 2025-05-17 .. 2026-06-14 | NOT used by this prereg | |
- Warm-up stays INSIDE each window: no prices from a closed window are read, even as lookback inputs (a lookback cell is flat until it
  has L valid marks inside its window). RTY data starts 2017-06-08.

## The rule (frozen at the freeze; no tuning)
1. Per market and lookback L in {5, 20, 60, 120, 250}: `s_L(t) = sign(log px_ratio(t) - log px_ratio(t-L))`, computed at day t's mark
   (known at `avail_utc`, cv-118), and held from mark t to mark t+1. Zero or missing means flat.
2. Ensemble per market: `s(t) = mean of the available s_L(t)` (values in [-1, 1]; a standard CTA blend, no lookback chosen).
3. Volatility scaling: `sigma(t)` = EWMA standard deviation of daily `ret` with a 60-day center of mass, using marks up to t only, and
   requiring 60 or more valid returns. Weight `w(t) = s(t) x (tgt / sigma(t))` with leverage capped at 3x notional.
4. Correlation-aware equal risk across three sleeves: EQUITIES (NQ, ES, RTY averaged as one sleeve), ZN, 6E. Each sleeve gets 1/3 of
   the risk; the target is 10% a year for the portfolio. A missing market drops out of its sleeve; a missing sleeve gives its risk to
   nobody (no re-levering).
5. Costs: PERSONAL fee $2 round trip (PROVISIONAL) + 1 micro tick slippage per side; one extra round trip per roll held through. In
   return terms that is the cost per unit of turnover = side cost / (mark x $ per point of the micro). The micros are MES, MNQ and M2K;
   MTN stands in for ZN (with a duration mismatch, noted); 6E uses M6E.

## Primary test (ONE test; the verdict)
The ensemble portfolio's daily net return. The final verdict is pooled over Screen + Confirm + Vault (about 14 years), because no
window alone has the power (arithmetic below). No selection happens anywhere in the primary, so pooling does not leak.
PASS requires ALL of:
- stationary-bootstrap p(mean > 0) <= 0.05 (validate.stationary_boot_p, Politis-White block length);
- circular-shift placebo p <= 0.05 (validate.placebo_p on the portfolio weights, same long / short / flat shares, 1,000 shifts);
- the same rule on causally demeaned returns (ret minus the mean of ALL earlier in-window returns, expanding, >= 250) has a positive
  mean with bootstrap p <= 0.10;
- deflated Sharpe >= 0.95 with n_trials = validate.trial_count('nq_es_10y_2016_2025') after this family is added to that group;
- the same sign in at least 2 of the 3 windows (reported per window, not tested per window).
Futility stop after the Screen: if the screen mean is negative with t <= -1.0, stop, record NOT SHOWN, and do not open the Confirm or
the Vault for F1 (this saves the vault's one use). Otherwise continue whatever the screen shows: a merely weak screen is expected.

## Secondary (descriptive leads, not the verdict)
- 15 cells (5 lookbacks x 3 sleeves) + 5 per-lookback portfolios, each net of costs. On the Screen: Romano-Wolf (validate.romano_wolf,
  FWER 0.10) and SPA (any beats zero). Cells that survive the screen are re-read ONCE on Confirm + Vault pooled (Holm 0.10). Effective
  trials (validate.effective_trials) are reported.
- Sensitivities (reported only): execution one day later; 2 ticks of slippage; no volatility scaling (sign only).
- PERSONAL dollars ($4,000, loss limit $1,000 PROVISIONAL): whole micros (round the vol-scaled target; 0 when it rounds to 0) through
  evaluate.pnl_from_positions -> personal_eval + personal_size_table (capital $2k / $4k / $10k / $25k). Expected finding: at $4k, one
  MNQ (about $500 of daily swing) is far above a 10% target, so most cells round to 0 or 1 micro. The table says what capital the rule
  needs, rather than testing it.

## Descriptive regime transition matrix (labeled DESCRIPTION, no p-values, gates nothing)
- State per month, known causally at the month's start: STRESSED if the equity sleeve's ex-ante sigma is above its own trailing 12-month
  median (rolling, hr-003), else CALM.
- Report: the 2 x 2 month-to-month transition matrix (counts and shares); the ensemble's mean net return and hit rate in each state
  and in each transition (calm->calm, calm->stressed, stressed->calm, stressed->stressed); and the same split per sleeve. Computed per
  window as each opens. It answers "where does trend earn?" (literature: crisis months). It is never a filter in this prereg.

## Power (normal approximation, one-sided 0.05; computed 11:22 ET, no data)
| Sleeve Sharpe | Sleeve correlation | Screen 6.0y | Confirm 2.3y | Vault 5.5y | Pooled 13.8y |
|---|---|---|---|---|---|
| 0.3 | 0.0 / 0.2 | 0.35 / 0.28 | 0.20 / 0.16 | 0.33 / 0.27 | 0.61 / 0.49 |
| 0.4 | 0.0 / 0.2 | 0.52 / 0.42 | 0.28 / 0.22 | 0.49 / 0.39 | 0.82 / 0.70 |
| 0.5 | 0.0 / 0.2 | 0.68 / 0.56 | 0.37 / 0.30 | 0.65 / 0.53 | 0.94 / 0.86 |
Honest expectation: trend in these markets was weak in the 2010s (a poor CTA decade), so a NOT SHOWN is a real possibility. Only the
pooled reading can decide it.

## Next-step tree
- PASS: F1 goes to the co-024 forward queue (scored with e-BH). It becomes the PERSONAL candidate with a capital requirement from the
  size table, and the primary signal for a meta-labeling retry (J213 #8). PROP stays untouched.
- NOT SHOWN with the screen futility stop: park F1 with this autopsy; the vault stays unspent for F1.
- NOT SHOWN pooled: this is the 1st adequately powered null (power about 0.7-0.8 at a sleeve Sharpe of 0.4). Retire rule (co-025
  spirit): a 2nd pre-registered null (e.g. on the sealed year or forward) retires F1 in these markets; only the user revives it.
- Failure autopsy (whichever way): per-sleeve and per-lookback tables, the transition matrix, costs vs gross.

## Registration at the freeze (not done yet)
validate.py / evaluate.py / panel.py only; the script `scripts/quant/f1_trend.py` is built and its synthetic test (planted trend ->
PASS, pure noise -> placebo p ~ uniform, a drift-only market -> fails the demeaned check) passes BEFORE the look; family added to
domain_groups.json; research_looks row (screen); record_claim at the result; register row; build_research_index.mjs.

## Draft change 1 (11:26 ET, from the synthetic checks; no data read)
`scripts/quant/f1_trend.py` + `test_f1_trend.py` built: 13 / 13 synthetic checks PASS (log scratch/quant/f1_trend_selftest.log).
The first run caught a flaw in this draft's own control. A 252-day trailing demean ALSO erases a real trend that lasts about 120 days
(planted trend: demeaned p 0.41, so a true edge would have failed). The control is now an EXPANDING causal mean (all earlier in-window
returns). It still rejects a drift-only market in 10 of 10 seeds, and the planted trend passes every check (boot p 0.0005, placebo
0.003, demeaned 0.0005). Pure noise: placebo p mean 0.50, full PASS in 0 of 30 seeds.
