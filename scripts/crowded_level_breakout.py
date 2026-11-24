"""Crowded-level breakout (prereg docs/CROWDED_LEVEL_BREAKOUT_PREREG_20261124.md; Hydrogen High J63 A2).
Stages: test | phase0 (outcome-blind counts + level validation vs level_prices) | phase1 (LOOK_ID=<id>; 4 counted tests).
Run with scratch/.venv/bin/python (pyarrow)."""
import os, sys, json, math, collections, subprocess
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from delta_absorption_p0 import is_inside_nq_roll_week
OUT = os.path.join(ROOT, 'scratch', 'crowded_level_20261124'); os.makedirs(OUT, exist_ok=True)
LO, HI, HALF_A_END, HALF_B_START = '2023-03-07', '2025-05-16', '2024-04-12', '2024-04-15'
if os.environ.get('CL_STAGE') == 'forward':   # forward read (prereg 'Forward read rule'): no date before 2026-06-15 is loaded
    LO, HI, HALF_A_END, HALF_B_START = '2026-06-15', '2026-11-23', '2026-10-11', '2026-10-12'
RTH0, IB_END, RTH_END = 55800, 59400, 79200            # sec since 18:00: 09:30, 10:30, 16:00
RTH_DEC = (56100 - 60, 76500 - 60)                      # decision = bar close 09:35..15:15 -> bar start 09:34..15:14
GBX_DEC = (1800 - 60, 54000 - 60)                       # 18:30..09:00 closes
RTH_FLAT, GBX_FLAT = 79500, 55200                       # last bar must START before 15:55 / 09:20
IB_ACTIVE_CLOSE = 59460                                 # decisions at closes >= 10:31
HOLD, COOL, B, SEED = 45, 20, 10000, 20261124
ORDER = ('PD_HIGH', 'PD_LOW', 'ONH', 'ONL', 'IB_HIGH', 'IB_LOW')
SD = {'RTH': (56.62, 49.68, 1.25), 'GBX': (21.49, 19.0, 1.35)}


def atr15(h, l, c):
    pc = np.r_[c[0], c[:-1]]; tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)]); tr[0] = h[0] - l[0]
    cs = np.r_[0.0, np.cumsum(tr)]; out = np.full(len(tr), np.nan); out[14:] = (cs[15:] - cs[:-15]) / 15.0; return out


class Level:
    """State machine of one level in one session (prereg section 'Touch / breach')."""
    def __init__(self, name, L):
        self.name, self.L, self.armed, self.side, self.touching, self.count, self.done = name, L, False, 0, False, 0, False
    def step(self, h, l, c, atr):
        """Feed one completed bar; returns +1 / -1 on a BREACH at this bar's close, else 0."""
        if self.done or not np.isfinite(atr): return 0
        L, tol, rearm = self.L, 0.25 * atr, 1.0 * atr
        if not self.armed:
            if c > L + tol: self.armed, self.side = True, 1          # price above: level is support
            elif c < L - tol: self.armed, self.side = True, -1
            return 0
        if not self.touching:
            if (self.side == -1 and h >= L - tol) or (self.side == 1 and l <= L + tol): self.touching = True
            else: return 0
        if self.side == -1 and c > L + tol: self.done = True; return 1
        if self.side == 1 and c < L - tol: self.done = True; return -1
        if (self.side == -1 and c <= L - rearm) or (self.side == 1 and c >= L + rearm): self.count += 1; self.touching = False
        return 0


def sim(o, h, l, c, ei, last, s, stop_d, tgt_d):
    entry = o[ei]; stop = entry - s * stop_d; tgt = entry + s * tgt_d
    for t in range(ei, last + 1):
        if t > ei and ((s == 1 and o[t] <= stop) or (s == -1 and o[t] >= stop)): return s * (o[t] - entry) * 2 - 2.0
        if (s == 1 and l[t] <= stop) or (s == -1 and h[t] >= stop): return s * (stop - entry) * 2 - 2.0
        if (s == 1 and h[t] >= tgt) or (s == -1 and l[t] <= tgt): return s * (tgt - entry) * 2 - 2.0
    return s * (c[last] - entry) * 2 - 2.0


def load():
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    d = d[(d.date >= LO) & (d.date <= HI)].sort_values(['date', 'sec']); assert not ((d.date > '2025-05-16') & (d.date < '2026-06-15')).any(), 'sealed window'
    return {k: g for k, g in d.groupby('date', sort=True)}


def session_levels(g, prev):
    sec = g.sec.values; out = {}
    if prev is not None:
        pr = prev[(prev.sec >= RTH0) & (prev.sec < RTH_END)]
        if len(pr): out['PD_HIGH'], out['PD_LOW'] = float(pr.h.max()), float(pr.l.min())
    on = g[g.sec < RTH0]
    if len(on) and not bool(g.evening_missing.iloc[0]): out['ONH'], out['ONL'] = float(on.h.max()), float(on.l.min())
    ib = g[(g.sec >= RTH0) & (g.sec < IB_END)]
    if len(ib) >= 50: out['IB_HIGH'], out['IB_LOW'] = float(ib.h.max()), float(ib.l.min())
    return out


def events_for(g, levels, adr, shift=0.0, with_outcome=False):
    """Breach events of one session for both tracks. shift = pseudo-level offset in points (0 = real)."""
    sec, o, h, l, c, v, bu, se = (g[k].values for k in ('sec', 'o', 'h', 'l', 'c', 'v', 'buy', 'sell'))
    o, h, l, c = (x.astype(float) for x in (o, h, l, c)); atr = atr15(h, l, c); n = len(sec); ev = []
    for tr, names, (d0, d1), flat in (('GBX', ('PD_HIGH', 'PD_LOW'), GBX_DEC, GBX_FLAT), ('RTH', ORDER, RTH_DEC, RTH_FLAT)):
        if tr == 'GBX' and bool(g.evening_missing.iloc[0]): continue
        act = {nm: (RTH0 - 60 if nm in ('ONH', 'ONL') else (IB_ACTIVE_CLOSE - 120 if nm.startswith('IB') else -1)) for nm in names}
        lv = {nm: Level(nm, levels[nm] + shift) for nm in names if nm in levels}
        busy_until = -1; last_entry = -10 ** 9
        start = 0 if tr == 'GBX' else int(np.searchsorted(sec, RTH0))
        for i in range(start, n):
            if tr == 'GBX' and sec[i] >= RTH0: break
            if sec[i] >= RTH_END: break
            hit = None
            for nm in names:
                if nm not in lv or sec[i] <= act[nm]: continue
                r = lv[nm].step(h[i], l[i], c[i], atr[i])
                if r and hit is None: hit = (nm, r, lv[nm].count)
            if hit is None or not (d0 <= sec[i] <= d1) or i + 1 >= n: continue
            if i < busy_until or sec[i] - last_entry < COOL * 60: continue
            inside = np.where((sec < flat) & (sec <= sec[i] + HOLD * 60))[0]; lastb = int(inside.max()) if len(inside) else -1   # 45 MINUTES (thin Globex minutes can be missing)
            if lastb <= i: continue
            nm, s, cnt = hit; e = dict(track=tr, level=nm, s=int(s), count=int(cnt), i=int(i), sec=int(sec[i]), atr=float(atr[i]))
            e['speed5'] = float(s * (c[min(i + 5, n - 1)] - c[i]) / 5.0) if with_outcome else None
            if with_outcome:
                sd = 1.5 * atr[i]; e['real'] = sim(o, h, l, c, i + 1, lastb, s, sd, 2 * sd); e['flip'] = sim(o, h, l, c, i + 1, lastb, -s, sd, 2 * sd)
                for m in (15, 30): j = min(i + m, lastb); e[f'mk{m}'] = float(s * (c[j] - o[i + 1]) * 2 - 2.0)
                # busy until the actual exit is not needed for the lock: conservative full-hold lock
            busy_until = lastb; last_entry = sec[i]; ev.append(e)
    return ev


def sessions(with_outcome):
    S = load(); dates = list(S); early = set(json.load(open(os.path.join(ROOT, 'scratch', 'early_close_dates_20261108.json')))); rngs = []; allev = []; lv_all = {}
    for k, d in enumerate(dates):
        g = S[d]; prev = S[dates[k - 1]] if k else None
        rth = g[(g.sec >= RTH0) & (g.sec < RTH_END)]
        if len(rngs) >= 20 and d not in early and not is_inside_nq_roll_week(d) and prev is not None:
            adr = float(np.mean(rngs[-20:])); lv = session_levels(g, prev); lv_all[d] = lv
            for shift, tag in ((0.0, 'real'), (0.5 * adr, 'pseudo_up'), (-0.5 * adr, 'pseudo_dn')):
                for e in events_for(g, lv, adr, shift, with_outcome): e.update(date=d, kind=tag); allev.append(e)
        if len(rth) >= 300 and d not in early: rngs.append(float(rth.h.max() - rth.l.min()))
    return allev, lv_all


CROWD_MIN = 1   # Amendment A1 (prereg): DEFENDED = >= 1 defended touch is the primary 'CROWDED'; >= 2 is descriptive
def cat(c): return 'CROWDED' if c >= CROWD_MIN else 'FRESH'


def validate(lv_all):
    js = os.path.join(OUT, 'lp.json')
    subprocess.run(['node', os.path.join(ROOT, 'scripts', 'crowded_level_lp_export.mjs'), js, LO, HI], check=True, capture_output=True)
    lp = json.load(open(js)); tot = collections.Counter(); ok = collections.Counter()
    for d, lv in lv_all.items():
        for nm, x in lv.items():
            ref = lp.get(d, {}).get(nm)
            if ref is None: continue
            tot[nm] += 1; ok[nm] += abs(float(ref) - x) <= 0.25 + 1e-9
    return {nm: {'n': tot[nm], 'agree': round(ok[nm] / tot[nm], 4) if tot[nm] else None} for nm in ORDER}


def phase0():
    ev, lv_all = sessions(False); real = [e for e in ev if e['kind'] == 'real']; res = {'counts': {}, 'mde80_T1': {}, 'validation': validate(lv_all)}
    for tr in ('RTH', 'GBX'):
        R = [e for e in real if e['track'] == tr]; cnt = collections.Counter(cat(e['count']) for e in R)
        res['counts'][tr] = {**cnt, 'by_level_crowded': dict(collections.Counter(e['level'] for e in R if e['count'] >= 2)),
                             'halfA': dict(collections.Counter(cat(e['count']) for e in R if e['date'] <= HALF_A_END)), 'halfB': dict(collections.Counter(cat(e['count']) for e in R if e['date'] >= HALF_B_START)),
                             'days': len({e['date'] for e in R})}
        sd, sd1, deff = SD[tr]; nc, nf = cnt.get('CROWDED', 0), cnt.get('FRESH', 0)
        if nc and nf:
            z = 2.802 if tr == 'RTH' else 3.083
            res['mde80_T1'][tr] = round(z * sd * math.sqrt(deff * (1 / nc + 1 / nf)), 2); res['mde80_T1'][tr + '_S1'] = round(z * sd1 * math.sqrt(deff / nc), 2)
    v = res['validation']; agree = min(x['agree'] for x in v.values() if x['agree'] is not None)
    res['GATE'] = bool(agree >= 0.95 and res['mde80_T1'].get('RTH', 99) <= 14.0)
    json.dump(res, open(os.path.join(OUT, 'phase0.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def boot(E, fn, rng):
    by = collections.defaultdict(list)
    for e in E: by[e['date']].append(e)
    days = list(by); out = np.empty(B)
    for b in range(B):
        pk = rng.integers(0, len(days), len(days)); out[b] = fn([x for i in pk for x in by[days[i]]])
    return out[~np.isnan(out)]


def mean_of(E, key, filt=lambda e: True):
    x = [e[key] for e in E if filt(e)]; return float(np.mean(x)) if x else np.nan


def phase1():
    assert os.environ.get('LOOK_ID'), 'log the look first (hr-023)'
    assert json.load(open(os.path.join(OUT, 'phase0.json')))['GATE'], 'Phase 0 gate not met: no outcome read (prereg)'
    ev, _ = sessions(True); rng = np.random.default_rng(SEED); res = {'look_id': int(os.environ['LOOK_ID'])}
    for e in ev: e['S1'] = (e['real'] - e['flip']) / 2.0; e['cat'] = cat(e['count'])
    tests = []
    for tr in ('RTH', 'GBX'):
        R = [e for e in ev if e['kind'] == 'real' and e['track'] == tr]; Pd = [e for e in ev if e['kind'] != 'real' and e['track'] == tr]
        crowd = lambda e: e['cat'] == 'CROWDED'; fresh = lambda e: e['cat'] == 'FRESH'
        f1 = lambda S: mean_of(S, 'real', crowd) - mean_of(S, 'real', fresh); f2 = lambda S: mean_of(S, 'S1', crowd)
        out = {'n': len(R), 'cats': dict(collections.Counter(e['cat'] for e in R))}
        for c in ('CROWDED', 'FRESH'):
            S = [e for e in R if e['cat'] == c]
            if S: out[c] = {k: round(mean_of(S, k), 2) for k in ('real', 'flip', 'S1', 'mk15', 'mk30', 'speed5')} | {'n': len(S), 'wr': round(float(np.mean([e['real'] > 0 for e in S])), 3)}
        S2 = [e for e in R if e['count'] >= 2]
        if S2: out['CROWDED2_descriptive'] = {'n': len(S2), 'real': round(mean_of(S2, 'real'), 2), 'S1': round(mean_of(S2, 'S1'), 2), 'minus_fresh': round(mean_of(S2, 'real') - mean_of(R, 'real', fresh), 2)}
        out['pseudo_CROWDED_S1'] = round(mean_of(Pd, 'S1', crowd), 2); out['pseudo_n'] = dict(collections.Counter(e['cat'] for e in Pd))
        for name, fn, two in ((f'T1_{tr}', f1, tr == 'GBX'), (f'T2_{tr}' if tr == 'RTH' else 'T4_GBX', f2, tr == 'GBX')):
            if name == 'T1_GBX': name = 'T3_GBX'
            est = fn(R); bt = boot(R, fn, rng); se = float(bt.std())
            p = float(2 * min(np.mean(bt <= 0), np.mean(bt >= 0))) if two else float(np.mean(bt <= 0))
            hA = fn([e for e in R if e['date'] <= HALF_A_END]); hB = fn([e for e in R if e['date'] >= HALF_B_START])
            out[name] = {'est': round(est, 2), 'mde80': round((3.083 if two else 2.802) * se, 2), 'ci95': [round(float(np.percentile(bt, 2.5)), 2), round(float(np.percentile(bt, 97.5)), 2)],
                         'p': round(p, 4), 'halfA': round(hA, 2), 'halfB': round(hB, 2)}
            tests.append((tr, name, p))
        by_lv = collections.defaultdict(list)
        for e in R: by_lv[(e['level'], e['cat'])].append(e['real'])
        out['by_level_descriptive'] = {f'{a}|{b}': [len(v), round(float(np.mean(v)), 2)] for (a, b), v in sorted(by_lv.items())}
        res[tr] = out
    tests.sort(key=lambda x: x[2]); m = len(tests); prev = 0.0
    for k, (tr, name, p) in enumerate(tests):
        adj = min(1.0, max(prev, (m - k) * p)); prev = adj; res[tr][name]['holm_p'] = adj
    for tr in ('RTH', 'GBX'):
        for name in [k for k in res[tr] if k[:2] in ('T1', 'T2', 'T3', 'T4')]:
            x = res[tr][name]; same = (x['halfA'] > 0) == (x['halfB'] > 0) == (x['est'] > 0); crowd_pos = res[tr].get('CROWDED', {}).get('real', -1) > 0
            beats = (x['est'] > res[tr]['pseudo_CROWDED_S1']) if name[:2] in ('T2', 'T4') else True
            x['PASS'] = bool(x['holm_p'] < 0.10 and same and crowd_pos and beats and (x['est'] > 0 if name[:2] in ('T1', 'T2') else True))
    json.dump(ev, open(os.path.join(OUT, 'phase1_events.json'), 'w'))
    json.dump(res, open(os.path.join(OUT, 'phase1.json'), 'w'), indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)); print(json.dumps(res, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))


def unit_tests():
    lv = Level('X', 100.0); atr = 4.0   # tol 1, rearm 4
    assert lv.step(98, 95, 96, atr) == 0 and lv.armed and lv.side == -1          # below: resistance
    assert lv.step(99.5, 96, 97, atr) == 0 and lv.touching                      # touch band
    assert lv.step(98, 94, 95.5, atr) == 0 and lv.count == 1 and not lv.touching  # defended (close <= 96)
    assert lv.step(100, 96, 99, atr) == 0 and lv.touching
    assert lv.step(99, 95, 96, atr) == 0 and lv.count == 2
    assert lv.step(100.5, 97, 100.2, atr) == 0                                  # touching, not beyond tol
    assert lv.step(102, 100, 101.5, atr) == 1 and lv.done and lv.count == 2      # breach up, CROWDED
    lv2 = Level('Y', 100.0); lv2.step(103, 101.5, 102, 4.0); assert lv2.side == 1 and lv2.step(101, 98, 98.5, 4.0) == -1 and lv2.count == 0
    o = np.array([100., 100, 101, 102]); h = np.array([100., 101, 106.5, 103]); l = np.array([99., 99.5, 100.5, 101]); c = np.array([100., 100.5, 106, 102])
    assert sim(o, h, l, c, 1, 3, 1, 3.0, 6.0) == 6.0 * 2 - 2.0                    # target 106 hit at bar 2
    assert sim(o, h, l, c, 1, 3, -1, 3.0, 6.0) == -3.0 * 2 - 2.0                  # short stopped at 103 (bar 2 high)
    o2 = np.array([100., 100, 95]); h2 = np.array([100., 100.5, 96]); l2 = np.array([99., 99.8, 94]); c2 = np.array([100., 100, 95])
    assert sim(o2, h2, l2, c2, 1, 2, 1, 3.0, 6.0) == -5.0 * 2 - 2.0               # gap through the stop fills at the open (cv-030)
    a = atr15(np.arange(20.) + 2, np.arange(20.), np.arange(20.) + 1); assert np.isnan(a[13]) and abs(a[14] - 2.0) < 1e-12
    print('UNIT TESTS: ALL PASS')


def forward():
    assert os.environ.get('LOOK_ID') and os.environ.get('CL_STAGE') == 'forward'
    ev, lv_all = sessions(True); val = validate(lv_all); assert min(x['agree'] for x in val.values() if x['agree'] is not None) >= 0.95, val
    E = [e for e in ev if e['kind'] == 'real' and e['track'] == 'GBX']; rng = np.random.default_rng(SEED)
    for e in E: e['S1'] = (e['real'] - e['flip']) / 2.0
    D = [e for e in E if e['count'] >= 1]; F0 = [e for e in E if e['count'] == 0]
    f = lambda S: mean_of(S, 'S1', lambda e: e['count'] >= 1); bt = boot(E, f, rng); p = float(np.mean(bt <= 0))
    a = f([e for e in E if e['date'] <= HALF_A_END]); b = f([e for e in E if e['date'] >= HALF_B_START]); fade = mean_of(D, 'flip')
    res = {'look_id': int(os.environ['LOOK_ID']), 'validation': val, 'n_defended': len(D), 'n_fresh': len(F0), 'T4_S1': round(f(E), 2), 'p_one': round(p, 4), 'ci95': [round(float(np.percentile(bt, 2.5)), 2), round(float(np.percentile(bt, 97.5)), 2)],
           'mde80': round(2.802 * float(bt.std()), 2), 'before_10_11': a, 'after_10_12': b, 'defended_real': round(mean_of(D, 'real'), 2), 'defended_fade': round(fade, 2), 'fresh_real': round(mean_of(F0, 'real'), 2), 'fresh_fade': round(mean_of(F0, 'flip'), 2)}
    res['PASS'] = bool(p < 0.05 and a > 0 and b > 0 and fade < 0)
    json.dump(E, open(os.path.join(OUT, 'forward_events.json'), 'w')); json.dump(res, open(os.path.join(OUT, 'forward.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'test': unit_tests, 'phase0': phase0, 'phase1': phase1, 'forward': forward}[sys.argv[1]]()
