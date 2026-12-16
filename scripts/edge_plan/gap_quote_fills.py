#!/usr/bin/env python3
"""Row 566: the gap reversal seat's in-sample trades (row 565's gap_points, hr-022) priced at the real quote from Sierra NQ .scid single-trade records
(h = ask, l = bid; cv-142 addendum): entry at the first such tick at/after 09:30:00 ET, exit at/after 10:00:00 ET. Stress line: the worst ask / best bid
over the first 2 seconds. Described audit, 0 counted tests. Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gap_quote_fills.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import seat_book_gap as SG  # noqa: E402
QV = SG.SB.QV
FAMILY = CLAIM = 'gap_reversal_quote_fills_20261214'; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'gap_quote_fills')
DT = np.dtype([('t', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('nt', '<u4'), ('tv', '<u4'), ('bv', '<u4'), ('av', '<u4')])
SCID = '/mnt/c/SierraChart-DTC/Data'; EPOCH = pd.Timestamp('1899-12-30', tz='UTC'); USD, COST, STRESS_S = 2.0, 2.0, 2.0
_c = {}


def us(ts): return int((ts - EPOCH) / pd.Timedelta(microseconds=1))


def window(con, ts, secs):
    """Single-trade records (nt == 1, ask >= bid > 0) from ts to ts + secs; also the share of all records there that are single-trade and print at bid or ask."""
    if con not in _c:
        p = f'{SCID}/{con}.scid'; n = (os.path.getsize(p) - 56) // 40; m = np.memmap(p, dtype=DT, mode='r', offset=56, shape=(n,)); _c.clear(); _c[con] = (m, np.asarray(m['t']))
    m, t = _c[con]; a, b = np.searchsorted(t, us(ts)), np.searchsorted(t, us(ts + pd.Timedelta(seconds=max(secs, 60))))
    w = np.asarray(m[a:b]); ok = (w['nt'] == 1) & (w['l'] > 0) & (w['h'] >= w['l'])
    at = ok & ((np.abs(w['c'] - w['h']) < 1e-3) | (np.abs(w['c'] - w['l']) < 1e-3))
    return w[ok], (float(ok.mean()) if len(w) else np.nan), (float(at.sum() / max(ok.sum(), 1)))


def fills(side, con, te, tx):
    e, se, pe = window(con, te, STRESS_S); x, sx, px = window(con, tx, STRESS_S)
    if not len(e) or not len(x): return None
    lag = (e['t'][0] - us(te)) / 1e6
    if lag > 5: return None
    def first(w, buy): return float(w['h'][0] if buy else w['l'][0])
    def worst(w, t0, buy):
        z = w[w['t'] <= us(t0) + int(STRESS_S * 1e6)]; z = z if len(z) else w[:1]
        return float(z['h'].max() if buy else z['l'].min())
    buy_in = side > 0
    q = side * (first(x, not buy_in) - first(e, buy_in)); s = side * (worst(x, tx, not buy_in) - worst(e, te, buy_in))
    return dict(q_pts=q, stress_pts=s, spread_in=float(e['h'][0] - e['l'][0]), lag_in=lag, single_share=se, at_quote=pe)


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script='scripts/edge_plan/gap_quote_fills.py', prereg='docs/IMPROVEMENT_REGISTER_20261104.md#566', claimSlug=CLAIM,
                            ref=f'{FAMILY}_run', dataWindow='NQ .scid ticks on the 146 in-sample gap days 2016-10..2025-05 (already opened)', label='Row 566: gap reversal seat priced at the real 09:30:00 / 10:00:00 quotes (described audit)'))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    G = SG.gap_points(); G = G[(G.day >= '2016-10-10') & (G.day <= '2025-05-05')].reset_index(drop=True)
    roll = pd.read_parquet('scratch/stat_model/roll_NQ.parquet', columns=['trade_date', 'contract']).set_index('trade_date').contract
    rows = []
    for r in G.itertuples():
        d = pd.Timestamp(r.day); con = roll.get(d)
        if con is None or not os.path.exists(f'{SCID}/{con}.scid'): rows.append(dict(day=d, why='no file')); continue
        te = d.tz_localize('America/New_York') + pd.Timedelta(hours=9, minutes=30); tx = te + pd.Timedelta(minutes=30)
        f = fills(int(r.side), con, te.tz_convert('UTC'), tx.tz_convert('UTC'))
        rows.append(dict(day=d, con=con, side=int(r.side), bar_pts=float(r.pts), adr=float(r.adr), **(f or dict(why='no quote'))))
    R = pd.DataFrame(rows); Q = R[R.q_pts.notna()] if 'q_pts' in R else R.iloc[:0]
    print(f'gap days {len(G)}, quoted {len(Q)}; median single-trade share {Q.single_share.median():.2f}, prints at bid/ask {Q.at_quote.median():.2f}; median spread at 09:30 {Q.spread_in.median():.2f} pt, mean lag {Q.lag_in.mean():.2f} s')
    half = pd.Timestamp('2021-01-01'); res = dict(look=int(open(mk).read()), n=int(len(Q)))
    for col in ('bar_pts', 'q_pts', 'stress_pts'):
        x = Q[col].to_numpy(float) * USD - COST; h = QV.hac_mean_test(x)
        res[col] = dict(mean_net=h['mean'], t=h['t'], halves=[float(x[Q.day < half].mean()), float(x[Q.day >= half].mean())], median=float(np.median(x)))
        print(f"{col:10s} net ${h['mean']:+7.2f} a trade (t {h['t']:+.2f}) halves {res[col]['halves'][0]:+.2f} / {res[col]['halves'][1]:+.2f} median {res[col]['median']:+.2f}")
    sl = (Q.bar_pts - Q.q_pts); res['slip_pts'] = dict(mean=float(sl.mean()), median=float(sl.median()), p90=float(sl.quantile(0.9)), stress_mean=float((Q.bar_pts - Q.stress_pts).mean()))
    print('slippage vs bar (points):', json.dumps(res['slip_pts']))
    R.to_parquet(os.path.join(OUT, 'trades.parquet')); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
