#!/usr/bin/env python3
"""B0 vs its random placebo: descriptive diagnostic (prereg docs/B0_VS_RANDOM_DIAGNOSTIC_PREREG_20261213.md, register row 490).
Read-only. Ten frozen cuts (C1..C10), two windows side by side, parity gate first. No verdicts. Writes
scratch/lab/b0_vs_random_diagnostic/{report.md,result.json}. `selftest` argv runs synthetic assertions only.
Run: scratch/.venv/bin/python -I -W ignore scripts/fire_sim/b0_vs_random_diagnostic.py"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
WT = os.path.join(ROOT, 'scripts', 'fire_sim')
PKL = os.path.join(ROOT, 'scratch', 'lab', 'b0_context.pkl')
OUT = os.path.join(ROOT, 'scratch', 'lab', 'b0_vs_random_diagnostic')
SEED, NBOOT, MIN_N = 20261213, 2000, 20
EXCL = ('DEMOTED', 'EXEMPT_FROZEN')
ON_REASONS = ('TAKEN', 'OFF_FOR_DAY', 'DLL_1K')
WINS = ('REPLAY', 'FORWARD')
PARITY = {'FORWARD': (-1498.50, 125), 'REPLAY': (-5358.20, 970)}
BOARD_RAND = {'FORWARD': 489.75, 'REPLAY': 4205.60}


def sgn(x):
    return 0 if (x is None or not np.isfinite(x) or abs(x) < 1e-9) else int(np.sign(x))


# ---------------------------------------------------------------- unit-day structure
def classify(k):
    """k: kept fires (cols unit_dir, date, fired_ts, id, y, reason). Adds ud_rank (0-based order inside the unit-day) and
    per-unit-day table with on / mixed / n_taken / net_taken / run (consecutive ON fire-days ending here, 0 if benched)
    / prev ('first' | '>0' | '<=0': net of TAKEN fires on the unit's previous ON day; uses only earlier days)."""
    k = k.sort_values(['date', 'fired_ts', 'id'], kind='mergesort').copy()
    k['_on'] = k['reason'].isin(ON_REASONS)
    k['_bn'] = k['reason'].eq('DAY_BENCHED')
    k['_tk'] = k['reason'].eq('TAKEN')
    k['_ty'] = np.where(k['_tk'], k['y'], 0.0)
    k['ud_rank'] = k.groupby(['unit_dir', 'date'], sort=False).cumcount()
    ud = k.groupby(['unit_dir', 'date'], sort=True).agg(
        on=('_on', 'max'), bn=('_bn', 'max'), n_taken=('_tk', 'sum'), net_taken=('_ty', 'sum')).reset_index()
    ud['mixed'] = ud['on'] & ud['bn']
    runs, prevs = [], []
    for _, g in ud.groupby('unit_dir', sort=False):
        run, last = 0, None
        for on, net in zip(g['on'], g['net_taken']):
            run = run + 1 if on else 0
            runs.append(run)
            prevs.append('first' if last is None else ('>0' if last > 0 else '<=0'))
            if on:
                last = float(net)
    ud['run'], ud['prev'] = runs, prevs
    k = k.merge(ud[['unit_dir', 'date', 'on', 'mixed', 'run', 'prev']], on=['unit_dir', 'date'], how='left')
    k = k.rename(columns={'on': 'ud_on', 'mixed': 'ud_mixed', 'run': 'ud_run', 'prev': 'ud_prev'})
    return k, ud


# ---------------------------------------------------------------- bootstrap (day-blocked)
def _weights(D, nb, seed):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, D, size=(nb, D))
    W = np.zeros((nb, D))
    np.add.at(W, (np.arange(nb)[:, None], idx), 1.0)
    return W


def boot_diff(S1, n1, S0, n0, seed=SEED, nb=NBOOT):
    """Per-day sums / counts of group 1 and 0 (aligned arrays); returns (point diff of means, array of nb bootstrap diffs)."""
    W = _weights(len(S1), nb, seed)
    with np.errstate(all='ignore'):
        pt = S1.sum() / n1.sum() - S0.sum() / n0.sum()
        d = (W @ S1) / (W @ n1) - (W @ S0) / (W @ n0)
    return float(pt), d[np.isfinite(d)]


def boot_weighted(S1, n1, S0, n0, wt, seed=SEED, nb=NBOOT):
    """Matrices units x days. Per unit mean(group1) - mean(group0), averaged with unit weights wt (units missing a group in a draw drop out)."""
    W = _weights(S1.shape[1], nb, seed)

    def comb(Wm):
        with np.errstate(all='ignore'):
            d = (S1 @ Wm.T) / (n1 @ Wm.T) - (S0 @ Wm.T) / (n0 @ Wm.T)
        v = np.isfinite(d) * wt[:, None]
        return np.nansum(np.where(np.isfinite(d), d, 0.0) * wt[:, None], axis=0) / np.where(v.sum(0) > 0, v.sum(0), np.nan)
    pt = float(comb(np.ones((1, S1.shape[1])))[0])
    d = comb(W)
    return pt, d[np.isfinite(d)]


def ci(d):
    return {'ci80': [float(np.percentile(d, 10)), float(np.percentile(d, 90))],
            'ci95': [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], 'n_draws': int(len(d))}


# ---------------------------------------------------------------- cell statistics + lead rule
def cell(y, days):
    """Single cell: N, sum, mean (= sum/N), distinct days, sum after dropping best day / worst day, sign holds in both."""
    y = np.asarray(y, float)
    N = len(y)
    if N == 0:
        return dict(N=0, sum=0.0, mean=None, days=0, sum_nb=None, sum_nw=None, ok=False, sign=0, thin=True)
    ds = pd.Series(y).groupby(np.asarray(days)).sum()
    s = float(y.sum())
    nb, nw = s - float(ds.max()), s - float(ds.min())
    sg = sgn(s)
    return dict(N=N, sum=s, mean=s / N, days=int(len(ds)), sum_nb=nb, sum_nw=nw, thin=N < MIN_N, sign=sg,
                ok=bool(sg != 0 and sgn(nb) == sg and sgn(nw) == sg))


def contrast(ya, da, yb, db):
    """a (taken) minus b (benched first-fires): difference of means; leave-one-day-out min / max of the difference."""
    ca, cb = cell(ya, da), cell(yb, db)
    out = dict(a=ca, b=cb, N=min(ca['N'], cb['N']), diff=None, loo_min=None, loo_max=None, ok=False, sign=0)
    if ca['N'] == 0 or cb['N'] == 0:
        return out
    A = pd.DataFrame({'d': np.asarray(da), 'y': np.asarray(ya, float)}).groupby('d')['y'].agg(['sum', 'count'])
    B = pd.DataFrame({'d': np.asarray(db), 'y': np.asarray(yb, float)}).groupby('d')['y'].agg(['sum', 'count'])
    days = A.index.union(B.index)
    A, B = A.reindex(days).fillna(0.0), B.reindex(days).fillna(0.0)
    Sa, Na, Sb, Nb = A['sum'].values, A['count'].values, B['sum'].values, B['count'].values
    with np.errstate(all='ignore'):
        loo = (Sa.sum() - Sa) / (Na.sum() - Na) - (Sb.sum() - Sb) / (Nb.sum() - Nb)
    loo = loo[np.isfinite(loo)]
    out['diff'] = ca['mean'] - cb['mean']
    out['sign'] = sgn(out['diff'])
    if len(loo):
        out['loo_min'], out['loo_max'] = float(loo.min()), float(loo.max())
        out['ok'] = bool(out['sign'] != 0 and sgn(loo.min()) == out['sign'] and sgn(loo.max()) == out['sign'])
    return out


def lead_flag(by_win):
    """LEAD: same sign REPLAY/FORWARD (non-zero), replay N >= 20, leave-out check holds in both windows. FORWARD under N 20 = thin."""
    r, f = by_win['REPLAY'], by_win['FORWARD']
    if r['sign'] == 0 or r['sign'] != f['sign'] or r['N'] < MIN_N or not (r['ok'] and f['ok']):
        return ''
    return 'LEAD (thin fwd)' if f['N'] < MIN_N else 'LEAD'


# ---------------------------------------------------------------- selftest
def selftest():
    rows = []

    def add(u, d, h, r, y):
        rows.append(dict(unit_dir=u, date=d, fired_ts=pd.Timestamp(f'{d} {h}'), id=len(rows) + 1, reason=r, y=y))
    add('U', '2026-07-01', '10:00', 'TAKEN', 5.0); add('U', '2026-07-01', '10:30', 'TAKEN', -1.0)   # ON, net +4, run 1
    add('U', '2026-07-02', '10:00', 'DAY_BENCHED', 9.0)                                           # OFF, run resets
    add('U', '2026-07-03', '10:00', 'TAKEN', -3.0)                                                 # ON run 1, prev >0
    add('U', '2026-07-06', '10:00', 'OFF_FOR_DAY', 2.0)                                            # ON (no taken), run 2, prev <=0
    add('U', '2026-07-07', '10:00', 'TAKEN', 1.0)                                                  # ON run 3, prev net 0 -> <=0
    add('U', '2026-07-08', '10:00', 'TAKEN', 1.0); add('U', '2026-07-08', '11:00', 'DAY_BENCHED', 0.0)  # mixed -> ON, run 4
    add('V', '2026-07-01', '10:00', 'DAY_BENCHED', 1.0); add('V', '2026-07-02', '10:00', 'DAY_BENCHED', 1.0)
    k, ud = classify(pd.DataFrame(rows))
    u = ud[ud.unit_dir == 'U'].set_index('date')
    assert list(u['on']) == [True, False, True, True, True, True], u['on'].tolist()
    assert list(u['run']) == [1, 0, 1, 2, 3, 4], u['run'].tolist()
    assert list(u['prev']) == ['first', '>0', '>0', '<=0', '<=0', '>0'], u['prev'].tolist()
    assert bool(u.loc['2026-07-08', 'mixed']) and int(ud['mixed'].sum()) == 1
    assert not ud[ud.unit_dir == 'V']['on'].any()
    assert list(k[k.unit_dir == 'U'].ud_rank[:3]) == [0, 1, 0]
    c = cell([1, 2, -10], ['a', 'b', 'c'])
    assert abs(c['mean'] - (-7 / 3)) < 1e-9 and c['sign'] == -1 and c['thin']
    assert cell([5, 5], ['a', 'a'])['ok'] is False          # one day carries it
    S1, n1, S0, n0 = np.array([4., -1, 3, 2]), np.array([2., 1, 1, 2]), np.array([1., 1, -2, 0]), np.array([1., 1, 1, 0])
    p1, d1 = boot_diff(S1, n1, S0, n0)
    p2, d2 = boot_diff(S1, n1, S0, n0)
    assert p1 == p2 and np.array_equal(d1, d2) and abs(p1 - (8 / 6 - 0 / 3)) < 1e-9
    assert not np.array_equal(d1, boot_diff(S1, n1, S0, n0, seed=SEED + 1)[1])
    pw, dw = boot_weighted(np.vstack([S1, S1]), np.vstack([n1, n1]), np.vstack([S0, S0]), np.vstack([n0, n0]), np.array([3., 1.]))
    assert abs(pw - p1) < 1e-9 and np.array_equal(dw, boot_weighted(np.vstack([S1, S1]), np.vstack([n1, n1]), np.vstack([S0, S0]), np.vstack([n0, n0]), np.array([3., 1.]))[1])
    print('selftest PASS')


# ---------------------------------------------------------------- generic cut runner + formatting
def fs_(c):
    return '0' if c['N'] == 0 else f"{c['N']}/{c['sum']:+.0f}/{c['mean']:+.2f}" + (' thin' if c['thin'] else '')


def fc(c):
    if c['N'] == 0:
        return '0'
    return f"{c['N']} / {c['sum']:+.0f} / {c['mean']:+.2f} / d{c['days']} / {c['sum_nb']:+.0f} / {c['sum_nw']:+.0f}" + (' thin' if c['thin'] else '')


def fx(x):
    if x['diff'] is None:
        return f"T {fs_(x['a'])} | B {fs_(x['b'])} | diff n/a"
    return f"T {fs_(x['a'])} | B {fs_(x['b'])} | diff {x['diff']:+.2f} [LOO {x['loo_min']:+.2f}, {x['loo_max']:+.2f}]"


def run_cut(df, col, order, mode):
    """mode 'single': TAKEN fires per cell. mode 'contrast': TAKEN fires vs benched unit-day first-fires (OFF unit-days of units B0 took in that window)."""
    res = {}
    for c in order:
        by = {}
        for w in WINS:
            d = df[df.win == w]
            t = d[d.reason.eq('TAKEN') & (d[col] == c)]
            if mode == 'single':
                by[w] = cell(t.y.values, t.date.values)
            else:
                units = set(d.loc[d.reason.eq('TAKEN'), 'unit_dir'])
                b = d[d.unit_dir.isin(units) & (d.ud_rank == 0) & ~d.ud_on.astype(bool) & (d[col] == c)]
                by[w] = contrast(t.y.values, t.date.values, b.y.values, b.date.values)
        res[str(c)] = dict(by, lead=lead_flag(by))
    return res


def render(title, res, mode, note=''):
    L = [f'### {title}', note, '']
    if mode == 'single':
        L += ['cell | REPLAY N / sum / mean / days / sum-no-best / sum-no-worst | FORWARD same | flag', '---|---|---|---']
        L += [f"{k} | {fc(v['REPLAY'])} | {fc(v['FORWARD'])} | {v['lead']}" for k, v in res.items()]
    else:
        L += ['cell | REPLAY (T = taken fires, B = benched first-fires; N/sum/mean) | FORWARD | flag', '---|---|---|---']
        L += [f"{k} | {fx(v['REPLAY'])} | {fx(v['FORWARD'])} | {v['lead']}" for k, v in res.items()]
    return L + ['']


def extremes(res, mode):
    key = (lambda c: c['mean']) if mode == 'single' else (lambda c: c['diff'])
    rows = [(k, v['REPLAY']['N'] if mode == 'single' else v['REPLAY']['N'], key(v['REPLAY']), key(v['FORWARD']),
             v['FORWARD']['N']) for k, v in res.items() if v['REPLAY']['N'] >= MIN_N and key(v['REPLAY']) is not None]
    rows.sort(key=lambda r: r[2])
    pick = rows[:2] + [r for r in rows[-2:] if r not in rows[:2]]
    return [dict(cell=r[0], replay_N=r[1], replay_metric=r[2], forward_metric=r[3], forward_N=r[4]) for r in pick]


# ---------------------------------------------------------------- C2 / C5
def c2(k, ud):
    out = {}
    for w in WINS:
        d = k[k.win == w]
        units = d[d.reason.eq('TAKEN')].groupby('unit_dir').size()
        f = d[(d.ud_rank == 0) & d.unit_dir.isin(units.index)]
        on, off = f[f.ud_on.astype(bool)], f[~f.ud_on.astype(bool)]
        cc = contrast(on.y.values, on.date.values, off.y.values, off.date.values)
        days = np.array(sorted(d.date.unique()))

        def per_day(g):
            s = g.groupby('date').y.agg(['sum', 'count']).reindex(days).fillna(0.0)
            return s['sum'].values, s['count'].values

        def mats(g):
            s = g.groupby(['unit_dir', 'date']).y.agg(['sum', 'count'])
            return [s[c].unstack('date').reindex(index=units.index, columns=days).fillna(0.0).values for c in ('sum', 'count')]
        S1, n1 = per_day(on)
        S0, n0 = per_day(off)
        pt, bd = boot_diff(S1, n1, S0, n0)
        assert abs(pt - cc['diff']) < 1e-9
        M1, m1 = mats(on)
        M0, m0 = mats(off)
        wt = units.values.astype(float)
        both = (m1.sum(1) > 0) & (m0.sum(1) > 0)
        ptw, bw = boot_weighted(M1, m1, M0, m0, wt)
        sub = (m1.sum(1) >= 5) & (m0.sum(1) >= 5)          # robustness (not in the prereg): units with >= 5 ON and >= 5 benched unit-days
        w5 = None
        if sub.sum() > 0:
            p5, b5 = boot_weighted(M1[sub], m1[sub], M0[sub], m0[sub], wt[sub])
            w5 = dict(diff=p5, units_used=int(sub.sum()), **ci(b5))
        with np.errstate(all='ignore'):
            pu = [dict(unit_dir=u, takes=int(t), n_on=int(a), n_off=int(b_), diff=float(x)) for u, t, a, b_, x in zip(
                units.index, wt, m1.sum(1), m0.sum(1), M1.sum(1) / m1.sum(1) - M0.sum(1) / m0.sum(1)) if np.isfinite(x)]
        # robustness: taken fires vs benched first-k (k = unit's median takes per ON unit-day that took >= 1)
        u = ud[(ud.date >= (d.date.min())) & (ud.date <= d.date.max()) & ud.unit_dir.isin(units.index) & ud.on & (ud.n_taken >= 1)]
        kmap = np.ceil(u.groupby('unit_dir').n_taken.median()).clip(lower=1)
        t = d[d.reason.eq('TAKEN') & d.unit_dir.isin(units.index)]
        b = d[d.unit_dir.isin(units.index) & ~d.ud_on.astype(bool) & (d.ud_rank < d.unit_dir.map(kmap).fillna(0))]
        rob = contrast(t.y.values, t.date.values, b.y.values, b.date.values)
        out[w] = dict(units_taken=int(len(units)), on_firstfire=cc['a'], off_firstfire=cc['b'], diff=cc['diff'], loo_min=cc['loo_min'],
                      loo_max=cc['loo_max'], boot=ci(bd), diff_point_boot=pt,
                      weighted=dict(diff=ptw, units_used=int(both.sum()), units_dropped=int((~both).sum()), **ci(bw)), weighted_min5=w5, per_unit=pu,
                      robust_taken_vs_benched_firstk=rob, ud_days=int(len(days)))
    return out


def c5(dfa, T):
    out = {'pooled_parity': {}, 'units': {}}
    for w in WINS:
        sub = dfa[dfa.win == w].reset_index(drop=True)
        tk = sub.took.values.astype(bool)
        pooled = T.simulate_random_placebo(sub, tk, n_seeds=200, seed_base=T.RAND_SEED)
        out['pooled_parity'][w] = dict(median=pooled['net'], board=BOARD_RAND[w], b0_net=float(sub.y.values[tk].sum()),
                                       b0_pct=pooled['b0_net_pct'], ok=bool(abs(pooled['net'] - BOARD_RAND[w]) <= 0.01))
        rows, rest_units = [], []
        for u, su in sub.groupby('unit_dir', sort=True):
            su = su.reset_index(drop=True)
            m = su.took.values.astype(bool)
            if m.sum() == 0:
                continue
            if m.sum() < 5:
                rest_units.append(u)
                continue
            p = T.simulate_random_placebo(su, m, n_seeds=200, seed_base=T.RAND_SEED)
            rows.append(dict(unit_dir=u, takes=int(m.sum()), b0_net=float(su.y.values[m].sum()), placebo_median=p['net'],
                             p10=p['net_p10'], p90=p['net_p90'], gap=float(su.y.values[m].sum() - p['net']), b0_pct=p['b0_net_pct']))
        rows.sort(key=lambda r: r['gap'])
        rest = None
        if rest_units:
            sr = sub[sub.unit_dir.isin(rest_units)].reset_index(drop=True)
            m = sr.took.values.astype(bool)
            p = T.simulate_random_placebo(sr, m, n_seeds=200, seed_base=T.RAND_SEED)
            rest = dict(units=len(rest_units), takes=int(m.sum()), b0_net=float(sr.y.values[m].sum()), placebo_median=p['net'],
                        gap=float(sr.y.values[m].sum() - p['net']), b0_pct=p['b0_net_pct'])
        out['units'][w] = dict(rows=rows, rest=rest, sum_gap_listed=float(sum(r['gap'] for r in rows)))
    return out


# ---------------------------------------------------------------- main
def tbucket(ts):
    m = ts.dt.hour * 60 + ts.dt.minute
    edges = [(1080, 1440, '18-24'), (0, 360, '00-06'), (360, 570, '06-09:30'), (570, 660, '09:30-11'), (660, 840, '11-14'), (840, 1080, '14-16+')]
    out = pd.Series('?', index=ts.index)
    for lo, hi, nm in edges:
        out[(m >= lo) & (m < hi)] = nm
    return out


def lean_cols(work, DLS):
    d = DLS.fire_directions(work)
    sf = np.where(d == 'LONG', 1.0, np.where(d == 'SHORT', -1.0, np.nan))

    def cls(lean):
        s = np.sign(lean)
        return np.where(np.isfinite(lean) & (s != 0) & np.isfinite(sf), np.where(s * sf > 0, 'with', 'against'), 'none')
    w2 = work[['fired_ts', 'id']].copy()
    w2['fired_ts'] = work['fired_ts'].dt.tz_localize('America/New_York', ambiguous=np.ones(len(work), bool), nonexistent='shift_forward').dt.tz_convert('UTC')
    return cls(DLS.lean_at_fires(work)), cls(DLS.lean_at_fires(w2))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    sys.path.insert(0, WT)
    os.chdir(WT)
    d = pickle.load(open(PKL, 'rb'))
    work, fs = d['work'].reset_index(drop=True), str(d['forward_start'])
    mask, reasons, blind = np.asarray(d['b0_mask'], bool), np.asarray(d['b0_reasons']).astype(str), np.asarray(d['blind_mask'], bool)
    dates = work['eff_session_date'].astype(str).values
    fw = dates >= fs
    par = {}
    for w, sel in (('FORWARD', mask & fw), ('REPLAY', mask & ~fw)):
        got, n = round(float(work['y'].values[sel].sum()), 2), int(sel.sum())
        want, wn = PARITY[w]
        par[w] = dict(net=got, trades=n, want_net=want, want_trades=wn, ok=bool(abs(got - want) <= 0.01 and n == wn))
        print(f"PARITY B0 {w}: net {got} / {n} trades (want {want} / {wn}) -> {'PASS' if par[w]['ok'] else 'FAIL'}")
    if not all(p['ok'] for p in par.values()):
        print('PARITY GATE FAILED: stopping before any cut')
        sys.exit(1)
    import tournament as T
    import daily_lean_skip as DLS
    print('fired_ts dtype:', work['fired_ts'].dtype, '(naive; RTH fires start 09:30 and GLX sessions open 18:00, so it is America/New_York wall clock)')
    dfa = work.copy()
    dfa['date'], dfa['win'], dfa['reason'], dfa['took'] = dates, np.where(fw, 'FORWARD', 'REPLAY'), reasons, mask
    dfa['excl'] = blind | np.isin(reasons, EXCL)
    lean_asc, lean_tz = lean_cols(work, DLS)
    dfa['lean_c'], dfa['lean_tz'] = lean_asc, lean_tz
    dfa['tb'] = tbucket(dfa['fired_ts'])
    dfa['c6'] = dfa['sess'].astype(str) + '|' + dfa['style_group'].astype(str) + '|' + dfa['dir'].astype(str)
    dfa['vix'] = dfa['vix1d_high_latest'].astype(float).astype(int).astype(str)
    dfa['envt'] = np.where(dfa['env_pct'].isna(), 'missing', np.where(dfa['env_pct'] < 1 / 3, 'low', np.where(dfa['env_pct'] < 2 / 3, 'mid', 'high')))
    k, ud = classify(dfa[~dfa['excl']])
    k['rb'] = pd.cut(k['ud_run'], [-1, 0, 1, 3, 7, 10 ** 6], labels=['benched', '1', '2-3', '4-7', '8+']).astype(str)
    k['ob'] = np.where(k['ud_rank'] == 0, '1st', np.where(k['ud_rank'] == 1, '2nd', '3rd+'))
    ud['win'] = np.where(ud['date'] >= fs, 'FORWARD', 'REPLAY')
    mixed = ud[ud.mixed]
    print(f"excluded fires: {int(dfa['excl'].sum())} of {len(dfa)} (blind {int(blind.sum())}); unit-days {len(ud)}; ON {int(ud.on.sum())}, "
          f"benched {int((~ud.on).sum())}; mixed (ON-type + DAY_BENCHED fires on one unit-day) {len(mixed)} -> classed ON (any TAKEN/OFF_FOR_DAY/DLL_1K)")
    R = {'parity': par, 'unitday': dict(total=len(ud), on=int(ud.on.sum()), benched=int((~ud.on).sum()), mixed=len(mixed))}
    L = ['# B0 vs random placebo: descriptive diagnostic (prereg 20261213, register row 490)', '',
         f"Parity gate PASS: forward {par['FORWARD']['net']} / {par['FORWARD']['trades']}, replay {par['REPLAY']['net']} / {par['REPLAY']['trades']}. "
         f"Excluded from every cut: blind-masked, DEMOTED, EXEMPT_FROZEN ({int(dfa['excl'].sum())} fires). Unit-days: {len(ud)} "
         f"(ON {int(ud.on.sum())}, benched {int((~ud.on).sum())}, mixed {len(mixed)} classed ON). Money: 1 MNQ, y includes the $2 round trip. "
         'Cell format: N / sum / mean(=sum/N) / distinct days / sum without best day / sum without worst day. LEAD = prereg rule.', '']
    # C1
    r1 = {}
    for rs in ('TAKEN', 'DAY_BENCHED', 'OFF_FOR_DAY', 'DLL_1K'):
        r1[rs] = {w: cell(k[(k.win == w) & (k.reason == rs)].y.values, k[(k.win == w) & (k.reason == rs)].date.values) for w in WINS}
        r1[rs]['lead'] = ''
    R['C1'] = r1
    L += render('C1 by B0 reason (all kept fires; no LEAD flag, descriptive)', r1, 'single')
    # C2
    r2 = c2(k, ud)
    R['C2'] = r2
    L += ['### C2 PRIMARY: first fire of each unit-day, ON vs benched (units B0 took at least once in the window)', '',
          'window | ON N / sum / mean | benched N / sum / mean | diff ON-benched | LOO min..max | boot 80% CI | boot 95% CI | weighted diff (units used) | w 80% CI | w 95% CI', '---|---|---|---|---|---|---|---|---|---']
    for w in WINS:
        x = r2[w]
        L.append(f"{w} ({x['units_taken']} units) | {fs_(x['on_firstfire'])} | {fs_(x['off_firstfire'])} | {x['diff']:+.2f} | {x['loo_min']:+.2f}..{x['loo_max']:+.2f} | "
                 f"[{x['boot']['ci80'][0]:+.2f}, {x['boot']['ci80'][1]:+.2f}] | [{x['boot']['ci95'][0]:+.2f}, {x['boot']['ci95'][1]:+.2f}] | "
                 f"{x['weighted']['diff']:+.2f} ({x['weighted']['units_used']}; dropped {x['weighted']['units_dropped']}) | "
                 f"[{x['weighted']['ci80'][0]:+.2f}, {x['weighted']['ci80'][1]:+.2f}] | [{x['weighted']['ci95'][0]:+.2f}, {x['weighted']['ci95'][1]:+.2f}]")
    L += ['', 'Robustness, taken fires vs benched first-k (k = unit median takes per ON day):', '']
    L += [f"- {w}: {fx(r2[w]['robust_taken_vs_benched_firstk'])}" for w in WINS]
    L += ['', 'Robustness (not in the prereg), take-weighted diff restricted to units with >= 5 ON and >= 5 benched unit-days:', '']
    L += [f"- {w}: " + ('none' if not r2[w]['weighted_min5'] else f"{r2[w]['weighted_min5']['diff']:+.2f} ({r2[w]['weighted_min5']['units_used']} units), "
          f"80% [{r2[w]['weighted_min5']['ci80'][0]:+.2f}, {r2[w]['weighted_min5']['ci80'][1]:+.2f}], 95% [{r2[w]['weighted_min5']['ci95'][0]:+.2f}, {r2[w]['weighted_min5']['ci95'][1]:+.2f}]") for w in WINS] + ['']
    # C3, C4, C10
    r3 = run_cut(k, 'rb', ['1', '2-3', '4-7', '8+'], 'single')
    r4 = run_cut(k, 'ud_prev', ['first', '>0', '<=0'], 'single')
    r10 = run_cut(k, 'ob', ['1st', '2nd', '3rd+'], 'single')
    r6 = run_cut(k, 'c6', sorted(k.c6.unique()), 'contrast')
    r7 = run_cut(k, 'tb', ['18-24', '00-06', '06-09:30', '09:30-11', '11-14', '14-16+'], 'contrast')
    r8a = run_cut(k, 'vix', ['0', '1'], 'contrast')
    r8b = run_cut(k, 'envt', ['low', 'mid', 'high', 'missing'], 'contrast')
    r9 = run_cut(k, 'lean_c', ['with', 'against', 'none'], 'contrast')
    r9t = run_cut(k, 'lean_tz', ['with', 'against', 'none'], 'contrast')
    for key, r in (('C3', r3), ('C4', r4), ('C6', r6), ('C7', r7), ('C8_vix1d', r8a), ('C8_env_thirds', r8b), ('C9', r9), ('C9_tz_sensitivity', r9t), ('C10', r10)):
        R[key] = r
    L += render('C3 switch age: taken fires by the unit\'s run of consecutive ON fire-days ending that day', r3, 'single',
                'Run counts from the data start (07-09), so early runs are left-censored.')
    L += render('C4 taken fires by the unit\'s PREVIOUS ON day net (TAKEN fires that day)', r4, 'single', 'An ON day with no taken fire counts as net 0 (<=0).')
    L += render('C6 session x style x side: taken fires vs benched unit-day first-fires', r6, 'contrast', 'Benched side restricted to units B0 took in that window.')
    L += render('C7 time of day (ET wall clock of fired_ts): taken vs benched first-fires', r7, 'contrast')
    L += render('C8a VIX1D-high flag (vix1d_high_latest): taken vs benched first-fires', r8a, 'contrast', 'NOTE: REPLAY cells are in-sample for B5/B6.')
    L += render('C8b env_pct thirds (<1/3, <2/3, rest): taken vs benched first-fires', r8b, 'contrast', 'NOTE: REPLAY cells are in-sample for B5/B6.')
    L += render('C9 daily lean via daily_lean_skip.lean_at_fires(work), exactly as B6 calls it', r9, 'contrast',
                'NOTE: REPLAY cells are in-sample for B5/B6. DATA CHECK: fired_ts is naive ET but lean_at_fires reads it as UTC, so the lean used is ~4-5h older than the fire.')
    L += render('C9 tz sensitivity (not a cut, not LEAD-eligible): same function, fired_ts localised ET -> UTC', r9t, 'contrast')
    L += render('C10 fire order inside the unit-day (rank among kept fires), taken fires', r10, 'single')
    # C5
    r5 = c5(dfa, T)
    R['C5'] = r5
    L += ['### C5 per unit_dir: B0 net vs the unit\'s own placebo (200 seeds, tournament function, seed base ' + str(T.RAND_SEED) + ')', '',
          'Pooled parity (all window rows, same row set as the board B_RAND): ' + '; '.join(
              f"{w} median {p['median']:+.2f} vs board {p['board']:+.2f} -> {'PASS' if p['ok'] else 'FAIL'} (B0 net {p['b0_net']:+.2f}, B0 pct {p['b0_pct']})" for w, p in r5['pooled_parity'].items()),
          'Per-unit calls use that unit\'s rows alone, so each unit\'s placebo draws differ from the pooled call\'s draws (distribution is the same construction).', '']
    for w in WINS:
        u = r5['units'][w]
        L += [f'{w} (units with >= 5 takes; sorted by gap = B0 net - placebo median)', '', 'unit_dir | takes | B0 net | placebo median [p10, p90] | gap | B0 pct', '---|---|---|---|---|---']
        L += [f"{x['unit_dir']} | {x['takes']} | {x['b0_net']:+.0f} | {x['placebo_median']:+.0f} [{x['p10']:+.0f}, {x['p90']:+.0f}] | {x['gap']:+.0f} | {x['b0_pct']}" for x in u['rows']]
        if u['rest']:
            x = u['rest']
            L.append(f"rest ({x['units']} units, <5 takes, pooled call) | {x['takes']} | {x['b0_net']:+.0f} | {x['placebo_median']:+.0f} | {x['gap']:+.0f} | {x['b0_pct']}")
        L += [f"sum of listed gaps {u['sum_gap_listed']:+.0f}", '']
    # summary
    S = ['## What the numbers say (descriptive; no verdict)', '']
    for w in WINS:
        x, c1 = r2[w], r1
        ex0 = lambda c: 'excludes 0' if (c[0] > 0 or c[1] < 0) else 'spans 0'
        S.append(f"- C1 {w}: TAKEN mean {c1['TAKEN'][w]['mean']:+.2f} (N {c1['TAKEN'][w]['N']}), DAY_BENCHED mean {c1['DAY_BENCHED'][w]['mean']:+.2f} (N {c1['DAY_BENCHED'][w]['N']}).")
        S.append(f"- C2 {w}: ON first-fire mean {x['on_firstfire']['mean']:+.2f} (N {x['on_firstfire']['N']}), benched {x['off_firstfire']['mean']:+.2f} (N {x['off_firstfire']['N']}); "
                 f"ON minus benched {x['diff']:+.2f}, 80% CI {ex0(x['boot']['ci80'])}, 95% CI {ex0(x['boot']['ci95'])}; take-weighted {x['weighted']['diff']:+.2f} "
                 f"(80% {ex0(x['weighted']['ci80'])}, 95% {ex0(x['weighted']['ci95'])}).")
    leads = [f"{ck}:{cn}" for ck, r in R.items() if ck not in ('parity', 'unitday', 'C1', 'C2', 'C5', 'C9_tz_sensitivity') for cn, v in r.items() if v['lead']]
    S.append('- LEAD cells (prereg rule): ' + (', '.join(leads) if leads else 'none') + '.')
    for ck, mode in (('C3', 'single'), ('C4', 'single'), ('C6', 'contrast'), ('C7', 'contrast'), ('C8_vix1d', 'contrast'), ('C8_env_thirds', 'contrast'), ('C9', 'contrast'), ('C10', 'single')):
        ex = extremes(R[ck], mode)
        R[ck + '_extremes'] = ex
        S.append(f"- {ck} extremes (replay N >= 20, metric = {'mean' if mode == 'single' else 'taken-minus-benched mean diff'}): " + '; '.join(
            f"{e['cell']} replay {e['replay_metric']:+.2f} (N {e['replay_N']}) / forward {e['forward_metric'] if e['forward_metric'] is None else format(e['forward_metric'], '+.2f')} (N {e['forward_N']})" for e in ex))
    for w in WINS:
        u = r5['units'][w]
        worst = u['rows'][:3]
        S.append(f"- C5 {w}: pooled B0 net {r5['pooled_parity'][w]['b0_net']:+.0f} vs placebo median {r5['pooled_parity'][w]['median']:+.0f}; three largest negative gaps: "
                 + ', '.join(f"{x['unit_dir']} {x['gap']:+.0f} ({x['takes']} takes)" for x in worst) + f"; units with gap < 0: {sum(1 for x in u['rows'] if x['gap'] < 0)} of {len(u['rows'])} listed.")
    L = L[:2] + S + [''] + L[2:]
    txt = '\n'.join(L)
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, 'report.md'), 'w').write(txt + '\n')
    json.dump(R, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    print(txt)


if __name__ == '__main__':
    main()
