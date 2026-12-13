"""Register row 462: fixed take-profit (+50 / +100 named, full curve descriptive) vs HOLD on the row 460 fight entries.
Prereg docs/TAKE_PROFIT_GRID_PREREG_20261211.md (frozen 16:22 EST). User 2026-12-11: 'if 20 points doesn't get it done, then let's do 50 or 100'.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/take_profit_grid.py --selftest | --learn | --gate
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, level_fight_hold as H                    # noqa: E402
import validate as V                                             # noqa: E402
FAMILY = 'take_profit_grid_fight_20261211'; OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'take_profit_grid')
FEE, SLIP, TICK, SEED = 1.0, 0.25, 0.25, 462; COST = FEE + SLIP
PTS = [20, 30, 40, 50, 75, 100, 150, 200]; ADRF = [0.10, 0.15, 0.20, 0.30, 0.40]; NAMED = [50, 100]; RUN_T = [20, 50]


def log_look(label, tests, window):
    look = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/tape_state/take_profit_grid.py',
            'prereg': 'docs/TAKE_PROFIT_GRID_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def walk_targets(O, Hh, L, C, wd, entry, stop0, targets):
    """Shared by rows 462 / 463. Bars O/Hh/L/C run from the first bar the trade is exposed to through the session cut.
    HOLD = the stop (checked first in each bar; a gap through it fills at the open, cv-030) or the last close.
    Each target {name: distance} fills at the distance, on a bar BEFORE the stop bar, when the bar trades 1 tick beyond it.
    Returns (out {'HOLD', 'run', names...}, adv, fav, js) so callers can add runner legs."""
    adv = (L if wd > 0 else Hh); fav = wd * ((Hh if wd > 0 else L) - entry)
    hit = np.nonzero(wd * (adv - stop0) <= 0)[0]
    if len(hit):
        js = int(hit[0]); px = O[js] if wd * (O[js] - stop0) <= 0 else stop0; hold = wd * (px - entry) - COST
    else:
        js = len(C); hold = wd * (C[-1] - entry) - COST
    out = {'HOLD': hold, 'run': float(fav[:js].max()) if js > 0 else 0.0}
    for name, t in targets.items():
        out[name] = (t - COST) if np.any(fav[:js] >= t + TICK) else hold
    return out, adv, fav, js


def walk_tp(o, h, l, c, sec, e, wd, entry, stop0, adr):
    """HOLD, TP(T) for every target, and the lot-B-to-breakeven runner, in one vectorised walk from bar e."""
    last = T.cut_sec(sec[e]); j1 = e
    while j1 < len(sec) and sec[j1] <= last: j1 += 1
    O, Hh, L, C = o[e:j1], h[e:j1], l[e:j1], c[e:j1]
    tg = {**{'P%d' % t: float(t) for t in PTS}, **{'A%02d' % round(f * 100): f * adr for f in ADRF}}
    out, adv, fav, js = walk_targets(O, Hh, L, C, wd, entry, stop0, tg); hold = out['HOLD']
    for t in RUN_T:                                            # lot B: stop to entry from the bar AFTER lot A fills
        ok = np.nonzero(fav[:js] >= t + TICK)[0]
        if not len(ok): out['B%d' % t] = hold; continue
        ja = int(ok[0]); be = np.nonzero(wd * (adv[ja + 1:] - entry) <= 0)[0]
        if len(be):
            k = ja + 1 + int(be[0]); px = O[k] if wd * (O[k] - entry) <= 0 else entry; out['B%d' % t] = wd * (px - entry) - COST
        else:
            out['B%d' % t] = wd * (C[-1] - entry) - COST
    return out


ARMS = ['HOLD'] + ['P%d' % t for t in PTS] + ['A%02d' % round(f * 100) for f in ADRF] + ['B%d' % t for t in RUN_T]


def run_period(tag, learn_ids=None):
    E = H.episodes(tag)
    if learn_ids is not None: E = E[E.eid.isin(learn_ids)]
    days, _ = T.load_days(); rng = np.random.default_rng(SEED); rows = []
    for r in E.sort_values(['td', 't_res']).itertuples():
        D = days.get(r.td); rd = int(rng.choice([-1, 1]))
        if D is None: continue
        sec = D['sec']; e = int(np.searchsorted(sec, (int(r.t_res) + 1) * 60))
        if e >= len(sec) or sec[e] != (int(r.t_res) + 1) * 60: continue
        R, wd, adr = float(r.stop_pts), int(r.win_dir), float(r.adr); o0 = D['o'][e]
        real = walk_tp(D['o'], D['h'], D['l'], D['c'], sec, e, wd, float(r.entry), float(r.stop), adr)
        ent_r = o0 + rd * TICK; rnd = walk_tp(D['o'], D['h'], D['l'], D['c'], sec, e, rd, ent_r, ent_r - rd * R, adr)
        row = {'eid': r.eid, 'td': r.td, 'sess': r.sess, 'R': R, 'adr': adr, 'run': real['run']}
        for x in ARMS: row[x] = real[x]; row['r_' + x] = rnd[x]
        rows.append(row)
    return pd.DataFrame(rows)


def day_boot(td, x, reps=2000, seed=SEED):
    """Per-trade mean with a day-blocked (stationary, mean block 5 days) bootstrap: [mean, lo90, hi90, one-sided p for mean > 0]."""
    df = pd.DataFrame({'td': td, 'x': np.asarray(x, float)}); g = df.groupby('td').x.agg(['sum', 'count']).sort_index()
    S, N = g['sum'].to_numpy(), g['count'].to_numpy(); m = S.sum() / N.sum()
    idx = V._stationary_idx(len(S), 5, reps, np.random.default_rng(seed)); bm = S[idx].sum(1) / N[idx].sum(1)
    p = float(((bm - m) >= m).mean()) if m > 0 else 1.0
    return [round(float(m), 3), round(float(np.quantile(bm, 0.05)), 3), round(float(np.quantile(bm, 0.95)), 3), round(p, 4)]


def describe(Z):
    out = {}
    for x in ARMS:
        v = Z[x]; d = {'net': round(float(v.mean()), 2), 'win_pct': round(float((v > 0).mean()) * 100, 1), 'random_net': round(float(Z['r_' + x].mean()), 2)}
        for s in ('RTH', 'GLX'): d[s] = round(float(v[Z.sess == s].mean()), 2); d['r_' + s] = round(float(Z['r_' + x][Z.sess == s].mean()), 2)
        if x.startswith('P'):
            t = int(x[1:]); reach = Z.run >= t + TICK
            for s in ('RTH', 'GLX'):
                zs = reach[Z.sess == s]; miss = Z.HOLD[(Z.sess == s) & ~reach]
                d['reach_' + s] = round(float(zs.mean()) * 100, 1); d['miss_avg_' + s] = round(float(miss.mean()), 1)
                d['breakeven_reach_' + s] = round(float(-miss.mean() / (t - COST - miss.mean())) * 100, 1)
        out[x] = d
    for t in RUN_T:                                             # two-lot runners, per lot
        for s in ('ALL', 'RTH', 'GLX'):
            z = Z if s == 'ALL' else Z[Z.sess == s]
            out.setdefault('runner_%d' % t, {})[s] = {'A_tp_B_hold': round(float(((z['P%d' % t] + z.HOLD) / 2).mean()), 2),
                                                       'A_tp_B_be': round(float(((z['P%d' % t] + z['B%d' % t]) / 2).mean()), 2)}
    return out


def learn():
    print('look', log_look('Row 462 take-profit LEARN: TP(50), TP(100) vs HOLD by session (Holm 4) + random-direction guard; curve descriptive', 4,
                           'NQ minutes LEARN 2023-04..2025-06 (row 460 S trades)'), flush=True)
    ids = set(pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid']).eid)
    Z = run_period('learn', ids); os.makedirs(OUT, exist_ok=True); Z.to_parquet(os.path.join(OUT, 'learn_tp.parquet'))
    E0 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'managed_exits', 'learn_exits.parquet'), columns=['eid', 'E0']).set_index('eid').E0
    chk = (Z.set_index('eid').HOLD - E0.reindex(Z.eid).to_numpy()).abs().max(); assert chk < 1e-9, f'HOLD does not reproduce row 460 E0 ({chk})'
    res = {'n': len(Z), 'hold_matches_row460_E0': True, 'describe': describe(Z), 'tests': {}}
    half = Z.td <= sorted(Z.td.unique())[Z.td.nunique() // 2]; ps = []
    for s in ('RTH', 'GLX'):
        for t in NAMED:
            z = Z[Z.sess == s]; x = 'P%d' % t; hz = half[Z.sess == s]
            r = {'X1': day_boot(z.td, z[x] - z.HOLD), 'X2': day_boot(z.td, (z[x] - z.HOLD) - (z['r_' + x] - z['r_HOLD'])), 'net': day_boot(z.td, z[x]),
                 'halves_net': [round(float(z[x][hz].mean()), 2), round(float(z[x][~hz].mean()), 2)]}
            res['tests'][f'{s}_{x}'] = r; ps.append(r['X1'][3])
    for k, p in zip(res['tests'], V.holm(ps)): res['tests'][k]['X1_holm'] = round(float(p), 4)
    passing = [k for k, r in res['tests'].items() if r['X1_holm'] < 0.10 and r['X1'][0] > 0 and r['X2'][0] > 0 and r['X2'][3] < 0.10
               and r['net'][0] > 0 and r['net'][1] > -0.5 and min(r['halves_net']) > 0]
    res['passing'] = passing; res['pick'] = max(passing, key=lambda k: res['tests'][k]['net'][0]) if passing else None
    json.dump(res, open(os.path.join(OUT, 'learn.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def gate():
    res0 = json.load(open(os.path.join(OUT, 'learn.json'))); k = res0['pick']; assert k, 'no LEARN pick: the gate is not spent'
    s, x = k.split('_')
    print('look', log_look(f'Row 462 take-profit GATE: one look, {k} net > 0 and > HOLD on 2025-07..2026-12-10', 1, 'NQ minutes 2025-07..2026-12-10 (row 459 gate trades)'), flush=True)
    Z = run_period('check'); Z.to_parquet(os.path.join(OUT, 'gate_tp.parquet')); z = Z[Z.sess == s]
    res = {'pick': k, 'n': len(z), 'net': day_boot(z.td, z[x]), 'minus_hold': day_boot(z.td, z[x] - z.HOLD), 'describe': describe(Z)}
    json.dump(res, open(os.path.join(OUT, 'gate.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def selftest():
    ok = 0; sec = np.arange(0, 60 * 40, 60) + T.RTH0
    path = [100, 110, 125, 140, 160, 175, 150, 120, 95, 80] + [80] * 30; c = np.array(path, float); o = np.r_[100, c[:-1]]
    h = np.maximum(o, c) + 0.5; l = np.minimum(o, c) - 0.5
    r = walk_tp(o, h, l, c, sec, 0, 1, 100.0, 85.0, 300.0)
    ok += abs(r['HOLD'] - (85 - 100 - COST)) < 1e-9            # rides to the stop
    ok += abs(r['P50'] - (50 - COST)) < 1e-9                    # +50 banked (bar to 160.5)
    ok += abs(r['P100'] - r['HOLD']) < 1e-9                     # +100 never reached (best 75.5)
    ok += abs(r['B20'] - (0 - COST)) < 1e-9                     # lot B back to entry
    ok += abs(r['A10'] - (30 - COST)) < 1e-9                    # 0.10 x 300 = 30
    # stop and target in the same bar: the stop wins
    c2 = np.array([100, 101, 101] + [101] * 37, float); o2 = np.r_[100, c2[:-1]]; h2 = np.maximum(o2, c2); l2 = np.minimum(o2, c2); h2[1] = 160; l2[1] = 80
    r2 = walk_tp(o2, h2, l2, c2, sec, 0, 1, 100.0, 85.0, 300.0); ok += abs(r2['P50'] - (85 - 100 - COST)) < 1e-9
    # short mirror
    r3 = walk_tp(200 - o, 200 - l, 200 - h, 200 - c, sec, 0, -1, 100.0, 115.0, 300.0); ok += abs(r3['P50'] - (50 - COST)) < 1e-9 and abs(r3['HOLD'] - r['HOLD']) < 1e-9
    print(f'selftest {ok}/7'); assert ok == 7


if __name__ == '__main__':
    a = sys.argv[1] if len(sys.argv) > 1 else '--selftest'
    {'--selftest': selftest, '--learn': learn, '--gate': gate}[a]()
