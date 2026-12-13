"""Register row 442 (EXPLORE): LONG lulls (mean Activity of the last W 500-vol bars <= C), Q1 = is the next 30/60-min range bigger than the same day's
other bars; Q2 = does Book Fuel during the lull (summed flow; secondary: change in bid10 - ask10) predict which side of the lull range breaks first within
60 min. Prereg docs/TAPELENS_LONG_LULL_BREAK_PREREG_20261210.md. Logs the look BEFORE reading outcomes (hr-023). Writes scratch/tape_state/long_lull.json.
Usage: scratch/.venv/bin/python scripts/tape_state/long_lull.py [--dry-run]"""
import os, sys, json, subprocess, datetime
import numpy as np
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
from lull_turn import session, prior_move, et_dt
ET = ZoneInfo('America/New_York'); OUT = os.path.join(ROOT, 'scratch', 'tape_state')
BASE_FROM, EXP_FROM, EXP_TO = '2026-07-10', '2026-07-24', '2026-12-09'
FAMILY = 'tapelens_long_lull_break_20261210'; MAIN = (15, 25); VARIANTS = [(w, c) for w in (10, 15, 20) for c in (25, 30)]; US = 1_000_000


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay + depth {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 4,
            'label': 'Row 442 long lull: next-range size (Q1) + Book Fuel break side (Q2), explore', 'script': 'scripts/tape_state/long_lull.py',
            'prereg': 'docs/TAPELENS_LONG_LULL_BREAK_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def in_window(b, sess):
    t = et_dt(b['t0']); m = t.hour * 60 + t.minute
    return (575 <= m <= 930) if sess == 'RTH' else True


def find_events(bars, idx_by_td, days, W, C):
    ev = []
    for td in days:
        idx = idx_by_td.get(td, []); armed = True
        for k, i in enumerate(idx):
            if k + 1 < W: continue
            win = idx[k - W + 1:k + 1]; sess = session(bars[i])
            if sess is None or any(session(bars[j]) != sess for j in win) or any(bars[j].get('ActPct') is None for j in win): continue
            m = np.mean([bars[j]['ActPct'] for j in win])
            if m > C: armed = True; continue
            if armed and in_window(bars[i], sess) and k + 1 < len(idx): ev.append((td, sess, win)); armed = False
    return ev


def fwd_range(bars, e, mins):
    """High-low range of the bars that start after bar e and end within `mins` minutes of the next bar's open (same trade date)."""
    td = bars[e]['td']; t0 = bars[e + 1]['t0']; end = t0 + mins * 60 * US; hi, lo = -1e18, 1e18; j = e + 1
    while j < len(bars) and bars[j]['td'] == td and bars[j]['t1'] <= end:
        hi = max(hi, bars[j]['h']); lo = min(lo, bars[j]['l']); j += 1
    return (hi - lo) / 4 if j > e + 1 else None


def break_side(bars, e, H, L, mins=60):
    td = bars[e]['td']; end = bars[e + 1]['t0'] + mins * 60 * US; j = e + 1; last = None
    while j < len(bars) and bars[j]['td'] == td and bars[j]['t1'] <= end:
        up, dn = bars[j]['h'] > H, bars[j]['l'] < L
        if up and dn: return 0, None
        if up: return 1, j
        if dn: return -1, j
        last = j; j += 1
    return None, last


def move60(bars, e, d, mins=60):
    td = bars[e]['td']; end = bars[e + 1]['t0'] + mins * 60 * US; j = e + 1; last = None
    while j < len(bars) and bars[j]['td'] == td and bars[j]['t1'] <= end: last = j; j += 1
    return None if last is None else d * (bars[last]['c'] - bars[e + 1]['o']) / 4


def stat(by_day, days, center=0.0):
    dm = np.array([np.mean(by_day[d]) - center for d in days if by_day.get(d)])
    if len(dm) < 3: return {'days': int(len(dm))}
    se = dm.std(ddof=1) / np.sqrt(len(dm))
    return {'days': int(len(dm)), 'day_mean': round(float(dm.mean()), 3), 'ci90': [round(v, 3) for v in block_ci(dm)], 't': round(float(dm.mean() / se), 2) if se > 0 else None}


def main():
    all_days = store.trading_days(BASE_FROM, EXP_TO)
    missing = [d for d in all_days if not os.path.exists(os.path.join(OUT, f'bars_{d}.json'))]
    if missing: raise SystemExit(f'replay missing for {missing}')
    dry = '--dry-run' in sys.argv
    look_id = None if dry else log_look()
    bars = states.classify(states.load(all_days, [])['v500'], 'v500')
    days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]; half = days[len(days) // 2]
    idx_by_td = {}
    for i, b in enumerate(bars): idx_by_td.setdefault(b['td'], []).append(i)
    if dry:
        for W, C in VARIANTS:
            ev = find_events(bars, idx_by_td, days, W, C)
            print(W, C, {s: sum(1 for e in ev if e[1] == s) for s in ('RTH', 'GLOBEX')})
        return
    # baseline ranges: every bar, per session and day
    base = {}
    for td in days:
        for i in idx_by_td[td]:
            s = session(bars[i])
            if s is None or not in_window(bars[i], s) or i + 1 >= len(bars) or bars[i + 1]['td'] != td: continue
            for mins in (30, 60):
                r = fwd_range(bars, i, mins)
                if r is not None: base.setdefault((s, mins, td), []).append(r)
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_LONG_LULL_BREAK_PREREG_20261210.md', 'cells': {}}
    for W, C in VARIANTS:
        ev = find_events(bars, idx_by_td, days, W, C); tag = f'W{W}C{C}'
        for s in ('RTH', 'GLOBEX'):
            q1 = {30: {}, 60: {}}; hit_flow, hit_bk, hit_prior, mv_flow, n_ev, n_broken = {}, {}, {}, {}, 0, 0
            for td, sess, win in ev:
                if sess != s: continue
                e = win[-1]; n_ev += 1
                for mins in (30, 60):
                    r = fwd_range(bars, e, mins); bl = base.get((s, mins, td))
                    if r is not None and bl: q1[mins].setdefault(td, []).append(r - float(np.mean(bl)))
                H = max(bars[j]['h'] for j in win); L = min(bars[j]['l'] for j in win)
                flow = sum(bars[j].get('flow', 0) or 0 for j in win)
                b0, b1 = bars[win[0]], bars[e]
                dbk = ((b1['bidK'] - b1['askK']) - (b0['bidK'] - b0['askK'])) if b0.get('bidK') is not None and b1.get('bidK') is not None else 0
                pm = prior_move(bars, win[0], idx_by_td)
                side, _ = break_side(bars, e, H, L)
                if flow != 0:
                    m = move60(bars, e, 1 if flow > 0 else -1)
                    if m is not None: mv_flow.setdefault(td, []).append(m)
                if side in (1, -1):
                    n_broken += 1
                    if flow != 0: hit_flow.setdefault(td, []).append(1.0 if (flow > 0) == (side > 0) else 0.0)
                    if dbk != 0: hit_bk.setdefault(td, []).append(1.0 if (dbk > 0) == (side > 0) else 0.0)
                    if pm: hit_prior.setdefault(td, []).append(1.0 if (pm > 0) == (side > 0) else 0.0)
            def halves(by):
                return [stat({d: v for d, v in by.items() if d < half}, [d for d in days if d < half], c).get('day_mean') for c in [0]] + \
                       [stat({d: v for d, v in by.items() if d >= half}, [d for d in days if d >= half]).get('day_mean')]
            cell = {'events': n_ev, 'broken_60m': n_broken,
                    'Q1_range30_minus_base': stat(q1[30], days), 'Q1_range60_minus_base': stat(q1[60], days), 'Q1_60_halves': halves(q1[60]),
                    'Q2_flow_hit_minus_50': stat(hit_flow, days, 0.5), 'Q2_flow_hit_halves': [round(x - 0.5, 3) if x is not None else None for x in halves(hit_flow)],
                    'Q2_book_change_hit_minus_50': stat(hit_bk, days, 0.5), 'Q2_flow_move60_pts': stat(mv_flow, days),
                    'prior_run_hit_minus_50': stat(hit_prior, days, 0.5)}
            res['cells'][f'{tag}|{s}'] = cell
    json.dump(res, open(os.path.join(OUT, 'long_lull.json'), 'w'), indent=1)
    print('look', look_id)
    for k, v in res['cells'].items(): print(k, json.dumps(v))


if __name__ == '__main__':
    main()
