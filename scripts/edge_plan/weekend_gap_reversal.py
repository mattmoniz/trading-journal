#!/usr/bin/env python3
"""Row 524 (docs/WEEKEND_GAP_REVERSAL_PREREG_20261214.md): the weekend (or holiday) reopen gap, traded against, 18:01 -> 20:00 New York, 1 MNQ / 1 MES.
Mechanism as row 519's (a pile of queued orders cleared at once on a thin book), at the Sunday 18:00 reopen.
Reopen = the first bar of a session whose previous bar is more than 24 hours earlier, same contract. Prior close = that previous bar's close (Friday 16:59 bar).
Signal at 18:01: gap = close of the 18:00 bar - prior close (known at 18:01; cv-118). Range = full-session high - low, mean of the 20 sessions before (causal).
Fire when |gap| / range is above its own 75th percentile over the previous 52 reopens (at least 26). Side against the gap. Entry = open of the 18:01 bar;
exit = close of the 19:59 bar (the 20:00 price). No stop. Sessions: screen_lib's NQ / ES frames 2016-09-09..2025-05-16 (nothing later).
Stages: selftest | counts (no signed outcome) | run (logs the look first)."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import validate as QV  # noqa: E402
ROOT = NB.ROOT; FAMILY = CLAIM = 'weekend_gap_reversal_20261214'; PREREG = 'docs/WEEKEND_GAP_REVERSAL_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/weekend_gap_reversal.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'weekend_gap_reversal'); Q, WIN, MINP, HALF = 0.75, 52, 26, '2021-01-01'
EXITS = {'20:00': 119, '19:00': 59, '21:00': 179, '23:59': 358}      # minutes after the 18:01 entry bar start -> exit at that bar's close


def reopen_table(B, tick):
    """One row per reopen: day, contract, prior close, 18:00 bar close, entry open (18:01 bar), closes at each exit, range20 (causal)."""
    B = B.sort_values('ns').reset_index(drop=True); ns = B.ns.to_numpy(); gap_h = np.r_[np.inf, np.diff(ns) / 3.6e12]
    rng = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); r20 = ((rng.h - rng.l) * tick).shift(1).rolling(20, min_periods=15).mean()
    rows = []
    for i in np.flatnonzero(gap_h > 24):
        if i == 0 or B.contract[i] != B.contract[i - 1]: continue
        t0 = ns[i]; seg = B.iloc[i:i + 400]; rel = ((seg.ns.to_numpy() - t0) // 60_000_000_000).astype(int)
        if rel[0] != 0 or B.et[i] != 1080: continue
        def at(m, col):
            k = np.flatnonzero(rel == m); return float(seg[col].iloc[k[0]]) * tick if len(k) else np.nan
        row = dict(day=B.trade_date[i], contract=B.contract[i], pc=float(B.close[i - 1]) * tick, c1800=at(0, 'close'), e=at(1, 'open'), r20=float(r20.get(B.trade_date[i], np.nan)))
        for k, m in EXITS.items(): row['x' + k] = at(1 + m, 'close')
        rows.append(row)
    if not rows: return pd.DataFrame(columns=['day', 'contract', 'pc', 'c1800', 'e', 'r20'] + ['x' + k for k in EXITS] + ['gap', 'z', 'cut', 'fire', 'side'])
    T = pd.DataFrame(rows); T['gap'] = T.c1800 - T.pc; T['z'] = (T.gap.abs() / T.r20)
    T['cut'] = T.z.shift(1).rolling(WIN, min_periods=MINP).quantile(Q); T['fire'] = T.z > T.cut; T['side'] = -np.sign(T.gap)
    return T


def table(root):
    sp = NB.spec(root); B = NB.L.load(root, NB.LO[root], NB.HI); return reopen_table(B, NB.L.TICK[root]), sp


def counts():
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        T, sp = table(root); F = T[T.fire & T.e.notna() & T['x20:00'].notna()]; sd = float(((F['x20:00'] - F.e) * sp['usd']).std(ddof=1))
        res[root] = dict(reopens=int(len(T)), with_cut=int(T.cut.notna().sum()), fires=int(len(F)), per_year={str(k): int(v) for k, v in F.groupby(pd.DatetimeIndex(F.day).year).size().items()},
                         long_share=round(float((F.side > 0).mean()), 3), median_gap_over_range=round(float(F.z.median()), 3), sd_usd=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(len(F)), 2), cost=sp['cost'])
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def stat(x, days):
    t = QV.hac_mean_test(x); h = pd.DatetimeIndex(days) < pd.Timestamp(HALF)
    return dict(n=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], halves=[float(x[h].mean()), float(x[~h].mean())])


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='weekend gap reversal 20261214', label='Row 524: weekend / holiday reopen gap traded against 18:01 -> 20:00 on 1 MNQ / 1 MES: mean net dollars a trade, 2 counted one-sided tests'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        T, sp = table(root); F = T[T.fire & T.e.notna() & T['x20:00'].notna()].copy(); net = (F.side * (F['x20:00'] - F.e) * sp['usd'] - sp['cost']).to_numpy(); r = stat(net, F.day)
        r['exits'] = {k: round(float((F.side * (F[f'x{k}'] - F.e) * sp['usd'] - sp['cost']).mean()), 2) for k in EXITS}
        r['by_year'] = {str(y): [int(len(v)), round(float(v.mean()), 2)] for y, v in pd.Series(net, index=pd.DatetimeIndex(F.day)).groupby(lambda d: d.year)}
        r['long'] = round(float(net[F.side.to_numpy() > 0].mean()), 2); r['short'] = round(float(net[F.side.to_numpy() < 0].mean()), 2)
        nf = T[~T.fire & T.e.notna() & T['x20:00'].notna() & T.cut.notna()]; r['non_fire_against_gap'] = round(float((-np.sign(nf.gap) * (nf['x20:00'] - nf.e) * sp['usd'] - sp['cost']).mean()), 2)
        pts = (F['x20:00'] - F.e).to_numpy(); sg = np.random.default_rng(20261214).choice([-1.0, 1.0], size=(2000, len(pts))); pm = (sg * pts).mean(axis=1) * sp['usd'] - sp['cost']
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
    rows = []; t0 = pd.Timestamp('2024-03-01 21:00', tz='UTC').value      # Friday 16:00 ET
    for m in range(60): rows.append((t0 + m * 60_000_000_000, 960 + m, pd.Timestamp('2024-03-01'), 'X', 400, 401, 399, 400))   # Friday 16:00-16:59, close 400 ticks
    t1 = pd.Timestamp('2024-03-03 23:00', tz='UTC').value                 # Sunday 18:00 ET
    for m in range(400): p = 440 - min(m, 20); rows.append((t1 + m * 60_000_000_000, (1080 + m) % 1440, pd.Timestamp('2024-03-04'), 'X', p, p + 1, p - 1, p))
    B = pd.DataFrame(rows, columns=['ns', 'et', 'trade_date', 'contract', 'open', 'high', 'low', 'close'])
    T = reopen_table(B, 0.25); r = T.iloc[0]
    chk('one reopen found at the Sunday 18:00 bar, prior close = Friday 16:59 close', len(T) == 1 and r.pc == 100.0)
    chk('signal = 18:00 bar close (440 ticks = 110.0); entry = 18:01 bar open (439 = 109.75)', r.c1800 == 110.0 and r.e == 109.75)
    chk('exit 20:00 = close of the bar starting 19:59 (minute 119 after 18:00 -> 420 ticks = 105.0)', r['x20:00'] == 105.0)
    chk('gap up -> side short', r.side == -1)
    B2 = B.copy(); B2.loc[B2.trade_date == pd.Timestamp('2024-03-04'), 'contract'] = 'Y'; chk('a contract change across the weekend drops the reopen', len(reopen_table(B2, 0.25)) == 0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
