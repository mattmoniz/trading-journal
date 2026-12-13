"""Export classified TapeLens bars (scripts/tape_state/states.py) + the descriptive follow-through (followthrough.py, look 1185) for the visual page
scratch/tape_state/view/index.html. Output: scratch/tape_state/view/data.json
Per bar (compact array): [t (unix s, bar start), o, h, l, c (points), state, act%, agg%, depth%, flow, bidK, askK, refill ask px|null, refill bid px|null, refilled 1/0/null, seconds, pull share|null, delta frac]"""
import os, json, datetime
from collections import Counter
from zoneinfo import ZoneInfo
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'tape_state'); ET = ZoneInfo('America/New_York')
r1 = lambda v: None if v is None else round(v, 1)


def row(b):
    p = lambda t: None if t is None else t / 4
    return [b['t0'] // 1_000_000, p(b['o']), p(b['h']), p(b['l']), p(b['c']), b['st'], r1(b.get('ActPct')), r1(b.get('AggPct')), r1(b.get('DepthPct')),
            b.get('flow'), b.get('bidK'), b.get('askK'), p(b.get('markA')), p(b.get('markB')),
            None if b.get('refilled') is None else int(b['refilled']), round((b['t1'] - b['t0']) / 1e6 + 1, 1), b.get('pull_share'), b.get('dfrac')]


def main():
    C = json.load(open(os.path.join(OUT, 'classified.json')))
    F = json.load(open(os.path.join(OUT, 'followthrough.json')))
    days = {}
    for kind in ('v500', 'm5'):
        for b in C[kind]:
            days.setdefault(b['td'], {'v500': [], 'm5': []})[kind].append(row(b))
    counts = {k: dict(Counter(b['st'] for b in C[k])) for k in ('v500', 'm5')}
    out = {'dates': sorted(days), 'days': days, 'counts': counts, 'follow': F, 'P': C['P'], 'look_id': 1185,
           'built': datetime.datetime.now(ET).strftime('%Y-%m-%d %H:%M ET')}
    os.makedirs(os.path.join(OUT, 'view'), exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'view', 'data.json'), 'w'), separators=(',', ':'))
    print('dates', out['dates'], 'bytes', os.path.getsize(os.path.join(OUT, 'view', 'data.json')))


if __name__ == '__main__':
    main()
