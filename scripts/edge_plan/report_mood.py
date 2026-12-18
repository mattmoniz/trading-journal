"""Reading the market's mood before a report: the OVERNIGHT hold into a release (row 601's window), side picked by a reader known before the entry.
Explore note + frozen check rule: docs/REPORT_MOOD_MAP_EXPLORE_20261216.md (written before any outcome). Reuses release_grid / release_windows / release_ism (hr-022).
  selftest   synthetic checks of the readers (causal, previous releases only)
  map        2016..2021-12-31 report dates: 17 reports x 9 markets x 4 readers, shuffle null, ordinary-night control (logs an EXPLORE look first)
  rehearse   the check code on the MAP years for the carried cells: must reproduce the map's numbers (cv-111)
  check      ONE look on 2022-01-01..2025-05-16 for the carried cells (refuses if check_read.json exists)
Run: set -a; . ./.env; set +a; scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/report_mood.py <stage>"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy import stats as SS

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402
import release_ism as RI  # noqa: E402  (adds ISM_M / ISM_S to RG.CLOCK)
import busy_push_map as BP  # noqa: E402  (iv_ctx: VIX9D / VIX context)

ROOT = RG.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'report_mood'); os.makedirs(OUT, exist_ok=True)
REPORTS = RG.REPORTS + ['ISM_M', 'ISM_S']; MARKETS = RG.MARKETS; READERS = ['TREND20', 'RUNIN5', 'LAST1', 'LAST3']
PICK_END = pd.Timestamp('2021-12-31'); SPLIT_PICK = pd.Timestamp('2019-01-01'); CHECK = (pd.Timestamp('2022-01-01'), RG.CUT); SPLIT_CHECK = pd.Timestamp('2024-01-01')
K_SHUF = 200; T_MIN, N_MIN, MAX_CARRY = 2.0, 25, 12
MAP_JSON, CARRY_JSON, REH_JSON, CHECK_JSON = (os.path.join(OUT, f) for f in ('map.json', 'carried.json', 'rehearse_ok.json', 'check_read.json'))


def readers(closes, sess, rep_dates, x_all):
    """Per report date (in sess): reader values. closes = session close series on sess; x_all = OVERNIGHT move (ADR20) per sess date.
    TREND20 / RUNIN5 end at the PRIOR session's close; LAST1 / LAST3 use the previous releases' overnight moves (finite ones only)."""
    c = closes.reindex(sess).to_numpy(); pos = sess.get_indexer(rep_dates); out = {k: np.full(len(rep_dates), np.nan) for k in READERS}
    prev_moves = []
    for j, i in enumerate(pos):
        if i >= 21: out['TREND20'][j] = c[i - 1] / c[i - 21] - 1
        if i >= 6: out['RUNIN5'][j] = c[i - 1] / c[i - 6] - 1
        if len(prev_moves) >= 1: out['LAST1'][j] = prev_moves[-1]
        if len(prev_moves) >= 3: out['LAST3'][j] = float(np.mean(prev_moves[-3:]))
        if i >= 0 and np.isfinite(x_all[i]): prev_moves.append(x_all[i])
    return out


def market_rows(root, cal, d1):
    """All report-date rows for one market: date, report, move pts, x (ADR20), reader values. Plus ordinary-night rows for the TREND20 / RUNIN5 control."""
    df = RG.load_bars(root, ['open', 'high', 'low', 'close'], d1=d1); A = RG.adr20(df); B = RG.Bars(df)
    sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]
    closes = df.groupby('trade_date').close.last(); closes.index = pd.DatetimeIndex(closes.index)
    c_arr = closes.reindex(sess).to_numpy(); listed = RG.listed_by_clock(cal); rows, ords = [], []
    for clock in sorted({RG.CLOCK[r] for r in REPORTS}):
        sig, en, ex, adr = RW.window_values(B, A, sess, clock, sess)['OVERNIGHT']; pts = ex - en; x = pts / adr
        for r in [r for r in REPORTS if RG.CLOCK[r] == clock]:
            rd = pd.DatetimeIndex(sorted(set(cal.date[cal.report == r]) & set(sess))); R = readers(closes, sess, rd, x); ii = sess.get_indexer(rd)
            rows.append(pd.DataFrame(dict(root=root, report=r, date=rd, pts=pts[ii], x=x[ii], adr=adr[ii], **R)))
            wd = pd.Series(rd.dayofweek).value_counts(normalize=True); use = set(wd[wd >= 0.10].index)
            om = (~sess.isin(listed[clock])) & sess.dayofweek.isin(list(use)); oi = np.where(om)[0]; oi = oi[oi >= 21]
            ords.append(pd.DataFrame(dict(root=root, report=r, date=sess[oi], pts=pts[oi], x=x[oi], TREND20=c_arr[oi - 1] / c_arr[oi - 21] - 1, RUNIN5=c_arr[oi - 1] / c_arr[oi - 6] - 1)))
    del df, B
    return pd.concat(rows, ignore_index=True), pd.concat(ords, ignore_index=True)


def cell_stats(g, rd, root, split):
    """g: rows of one cell with a side column s (+1 / -1). Net dollars on row 601's contract."""
    sp = RG.SPECS[root]; g = g[np.isfinite(g.x) & np.isfinite(g[rd])].copy(); g['s'] = np.sign(g[rd]); g = g[g.s != 0]
    if len(g) < 5: return None
    net = g.s * g.pts * sp['usd'] - sp['cost']; xs = g.s * g.x; n = len(g)
    t = float(net.mean() / (net.std(ddof=1) / np.sqrt(n))) if net.std(ddof=1) > 0 else 0.0
    h0, h1 = net[g.date < split], net[g.date >= split]
    timing = float(xs.mean() - g.s.mean() * g.x.mean())
    return dict(n=n, net=round(float(net.mean()), 2), t=round(t, 2), p1=float(SS.t.sf(t, n - 1)), xs=round(float(xs.mean()), 4), timing=round(timing, 4),
                long_share=round(float((g.s > 0).mean()), 2), halves=[round(float(h0.mean()), 2) if len(h0) else None, round(float(h1.mean()), 2) if len(h1) else None],
                winners=round(float((net > 0).mean()), 2), median=round(float(net.median()), 2), cost=sp['cost'], contract=sp['c'])


def log_look(family, window, label, kind='EXPLORE', tests=1):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=family, dataWindow=window, kind=kind, tests=tests, script='scripts/edge_plan/report_mood.py',
                        prereg='docs/REPORT_MOOD_MAP_EXPLORE_20261216.md', claimSlug=family, label=label))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']


def build(d_lo, d_hi):
    cal = RI.calendar(); cal = cal[cal.report.isin(REPORTS)]; R, O = [], []
    for root in MARKETS:
        a, b = market_rows(root, cal, d_hi); R.append(a); O.append(b); print(root, len(a), flush=True)
    R = pd.concat(R, ignore_index=True); O = pd.concat(O, ignore_index=True)
    return R[(R.date >= d_lo) & (R.date <= d_hi)], O[(O.date >= d_lo) & (O.date <= d_hi)]


def selftest():
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name)
    sess = pd.bdate_range('2020-01-01', periods=40); closes = pd.Series(np.arange(100.0, 140.0), index=sess); x_all = np.where(np.arange(40) % 2 == 0, 0.1, -0.3)
    rd = pd.DatetimeIndex([sess[25], sess[30], sess[35], sess[39]]); R = readers(closes, sess, rd, x_all)
    chk('TREND20 ends at the PRIOR close: (124/104 - 1)', abs(R['TREND20'][0] - (124 / 104 - 1)) < 1e-12)
    chk('RUNIN5 ends at the PRIOR close: (124/119 - 1)', abs(R['RUNIN5'][0] - (124 / 119 - 1)) < 1e-12)
    chk('LAST1 on the first release is NaN (no previous release)', np.isnan(R['LAST1'][0]))
    chk('LAST1 = the previous RELEASE move, not the previous session (x at sess[25] = -0.3)', R['LAST1'][1] == x_all[25])
    chk('LAST3 needs three previous releases', np.isnan(R['LAST3'][2]) and abs(R['LAST3'][3] - np.mean(x_all[[25, 30, 35]])) < 1e-12)
    g = pd.DataFrame(dict(date=pd.to_datetime(['2017-01-02', '2020-01-02'] * 5), pts=[10.0, -10.0] * 5, x=[0.1, -0.1] * 5, TREND20=[1.0, -1.0] * 5))
    s = cell_stats(g, 'TREND20', 'NQ', SPLIT_PICK); chk('side x move: always right -> net = 10 x $2 - cost', abs(s['net'] - (20 - RG.SPECS['NQ']['cost'])) < 1e-9)
    chk('timing part = full move when the side always matches (0.1)', abs(s['timing'] - 0.1) < 1e-9)
    print(f'selftest {sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def scan(R, split):
    cells = {}
    for (rep, root), g in R.groupby(['report', 'root']):
        for rd in READERS:
            s = cell_stats(g, rd, root, split)
            if s: cells[f'{rep}/{root}/{rd}'] = s
    return cells


def shuffle_null(R, rng):
    """Per shuffle: count of cells with t >= 2 when each cell's sides are permuted across its own dates (keeps the side mix and the moves)."""
    cnt = np.zeros(K_SHUF); prep = []
    for (rep, root), g in R.groupby(['report', 'root']):
        sp = RG.SPECS[root]
        for rd in READERS:
            h = g[np.isfinite(g.x) & np.isfinite(g[rd])]; s = np.sign(h[rd].to_numpy()); m = s != 0
            if m.sum() >= 5: prep.append((s[m], h.pts.to_numpy()[m] * sp['usd'], sp['cost']))
    for k in range(K_SHUF):
        c = 0
        for s, pu, cost in prep:
            net = rng.permutation(s) * pu - cost; sd = net.std(ddof=1)
            if sd > 0 and net.mean() / (sd / np.sqrt(len(net))) >= 2: c += 1
        cnt[k] = c
    return cnt


def ordinary_control(O, split):
    out = {}
    for (rep, root), g in O.groupby(['report', 'root']):
        for rd in ('TREND20', 'RUNIN5'):
            s = cell_stats(g, rd, root, split)
            if s: out[f'{rep}/{root}/{rd}'] = dict(n=s['n'], net=s['net'], t=s['t'], xs=s['xs'])
    return out


def carry_rule(cells):
    c = [k for k, v in cells.items() if v['t'] >= T_MIN and v['n'] >= N_MIN and all(h is not None and h > 0 for h in v['halves']) and v['timing'] > 0]
    return sorted(c, key=lambda k: -cells[k]['t'])[:MAX_CARRY]


def run_map():
    assert not os.path.exists(MAP_JSON), 'refused: the map has run (scratch/edge_plan/report_mood/map.json)'
    look = log_look('report_mood_map_20261216', '2016-01-01..2021-12-31', 'Report-mood readers (TREND20/RUNIN5/LAST1/LAST3) x 17 reports x 9 markets, OVERNIGHT window, MAP years')
    print('look', look); R, O = build(pd.Timestamp('2016-01-01'), PICK_END); R.to_parquet(os.path.join(OUT, 'map_rows.parquet'))
    cells = scan(R, SPLIT_PICK); null = shuffle_null(R, np.random.default_rng([616, 2016])); ordc = ordinary_control(O, SPLIT_PICK)
    n2 = sum(v['t'] >= 2 for v in cells.values()); carried = carry_rule(cells)
    by_reader = {rd: dict(cells=sum(k.endswith('/' + rd) for k in cells), t_ge_2=sum(v['t'] >= 2 for k, v in cells.items() if k.endswith('/' + rd)),
                          mean_net=round(float(np.mean([v['net'] for k, v in cells.items() if k.endswith('/' + rd)])), 2)) for rd in READERS}
    res = dict(look=look, n_cells=len(cells), t_ge_2=n2, null_median=float(np.median(null)), null_q90=float(np.quantile(null, 0.9)), null_share_ge=float((null >= n2).mean()),
               by_reader=by_reader, carried=carried, cells=cells, ordinary=ordc)
    json.dump(res, open(MAP_JSON, 'w'), indent=1); json.dump(carried, open(CARRY_JSON, 'w'), indent=1)
    print(f"cells {len(cells)}; t >= 2: {n2} vs shuffle median {res['null_median']:.0f}, q90 {res['null_q90']:.0f} (share >= real {res['null_share_ge']:.3f})")
    print('by reader', json.dumps(by_reader))
    top = sorted(cells, key=lambda k: -cells[k]['t'])[:25]
    for k in top:
        v = cells[k]; o = ordc.get(k); print(f"  {k:24s} n {v['n']:3d} net {v['net']:+8.2f} t {v['t']:5.2f} halves {v['halves']} timing {v['timing']:+.4f} long {v['long_share']:.2f}"
                                             + (f"  | ordinary nights n {o['n']} net {o['net']:+.2f} t {o['t']:.2f}" if o else '') + ('  CARRIED' if k in carried else ''))


def check_rows(d_lo, d_hi):
    R, _ = build(d_lo, d_hi); return R


def stats_for(R, carried, split):
    out = {}
    for k in carried:
        rep, root, rd = k.split('/'); g = R[(R.report == rep) & (R.root == root)]; out[k] = cell_stats(g, rd, root, split)
    return out


def rehearse():
    carried = json.load(open(CARRY_JSON)); m = json.load(open(MAP_JSON))['cells']
    if not carried: sys.exit('nothing carried: NOT SHOWN, no check')
    R = check_rows(pd.Timestamp('2016-01-01'), PICK_END); s = stats_for(R, carried, SPLIT_PICK)
    bad = [k for k in carried if s[k]['n'] != m[k]['n'] or abs(s[k]['net'] - m[k]['net']) > 0.01]
    print(json.dumps({k: (s[k]['n'], s[k]['net'], m[k]['n'], m[k]['net']) for k in carried}))
    if bad: sys.exit(f'rehearsal does NOT reproduce the map: {bad}')
    json.dump(dict(ok=True, cells=carried), open(REH_JSON, 'w')); print('rehearsal reproduces the map: OK')


def holm(p):
    o = np.argsort(p); m = len(p); adj = np.empty(m); run = 0.0
    for r, i in enumerate(o): run = max(run, min(1.0, (m - r) * p[i])); adj[i] = run
    return adj


def check():
    assert os.path.exists(REH_JSON), 'refused: run rehearse first (cv-111)'; assert not os.path.exists(CHECK_JSON), 'refused: the check has run'
    carried = json.load(open(CARRY_JSON))
    look = log_look('report_mood_check_20261216', '2022-01-01..2025-05-16', f'Report-mood CHECK, {len(carried)} carried cells, frozen rule docs/REPORT_MOOD_MAP_EXPLORE_20261216.md', tests=len(carried))
    R = check_rows(*CHECK); s = stats_for(R, carried, SPLIT_CHECK); ks = [k for k in carried if s[k]]
    adj = holm(np.array([s[k]['p1'] for k in ks])); ctx = BP.iv_ctx(R.date)
    for k, a in zip(ks, adj):
        v = s[k]; v['p_holm'] = round(float(a), 4); good = v['net'] > 0 and v['timing'] > 0 and all(h is not None and h > 0 for h in v['halves'])
        v['verdict'] = 'CONFIRMED' if good and a <= 0.10 else ('LEAN' if v['net'] > 0 and v['timing'] > 0 and v['p1'] <= 0.10 else 'NOT CONFIRMED')
        rep, root, rd = k.split('/'); g = R[(R.report == rep) & (R.root == root)].copy(); g['hi'] = g.date.map(ctx)
        v['vix9d_over_vix'] = {lab: (cell_stats(g[g.hi == flag], rd, root, SPLIT_CHECK) or {}).get('net') for lab, flag in (('high', True), ('low', False))}
    res = dict(look=look, cells=s); json.dump(res, open(CHECK_JSON, 'w'), indent=1)
    for k in ks:
        v = s[k]; print(f"{k:24s} n {v['n']:3d} net {v['net']:+8.2f} t {v['t']:5.2f} p {v['p1']:.3f} holm {v['p_holm']:.3f} halves {v['halves']} timing {v['timing']:+.4f} {v['verdict']}  vix9d/vix {v['vix9d_over_vix']}")


if __name__ == '__main__':
    {'selftest': selftest, 'map': run_map, 'rehearse': rehearse, 'check': check}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
