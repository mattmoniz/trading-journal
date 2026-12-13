"""Register row 457: the level fight model. STAGE 1 = the episode finder (levels -> zones -> approach / touch numbering -> who wins -> how far).
Design docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md (amendments A, B). Reuses row 456's causal level builders (box_break_location.day_pass / day_levels /
named_levels, hr-022) and tug_of_war's session clock. Minute bars are stamped at their START (cv-118): a touch seen in minute t is known at (t + 1) * 60.
Usage: scratch/.venv/bin/python scripts/tape_state/level_fight.py --phase selftest   (real-data phases come after the J292 design critique)"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tug_of_war as T, box_break_location as L

FAMILY = 'level_fight_model_20261211'; NS, RS = L.NS, L.RS; TICK = 0.25
D_INIT, R_RES, R_FLOOR_TICKS, HOLD, TOL_TICKS, TOL_ADR, SPAN_ADR, MIN_TO_CUT = 0.10, 0.06, 12, 90, 4, 0.015, 0.05, 30     # amendment C (J292)
GLX_LEVELS = ['PD_H', 'PD_L', 'PD_C', 'PD_VAH', 'PD_VAL', 'PD_POC', 'PW_H', 'PW_L', 'PW_VAH', 'PW_VAL', 'PW_POC', 'PM_H', 'PM_L', 'W_OPEN']
RTH_LEVELS = GLX_LEVELS + ['ON_H', 'ON_L', 'RTH_OPEN', 'IB_H', 'IB_L']


def tol_of(adr): return max(TOL_TICKS * TICK, TOL_ADR * adr)


def zones_of(levels, adr):
    """levels {name: price} -> [(lo, hi, names)]: sorted prices chain into one zone while the gap to the previous price is <= 2 x tol and the zone span
    stays <= SPAN_ADR x adr (amendment C)."""
    tol = tol_of(adr); it = sorted((p, n) for n, p in levels.items() if np.isfinite(p)); out = []
    for p, n in it:
        if out and p - out[-1][1] <= 2 * tol and p - out[-1][0] <= SPAN_ADR * adr: out[-1][1] = p; out[-1][2].append(n)
        else: out.append([p, p, [n]])
    return [(lo, hi, ns) for lo, hi, ns in out]


def session_levels(b, Ls, t):
    """The session's level list known at slot t (IB only once complete: named_levels adds it only for ws >= 10:30)."""
    sess = T.sess_of(t * 60); X = L.named_levels(b, Ls, t, sess); keep = RTH_LEVELS if sess == 'RTH' else GLX_LEVELS
    return sess, {k: v for k, v in X.items() if k in keep}


def find_episodes(o, h, l, c, zone_at, adr):
    """Pure walk over minute arrays (amendment C). zone_at(t) -> (sess, [(lo, hi, names)]) known at slot t.
    A zone is ARMED once a prior close was >= D_INIT x adr away (start / after an unresolved episode) or >= R away (after a resolved one).
    TOUCH: an armed zone whose [lo - tol, hi + tol] the bar's range reaches, while no other episode is open (ONE active episode at a time).
    Approach side = previous close vs the zone. RESOLUTION on closes from the touch minute on: BREAK = a close R beyond the far edge, REJECT = a close R back
    beyond the near edge; else NONE after HOLD minutes / the session cut. duration = resolution minute - touch minute (0 is flagged).
    HOW FAR = MFE_to_stop: entry open[j+1] + 1 tick with the winner, stop tol past the zone on the loser's side, MFE until the stop trades (stop first on a
    shared bar) or HOLD minutes / the cut; void when the entry is already past the stop. Touch number per zone (names key) per trade date."""
    R = max(R_FLOOR_TICKS * TICK, R_RES * adr); tol = tol_of(adr); need = {}; nth = {}; last_out = {}; eps = []; open_until = -1
    for t in range(1, NS):
        if not (np.isfinite(h[t]) and np.isfinite(l[t])): continue
        sess, Z = zone_at(t); ref = c[t - 1]
        for lo, hi, names in Z:
            key = tuple(sorted(names)); d = max(lo - ref, ref - hi, 0.0) if np.isfinite(ref) else 0.0
            if d >= need.get(key, D_INIT * adr): need[key] = 0.0                       # armed
        if t <= open_until: continue
        for lo, hi, names in Z:
            key = tuple(sorted(names))
            if need.get(key, D_INIT * adr) != 0.0 or not np.isfinite(ref): continue
            if not (l[t] <= hi + tol and h[t] >= lo - tol): continue
            side = 1 if ref > hi else -1 if ref < lo else 0
            if side == 0: continue
            nth[key] = nth.get(key, 0) + 1; cut = T.cut_sec(t * 60); res, tr = 'NONE', None
            near, farp = (hi, lo) if side > 0 else (lo, hi)
            for u in range(t, min(NS, t + HOLD)):
                if (u + 1) * 60 > cut + 60 or not np.isfinite(c[u]): break
                if side * (farp - c[u]) >= R: res, tr = 'BREAK', u; break
                if side * (c[u] - near) >= R: res, tr = 'REJECT', u; break
            ep = {'t': t, 'lo': lo, 'hi': hi, 'names': ','.join(names), 'sess': sess, 'touch_n': nth[key], 'side': side, 'res': res, 't_res': tr,
                  'prior_outcome': last_out.get(key, 'NEW'), 'n_zones_near': sum(1 for a, b_, _ in Z if a - R <= hi and b_ + R >= lo) - 1}
            if tr is not None:
                wd = -side if res == 'BREAK' else side; ep.update({'win_dir': wd, 'duration': tr - t, 'to_cut_min': (cut - (tr + 1) * 60) / 60})
                e = tr + 1; stop = (lo - tol) if wd > 0 else (hi + tol)
                if e < NS and np.isfinite(o[e]):
                    entry = o[e] + wd * TICK; ep.update({'entry': entry, 'stop': stop, 'stop_pts': wd * (entry - stop)})
                    if wd * (entry - stop) <= 0: ep['void'] = True
                    else:
                        best = 0.0; how = 'TIME'
                        for v in range(e, min(NS, e + HOLD)):
                            if (v + 1) * 60 > cut + 60 or not np.isfinite(h[v]): how = 'CUT'; break
                            if (l[v] <= stop) if wd > 0 else (h[v] >= stop): how = 'STOP'; break
                            best = max(best, wd * ((h[v] if wd > 0 else l[v]) - entry))
                        ep.update({'mfe_pts': best, 'mfe_adr': best / adr, 'mfe_end': how})
                need[key] = R; last_out[key] = res; open_until = tr
            else:
                need[key] = D_INIT * adr; last_out[key] = 'NONE'; open_until = min(NS - 1, t + HOLD - 1)
            eps.append(ep); break                                                     # one active episode at a time
    return eps


def selftest():
    ok = []; adr = 100.0
    zz = zones_of({'PD_L': 100.0, 'ON_L': 102.0, 'PW_L': 106.0, 'PD_C': 120.0}, adr)            # tol 1.5 -> merge gap 3, span cap 5
    ok.append(('zones: 100 + 102 merge, 106 too far, 120 alone', [z[2] for z in zz] == [['PD_L', 'ON_L'], ['PW_L'], ['PD_C']] and zz[0][:2] == (100.0, 102.0)))
    zp = 1000.0; za = lambda t: ('RTH', [(zp, zp, ['ON_L'])])
    # from 1030 down to the zone (touch 1), reject up to 1040, back down (touch 2: re-armed after moving R = 6 away), break to 960
    c = np.full(NS, np.nan); c[1:21] = np.linspace(1030, 1001, 20); c[21:40] = np.linspace(1003, 1040, 19); c[40:80] = np.linspace(1040, 1001, 40)
    c[80:100] = np.linspace(1001, 960, 20); o = np.r_[np.nan, c[:-1]]; h, l = np.fmax(o, c) + 0.5, np.fmin(o, c) - 0.5
    E = find_episodes(o, h, l, c, za, adr); e1 = E[0] if E else {}; e2 = E[1] if len(E) > 1 else {}
    ok.append(('touch 1 from above, REJECT, winner up', e1.get('touch_n') == 1 and e1.get('side') == 1 and e1.get('res') == 'REJECT' and e1.get('win_dir') == 1))
    ok.append(('reject MFE from the next open runs to about 1040', 25 < e1.get('mfe_pts', 0) < 40 and e1.get('mfe_end') == 'STOP'))
    ok.append(('touch 2 BREAK down, prior outcome REJECT, MFE > 25', e2.get('touch_n') == 2 and e2.get('res') == 'BREAK' and e2.get('prior_outcome') == 'REJECT' and e2.get('mfe_pts', 0) > 25))
    ok.append(('stop is tol past the zone on the loser side', abs(e1.get('stop', 0) - (zp - 1.5)) < 1e-9 and abs(e2.get('stop', 0) - (zp + 1.5)) < 1e-9))
    c2 = np.full(NS, np.nan); c2[1:30] = np.linspace(1030, 1001, 29); c2[30:200] = 1001 + 3 * np.sin(np.arange(170) / 3); o2 = np.r_[np.nan, c2[:-1]]
    E2 = find_episodes(o2, np.fmax(o2, c2) + 0.5, np.fmin(o2, c2) - 0.5, c2, za, adr)
    ok.append(('chop near the zone: one unresolved episode, no re-touch before re-arming', len(E2) == 1 and E2[0]['res'] == 'NONE'))
    m = np.arange(NS) <= 20; E3 = find_episodes(np.where(m, o, np.nan), np.where(m, h, np.nan), np.where(m, l, np.nan), np.where(m, c, np.nan), za, adr)
    ok.append(('touch facts use no later bar', bool(E3) and E3[0]['t'] == e1.get('t') and E3[0]['side'] == 1 and E3[0]['touch_n'] == 1))
    zb = lambda t: ('RTH', [(zp, zp, ['ON_L']), (zp + 3, zp + 3, ['PD_L'])])
    E4 = find_episodes(o, h, l, c, zb, adr)
    nxt = lambda e: e['t_res'] if e['t_res'] is not None else e['t'] + HOLD - 1
    ok.append(('one active episode at a time: two nearby zones never overlap', len(E4) >= 2 and all(E4[i + 1]['t'] > nxt(E4[i]) for i in range(len(E4) - 1))
               and E4[0]['names'] == 'PD_L'))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def log_look(label, window, tests):
    import json, subprocess
    look = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/tape_state/level_fight.py',
            'prereg': 'docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def day_episodes(B, k, Ls, shift=0.0):
    """Episodes of trade date B[k]['d'] (needs B[k-20:k] for ADR20 = mean full-session range of the prior 20 days).
    shift != 0: every level moved by shift x ADR20 (amendment D fake-zone placebo, row 456's SHIFT = 0.37)."""
    b = B[k]; pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    if len(pr) < 20: return []
    adr = float(np.mean(pr)); cache = {}
    def zone_at(t):
        sess = T.sess_of(t * 60); ck = (sess, t >= L.IB_END)
        if ck not in cache: _, X = session_levels(b, Ls[b['d']], t); cache[ck] = (sess, zones_of({n: v + shift * adr for n, v in X.items()}, adr))
        if sess == 'GLX' and b['eoc'] and t < RS: return sess, []                     # evening on another contract: no Globex episodes (roll guard)
        return cache[ck]
    eps = find_episodes(b['o'], b['h'], b['l'], b['c'], zone_at, adr)
    for e in eps: e.update({'td': b['d'], 'adr': adr})
    return eps


def build(a, z, workers=4):
    from multiprocessing import Pool
    path = os.path.join(ROOT, 'scratch', 'msm', 'ticks') if a >= '2023' else os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 50); dates = [x for x in allx[i0:] if x <= z]
    with Pool(workers, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, dates, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); Ls = L.day_levels(B); out = []
    for k, b in enumerate(B):
        if a <= b['d'] <= z: out += day_episodes(B, k, Ls)
    return pd.DataFrame(out)


def handcheck():
    """5 early LEARN days (amendment C: never D01 / the 97 replay days). Prints every episode for a by-eye check against the bars."""
    import json
    rp = {v['date'] for v in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker', 'day_map.json'))).values() if isinstance(v, dict)}
    days = ['2023-05-17', '2023-09-12', '2024-02-07', '2024-06-26', '2024-11-14']; assert not (set(days) & rp)
    print('look', log_look('Row 457 stage 1 hand check: episode finder on 5 early LEARN days (by-eye sanity, no test)', 'NQ ticks 5 days 2023-05..2024-11', 0))
    E = pd.concat([build(d, d) for d in days], ignore_index=True)
    clk = lambda t: f"{(t // 60 + 18) % 24:02d}:{t % 60:02d}" if t == t else '-'
    E['touch'] = E.t.map(clk); E['resolved'] = E.t_res.map(lambda x: clk(int(x)) if x == x and x is not None else '-')
    cols = ['td', 'sess', 'touch', 'names', 'lo', 'hi', 'touch_n', 'side', 'prior_outcome', 'res', 'resolved', 'duration', 'stop_pts', 'mfe_pts', 'mfe_end', 'adr']
    print(E[[c for c in cols if c in E.columns]].round(2).to_string()); E.to_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight_handcheck.parquet'))
    print('\nper day:', E.groupby('td').size().to_dict(), '| resolved share', round(float((E.res != 'NONE').mean()), 2), '| duration 0 share', round(float((E.duration == 0).mean()), 2))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'handcheck']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    handcheck()
