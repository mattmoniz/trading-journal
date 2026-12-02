"""Row 249: next 2 hours -- break the session part's high / low so far, or stay inside? (docs/T5A_BREAK_OR_INSIDE_PREREG_20261202.md)

  --dry   population only: counts per root / part / fold and the drop reasons. Reads NO outcome (no window bar is touched).
  (none)  logs ONE EXPLORE look (family t5a_break_inside_20261202, tests 3) BEFORE any label is computed, then runs sections 4-6.

Reuse (hr-022): forecasts come from the v3 T5A walk-forward files, never recomputed. No lookahead (hr-020): H / L / R use bars with
START <= the event bar; the expected part range uses prior sessions only; minute bars are start-stamped (cv-118).
"""
import argparse, json, os, subprocess, sys
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(SM, 'next_tests')
PREREG = 'docs/T5A_BREAK_OR_INSIDE_PREREG_20261202.md'
FAMILY = 't5a_break_inside_20261202'
WIN = pd.Timedelta(minutes=120)
TICK = 0.25
TEST_YEARS = ['2021', '2022', '2023', '2024', '2025', '2026']
HALVES = (['2021', '2022', '2023'], ['2024', '2025', '2026'])
N_BOOT, SEED, BLOCK_DAYS = 10_000, 249, 5


def part_of(etmin):
    """RTH 09:30-16:00, Globex 18:00-09:29 (same trade_date); 16:00-18:00 belongs to neither."""
    return np.where((etmin >= 570) & (etmin < 960), 'RTH', np.where((etmin >= 1080) | (etmin < 570), 'GLOBEX', ''))


def load(root):
    q = pd.read_parquet(os.path.join(SM, 'v3', f't5a_preds_{root}.parquet'), columns=['eid', 'trade_date', 'fold', 'pred_model', 'pred_base'])
    ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'), columns=['decision_ts', 'bar_ts', 'trade_date', 'contract', 'close', 'adr20'])
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    m = q.merge(ev, on='eid', how='left', suffixes=('', '_ev'))
    if (m.trade_date != m.trade_date_ev).any():
        sys.exit(f'{root}: eid -> events trade_date mismatch; events file no longer matches the preds (stop)')
    st = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'high', 'low', 'trade_date'])
    st = st[st.trade_date >= pd.Timestamp('2019-10-01')]
    et = st.index.tz_convert('America/New_York')
    st = st.assign(part=part_of(np.asarray(et.hour * 60 + et.minute)))
    st = st[st.part != '']
    return m.drop(columns=['trade_date_ev']), st


def part_ranges(st):
    """Per (trade_date, contract, part): realised range, the part's last bar, and exp_range = mean of the prior 20 sessions' same-part
    range (prior only, >= 10 present: half-day tolerant, cv-134). Shared with row 250 (join_confirmed_move.py), never copied."""
    g = st.groupby(['trade_date', 'contract', 'part'], sort=False)
    last = g.apply(lambda x: x.index.max(), include_groups=False).rename('part_last_bar')
    rng = g.agg(hi=('high', 'max'), lo=('low', 'min'))
    rng['range'] = rng.hi - rng.lo
    r = rng.reset_index().sort_values('trade_date')
    assert not r.duplicated(['trade_date', 'part']).any(), 'two contracts in one (trade_date, part): exp_range would mix them (J194)'
    r['exp_range'] = r.groupby('part')['range'].transform(lambda s: s.shift(1).rolling(20, min_periods=10).mean())
    return r, last


def population(m, st):
    """Per event: part, H / L / R so far, the part's last bar, expected part range; drop reasons. Touches no bar after the event bar."""
    st = st.sort_index()                                    # cummax / cummin below need time order (J194)
    et = pd.DatetimeIndex(m.bar_ts).tz_convert('America/New_York')   # part of the event BAR (closed at decision_ts; 09:29 = Globex)
    m = m.assign(part=part_of(np.asarray(et.hour * 60 + et.minute)))
    reasons = {'outside_parts_16_18': int((m.part == '').sum())}
    m = m[m.part != ''].copy()

    g = st.groupby(['trade_date', 'contract', 'part'], sort=False)
    st = st.assign(H=g.high.cummax(), L=g.low.cummin())
    r, last = part_ranges(st)
    key = ['trade_date', 'contract', 'part']
    m = m.merge(r[key + ['exp_range']], on=key, how='left').merge(last.reset_index(), on=key, how='left')

    so = st[['contract', 'part', 'H', 'L']].rename_axis('bar_ts').reset_index()
    so['bar_ts'] = so.bar_ts.dt.as_unit('ms')
    m['bar_ts'] = pd.DatetimeIndex(m.bar_ts).as_unit('ms')
    m = m.merge(so, on=['bar_ts', 'contract', 'part'], how='left')
    reasons['event_bar_not_in_part'] = int(m.H.isna().sum())
    m = m[m.H.notna()].copy()

    fits = (m.part_last_bar + pd.Timedelta(minutes=1)) >= (pd.DatetimeIndex(m.decision_ts) + WIN)
    reasons['window_does_not_fit_part'] = int((~fits).sum())
    m = m[fits].copy()
    reasons['no_expected_range'] = int(m.exp_range.isna().sum())
    m = m[m.exp_range.notna()].copy()

    m['R'] = m.H - m.L
    m['dH'] = np.maximum(m.H - m.close, TICK)
    m['dL'] = np.maximum(m.close - m.L, TICK)
    return m.reset_index(drop=True), reasons


def labels_fast(m, st):
    """OUTCOME: did any bar starting in [decision_ts, decision_ts + 120 min) of the same part trade above H or below L? Which edge first?"""
    st = st.sort_index()
    grp = {k: v for k, v in st.groupby(['trade_date', 'contract', 'part'], sort=False)}
    brk = np.zeros(len(m), np.int8); up = np.zeros(len(m), np.int8); dn = np.zeros(len(m), np.int8); first = np.zeros(len(m), np.int8)
    for k, rows in m.groupby(['trade_date', 'contract', 'part']).indices.items():
        b = grp[k]
        ts = b.index.as_unit('ms').asi8
        hi, lo = b.high.to_numpy(float), b.low.to_numpy(float)
        dec = pd.DatetimeIndex(m.decision_ts.iloc[rows]).as_unit('ms').asi8
        i0 = np.searchsorted(ts, dec, 'left')
        i1 = np.searchsorted(ts, dec + WIN.value // 1_000_000, 'left')
        H, L = m.H.to_numpy(float)[rows], m.L.to_numpy(float)[rows]
        for j, r in enumerate(rows):
            wh, wl = hi[i0[j]:i1[j]], lo[i0[j]:i1[j]]
            u, d = wh > H[j], wl < L[j]
            up[r], dn[r] = u.any(), d.any()
            brk[r] = up[r] | dn[r]
            if brk[r]:
                fu = np.argmax(u) if u.any() else 10**9
                fd = np.argmax(d) if d.any() else 10**9
                first[r] = 1 if fu < fd else (-1 if fd < fu else 0)
    return brk, up, dn, first


def design(m):
    X = pd.DataFrame({'ldH': np.log(m.dH / m.adr20), 'ldL': np.log(m.dL / m.adr20), 'rth': (m.part == 'RTH').astype(float),
                      'lR': np.log(np.maximum(m.R, TICK) / m.adr20)})
    hr = pd.DatetimeIndex(m.decision_ts).tz_convert('America/New_York').hour
    X = pd.concat([X, pd.get_dummies(pd.Series(hr, name='h'), prefix='h', drop_first=True).astype(float).set_axis(X.index)], axis=1)
    A = list(X.columns)
    X['pred_base'] = m.pred_base.to_numpy(float)
    X['pred_model'] = m.pred_model.to_numpy(float)
    X['lUsed'] = np.log(np.maximum(m.R, TICK) / m.exp_range)
    return X, {'A': A, 'A_base': A + ['pred_base'], 'B': A + ['pred_model'], 'C': A + ['pred_model', 'lUsed']}


def walk_forward(m, X, y, cols):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    p = np.full(len(m), np.nan)
    for Y in TEST_YEARS:
        tr, te = (m.fold < Y).to_numpy(), (m.fold == Y).to_numpy()
        sc = StandardScaler().fit(X.loc[tr, cols])
        lr = LogisticRegression(C=1.0, max_iter=2000).fit(sc.transform(X.loc[tr, cols]), y[tr])
        p[te] = lr.predict_proba(sc.transform(X.loc[te, cols]))[:, 1]
    return p


def block_boot(gain, dates, rng):
    """One-sided p that the mean per-point Brier gain <= 0, resampling 5-trading-day blocks."""
    ud = np.sort(np.unique(dates))
    blk = np.searchsorted(ud, dates) // BLOCK_DAYS
    nb = blk.max() + 1
    s = np.bincount(blk, weights=gain, minlength=nb); n = np.bincount(blk, minlength=nb)
    draws = rng.integers(0, nb, size=(N_BOOT, nb))
    means = s[draws].sum(1) / n[draws].sum(1)
    return float(gain.mean()), float((means <= 0).mean()), [float(np.quantile(means, 0.05)), float(np.quantile(means, 0.95))], float(means.std(ddof=1))


def log_look(tests=3, label='row 249 break-or-inside T1-T3', window='2020-2026 v3 T5A walk-forward OOS points, NQ (primary) + ES (replication)',
             family=FAMILY, script='scripts/stat_model/next_tests/t5a_break_inside.py', prereg=PREREG):
    o = dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=script, prereg=prereg)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def analyse(root, m, st, rng):
    y, up, dn, first = labels_fast(m, st)
    X, sets = design(m)
    m = m.assign(y=y)
    te = m.fold.isin(TEST_YEARS).to_numpy()
    P = {k: walk_forward(m, X, y, c) for k, c in sets.items()}
    br = {k: (P[k][te] - y[te]) ** 2 for k in P}
    d = m.trade_date.to_numpy()[te]
    res = dict(n_test=int(te.sum()), base_break_rate=float(y[te].mean()), brier={k: float(v.mean()) for k, v in br.items()}, tests={})
    for t, (a, b) in {'T1': ('A', 'B'), 'T2': ('A_base', 'B'), 'T3': ('B', 'C')}.items():
        g = br[a] - br[b]
        mean, p, ci, se = block_boot(g, d, rng)
        fy = m.fold.to_numpy()[te]
        halves = [float(g[np.isin(fy, h)].mean()) for h in HALVES]
        per_year = {Y: float(g[fy == Y].mean()) for Y in TEST_YEARS}
        part = m.part.to_numpy()[te]
        res['tests'][t] = dict(compare=f'{b} vs {a}', mean_gain=mean, p=p, ci90=ci, halves=halves, per_year=per_year,
                               rth=float(g[part == 'RTH'].mean()), globex=float(g[part == 'GLOBEX'].mean()),
                               se=se, mde80_holm1=2.68 * se, mde80_05=2.49 * se,   # 80% power: Holm rank-1 (0.10 / 3) and plain one-sided 0.05 (J194)
                               bss=float(1 - br[b].mean() / br[a].mean()), auc_a=auc(y[te], P[a][te]), auc_b=auc(y[te], P[b][te]))
    pb = P['B'][te]
    q = pd.qcut(pb, 10, labels=False, duplicates='drop')
    res['calibration_B'] = [dict(decile=int(k), pred=float(pb[q == k].mean()), actual=float(y[te][q == k].mean()), n=int((q == k).sum())) for k in np.unique(q)]
    mm = m[te]
    b1 = mm.y == 1
    nearer_up = (mm.dH < mm.dL)
    fu = first[te]
    res['direction_descriptive'] = {
        part: dict(breaks=int((b1 & (mm.part == part)).sum()),
                   up_share=float(up[te][(b1 & (mm.part == part)).to_numpy()].mean()),
                   down_share=float(dn[te][(b1 & (mm.part == part)).to_numpy()].mean()),
                   both_share=float((up[te] & dn[te])[(b1 & (mm.part == part)).to_numpy()].mean()),
                   same_bar_both_share=float((fu[(b1 & (mm.part == part)).to_numpy()] == 0).mean()),
                   nearer_edge_first=float(np.mean(np.where(nearer_up[b1 & (mm.part == part)], fu[(b1 & (mm.part == part)).to_numpy()] == 1,
                                                            fu[(b1 & (mm.part == part)).to_numpy()] == -1))))
        for part in ('RTH', 'GLOBEX')}
    return res


def auc(y, p):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p))


FROZEN = os.path.join(SM, 'v3', 'forward', 'break_inside_frozen.json')


def freeze(m, st):
    """Prereg section 10: A and B fit on ALL NQ points through 2026-11-30 (fold 2020 included); coefficients, scaler, column schema."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    y, _, _, _ = labels_fast(m, st)
    X, sets = design(m)
    out = dict(prereg=PREREG, row=249, fit_through=str(m.trade_date.max().date()), n=int(len(m)),
               base_rate={p: float(y[(m.part == p).to_numpy()].mean()) for p in ('RTH', 'GLOBEX')}, hour_levels=sorted(
                   int(c[2:]) for c in X.columns if c.startswith('h_')), models={})
    for k in ('A', 'B'):
        cols = sets[k]
        sc = StandardScaler().fit(X[cols])
        lr = LogisticRegression(C=1.0, max_iter=2000).fit(sc.transform(X[cols]), y)
        out['models'][k] = dict(cols=cols, mean=sc.mean_.tolist(), scale=sc.scale_.tolist(), coef=lr.coef_[0].tolist(),
                                intercept=float(lr.intercept_[0]))
    os.makedirs(os.path.dirname(FROZEN), exist_ok=True)
    tmp = FROZEN + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, FROZEN)
    return out


def holm(ps, alpha=0.10):
    order = sorted(ps, key=ps.get)
    adj, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, ps[k] * (len(ps) - i)))
        adj[k] = run
    return adj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--freeze', action='store_true', help='prereg section 10: refit A and B on all NQ points and save the frozen model (logs a 0-test look)')
    a = ap.parse_args()
    data = {r: load(r) for r in ('NQ', 'ES')}
    pops = {}
    for r, (m, st) in data.items():
        pm, reasons = population(m, st)
        pops[r] = (pm, st)
        tab = pm.groupby(['fold', 'part']).size().unstack(fill_value=0)
        print(f'{r}: preds {len(m)}, kept {len(pm)}, dropped {reasons}')
        print(tab.to_string())
    if a.dry:
        out = {r: dict(kept=int(len(p)), by_fold_part=p.groupby(['fold', 'part']).size().unstack(fill_value=0).to_dict()) for r, (p, _) in pops.items()}
        json.dump(out, open(os.path.join(OUT, 't5a_break_inside_dry.json'), 'w'), indent=1, default=str)
        print('DRY: no outcome read')
        return
    if a.freeze:
        look = log_look(tests=0, label='row 249 freeze refit of A / B on all NQ points (no test)', window='2020-2026 NQ points (already read, look 787)')
        out = freeze(*pops['NQ'])
        print(json.dumps(dict(look=look, n=out['n'], fit_through=out['fit_through'], base_rate=out['base_rate'], hours=out['hour_levels'])))
        return
    look = log_look()
    print('look', look, flush=True)
    rng = np.random.default_rng(SEED)
    res = {'look': look, 'prereg': PREREG}
    for r in ('NQ', 'ES'):
        res[r] = analyse(r, *pops[r], rng)
    ps = {t: res['NQ']['tests'][t]['p'] for t in ('T1', 'T2', 'T3')}
    adj = holm(ps)
    for t in ps:
        T, E = res['NQ']['tests'][t], res['ES']['tests'][t]
        T['p_holm'] = adj[t]
        T['PASS'] = bool(adj[t] < 0.10 and all(h > 0 for h in T['halves']) and E['mean_gain'] > 0)
        T['USEFUL'] = bool(T['PASS'] and T['bss'] >= 0.01)   # prereg 5: a chip needs Brier skill >= 1% over its comparison, not just p
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, 't5a_break_inside.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(res, f, indent=1, default=float)
    os.replace(tmp, os.path.join(OUT, 't5a_break_inside.json'))
    print(json.dumps({t: dict(gain=res['NQ']['tests'][t]['mean_gain'], p_holm=res['NQ']['tests'][t]['p_holm'], PASS=res['NQ']['tests'][t]['PASS'],
                              es=res['ES']['tests'][t]['mean_gain']) for t in ps}, indent=1))


if __name__ == '__main__':
    main()
