"""Descriptive follow-through of the TapeLens bar states (look ledger ids 1184 first run, 1185 re-run after the parity-review fixes; family tape_lens_bar_states, EXPLORE). Not an edge test.
Signed move over the next H bars of the same trade date, in ticks: continuation for TOOK / PULLED (sign of the bar's move), the defender's side for
ABSORBED (against the aggressor), absolute move for QUIET. Each state is set next to its comparison group so the nuance is visible:
  TOOK vs PULLED vs all big moves; ABSORBED vs all heavy one-sided bars that were not big moves; QUIET vs all bars.
Split RTH (09:30-16:00 ET) / Globex. Output: scratch/tape_state/followthrough.json and a printed table."""
import os, json, datetime, statistics as st
from zoneinfo import ZoneInfo
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'tape_state'); ET = ZoneInfo('America/New_York')
H = {'v500': 10, 'm5': 3}


def sess(b):
    t = datetime.datetime.fromtimestamp(b['t0'] / 1e6, ET); m = t.hour * 60 + t.minute
    return 'RTH' if 570 <= m < 960 else 'GLOBEX'


def summarize(vals, days):
    if not vals: return None
    pos = sum(1 for v in vals if v > 0); dpos = sum(1 for d, v in days.items() if sum(v) > 0)
    return {'n': len(vals), 'days': len(days), 'mean': round(st.mean(vals), 2), 'median': st.median(vals), 'pct_pos': round(100 * pos / len(vals), 1),
            'days_pos': dpos}


def main():
    C = json.load(open(os.path.join(OUT, 'classified.json')))
    res = {}
    for kind in ('v500', 'm5'):
        bars = C[kind]; h = H[kind]
        groups = {}
        def add(key, s, v, td): groups.setdefault((key, s), ([], {}))[0].append(v); groups[(key, s)][1].setdefault(td, []).append(v)
        for i, b in enumerate(bars):
            if i + h >= len(bars) or bars[i + h]['td'] != b['td'] or 'move' not in b: continue
            fwd = bars[i + h]['c'] - b['c']; s = sess(b); stt = b['st']; td = b['td']
            big = (b.get('MovePct') or 0) >= 80 and b['eff'] >= 0.5
            if big and b['move'] != 0:
                sg = 1 if b['move'] > 0 else -1
                add('ALL BIG MOVES', s, fwd * sg, td)
                if abs(stt) == 1: add('TOOK', s, fwd * sg, td)
                if abs(stt) == 2: add('PULLED', s, fwd * sg, td)
            heavy = (b.get('AggPct') or 0) >= 80 and not big and b['dfrac'] != 0
            if heavy:
                sg = -1 if b['dfrac'] > 0 else 1
                add('ALL HEAVY ONE-SIDED (not big)', s, fwd * sg, td)
                if abs(stt) == 3:
                    add('ABSORBED', s, fwd * sg, td)
                    add('ABSORBED refilled' if b.get('refilled') else 'ABSORBED not refilled', s, fwd * sg, td)
            add('ALL BARS |move|', s, abs(fwd), td)
            if stt == 4: add('QUIET |move|', s, abs(fwd), td)
        res[kind] = {f'{k} | {s}': summarize(v, d) for (k, s), (v, d) in sorted(groups.items())}
    json.dump(res, open(os.path.join(OUT, 'followthrough.json'), 'w'), indent=1)
    for kind, r in res.items():
        print(f'== {kind} (next {H[kind]} bars, ticks; + = continuation / defender side)')
        for k, v in r.items(): print(f'  {k:45s} {v}')


if __name__ == '__main__':
    main()
