"""Register row 444 (EXPLORE): turn signs only where the market turned before. Prereg docs/TAPELENS_PIVOT_TURN_PREREG_20261210.md.
Pivots = 10-bar swing highs/lows (usable 10 bars later) from this and the previous 2 trade dates; zone = pivot +- 0.25 x ATR20 (500-vol bars).
Touch episode at a prior high (resistance) / low (support); signs: EXH (bar into the zone, range >= mean + 2 sd of the last 100 bars) then FLIP
(opposite-sign delta, one-sidedness >= 50th pct, 1-5 bars later); LULL (5 bars mean Activity <= 25); NONE control (no sign by the 3rd bar).
Trade away from the zone at the next open, stop 1 tick beyond the episode's extreme, 60-min exit, MNQ costs; opposite-side placebo.
Logs the look BEFORE reading outcomes (hr-023). Usage: scratch/.venv/bin/python scripts/tape_state/pivot_turn.py [--dry-run]"""
import os, sys, json, subprocess, datetime, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
from lull_turn import session, et_dt
from lull_confirm_trade import rth_cut, day_stat
from absorbed_trade import walk
OUT = os.path.join(ROOT, 'scratch', 'tape_state')
BASE_FROM, EXP_FROM, EXP_TO = '2026-07-10', '2026-07-24', '2026-12-09'
FAMILY = 'tapelens_pivot_turn_20261210'; TICK = 0.25; US = 1_000_000; NPIV = 10; EP_BARS = 10; COOL_MIN = 30


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 4,
            'label': 'Row 444 turn signs (EXH+FLIP, LULL) at prior pivots vs no-sign touches, by defended count', 'script': 'scripts/tape_state/pivot_turn.py',
            'prereg': 'docs/TAPELENS_PIVOT_TURN_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def arrays(bars):
    n = len(bars); A = {'n': n}
    A['H'] = np.array([b['h'] for b in bars], float) / 4; A['L'] = np.array([b['l'] for b in bars], float) / 4
    A['O'] = np.array([b['o'] for b in bars], float) / 4; A['C'] = np.array([b['c'] for b in bars], float) / 4
    A['D'] = np.array([b['buy'] - b['sell'] for b in bars], float); A['RNG'] = A['H'] - A['L']
    A['TD'] = [b['td'] for b in bars]; tds = sorted(set(A['TD'])); A['td_rank'] = {d: k for k, d in enumerate(tds)}
    TR = np.empty(n); TR[0] = A['RNG'][0]; H, L, C, TD = A['H'], A['L'], A['C'], A['TD']
    for i in range(1, n): TR[i] = max(H[i], C[i - 1]) - min(L[i], C[i - 1]) if TD[i] == TD[i - 1] else A['RNG'][i]
    A['TR'] = TR
    return A


def iter_episodes(bars, days, A=None):
    """Touch episodes of prior swing pivots (row 444 definitions). Yields dicts: t (1 resistance / -1 support), P, k, B, i, ep (bar indexes), sess, piv (p index)."""
    A = A or arrays(bars); n = A['n']; H, L, TD, TR, td_rank = A['H'], A['L'], A['TD'], A['TR'], A['td_rank']
    piv = {1: [], -1: []}   # type -> list of (confirm_index, p, price, td_rank), confirmed at p + NPIV (same trade date for the whole window)
    for p in range(NPIV, n - NPIV):
        if TD[p - NPIV] != TD[p] or TD[p + NPIV] != TD[p]: continue
        if H[p] > H[p - NPIV:p].max() and H[p] >= H[p + 1:p + NPIV + 1].max(): piv[1].append((p + NPIV, p, H[p], td_rank[TD[p]]))
        if L[p] < L[p - NPIV:p].min() and L[p] <= L[p + 1:p + NPIV + 1].min(): piv[-1].append((p + NPIV, p, L[p], td_rank[TD[p]]))
    dset = set(days); cool = []   # cool: (type, price, until_us)
    ptr = {1: 0, -1: 0}; active = {1: [], -1: []}
    for i in range(1, n):
        if TD[i] not in dset or TD[i - 1] != TD[i]: continue
        sess = session(bars[i])
        if sess is None: continue
        for t in (1, -1):
            while ptr[t] < len(piv[t]) and piv[t][ptr[t]][0] < i: active[t].append(piv[t][ptr[t]]); ptr[t] += 1
            active[t] = [x for x in active[t] if td_rank[TD[i]] - x[3] <= 2]
        a = max(0, i - 20); atr = TR[a:i].mean() if i > a else TR[i]; B = 0.25 * atr
        t_us = bars[i]['t0']; cool = [c for c in cool if c[2] > t_us]
        for t in (1, -1):   # 1 = resistance (prior highs, short turn), -1 = support (prior lows, long turn)
            if t == 1: cands = [x for x in active[1] if H[i - 1] < x[2] - B <= H[i]]
            else: cands = [x for x in active[-1] if L[i - 1] > x[2] + B >= L[i]]
            if not cands: continue
            pv = min(cands, key=lambda x: x[2]) if t == 1 else max(cands, key=lambda x: x[2]); P = pv[2]
            if any(c[0] == t and abs(c[1] - P) <= B for c in cool): continue
            k = sum(1 for x in active[t] if abs(x[2] - P) <= B)
            ep = []   # episode bars: i .. i+EP_BARS-1 while within 2B of P and same trade date
            for j in range(i, min(n, i + EP_BARS)):
                if TD[j] != TD[i]: break
                if (t == 1 and (L[j] < P - 2 * B or H[j] > P + 2 * B)) or (t == -1 and (H[j] > P + 2 * B or L[j] < P - 2 * B)):
                    if j > i: break
                ep.append(j)
            cool.append((t, P, t_us + COOL_MIN * 60 * US))
            yield {'t': t, 'P': P, 'k': k, 'B': B, 'i': i, 'ep': ep, 'sess': sess, 'piv': pv[1], 'atr': atr}


def exh_flip(bars, A, ep, t, i):
    """Index of the FLIP bar completing EXH then FLIP inside the episode, else None (row 444 rule)."""
    n, RNG, C, O, D, TD = A['n'], A['RNG'], A['C'], A['O'], A['D'], A['TD']
    for j in ep:
        lo = max(0, j - 100); mu, sd = RNG[lo:j].mean(), RNG[lo:j].std()
        into = (C[j] > O[j]) if t == 1 else (C[j] < O[j])
        if into and RNG[j] >= mu + 2 * sd and D[j] != 0:
            for f in range(j + 1, min(n, j + 6)):
                if TD[f] != TD[i]: break
                if np.sign(D[f]) == -np.sign(D[j]) and (bars[f].get('AggPct') or 0) >= 50: return f, j
    return None, None


def build_events(bars, days):
    A = arrays(bars); RNG, H, L, TD = A['RNG'], A['H'], A['L'], A['TD']; events = []
    for E in iter_episodes(bars, days, A):
        t, P, k, B, i, ep, sess = E['t'], E['P'], E['k'], E['B'], E['i'], E['ep'], E['sess']; sig = {}
        f, _ = exh_flip(bars, A, ep, t, i)
        if f is not None: sig['EXH+FLIP'] = f
        for q in range(len(ep) - 4):   # LULL: 5 consecutive bars mean Activity <= 25
            w = ep[q:q + 5]; acts = [bars[x].get('ActPct') for x in w]
            if None not in acts and np.mean(acts) <= 25: sig['LULL'] = w[-1]; break
        first3 = ep[:3]
        if len(first3) == 3 and not any(x in first3 for x in [v for v in sig.values()]) and \
           not any(RNG[x] >= RNG[max(0, x - 100):x].mean() + 2 * RNG[max(0, x - 100):x].std() for x in first3):
            sig['NONE'] = first3[-1]
        for g, done in sig.items():
            ext = H[i:done + 1].max() if t == 1 else L[i:done + 1].min()
            events.append({'grp': g, 'type': t, 'side': -t, 'sess': sess, 'td': TD[i], 'k': k, 'P': P, 'done': done, 'stop': ext + t * TICK, 'band': B})
    return events


def main():
    all_days = store.trading_days(BASE_FROM, EXP_TO)
    missing = [d for d in all_days if not os.path.exists(os.path.join(OUT, f'bars_{d}.json'))]
    if missing: raise SystemExit(f'replay missing for {missing}')
    dry = '--dry-run' in sys.argv
    look_id = None if dry else log_look()
    bars = states.classify(states.load(all_days, [])['v500'], 'v500')
    days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]; half = days[len(days) // 2]
    ev = build_events(bars, days)
    if dry:
        c = collections.Counter((e['sess'], e['grp'], '2+' if e['k'] >= 2 else '1') for e in ev)
        for k in sorted(c): print(k, c[k], 'per day', round(c[k] / len(days), 2))
        return
    results = []; busy = collections.defaultdict(lambda: -1)
    by_td = collections.defaultdict(list)
    for e in ev: by_td[e['td']].append(e)
    for td in sorted(by_td):
        s = store.load_session(td); ticks = (s['ts_us'].to_numpy(), s['price'].to_numpy())
        for e in sorted(by_td[td], key=lambda x: x['done']):
            d = e['done']
            if d + 1 >= len(bars) or bars[d + 1]['td'] != td: continue
            t_in = bars[d + 1]['t0']
            if t_in <= busy[(e['grp'], e['sess'])]: continue
            raw = bars[d + 1]['o'] / 4; side = e['side']; fill = raw + side * TICK; stop = e['stop']
            if (side < 0 and fill >= stop) or (side > 0 and fill <= stop): continue
            t_out = t_in + 60 * 60 * US
            if e['sess'] == 'RTH': t_out = min(t_out, rth_cut(t_in))
            ex, how = walk(ticks, t_in, t_out, fill, stop, side)
            dist = abs(fill - stop); fo = raw - side * TICK; so = fo + side * dist
            exo, _ = walk(ticks, t_in, t_out, fo, so, -side)
            results.append(dict(e, usd=round(side * (ex - fill) * 2 - 2, 2), usd_other=round(-side * (exo - fo) * 2 - 2, 2), how=how, risk=round(dist, 2)))
            busy[(e['grp'], e['sess'])] = t_out
        del s, ticks
    json.dump(results, open(os.path.join(OUT, 'pivot_turn_trades.json'), 'w'))
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_PIVOT_TURN_PREREG_20261210.md', 'cells': {}}
    for sess in ('RTH', 'GLOBEX'):
        for g in ('EXH+FLIP', 'LULL', 'NONE'):
            for kk in ('ALL', '1', '2+'):
                rs = [r for r in results if r['sess'] == sess and r['grp'] == g and (kk == 'ALL' or (kk == '2+') == (r['k'] >= 2))]
                if not rs: continue
                u = np.array([r['usd'] for r in rs]); o = np.array([r['usd_other'] for r in rs]); rng = np.random.default_rng(0)
                draws = np.array([np.where(rng.random(len(u)) < 0.5, u, o).mean() for _ in range(1000)])
                res['cells'][f'{sess}|{g}|{kk}'] = {'n': len(rs), 'per_day': round(len(rs) / len(days), 2), 'usd': round(float(u.mean()), 2), 'win': round(100 * float((u > 0).mean()), 1),
                    'stopped': round(100 * sum(r['how'] == 'STOP' for r in rs) / len(rs), 1), 'risk': round(float(np.mean([r['risk'] for r in rs])), 2),
                    'day': day_stat(rs, days), 'halves': [day_stat([r for r in rs if r['td'] < half], [d for d in days if d < half]).get('day_mean'),
                                                        day_stat([r for r in rs if r['td'] >= half], [d for d in days if d >= half]).get('day_mean')],
                    'placebo_beaten': round(100 * float((u.mean() > draws).mean()), 1)}
        for g in ('EXH+FLIP', 'LULL'):
            a = collections.defaultdict(list); b = collections.defaultdict(list)
            for r in results:
                if r['sess'] == sess and r['grp'] == g: a[r['td']].append(r['usd'])
                if r['sess'] == sess and r['grp'] == 'NONE': b[r['td']].append(r['usd'])
            diff = [{'td': d, 'usd': float(np.mean(a[d]) - np.mean(b[d]))} for d in days if a.get(d) and b.get(d)]
            res['cells'][f'{sess}|{g}_minus_NONE'] = day_stat(diff, days)
    json.dump(res, open(os.path.join(OUT, 'pivot_turn.json'), 'w'), indent=1)
    print('look', look_id)
    for k, v in res['cells'].items(): print(k, v)


if __name__ == '__main__':
    main()
