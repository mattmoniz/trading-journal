#!/usr/bin/env python3
"""Row 525 (docs/CLOSE_AUCTION_GIVEBACK_PREREG_20261214.md): does the closing-auction push (15:50 -> 16:00) give back 16:00 -> 16:15? 1 MNQ / 1 MES.
Mechanism as row 519's, at the other stock auction: market-on-close orders are crossed in one print at 16:00; futures keep trading to 17:00.
Signal at 16:00: push = close of the 15:59 bar - close of the 15:49 bar (known at 16:00; cv-118). Range = mean cash-hours (09:30-16:00) high-low of the 20 sessions before.
Fire when |push| / range is above its own 75th percentile over the previous 250 sessions (at least 120). Side against the push. Entry = open of the 16:00 bar; exit = close of
the 16:14 bar (the 16:15 price). No stop. Sessions: screen_lib's NQ / ES frames 2016-09-09..2025-05-16. Stages: selftest | counts | run."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import validate as QV  # noqa: E402
ROOT = NB.ROOT; FAMILY = CLAIM = 'close_auction_giveback_20261214'; PREREG = 'docs/CLOSE_AUCTION_GIVEBACK_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/close_auction_giveback.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'close_auction_giveback'); Q, WIN, MINP, HALF = 0.75, 250, 120, '2021-01-01'
EXITS = {'16:15': 974, '16:05': 964, '16:30': 989, '16:55': 1014}      # exit at the close of the bar starting at this ET minute


def day_table(B, tick):
    W = B[(B.et >= 570) & (B.et <= 1014)]; R = W[W.et < 960]
    rng = R.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); r20 = ((rng.h - rng.l) * tick).shift(1).rolling(20, min_periods=15).mean()
    P = W.pivot_table(index='trade_date', columns='et', values='close', aggfunc='first'); O = W.pivot_table(index='trade_date', columns='et', values='open', aggfunc='first')
    K = W.groupby('trade_date').contract.agg(lambda s: s.nunique())
    T = pd.DataFrame(index=P.index); T['c1549'] = P.get(949) * tick; T['c1559'] = P.get(959) * tick; T['e'] = O.get(960) * tick
    for k, m in EXITS.items(): T['x' + k] = P.get(m) * tick
    T['r20'] = r20.reindex(T.index); T['one_contract'] = K.reindex(T.index) == 1
    T = T[T.one_contract & T.c1549.notna() & T.c1559.notna()].copy(); T['push'] = T.c1559 - T.c1549; T['z'] = T.push.abs() / T.r20
    T['cut'] = T.z.shift(1).rolling(WIN, min_periods=MINP).quantile(Q); T['fire'] = T.z > T.cut; T['side'] = -np.sign(T.push)
    return T


def table(root):
    return day_table(NB.L.load(root, NB.LO[root], NB.HI), NB.L.TICK[root]), NB.spec(root)


def counts():
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        T, sp = table(root); F = T[T.fire & T.e.notna() & T['x16:15'].notna()]; sd = float(((F['x16:15'] - F.e) * sp['usd']).std(ddof=1))
        res[root] = dict(days=int(len(T)), with_cut=int(T.cut.notna().sum()), fires=int(len(F)), per_year={str(k): int(v) for k, v in F.groupby(pd.DatetimeIndex(F.index).year).size().items()},
                         long_share=round(float((F.side > 0).mean()), 3), sd_usd=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(len(F)), 2), cost=sp['cost'],
                         missing_1600_bar=int((T.fire & T.e.isna()).sum()))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def stat(x, days):
    t = QV.hac_mean_test(x); h = pd.DatetimeIndex(days) < pd.Timestamp(HALF)
    return dict(n=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], halves=[float(x[h].mean()), float(x[~h].mean())])


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='close auction giveback 20261214', label='Row 525: the 15:50-16:00 closing-auction push traded against 16:00 -> 16:15 on 1 MNQ / 1 MES: mean net dollars a trade, 2 counted one-sided tests'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        T, sp = table(root); F = T[T.fire & T.e.notna() & T['x16:15'].notna()].copy(); net = (F.side * (F['x16:15'] - F.e) * sp['usd'] - sp['cost']).to_numpy(); r = stat(net, F.index)
        r['exits'] = {k: round(float((F.side * (F[f'x{k}'] - F.e) * sp['usd'] - sp['cost']).dropna().mean()), 2) for k in EXITS}
        r['by_year'] = {str(y): [int(len(v)), round(float(v.mean()), 2)] for y, v in pd.Series(net, index=pd.DatetimeIndex(F.index)).groupby(lambda d: d.year)}
        sd_ = F.side.to_numpy(); r['long'] = round(float(net[sd_ > 0].mean()), 2); r['short'] = round(float(net[sd_ < 0].mean()), 2)
        nf = T[~T.fire & T.e.notna() & T['x16:15'].notna() & T.cut.notna()]; r['non_fire_against_push'] = round(float((-np.sign(nf.push) * (nf['x16:15'] - nf.e) * sp['usd'] - sp['cost']).mean()), 2)
        pts = (F['x16:15'] - F.e).to_numpy(); sg = np.random.default_rng(20261214).choice([-1.0, 1.0], size=(2000, len(pts))); pm = (sg * pts).mean(axis=1) * sp['usd'] - sp['cost']
        r['placebo_share_ge_real'] = float((pm >= r['mean']).mean()); res[root] = r
    hp = QV.holm([res['NQ']['p_one'], res['ES']['p_one']])
    for root, p in zip(('NQ', 'ES'), hp):
        x = res[root]; x['holm_p'] = float(p); both = all(h > 0 for h in x['halves'])
        x['verdict'] = 'PASS' if (p <= 0.10 and x['mean'] > 0 and both) else 'LEAN' if (x['p_one'] <= 0.10 and x['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for root in ('NQ', 'ES'): print(root, json.dumps(res[root], default=str)[:900])


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    rows = []
    for d in range(160):
        day = pd.Timestamp('2020-01-01') + pd.Timedelta(days=d)
        for et in range(570, 1015):
            p = 400 + (20 if (d == 159 and 950 <= et <= 959) else 0) - (8 if (d == 159 and et >= 960) else 0)
            rows.append((0, et, day, 'X', p, p + 2, p - 2, p))
    B = pd.DataFrame(rows, columns=['ns', 'et', 'trade_date', 'contract', 'open', 'high', 'low', 'close']); T = day_table(B, 0.25); r = T.iloc[-1]
    chk('push = 15:59 close - 15:49 close (20 ticks = 5 points)', r.push == 5.0)
    chk('fires on the push day (flat history -> cut 0) and shorts it', bool(r.fire) and r.side == -1)
    chk('entry = 16:00 bar open (392 ticks = 98.0), exit 16:15 = close of the 16:14 bar (98.0): the trade makes 7 points short from 105', r.e == 98.0 and r['x16:15'] == 98.0 and r.c1559 == 105.0)
    chk('range = prior 20 sessions cash-hours high-low (4 ticks = 1.0)', abs(r.r20 - 1.0) < 1e-9)
    fz = int(np.flatnonzero(T.z.notna().to_numpy())[0]); chk(f'cut needs 120 prior sessions with a range (first range at row {fz})', np.isnan(T.cut.iloc[fz + 119]) and np.isfinite(T.cut.iloc[fz + 120]))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
