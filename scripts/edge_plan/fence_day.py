"""Fence day or base-hit day: can the morning tell? Register row 399, FROZEN prereg docs/FENCE_DAY_PREREG_20261208.md (family fence_day_20261208).
NQ (ES for one reading) 1-minute bars 2016-10-01..2025-05-16 only (V.frame 'calib'); nothing later, no vault. Bars are stamped at their start; `clock` = the minute of
the bar's CLOSE (the 09:30 bar has clock 571), so a bar's start minute is clock - 1. Overnight = the same trade_date's bars before 09:30; RTH = 09:30..15:59.
Stages: selftest (synthetic) | run (logs the look FIRST, then the primary, the money split, the 10:30 readings, the news split).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fence_day.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_context_table as CT  # noqa: E402
import break_run_move_position as MP  # noqa: E402
ADV, BRM, GBR = CT.ADV, CT.BRM, CT.GBR
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'fence_day'); FAMILY = 'fence_day_20261208'
RTH0, RTH1 = 570, 959            # bar START minutes 09:30 .. 15:59
Q_END, SLOW_END, OS_END = 600, 720, 630   # quick = first break starts before 10:00; slow = 10:00-12:00; one-sided by 10:30
LO = pd.Timestamp('2016-10-01'); HI = pd.Timestamp('2025-05-16')
BUCKETS = ((585, 'by 09:45'), (600, '09:45-10:00'), (630, '10:00-10:30'), (720, '10:30-12:00'), (961, 'after 12:00'))


def day_table(B):
    """One row a session: ON high / low, the first up / down break start minute, RTH open / high / low / close, first-hour range and volume, extensions."""
    B = B.copy(); B['m'] = B.clock.to_numpy(int) - 1
    B['rth'] = (B.m >= RTH0) & (B.m <= RTH1); B['on'] = (B.m < RTH0) | (B.m >= 1080)          # 18:00 ET onward (the session's evening) and before 09:30; never the 16:00-17:00 bars
    rows = []
    for d, g in B.groupby('trade_date', sort=True):
        on, r = g[g.on.to_numpy()], g[g.rth.to_numpy()]
        if len(on) < 60 or len(r) < 300:
            continue
        onh, onl = float(on.high.max()), float(on.low.min()); m = r.m.to_numpy(int); h, l = r.high.to_numpy(float), r.low.to_numpy(float)
        ku = np.flatnonzero(h > onh); kd = np.flatnonzero(l < onl)
        up_m = int(m[ku[0]]) if len(ku) else 10 ** 4; dn_m = int(m[kd[0]]) if len(kd) else 10 ** 4
        ext_up = (h[ku[0]:].max() - onh) if len(ku) else np.nan; ext_dn = (onl - l[kd[0]:].min()) if len(kd) else np.nan
        fh = r[m < 630]
        rows.append(dict(trade_date=pd.Timestamp(d), onh=onh, onl=onl, up_m=up_m, dn_m=dn_m, ext_up=ext_up, ext_dn=ext_dn, o=float(r.open.iloc[0]), h=float(h.max()), l=float(l.min()),
                         c=float(r.close.iloc[-1]), fh_rng=float(fh.high.max() - fh.low.min()), fh_vol=float(fh.volume.sum())))
    return pd.DataFrame(rows)


def label(D, adr):
    """Trend day (day-card definition) and the first-break fields."""
    D = D.sort_values('trade_date').reset_index(drop=True)
    rng = D.h - D.l; med = rng.shift(1).rolling(20, min_periods=20).median(); loc = (D.c - D.l) / rng.replace(0, np.nan)
    wide = rng >= 1.2 * med
    D['trend'] = np.where(wide & (loc >= 0.8), 1, np.where(wide & (loc <= 0.2), -1, 0)); D.loc[med.isna(), 'trend'] = np.nan
    first_m = np.minimum(D.up_m, D.dn_m); D['first_m'] = first_m
    D['first_side'] = np.where(first_m >= 10 ** 4, 0, np.where(D.up_m <= D.dn_m, 1, -1))
    D.loc[(D.up_m == D.dn_m) & (first_m < 10 ** 4), 'first_side'] = 0          # both sides in the same bar: no direction
    other_m = np.maximum(D.up_m, D.dn_m); D['one_sided_1030'] = (D.first_side != 0) & (other_m >= OS_END)
    D['adr'] = D.trade_date.map(adr).astype(float)
    D['ext'] = np.where(D.first_side == 1, D.ext_up, np.where(D.first_side == -1, D.ext_dn, np.nan)) / D.adr
    D['quick'] = (D.first_side != 0) & (D.first_m < Q_END) & D.one_sided_1030
    D['slow'] = (D.first_side != 0) & (D.first_m >= Q_END) & (D.first_m < SLOW_END)
    D['trend_with'] = (D.trend == D.first_side) & (D.first_side != 0)
    return D


def boot_diff(a, b, reps=2000, seed=1):
    rng = np.random.default_rng(seed); a, b = np.asarray(a, float), np.asarray(b, float)
    d = np.array([rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(reps)])
    p1, p2 = a.mean(), b.mean(); pp = (a.sum() + b.sum()) / (len(a) + len(b)); se = np.sqrt(pp * (1 - pp) * (1 / len(a) + 1 / len(b)))
    from math import erf, sqrt
    z = (p1 - p2) / se if se > 0 else 0.0; p = 2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2))))
    return dict(a=round(float(p1), 4), b=round(float(p2), 4), diff=round(float(p1 - p2), 4), ci90=[round(float(np.quantile(d, .05)), 4), round(float(np.quantile(d, .95)), 4)],
                ci95=[round(float(np.quantile(d, .025)), 4), round(float(np.quantile(d, .975)), 4)], p=round(float(p), 6), n_a=int(len(a)), n_b=int(len(b)))


def selftest():
    mk = lambda clk, o, h, l, c, v=1.0: dict(clock=clk, open=o, high=h, low=l, close=c, volume=v)  # noqa: E731
    rows = [mk(1081 + i, 100, 101, 99, 100) for i in range(70)]                          # overnight 99-101
    rows += [mk(571 + i, 100, 100.5, 99.5, 100) for i in range(5)]                        # 09:30-09:34 inside
    rows += [mk(576, 100, 102, 100, 102)]                                                 # 09:35 breaks up
    rows += [mk(577 + i, 102, 103 + i * 0.01, 101.5, 103) for i in range(320)]            # runs up, never breaks down
    B = pd.DataFrame(rows); B['trade_date'] = pd.Timestamp('2020-01-02')
    D = day_table(B); ok = []
    ok.append(('up break at 09:35 (start minute 575)', int(D.up_m.iloc[0]) == 575))
    ok.append(('no down break', int(D.dn_m.iloc[0]) == 10 ** 4))
    ok.append(('extension measured from the ON high', abs(D.ext_up.iloc[0] - (D.h.iloc[0] - 101)) < 1e-9))
    ok.append(('first-hour bars stop before 10:30', abs(D.fh_rng.iloc[0] - (max(r['high'] for r in rows if 570 <= r['clock'] - 1 < 630) - 99.5)) < 1e-9))
    DD = pd.concat([D.assign(trade_date=pd.Timestamp('2020-01-02') + pd.Timedelta(days=k)) for k in range(25)], ignore_index=True)
    L = label(DD, {d: 10.0 for d in DD.trade_date})
    ok.append(('quick one-sided break', bool(L.quick.iloc[-1]) and not bool(L.slow.iloc[-1])))
    ok.append(('equal ranges are not wide: no trend day', int(L.trend.iloc[-1]) == 0))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    sys.exit(0 if all(v for _, v in ok) else 1)


def thirds_causal(x, dates):
    """Third (0 / 1 / 2) of each day's reading against the 250 PRIOR days' readings (100 minimum); NaN before that."""
    s = pd.Series(np.asarray(x, float)); q1 = s.shift(1).rolling(250, min_periods=100).quantile(1 / 3); q2 = s.shift(1).rolling(250, min_periods=100).quantile(2 / 3)
    out = np.where(s.isna() | q1.isna(), np.nan, np.where(s <= q1, 0, np.where(s <= q2, 1, 2))); return out


def money_split(D):
    """The break and run overnight-break trades (cell ON_BO) by break-time bucket: 4R (today) vs no target, dollars a trade, day-blocked 90 %."""
    TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert (TR.ns.to_numpy() == E.ns.to_numpy()).all()
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    keep = (E.cell.to_numpy() == 'ON_BO'); idx = np.flatnonzero(keep)
    i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    side, ent, adr, Dd = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.adr.to_numpy(float), E.dist.to_numpy(float)
    g4, gn = np.full(len(E), np.nan), np.full(len(E), np.nan)
    for k in idx:
        s = int(side[k]); stp = GBR.grid(ent[k] - s * GBR.F * Dd[k], s != 1); tg = GBR.grid(ent[k] + s * Dd[k], s == 1)
        g4[k] = CT.walk(o, h, l, c, int(i0[k]), int(i1[k]), s, float(ent[k]), float(stp), float(tg))[0]
        gn[k] = CT.walk(o, h, l, c, int(i0[k]), int(i1[k]), s, float(ent[k]), float(stp), float(ent[k] + s * 1e9))[0]
    assert np.allclose(BRM._to_usd(g4[idx], adr[idx]), TR.usd_p0.to_numpy(float)[idx], atol=1e-6), 'the 4R walk does not reproduce the saved book'
    t = pd.to_datetime(E.ns.to_numpy()[idx], utc=True).tz_convert('America/New_York'); m = (t.hour * 60 + t.minute).to_numpy()
    X = pd.DataFrame(dict(trade_date=pd.to_datetime(E.trade_date.to_numpy()[idx]), m=m, u4=BRM._to_usd(g4[idx], adr[idx]), un=BRM._to_usd(gn[idx], adr[idx])))
    X['bucket'] = 'other'
    lo = RTH0
    for hi_, nm in BUCKETS:
        X.loc[(X.m >= lo) & (X.m < hi_), 'bucket'] = nm; lo = hi_
    out = {}
    for nm, S in [('all ON_BO', X)] + [(nm, X[X.bucket == nm]) for _, nm in BUCKETS] + [('quick (before 10:00)', X[X.m < Q_END]), ('slow (10:00-12:00)', X[(X.m >= Q_END) & (X.m < SLOW_END)])]:
        if len(S) == 0:
            continue
        out[nm] = dict(n=int(len(S)), usd_4R=CT.ci(S.trade_date, S.u4), usd_none=CT.ci(S.trade_date, S.un), none_minus_4R=CT.ci(S.trade_date, S.un - S.u4))
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10-01..2025-05-16 NQ (+ES for one reading) 1-minute bars; the break and run ON_BO book; nothing later', kind='EXPLORE', tests=6,
                            script='scripts/edge_plan/fence_day.py', prereg='docs/FENCE_DAY_PREREG_20261208.md', claimSlug='fence_day_20261208', ref='fence day row 399 20261208',
                            label="row 399: does a quick one-sided overnight break make a trend day in its direction (primary), the money split, five 10:30 readings (Holm)", notes={}))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); adr = MP.adr20_table(B)
    D = label(day_table(B[['trade_date', 'clock', 'open', 'high', 'low', 'close', 'volume']]), adr); del B
    D = D[(D.trade_date >= LO) & (D.trade_date <= HI) & D.trend.notna() & D.adr.notna()].reset_index(drop=True)
    res['days'] = int(len(D)); res['trend_share_all'] = round(float((D.trend != 0).mean()), 4)
    res['first_break_buckets'] = {}
    lo = RTH0
    for hi_, nm in BUCKETS:
        S = D[(D.first_side != 0) & (D.first_m >= lo) & (D.first_m < hi_)]; lo = hi_
        res['first_break_buckets'][nm] = dict(n=int(len(S)), trend_with=round(float(S.trend_with.mean()), 4), trend_against=round(float((S.trend == -S.first_side).mean()), 4),
                                               ext_median_adr=round(float(S.ext.median()), 3), one_sided_1030=round(float(S.one_sided_1030.mean()), 4))
    S = D[D.first_side == 0]; res['first_break_buckets']['never / same bar'] = dict(n=int(len(S)), trend_any=round(float((S.trend != 0).mean()), 4))
    # PRIMARY
    q, s_ = D[D.quick], D[D.slow]; P = boot_diff(q.trend_with.astype(float), s_.trend_with.astype(float))
    mid = D.trade_date.iloc[len(D) // 2]; halves = {}
    for nm, H in (('first half', D[D.trade_date < mid]), ('second half', D[D.trade_date >= mid])):
        halves[nm] = round(float(H[H.quick].trend_with.mean() - H[H.slow].trend_with.mean()), 4)
    P['halves'] = halves; P['ext_median_quick'] = round(float(q.ext.median()), 3); P['ext_median_slow'] = round(float(s_.ext.median()), 3)
    res['primary'] = P
    # news split (description)
    days = pd.read_parquet(os.path.join(ROOT, 'scratch', 'day_cards', 'days.parquet')); days['trade_date'] = pd.to_datetime(days.trade_date)
    days = days.sort_values('trade_date'); days['vix_prior'] = days.vix.shift(1); days['news'] = days[['cpi', 'nfp', 'fomc']].fillna(False).astype(bool).any(axis=1)
    D = D.merge(days[['trade_date', 'vix_prior', 'news']], on='trade_date', how='left')
    res['news_split'] = {nm: dict(quick_n=int(H.quick.sum()), quick_trend_with=round(float(H[H.quick].trend_with.mean()), 4), slow_n=int(H.slow.sum()), slow_trend_with=round(float(H[H.slow].trend_with.mean()), 4))
                         for nm, H in (('news days', D[D.news == True]), ('other days', D[D.news != True]))}  # noqa: E712
    # 10:30 readings
    E = BRM.V.frame('ES', 'calib'); E = E[E.ns <= BRM.CUTOFF_NS].reset_index(drop=True)
    DE = label(day_table(E[['trade_date', 'clock', 'open', 'high', 'low', 'close', 'volume']]), MP.adr20_table(E)); del E
    es_side = DE.set_index('trade_date').apply(lambda r: r.first_side if (r.first_m < OS_END) else 0, axis=1)
    D['es_side'] = D.trade_date.map(es_side)
    prev_c = D.c.shift(1)
    D['r_fh_rng'] = D.fh_rng / D.fh_rng.shift(1).rolling(20, min_periods=20).median()
    D['r_fh_vol'] = D.fh_vol / D.fh_vol.shift(1).rolling(20, min_periods=20).median()
    D['r_gap'] = (D.o - prev_c).abs() / D.adr
    D['r_vix'] = D.vix_prior
    D['is_trend'] = (D.trend != 0).astype(float)
    R, ps = {}, []
    for nm in ('r_fh_rng', 'r_fh_vol', 'r_gap', 'r_vix'):
        t3 = thirds_causal(D[nm], D.trade_date); row = {}
        for k, lab in enumerate(('low third', 'middle third', 'top third')):
            S = D[t3 == k]; row[lab] = dict(n=int(len(S)), trend_any=round(float(S.is_trend.mean()), 4), trend_with_first_break=round(float(S[S.first_side != 0].trend_with.mean()), 4))
        bd = boot_diff(D[t3 == 2].is_trend, D[t3 == 0].is_trend); row['top_minus_low'] = bd; ps.append((nm, bd['p'])); R[nm] = row
    first_by_1030 = (D.first_side != 0) & (D.first_m < OS_END)
    agree = first_by_1030 & (D.es_side == D.first_side); other = first_by_1030 & (D.es_side != D.first_side)
    bd = boot_diff(D[agree].trend_with.astype(float), D[other].trend_with.astype(float)); R['es_agrees'] = dict(agree_n=int(agree.sum()), other_n=int(other.sum()), test=bd); ps.append(('es_agrees', bd['p']))
    order = sorted(range(len(ps)), key=lambda i: ps[i][1]); m = len(ps); holm = {}; run_max = 0.0
    for rank, i in enumerate(order):
        adj = min(1.0, (m - rank) * ps[i][1]); run_max = max(run_max, adj); holm[ps[i][0]] = round(run_max, 6)
    R['holm'] = holm; res['readings_1030'] = R
    res['money_split'] = money_split(D)
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
