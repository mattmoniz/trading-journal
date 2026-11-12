"""Prereg amendments A35 (Ratio slope: does a precipitous Ratio drop mark slow continuation?) and A36 (Argon's book imbalance per point of range) of
docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md. A35a + A36 on the 68 real-depth sessions, A35b on explore with the trade-count proxy Ratio.
Stages: test | count (events only, no outcome) | run (one look per family).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/ratio_slope_imbalance.py <stage>"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111'): sys.path.insert(0, os.path.join(ROOT, p))
SEED = 20261112; DRAWS = 10000; K = 10; H = 30; HI = 10; P_LO = 5.0; THIRD = (63000.0, 72000.0)   # 11:30 and 14:00 in seconds since 18:00


def slope(z, k=K):
    z = np.asarray(z, float); s = np.full(len(z), np.nan); s[k:] = z[k:] - z[:-k]; return s

def third(en): return 0 if en < THIRD[0] else (1 if en < THIRD[1] else 2)

def slope_events(s, win, cut, gap=H):
    """Edge-triggered bars where s drops below cut inside the window, at most one per `gap` bars."""
    out = []; last = -10 ** 9
    for t in np.where(win)[0]:
        if t < 1 or not np.isfinite(s[t]) or not np.isfinite(s[t - 1]): continue
        if s[t] < cut <= s[t - 1] and t - last >= gap: out.append(int(t)); last = t
    return out

def divr_z(h, l, c, bid, ask, window=50, floor=0.50, eps=1e-6):
    """Argon's DIVR (Option B) exactly as relayed: floored TR, relative TR, imbalance / relative TR, rolling z (min 10)."""
    df = pd.DataFrame(dict(h=h, l=l, c=c, b=bid, a=ask)); pc = df.c.shift(1)
    tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1); tr = np.maximum(tr, floor)
    rel = tr / (tr.rolling(window, min_periods=10).mean() + eps); imb = (df.b - df.a) / (df.b + df.a + eps); raw = imb / (rel + eps)
    return ((raw - raw.rolling(window, min_periods=10).mean()) / (raw.rolling(window, min_periods=10).std() + eps)).values

def run_tests():
    z = np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 1, -3, -3.0]); s = slope(z, 2)
    assert np.isnan(s[1]) and s[13] == -5 and s[12] == 1   # s[t] = z[t] - z[t-2]: -3 - 2, 1 - 0
    win = np.ones(len(z), bool); assert slope_events(s, win, -2.5, gap=1) == [13]
    assert third(60000) == 0 and third(63000) == 1 and third(72000) == 2
    h = np.r_[np.full(60, 101.0)]; l = h - 1; c = h - 0.5; b = np.full(60, 100.0); a = np.full(60, 100.0); b[-1] = 300
    zz = divr_z(h, l, c, b, a); assert zz[-1] > 3, zz[-1]          # a sudden bid-heavy book on an ordinary bar stands out
    print('unit tests: all pass')


def collect(source, with_outcome):
    import unified_exit_lock as U, features as Fm
    from vacuum_refill import rth_window
    rows = []; imb = []; prior = []
    if source == 'depth':
        import depth_sessions as DS; it = DS.depth_sessions()
    else: it = U.explore_sessions()
    for X in it:
        if 'skip' in X: continue
        d, P, n0, F, close = X['date'], X['P'], X['n0'], X['F'], X['close']; en, h, l, c = P['en'], P['h'], P['l'], P['c']; n = len(c)
        if source == 'depth':
            import depth_sessions as DS
            rz = DS.ratio_z(F, X['cont'], 'ALL')
            if rz is None: continue
            z = rz[1]
        else: z = F['zr']
        etr = Fm.ema(F['tr']); s = slope(z); win = rth_window(en, n0, close) & (np.arange(n) + H < n)
        if len(prior) >= 20:
            cut = np.percentile(np.concatenate(prior[-20:]), P_LO)
            ev = slope_events(s, win, cut)
            if ev:
                dsign = np.sign(c - np.r_[np.full(K, np.nan), c[:-K]]); dsign[:K] = 0
                for t in ev:
                    dd = dsign[t]
                    if dd == 0 or not np.isfinite(etr[t]) or etr[t] <= 0: continue
                    r = dict(date=d, t=t, d=int(dd), third=third(en[t]))
                    if with_outcome:
                        out = dd * (c[t + H] - c[t]) / etr[t]; calm = (h[t + 1:t + H + 1].max() - l[t + 1:t + H + 1].min()) / H / etr[t]
                        cand = [u for u in np.where(win)[0] if u != t and third(en[u]) == r['third'] and dsign[u] == dd and np.isfinite(etr[u]) and etr[u] > 0]
                        if not cand: continue
                        cu = np.array(cand); co = (dsign[cu] * (c[cu + H] - c[cu]) / etr[cu]); cc = np.array([(h[u + 1:u + H + 1].max() - l[u + 1:u + H + 1].min()) / H / etr[u] for u in cu])
                        r.update(out=out, ctl=float(co.mean()), calm=calm, calm_ctl=float(cc.mean()))
                    rows.append(r)
        sv = s[rth_window(en, n0, close)]; prior.append(sv[np.isfinite(sv)])
        if source == 'depth' and with_outcome:                                                          # A36 on the same sessions
            dz = divr_z(h, l, c, X['cont']['bid_all'], X['cont']['ask_all']); w = np.where(rth_window(en, n0, close))[0]
            for t in w[::HI]:
                if t + HI < n and np.isfinite(dz[t]) and np.isfinite(etr[t]) and etr[t] > 0: imb.append(dict(date=d, z=float(dz[t]), out=float((c[t + HI] - c[t]) / etr[t])))
    return pd.DataFrame(rows), pd.DataFrame(imb)

def boot_days(df, fn):
    ud = np.array(sorted(df.date.unique())); g = {d: x for d, x in df.groupby('date')}; rng = np.random.default_rng(SEED); out = []
    for _ in range(DRAWS):
        pick = rng.choice(ud, len(ud)); out.append(fn(pd.concat([g[d] for d in pick])))
    return np.array(out)

def report_slope(E, tag):
    v = (E.out - E.ctl).values; ud = sorted(E.date.unique()); h1 = E.date.values < ud[len(ud) // 2]
    m = boot_days(E.assign(v=v), lambda x: x.v.mean()); best = pd.Series(v).groupby(E.date.values).sum().sort_values(ascending=False).index[:5]; nb = v[~E.date.isin(best).values].mean(); p = float(np.mean(m <= 0))
    print(f'  {tag}: N {len(E)} on {E.date.nunique()} days | continuation {E.out.mean():+.3f} ETR vs control {E.ctl.mean():+.3f} | event minus control {v.mean():+.3f} [{np.percentile(m, 5):+.3f}, {np.percentile(m, 95):+.3f}] p {p:.4f} | halves {v[h1].mean():+.3f} / {v[~h1].mean():+.3f} | without 5 best days {nb:+.3f} | forward range per bar {E.calm.mean():.3f} vs {E.calm_ctl.mean():.3f} ETR')
    return p, min(v[h1].mean(), v[~h1].mean()), nb

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    wo = st == 'run'; Ed, I = collect('depth', wo); Ee, _ = collect('explore', wo)
    print(f'A35 events: real depth {len(Ed)} on {Ed.date.nunique() if len(Ed) else 0} days | explore proxy {len(Ee)} on {Ee.date.nunique() if len(Ee) else 0} days' + (f' | A36 sampled bars {len(I)} on {I.date.nunique()} days' if len(I) else ''))
    if not wo: return
    Ed.to_csv(os.path.join(ROOT, 'scratch', 'fable_review_20261112', 'ratio_slope_depth_events.csv'), index=False); Ee.to_csv(os.path.join(ROOT, 'scratch', 'fable_review_20261112', 'ratio_slope_explore_events.csv'), index=False)
    print('\nA35 COUNTED (continuation after a precipitous Ratio drop, ETR units):')
    pa, ha, na = report_slope(Ed, 'T26a real depth'); pb, hb, nb = report_slope(Ee, 'T26b explore proxy')
    ps = np.array([pa, pb]); o = np.argsort(ps); adj = np.empty(2); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (2 - r_))); adj[i] = mx
    print(f'  Holm p {adj.round(4).tolist()}; LEAD T26a {bool(adj[0] < 0.10 and ha > 0 and na > 0)}, T26b {bool(adj[1] < 0.10 and hb > 0 and nb > 0)}')
    from scipy.stats import spearmanr
    rho = spearmanr(I.z, I.out)[0]; m = boot_days(I, lambda x: spearmanr(x.z, x.out)[0]); ud = sorted(I.date.unique()); h1 = I.date < ud[len(ud) // 2]
    r1, r2 = spearmanr(I[h1].z, I[h1].out)[0], spearmanr(I[~h1].z, I[~h1].out)[0]; lo, hi = np.percentile(m, [5, 95])
    print(f'\nA36 COUNTED T27 (DIVR z vs the next 10 bars, real depth): rho {rho:+.4f} [{lo:+.4f}, {hi:+.4f}] | halves {r1:+.4f} / {r2:+.4f} | LEAD {bool(abs(rho) >= 0.05 and (lo > 0 or hi < 0) and np.sign(r1) == np.sign(r2) == np.sign(rho))}')
    q = pd.qcut(I.z, 5, labels=False); print('  next-10-bar move (ETR) by DIVR z fifth (bid-light ... bid-heavy):', I.groupby(q).out.mean().round(3).tolist())

if __name__ == '__main__': main()
