"""Synthetic calibration of scripts/quant/validate.py (cv-120: false-pass at the designed alpha within a binomial bound; planted edges
found). No real market data. Run: scratch/.venv/bin/python scripts/quant/test_validate.py  (prints one JSON line per test, exits 1 on a fail)."""
import json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V

ALPHA = 0.05
RESULTS = []


def bound(alpha, n):
    return alpha + 1.96 * math.sqrt(alpha * (1 - alpha) / n)


def check(name, ok, **info):
    RESULTS.append(ok); print(json.dumps(dict(test=name, ok=bool(ok), **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()})))


def null_series(rng, n, phi=0.0, zero_share=0.0, vol_switch=False, mu=0.0):
    """AR(1) Student-t(4) daily P&L with optional zero days and a 2x volatility regime; mean mu (0 = null)."""
    e = rng.standard_t(4, n) / math.sqrt(2.0); x = np.empty(n); x[0] = e[0]
    for t in range(1, n): x[t] = phi * x[t - 1] + e[t]
    x = x * math.sqrt(1 - phi ** 2)
    if vol_switch: x[n // 2:] *= 2.0
    if zero_share: x[rng.random(n) < zero_share] = 0.0
    return x + mu


CELLS = [dict(phi=0.0), dict(phi=0.4), dict(phi=0.2, zero_share=0.7), dict(phi=0.2, vol_switch=True)]


def test_single_tests():
    for cell in CELLS:
        rng = np.random.default_rng(11); paths = 200
        fb = np.mean([V.stationary_boot_p(null_series(rng, 800, **cell), reps=400, seed=i) < ALPHA for i in range(paths)])
        fh = np.mean([V.hac_mean_test(null_series(rng, 800, **cell))['p_one'] < ALPHA for _ in range(paths)])
        check('null_stationary_boot ' + str(cell), fb <= bound(ALPHA, paths), false_pass=float(fb), bound=bound(ALPHA, paths))
        check('null_hac ' + str(cell), fh <= bound(ALPHA, paths), false_pass=float(fh), bound=bound(ALPHA, paths))
    rng = np.random.default_rng(12)
    pw = np.mean([V.stationary_boot_p(null_series(rng, 1600, phi=0.2, mu=0.1), reps=400, seed=i) < ALPHA for i in range(100)])
    check('power_stationary_boot (daily SR 0.1, 1600 d)', pw >= 0.80, power=float(pw))
    fd = np.mean([V.dm_test(rng.normal(1, 1, 500) ** 2, rng.normal(1, 1, 500) ** 2)['p_one'] < ALPHA for _ in range(300)])
    check('null_dm', fd <= bound(ALPHA, 300), false_pass=float(fd))


def test_multiple():
    ps = np.array([0.01, 0.04, 0.03, 0.20])
    from statsmodels.stats.multitest import multipletests
    check('holm_matches_statsmodels', np.allclose(V.holm(ps), multipletests(ps, method='holm')[1]))
    check('bh_matches_statsmodels', np.allclose(V.bh(ps), multipletests(ps, method='fdr_bh')[1]))
    rng = np.random.default_rng(13)
    z = rng.normal(size=(1000, 1)); M_id = np.repeat(z, 10, axis=1) + 1e-9 * rng.normal(size=(1000, 10))
    check('effective_trials_identical ~1', V.effective_trials(M_id) < 1.2, n_eff=V.effective_trials(M_id))
    check('effective_trials_independent ~10', V.effective_trials(rng.normal(size=(1000, 10))) > 8.5,
          n_eff=V.effective_trials(rng.normal(size=(1000, 10))))
    # SPA / Romano-Wolf on 10 correlated null strategies (common factor 0.6)
    paths, fs, fr = 60, 0, 0
    for i in range(paths):
        f = rng.standard_t(4, (600, 1)); R = 0.6 * f + 0.8 * rng.standard_t(4, (600, 10))
        fs += V.spa_pvalue(R, reps=300, block=5, seed=i) < ALPHA
        fr += len(V.romano_wolf(R, size=ALPHA, reps=300, block=5, seed=i)) > 0
    check('null_spa', fs / paths <= bound(ALPHA, paths), false_pass=fs / paths, bound=bound(ALPHA, paths))
    check('null_romano_wolf', fr / paths <= bound(ALPHA, paths), false_pass=fr / paths)
    found = 0
    for i in range(40):
        f = rng.standard_t(4, (600, 1)); R = 0.6 * f + 0.8 * rng.standard_t(4, (600, 10)); R[:, 3] += 0.2
        found += 3 in V.romano_wolf(R, size=ALPHA, reps=300, block=5, seed=i)
    check('power_romano_wolf (one planted, SR 0.2/period)', found / 40 >= 0.80, power=found / 40)


def test_overfit():
    rng = np.random.default_rng(14)
    check('dsr_n_trials_0_no_crash', np.isfinite(V.deflated_sharpe(rng.normal(0, 1, 300), 0)))
    neg = rng.normal(-0.05, 1, 500)
    check('dsr_negative_series_below_half', V.deflated_sharpe(neg, 1) < 0.5, dsr=V.deflated_sharpe(neg, 1))
    for K in (10, 50):
        hits = 0; paths = 200
        for _ in range(paths):
            M = np.stack([null_series(rng, 500, phi=0.2) for _ in range(K)], axis=1)
            best = M[:, np.argmax(M.mean(axis=0) / M.std(axis=0))]
            hits += V.deflated_sharpe(best, K) >= 0.95
        check(f'null_dsr_best_of_{K}', hits / paths <= bound(ALPHA, paths), false_pass=hits / paths)
    # power must match theory, not a guessed bar (cv-120): z_exp = (SR - SR0) sqrt(n_eff - 1) / sqrt(den), power = Phi(z_exp - 1.645)
    from scipy.stats import norm as _n
    for mu in (0.12, 0.15):
        xs = [null_series(rng, 1600, phi=0.2, mu=mu) for _ in range(150)]
        det = np.mean([V.deflated_sharpe(x, 10) >= 0.95 for x in xs])
        ne = np.mean([V.effective_n(x) for x in xs]); sr = mu   # unit-variance series: per-period SR = mu
        sr0 = math.sqrt(1 / ne) * ((1 - V.EULER) * _n.ppf(0.9) + V.EULER * _n.ppf(1 - 1 / (10 * math.e)))
        z = (sr - sr0) * math.sqrt(ne - 1) / math.sqrt(1 + (9 - 1) / 4 * sr ** 2)   # t(4) kurtosis ~ 9 (finite-sample)
        exp = float(_n.cdf(z - 1.645))
        check(f'power_dsr_matches_theory (SR {mu}/day, 1600 d, 10 trials)', abs(det - exp) <= 0.12, power=float(det), theory=exp)
    M2 = np.column_stack([rng.normal(0.3, 1, 1600), rng.normal(0.0, 1, 1600)])
    check('pbo_K2_dominant ~0', V.pbo_cscv(M2, blocks=10) <= 0.05, pbo=V.pbo_cscv(M2, blocks=10))
    r20 = np.random.default_rng(140)   # own stream: one dataset's PBO swings ~0.3-0.7; the MEAN over datasets must be ~0.5 (theory)
    p20 = float(np.mean([V.pbo_cscv(r20.normal(0, 1, (1600, 20)), blocks=10) for _ in range(20)]))
    check('pbo_K20_noise mean of 20 datasets ~0.5', 0.40 <= p20 <= 0.60, pbo_mean=p20)
    Ms = rng.normal(0, 1, (1600, 20)); Ms[:160, 0] += 3.0; Ms[160:, 0] -= 0.4   # one config: a spike in one stretch, losing elsewhere
    ps = V.pbo_cscv(Ms, blocks=10)
    check('pbo_spike_overfit > 0.5', ps > 0.5, pbo=ps)


def test_splits_placebo():
    rng = np.random.default_rng(15); d = np.sort(rng.integers(0, 10000, 400)); e = d + rng.integers(1, 30, 400)
    ok = True
    for tr, te in V.purged_walk_forward(d, e, n_folds=5, expanding=False, embargo=5):
        t0, t1 = d[te].min(), e[te].max()
        ov = ((d[tr] <= t1) & (e[tr] >= t0)).any(); ok = ok and not ov
    check('purged_walk_forward_no_label_overlap', ok)
    s = np.sign(rng.normal(size=500)); P = V.circular_shift_placebo(s, n=50)
    check('placebo_keeps_shares', all(abs((p > 0).mean() - (s > 0).mean()) < 1e-12 for p in P))
    # drift trap: 70%-long random-timing signal on drifting returns must NOT beat its placebo beyond alpha
    fp = 0; paths = 200
    for i in range(paths):
        r = rng.normal(0.05, 1, 1500); sig = np.where(rng.random(1500) < 0.7, 1.0, -1.0)
        fp += V.placebo_p(sig, r, n=300, seed=i)[0] < ALPHA
    check('drift_trap_placebo_null', fp / paths <= bound(ALPHA, paths), false_pass=fp / paths)
    det = 0
    for i in range(60):
        r = rng.normal(0.0, 1, 1500); sig = np.where(r + rng.normal(0, 5, 1500) > 0, 1.0, -1.0)   # weak real timing
        det += V.placebo_p(sig, r, n=300, seed=i)[0] < ALPHA
    check('placebo_detects_timing', det / 60 >= 0.80, power=det / 60)
    x = rng.normal(size=300); dm = V.causal_demean(x, window=50, min_periods=20)
    check('causal_demean_uses_past_only', abs(dm[100] - (x[100] - x[50:100].mean())) < 1e-12)


if __name__ == '__main__':
    for f in (test_multiple, test_overfit, test_splits_placebo, test_single_tests):
        f()
    print(json.dumps(dict(summary='PASS' if all(RESULTS) else 'FAIL', passed=int(sum(RESULTS)), total=len(RESULTS))))
    sys.exit(0 if all(RESULTS) else 1)
