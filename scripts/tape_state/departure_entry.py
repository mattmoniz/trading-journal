"""Register row 463: the departure entry ('the boat pulling away from shore'): staircase of pushes at a level fight, the other side weakening on
the last pullback, a buy/sell-stop past the fight's edge; stop tucked past the q90 skid. Prereg docs/DEPARTURE_ENTRY_PREREG_20261211.md (frozen 16:31 EST).
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/departure_entry.py --selftest | --count [learn|check] | --learn | --gate
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, level_fight_hold as H, level_fight as F, take_profit_grid as G     # noqa: E402
import validate as V                                                                       # noqa: E402
FAMILY = 'departure_entry_20261211'; OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'departure_entry')
TICK, SLIP, COST, SEED = 0.25, 0.25, G.COST, 463
R_ADR, R_MIN, SEARCH_MIN, ORDER_MIN, CUT_PAD_S = 0.03, 3.0, 120, 30, 1800
TUCK = {'q90': 0.068, 'q80': 0.033}; MIN_TGT = 12.0; FIX = [12, 20, 50, 100]


def log_look(label, tests, window):
    look = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/tape_state/departure_entry.py',
            'prereg': 'docs/DEPARTURE_ENTRY_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def leg_stats(h, l, buy, sell, i_from, i_to, d):
    """Pullback leg from the push extreme bar i_from to the pullback extreme bar i_to (inclusive of i_to): depth (pts), the other side's aggressor volume."""
    a = i_from + 1 if i_to > i_from else i_to; seg = slice(a, i_to + 1)
    depth = (h[i_from] - l[i_to]) if d > 0 else (h[i_to] - l[i_from]); vol = float((sell if d > 0 else buy)[seg].sum())
    return float(depth), vol


def staircase_events(o, h, l, c, buy, sell, r):
    """Causal staircase events on one slice. Each event: (conf_idx, d, H2/L2 push extreme, pullback extreme, npush, weak score, W1, W2, W3).
    Long: zigzag [.., H1, L1, H2, L2] with H2 > H1 and L2 > L1, emitted at L2's confirmation. Short mirrored."""
    zz = T.zigzag(h, l, c, r); ev = []
    for k in range(3, len(zz)):
        a, b, cc, dd = zz[k - 3], zz[k - 2], zz[k - 1], zz[k]
        d = 1 if dd[0] == 'L' else -1                                  # a pullback LOW just confirmed -> long staircase candidate
        p1, q1, p2, q2 = a[1], b[1], cc[1], dd[1]
        if not (d * (p2 - p1) > 0 and d * (q2 - q1) > 0): continue
        npush = 1; j = k
        while j - 5 >= 0 and d * (zz[j - 2][1] - zz[j - 4][1]) > 0 and d * (zz[j - 3][1] - zz[j - 5][1]) > 0: npush += 1; j -= 2
        dep1, v1 = leg_stats(h, l, buy, sell, a[2], b[2], d); dep2, v2 = leg_stats(h, l, buy, sell, cc[2], dd[2], d)
        w1 = dep2 < dep1; w2 = v2 < v1; w3 = (dep2 / max(v2, 1.0)) < (dep1 / max(v1, 1.0))
        ev.append({'conf': dd[3], 'd': d, 'push': p2, 'pull': q2, 'npush': npush + 1, 'weak': int(w1) + int(w2) + int(w3), 'W1': w1, 'W2': w2, 'W3': w3})
    return ev


def try_fill(o, h, l, ev, trig, i_end):
    """Stop-entry working from conf + 1 for ORDER_MIN bars (not past i_end). Cancelled if price trades through the pullback extreme first;
    a bar that does both is treated as cancelled. Returns (fill_idx, fill_px) or (cancel_idx, None)."""
    d, pull = ev['d'], ev['pull']
    for j in range(ev['conf'] + 1, min(ev['conf'] + 1 + ORDER_MIN, i_end)):
        broke = (l[j] < pull) if d > 0 else (h[j] > pull); hit = (h[j] >= trig) if d > 0 else (l[j] <= trig)
        if broke: return j, None
        if hit: return j, (max(o[j], trig) if d > 0 else min(o[j], trig)) + d * SLIP
    return min(ev['conf'] + ORDER_MIN, i_end - 1), None


def trade_walk(D, fi, d, entry, stop, adr, i0_day):
    """Exits from a fill at bar fi. The fill bar counts only against us (its low/high through the stop = stopped); targets from bar fi + 1."""
    o, h, l, c, sec = D['o'], D['h'], D['l'], D['c'], D['sec']; last = T.cut_sec(sec[fi])
    lo_day, hi_day = float(np.min(l[i0_day:fi])) if fi > i0_day else l[fi], float(np.max(h[i0_day:fi])) if fi > i0_day else h[fi]
    room = ((lo_day + adr) - entry) if d > 0 else (entry - (hi_day - adr))
    tg = {**{'P%d' % t: float(t) for t in FIX}, 'ROOM': max(room, MIN_TGT), 'HALF': max(room / 2, MIN_TGT)}
    if d * (( l[fi] if d > 0 else h[fi]) - stop) <= 0:
        x = d * (stop - entry) - COST; return {**{k: x for k in tg}, 'HOLD': x, 'run': 0.0, 'room': room}
    j1 = fi + 1
    while j1 < len(sec) and sec[j1] <= last: j1 += 1
    if j1 == fi + 1:
        x = d * (c[fi] - entry) - COST; return {**{k: x for k in tg}, 'HOLD': x, 'run': 0.0, 'room': room}
    out, *_ = G.walk_targets(o[fi + 1:j1], h[fi + 1:j1], l[fi + 1:j1], c[fi + 1:j1], d, entry, stop, tg)
    out['room'] = room; return out


def episode_trades(D, ep, rng, tuck='q90'):
    """One DEP (weak >= 2) and one C1 (weak <= 1) trade at most for this episode; C2 random-direction twin of the DEP fill."""
    sec = D['sec']; t = int(ep.t); adr = float(ep.adr); i0 = int(np.searchsorted(sec, t * 60))
    if i0 >= len(sec): return []
    end_s = min((t + SEARCH_MIN) * 60, T.cut_sec(t * 60) - CUT_PAD_S); i_end = int(np.searchsorted(sec, end_s, 'right'))
    if i_end - i0 < 8: return []
    i_cap = int(np.searchsorted(sec, T.cut_sec(t * 60) - 600, 'right'))      # an order never works into the last 10 min before the cut
    r = max(R_MIN, R_ADR * adr); tol = F.tol_of(adr); sl = slice(i0, i_end)
    ev = staircase_events(D['o'][sl], D['h'][sl], D['l'][sl], D['c'][sl], D['buy'][sl], D['sell'][sl], r)
    i0_day = 0; rows = []
    for arm, keep in (('DEP', lambda e: e['weak'] >= 2), ('C1', lambda e: e['weak'] <= 1)):
        busy = -1
        for e in ev:
            if not keep(e) or e['conf'] <= busy: continue
            e = {**e, 'conf': e['conf'] + i0, 'push': e['push'], 'pull': e['pull']}
            edge = (ep.hi + tol) if e['d'] > 0 else (ep.lo - tol); trig = (max(e['push'], edge) + TICK) if e['d'] > 0 else (min(e['push'], edge) - TICK)
            j, px = try_fill(D['o'], D['h'], D['l'], e, trig, i_cap)
            busy = j - i0
            if px is None: continue
            stop = e['pull'] - e['d'] * TUCK[tuck] * adr
            res = trade_walk(D, j, e['d'], px, stop, adr, i0_day)
            row = {'eid': ep.eid, 'td': ep.td, 'sess': T.sess_of(sec[j]), 'arm': arm, 'fill_s': int(sec[j]), 'd': e['d'], 'entry': px, 'stop_pts': abs(px - stop),
                   'npush': e['npush'], 'weak': e['weak'], **{k: v for k, v in res.items()}}
            if arm == 'DEP':
                rd = int(rng.choice([-1, 1])); pr = px - e['d'] * SLIP + rd * SLIP      # 12-11 review fix: the random side pays its own slip
                rs = pr - rd * abs(px - stop); rr = trade_walk(D, j, rd, pr, rs, adr, i0_day)
                for k, v in rr.items():
                    if k not in ('run', 'room'): row['r_' + k] = v
            rows.append(row); break
    return rows


def run_period(tag, tuck='q90', count_only=False):
    E = H.episodes(tag); days, _ = T.load_days(); rng = np.random.default_rng(SEED); rows = []
    for ep in E.sort_values(['td', 't']).itertuples():
        D = days.get(ep.td)
        if D is None: continue
        rows += episode_trades(D, ep, rng, tuck)
    Z = pd.DataFrame(rows)
    if len(Z): Z = Z.drop_duplicates(['td', 'arm', 'fill_s', 'd']).reset_index(drop=True)
    if count_only:
        keep = ['eid', 'td', 'sess', 'arm', 'fill_s', 'd', 'npush', 'weak', 'stop_pts']; Z = Z[keep]
    return Z


def counts(tag):
    Z = run_period(tag, count_only=True)
    out = {'n': len(Z), 'by_arm_sess': {f'{a}_{b}': int(v) for (a, b), v in Z.groupby(['arm', 'sess']).size().items()}, 'days': Z.groupby('arm').td.nunique().to_dict(),
           'stop_pts_median': Z.groupby('arm').stop_pts.median().round(1).to_dict(), 'npush': Z[Z.arm == 'DEP'].npush.clip(upper=4).value_counts().sort_index().to_dict()}
    print(json.dumps({str(k): v for k, v in out.items()}, indent=1, default=str))


def day_diff(tdA, xA, tdB, xB, reps=2000, seed=SEED):
    """Mean(A) - Mean(B) with days resampled together (stationary, block 5): [diff, lo90, hi90, one-sided p]."""
    a = pd.DataFrame({'td': tdA, 'x': xA}).groupby('td').x.agg(['sum', 'count']); b = pd.DataFrame({'td': tdB, 'x': xB}).groupby('td').x.agg(['sum', 'count'])
    g = a.join(b, how='outer', lsuffix='_a', rsuffix='_b').fillna(0).sort_index(); A, NA, B, NB = (g[k].to_numpy() for k in ('sum_a', 'count_a', 'sum_b', 'count_b'))
    m = A.sum() / NA.sum() - B.sum() / NB.sum(); idx = V._stationary_idx(len(g), 5, reps, np.random.default_rng(seed))
    bm = A[idx].sum(1) / np.maximum(NA[idx].sum(1), 1) - B[idx].sum(1) / np.maximum(NB[idx].sum(1), 1)
    return [round(float(m), 3), round(float(np.quantile(bm, .05)), 3), round(float(np.quantile(bm, .95)), 3), round(float(((bm - m) >= m).mean()) if m > 0 else 1.0, 4)]


def describe(Z):
    out = {}
    for arm in ('DEP', 'C1'):
        for s in ('RTH', 'GLX'):
            z = Z[(Z.arm == arm) & (Z.sess == s)]
            if not len(z): continue
            d = {'n': len(z), 'days': z.td.nunique(), 'stop_med': round(float(z.stop_pts.median()), 1)}
            for k in ['HOLD', 'ROOM', 'HALF'] + ['P%d' % t for t in FIX]: d[k] = round(float(z[k].mean()), 2)
            d['run_A12_B_HOLD'] = round(float(((z.P12 + z.HOLD) / 2).mean()), 2); d['run_A20_B_HOLD'] = round(float(((z.P20 + z.HOLD) / 2).mean()), 2)
            d['run_A12_B_ROOM'] = round(float(((z.P12 + z.ROOM) / 2).mean()), 2)
            for t in FIX:
                reach = z.run >= t + TICK; miss = z.HOLD[~reach]
                d['reach%d' % t] = round(float(reach.mean()) * 100, 1); d['be%d' % t] = round(float(-miss.mean() / (t - COST - miss.mean())) * 100, 1) if len(miss) else None
            d['room_med'] = round(float(z.room.median()), 1)
            if arm == 'DEP':
                for k in ['HOLD', 'ROOM', 'HALF', 'P12', 'P20', 'P50', 'P100']: d['r_' + k] = round(float(z['r_' + k].mean()), 2)
                d['by_npush'] = {int(k): [int(len(g)), round(float(g.HOLD.mean()), 2)] for k, g in z.groupby(z.npush.clip(upper=4))}
                d['by_weak'] = {int(k): [int(len(g)), round(float(g.HOLD.mean()), 2)] for k, g in z.groupby('weak')}
            out[f'{arm}_{s}'] = d
    return out


def learn():
    print('look', log_look('Row 463 departure entry LEARN: DEP HOLD net > 0 (D1) and > random direction (D3), RTH / Globex, Holm 4; C1 / exits / reach described', 4,
                           'NQ minutes LEARN 2023-04..2025-06 (row 457 fight episodes)'), flush=True)
    Z = run_period('learn'); os.makedirs(OUT, exist_ok=True); Z.to_parquet(os.path.join(OUT, 'learn_trades.parquet'))
    res = {'n': len(Z), 'describe': describe(Z), 'tests': {}}; ps = []
    for s in ('RTH', 'GLX'):
        z = Z[(Z.arm == 'DEP') & (Z.sess == s)]; c1 = Z[(Z.arm == 'C1') & (Z.sess == s)]
        half = z.td <= sorted(z.td.unique())[z.td.nunique() // 2]
        r = {'D1': G.day_boot(z.td, z.HOLD), 'D3': G.day_boot(z.td, z.HOLD - z.r_HOLD), 'D2': day_diff(z.td, z.HOLD, c1.td, c1.HOLD),
             'halves': [round(float(z.HOLD[half].mean()), 2), round(float(z.HOLD[~half].mean()), 2)],
             'ROOM_net': G.day_boot(z.td, z.ROOM), 'run_A12_B_HOLD_net': G.day_boot(z.td, (z.P12 + z.HOLD) / 2)}
        res['tests'][s] = r; ps += [r['D1'][3], r['D3'][3]]
    hm = V.holm(ps); i = 0
    for s in ('RTH', 'GLX'): res['tests'][s]['D1_holm'], res['tests'][s]['D3_holm'] = round(float(hm[i]), 4), round(float(hm[i + 1]), 4); i += 2
    res['passing'] = [s for s, r in res['tests'].items() if r['D1_holm'] < .10 and r['D1'][0] > 0 and r['D3_holm'] < .10 and r['D3'][0] > 0 and r['D2'][0] > 0 and min(r['halves']) > 0]
    Zq = run_period('learn', tuck='q80'); res['tuck_q80_HOLD'] = {s: round(float(Zq[(Zq.arm == 'DEP') & (Zq.sess == s)].HOLD.mean()), 2) for s in ('RTH', 'GLX')}
    json.dump(res, open(os.path.join(OUT, 'learn.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def gate():
    res0 = json.load(open(os.path.join(OUT, 'learn.json'))); ss = res0['passing']; assert ss, 'nothing passed LEARN: the gate is not spent'
    print('look', log_look(f'Row 463 departure entry GATE: one look, {ss} HOLD net > 0 and > random on 2025-07..2026-12-10', len(ss), 'NQ minutes 2025-07..2026-12-10'), flush=True)
    Z = run_period('check'); Z.to_parquet(os.path.join(OUT, 'gate_trades.parquet')); res = {'describe': describe(Z), 'tests': {}}
    for s in ss:
        z = Z[(Z.arm == 'DEP') & (Z.sess == s)]; res['tests'][s] = {'net': G.day_boot(z.td, z.HOLD), 'vs_random': G.day_boot(z.td, z.HOLD - z.r_HOLD)}
    json.dump(res, open(os.path.join(OUT, 'gate.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def selftest():
    ok = []
    # a long staircase: 100 -> 110 (H1) -> 104 (L1) -> 116 (H2) -> 112 (L2, shallower, lighter selling) -> 125 departure
    path = [100, 103, 106, 110, 108, 106, 104, 107, 111, 116, 114, 112, 115, 118, 122, 125, 128, 130] + [130] * 10
    c = np.array(path, float); o = np.r_[100, c[:-1]]; h = np.maximum(o, c) + 0.25; l = np.minimum(o, c) - 0.25; n = len(c)
    buy = np.full(n, 100.0); sell = np.full(n, 100.0); sell[4:7] = 300; sell[10:12] = 100
    ev = staircase_events(o, h, l, c, buy, sell, 3.0)
    e = [x for x in ev if x['d'] > 0]
    ok.append(('one long staircase event at L2', len(e) == 1 and abs(e[0]['pull'] - (112 - 0.25)) < 1e-9 and abs(e[0]['push'] - (116 + 0.25)) < 1e-9))
    ok.append(('weakening: shallower + lighter selling + less price per contract', e and e[0]['W1'] and e[0]['W2'] and e[0]['weak'] >= 2))
    conf = e[0]['conf']; ok.append(('the event is known only at L2 confirmation (close 3 pt off the low)', c[conf] >= e[0]['pull'] + 3.0 and all(c[k] < e[0]['pull'] + 3.0 for k in range(11, conf))))
    j, px = try_fill(o, h, l, e[0], 116.5, n); ok.append(('buy-stop fills above H2 after confirmation, + slip', px is not None and j > conf and abs(px - (max(o[j], 116.5) + SLIP)) < 1e-9))
    e2 = {**e[0]}; l2 = l.copy(); l2[conf + 1] = 100; j2, px2 = try_fill(o, h, l2, e2, 116.5, n); ok.append(('cancelled when price breaks the pullback low first', px2 is None and j2 == conf + 1))
    sec = np.arange(n) * 60 + T.RTH0; D = {'o': o, 'h': h, 'l': l, 'c': c, 'sec': sec}
    tw = trade_walk(D, j, 1, px, 100.0, 300.0, 0); ok.append(('ROOM = day low + ADR - entry (huge here -> HOLD-like); P12 banked', tw['P12'] == 12 - COST and tw['ROOM'] == tw['HOLD']))
    # short mirror finds one short event
    evs = staircase_events(200 - o, 200 - l, 200 - h, 200 - c, sell, buy, 3.0); ok.append(('short mirror', len([x for x in evs if x['d'] < 0]) == 1))
    for name, v in ok: print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(v for _, v in ok)}/{len(ok)}'); assert all(v for _, v in ok)


if __name__ == '__main__':
    a = sys.argv[1] if len(sys.argv) > 1 else '--selftest'
    if a == '--count': counts(sys.argv[2] if len(sys.argv) > 2 else 'learn')
    else: {'--selftest': selftest, '--learn': learn, '--gate': gate}[a]()
