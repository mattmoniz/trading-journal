"""Register row 443 (EXPLORE): the lull as a warning, the trade only after a confirmed direction. Prereg docs/TAPELENS_LULL_CONFIRM_TRADE_PREREG_20261210.md.
Rule A = break, hold (no close back past the box midpoint), new post-break extreme after a pause -> stop entry 1 tick beyond it, stop 1 tick past the pullback.
Rule B = 3 bars making new post-break extremes with no close back inside the box -> next open, stop 1 tick past the box midpoint.
Exit 60 min (RTH by 15:59:59) or stop on the tick store. Lull boxes vs ORDINARY boxes (mean Activity first entering 40-60) of matched height; opposite-side placebo.
Logs the look BEFORE reading outcomes (hr-023). Writes scratch/tape_state/lull_confirm_trade.json. Usage: scratch/.venv/bin/python scripts/tape_state/lull_confirm_trade.py [--dry-run]"""
import os, sys, json, subprocess, datetime
import numpy as np
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
from lull_turn import session, et_dt
from long_lull import find_events, in_window
from absorbed_trade import walk
ET = ZoneInfo('America/New_York'); OUT = os.path.join(ROOT, 'scratch', 'tape_state')
BASE_FROM, EXP_FROM, EXP_TO = '2026-07-10', '2026-07-24', '2026-12-09'
FAMILY = 'tapelens_lull_confirm_trade_20261210'; TICK = 0.25; PT_USD = 2.0; COMM = 2.0; US = 1_000_000; WS = (10, 15, 20)


def log_look():
    if '--audit' in sys.argv:
        look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 2,
                'label': 'Row 443 audit: Globex lull-confirm trades split by entry time (pre-open 08:00-09:29) and side; rerun saving trades', 'script': 'scripts/tape_state/lull_confirm_trade.py --audit',
                'prereg': 'docs/TAPELENS_LULL_CONFIRM_TRADE_PREREG_20261210.md', 'claimSlug': FAMILY}
        r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
        return r.stdout.strip().split('\n')[-1]
    look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 4,
            'label': 'Row 443 lull warning + confirmed-direction trade (rules A/B) vs ordinary boxes, explore', 'script': 'scripts/tape_state/lull_confirm_trade.py',
            'prereg': 'docs/TAPELENS_LULL_CONFIRM_TRADE_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def find_ctrl(bars, idx_by_td, days, W, lo=40, hi=60):
    ev = []
    for td in days:
        idx = idx_by_td.get(td, []); armed = True
        for k, i in enumerate(idx):
            if k + 1 < W: continue
            win = idx[k - W + 1:k + 1]; sess = session(bars[i])
            if sess is None or any(session(bars[j]) != sess for j in win) or any(bars[j].get('ActPct') is None for j in win): continue
            m = np.mean([bars[j]['ActPct'] for j in win])
            if not (lo <= m <= hi): armed = True; continue
            if armed and in_window(bars[i], sess) and k + 1 < len(idx): ev.append((td, sess, win)); armed = False
    return ev


def rth_cut(us):
    t = et_dt(us); return int(datetime.datetime(t.year, t.month, t.day, 15, 59, 59, tzinfo=ET).timestamp() * US)


def confirm(bars, e, H, L, rule, sess):
    """-> (side, kind, j, trigger_or_None, stop) for the first side to confirm within 90 min, else None. Prices in points."""
    M = (H + L) / 2; td = bars[e]['td']; end = bars[e]['t1'] + 90 * 60 * US
    if sess == 'RTH': end = min(end, rth_cut(bars[e]['t0']) - 10 * 60 * US)
    st = {s: {'broke': False, 'ext': None, 'pause': False, 'pb': None, 'n': 0, 'dead': False} for s in (1, -1)}
    j = e + 1
    while j < len(bars) and bars[j]['td'] == td and bars[j]['t1'] <= end:
        b = bars[j]; h, l, c = b['h'] / 4, b['l'] / 4, b['c'] / 4; hits = []
        for s in (1, -1):
            S = st[s]
            if S['dead']: continue
            far = h if s > 0 else l
            beyond = (lambda x: x > S['ext']) if s > 0 else (lambda x: x < S['ext'])
            if not S['broke']:
                if (s > 0 and h > H) or (s < 0 and l < L): S.update(broke=True, ext=far, n=1)
                continue
            if rule == 'A':
                if (s > 0 and c < M) or (s < 0 and c > M): S['dead'] = True; continue
                if not S['pause']:
                    if beyond(far): S['ext'] = far
                    else: S['pause'] = True; S['pb'] = l if s > 0 else h
                else:
                    if beyond(far): hits.append((s, 'A', j, S['ext'] + s * TICK, S['pb'] - s * TICK)); continue
                    S['pb'] = min(S['pb'], l) if s > 0 else max(S['pb'], h)
            else:
                if (s > 0 and c < H) or (s < 0 and c > L): S['dead'] = True; continue
                if beyond(far):
                    S['ext'] = far; S['n'] += 1
                    if S['n'] >= 3: hits.append((s, 'B', j, None, M - s * TICK))
        if len(hits) == 1: return hits[0]
        if len(hits) > 1: return None          # both sides confirm in one bar: ambiguous, skip
        j += 1
    return None


def trade(bars, ev_conf, ticks, sess):
    s, kind, j, trig, stop = ev_conf; td = bars[j]['td']; ts, px = ticks
    if kind == 'A':
        a = np.searchsorted(ts, bars[j]['t0'], 'left'); z = np.searchsorted(ts, bars[j]['t1'], 'right'); seg = px[a:z]
        k = np.nonzero(seg >= trig)[0] if s > 0 else np.nonzero(seg <= trig)[0]
        if not len(k): return None
        t_in = int(ts[a + k[0]]); raw = trig
    else:
        if j + 1 >= len(bars) or bars[j + 1]['td'] != td: return None
        t_in = bars[j + 1]['t0']; raw = bars[j + 1]['o'] / 4
    fill = raw + s * TICK
    if (s > 0 and fill <= stop) or (s < 0 and fill >= stop): return None
    t_out = t_in + 60 * 60 * US
    if sess == 'RTH': t_out = min(t_out, rth_cut(t_in))
    ex, how = walk(ticks, t_in, t_out, fill, stop, s)
    dist = abs(fill - stop); fill_o = raw - s * TICK; stop_o = fill_o + s * dist
    ex_o, _ = walk(ticks, t_in, t_out, fill_o, stop_o, -s)
    pts = s * (ex - fill)
    return {'td': td, 'side': s, 'usd': round(pts * PT_USD - COMM, 2), 'usd_other': round(-s * (ex_o - fill_o) * PT_USD - COMM, 2), 'how': how, 'risk_pts': round(dist, 2)}


def day_stat(rows, days, key='usd'):
    per = {}
    for r in rows: per.setdefault(r['td'], []).append(r[key])
    dm = np.array([np.mean(per[d]) for d in days if d in per])
    if len(dm) < 3: return {'days': int(len(dm))}
    se = dm.std(ddof=1) / np.sqrt(len(dm))
    return {'days': int(len(dm)), 'day_mean': round(float(dm.mean()), 2), 'ci90': [round(v, 2) for v in block_ci(dm)], 't': round(float(dm.mean() / se), 2) if se > 0 else None}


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
    jobs = []   # (W, group, sess, td, e, H, L, height, rule, conf)
    for W in WS:
        for grp, ev in (('LULL', find_events(bars, idx_by_td, days, W, 25)), ('CTRL', find_ctrl(bars, idx_by_td, days, W))):
            for td, sess, win in ev:
                e = win[-1]; H = max(bars[j]['h'] for j in win) / 4; L = min(bars[j]['l'] for j in win) / 4
                if H - L < 2 * TICK: continue
                for rule in ('A', 'B'):
                    c = confirm(bars, e, H, L, rule, sess)
                    jobs.append((W, grp, sess, td, e, H, L, H - L, rule, c))
    if dry:
        for W in WS:
            for grp in ('LULL', 'CTRL'):
                for sess in ('RTH', 'GLOBEX'):
                    sub = [j for j in jobs if j[0] == W and j[1] == grp and j[2] == sess]
                    print(W, grp, sess, {r: (sum(1 for j in sub if j[8] == r), sum(1 for j in sub if j[8] == r and j[9])) for r in 'AB'},
                          'median height', round(float(np.median([j[7] for j in sub])), 2) if sub else None)
        return
    results = []
    by_td = {}
    for jb in jobs:
        if jb[9]: by_td.setdefault(jb[3], []).append(jb)
    for td in sorted(by_td):
        s = store.load_session(td); ticks = (s['ts_us'].to_numpy(), s['price'].to_numpy())
        for jb in by_td[td]:
            t = trade(bars, jb[9], ticks, jb[2])
            if t: t.update(W=jb[0], grp=jb[1], sess=jb[2], rule=jb[8], height=jb[7], entry_et=et_dt(bars[jb[9][2]]['t1']).strftime('%H:%M')); results.append(t)
        del s, ticks
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_LULL_CONFIRM_TRADE_PREREG_20261210.md', 'cells': {}}
    for W in WS:
        for sess in ('RTH', 'GLOBEX'):
            for rule in 'AB':
                lull = [r for r in results if r['W'] == W and r['sess'] == sess and r['rule'] == rule and r['grp'] == 'LULL']
                ctrl = [r for r in results if r['W'] == W and r['sess'] == sess and r['rule'] == rule and r['grp'] == 'CTRL']
                if not lull: continue
                q = np.quantile([r['height'] for r in lull], [0.1, 1 / 3, 2 / 3, 0.9])
                ctrl_m = [r for r in ctrl if q[0] <= r['height'] <= q[3]]
                lpd = {}; cpd = {}
                for r in lull: lpd.setdefault(r['td'], []).append(r['usd'])
                for r in ctrl_m: cpd.setdefault(r['td'], []).append(r['usd'])
                diff = [{'td': d, 'usd': float(np.mean(lpd[d]) - np.mean(cpd[d]))} for d in days if d in lpd and d in cpd]
                usd = np.array([r['usd'] for r in lull]); oth = np.array([r['usd_other'] for r in lull]); rng = np.random.default_rng(0)
                draws = np.array([np.where(rng.random(len(usd)) < 0.5, usd, oth).mean() for _ in range(1000)])
                bands = []
                for lo_, hi_ in ((q[0], q[1]), (q[1], q[2]), (q[2], q[3])):
                    lb = [r['usd'] for r in lull if lo_ <= r['height'] <= hi_]; cb = [r['usd'] for r in ctrl if lo_ <= r['height'] <= hi_]
                    bands.append({'height_pts': [round(float(lo_), 2), round(float(hi_), 2)], 'lull_n': len(lb), 'lull_usd': round(float(np.mean(lb)), 2) if lb else None,
                                  'ctrl_n': len(cb), 'ctrl_usd': round(float(np.mean(cb)), 2) if cb else None})
                res['cells'][f'W{W}|{sess}|{rule}'] = {
                    'lull_n': len(lull), 'lull_usd_per_trade': round(float(usd.mean()), 2), 'lull_win_pct': round(100 * float((usd > 0).mean()), 1),
                    'lull_stopped_pct': round(100 * sum(1 for r in lull if r['how'] == 'STOP') / len(lull), 1), 'lull_avg_risk_pts': round(float(np.mean([r['risk_pts'] for r in lull])), 2),
                    'lull_day': day_stat(lull, days), 'lull_day_halves': [day_stat([r for r in lull if r['td'] < half], [d for d in days if d < half]).get('day_mean'),
                                                                        day_stat([r for r in lull if r['td'] >= half], [d for d in days if d >= half]).get('day_mean')],
                    'placebo_beaten_pct': round(100 * float((usd.mean() > draws).mean()), 1),
                    'ctrl_n_matched': len(ctrl_m), 'ctrl_usd_per_trade': round(float(np.mean([r['usd'] for r in ctrl_m])), 2) if ctrl_m else None,
                    'lull_minus_ctrl_day': day_stat(diff, days), 'height_bands': bands}
    json.dump(res, open(os.path.join(OUT, 'lull_confirm_trade.json'), 'w'), indent=1)
    json.dump(results, open(os.path.join(OUT, 'lull_confirm_trades.json'), 'w'))
    print('look', look_id)
    for k, v in res['cells'].items():
        print(k, {x: v[x] for x in ('lull_n', 'lull_usd_per_trade', 'lull_win_pct', 'lull_stopped_pct', 'lull_avg_risk_pts', 'lull_day', 'lull_day_halves', 'placebo_beaten_pct', 'ctrl_n_matched', 'ctrl_usd_per_trade', 'lull_minus_ctrl_day')})


if __name__ == '__main__':
    main()
