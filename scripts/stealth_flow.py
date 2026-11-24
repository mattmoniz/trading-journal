"""Stealth flow continuation (prereg docs/STEALTH_FLOW_CONTINUATION_PREREG_20261124.md; Hydrogen High J63 B3).
Stages: test | phase0 (outcome-blind counts, gate) | phase1 (LOOK_ID=<id>). Run with scratch/.venv/bin/python.
Reuses crowded_level_breakout's loader, exit simulator, ATR and bootstrap (one copy, hr-022)."""
import os, sys, json, math, collections
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import crowded_level_breakout as CL
from delta_absorption_p0 import is_inside_nq_roll_week
OUT = os.path.join(CL.ROOT, 'scratch', 'stealth_flow_20261124'); os.makedirs(OUT, exist_ok=True)
NM = 1380; PRIOR, MINS = 20, 10
DEC = {'RTH': (59400 - 60, 75300 - 60), 'GBX': (5400 - 60, 52500 - 60)}   # closes 10:30..14:55 / 19:30..08:25 -> bar starts
FLAT = {'RTH': CL.RTH_FLAT, 'GBX': 55500}                                    # last bar starts before 15:55 / 09:25
TRK_LO = {'RTH': CL.RTH0, 'GBX': 0}; TRK_HI = {'RTH': CL.RTH_END, 'GBX': CL.RTH0}
P_D, P_M_LO, P_M_HI, COOL = 0.80, 0.33, 0.67, 60
HOLD = 60


def window_feats(sec, o, h, l, c, v, bu, se, lo, hi):
    """Per bar: D60, M60, RV60 over bars starting in (sec_i - 3600, sec_i] within [lo, hi). NaN outside the track or with < 30 bars in the window."""
    n = len(sec); pc = np.r_[c[0], c[:-1]]; tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    cs = lambda x: np.r_[0.0, np.cumsum(x, dtype=float)]
    cd, cv, ct = cs(bu - se), cs(v), cs(tr); D = np.full(n, np.nan); M = np.full(n, np.nan); R = np.full(n, np.nan)
    for i in range(n):
        if not (lo <= sec[i] < hi): continue
        j0 = int(np.searchsorted(sec, max(sec[i] - 3600 + 60, lo)))
        k = i - j0 + 1
        if k < 30: continue
        vv = cv[i + 1] - cv[j0]
        if vv <= 0: continue
        D[i] = (cd[i + 1] - cd[j0]) / vv; R[i] = vv; mt = (ct[i + 1] - ct[j0]) / k
        M[i] = abs(c[i] - o[j0]) / mt if mt > 0 else np.nan
    return D, M, R


def to_grid(sec, x):
    g = np.full(NM, np.nan); g[(sec // 60).astype(int)] = x; return g


def pct(val, hist, m):
    """share of prior values within +-15 minutes of minute m (prior sessions grids) that are <= val"""
    if len(hist) < MINS: return None
    a, b = max(0, m - 15), min(NM, m + 16); pool = np.concatenate([g[a:b] for g in hist[-PRIOR:]]); pool = pool[~np.isnan(pool)]
    if len(pool) < 100: return None
    return float(np.mean(pool <= val))


def run(with_outcome, p_d=P_D, p_m=P_M_LO, cool=COOL):
    S = CL.load(); dates = list(S); early = set(json.load(open(os.path.join(CL.ROOT, 'scratch', 'early_close_dates_20261108.json'))))
    hist = {t: {'D': [], 'M': [], 'R': []} for t in DEC}; ev = []; nsess = 0
    for k, d in enumerate(dates):
        g = S[d]; sec = g.sec.values.astype(int); o, h, l, c = (g[x].values.astype(float) for x in ('o', 'h', 'l', 'c'))
        v, bu, se = (g[x].values.astype(float) for x in ('v', 'buy', 'sell')); atr = CL.atr15(h, l, c); n = len(sec)
        usable = d not in early and not is_inside_nq_roll_week(d)
        for tr in ('GBX', 'RTH'):
            if tr == 'GBX' and bool(g.evening_missing.iloc[0]): continue
            D, M, R = window_feats(sec, o, h, l, c, v, bu, se, TRK_LO[tr], TRK_HI[tr])
            if usable and len(hist[tr]['D']) >= MINS:
                busy = {'STEALTH': -1, 'C_ACTIVE': -1}; last = {'STEALTH': -10 ** 9, 'C_ACTIVE': -10 ** 9}
                for i in range(n):
                    if not (DEC[tr][0] <= sec[i] <= DEC[tr][1]) or np.isnan(D[i]) or np.isnan(M[i]) or i + 1 >= n: continue
                    m = sec[i] // 60; pd_ = pct(abs(D[i]), [np.abs(x) for x in hist[tr]['D']], m)
                    if pd_ is None or pd_ < p_d: continue
                    pm = pct(M[i], hist[tr]['M'], m)
                    if pm is None: continue
                    arm = 'STEALTH' if pm <= p_m else ('C_ACTIVE' if pm >= P_M_HI else None)
                    if arm is None or i < busy[arm] or sec[i] - last[arm] < cool * 60: continue
                    inside = np.where((sec < FLAT[tr]) & (sec <= sec[i] + HOLD * 60))[0]; lastb = int(inside.max()) if len(inside) else -1
                    if lastb <= i: continue
                    s = 1 if D[i] > 0 else -1; pr = pct(R[i], hist[tr]['R'], m)
                    e = dict(date=d, track=tr, arm=arm, i=int(i), sec=int(sec[i]), s=s, D60=float(D[i]), pD=pd_, pM=pm, pRV=pr)
                    if with_outcome:
                        sd = 1.5 * atr[i]; e['real'] = CL.sim(o, h, l, c, i + 1, lastb, s, sd, 2 * sd); e['flip'] = CL.sim(o, h, l, c, i + 1, lastb, -s, sd, 2 * sd)
                        for mm in (15, 30, 60):
                            j = int(np.where(sec <= sec[i] + mm * 60)[0].max()); j = min(j, lastb); e[f'mk{mm}'] = float(s * (c[j] - o[i + 1]) * 2 - 2.0)
                    busy[arm] = lastb; last[arm] = sec[i]; ev.append(e)
            for key, arr in (('D', D), ('M', M), ('R', R)):
                hist[tr][key].append(to_grid(sec, arr)); hist[tr][key] = hist[tr][key][-PRIOR:]
        nsess += 1
        if nsess % 100 == 0: print(f'  {nsess} sessions, {len(ev)} events', flush=True)
    return ev


def counts(ev):
    out = {}
    for tr in ('RTH', 'GBX'):
        E = [e for e in ev if e['track'] == tr]
        out[tr] = {a: {'n': sum(e['arm'] == a for e in E), 'days': len({e['date'] for e in E if e['arm'] == a}),
                       'halfA': sum(e['arm'] == a and e['date'] <= CL.HALF_A_END for e in E), 'halfB': sum(e['arm'] == a and e['date'] >= CL.HALF_B_START for e in E)} for a in ('STEALTH', 'C_ACTIVE')}
    return out


def phase0():
    ev = run(False); res = {'primary': counts(ev), 'params': [P_D, P_M_LO, COOL]}
    if res['primary']['RTH']['STEALTH']['n'] < 140:
        ev2 = run(False, 0.75, 0.40, 30); res['fallback'] = counts(ev2); res['params'] = [0.75, 0.40, 30]
        res['GATE'] = res['fallback']['RTH']['STEALTH']['n'] >= 140
    else:
        res['GATE'] = True
    json.dump(res, open(os.path.join(OUT, 'phase0.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def phase1():
    assert os.environ.get('LOOK_ID'), 'log the look first (hr-023)'
    p0 = json.load(open(os.path.join(OUT, 'phase0.json'))); assert p0['GATE'], 'Phase 0 gate not met (prereg)'
    pd_, pm, cool = p0['params']; ev = run(True, pd_, pm, cool); rng = np.random.default_rng(CL.SEED); res = {'look_id': int(os.environ['LOOK_ID']), 'params': p0['params']}
    for e in ev: e['S1'] = (e['real'] - e['flip']) / 2.0
    tests = []
    for tr, (n1, n2) in (('RTH', ('T1_RTH', 'T2_RTH')), ('GBX', ('T3_GBX', 'T4_GBX'))):
        E = [e for e in ev if e['track'] == tr]; st = lambda e: e['arm'] == 'STEALTH'; ca = lambda e: e['arm'] == 'C_ACTIVE'
        out = {}
        for a, f in (('STEALTH', st), ('C_ACTIVE', ca)):
            X = [e for e in E if f(e)]
            if not X: continue
            r = np.array([e['real'] for e in X]); byd = collections.defaultdict(float)
            for e in X: byd[e['date']] += e['real']
            top5 = sum(sorted(byd.values(), reverse=True)[:5])
            out[a] = {'n': len(X), 'real': round(float(r.mean()), 2), 'median': round(float(np.median(r)), 2), 'flip': round(CL.mean_of(X, 'flip'), 2), 'S1': round(CL.mean_of(X, 'S1'), 2),
                      'wr': round(float((r > 0).mean()), 3), 'mk15': round(CL.mean_of(X, 'mk15'), 2), 'mk30': round(CL.mean_of(X, 'mk30'), 2), 'mk60': round(CL.mean_of(X, 'mk60'), 2),
                      'real_wo_top5_days': round((r.sum() - top5) / max(1, len(X) - sum(1 for e in X if byd[e['date']] in sorted(byd.values(), reverse=True)[:5])), 2),
                      'by_year': {y: round(CL.mean_of(X, 'real', lambda e, y=y: e['date'][:4] == y), 2) for y in ('2023', '2024', '2025')}}
        X = [e for e in E if st(e) and e['pRV'] is not None]
        out['STEALTH_by_bar_rate_descriptive'] = {lab: {'n': len(Y), 'real': round(CL.mean_of(Y, 'real'), 2) if Y else None, 'S1': round(CL.mean_of(Y, 'S1'), 2) if Y else None}
                                                  for lab, Y in (('FAST', [e for e in X if e['pRV'] >= 0.67]), ('NORMAL_SLOW', [e for e in X if e['pRV'] < 0.67]))}
        f1 = lambda S: CL.mean_of(S, 'S1', st); f2 = lambda S: CL.mean_of(S, 'S1', st) - CL.mean_of(S, 'S1', ca)
        for name, fn in ((n1, f1), (n2, f2)):
            est = fn(E); bt = CL.boot(E, fn, rng); p = float(2 * min(np.mean(bt <= 0), np.mean(bt >= 0)))
            out[name] = {'est': round(est, 2), 'mde80': round(3.083 * float(bt.std()), 2), 'ci95': [round(float(np.percentile(bt, 2.5)), 2), round(float(np.percentile(bt, 97.5)), 2)], 'p': round(p, 4),
                         'halfA': round(fn([e for e in E if e['date'] <= CL.HALF_A_END]), 2), 'halfB': round(fn([e for e in E if e['date'] >= CL.HALF_B_START]), 2)}
            tests.append((tr, name, p))
        res[tr] = out
    tests.sort(key=lambda x: x[2]); m = len(tests); prev = 0.0
    for k, (tr, name, p) in enumerate(tests):
        adj = min(1.0, max(prev, (m - k) * p)); prev = adj; x = res[tr][name]; x['holm_p'] = round(adj, 4)
        same = (x['halfA'] > 0) == (x['halfB'] > 0) == (x['est'] > 0); pos = res[tr].get('STEALTH', {}).get('real', -1) > 0
        x['PASS'] = bool(adj < 0.10 and same and (pos if x['est'] > 0 else True))
    json.dump(ev, open(os.path.join(OUT, 'phase1_events.json'), 'w')); json.dump(res, open(os.path.join(OUT, 'phase1.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def unit_tests():
    sec = np.arange(0, 7200, 60); n = len(sec); o = np.full(n, 100.0); h = o + 1; l = o - 1; c = o.copy(); c[-1] = 104.0
    v = np.full(n, 10.0); bu = np.full(n, 8.0); se = np.full(n, 2.0)
    D, M, R = window_feats(sec, o, h, l, c, v, bu, se, 0, 10 ** 6)
    assert np.isnan(D[28]) and abs(D[-1] - 0.6) < 1e-12 and abs(R[-1] - 600.0) < 1e-9
    i = n - 1; j0 = i - 59; tr = np.maximum.reduce([h - l, np.abs(h - np.r_[c[0], c[:-1]]), np.abs(l - np.r_[c[0], c[:-1]])]); assert abs(M[-1] - abs(c[i] - o[j0]) / tr[j0:i + 1].mean()) < 1e-12
    gr = [to_grid(np.array([600, 660, 720]), np.array([1.0, 2.0, 3.0]))] * 12
    assert pct(2.0, gr, 11) is None   # only 36 pooled values (< 100)
    gr2 = [to_grid(np.arange(0, 1800, 60), np.arange(30, dtype=float))] * 12; p = pct(10.0, gr2, 15); assert abs(p - 11 / 30) < 1e-12
    print('UNIT TESTS: ALL PASS')


if __name__ == '__main__':
    {'test': unit_tests, 'phase0': phase0, 'phase1': phase1}[sys.argv[1]]()
