"""Register row 460: managed exits for the fight trade (user 2026-12-11 ~16:45: 'way too many trades that are in profit come back around').
Prereg docs/MANAGED_EXITS_PREREG_20261211.md (frozen 16:02 ET before any managed-exit outcome).
Entries fixed (row 457 S LEARN + row 459 gate, WITH the move out of the fight, original stop). Five exits on a minute walk; a random-direction
control on the same entries. Usage: scratch/.venv/bin/python scripts/tape_state/managed_exits.py --selftest | --learn | --gate
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, level_fight_hold as H                    # noqa: E402
import validate as V                                             # noqa: E402
FAMILY = 'managed_exits_fight_20261211'; OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'managed_exits')
FEE, SLIP, TICK, SEED = 1.0, 0.25, 0.25, 460; EXITS = ['E0', 'E1', 'E2', 'E3', 'E4']


def log_look(label, tests, window):
    look = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/tape_state/managed_exits.py',
            'prereg': 'docs/MANAGED_EXITS_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def new_stop(x, stop0, entry, wd, R, best, adr, cur):
    """Stop level for exit x given the best run so far (pts). Never moves against the trade."""
    if x == 'E0' or best < R: return cur
    if x == 'E1': s = entry
    elif x == 'E2': k = int(best // R); s = entry + wd * (k - 1) * R
    elif x == 'E3': s = entry + wd * (best - max(R, 0.4 * best))
    else: s = entry + wd * (best - 0.10 * adr)
    return s if wd * (s - cur) > 0 else cur


def walk_exits(o, h, l, c, sec, e, wd, entry, stop0, R, adr):
    """All five exits in one minute walk from bar e. Stop checked first in each bar (gap -> open), then the best run and the stops update."""
    last = T.cut_sec(sec[e]); n = len(sec); out = {}; stops = {x: stop0 for x in EXITS}; live = set(EXITS); best = 0.0; j = e
    while j < n and sec[j] <= last and live:
        adverse = l[j] if wd > 0 else h[j]; fav = h[j] if wd > 0 else l[j]
        for x in list(live):
            s = stops[x]
            if wd * (adverse - s) <= 0:
                px = o[j] if wd * (o[j] - s) <= 0 else s; out[x] = (wd * (px - entry) - FEE - SLIP, best); live.discard(x)
        best = max(best, wd * (fav - entry))
        for x in live: stops[x] = new_stop(x, stop0, entry, wd, R, best, adr, stops[x])
        j += 1
    cl = c[max(e, min(j, n) - 1)]
    for x in live: out[x] = (wd * (cl - entry) - FEE - SLIP, best)
    return out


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
        real = walk_exits(D['o'], D['h'], D['l'], D['c'], sec, e, wd, float(r.entry), float(r.stop), R, adr)
        ent_r = o0 + rd * TICK; rnd = walk_exits(D['o'], D['h'], D['l'], D['c'], sec, e, rd, ent_r, ent_r - rd * R, R, adr)
        row = {'eid': r.eid, 'td': r.td, 'sess': r.sess, 'R': R}
        for x in EXITS: row[x] = real[x][0]; row[f'r_{x}'] = rnd[x][0]
        row['run'] = real['E0'][1]; rows.append(row)
    return pd.DataFrame(rows)


def paired(d):
    d = np.asarray(d, float)
    return [round(float(d.mean()), 3), *[round(float(v), 3) for v in V.block_ci(d, mean_block=5)], round(float(V.stationary_boot_p(d, mean_block=5)), 4)]


def describe(Z):
    out = {}
    for x in EXITS:
        v = Z[x]; out[x] = {'net': round(float(v.mean()), 2), 'win_share': round(float((v > 0).mean()) * 100, 1), 'avg_win': round(float(v[v > 0].mean()), 1),
                            'avg_loss': round(float(v[v <= 0].mean()), 1), 'ran_1R_then_loss_pct': round(float(((Z.run >= Z.R) & (v < 0)).mean()) * 100, 1),
                            'runs_ge100_kept_ge50_pct': round(float((v[Z.run >= 100] >= 50).mean()) * 100, 1) if (Z.run >= 100).any() else None,
                            'random_net': round(float(Z[f'r_{x}'].mean()), 2)}
        for s in ('RTH', 'GLX'): out[x][s] = round(float(Z[x][Z.sess == s].mean()), 2)
    return out


def learn():
    print('look', log_look('Row 460 managed exits LEARN: E1-E4 vs HOLD on the S entries (X1, Holm 4) + random-direction guard (X2)', 4, 'NQ minutes LEARN 2023-04..2025-06 (S trades)'), flush=True)
    ids = set(pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid']).eid)
    Z = run_period('learn', ids); os.makedirs(OUT, exist_ok=True); Z.to_parquet(os.path.join(OUT, 'learn_exits.parquet'))
    res = {'n': len(Z), 'describe': describe(Z), 'X1': {}, 'X2': {}}
    for x in EXITS[1:]: res['X1'][x] = paired(Z[x] - Z.E0)
    holm = V.holm([res['X1'][x][3] for x in EXITS[1:]]); res['X1_holm'] = dict(zip(EXITS[1:], [round(float(p), 4) for p in holm]))
    for x in EXITS[1:]: res['X2'][x] = paired((Z[x] - Z.E0) - (Z[f'r_{x}'] - Z.r_E0))
    half = Z.td <= sorted(Z.td.unique())[Z.td.nunique() // 2]
    res['halves_minus_E0'] = {x: [round(float((Z[x] - Z.E0)[half].mean()), 3), round(float((Z[x] - Z.E0)[~half].mean()), 3)] for x in EXITS[1:]}
    passing = [x for x in EXITS[1:] if res['X1_holm'][x] < 0.10 and res['X1'][x][0] > 0 and res['X2'][x][0] > 0 and res['X2'][x][3] < 0.10]
    res['passing'] = passing; res['pick'] = 'E2' if 'E2' in passing else (max(passing, key=lambda x: res['X1'][x][0]) if passing else None)
    json.dump(res, open(os.path.join(OUT, 'learn.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def gate():
    res0 = json.load(open(os.path.join(OUT, 'learn.json'))); x = res0['pick']; assert x, 'no LEARN pick: the gate is not spent'
    print('look', log_look(f'Row 460 managed exits GATE: one look, pick {x} vs HOLD and net > 0 on 2025-07..2026-12-10', 1, 'NQ minutes 2025-07..2026-12-10 (row 459 gate trades)'), flush=True)
    Z = run_period('check'); Z.to_parquet(os.path.join(OUT, 'gate_exits.parquet'))
    res = {'pick': x, 'n': len(Z), 'pick_minus_E0': paired(Z[x] - Z.E0), 'pick_net': paired(Z[x]), 'guard': paired((Z[x] - Z.E0) - (Z[f'r_{x}'] - Z.r_E0)), 'describe': describe(Z)}
    json.dump(res, open(os.path.join(OUT, 'gate.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def selftest():
    ok = 0; sec = np.arange(0, 60 * 40, 60) + T.RTH0
    # long from 100, R = 10: runs to 135 (3.5R) then collapses to 80
    path = [100, 105, 112, 120, 128, 135, 130, 122, 115, 108, 99, 90, 80] + [80] * 27; c = np.array(path, float); o = np.r_[100, c[:-1]]
    h = np.maximum(o, c) + 0.5; l = np.minimum(o, c) - 0.5
    r = walk_exits(o, h, l, c, sec, 0, 1, 100.0, 90.0, 10.0, 300.0)
    ok += r['E0'][0] < -10                                   # hold rides it to the stop
    ok += abs(r['E1'][0] - (0 - FEE - SLIP)) < 1.0           # breakeven
    ok += r['E2'][0] > 15                                    # ratchet locked +2R (k = 3 at a 35.5 run) -> exits near 120
    ok += r['E3'][0] > 10 and r['E4'][0] > -5
    # stop never loosens; a gap through the stop fills at the open
    c2 = np.array([100, 101, 102, 70] + [70] * 36, float); o2 = np.r_[100, c2[:-1]]; o2[3] = 70; h2 = np.maximum(o2, c2); l2 = np.minimum(o2, c2)
    r2 = walk_exits(o2, h2, l2, c2, sec, 0, 1, 100.0, 90.0, 10.0, 300.0); ok += abs(r2['E0'][0] - (70 - 100 - FEE - SLIP)) < 1e-9
    # short mirror of the first path
    r3 = walk_exits(200 - o, 200 - l, 200 - h, 200 - c, sec, 0, -1, 100.0, 110.0, 10.0, 300.0); ok += all(abs(r3[x][0] - r[x][0]) < 1e-9 for x in EXITS)
    print(f'selftest {ok}/6'); return ok == 6


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(0 if selftest() else 1)
    if '--learn' in sys.argv: learn()
    if '--gate' in sys.argv: gate()
