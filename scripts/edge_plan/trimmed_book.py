#!/usr/bin/env python3
"""Row 570 (docs/TRIMMED_BOOK_PREREG_20261214.md): every subset of the five index seats in row 509's 50K race, QUARTER and FRESH haircuts. Described, 0 counted tests.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/trimmed_book.py"""
import itertools, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import seat_book_today as SB  # noqa: E402
import seat_book_gap as SG  # noqa: E402
CB = SB.CB
FAMILY = CLAIM = 'trimmed_book_20261214'; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'trimmed_book')
FRESH = dict(nb=0.19, so=0.0, vcc=0.25, oob=0.25, gap=0.25)   # frozen in the prereg
SEATS = ('nb', 'so', 'vcc', 'oob', 'gap')


def cut(x, k):
    x = np.asarray(x, float); return x - (1.0 - k) * x.mean()


def book(ser, keep):
    s = {k: ser[k].copy() for k in keep}
    if 'gap' in keep:
        on = ser['_on']
        for k in ('so', 'oob'):
            if k in s: s[k] = np.where(on, 0.0, s[k])
    meas = sum(s.values()); q = sum(cut(v, 0.25) for v in s.values()); f = sum(cut(v, FRESH[k]) for k, v in s.items())
    st = CB.series_stats(meas)
    return dict(keep='+'.join(keep), mean=st['mean'], sd=st['sd'], worst=st['worst'], fall=st['fall'], fresh_mean=float(f.mean()),
                race_measured=CB.run_race(meas), race_quarter=CB.run_race(q), race_fresh=CB.run_race(f))


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script='scripts/edge_plan/trimmed_book.py', prereg='docs/TRIMMED_BOOK_PREREG_20261214.md', claimSlug=CLAIM,
                            ref=f'{FAMILY}_run', dataWindow='NQ 2016-10-10..2025-05-05 (row 509 saved sessions + row 565 gap trades; in-sample, already opened)', label='Row 570: every subset of the five index seats in the 50K race, quarter and fresh haircuts (described)'))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    S = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet')); now = float(json.load(open(os.path.join(SB.OUT, 'result.json')))['now'])
    G = SG.gap_points(); G = G[G.day.isin(set(pd.DatetimeIndex(S.day)))].set_index('day')
    gap = pd.Series(SB.usd_of(G.pts.to_numpy(float), G.adr.to_numpy(float), now), index=G.index).reindex(pd.DatetimeIndex(S.day)).fillna(0.0).to_numpy()
    ser = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SB.SEATS}; ser['gap'] = gap; ser['_on'] = pd.DatetimeIndex(S.day).isin(G.index)
    # gate: the five-seat book equals row 565's as-built book
    r565 = json.load(open(os.path.join(SG.OUT, 'result.json')))['books']['ALL4 + gap, busy hold (as built)']
    full = book(ser, SEATS); ok = abs(full['mean'] - r565['mean']) < 1e-6 and list(full['race_quarter']) == list(r565['race_quarter'])
    print('GATE five-seat book = row 565 as built:', 'PASS' if ok else 'FAIL', full['mean'], r565['mean']); assert ok
    rows = [book(ser, list(c)) for n in range(1, 6) for c in itertools.combinations(SEATS, n)]
    rows.sort(key=lambda r: r['race_fresh'][0] - r['race_fresh'][1], reverse=True)
    f = lambda x: f'{x[0]:.1%}/{x[1]:.1%}'
    print(f"{'seats':22s} {'$/sess':>7s} {'sd':>5s} {'fall':>6s} | pass/fail measured  quarter  FRESH ($/sess fresh)")
    for r in rows:
        print(f"{r['keep']:22s} {r['mean']:+7.2f} {r['sd']:5.0f} {r['fall']:6.0f} | {f(r['race_measured']):>13s} {f(r['race_quarter']):>13s} {f(r['race_fresh']):>13s} ({r['fresh_mean']:+.2f})")
    json.dump(dict(look=int(open(mk).read()), now=now, fresh=FRESH, rows=rows), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
