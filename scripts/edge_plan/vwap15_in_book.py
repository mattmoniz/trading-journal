#!/usr/bin/env python3
"""Row 571 (docs/VWAP15_IN_BOOK_PREREG_20261214.md): the 15-minute VWAP trend rule (row 503) in the seat book's 50K race. Described, 0 counted tests.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vwap15_in_book.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import seat_book_today as SB  # noqa: E402
import seat_book_gap as SG  # noqa: E402
import trimmed_book as TB  # noqa: E402
CB = SB.CB
FAMILY = CLAIM = 'vwap15_in_book_20261214'; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'vwap15_in_book')


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script='scripts/edge_plan/vwap15_in_book.py', prereg='docs/VWAP15_IN_BOOK_PREREG_20261214.md', claimSlug=CLAIM,
                            ref=f'{FAMILY}_run', dataWindow='NQ 2016-10-10..2025-05-05 (row 503 saved VWAP15 trades + row 509 sessions; in-sample, already opened)', label='Row 571: the 15-minute VWAP trend rule in the seat book race (described)'))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    S = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet')); now = float(json.load(open(os.path.join(SB.OUT, 'result.json')))['now']); D = pd.DatetimeIndex(S.day)
    T = pd.read_parquet(os.path.join(REPO, 'scratch', 'edge_plan', 'authors_other_rules', 'trades_NQ_VWAP15.parquet')); T['day'] = pd.DatetimeIndex(T.day)
    agg = T.groupby('day').agg(pts=('pts', 'sum'), n=('pts', 'size')).reindex(D)
    miss = int(agg.pts.isna().sum()); print(f'sessions without a VWAP15 row (no usable day in row 503): {miss} of {len(D)}')
    adr = S.adr.to_numpy(float); vw = np.where(agg.pts.notna(), SB.usd_of(agg.pts.fillna(0).to_numpy(float), adr, now, agg.n.fillna(0).to_numpy(float)), 0.0)
    G = SG.gap_points(); G = G[G.day.isin(set(D))].set_index('day')
    gap = pd.Series(SB.usd_of(G.pts.to_numpy(float), G.adr.to_numpy(float), now), index=G.index).reindex(D).fillna(0.0).to_numpy()
    ser = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SB.SEATS}; ser['gap'] = gap; ser['_on'] = D.isin(G.index); ser['vw'] = vw
    TB.FRESH['vw'] = 0.25
    full = TB.book(ser, list(TB.SEATS))
    rows = {'A five as live': full, 'B VWAP15 in place of trend seat': TB.book(ser, ['vw', 'so', 'vcc', 'oob', 'gap']),
            'C five + VWAP15 stacked': TB.book(ser, list(TB.SEATS) + ['vw']), 'D VWAP15 alone': TB.book(ser, ['vw']), 'E trend seat alone': TB.book(ser, ['nb'])}
    f = lambda x: f'{x[0]:.1%}/{x[1]:.1%}'
    for k, r in rows.items():
        print(f"{k:34s} ${r['mean']:+7.2f} sd {r['sd']:4.0f} fall {r['fall']:6.0f} | measured {f(r['race_measured'])} quarter {f(r['race_quarter'])} FRESH {f(r['race_fresh'])} (fresh $/sess {r['fresh_mean']:+.2f})")
    st = CB.series_stats(vw); corr = float(np.corrcoef(vw, ser['nb'])[0, 1]); both = (vw != 0) & (ser['nb'] != 0)
    print(f"VWAP15 today's dollars: mean ${st['mean']:+.2f} a session t {st['t']:+.2f}; trades a day {agg.n.mean():.2f}; corr with trend seat {corr:+.2f}; trend seat trades on {(ser['nb'] != 0).mean():.0%} of sessions")
    dB = rows['B VWAP15 in place of trend seat']['race_fresh'][0] - full['race_fresh'][0]; dC = rows['C five + VWAP15 stacked']['race_fresh'][0] - full['race_fresh'][0]
    verdict = 'ASK FOR THE VAULT LOOK' if max(dB, dC) >= 0.02 else 'PARK AS A PAPER LEAD (does not lift the race 2 points)'
    print(f'FRESH pass change: B {dB:+.1%}, C {dC:+.1%} -> {verdict}')
    json.dump(dict(look=int(open(mk).read()), now=now, missing=miss, vw_stats=st, corr_nb=corr, books=rows, dB=dB, dC=dC, verdict=verdict), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
