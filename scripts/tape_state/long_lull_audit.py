"""Row 442 audit (look logged first): does Book Fuel flow predict the break side BEYOND where price sits inside the lull range?
Flow during an up-drifting lull is partly mechanical (asks in the old window disappear as price rises), and a close near the top is nearer the
high, so it breaks up first more often. Control: position of the lull's last close in its range; flow scored within position thirds and when flow
disagrees with the nearer side. Usage: scratch/.venv/bin/python scripts/tape_state/long_lull_audit.py"""
import os, sys, json, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import states, store
from long_lull import find_events, break_side, stat, VARIANTS, BASE_FROM, EXP_FROM, EXP_TO, OUT, FAMILY

look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay + depth {EXP_FROM}..{EXP_TO} (explore)', 'kind': 'EXPLORE', 'tests': 2,
        'label': 'Row 442 audit: Book Fuel flow vs position-in-range control for the break side', 'script': 'scripts/tape_state/long_lull_audit.py',
        'prereg': 'docs/TAPELENS_LONG_LULL_BREAK_PREREG_20261210.md', 'claimSlug': FAMILY}
look_id = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
all_days = store.trading_days(BASE_FROM, EXP_TO)
bars = states.classify(states.load(all_days, [])['v500'], 'v500')
days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]
idx_by_td = {}
for i, b in enumerate(bars): idx_by_td.setdefault(b['td'], []).append(i)
out = {'look_id': look_id, 'cells': {}}
print('look', look_id)
for W, C in VARIANTS:
    ev = find_events(bars, idx_by_td, days, W, C)
    for s in ('RTH', 'GLOBEX'):
        near, flow_all, disagree, thirds = {}, {}, {}, {0: {}, 1: {}, 2: {}}
        for td, sess, win in ev:
            if sess != s: continue
            e = win[-1]; H = max(bars[j]['h'] for j in win); L = min(bars[j]['l'] for j in win)
            if H <= L: continue
            side, _ = break_side(bars, e, H, L)
            if side not in (1, -1): continue
            pos = (bars[e]['c'] - L) / (H - L); ns = 1 if pos >= 0.5 else -1
            flow = sum(bars[j].get('flow', 0) or 0 for j in win)
            near.setdefault(td, []).append(1.0 if ns == side else 0.0)
            if flow == 0: continue
            fs = 1 if flow > 0 else -1; hit = 1.0 if fs == side else 0.0
            flow_all.setdefault(td, []).append(hit)
            thirds[min(2, int(pos * 3))].setdefault(td, []).append(hit)
            if fs != ns: disagree.setdefault(td, []).append(hit)
        cell = {'nearer_side_hit_minus_50': stat(near, days, 0.5), 'flow_hit_minus_50': stat(flow_all, days, 0.5),
                'flow_when_disagrees_with_nearer_side_minus_50': dict(stat(disagree, days, 0.5), n=sum(len(v) for v in disagree.values())),
                'flow_by_position_third_minus_50': [dict(stat(thirds[k], days, 0.5), n=sum(len(v) for v in thirds[k].values())) for k in (0, 1, 2)]}
        out['cells'][f'W{W}C{C}|{s}'] = cell
        f = lambda c: (c.get('day_mean'), c.get('t'))
        print(f'W{W}C{C}|{s:6s} nearer {f(cell["nearer_side_hit_minus_50"])} flow {f(cell["flow_hit_minus_50"])} flow-vs-nearer-disagree {f(cell["flow_when_disagrees_with_nearer_side_minus_50"])} n {cell["flow_when_disagrees_with_nearer_side_minus_50"]["n"]} thirds {[f(x) for x in cell["flow_by_position_third_minus_50"]]}')
json.dump(out, open(os.path.join(OUT, 'long_lull_audit.json'), 'w'), indent=1)
