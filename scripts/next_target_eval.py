"""Day 1 evaluation of docs/NEXT_TARGET_DAY1_PREREG_20261116.md on the EXPLORE dataset (scripts/next_target_build.mjs). Walk-forward by calendar month (fit on all earlier dates, predict the next month; the first 12 months are warm-up only).
EXTENT: pinball loss of M1 (3x3 conditional empirical quantiles) and M2 (linear QuantReg) versus B1 (empirical quantile of R by session kind and grid slot over the previous 60 dates), calibration, Spearman, overshoot in points.
DIRECTION: logistic P(1R first passage before the stop | antisymmetric features), d* = the side with the larger P, paired dollar contrast d* minus -d*. COMBINATION: T1 = M2 Q50 x A (nearest tested multiple) versus fixed 2A.
Usage: python3 scripts/next_target_eval.py"""
import os, sys, warnings
import numpy as np, pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr
warnings.filterwarnings('ignore')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
df = pd.read_csv(os.path.join(ROOT, 'scratch', 'next_target_day1', 'explore_points.csv')); df['date'] = pd.to_datetime(df['date']); df['month'] = df['date'].dt.to_period('M')
FEATS = ['logV', 'sessMin', 'slope4h', 'pos24', 'devRatio', 'd4hAhead', 'lvAhead', 'lvBehind', 'nLv2V']; TAUS = [0.25, 0.5, 0.75]; MULTS = [0.5, 1, 1.5, 2, 3, 4]; rng = np.random.default_rng(7)

def pin(y, q, tau): u = y - q; return np.maximum(tau * u, (tau - 1) * u)

def boot_ratio(dates, lm, lb, B=2000):   # 1 - sum(loss M) / sum(loss B1), resampling whole dates
    g = pd.DataFrame({'d': dates, 'm': lm, 'b': lb}).groupby('d').sum().values; n = len(g); xs = []
    for _ in range(B): i = rng.integers(0, n, n); s = g[i].sum(0); xs.append(1 - s[0] / s[1])
    return np.percentile(xs, [2.5, 97.5])

def boot_mean(dates, x, B=2000):
    g = pd.DataFrame({'d': dates, 'x': x}).groupby('d')['x'].agg(['sum', 'count']).values; n = len(g); xs = []
    for _ in range(B): i = rng.integers(0, n, n); s = g[i].sum(0); xs.append(s[0] / s[1])
    return np.percentile(xs, [2.5, 97.5])

for kind in ['RTH', 'GLOBEX']:
    d = df[df.kind == kind].reset_index(drop=True); months = sorted(d.month.unique()); test_months = months[12:]
    rows = []
    for mo in test_months:
        tr = d[d.month < mo]; te = d[d.month == mo].copy()
        if len(tr) < 3000 or len(te) == 0: continue
        # B1: previous 60 dates, by slot
        last60 = sorted(tr.date.unique())[-60:]; t60 = tr[tr.date.isin(last60)]
        for tau in TAUS: te[f'b1_{tau}'] = te['slot'].map(t60.groupby('slot')['R'].quantile(tau)).fillna(t60['R'].quantile(tau))
        # M1: 3x3 buckets from training edges
        e1 = tr['lvAhead'].quantile([1 / 3, 2 / 3]).values; e2 = tr['pos24'].quantile([1 / 3, 2 / 3]).values
        bk = lambda x: np.digitize(x['lvAhead'], e1) * 3 + np.digitize(x['pos24'], e2); tr = tr.assign(bk=bk(tr)); te['bk'] = bk(te)
        for tau in TAUS:
            qb = tr.groupby('bk')['R'].agg(lambda s: s.quantile(tau) if len(s) >= 100 else np.nan); te[f'm1_{tau}'] = te['bk'].map(qb).fillna(te[f'b1_{tau}'])
        # M2: linear QuantReg on standardised features
        mu, sd = tr[FEATS].mean(), tr[FEATS].std().replace(0, 1); Xtr = sm.add_constant((tr[FEATS] - mu) / sd); Xte = sm.add_constant((te[FEATS] - mu) / sd)
        for tau in TAUS:
            try: te[f'm2_{tau}'] = np.asarray(sm.QuantReg(tr['R'], Xtr).fit(q=tau, max_iter=500).predict(Xte))
            except Exception: te[f'm2_{tau}'] = te[f'b1_{tau}']
            te[f'm2_{tau}'] = np.clip(te[f'm2_{tau}'], 0, 12)
        # direction: logistic on P(1R passage before the stop) from the side-signed features
        hit = lambda x: (x['pnl1'] > 0).astype(int)
        try:
            lg = sm.Logit(hit(tr), Xtr).fit(disp=0, maxiter=200); te['p_hit'] = np.asarray(lg.predict(Xte))
        except Exception: te['p_hit'] = 0.5
        rows.append(te)
    t = pd.concat(rows); n_dates = t.date.nunique(); print(f'\n================ {kind}: out-of-sample months {len(rows)}, dates {n_dates}, rows {len(t)} ================')
    print('EXTENT (pinball loss change versus B1, positive = better; 95% day-block CI), calibration = share of realised R at or above the forecast quantile (target 75 / 50 / 25 percent)')
    for tau in TAUS:
        lb = pin(t['R'].values, t[f'b1_{tau}'].values, tau)
        for nm in ('m1', 'm2'):
            lm = pin(t['R'].values, t[f'{nm}_{tau}'].values, tau); r = 1 - lm.sum() / lb.sum(); lo, hi = boot_ratio(t.date.values, lm, lb)
            print(f'   tau {tau:.2f} {nm.upper()} vs B1: {100 * r:+.2f}% [{100 * lo:+.2f}%, {100 * hi:+.2f}%]   share R >= forecast {100 * (t["R"] >= t[f"{nm}_{tau}"]).mean():.0f}% (B1 {100 * (t["R"] >= t[f"b1_{tau}"]).mean():.0f}%)')
    for nm in ('b1', 'm2'):
        rho = spearmanr(t[f'{nm}_0.5'], t['R']).correlation; ov = (t['MFE'] - t[f'{nm}_0.5'] * t['A']).median(); print(f'   {nm.upper()} median forecast R vs realised R: Spearman {rho:.3f}; median MFE minus Q50 x A = {ov:+.1f} pts; raw-points Spearman of Q50 x A vs MFE {spearmanr(t[f"{nm}_0.5"] * t["A"], t["MFE"]).correlation:.3f}')
    rv = spearmanr(t['V'], t['MFE']).correlation; print(f'   volatility-only reference: Spearman of V vs realised MFE in points {rv:.3f}; censored at the session end {100 * t["censored"].mean():.1f}% ; stopped {100 * t["stopped"].mean():.1f}%')
    # direction
    t['pid'] = t['date'].astype(str) + '|' + t['slot'].astype(str); g = t.groupby('pid'); best = t.loc[g['p_hit'].idxmax()]; other = t.loc[g['p_hit'].idxmin()]
    both = best[['pid', 'date', 'pnl1', 'pnl2', 'p_hit', 'R', 'A', 'MFE']].merge(other[['pid', 'pnl1', 'pnl2', 'R']], on='pid', suffixes=('', '_o')); both = both[both.pnl1 != both.pnl1_o] if False else both
    diff = (both['pnl1'] - both['pnl1_o']).values; lo, hi = boot_mean(both.date.values, diff)
    print(f'DIRECTION: decision points {len(both)}; hit rate of d* (1R before the stop) {100 * (both["pnl1"] > 0).mean():.1f}% vs the other side {100 * (both["pnl1_o"] > 0).mean():.1f}%; paired d* minus -d* (1R:1R) {diff.mean():+.2f} dollars per decision, 95% CI [{lo:+.2f}, {hi:+.2f}]')
    # combination: adaptive T1 on the d* side = nearest tested multiple of M2 Q50 vs fixed 2A
    best = best.copy(); mult = lambda q: min(MULTS, key=lambda m: abs(m - q)); col = best['m2_0.5'].map(mult).map(lambda m: f'pnl{m:g}'); adaptive = np.array([best.loc[i, c] for i, c in zip(best.index, col)])
    cd = adaptive - best['pnl2'].values; lo2, hi2 = boot_mean(best.date.values, cd)
    print(f'COMBINATION (d*): adaptive T1 {adaptive.mean():+.2f} vs fixed 2A {best["pnl2"].mean():+.2f} vs fixed 1A {best["pnl1"].mean():+.2f} dollars per decision; adaptive minus 2A {cd.mean():+.2f} [{lo2:+.2f}, {hi2:+.2f}]')
    m2 = {tau: 1 - pin(t['R'].values, t[f'm2_{tau}'].values, tau).sum() / pin(t['R'].values, t[f'b1_{tau}'].values, tau).sum() for tau in TAUS}; r50lo = boot_ratio(t.date.values, pin(t['R'].values, t['m2_0.5'].values, 0.5), pin(t['R'].values, t['b1_0.5'].values, 0.5))[0]
    stop = (lo <= 0 or diff.mean() - 0 < 2 or lo < 2) and (r50lo < 0.02)
    print(f'STOP RULE ({kind}): direction CI lower bound {lo:+.2f} (needs > +2 to continue), best extent gain at tau 0.50 CI lower bound {100 * r50lo:+.2f}% (needs >= 2%) => {"STOP (as pre-registered)" if stop else "CLEARS at least one gate: a second preregistration is needed before anything else"}')
