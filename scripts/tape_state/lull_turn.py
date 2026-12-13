"""Register row 441 (EXPLORE): does a LULL (3+ consecutive 500-vol bars with Activity <= 25) mark a turn of the prior 60-minute run?
Prereg docs/TAPELENS_LULL_TURN_PREREG_20261210.md. Lull minus baseline (all non-lull bars, same prior-run definition), day-blocked CI.
Logs the look BEFORE reading outcomes (hr-023). Writes scratch/tape_state/lull_turn.json.
Usage: scratch/.venv/bin/python scripts/tape_state/lull_turn.py"""
import os, sys, json, subprocess, datetime
import numpy as np
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
ET = ZoneInfo('America/New_York'); OUT = os.path.join(ROOT, 'scratch', 'tape_state')
BASE_FROM, EXP_FROM, EXP_TO = '2026-07-10', '2026-07-24', '2026-12-09'
FAMILY = 'tapelens_lull_turn_20261210'; HS = (10, 20); LULL_ACT, LULL_N, PRIOR_MIN = 25, 3, 60


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 4,
            'label': 'Row 441 Activity lull -> turn of the prior 60-min run (explore)', 'script': 'scripts/tape_state/lull_turn.py',
            'prereg': 'docs/TAPELENS_LULL_TURN_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def et_dt(us): return datetime.datetime.fromtimestamp(us / 1e6, ET)


def session(b):
    t = et_dt(b['t0']); m = t.hour * 60 + t.minute
    if 575 <= m <= 945: return 'RTH'
    if m >= 18 * 60 or m <= 9 * 60 + 25: return 'GLOBEX'
    return None


def prior_move(bars, k, idx_by_td):
    """Close of bar k-1 minus the close of the last bar that ended at or before t0[k] - 60 min, same trade date."""
    td = bars[k]['td']; lo = idx_by_td[td][0]
    if k - 1 < lo: return None
    cut = bars[k]['t0'] - PRIOR_MIN * 60 * 1_000_000
    j = k - 1
    while j >= lo and bars[j]['t1'] > cut: j -= 1
    if j < lo: return None
    return (bars[k - 1]['c'] - bars[j]['c']) / 4


def fwd(bars, e, d, H, sess):
    td = bars[e]['td']; j = min(e + H, len(bars) - 1)
    while bars[j]['td'] != td: j -= 1
    if sess == 'RTH':
        t = et_dt(bars[e]['t0']); cut = int(datetime.datetime(t.year, t.month, t.day, 16, 0, tzinfo=ET).timestamp() * 1e6)
        while j > e + 1 and bars[j]['t1'] > cut: j -= 1
    if j <= e + 1: return None
    o = bars[e + 1]['o'] / 4
    return d * (bars[j]['c'] / 4 - o), abs(bars[j]['c'] / 4 - o)


def stat(vals_by_day, days):
    dm = np.array([np.mean(vals_by_day[d]) for d in days if vals_by_day.get(d)])
    if len(dm) < 3: return {'days': len(dm)}
    se = dm.std(ddof=1) / np.sqrt(len(dm))
    return {'days': len(dm), 'day_mean': round(float(dm.mean()), 2), 'ci90': [round(v, 2) for v in block_ci(dm)], 't': round(float(dm.mean() / se), 2) if se > 0 else None}


def main():
    all_days = store.trading_days(BASE_FROM, EXP_TO)
    missing = [d for d in all_days if not os.path.exists(os.path.join(OUT, f'bars_{d}.json'))]
    if missing: raise SystemExit(f'replay missing for {missing}')
    look_id = log_look()
    bars = states.classify(states.load(all_days, [])['v500'], 'v500')
    days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]; dset = set(days); half = days[len(days) // 2]
    idx_by_td = {}
    for i, b in enumerate(bars): idx_by_td.setdefault(b['td'], []).append(i)
    # lulls: runs of >= LULL_N consecutive bars (same trade date) with ActPct <= LULL_ACT
    in_lull = [False] * len(bars); events = []
    for td, idx in idx_by_td.items():
        if td not in dset: continue
        run = []
        for i in idx + [None]:
            ok = i is not None and bars[i].get('ActPct') is not None and bars[i]['ActPct'] <= LULL_ACT
            if ok: run.append(i); continue
            if len(run) >= LULL_N:
                for r in run: in_lull[r] = True
                events.append((run[0], run[-1]))
            run = []
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_LULL_TURN_PREREG_20261210.md', 'n_lulls': len(events), 'cells': {}}
    acc = {}   # key -> {day: [values]}
    def add(key, td, v): acc.setdefault(key, {}).setdefault(td, []).append(v)
    for s0, e in events:
        sess = session(bars[e]); pm = prior_move(bars, s0, idx_by_td)
        if sess is None or pm is None or pm == 0 or e + 1 >= len(bars) or bars[e + 1]['td'] != bars[e]['td']: continue
        d = 1 if pm > 0 else -1; td = bars[e]['td']
        for H in HS:
            f = fwd(bars, e, d, H, sess)
            if f is None: continue
            for tag in ('ALL', 'UP' if d > 0 else 'DOWN'):
                add(f'LULL|{sess}|{tag}|H{H}|dir', td, f[0]); add(f'LULL|{sess}|{tag}|H{H}|abs', td, f[1])
            add(f'LULL|{sess}|ALL|H{H}|prior', td, abs(pm))
    for i, b in enumerate(bars):
        if b['td'] not in dset or in_lull[i] or i + 1 >= len(bars) or bars[i + 1]['td'] != b['td']: continue
        sess = session(b)
        if sess is None: continue
        pm = prior_move(bars, i, idx_by_td)
        if pm is None or pm == 0: continue
        d = 1 if pm > 0 else -1
        for H in HS:
            f = fwd(bars, i - 1 if False else i, d, H, sess)
            if f is None: continue
            for tag in ('ALL', 'UP' if d > 0 else 'DOWN'):
                add(f'BASE|{sess}|{tag}|H{H}|dir', b['td'], f[0]); add(f'BASE|{sess}|{tag}|H{H}|abs', b['td'], f[1])
    for k, v in acc.items():
        res['cells'][k] = dict(stat(v, days), n=sum(len(x) for x in v.values()))
    # lull minus baseline, per day
    for sess in ('RTH', 'GLOBEX'):
        for tag in ('ALL', 'UP', 'DOWN'):
            for H in HS:
                for m in ('dir', 'abs'):
                    L = acc.get(f'LULL|{sess}|{tag}|H{H}|{m}', {}); B = acc.get(f'BASE|{sess}|{tag}|H{H}|{m}', {})
                    diff = {d: [np.mean(L[d]) - np.mean(B[d])] for d in days if L.get(d) and B.get(d)}
                    res['cells'][f'DIFF|{sess}|{tag}|H{H}|{m}'] = dict(stat(diff, days), first_half=stat({d: x for d, x in diff.items() if d < half}, [d for d in days if d < half]).get('day_mean'),
                                                                    second_half=stat({d: x for d, x in diff.items() if d >= half}, [d for d in days if d >= half]).get('day_mean'))
    json.dump(res, open(os.path.join(OUT, 'lull_turn.json'), 'w'), indent=1)
    print('look', look_id, 'lulls', len(events))
    for k in sorted(res['cells']):
        if k.startswith('DIFF') or '|ALL|' in k:
            print(f'{k:32s}', res['cells'][k])


if __name__ == '__main__':
    main()
