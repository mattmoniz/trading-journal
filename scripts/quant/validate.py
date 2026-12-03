"""The ONE validation kit for every research test from 2026-12-03 on (plan docs/QUANT_TOOLKIT_DESIGN_20261203.md step 1, sections 12 + 14;
J212 / J213 critiques, Claude-audited). New scripts import from here; local copies of these helpers are not written any more (hr-022, cv-077).
Calibrated by scripts/quant/test_validate.py on synthetic null / plant cells (cv-120) before any real read.

Sections:
  splits      purged_walk_forward
  single      stationary_boot_p, block_ci, hac_mean_test, dm_test, optimal_block
  many        holm, bh, spa_pvalue, romano_wolf, effective_trials
  overfit     deflated_sharpe, pbo_cscv
  placebo     circular_shift_placebo, placebo_p, causal_demean
  ledger      trial_count
  forward     re-exports of scripts/mining/evidence.py (betting_block5, betting_block10_asym, ebh, cusum_vs_zero, ...)
No function here reads market data or outcomes; callers log their own ledger look first (hr-023)."""
import json, math, os, sys
import numpy as np
from scipy.stats import norm, rankdata, skew, kurtosis
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'mining'))
from evidence import (betting_block5, betting_block10_asym, score_for_payoff, first_crossing, ebh, cohort_bars,  # noqa: F401,E402
                      cusum_vs_zero, placebo_difference, n_max_sessions)
EULER = 0.5772156649015329


# ---------------------------------------------------------------- splits
def purged_walk_forward(decision_ts, label_end_ts, n_folds=5, embargo=0, expanding=True, min_train=1):
    """Folds over observations sorted by decision time. Test fold k = the k-th contiguous block. Train = observations whose LABEL ends
    before the test block's first decision (purge by label overlap, not by input lookback: J213) and, if not expanding, also those that
    start after the test block's last label end + `embargo` observations. Returns a list of (train_idx, test_idx) in original order."""
    d = np.asarray(decision_ts); e = np.asarray(label_end_ts)
    if np.any(e < d): raise ValueError('a label ends before its decision')
    order = np.argsort(d, kind='stable'); blocks = np.array_split(order, n_folds); out = []
    for k, te in enumerate(blocks):
        if not len(te): continue
        t0, t1 = d[te].min(), e[te].max()
        before = order[e[order] < t0]
        if expanding:
            tr = before
        else:
            pos_after = np.searchsorted(d[order], t1, side='right') + int(embargo)
            tr = np.concatenate([before, order[pos_after:]])
        if len(tr) >= min_train: out.append((np.sort(tr), np.sort(te)))
    return out


# ---------------------------------------------------------------- single-series inference
def optimal_block(x):
    """Politis-White stationary block length (arch), floored at 1."""
    from arch.bootstrap import optimal_block_length
    x = np.asarray(x, float)
    return max(1.0, float(optimal_block_length(x)['stationary'].iloc[0]))


def _stationary_idx(n, mean_block, reps, rng, length=None):
    """Politis-Romano (1994) stationary bootstrap indices, circular by definition (vectorized; same law as arch's StationaryBootstrap).
    `length` = path length (default n, the history length; longer paths for account races)."""
    L = n if length is None else int(length)
    p = 1.0 / max(mean_block, 1.0)
    start = rng.integers(0, n, size=(reps, L)); new = rng.random((reps, L)) < p; new[:, 0] = True
    idx = np.empty((reps, L), dtype=np.int64); idx[:, 0] = start[:, 0]
    for t in range(1, L):
        idx[:, t] = np.where(new[:, t], start[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def stationary_boot_p(x, mean_block=None, reps=2000, seed=0):
    """One-sided p for mean(x) > 0: centred stationary bootstrap. mean_block None -> Politis-White."""
    x = np.asarray(x, float); n = len(x)
    if n < 10: return float('nan')
    b = optimal_block(x) if mean_block is None else mean_block
    rng = np.random.default_rng(seed); bm = x[_stationary_idx(n, b, reps, rng)].mean(axis=1); m = x.mean()
    return float((1 + np.sum(bm - m >= m)) / (reps + 1))


def block_ci(x, level=0.90, mean_block=None, reps=2000, seed=1):
    x = np.asarray(x, float); n = len(x); b = optimal_block(x) if mean_block is None else mean_block
    bm = x[_stationary_idx(n, b, reps, np.random.default_rng(seed))].mean(axis=1); a = (1 - level) / 2
    return [float(np.quantile(bm, a)), float(np.quantile(bm, 1 - a))]


def _nw_var(x, lag):
    x = np.asarray(x, float) - np.mean(x); n = len(x); s = np.dot(x, x) / n
    for k in range(1, lag + 1): s += 2 * (1 - k / (lag + 1)) * np.dot(x[k:], x[:-k]) / n
    return max(s, 1e-300) / n


def hac_mean_test(x, lag=None):
    """Newey-West t for mean > 0 (one-sided p). lag None -> floor(4 (n/100)^(2/9))."""
    x = np.asarray(x, float); n = len(x); lag = int(4 * (n / 100) ** (2 / 9)) if lag is None else lag
    t = float(np.mean(x) / math.sqrt(_nw_var(x, lag)))
    return dict(mean=float(np.mean(x)), t=t, p_one=float(norm.sf(t)), lag=lag, n=n)


def dm_test(loss_base, loss_model, lag=None):
    """Diebold-Mariano: is the model's loss below the base's? d = loss_base - loss_model; one-sided p for mean(d) > 0."""
    return hac_mean_test(np.asarray(loss_base, float) - np.asarray(loss_model, float), lag)


# ---------------------------------------------------------------- many tests
def holm(ps):
    ps = np.asarray(ps, float); m = len(ps); order = np.argsort(ps); adj = np.empty(m); run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[i])); adj[i] = run
    return adj


def bh(ps):
    ps = np.asarray(ps, float); m = len(ps); order = np.argsort(ps)[::-1]; adj = np.empty(m); run = 1.0
    for r, i in enumerate(order):
        run = min(run, ps[i] * m / (m - r)); adj[i] = run
    return adj


def _losses(strat_returns, bench=None):
    R = np.asarray(strat_returns, float)
    if R.ndim == 1: R = R[:, None]
    b = np.zeros(len(R)) if bench is None else np.asarray(bench, float)
    return -b, -R            # losses: SPA / StepM look for models with LOWER loss than the benchmark


def spa_pvalue(strat_returns, bench=None, reps=1000, block=None, seed=0):
    """Hansen's SPA (arch): is the BEST of K strategies better than the benchmark (default: flat = 0) beyond what K tries give by luck?
    Returns the consistent p-value. Strategies: T x K per-period returns."""
    from arch.bootstrap import SPA
    lb, lm = _losses(strat_returns, bench); b = optimal_block(lm.mean(axis=1)) if block is None else block
    s = SPA(lb, lm, reps=reps, block_size=int(round(b)), bootstrap='stationary', seed=seed); s.compute()
    return float(s.pvalues['consistent'])


def romano_wolf(strat_returns, bench=None, size=0.10, reps=1000, block=None, seed=0):
    """Romano-Wolf stepdown (arch StepM): which strategies beat the benchmark, controlling the family-wise error over correlated tries.
    Returns the column indices judged superior."""
    from arch.bootstrap import StepM
    lb, lm = _losses(strat_returns, bench); b = optimal_block(lm.mean(axis=1)) if block is None else block
    s = StepM(lb, lm, size=size, reps=reps, block_size=int(round(b)), bootstrap='stationary', seed=seed); s.compute()
    sup = s.superior_models
    return sorted(int(c) for c in (sup if sup is not None else []))


def effective_trials(M):
    """Effective number of independent strategies among K correlated return columns: participation ratio of the correlation
    eigenvalues, (sum l)^2 / sum l^2 (1 for identical columns, K for independent ones)."""
    M = np.asarray(M, float)
    if M.ndim == 1 or M.shape[1] == 1: return 1.0
    C = np.corrcoef(M, rowvar=False); C = np.nan_to_num(C, nan=0.0); np.fill_diagonal(C, 1.0)
    lam = np.clip(np.linalg.eigvalsh(C), 0, None)
    return float(lam.sum() ** 2 / max((lam ** 2).sum(), 1e-300))


# ---------------------------------------------------------------- overfitting
def effective_n(x, lag=None):
    """Sample size corrected for autocorrelation (Bartlett-weighted): n / (1 + 2 sum (1 - k/(L+1)) rho_k), capped to [2, n]."""
    x = np.asarray(x, float) - np.mean(x); n = len(x); lag = int(4 * (n / 100) ** (2 / 9)) if lag is None else lag
    v = np.dot(x, x)
    if v <= 0: return float(n)
    s = 1.0 + 2 * sum((1 - k / (lag + 1)) * np.dot(x[k:], x[:-k]) / v for k in range(1, lag + 1))
    return float(min(n, max(2.0, n / max(s, 1e-6))))


def deflated_sharpe(x, n_trials, sr_trial_var=None, lag=None):
    """Bailey & Lopez de Prado (2014) deflated Sharpe: probability that the per-period Sharpe of x beats the best Sharpe expected from
    n_trials unskilled tries. Fixes (J212 / J213): n_trials clamped >= 1 (1 -> benchmark 0, i.e. the probabilistic Sharpe); the benchmark's
    spread uses the observed cross-trial Sharpe variance when given, else the null variance 1 / n_eff; n_eff corrects autocorrelation."""
    x = np.asarray(x, float); n = len(x)
    if n < 10 or np.std(x, ddof=1) == 0: return float('nan')
    sr = float(np.mean(x) / np.std(x, ddof=1)); ne = effective_n(x, lag); N = max(1, int(round(n_trials)))
    if N == 1:
        sr0 = 0.0
    else:
        v = (1.0 / ne) if sr_trial_var is None else float(sr_trial_var)
        sr0 = math.sqrt(v) * ((1 - EULER) * norm.ppf(1 - 1.0 / N) + EULER * norm.ppf(1 - 1.0 / (N * math.e)))
    g3, g4 = float(skew(x)), float(kurtosis(x, fisher=False))
    den = 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2
    return float(norm.cdf((sr - sr0) * math.sqrt(ne - 1) / math.sqrt(max(den, 1e-12))))


def pbo_cscv(M, blocks=16, purge=0):
    """Probability of backtest overfitting, CSCV (Bailey et al. 2017). M = T x K per-period returns of K configurations.
    Fixes (J212): Sharpe metric; OS rank by midranks / (K + 1) so a best-everywhere config scores ~0 (the old rank / K bug gave 1.0 at K = 2);
    strict logit < 0; `purge` rows dropped at every block edge that borders the other half."""
    from itertools import combinations
    M = np.asarray(M, float); T, K = M.shape
    if K < 2: raise ValueError('PBO needs >= 2 configurations')
    n = T // blocks * blocks; Bk = np.array_split(np.arange(n), blocks); logits = []
    def sharpe(rows):
        X = M[rows]; s = X.std(axis=0, ddof=1); return np.where(s > 0, X.mean(axis=0) / np.where(s > 0, s, 1), 0.0)
    for S in combinations(range(blocks), blocks // 2):
        S = set(S); is_rows, os_rows = [], []
        for b in range(blocks):
            r = Bk[b]
            if purge:
                if b > 0 and ((b - 1) in S) != (b in S): r = r[purge:]
                if b < blocks - 1 and ((b + 1) in S) != (b in S): r = r[:len(r) - purge]
            (is_rows if b in S else os_rows).append(r)
        IS, OS = sharpe(np.concatenate(is_rows)), sharpe(np.concatenate(os_rows))
        best = int(np.argmax(IS)); w = rankdata(OS)[best] / (K + 1)
        logits.append(math.log(w / (1 - w)))
    return float(np.mean(np.array(logits) < 0))


# ---------------------------------------------------------------- placebos
def circular_shift_placebo(signal, n=1000, seed=0, min_shift=None):
    """n placebo copies of a position series (e.g. -1 / 0 / +1 per period), each rotated by a random offset: the exact long / short /
    flat shares and the signal's own persistence are kept; only its timing against the market is broken (J212 drift trap)."""
    s = np.asarray(signal, float); T = len(s); lo = max(1, T // 10) if min_shift is None else min_shift
    sh = np.random.default_rng(seed).integers(lo, T - lo + 1, size=n)
    return np.stack([np.roll(s, k) for k in sh])


def placebo_p(signal, returns, n=1000, seed=0, stat=np.mean):
    """Share of circular-shift placebos whose stat(position x return) is >= the real one (plus-one rule)."""
    s = np.asarray(signal, float); r = np.asarray(returns, float); real = stat(s * r)
    P = circular_shift_placebo(s, n, seed); pl = np.array([stat(p * r) for p in P])
    return float((1 + np.sum(pl >= real)) / (n + 1)), float(real), float(np.quantile(pl, 0.95))


def causal_demean(r, window=252, min_periods=60):
    """r minus the trailing mean of PRIOR periods only (no lookahead); NaN until min_periods prior values exist."""
    r = np.asarray(r, float); out = np.full(len(r), np.nan); c = np.concatenate([[0.0], np.cumsum(np.nan_to_num(r))])
    k = np.concatenate([[0], np.cumsum(~np.isnan(r))])
    for t in range(len(r)):
        a = max(0, t - window); cnt = k[t] - k[a]
        if cnt >= min_periods: out[t] = r[t] - (c[t] - c[a]) / cnt
    return out


# ---------------------------------------------------------------- ledger
GROUPS_FILE = os.path.join(HERE, 'domain_groups.json')


def trial_count(group):
    """Tests already spent on one shared history: sum of research_looks.tests over the families mapped to `group` in
    scripts/quant/domain_groups.json (J212: one prereg's own family undercounts). Read-only DB query; >= 1."""
    import psycopg2
    fams = json.load(open(GROUPS_FILE))[group]['families']
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    cur = c.cursor(); cur.execute('select coalesce(sum(tests), 0) from research_looks where family = any(%s)', (fams,))
    n = int(cur.fetchone()[0]); c.close()
    return max(1, n)
