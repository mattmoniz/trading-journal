"""When a burst of volatility fades, does price turn? Nine-market MAP of the fade's depth and speed (EXPLORE, described only).
Note: docs/VOL_FADE_TURN_MAP_EXPLORE_20261216.md. Family vol_fade_turn_map_20261216. Window 2016-09-09..2020-12-31 only.
  selftest   synthetic checks of the burst / fade scan and the outcome lookup (no data)
  run        logs ONE explore look, then builds the map -> scratch/edge_plan/vol_fade_turn_map/{events.parquet, map.json}
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_fade_turn_map.py selftest|run"""
import json
import os
import subprocess
import sys

import numba
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import busy_push_map as BP  # noqa: E402   loader (window-guarded), ADR20, clock blocks, markets (hr-022)

ROOT = BP.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_fade_turn_map'); FAMILY = 'vol_fade_turn_map_20261216'
LO, HI, SPLIT = BP.LO, BP.HI, BP.SPLIT; MARKETS = BP.MARKETS
Q_BURST, M_BURST, GAP_MIN, SCAN_MIN = 3.0, 0.08, 60, 90
DEPTHS = (0.6, 0.4, 0.25); HZ = (30, 60, 120); FIXED = (10, 20, 40)
CRASH = {'2018-02', '2018-10', '2018-11', '2018-12', '2020-02', '2020-03', '2020-04'}


@numba.njit(cache=True)
def scan(q, m15, tmin, cid, k0, k1, k2, q_burst, m_burst, gap, span):
    """Bursts and their fades. Returns per burst: start idx, side, fade idx for each depth (-1 = none), peak idx at that fade."""
    n = len(q); ks = (k0, k1, k2); out = np.full((n // 10 + 10, 8), -1, np.int64); nb = 0; last = -10**12
    for i in range(n):
        if not (q[i] >= q_burst) or not (abs(m15[i]) >= m_burst) or tmin[i] - last < gap:
            continue
        last = tmin[i]; out[nb, 0] = i; out[nb, 1] = 1 if m15[i] > 0 else -1
        P = q[i]; pk = i; got = 0
        for j in range(i + 1, n):
            if cid[j] != cid[i] or tmin[j] - tmin[i] > span:
                break
            if q[j] != q[j]:   # NaN
                continue
            if q[j] > P:
                P = q[j]; pk = j
            for d in range(3):
                if out[nb, 2 + d] == -1 and q[j] <= ks[d] * P:
                    out[nb, 2 + d] = j; out[nb, 5 + d] = pk; got += 1
            if got == 3:
                break
        nb += 1
        if nb >= out.shape[0]:
            break
    return out[:nb]


def frame(root, lo=LO, hi=HI):
    B = BP.load(root, lo, hi); A = BP.adr20(B); B = B.merge(A, left_on='trade_date', right_index=True, how='left')
    et = (B.ts + pd.Timedelta(minutes=1)).dt.tz_convert(BP.ET); B['clock'] = et.dt.hour * 60 + et.dt.minute   # decision clock = the bar's close
    B['slot'] = B.clock // 5; B['r'] = (B.high - B.low) / B.adr
    B['v'] = B.groupby('contract').r.transform(lambda x: x.rolling(5, min_periods=5).mean())
    S = B.groupby(['trade_date', 'slot']).r.mean().rename('rs').reset_index().sort_values(['slot', 'trade_date'])
    S['norm'] = S.groupby('slot').rs.transform(lambda x: x.rolling(20, min_periods=15).median().shift(1))
    B = B.merge(S[['trade_date', 'slot', 'norm']], on=['trade_date', 'slot'], how='left'); B['q'] = B.v / B.norm
    B['tmin'] = (B.ts.dt.as_unit('ns').astype('int64') // 60_000_000_000).astype(np.int64)   # cv-135: force ns before int64
    B['cid'] = pd.factorize(B.contract)[0].astype(np.int64)
    key = pd.Series(np.arange(len(B)), index=pd.MultiIndex.from_arrays([B.cid, B.tmin]))
    back = key.reindex(pd.MultiIndex.from_arrays([B.cid, B.tmin - 15])).to_numpy()
    B['m15'] = (B.close.to_numpy() - np.where(np.isnan(back), np.nan, B.close.to_numpy()[np.nan_to_num(back, nan=0).astype(int)])) / B.adr.to_numpy()
    return B.reset_index(drop=True), key


def at(B, key, idx, dt):
    """Close dt minutes after bar idx, same contract (NaN when that bar does not exist)."""
    k = key.reindex(pd.MultiIndex.from_arrays([B.cid.to_numpy()[idx], B.tmin.to_numpy()[idx] + dt])).to_numpy()
    c = B.close.to_numpy(); return np.where(np.isnan(k), np.nan, c[np.nan_to_num(k, nan=0).astype(int)])


def events(B, key, root, lo=LO):
    E = scan(B.q.to_numpy(float), B.m15.to_numpy(float), B.tmin.to_numpy(), B.cid.to_numpy(), *DEPTHS, Q_BURST, M_BURST, GAP_MIN, SCAN_MIN)
    E = E[B.trade_date.to_numpy()[E[:, 0]] >= np.datetime64(lo)]
    c, adr, tmin = B.close.to_numpy(), B.adr.to_numpy(), B.tmin.to_numpy(); rows = []
    i, side = E[:, 0], E[:, 1].astype(float)
    base = dict(root=root, start=i, side=side, trade_date=B.trade_date.to_numpy()[i], block=BP.block_of(B.clock.to_numpy()[i]), q0=B.q.to_numpy()[i])
    fixed = {f'fx{L}_o{h}': -side * (at(B, key, i, L + h) - at(B, key, i, L)) / adr[i] for L in FIXED for h in HZ}
    for d, k in enumerate(DEPTHS):
        j, pk = E[:, 2 + d], E[:, 5 + d]; ok = j >= 0; jj = np.where(ok, j, 0)
        R = dict(base, depth=k, fade=np.where(ok, j, -1), minutes_peak_to_fade=np.where(ok, tmin[jj] - tmin[np.where(ok, pk, 0)], -1), minutes_start_to_fade=np.where(ok, tmin[jj] - tmin[i], -1),
                 ext=np.where(ok, side * (c[jj] - c[i]) / adr[i], np.nan), **fixed)
        for h in HZ:
            R[f'o{h}'] = np.where(ok, -side * (at(B, key, jj, h) - c[jj]) / adr[i], np.nan)
        rows.append(pd.DataFrame(R))
    return pd.concat(rows, ignore_index=True)


def speed_bucket(m):
    m = np.asarray(m); return np.where(m < 0, 'none', np.where(m <= 5, '<=5', np.where(m <= 15, '6-15', np.where(m <= 45, '16-45', '46-90'))))


def cl(x, d):
    x = pd.Series(np.asarray(x, float)); d = pd.Series(np.asarray(d)); ok = x.notna(); x, d = x[ok], d[ok]
    if len(x) < 20:
        return dict(n=int(len(x)), mean=None, se=None, turned=None)
    pm = x.groupby(d.to_numpy()).mean()
    return dict(n=int(len(x)), mean=round(float(x.mean()), 4), se=round(float(pm.std(ddof=1) / np.sqrt(len(pm))), 4), turned=round(float((x > 0).mean()), 3))


def summarize(Z):
    res = {}
    Z = Z.assign(spd=speed_bucket(Z.minutes_peak_to_fade), half=np.where(Z.trade_date < np.datetime64(SPLIT), 'h1', 'h2'),
                 crash=pd.to_datetime(Z.trade_date).dt.strftime('%Y-%m').isin(CRASH))
    for root, G in Z.groupby('root'):
        res[root] = {}
        for blk in ('asia', 'europe', 'us'):
            g = G[G.block == blk]; f = g[g.depth == DEPTHS[0]]
            r = dict(bursts=int(len(f)), fixed={f'+{L}': cl(f[f'fx{L}_o60'], f.trade_date) for L in FIXED})
            for k in DEPTHS:
                gk = g[(g.depth == k) & (g.fade >= 0)]
                r[f'k{k}'] = dict(all=cl(gk.o60, gk.trade_date), o30=cl(gk.o30, gk.trade_date)['mean'], o120=cl(gk.o120, gk.trade_date)['mean'], ext=round(float(gk.ext.mean()), 4) if len(gk) else None,
                                  halves=[cl(gk[gk.half == h].o60, gk[gk.half == h].trade_date)['mean'] for h in ('h1', 'h2')],
                                  no_crash=cl(gk[~gk.crash].o60, gk[~gk.crash].trade_date)['mean'],
                                  by_speed={s: cl(gk[gk.spd == s].o60, gk[gk.spd == s].trade_date) for s in ('<=5', '6-15', '16-45', '46-90')})
            res[root][blk] = r
    return res


def selftest():
    # one burst at bar 20 (q 4, up 0.1), peak 5 at bar 22, fades to 0.6*5=3 at bar 25, 0.4*5=2 at bar 27, 0.25*5=1.25 at bar 30
    q = np.full(200, 1.0); q[20:23] = [4.0, 4.5, 5.0]; q[23:31] = [4.0, 3.5, 3.0, 2.5, 2.0, 1.8, 1.5, 1.2]
    m15 = np.zeros(200); m15[20] = 0.1; t = np.arange(200, dtype=np.int64); c = np.zeros(200, np.int64)
    E = scan(q, m15, t, c, 0.6, 0.4, 0.25, 3.0, 0.08, 60, 90)
    assert len(E) == 1 and E[0, 0] == 20 and E[0, 1] == 1, E
    assert list(E[0, 2:5]) == [25, 27, 30] and list(E[0, 5:8]) == [22, 22, 22], E
    m15[50] = -0.2; q[50] = 4.0; E = scan(q, m15, t, c, 0.6, 0.4, 0.25, 3.0, 0.08, 60, 90); assert len(E) == 1, 'gap rule: a 2nd burst within 60 min is skipped'
    m15[90] = -0.2; q[90] = 4.0; E = scan(q, m15, t, c, 0.6, 0.4, 0.25, 3.0, 0.08, 60, 90); assert len(E) == 2 and E[1, 1] == -1
    c2 = c.copy(); c2[24:] = 1; E = scan(q, m15, t, c2, 0.6, 0.4, 0.25, 3.0, 0.08, 60, 90); assert E[0, 2] == -1, 'no fade across a contract change'
    assert list(speed_bucket([-1, 3, 10, 30, 60])) == ['none', '<=5', '6-15', '16-45', '46-90']
    print('selftest OK')


def run():
    os.makedirs(OUT, exist_ok=True)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ ES RTY ZN 6E 6J GC CL SI 1-min', kind='EXPLORE', tests=0,
                        script='scripts/edge_plan/vol_fade_turn_map.py', prereg='docs/VOL_FADE_TURN_MAP_EXPLORE_20261216.md', claimSlug=FAMILY, ref='vol_fade_turn_map_20261216_run1',
                        label='Map: when a volatility burst fades (depth x speed), does price turn against the burst? 9 markets, described only', notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look; print('look', look, flush=True)
    parts = []
    for root in MARKETS:
        B, key = frame(root); Z = events(B, key, root); del B, key; parts.append(Z)
        print(root, 'bursts', int((Z.depth == DEPTHS[0]).sum()), flush=True)
    Z = pd.concat(parts, ignore_index=True); Z.to_parquet(os.path.join(OUT, 'events.parquet'))
    res = dict(look=look, window=[LO, HI], markets=summarize(Z)); json.dump(res, open(os.path.join(OUT, 'map.json'), 'w'), indent=1); print('wrote map.json')


# ---- Row 614: the frozen euro check (docs/EURO_BURST_FADE_CHECK_PREREG_20261216.md) ----
CWIN = ('2021-01-04', '2025-05-16'); CSPLIT = '2023-01-01'; CFAM = 'euro_burst_fade_20261216'
COST_PX = {'6E': 2 * 0.00005 + 4.80 / 125000, 'SI': None}   # one full 6E: 2 ticks + $4.80 round-trip fee, in price; SI judged gross
GATE = os.path.join(OUT, 'euro_rehearse_ok.txt'); CREAD = os.path.join(OUT, 'euro_check_read.json'); EXPECT = {'6E': 0.0479, 'SI': 0.0059}   # from events.parquet (look 1650)


def rule_rows(root, lo, hi):
    B, key = frame(root, lo, hi); Z = events(B, key, root, lo); clock = B.clock.to_numpy(); del B, key
    S = Z[(Z.block == 'europe') & (Z.depth == 0.4) & (Z.fade >= 0) & (Z.minutes_peak_to_fade <= 15) & Z.o120.notna()].copy()
    S['clock'] = clock[S.start.to_numpy()]; return S


def euro_stats(S, root, split):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); import validate as QV
    adr = None
    if COST_PX.get(root):
        A = BP.adr20(BP.load(root, str(pd.Timestamp(S.trade_date.min()).date()), str(pd.Timestamp(S.trade_date.max()).date())))
        adr = S.trade_date.map(A).to_numpy(); S = S.assign(net=S.o120 - COST_PX[root] / adr)
    else:
        S = S.assign(net=S.o120)
    ser = S.groupby('trade_date').net.mean(); best = S.groupby('trade_date').net.sum().sort_values(ascending=False).head(5).index
    ctx = getattr(BP, 'iv_ctx', None)
    out = dict(root=root, n=int(len(S)), sessions=int(len(ser)), gross120=round(float(S.o120.mean()), 4), net120=round(float(S.net.mean()), 4), p_boot=round(QV.stationary_boot_p(ser.to_numpy()), 4),
               ci90=[round(float(c), 4) for c in QV.block_ci(ser.to_numpy())], o60=round(float(S.o60.mean()), 4), fixed10_o120=round(float(S.fx10_o120.mean()), 4),
               halves_net=[round(float(S[S.trade_date < np.datetime64(split)].net.mean()), 4), round(float(S[S.trade_date >= np.datetime64(split)].net.mean()), 4)],
               without_0700_0859=round(float(S[~(S.clock // 60).isin([7, 8])].net.mean()), 4), up=round(float(S[S.side > 0].net.mean()), 4), down=round(float(S[S.side < 0].net.mean()), 4),
               by_hour={int(h): [round(float(g.net.mean()), 4), int(len(g))] for h, g in S.groupby(S.clock // 60)},
               by_year={int(y): [round(float(g.net.mean()), 4), int(len(g))] for y, g in S.groupby(pd.to_datetime(S.trade_date).dt.year)},
               without_5_best=round(float(S[~S.trade_date.isin(best)].net.mean()), 4), turned=round(float((S.net > 0).mean()), 3))
    if ctx:
        m = S.trade_date.map(ctx(S.trade_date)); out['vix9d_over_vix'] = {'high': round(float(S[m == True].net.mean()), 4), 'low': round(float(S[m == False].net.mean()), 4)}   # noqa: E712
    return out


def euro_rehearse():
    res = {r: euro_stats(rule_rows(r, LO, HI), r, SPLIT) for r in ('6E', 'SI')}
    print(json.dumps({r: {k: res[r][k] for k in ('n', 'gross120', 'net120', 'p_boot', 'halves_net')} for r in res}))
    if all(abs(res[r]['gross120'] - EXPECT[r]) <= 0.0006 for r in res):
        open(GATE, 'w').write(json.dumps(res)); print('rehearsal reproduces the map: OK')
    else:
        sys.exit('rehearsal does NOT reproduce the map: fix before any check')


def euro_check():
    assert os.path.exists(GATE), 'refused: run euro_rehearse first (cv-111)'; assert not os.path.exists(CREAD), 'refused: the one check is done'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=CFAM, dataWindow=f'{CWIN[0]}..{CWIN[1]} 6E + SI European-hours bursts', kind='EXPLORE', tests=1,
                        script='scripts/edge_plan/vol_fade_turn_map.py', prereg='docs/EURO_BURST_FADE_CHECK_PREREG_20261216.md', claimSlug=CFAM, ref='euro_burst_fade_20261216_check',
                        label='Row 614: the ONE frozen check, 6E European-hours burst that fades fast -> against it 2 h, net of full-6E cost', notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look
    res = dict(look=look); res['6E'] = euro_stats(rule_rows('6E', *CWIN), '6E', CSPLIT); res['SI'] = euro_stats(rule_rows('SI', *CWIN), 'SI', CSPLIT)
    e = res['6E']; res['verdict'] = ('CONFIRMED' if (e['p_boot'] <= 0.05 and e['net120'] > 0 and min(e['halves_net']) > 0 and res['SI']['gross120'] > 0)
                                     else ('POSITIVE BUT NOT SHOWN' if e['net120'] > 0 else 'NOT CONFIRMED'))
    json.dump(res, open(CREAD, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'euro_rehearse': euro_rehearse, 'euro_check': euro_check}[sys.argv[1]]()
