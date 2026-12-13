"""Step 1 of the probabilistic tussle plan (user 2026-12-11): THE OPEN-LOCATION DAY LEAN.
User: days that open near the overnight high or yesterday's high (or the overnight low / yesterday's low) and go straight for it
tend to go that way all day. Prereg docs/OPEN_LOCATION_LEAN_PREREG_20261211.md (frozen before any outcome is read).
Signal at 09:45:00 ET from the 09:30-09:44 bars only (bars stamped at their start, cv-118); trade at the 09:45 bar open, +-B ADR20 first
passage, out by the 15:58 bar (tug_of_war.walk, the real walker, with its hold limit lifted). Baseline in the same pass (hr-041): every
other day whose first 15 minutes moved PUSH ADR20 one way, traded the same way.
Usage: scratch/.venv/bin/python scripts/tape_state/open_location_lean.py --selftest | --count | --run
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T                                           # noqa: E402
import validate as V                                             # noqa: E402
FAMILY = 'open_location_lean_20261211'
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'open_lean'); TICK, FEE = 0.25, 1.0
NEAR, PUSH, B = 0.10, 0.03, 0.25                                 # frozen primary (prereg section 3; NEAR 0.05 gave 54 LEARN days, too few)
LEARN_END = '2025-06-30'; RTH0 = T.RTH0
T.HOLD_MIN = 10_000                                              # lift the 90-min limit: T.walk then stops at its own 15:58 RTH cut


def log_look(label, tests):
    look = {'family': FAMILY, 'dataWindow': 'NQ minute bars 2023-03..2026-12-10 (LEARN ..2025-06, CHECK 2025-07..)', 'kind': 'EXPLORE', 'tests': tests,
            'label': label, 'script': 'scripts/tape_state/open_location_lean.py', 'prereg': 'docs/OPEN_LOCATION_LEAN_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def signal(D, near=NEAR, push=PUSH):
    """Uses bars 09:30..09:44 only. Returns (side, kind, i_entry, info): side +1 / -1 for a lean, 0 for none; kind 'LEAN' (at an extreme
    and went for it), 'BASE' (first 15 min moved push ADR one way, not a LEAN) or None. i_entry = the 09:45 bar."""
    sec, adr = D['sec'], D['adr']
    if not np.isfinite(adr) or len(D['lv_prior']) < 2 or len(D['lv_rth']) < 3: return 0, None, None, {}
    i0 = np.flatnonzero(sec == RTH0); ie = np.flatnonzero(sec == RTH0 + 900)
    if not len(i0) or not len(ie): return 0, None, None, {}
    i0, ie = int(i0[0]), int(ie[0])
    if ie - i0 != 15: return 0, None, None, {}                    # a gap inside the first 15 minutes: skip the day
    o = D['o'][i0]; h, l = D['h'][i0:ie], D['l'][i0:ie]; c15 = D['c'][ie - 1]
    pdh, pdl = D['lv_prior'][0], D['lv_prior'][1]; onh, onl = D['lv_rth'][0], D['lv_rth'][1]
    out = {'o': o, 'c15': c15, 'adr': adr}
    for side, levels in ((1, (onh, pdh)), (-1, (onl, pdl))):
        if side * (c15 - o) < push * adr: continue
        for L in levels:
            if abs(o - L) > near * adr: continue
            hit = np.flatnonzero(side * ((h if side > 0 else l) - L) >= TICK)
            away = np.flatnonzero(side * (o - (l if side > 0 else h)) >= near * adr)
            if len(hit) and (not len(away) or hit[0] < away[0]):
                return side, 'LEAN', ie, out
    if abs(c15 - o) >= push * adr: return int(np.sign(c15 - o)), 'BASE', ie, out
    return 0, None, ie, out


def trade(D, side, ie, b=B):
    adr = D['adr']; entry = D['o'][ie] + side * TICK
    stop, tgt = entry - side * b * adr, entry + side * b * adr
    px, kind = T.walk(D, ie, side, entry, stop, tgt)
    net = side * (px - entry) - FEE - (TICK if kind != 'TGT' else 0.0)
    return {'net_pts': net, 'net_adr': net / adr, 'exit': kind}


def frame(days, dl, near=NEAR, push=PUSH, b=B, outcomes=True):
    rows = []
    for d in dl:
        D = days[d]; side, kind, ie, info = signal(D, near, push)
        if kind is None: continue
        r = {'td': d, 'side': side, 'kind': kind, 'adr': D['adr'], 'period': 'LEARN' if d <= LEARN_END else 'CHECK'}
        if outcomes: t = trade(D, side, ie, b); assert 'kind' not in t; r.update(t)
        rows.append(r)
    return pd.DataFrame(rows)


def boot(x):
    x = np.asarray(x, float)
    return [round(float(x.mean()), 4), *[round(float(v), 4) for v in V.block_ci(x, mean_block=5)], round(float(V.stationary_boot_p(x, mean_block=5)), 4)]


def diff(a, b, reps=4000, seed=7):
    """mean(a) - mean(b), each side resampled by its own 5-day stationary bootstrap; one-sided p for > 0 (centred, as stationary_boot_p)."""
    a, b = np.asarray(a, float), np.asarray(b, float); rng = np.random.default_rng(seed); d0 = a.mean() - b.mean()
    ds = a[V._stationary_idx(len(a), 5, reps, rng)].mean(axis=1) - b[V._stationary_idx(len(b), 5, reps, rng)].mean(axis=1)
    p = (1 + np.sum(ds - d0 >= d0)) / (reps + 1)
    return [round(float(d0), 4), round(float(np.quantile(ds, .05)), 4), round(float(np.quantile(ds, .95)), 4), round(float(p), 4)]


def selftest():
    ok = 0
    def mk(o, path, adr=300.0, pd_=(None, None), on=(None, None)):
        sec = np.arange(RTH0 - 600, RTH0 + 3600, 60); n = len(sec); c = np.full(n, o, float)
        k0 = int(np.flatnonzero(sec == RTH0)[0])
        for k, v in enumerate(path): c[k0 + k] = v
        c[k0 + len(path):] = path[-1]
        op = np.r_[c[0], c[:-1]]; op[k0] = o
        return {'sec': sec, 'o': op, 'h': np.maximum(op, c) + .25, 'l': np.minimum(op, c) - .25, 'c': c, 'adr': adr,
                'lv_prior': [pd_[0] or o + 200, pd_[1] or o - 200, o], 'lv_rth': [on[0] or o + 200, on[1] or o - 200, o]}
    # 1. opens 5 below the overnight high, runs through it at once, closes 15 min +20: LEAN up
    D = mk(1000, list(np.linspace(1001, 1020, 15)), on=(1005, None)); s = signal(D); ok += s[0] == 1 and s[1] == 'LEAN'
    # 2. same push but the open is far from every extreme: BASE up
    D = mk(1000, list(np.linspace(1001, 1020, 15))); s = signal(D); ok += s[0] == 1 and s[1] == 'BASE'
    # 3. near yesterday's low, drops through it: LEAN down
    D = mk(1000, list(np.linspace(999, 980, 15)), pd_=(None, 996)); s = signal(D); ok += s[0] == -1 and s[1] == 'LEAN'
    # 4. near the high but first falls 35 (> NEAR*ADR = 30) before reaching it, then closes +10: not a LEAN (went away first)
    D = mk(1000, [995, 980, 965, 990, 1000, 1006, 1008, 1009, 1010, 1010, 1010, 1010, 1010, 1010, 1010], on=(1005, None)); s = signal(D)
    ok += s[1] == 'BASE'
    # 5. causality: changing a bar at/after 09:45 never changes the signal
    D = mk(1000, list(np.linspace(1001, 1020, 15)), on=(1005, None)); D2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in D.items()}
    j = int(np.flatnonzero(D2['sec'] == RTH0 + 900)[0]); D2['h'][j:] += 500; D2['l'][j:] -= 500; ok += signal(D2)[:3] == signal(D)[:3]
    # 6. trade: long, flat path after entry: TIME exit, net = -(fee + slip)
    r = trade(D, 1, j); ok += r['exit'] == 'TIME' and abs(r['net_pts'] - (-(FEE + TICK) + (D['c'][-1] - D['o'][j] - TICK))) < 1e-9
    print(f'selftest {ok}/6'); return ok == 6


def main():
    if '--selftest' in sys.argv: sys.exit(0 if selftest() else 1)
    days, dl = T.load_days(); os.makedirs(OUT, exist_ok=True)
    if '--count' in sys.argv:                                     # outcome-blind: counts only
        X = frame(days, dl, outcomes=False)
        print(X.groupby(['period', 'kind', 'side']).size().to_string()); print('days', len(dl), dl[0], dl[-1])
        for nr in (0.03, 0.10):
            Y = frame(days, dl, near=nr, outcomes=False); print('near', nr, Y[Y.period == 'LEARN'].kind.value_counts().to_dict())
        return
    if '--run' in sys.argv or '--stats' in sys.argv:          # --stats: finish the SAME look from its saved trades (look 1270 crashed in reporting)
        if '--run' in sys.argv:
            print('look', log_look('Open-location day lean (user 12-11): LEAN trade vs 0, LEAN vs first-15-min BASE, LEARN 2023-03..2025-06; CHECK described', 2))
            X = frame(days, dl); X.to_parquet(os.path.join(OUT, 'lean_trades.parquet'))
        else: X = pd.read_parquet(os.path.join(OUT, 'lean_trades.parquet'))
        Lr = X[(X.period == 'LEARN')]; a, b = Lr[Lr.kind == 'LEAN'].sort_values('td'), Lr[Lr.kind == 'BASE'].sort_values('td')
        res = {'n_lean': len(a), 'n_base': len(b), 'H1': boot(a.net_adr), 'H2': diff(a.net_adr, b.net_adr), 'base': boot(b.net_adr)}
        res['holm'] = [round(float(p), 4) for p in V.holm([res['H1'][3], res['H2'][3]])]
        res['lean_pts'] = round(float(a.net_pts.mean()), 2); res['base_pts'] = round(float(b.net_pts.mean()), 2)
        res['lean_tgt_share'] = round(float((a.exit == 'TGT').mean()), 3); res['lean_stop_share'] = round(float((a.exit == 'STOP').mean()), 3)
        res['base_tgt_share'] = round(float((b.exit == 'TGT').mean()), 3)
        res['lean_by_side'] = {int(s): [len(g), round(float(g.net_adr.mean()), 4)] for s, g in a.groupby('side')}
        res['lean_by_half'] = [round(float(a.net_adr.iloc[:len(a) // 2].mean()), 4), round(float(a.net_adr.iloc[len(a) // 2:].mean()), 4)]
        res['lean_by_year'] = {y: [len(g), round(float(g.net_adr.mean()), 4)] for y, g in a.groupby(a.td.str[:4])}
        C = X[X.period == 'CHECK']; c1, c2 = C[C.kind == 'LEAN'], C[C.kind == 'BASE']
        res['CHECK_described'] = {'n_lean': len(c1), 'lean': boot(c1.net_adr) if len(c1) > 5 else None, 'n_base': len(c2), 'base': boot(c2.net_adr) if len(c2) > 5 else None}
        sens = {}
        for nr in (0.05, 0.15):
            for bb in (0.15, 0.40):
                Y = frame(days, dl, near=nr, b=bb); Y = Y[(Y.period == 'LEARN') & (Y.kind == 'LEAN')]; sens[f'near{nr}_b{bb}'] = [len(Y), round(float(Y.net_adr.mean()), 4)]
        res['sensitivity_described'] = sens
        json.dump(res, open(os.path.join(OUT, 'lean_result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
