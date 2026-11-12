"""Prereg amendment A29 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): can the liquidity pull's 30-bar hold be chosen per situation, walk-forward, by a simple
rule (arm R) or by a small LightGBM model (arm M), and beat the fixed 30 bars? Explore RTH onsets; every number for a week uses only earlier weeks. 2 counted tests, Holm 0.10.
Stages: test | count (factors only, no outcome) | run (one look, family fable_review_adaptive_hold_20261112).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/adaptive_hold.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111'): sys.path.insert(0, os.path.join(ROOT, p))
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); HS = (5, 10, 15, 20, 30, 45, 60); SEED = 20261112; DRAWS = 10000; WARM_WEEKS = 13; MIN_CELL = 100
FEATS = ['es_z', 'nq_z', 'zroc', 'etr_rel', 'day_share', 'min_open', 'side']


def tod_of(min_open):
    """RTH thirds by the signal bar: before 11:30 (120 min after the open), 11:30 to 14:00 (270), after 14:00."""
    return 'EARLY' if min_open < 120 else ('MID' if min_open < 270 else 'LATE')

def best_h(hist, cols):
    """The hold with the highest mean net in a history frame (ties: the first in HS order)."""
    m = hist[cols].mean().values; return HS[int(np.nanargmax(m))]

def choose_rule(hist, cell_of_row):
    """Arm R for one week: per cell the best H over the earlier fires of that cell, or the pooled best H when the cell has fewer than MIN_CELL earlier fires."""
    cols = [f'n{h}' for h in HS]; pooled = best_h(hist, cols); out = {}
    for cell, g in hist.groupby('cell'): out[cell] = best_h(g, cols) if len(g) >= MIN_CELL else pooled
    return lambda c: out.get(c, pooled)

def run_tests():
    assert tod_of(0) == 'EARLY' and tod_of(119.9) == 'EARLY' and tod_of(120) == 'MID' and tod_of(270) == 'LATE'
    h = pd.DataFrame({f'n{x}': [0.0, 0.0] for x in HS}); h['n45'] = [5.0, 7.0]; h['cell'] = ['A', 'A']; assert best_h(h, [f'n{x}' for x in HS]) == 45
    big = pd.DataFrame({f'n{x}': np.zeros(150) for x in HS}); big['n10'] = 1.0; big['cell'] = 'B'
    small = pd.DataFrame({f'n{x}': np.zeros(5) for x in HS}); small['n60'] = 9.0; small['cell'] = 'C'
    ch = choose_rule(pd.concat([big, small]), None); assert ch('B') == 10 and ch('C') == 10 and ch('Z') == 10, 'C has fewer than 100 earlier fires -> pooled best (10)'
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'vacuum_sim', 'unified_exit_lock.py'), 'test'], capture_output=True, text=True); assert 'ALL PASS' in r.stdout
    print('unit tests: all pass')


def collect(with_outcome):
    import unified_exit_lock as U, features as Fm
    from vacuum_refill import level_state, day_low_share, rth_window
    E = pd.read_csv(os.path.join(OUT, 'es_shared_events.csv')); E = E[E.track == 'RTH']; ES = {(d, int(a)): (z1, z2, lb) for d, a, z1, z2, lb in zip(E.date, E.a, E.es_z, E.nq_z, E.lab)}
    rows = []; prior = []
    for X in U.explore_sessions():
        d, P, n0, F, close = X['date'], X['P'], X['n0'], X['F'], X['close']; assert d <= '2025-05-16'
        en = P['en']; etr = Fm.ema(F['tr']); rel = level_state(etr, en, n0, close, prior)
        for e in U.session_onsets(d, P, n0, F, close):
            if e['pop'] != 'V_RTH': continue
            a, s = e['a'], e['s']; mo = (18 * 60 + float(en[a]) / 60.0) % 1440 - 570; es = ES.get((d, a))
            sh = day_low_share(rel, en, n0, close, a) if rel is not None else np.nan
            r = dict(date=d, a=a, side=s, min_open=mo, tod=tod_of(mo), zroc=float(F['zroc'][a]), etr_rel=float(rel[a]) if rel is not None and np.isfinite(rel[a]) else np.nan, day_share=sh,
                     daylow=('LOW' if sh >= 0.5 else 'NOT') if np.isfinite(sh) else 'UNK', es_z=es[0] if es else np.nan, nq_z=es[1] if es else np.nan, eslab=es[2] if es else 'UNLABELLED')
            if with_outcome:
                o, h_, l, c = e['o'], e['h'], e['l'], e['c']
                for H in HS: r[f'n{H}'] = U.sim_vac(o, h_, l, c, e['ei'], min(a + H, e['flat']), s, e['sd'], None)[0]
                assert abs(r['n30'] - U.sim_vac(o, h_, l, c, e['ei'], e['last'], s, e['sd'], None)[0]) < 1e-9, 'H = 30 must equal the live rule'
            rows.append(r)
        w = rth_window(en, n0, close); prior.append((Fm.hour_et(np.asarray(en, float)[w]), np.asarray(etr, float)[w]))
    D = pd.DataFrame(rows); D['cell'] = D.tod + '|' + D.daylow + '|' + D.eslab
    D['week'] = pd.to_datetime(D.date).dt.to_period('W-SUN').astype(str); return D


def walk(D):
    import lightgbm as lgb
    weeks = sorted(D.week.unique()); scored = weeks[WARM_WEEKS:]; D = D.copy(); D['hR'] = np.nan; D['hM'] = np.nan
    months = pd.to_datetime(D.date).dt.to_period('M').astype(str); models = {}; fitted_for = None
    for w in scored:
        hist = D[D.week < w]; cur = D.week == w; ch = choose_rule(hist, None); D.loc[cur, 'hR'] = D.loc[cur, 'cell'].map(ch)
        mon = months[cur].iloc[0]
        if mon != fitted_for:                                                 # refit at the start of each month, on all earlier fires
            hm = D[months < mon]; Xh = hm[FEATS].astype(float).values
            models = {H: lgb.LGBMRegressor(n_estimators=200, learning_rate=0.05, num_leaves=15, min_child_samples=50, random_state=SEED, verbose=-1).fit(Xh, hm[f'n{H}'].values) for H in HS}
            fitted_for = mon
        pr = np.column_stack([models[H].predict(D.loc[cur, FEATS].astype(float).values) for H in HS]); D.loc[cur, 'hM'] = [HS[i] for i in pr.argmax(1)]
    S = D[D.week.isin(scored)].copy()
    for arm in ('R', 'M'): S[f'net{arm}'] = [r[f'n{int(h)}'] for h, (_, r) in zip(S[f'h{arm}'], S.iterrows())]
    rng = np.random.default_rng(SEED); S['hP'] = rng.choice(HS, len(S)); S['netP'] = [r[f'n{int(h)}'] for h, (_, r) in zip(S.hP, S.iterrows())]
    return S

def boot(S, v):
    ud = np.array(sorted(S.date.unique())); k = np.searchsorted(ud, S.date.values); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def report(S):
    print(f'scored fires {len(S)} on {S.date.nunique()} days ({S.week.nunique()} weeks after a {WARM_WEEKS}-week warm-up); fixed 30-bar mean net {S.n30.mean():+.2f} points')
    ud = sorted(S.date.unique()); h1 = S.date.values < ud[len(ud) // 2]; res = {}
    for arm, nm in (('R', 'T21a rule (best hold per situation, past weeks)'), ('M', 'T21b ML (LightGBM, monthly refit)'), ('P', 'placebo (random hold), descriptive')):
        v = (S[f'net{arm}'] - S.n30).values; m = boot(S, v); p = float(np.mean(m <= 0)); best = pd.Series(v).groupby(S.date.values).sum().sort_values(ascending=False).index[:5]; nb = v[~S.date.isin(best).values].mean()
        print(f'  {nm:50s} {S[f"net{arm}"].mean():+6.2f} pt | minus fixed 30 {v.mean():+.2f} [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} | halves {v[h1].mean():+.2f} / {v[~h1].mean():+.2f} | without 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f}')
        res[arm] = (p, min(v[h1].mean(), v[~h1].mean()), nb)
    ps = np.array([res['R'][0], res['M'][0]]); o = np.argsort(ps); adj = np.empty(2); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (2 - r_))); adj[i] = mx
    for k, (arm, a_) in enumerate((('R', adj[0]), ('M', adj[1]))): print(f'  arm {arm}: Holm p {a_:.4f}; LEAD (Holm < 0.10, both halves > 0, positive without the 5 best days): {bool(a_ < 0.10 and res[arm][1] > 0 and res[arm][2] > 0)}')
    print('\nDESCRIPTIVE: every fixed hold over the scored fires (hindsight, not a rule):', '  '.join(f'{h}: {S[f"n{h}"].mean():+.2f}' for h in HS))
    for arm in ('R', 'M'): print(f'  arm {arm} picks:', S[f'h{arm}'].astype(int).value_counts().sort_index().to_dict())

def count(D):
    print(f'RTH onsets {len(D)} on {D.date.nunique()} days, {D.week.nunique()} weeks (scored after {WARM_WEEKS}); cells {D.cell.nunique()}')
    print('  factor counts:', D.tod.value_counts().to_dict(), D.daylow.value_counts().to_dict(), D.eslab.value_counts().to_dict())


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count(collect(False))
    elif st == 'run':
        run_tests(); D = collect(True); D.to_csv(os.path.join(OUT, 'adaptive_hold_events.csv'), index=False); count(D); S = walk(D); S.to_csv(os.path.join(OUT, 'adaptive_hold_scored.csv'), index=False); report(S)
    else: raise SystemExit('stage: test | count | run')
