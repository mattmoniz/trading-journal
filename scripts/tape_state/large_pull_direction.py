"""Register row 440: do LARGE pulls (TapeLens large triangle) point the way price goes next? FROZEN prereg docs/TAPELENS_LARGE_PULL_DIRECTION_PREREG_20261210.md.
Raw forward move from the next bar's open to the close of bar i+H (H 5/10/20), in the pull direction; RTH and Globex apart; TEST 07-24..11-20, EXPLORE 11-23..12-09.
Logs the look BEFORE reading outcomes (hr-023). --dry-run prints event counts only. Writes scratch/tape_state/large_pull_direction.json.
Usage: scratch/.venv/bin/python scripts/tape_state/large_pull_direction.py [--dry-run]"""
import os, sys, json, subprocess, datetime
import numpy as np
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
ET = ZoneInfo('America/New_York'); OUT = os.path.join(ROOT, 'scratch', 'tape_state')
BASE_FROM, TEST_FROM, TEST_TO, EXPL_FROM, EXPL_TO = '2026-07-10', '2026-07-24', '2026-11-20', '2026-11-23', '2026-12-09'
FAMILY = 'tapelens_large_pull_direction_20261210'; HS = (5, 10, 20)
GROUPS = {'LARGE': lambda b: abs(b['st']) == 2 and b.get('pull_tier') == 3, 'MEDIUM': lambda b: abs(b['st']) == 2 and b.get('pull_tier') == 2,
          'SMALL': lambda b: abs(b['st']) == 2 and b.get('pull_tier') == 1, 'TOOK': lambda b: abs(b['st']) == 1}


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ depth {TEST_FROM}..{TEST_TO} (test) + {EXPL_FROM}..{EXPL_TO} (explore)', 'kind': 'EXPLORE', 'tests': 6,
            'label': 'Row 440 TapeLens LARGE pull -> direction (raw move H 5/10/20, RTH + Globex)', 'script': 'scripts/tape_state/large_pull_direction.py',
            'prereg': 'docs/TAPELENS_LARGE_PULL_DIRECTION_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def et_dt(us): return datetime.datetime.fromtimestamp(us / 1e6, ET)


def session(b):
    t = et_dt(b['t0']); m = t.hour * 60 + t.minute
    if 575 <= m <= 945: return 'RTH'
    if m >= 18 * 60 or m <= 9 * 60 + 25: return 'GLOBEX'
    return None


def events(bars):
    """(group, session, td, i, direction) for every classified event bar with a next bar in the same trade date."""
    out = []
    for i, b in enumerate(bars):
        if not b.get('st') or i + 1 >= len(bars) or bars[i + 1]['td'] != b['td'] or b.get('warm'): continue
        s = session(b)
        if s is None: continue
        for g, f in GROUPS.items():
            if f(b): out.append((g, s, b['td'], i, 1 if b['move'] > 0 else -1))
    return out


def fwd(bars, i, d, H, sess):
    td = bars[i]['td']; j = min(i + H, len(bars) - 1)
    while bars[j]['td'] != td: j -= 1
    if sess == 'RTH':
        t = et_dt(bars[i]['t0']); cut = int(datetime.datetime(t.year, t.month, t.day, 16, 0, 0, tzinfo=ET).timestamp() * 1e6)
        while j > i + 1 and bars[j]['t1'] > cut: j -= 1
    if j <= i: return None
    e = bars[i + 1]['o'] / 4
    seg = bars[i + 1:j + 1]
    mv = d * (bars[j]['c'] / 4 - e)
    best = max(d * (x['h'] / 4 - e) if d > 0 else d * (x['l'] / 4 - e) for x in seg)
    worst = min(d * (x['l'] / 4 - e) if d > 0 else d * (x['h'] / 4 - e) for x in seg)
    return mv, best, worst


def summarize(rows, days):
    if not rows: return {'n': 0}
    mv = np.array([r[0] for r in rows]); per = {}
    for r in rows: per.setdefault(r[3], []).append(r[0])
    dm = np.array([np.mean(per[d]) for d in days if d in per])
    se = float(dm.std(ddof=1) / np.sqrt(len(dm))) if len(dm) > 1 else float('nan')
    return {'n': len(rows), 'days': len(dm), 'mean_pts': round(float(mv.mean()), 2), 'median_pts': round(float(np.median(mv)), 2),
            'up_pct': round(100 * float((mv > 0).mean()), 1), 'day_mean_pts': round(float(dm.mean()), 2), 'day_ci90': [round(v, 2) for v in block_ci(dm)],
            't': round(float(dm.mean()) / se, 2) if se > 0 else None, 'days_pos': int((dm > 0).sum()),
            'best_pts': round(float(np.mean([r[1] for r in rows])), 2), 'worst_pts': round(float(np.mean([r[2] for r in rows])), 2)}


def main():
    all_days = store.trading_days(BASE_FROM, EXPL_TO)
    missing = [d for d in all_days if not os.path.exists(os.path.join(OUT, f'bars_{d}.json'))]
    if missing: raise SystemExit(f'replay missing for {missing}')
    dry = '--dry-run' in sys.argv
    look_id = None if dry else log_look()                  # BEFORE any outcome is read
    bars = states.classify(states.load(all_days, [])['v500'], 'v500')
    ev = events(bars)
    win = {'TEST': [d for d in all_days if TEST_FROM <= d <= TEST_TO], 'EXPLORE': [d for d in all_days if EXPL_FROM <= d <= EXPL_TO]}
    if dry:
        for w, days in win.items():
            for s in ('RTH', 'GLOBEX'):
                print(w, s, {g: sum(1 for e in ev if e[0] == g and e[1] == s and e[2] in set(days)) for g in GROUPS}, 'days', len(days))
        return
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_LARGE_PULL_DIRECTION_PREREG_20261210.md', 'cells': {}}
    for w, days in win.items():
        ds = set(days)
        for s in ('RTH', 'GLOBEX'):
            for g in GROUPS:
                for H in HS:
                    rows = []
                    for (gg, ss, td, i, d) in ev:
                        if gg != g or ss != s or td not in ds: continue
                        f = fwd(bars, i, d, H, s)
                        if f: rows.append((f[0], f[1], f[2], td))
                    res['cells'][f'{w}|{s}|{g}|H{H}'] = summarize(rows, days)
    json.dump(res, open(os.path.join(OUT, 'large_pull_direction.json'), 'w'), indent=1)
    print('look', look_id)
    for k, v in res['cells'].items():
        print(f"{k:28s} n {v['n']:5d} days {v.get('days',0):3d} mean {v.get('mean_pts')} daymean {v.get('day_mean_pts')} ci {v.get('day_ci90')} t {v.get('t')} up% {v.get('up_pct')} best {v.get('best_pts')} worst {v.get('worst_pts')}")


if __name__ == '__main__':
    main()
