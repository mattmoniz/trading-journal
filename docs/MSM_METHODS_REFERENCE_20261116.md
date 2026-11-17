# Market-state model: methods reference (2026-11-16 ~22:40 ET; companion to docs/MARKET_STATE_MODEL_PLAN_20261116.md)

User 2026-11-16: "Build it to spec. Read trading research." Every method in `scripts/msm/` follows the published definition below; deviations are stated with the reason. Sources were read on 2026-11-16 (abstracts, library documentation and book notes; where only a secondary source was available it is marked SECONDARY).

## 1. Event sampling: symmetric CUSUM filter (Lopez de Prado 2018, AFML ch. 2.5.2.1)
y_t = log price change between consecutive 1-minute closes (NQ, front month, never across a stitch). S+_t = max(0, S+_{t-1} + y_t - E_{t-1}[y_t]), S-_t = min(0, S-_{t-1} + y_t - E_{t-1}[y_t]); with E_{t-1}[y_t] = 0 (the AFML snippet). An event fires at t when S+_t > h_t or S-_t < -h_t, and the triggering sum resets to 0. Deviation (stated): h_t = m x sigma_t (time-varying, the EWMA sigma of section 2) instead of a constant, so the event rate does not swing with the volatility regime; m is fixed outcome-blind for a target density. Control: a random-clock sample of the same size per session (house rule, plan section 3 A4).

## 2. Volatility: EWMA of 1-minute log returns
sigma_t^2 = lambda sigma_{t-1}^2 + (1 - lambda) y_t^2 (RiskMetrics form; AFML's getDailyVol uses an EWM std of returns). Span chosen outcome-blind by the one-step-ahead QLIKE of the squared return on explore (a variance forecast fit, no label involved). Session gaps: the first return of a session uses the open versus the prior close and is winsorised at 5 sigma (an overnight gap is not intraday volatility).

## 3. Labels: triple barrier (AFML ch. 3.4) and meta-labeling (ch. 3.6)
Horizontal barriers at +/- multiples of u = sigma_t x sqrt(H) points around the entry price; vertical barrier at t + H minutes (session-capped). Label = the first barrier touched, resolved on ticks (exact first passage). TIME-OUT kept as its own class (AFML allows sign(return) or 0 at the vertical barrier; we keep the class AND the marked return). Asymmetric boxes (stop 1u, targets 2u / 3u) are the AFML 'profit-taking / stop-loss multipliers' [pt, sl] = [2, 1], [3, 1]. Meta-labeling: Head 3 is AFML's secondary model (a primary rule, here the existing detectors, sets the side; the model decides take / skip).

## 4. Overlap: concurrency and average uniqueness (AFML ch. 4.2-4.5)
c_t = the number of labels whose window [t0_i, t1_i] contains minute t; uniqueness of label i = the mean over its window of 1 / c_t. Sample weight = uniqueness (return-attribution weights are not used: the model predicts barrier outcomes, not returns). Bagged models use max_samples = the mean uniqueness; boosting uses the weights directly.

## 5. Cross-validation: purged k-fold with embargo (AFML ch. 7.4)
Folds are contiguous date blocks. Purging: drop every training label whose window [t0, t1] overlaps any test label's window. Embargo: drop training labels starting within the embargo after each test block. AFML suggests about 1% of the sample; we use H minutes plus one full session (larger, stated). Second view: an expanding monthly walk-forward. Combinatorial purged CV (AFML ch. 12) is used only if the gate needs a distribution of paths.

## 6. Fractional differentiation, fixed-width window (FFD, AFML ch. 5.5)
Weights w_0 = 1, w_k = -w_{k-1} (d - k + 1) / k, truncated when |w_k| < tau, tau = 1e-5 (the AFML snippet; libraries use 1e-4 to 1e-5, SECONDARY). Applied to log price (1-minute closes, stitched series broken at each stitch: the window never spans a stitch). d* = the smallest d on a 0.05 grid whose ADF statistic is below the 95% critical value, fitted INSIDE each training fold (Hydrogen round 2). The memory kept is reported as corr(FFD series, log price). Used only as the C1 ablation versus multi-horizon returns.

## 7. Order-flow toxicity: VPIN (Easley, Lopez de Prado, O'Hara 2012, RFS 25(5):1457-1493)
Equal-volume buckets of V contracts (V = the session's expected volume / 50, as in the paper's 50 buckets a day, set from the prior 20 sessions); per bucket the order imbalance |V_buy - V_sell|; VPIN = the mean imbalance over the last n = 50 buckets / V. **Deviation: buy / sell volume is the EXCHANGE aggressor flag of each trade** (Sierra's bid / ask volume per tick), not bulk volume classification. Reason: on E-mini futures with near-perfect classification, Andersen and Bondarenko found BVC inferior to individual-trade classification, and a later study attributes VPIN's volatility prediction to BVC errors that grow with volatility (a mechanical link). Consequence for evaluation: VPIN must beat the volume / volatility-only group (C2) in the group ablation; otherwise it is dropped as mechanical.

## 8. Price impact: Kyle's lambda (Kyle 1985; AFML ch. 19.3.3)
Rolling regression of 1-minute price change on signed volume (aggressor buy minus sell) over the last 30 / 120 minutes: lambda = slope. Reported in points per 100 contracts, normalised versus the prior 60 sessions at the same clock.

## 9. Trade intensity (Hawkes-style, Bacry, Mastromatteo, Muzy 2015 review)
Exponentially decayed counts of trades (and of fast 500V bars) with decay times 10 s / 60 s / 300 s; the ratio of the fast to the slow decayed count measures self-excitation. A full Hawkes MLE is NOT fitted live (cost, instability); the decayed-count form is its sufficient statistic for an exponential kernel.

## 10. Feature importance: clustered MDA (Lopez de Prado 2020, ML for Asset Managers ch. 6)
Features are grouped by family (C1-C7) and the whole group is permuted together out of fold (collinear features otherwise hide each other). Null: a missingness-matched random-column group of the same size; a group counts if its loss increase exceeds the null by >= 2 SD.

## 11. Overfitting control: Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014) and the trial count
Every configuration evaluated is recorded (`research_looks`, tests counted); the existing `scripts/ml_meta_labeling/deflated_sharpe.py` computes the DSR from the trial count and the cross-trial Sharpe variance. Reported for Heads 2-3; not a gate (plan section 7).

## 12. Probability calibration and policy
Isotonic regression fitted inside the training fold; the trading policy trades only when the expected dollars after realistic fills (REALISTIC / STRESS from the fill-model scope) are positive. No fixed probability threshold (the blueprint's ">65%" is dropped: a 1:2 box pays above ~35% before costs).

## Sources
- Easley, Lopez de Prado, O'Hara (2012), Flow Toxicity and Liquidity in a High Frequency World, RFS: https://papers.ssrn.com/abstract=1695596 ; https://econpapers.repec.org/RePEc:oup:rfinst:v:25:y:2012:i:5:p:1457-1493
- Andersen, Bondarenko (2014), VPIN and the Flash Crash: https://papers.ssrn.com/abstract=2062450 ; rejoinder https://opus.cloud1.lib.uts.edu.au/handle/10453/118180 ; Kellogg summary https://insight.kellogg.northwestern.edu/article/the_trouble_with_vpin ; Review of Finance 19(1) 2015: https://econpapers.repec.org/RePEc:oup:revfin:v:19:y:2015:i:1:p:1-54.
- Chakrabarty, Pascual, Shkilko (2015), BVC vs tick rule vs Lee-Ready, JFM 25:52-79: https://ideas.repec.org/a/eee/finmar/v25y2015icp52-79.html ; Andersen-Bondarenko perfect classification slides: https://av.fields.utoronto.ca/programs/scientific/13-14/finance/Andersen.pdf
- Lopez de Prado (2018), Advances in Financial Machine Learning (book notes, SECONDARY): https://reasonabledeviations.com/notes/adv_fin_ml ; table of contents https://toc.uni.li/FLMF049641.pdf
- FFD implementations (SECONDARY): https://mlfinpy.readthedocs.io/en/latest/FractionalDifferentiated.html ; https://fynance.readthedocs.io/en/latest/generated/fynance.features.engineering.fracdiff.html
- Purging and embargo (SECONDARY): https://www.luxalgo.com/library/concept/purged-cross-validation/
