# F1 trend (time-series momentum) across NQ / ES / RTY / ZN / 6E: prereg FROZEN (2026-12-03 11:58 ET, v2 as drafted 11:52 ET)

Family `f1_trend_20261203`, quant toolkit step 4 (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 5, 12.3, 14, 19; register row 261).
Status: FROZEN on the user's go 2026-12-03 ("Freeze them and continue"), after the J214 Hydrogen High critique (FREEZE AFTER EDITS: all
10 accepted, the key claims re-checked by Claude, see the change log). Family / claim `f1_trend_20261203`, register row 262. Runner
`scripts/quant/f1_trend_run.py` (one window per call; it logs the look first; the code hashes are stored in each look's notes). Library
`scripts/quant/f1_trend.py`, 22 / 22 synthetic checks. Screen and Confirm are opened under this go; the Vault needs the user's own go.

## The question
Does a market's own past return (1 to 12 months) predict its next day's direction in our five futures, after costs, beyond the same
long / short / flat mix placed at random times? Published basis: Moskowitz, Ooi and Pedersen 2012 (58 futures, decades). Bucket:
PERSONAL (multi-day holds). PROP is NOT read here: a daily stance cannot be flat by 16:59. A same-day form would be its own prereg.

## Data (all through scripts/quant/panel.py `load()` / `asof()`; no local copies)
- Daily panel per root: `px_ratio` (ratio-adjusted, causal) for signals; same-contract `ret` for returns; `mark` for costs; `roll`.
- Marks: NQ / ES / RTY 16:00 ET, ZN / 6E 15:00 ET. A day with no mark: the weight is held (no trade without a price). A held day whose
  `ret` is NaN (`ret_break`) is UNPRICED: excluded from scoring and counted.
- Windows (each opened ONCE, in this order):
  | Window | Dates | Opened by | Role |
  |---|---|---|---|
  | Screen | 2016-09-09 .. 2022-12-31 | the freeze (one look) | futility check 1 + secondary cells |
  | Confirm | 2023-01-01 .. 2025-05-16 | a second look, only if check 1 passes | futility check 2 (Screen + Confirm) |
  | Vault | 2010-03-11 .. 2016-09-08 (no RTY) | the user's go (the vault's frozen-test use), only if check 2 passes | out-of-time, older era |
  | Sealed | 2025-05-17 .. 2026-06-14 | NOT used by this prereg | |
- Warm-up stays INSIDE each window: no prices from another window are read, even as lookback inputs. A lookback is flat until it has
  L rows inside its window (Confirm loses ~43% of its days for L = 250). RTY data starts 2017-06-08.

## The rule (frozen at the freeze; no tuning)
1. Per market and lookback L in {20, 60, 120, 250}: `s_L(t) = sign(log px_ratio(t) - log px_ratio(t-L))` at day t's mark (known at
   `avail_utc`, cv-118), held from mark t to mark t+1.
2. Ensemble per market: the mean of the available s_L (values in [-1, 1]; a standard CTA blend, no lookback chosen). L = 5 is outside
   the published 1-12 months and fights short-term reversal in equities: it is a secondary cell only (J214 edit 7).
3. Volatility scaling: `sigma(t)` = EWMA standard deviation of daily `ret` with a 60-day center of mass, using marks up to t only, and
   requiring 60 or more valid returns. The weight is `s(t) x (sleeve target / sigma(t))`, with leverage capped at 3x notional.
4. Three equal-risk sleeves: EQUITIES (NQ, ES and RTY, each member's weight divided by the members available that day), ZN, and 6E.
   Each sleeve targets 10% / sqrt(3) a year. A missing sleeve gives its risk to nobody (no re-levering).
5. Costs: PERSONAL fee $2 round trip (PROVISIONAL) + 1 micro tick slippage per side; one extra round trip per roll held through. In
   return terms that is side cost / (mark x $ per point of the micro): MNQ / MES / M2K, MTN for ZN (about 1.4x ZN's duration, noted),
   M6E for 6E.
6. Execution at the mark price (decision at `avail_utc` = mark time). That is optimistic by about one minute; the slippage tick covers
   part of it. Sensitivity: execution one day later.

## Primary test (ONE test; the verdict). Code: f1_trend.primary_verdict
The ensemble portfolio's daily net return, pooled over Screen + Confirm + Vault (about 14 years). No window alone has the power, and no
selection happens anywhere in the primary, so pooling does not leak (J214: valid; a left-tail futility stop keeps type I error <= alpha).
PASS requires ALL of:
- all three windows opened;
- stationary-bootstrap p(mean > 0) <= 0.05 (validate.stationary_boot_p);
- the NET circular-shift placebo p <= 0.05 (f1_trend.placebo_p: every market's weights shifted by the same offset within each window,
  1,000 shifts, costs charged on the shifted weights, equity members re-split among those present at both dates; pooled day-weighted);
- a positive mean in at least 2 of the 3 windows;
- PSR (the deflated Sharpe at n_trials 1) >= 0.95.
REPORTED, NOT GATING:
- the deflated Sharpe at n_trials = 14 (the families on this history) and at the domain-group look count (79 today). Gating on 79 would
  need a portfolio Sharpe of about 1.1, beyond any plausible trend effect, which makes the test undecidable (J214 edit 2). F1 is a single
  literature-driven test, not one chosen from those looks.
- causally demeaned returns: a diagnostic only, known to be biased low (on pure noise it scores 0.27 Sharpe lower than raw; Claude's
  audit, 30 seeds); the net placebo is the drift control.
Futility: (1) after the Screen, if the mean is negative with t <= -1.0, stop: NOT SHOWN, and Confirm and Vault stay closed for F1. (2)
Before the Vault, the same test on Screen + Confirm pooled. A stop also blocks every secondary read of the later windows.

## Synthetic power of the FULL PASS rule (test_f1_trend.py, 30 seeds each, window lengths as above, no data)
| Made-up market | Passes the full rule |
|---|---|
| Planted trend, sleeve Sharpe ~0.45 (portfolio ~0.88) | 24 of 30 |
| Pure noise | 1 of 30 |
| Rising market with no timing skill (drift only) | 1 of 30 |
J214's own simulation without the demean gate: about 0.85 power at a sleeve Sharpe of 0.4, 0.00 false passes on noise and 0.03 on drift.
With the draft's demean gate the power was only 13-20%: that gate is gone.

## Secondary (descriptive leads, not the verdict)
- 15 cells (L in {5, 20, 60, 120, 250} x 3 sleeves) + 5 per-lookback portfolios, net of costs. On the Screen: Romano-Wolf (FWER 0.10) and
  SPA. Surviving cells are re-read ONCE on Confirm + Vault pooled (Holm 0.10), only where futility did not stop. Effective trials reported.
- Sensitivities (reported only): execution one day later; 2 ticks of slippage; sign only (no volatility scaling).

## PERSONAL feasibility (f1_trend.micro_rounding; descriptive)
At a 10% target, the rule asks for a fraction of a micro in each equity market. It rounds to zero micros at $4,000: about $5 a day of
risk per equity market against roughly $480 a day for 1 MNQ. The report shows, at capital $4k / $10k / $25k / $50k / $100k / $250k /
$400k:
- the share of days with at least one micro, per market;
- the 1-micro daily dollar swing, and its implied annual volatility as a share of capital.
That answers "what capital does this rule need?", and whether a 1-micro M2K / M6E / MTN version is a sensible small-account form. Any
such form would be a separate prereg. evaluate.personal_eval runs on the rounded micros at the capitals where they are non-zero.

## Descriptive regime transition matrix (DESCRIPTION, no p-values, gates nothing; f1_trend.regime_days + transition_summary)
- State per month, causal: STRESSED if the equity sleeve's ex-ante sigma at the previous month's end is above the median of the 12
  month-ends before it, else CALM.
- Report the month-to-month transition counts, plus the day-weighted mean net return and hit rate per state and per transition
  (calm->calm, calm->stressed, stressed->calm, stressed->stressed), for the portfolio and each sleeve.
- Pooled once all opened windows are in. Cells under 20 months are flagged thin, and Confirm alone has only about 13 usable months.

## Next-step tree
- PASS: F1 goes to the co-024 forward queue (scored with e-BH). It becomes the PERSONAL candidate with the capital the rounding table
  says it needs, and the primary signal for a meta-labeling retry (J213 #8). PROP stays untouched.
- NOT SHOWN at a futility stop: park F1 with this autopsy; the windows not opened stay unspent for F1.
- NOT SHOWN pooled: this is the 1st adequately powered null (synthetic power about 0.8 at a sleeve Sharpe of 0.45). A 2nd
  pre-registered null (the sealed year or forward) retires F1 in these markets; only the user revives it (co-025 spirit).
- Failure autopsy (whichever way): per-sleeve and per-lookback tables, the transition matrix, costs vs gross, unpriced-day counts.

## Registration at the freeze
The runner `scripts/quant/f1_trend_run.py` (separate from the library):
- logs the look first (`tests` = 1 for the primary, with the secondary count separate);
- opens exactly one window per invocation and refuses Confirm or Vault if futility stopped;
- uses `allow=('vault',)` only with the user's go.
Also at the freeze: the family is added to domain_groups.json, the register row is written, and build_research_index.mjs is run; the
claim is recorded at the result.

## Change log
- v1 11:23 ET: draft. 11:26 ET: the synthetic plant showed a 252-day trailing demean erases a real ~120-day trend, so it was switched to
  an expanding mean.
- v2 11:52 ET, after J214 (scratch/hydrogen_queue_reports/J214.md, FREEZE AFTER EDITS, 10 edits). Claude re-checked the two claims
  that changed the verdict before accepting them:
  - the expanding demean is biased (pure noise: SR -0.10 raw vs -0.37 demeaned, paired difference -0.27, standard error 0.02);
  - validate.trial_count('nq_es_10y_2016_2025') = 79.

  Edits:
  1. demean is diagnostic only;
  2. the gate is PSR, with the DSR reported;
  3. missing-mark / ret_break handling;
  4. NaN override rows are excluded, never scored as 0 - cost (a real bug, also caught by the new test);
  5. the placebo is net of costs, with sleeves re-split at the target date;
  6. a positive mean in 2 of 3 windows, plus a second futility stop;
  7. L = 5 is secondary only;
  8. the capital / rounding table;
  9. the transition matrix is per sleeve, day-weighted, pooled and thin-flagged;
  10. tests 13 -> 21 (all PASS, scratch/quant/f1_trend_selftest.log).
- FROZEN 11:58 ET on the user's go. Added at the freeze: the sign-only sensitivity is implemented as `sigma_mode='first'` (a constant
  scale from the first available sigma in the window, causal), with check 22. The runner was dry-run end to end on synthetic panels with
  no ledger row before the first real look.
- 12:45 ET (commit 319c6ba3 time) post-verdict data note: the vault look ran on a panel whose 2011-2014 roll switched NQ / ES early 7 times (stray weekend / Good Friday prints; found by J215, fixed in roll_full.py, panel rebuilt). Not re-run (one look per window); see docs/KNOWN_ISSUES.md 2026-12-03 roll.py entry.
