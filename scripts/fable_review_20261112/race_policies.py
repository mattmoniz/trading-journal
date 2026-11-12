"""Prereg amendment A25 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; work plan step 9, frame 3, A3): risk cap / day stop / same-side cap against the account race
(intraday breach), on the active library (850 ACTIVE real rows) and the explore tell stream at measured delays (A22 arm A). Level chosen on the first half's DE-MEANED stream,
confirmed on the second half: adopted only if +5 points of P(pass) or more there. Uses scripts/lib/pass_race.race_intraday (one implementation, unit-tested).
Stages: count | run.   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/race_policies.py <stage>"""
import os, sys, re
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'lib')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fable_review_20261111'))
import pass_race as PR
from families import side as side_of
GRID = {'risk_cap': (0.05, 0.075, 0.10, 0.15, 0.20, 0.25, 0.35, 0.50), 'day_stop': (0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.50), 'side_cap': (1, 2, 3, 4)}
PATHS, HORIZON, SEED, ADOPT = 20000, 1500, 20261112, 0.05


def streams():
    d = pd.read_csv(os.path.join(ROOT, 'scratch', 'fable_review_20261111', 'real_rows.csv')); a = d[(d.origin_status == 'ACTIVE') & d.actual_pnl.notna()].copy()
    a['risk'] = (a.entry_zone_low - a.stop_level).abs() * 2.0; a['side'] = a.setup_type.map(side_of); a['key'] = pd.to_datetime(a.resolved_at, format='mixed'); a['date'] = a.trade_date
    lib = [(dt, dict(net=g.actual_pnl.values.astype(float), risk=g.risk.values, side=np.where(g.side.values == 0, 1, g.side.values))) for dt, g in a.sort_values('key').groupby('date')]
    t = pd.read_csv(os.path.join(ROOT, 'scratch', 'fable_review_20261112', 'tell_delayed_events.csv')).sort_values(['date', 'end_sec'])
    tell = [(dt, dict(net=g.A_net.values.astype(float), risk=g.risk.values * 2.0, side=g.dir.values.astype(int))) for dt, g in t.groupby('date')]
    return {'active library (850 ACTIVE real rows)': lib, 'explore tell at live delays (A22 arm A)': tell}

def halves(days):
    days = sorted(days, key=lambda x: x[0]); h = len(days) // 2; return [x[1] for x in days[:h]], [x[1] for x in days[h:]]

def fmt(r): return f"pass {r['p_pass']:.3f} bust {r['p_bust']:.3f} unres {r['p_unres']:.3f} median days {r['median_days'] if r['median_days'] is None else round(r['median_days'])} taken {r['take_share']:.2f}"

def count():
    for name, days in streams().items():
        h1, h2 = halves(days); n1 = sum(len(d['net']) for d in h1); n2 = sum(len(d['net']) for d in h2)
        print(f'{name}: days {len(days)} (first half {len(h1)}, {n1} trades; second half {len(h2)}, {n2} trades); risk dollars median {np.median(np.concatenate([d["risk"] for _, d in days])):.0f}')

def run():
    for name, days in streams().items():
        h1, h2 = halves(days); mu1 = np.concatenate([d['net'] for d in h1]).mean(); mu2 = np.concatenate([d['net'] for d in h2]).mean()
        print(f'\n=== {name}: first half {len(h1)} days (mean {mu1:+.2f} per trade), second half {len(h2)} days (mean {mu2:+.2f})')
        base = {(h, dm): PR.race_intraday(hd, None, PATHS, HORIZON, SEED, demean=m) for h, hd, mu in (('1', h1, mu1), ('2', h2, mu2)) for dm, m in (('as is', None), ('de-meaned', mu))}
        for (h, dm), r in base.items(): print(f'  take all, half {h}, {dm:9s}: {fmt(r)}')
        for kind, grid in GRID.items():
            print(f'  -- {kind}')
            res = {}
            for v in grid:
                for h, hd, mu in (('1', h1, mu1), ('2', h2, mu2)):
                    for dm, m in (('as is', None), ('de-meaned', mu)): res[(v, h, dm)] = PR.race_intraday(hd, (kind, v), PATHS, HORIZON, SEED, demean=m)
                print(f'    {v:6}: half 1 de-meaned {fmt(res[(v, "1", "de-meaned")])} | half 2 de-meaned pass {res[(v, "2", "de-meaned")]["p_pass"]:.3f} | as is: half 1 pass {res[(v, "1", "as is")]["p_pass"]:.3f}, half 2 pass {res[(v, "2", "as is")]["p_pass"]:.3f}')
            pick = max(grid, key=lambda v: res[(v, '1', 'de-meaned')]['p_pass']); g2 = res[(pick, '2', 'de-meaned')]['p_pass'] - base[('2', 'de-meaned')]['p_pass']; g2a = res[(pick, '2', 'as is')]['p_pass'] - base[('2', 'as is')]['p_pass']
            verdict = 'ADOPT (recommend to the user)' if g2 >= ADOPT else ('trading less of a loser (helps as is only)' if g2a >= ADOPT else 'not adopted')
            print(f'    CHOSEN on half 1 (de-meaned): {pick}; CONFIRM half 2: de-meaned {g2 * 100:+.1f} points of P(pass), as is {g2a * 100:+.1f} -> {verdict}')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'
    if st == 'count': count()
    elif st == 'run': run()
    else: raise SystemExit('stage: count | run')
