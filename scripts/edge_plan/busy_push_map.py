"""Busy pushes come back, quiet pushes keep going? A nine-market MAP (EXPLORE, described only). Note: docs/BUSY_PUSH_MAP_EXPLORE_20261216.md.
Family busy_push_map_20261216. Window 2016-09-09..2020-12-31 only (2021-01..2025-05-16 kept for a registered check; the sealed year never loads).
  selftest   synthetic checks of the boundary / causal-reference code (no data)
  run        logs ONE explore look, then builds the map -> scratch/edge_plan/busy_push_map/{points.parquet, map.json}
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/busy_push_map.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'busy_push_map')
MARKETS = ['NQ', 'ES', 'RTY', 'ZN', '6E', '6J', 'GC', 'CL', 'SI']
TICK = {'NQ': 0.25, 'ES': 0.25, 'RTY': 0.1, 'ZN': 1 / 64, '6E': 0.00005, '6J': 0.0000005, 'GC': 0.1, 'CL': 0.01, 'SI': 0.005}
LO, HI = '2016-09-09', '2020-12-31'; SPLIT = '2019-01-01'
ET = 'America/New_York'; FAMILY = 'busy_push_map_20261216'
HORIZ = (30, 60, 120)


def block_of(clock):
    """clock = ET minute of the boundary. Asia 18:00-03:00, Europe 03:00-09:30, US 09:30-16:00; 16:00-18:00 -> None."""
    c = np.asarray(clock)
    return np.where((c >= 1080) | (c < 180), 'asia', np.where(c < 570, 'europe', np.where(c < 960, 'us', 'none')))


def load(root, lo=LO, hi=HI):
    assert pd.Timestamp(hi) <= pd.Timestamp('2025-05-16'), 'nothing after 2025-05-16 (sealed year and later never load)'
    t = pq.read_table(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['ts_utc', 'contract', 'high', 'low', 'close', 'volume', 'trade_date'],
                      filters=[('trade_date', '>=', pd.Timestamp(lo) - pd.Timedelta(days=400)), ('trade_date', '<=', pd.Timestamp(hi))]).to_pandas()
    assert t.trade_date.max() <= pd.Timestamp(hi), 'nothing after the window'
    if 'ts_utc' not in t.columns: t = t.reset_index()   # stored as the index (pandas metadata)
    t['ts'] = pd.to_datetime(t.ts_utc, utc=True); return t.sort_values('ts').reset_index(drop=True)


def boundaries(B):
    """One row per half-hour boundary: price = close of the bar stamped one minute before it (cv-118), vol30 = volume of the 30 bars stamped in
    [t-30, t-1], same contract. Returns ts_end (UTC), clock (ET minute), trade_date, contract, px, vol30."""
    B = B.copy(); B['end'] = B.ts + pd.Timedelta(minutes=1)
    s = B.set_index('end').groupby('contract')['volume'].rolling('30min', closed='right').sum().reset_index().rename(columns={'volume': 'vol30'})
    B = B.merge(s, on=['contract', 'end'], how='left')
    et = B.end.dt.tz_convert(ET); B['clock'] = et.dt.hour * 60 + et.dt.minute
    K = B[B.clock % 30 == 0][['end', 'clock', 'trade_date', 'contract', 'close', 'vol30']].rename(columns={'close': 'px'})
    return K.drop_duplicates(['end', 'contract']).reset_index(drop=True)


def adr20(B):
    d = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); r = (d.h - d.l)
    return r.rolling(20, min_periods=15).mean().shift(1).rename('adr')


def build(K, A, lo=LO):
    K = K.merge(A, left_on='trade_date', right_index=True, how='left')
    key = K.set_index(['contract', 'end']).px
    def at(dt):
        idx = pd.MultiIndex.from_arrays([K.contract, K.end + pd.Timedelta(minutes=dt)]); return key.reindex(idx).to_numpy()
    K['m'] = (K.px.to_numpy() - at(-30)) / K.adr.to_numpy()
    for h in HORIZ:
        K[f'f{h}'] = (at(h) - K.px.to_numpy()) / K.adr.to_numpy()
    K = K.sort_values(['clock', 'trade_date']).reset_index(drop=True); g = K.groupby('clock')
    K['q80'] = g.m.transform(lambda x: x.abs().rolling(250, min_periods=120).quantile(0.80).shift(1))
    K['q95'] = g.m.transform(lambda x: x.abs().rolling(250, min_periods=120).quantile(0.95).shift(1))
    K['vref'] = g.vol30.transform(lambda x: x.rolling(20, min_periods=15).median().shift(1))
    K['busy'] = K.vol30 / K.vref; K['block'] = block_of(K.clock)
    for h in HORIZ:
        K[f's{h}'] = np.sign(K.m) * K[f'f{h}']
    return K[(K.trade_date >= pd.Timestamp(lo)) & (K.block != 'none')].reset_index(drop=True)


def cell(x, days):
    """Day-clustered mean: mean of per-session means' standard error; mean itself pooled over pushes."""
    x = pd.Series(np.asarray(x, float)); d = pd.Series(np.asarray(days)); ok = x.notna(); x, d = x[ok], d[ok]
    if len(x) < 20:
        return dict(n=int(len(x)), mean=None, se=None, kept=None)
    pm = x.groupby(d.to_numpy()).mean()
    return dict(n=int(len(x)), days=int(len(pm)), mean=round(float(x.mean()), 4), se=round(float(pm.std(ddof=1) / np.sqrt(len(pm))), 4), kept=round(float((x > 0).mean()), 3))


def mapit(Z, root):
    res = {}; cost = 2 * TICK[root] / np.nanmedian(Z.adr)
    big = Z[(Z.m.abs() > Z.q80) & Z.busy.notna() & np.isfinite(Z.busy)]
    cuts = np.nanquantile(big.busy, [1 / 3, 2 / 3]); res['cost_adr'] = round(float(cost), 4); res['busy_cuts'] = [round(float(c), 3) for c in cuts]
    def third(b): return np.where(b <= cuts[0], 'quiet', np.where(b <= cuts[1], 'mid', 'busy'))
    for name, S in (('big', big), ('very_big', Z[(Z.m.abs() > Z.q95) & Z.busy.notna()]), ('all', Z[Z.busy.notna() & Z.m.notna() & (Z.m != 0)])):
        S = S.assign(t=third(S.busy.to_numpy()), half=np.where(S.trade_date < pd.Timestamp(SPLIT), 'h1', 'h2'))
        out = {}
        for blk in ('asia', 'europe', 'us', 'any'):
            Sb = S if blk == 'any' else S[S.block == blk]
            out[blk] = {}
            for t in ('quiet', 'mid', 'busy'):
                St = Sb[Sb.t == t]; out[blk][t] = {f's{h}': cell(St[f's{h}'], St.trade_date) for h in HORIZ}
                out[blk][t]['halves_s60'] = {hh: cell(St[St.half == hh].s60, St[St.half == hh].trade_date)['mean'] for hh in ('h1', 'h2')}
            q, b = Sb[Sb.t == 'quiet'], Sb[Sb.t == 'busy']
            dd = pd.concat([q.groupby('trade_date').s60.mean().rename('q'), b.groupby('trade_date').s60.mean().rename('b')], axis=1)
            gap = (b.s60.mean() - q.s60.mean()) if len(q) and len(b) else np.nan
            se = np.sqrt((q.groupby('trade_date').s60.mean().var(ddof=1) / max(q.trade_date.nunique(), 1)) + (b.groupby('trade_date').s60.mean().var(ddof=1) / max(b.trade_date.nunique(), 1))) if len(q) > 20 and len(b) > 20 else np.nan
            hv = {hh: (Sb[(Sb.t == 'busy') & (Sb.half == hh)].s60.mean() - Sb[(Sb.t == 'quiet') & (Sb.half == hh)].s60.mean()) for hh in ('h1', 'h2')}
            out[blk]['busy_minus_quiet_s60'] = dict(gap=None if not np.isfinite(gap) else round(float(gap), 4), se=None if not np.isfinite(se) else round(float(se), 4),
                                                    h1=round(float(hv['h1']), 4) if np.isfinite(hv['h1']) else None, h2=round(float(hv['h2']), 4) if np.isfinite(hv['h2']) else None)
        res[name] = out
    return res


def selftest():
    assert list(block_of([1080, 179, 180, 569, 570, 959, 960, 1079])) == ['asia', 'asia', 'europe', 'europe', 'us', 'us', 'none', 'none']
    ts = pd.date_range('2020-01-02 14:00', periods=120, freq='1min', tz='UTC')   # 09:00-10:59 ET
    B = pd.DataFrame(dict(ts=ts, contract='X', high=np.arange(120) + 1.0, low=np.arange(120) - 1.0, close=np.arange(120, dtype=float), volume=1.0, trade_date=pd.Timestamp('2020-01-02')))
    K = boundaries(B)
    r = K[K.clock == 600].iloc[0]                       # 10:00 ET boundary = close of the bar stamped 09:59 = index 59
    assert r.px == 59.0 and r.vol30 == 30.0, (r.px, r.vol30)
    assert set(K.clock) <= {c for c in range(540, 661) if c % 30 == 0}
    x = cell(np.r_[np.ones(15), -np.ones(15)], np.r_[np.zeros(15), np.ones(15)]); assert x['mean'] == 0 and x['n'] == 30
    print('selftest OK')


def log_look():
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ ES RTY ZN 6E 6J GC CL SI 1-min, half-hour boundaries', kind='EXPLORE', tests=0,
                        script='scripts/edge_plan/busy_push_map.py', prereg='docs/BUSY_PUSH_MAP_EXPLORE_20261216.md', claimSlug='busy_push_map_20261216', ref='busy_push_map_20261216_run1',
                        label='Map: after a big 30-min push, do busy pushes come back and quiet ones keep going, 9 markets, described only', notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    lk = json.loads(r.stdout.strip().splitlines()[-1]); assert lk.get('id'), lk; return lk['id']


def run():
    os.makedirs(OUT, exist_ok=True); look = log_look(); print('look', look, flush=True); res = dict(look=look, window=[LO, HI]); pts = []
    for root in MARKETS:
        B = load(root); K = boundaries(B); Z = build(K, adr20(B)); del B, K
        res[root] = mapit(Z, root); pts.append(Z.assign(root=root)[['root', 'end', 'clock', 'block', 'trade_date', 'm', 'busy', 'q80', 'q95', 'adr', 's30', 's60', 's120']])
        a = res[root]['big']['any']; print(root, 'big pushes', sum(a[t]['s60']['n'] for t in ('quiet', 'mid', 'busy')), 'gap', a['busy_minus_quiet_s60'], flush=True)
    pd.concat(pts, ignore_index=True).to_parquet(os.path.join(OUT, 'points.parquet'))
    json.dump(res, open(os.path.join(OUT, 'map.json'), 'w'), indent=1); print('wrote', os.path.join(OUT, 'map.json'))


# ---- Row 613: the frozen overnight check (docs/OVERNIGHT_BUSY_PUSH_CHECK_PREREG_20261216.md) ----
CHECK_WIN = ('2021-01-04', '2025-05-16'); CHECK_SPLIT = '2023-01-01'; BUSY_CUT = {'NQ': 1.977, 'ES': 2.022}   # frozen from look 1648's map
FEE_PTS = {'NQ': 0.5, 'ES': 0.2}   # $1 round trip on MNQ ($2/pt) / MES ($5/pt)
CFAM = 'overnight_busy_push_20261216'; GATE = os.path.join(OUT, 'rehearse_ok.txt'); CREAD = os.path.join(OUT, 'check_read.json')


def overnight(root, lo, hi):
    B = load(root, lo, hi); Z = build(boundaries(B), adr20(B), lo); del B
    A = Z[(Z.block == 'asia') & (Z.m != 0) & Z.m.notna()].copy()
    for h in (60, 120):
        A[f'p{h}'] = A[f'f{h}']; A[f'x{h}'] = A[f'p{h}'] - A.groupby('clock')[f'p{h}'].transform('mean')   # hr-041: same-pass drift baseline
    A['sig'] = (A.m.abs() > A.q80) & (A.busy > BUSY_CUT[root]); A['net'] = A.p120 - (2 * TICK[root] + FEE_PTS[root]) / A.adr
    return A.sort_values('end').reset_index(drop=True)


def iv_ctx(days):
    v = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX.csv'), usecols=['trade_date', 'close']).rename(columns={'close': 'vix'})
    n = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX9D.csv'), usecols=['trade_date', 'close']).rename(columns={'close': 'v9'})
    d = v.merge(n, on='trade_date'); d['trade_date'] = pd.to_datetime(d.trade_date); d = d.sort_values('trade_date'); d['r'] = d.v9 / d.vix
    d['hi'] = d.r > d.r.rolling(252, min_periods=120).median().shift(1)
    q = pd.DataFrame(dict(trade_date=pd.to_datetime(sorted(set(days))))).sort_values('trade_date')
    m = pd.merge_asof(q, d[['trade_date', 'hi']], on='trade_date', allow_exact_matches=False)   # the last VIX close strictly before the trading day
    return dict(zip(m.trade_date, m.hi))


def stats(A, root, split):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); import validate as QV
    S = A[A.sig & A.x120.notna()]; ser = S.groupby('trade_date').x120.mean()
    worst = S.groupby('trade_date').x120.sum().sort_values().head(5).index; ctx = iv_ctx(S.trade_date); S = S.assign(hi=S.trade_date.map(ctx))
    out = dict(root=root, n=int(len(S)), sessions=int(len(ser)), nights=int(A.trade_date.nunique()), x120=round(float(S.x120.mean()), 4), x120_session_mean=round(float(ser.mean()), 4),
               p_boot=round(QV.stationary_boot_p(ser.to_numpy()), 4), ci90=[round(float(c), 4) for c in QV.block_ci(ser.to_numpy())[:2]] if hasattr(QV, 'block_ci') else None,
               net120=round(float(S.net.mean()), 4), raw120=round(float(S.p120.mean()), 4), x60=round(float(S.x60.mean()), 4),
               halves=[round(float(S[S.trade_date < split].x120.mean()), 4), round(float(S[S.trade_date >= split].x120.mean()), 4)],
               up=round(float(S[S.m > 0].x120.mean()), 4), down=round(float(S[S.m < 0].x120.mean()), 4),
               by_year={int(y): round(float(g.x120.mean()), 4) for y, g in S.groupby(S.trade_date.dt.year)},
               without_5_worst=round(float(S[~S.trade_date.isin(worst)].x120.mean()), 4),
               vix9d_over_vix={'high': round(float(S[S.hi == True].x120.mean()), 4), 'low': round(float(S[S.hi == False].x120.mean()), 4), 'n_high': int((S.hi == True).sum())},   # noqa: E712
               adr_median_pts=round(float(A.adr.median()), 2))
    pl = A[A.x120.notna()]; out['placebo'] = [round(float(v), 4) for v in QV.placebo_p(pl.sig.astype(float).to_numpy(), pl.x120.to_numpy(), n=500)]
    return out


def verdict(nq, es):
    ok = nq['p_boot'] <= 0.05 and nq['net120'] > 0 and min(nq['halves']) > 0 and es['x120'] > 0
    return 'CONFIRMED' if ok else ('POSITIVE BUT NOT SHOWN' if nq['x120'] > 0 else 'NOT CONFIRMED')


def rehearse():
    """The check code on the EXPLORE window: must reproduce look 1648's +0.0122 (NQ) / +0.0124 (ES) excess at 120 minutes (read already; no new look)."""
    res = {r: stats(overnight(r, LO, HI), r, SPLIT) for r in ('NQ', 'ES')}
    print(json.dumps({r: {k: res[r][k] for k in ('n', 'x120', 'p_boot', 'net120', 'halves')} for r in res}))
    ok = abs(res['NQ']['x120'] - 0.0122) <= 0.0006 and abs(res['ES']['x120'] - 0.0124) <= 0.0006
    if ok:
        open(GATE, 'w').write(json.dumps(res)); print('rehearsal reproduces the map: OK')
    else:
        sys.exit('rehearsal does NOT reproduce the map: fix before any check')


def check():
    assert os.path.exists(GATE), 'refused: run rehearse first (cv-111)'; assert not os.path.exists(CREAD), 'refused: the one check is done'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=CFAM, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ + ES overnight half-hours', kind='EXPLORE', tests=1,
                        script='scripts/edge_plan/busy_push_map.py', prereg='docs/OVERNIGHT_BUSY_PUSH_CHECK_PREREG_20261216.md', claimSlug=CFAM, ref='overnight_busy_push_20261216_check',
                        label='Row 613: the ONE frozen check, overnight busy push -> long 2h, excess over the same half-hour drift', notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look
    res = dict(look=look); res['NQ'] = stats(overnight('NQ', *CHECK_WIN), 'NQ', CHECK_SPLIT); res['ES'] = stats(overnight('ES', *CHECK_WIN), 'ES', CHECK_SPLIT)
    res['verdict'] = verdict(res['NQ'], res['ES']); json.dump(res, open(CREAD, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'rehearse': rehearse, 'check': check}[sys.argv[1]]()
