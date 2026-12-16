"""Register row 494: THE WEEKLY RESET OF A BANK VOLATILITY-TARGET INDEX (MerQube US Tech+ Vol Advantage, licensed to J.P. Morgan mid-July 2021).
Prereg docs/WEEKLY_VOL_RESET_PREREG_20261213.md (frozen before any outcome read). The index rulebook (MerQube Vol Advantage Indices, April 2022, read first-hand):
  - rebalances on the LAST session of each week when the option market and the futures market are both open;
  - Leverage = 35% / max(one-week implied volatility, 35% / 5), the implied volatility read 14:30-15:00 New York on that day;
  - the new futures position is traded as a time-weighted average 15:50-16:00 New York (16:05-16:15 before 2020-10-26);
  - between resets the number of futures units is fixed (Index = Index_rb x (1 + Leverage_rb x (F / F_rb - 1)), less 6% a year).
So the units to trade at the reset, as a share of the units held:  G = (L_new / L_old) x (1 + L_old r - 0.06 days / 365) / (1 + r) - 1,  r = the future's move since the last reset.
G > 0: the hedger BUYS 15:50-16:00; G < 0: SELLS. Proxy for the one-week implied volatility: VXN (30-day), nowcast at 14:45 from the prior close and a trailing beta.
Stages: selftest | counts (no outcome) | power (the outcome's spread only) | run (ONE look, logged first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/merqube_friday_reset.py selftest|counts|power|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import vol_control_selling as VC  # noqa: E402
import vol_control_held as VH  # noqa: E402
import flow_calendar as FC  # noqa: E402
import panel as P  # noqa: E402
BRM, MP, QV = VC.BRM, VC.MP, VC.QV
ROOT = VC.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'merqube_friday_reset'); FAMILY = CLAIM = 'weekly_vol_reset_20261213'
LO, HI = '2016-10-01', '2025-05-16'
LIVE = {'NQ': '2021-07-16', 'ES': '2022-02-11'}; PRE_END = '2021-06-18'      # licence mid-July 2021 (Tech+ launched 2021-06-22); Large-Cap established 2022-02-11
IVFILE = {'NQ': 'iv_daily_VXN.csv', 'ES': 'iv_daily_VIX.csv'}
TARGET, MAXEXP, DEDUCT = 35.0, 5.0, 0.06
BETA_WIN, BETA_MIN, MED_WIN, MED_MIN = 252, 120, 52, 26
COST, USD_PT, ADR_TODAY = 3.0, 2.0, 890.0      # one MNQ; the cost row 400 uses; today's ADR20 (2026-12-13) for 'today's dollars'
REPS, SEED, WCLIP = 4000, 7, 2.0


def lev(iv):
    return np.minimum(MAXEXP, TARGET / np.asarray(iv, float))


def dose(iv_old, iv_new, r, days=7):
    """Share of the futures units to trade at the reset. + = buy."""
    lo, ln = lev(iv_old), lev(iv_new); gi = np.maximum(0.05, 1 + lo * r - DEDUCT * days / 365.0)
    return (ln / lo) * gi / (1 + r) - 1


def at_clock(B, k, back=5):
    """Per session: the close of the last bar whose END minute is in (k - back, k]."""
    S = B[(B.clock > k - back) & (B.clock <= k)]; g = S.groupby('trade_date').close.last(); g.index = pd.to_datetime(g.index); return g


def session_table(B, root, nyse, D=None):
    """One row per NYSE session, built only from bars; every column is named by the END minute it is known at. Sessions when the stock market is shut are dropped BEFORE
    any day-to-day return is taken, so a return spans them (the volatility index has no value on those days either)."""
    W = VC.windows(B, MP.adr20_table(B))          # last10 = (close of the 15:59 bar - open of the 15:50 bar) / ADR20
    T = pd.DataFrame(index=W.index); T['last10'] = W.last10; T['adr'] = W.adr
    g = B.groupby('trade_date'); k = g.contract.last(); k.index = pd.to_datetime(k.index); T = T.reindex(T.index.union(k.index)).sort_index(); T['contract'] = k
    T = T[T.index.isin(nyse)]
    for nm, c, back in (('p885', 885, 5), ('c949', 949, 5), ('c960', 960, 5), ('c975', 975, 5), ('c950', 950, 5), ('c974', 974, 5), ('c930', 930, 5), ('lastrth', 960, 400)):
        T[nm] = at_clock(B, c, back)
    tw = B[(B.clock >= 951) & (B.clock <= 960)].groupby('trade_date').close.mean(); tw.index = pd.to_datetime(tw.index); T['tw'] = tw
    T['pre'] = (T.c950 - T.c930) / T.adr; T['post'] = (T.c974 - T.c960) / T.adr
    if D is None:
        D = P.load(root, freq='daily'); D = D.set_index('trade_date') if 'trade_date' in D.columns else D
    D.index = pd.to_datetime(D.index)
    same = T.contract == T.contract.shift(1); pr = D.ret.reindex(T.index)
    T['same'] = same
    T['retA'] = np.where(same, T.c975 / T.c975.shift(1) - 1, pr)      # 16:15 to 16:15 (the VXN close clock); roll days from the panel
    T['retC'] = np.where(same, T.c960.fillna(T.lastrth) / T.c960.fillna(T.lastrth).shift(1) - 1, pr)      # 16:00 to 16:00 for the weekly chain
    return T


def iv_series(root, idx, v=None):
    if v is not None:
        return v.reindex(idx).ffill(limit=3)
    v = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', IVFILE[root]), parse_dates=['trade_date']).set_index('trade_date').close.astype(float).sort_index()
    return v.reindex(idx).ffill(limit=3)


def nowcast(T, iv):
    """The implied volatility at 14:45 of each session, from information known then: the prior close and the future's move since 16:15 yesterday, times a trailing beta
    (slope of the daily log change of the volatility index on the future's daily log return over the PRIOR 252 sessions)."""
    x = np.log1p(T.retA); y = np.log(iv).diff()
    beta = (x.rolling(BETA_WIN, min_periods=BETA_MIN).cov(y) / x.rolling(BETA_WIN, min_periods=BETA_MIN).var()).shift(1)
    move = np.log(T.p885 / T.c975.shift(1)).where(T.same, 0.0).fillna(0.0)
    return iv.shift(1) * np.exp(beta * move), beta


def reset_days(idx, nyse):
    s = pd.DatetimeIndex(sorted(set(idx) & set(nyse))); iso = s.isocalendar(); key = iso.year.to_numpy() * 100 + iso.week.to_numpy()
    all_n = pd.DatetimeIndex(sorted(nyse)); iso_n = all_n.isocalendar(); last_n = pd.Series(all_n, index=iso_n.year.to_numpy() * 100 + iso_n.week.to_numpy()).groupby(level=0).max()
    last = pd.Series(s, index=key).groupby(level=0).max()
    return pd.DatetimeIndex([d for wk, d in last.items() if last_n.get(wk) == d])       # the week's last NYSE session, and we hold its bars


def weekly_move(T, p, t):
    """The future's move from the last reset's 15:50-16:00 average to 15:49 today: same-contract pieces chained, roll days from the panel, nothing after 15:49 today."""
    i0, i1 = T.index.get_loc(p), T.index.get_loc(t); c0 = T.c960.iloc[i0] if np.isfinite(T.c960.iloc[i0]) else T.lastrth.iloc[i0]; tw0 = T.tw.iloc[i0] if np.isfinite(T.tw.iloc[i0]) else c0
    g = c0 / tw0
    for j in range(i0 + 1, i1):
        g *= 1 + (T.retC.iloc[j] if np.isfinite(T.retC.iloc[j]) else 0.0)
    cprev = T.c960.iloc[i1 - 1] if np.isfinite(T.c960.iloc[i1 - 1]) else T.lastrth.iloc[i1 - 1]
    if bool(T.same.iloc[i1]) and np.isfinite(T.c949.iloc[i1]) and np.isfinite(cprev):
        g *= T.c949.iloc[i1] / cprev
    return g - 1


def build(B, root, nyse=None, D=None, iv=None):
    """Every session with its dose as if it were a reset day (against the session 5 NYSE sessions back), and the true weekly resets flagged."""
    td = pd.to_datetime(B.trade_date); nyse = FC.nyse(td.min(), td.max()) if nyse is None else nyse
    T = session_table(B, root, nyse, D)
    iv = iv_series(root, T.index, iv); T['iv_prev'] = iv.shift(1); T['ivhat'], T['beta'] = nowcast(T, iv); T['iv_close'] = iv
    rb = reset_days(T.index, nyse); T['reset'] = T.index.isin(rb)
    G, Gst, R, PREV = (np.full(len(T), np.nan) for _ in range(4)); idx = T.index; rbpos = {d: i for i, d in enumerate(rb)}
    for i, t in enumerate(idx):
        if t in rbpos:
            if rbpos[t] == 0:
                continue
            p = rb[rbpos[t] - 1]
        else:
            if i < 5:
                continue
            p = idx[i - 5]
        if not (np.isfinite(T.ivhat.loc[p]) and np.isfinite(T.ivhat.loc[t])) or (t - p).days > 12:
            continue
        r = weekly_move(T, p, t); R[i] = r; PREV[i] = (t - p).days
        G[i] = dose(T.ivhat.loc[p], T.ivhat.loc[t], r, (t - p).days); Gst[i] = dose(T.iv_prev.loc[p], T.iv_prev.loc[t], r, (t - p).days)
    T['G'], T['G_stale'], T['r_week'], T['gap_days'] = G, Gst, R, PREV
    a = T.G.abs().where(T.reset); med = a.dropna().rolling(MED_WIN, min_periods=MED_MIN).median().shift(1)      # the trailing 52 resets' median size, known before today
    T['cut'] = med.reindex(T.index).ffill(); T['side'] = np.sign(T.G).where(T.G.abs() >= T.cut, 0.0).fillna(0.0); T['w'] = (T.G / T.cut).clip(-WCLIP, WCLIP)
    T['weekday'] = T.index.dayofweek
    return T


# ---------------------------------------------------------------- statistics
def stats(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n < 8:
        return dict(n=int(n), mean=(round(float(x.mean()), 5) if n else None))
    lo, hi = QV.block_ci(x, 0.90); se = x.std(ddof=1) / np.sqrt(n)
    return dict(n=int(n), mean=round(float(x.mean()), 5), se=round(float(se), 5), t=round(float(x.mean() / se), 2), p_one=round(float(QV.stationary_boot_p(x, reps=REPS, seed=SEED)), 4),
                ci90=[round(float(lo), 5), round(float(hi), 5)], win=round(float((x > 0).mean()), 3))


def money(side, T):
    pts = side * T.last10 * T.adr; m = np.isfinite(pts) & (side != 0)
    if not m.any():
        return dict(n=0)
    u = pts[m] * USD_PT - COST; ut = (side * T.last10)[m] * ADR_TODAY * USD_PT - COST
    return dict(n=int(m.sum()), pts=round(float(pts[m].mean()), 2), usd_own_range=round(float(u.mean()), 2), usd_today_range=round(float(ut.mean()), 2), total_own=round(float(u.sum()), 0),
                worst=round(float(u.min()), 0), best=round(float(u.max()), 0), without_best3=round(float((u.sum() - np.sort(u)[-3:].sum()) / max(1, len(u) - 3)), 2))


def diff_p(a, b, rng):
    a, b = (np.asarray(v, float)[np.isfinite(v)] for v in (a, b))
    if len(a) < 8 or len(b) < 8:
        return dict(diff=None)
    d = np.array([a[rng.integers(0, len(a), len(a))].mean() - b[rng.integers(0, len(b), len(b))].mean() for _ in range(REPS)])
    return dict(diff=round(float(a.mean() - b.mean()), 5), ci90=[round(float(v), 5) for v in np.quantile(d, [.05, .95])], p_one=round(float((d <= 0).mean()), 4))


def masks(T, root):
    ok = np.isfinite(T.last10) & np.isfinite(T.G) & (T.index >= pd.Timestamp(LO)) & (T.index <= pd.Timestamp(HI))
    live = ok & (T.index >= pd.Timestamp(LIVE[root])); pre = ok & (T.index <= pd.Timestamp(PRE_END))
    return ok, live, pre


def measure(T, root, vcc=None):
    """PRIMARY = the dose-weighted ten minutes on EVERY live reset: w x last10, w = dose / the trailing typical size, held to [-WCLIP, WCLIP] (w = 1 is a typical-size buy).
    TRADE RULE (the money read) = one MNQ with the dose on the resets of at least typical size. Everything else is described beside them, same pass, same code."""
    ok, live, pre = masks(T, root); x = T.side * T.last10; xw = T.w * T.last10; rng = np.random.default_rng(SEED); R = {}
    al = live & T.reset & np.isfinite(T.w); d = T.index[al]; half = d[len(d) // 2] if len(d) else pd.Timestamp(HI)
    R['primary'] = dict(stats(xw[al]), halves=[stats(xw[al & (T.index < half)]), stats(xw[al & (T.index >= half)])], split=str(half.date()),
                        buys=stats(xw[al & (T.w > 0)]), sells=stats(xw[al & (T.w < 0)]), mean_w2=round(float((T.w[al] ** 2).mean()), 3))
    tr = al & (T.side != 0)
    R['trade_rule'] = dict(stats(x[tr]), money=money(T.side.where(tr, 0), T), halves=[stats(x[tr & (T.index < half)]), stats(x[tr & (T.index >= half)])], long=stats(x[tr & (T.side > 0)]), short=stats(x[tr & (T.side < 0)]))
    R['by_year'] = {str(y): [int(v.size), round(float(v.mean()), 5)] for y, v in xw[al].groupby(T.index[al].year)}
    # the same measure where the product did not exist, and on the other weekdays of the live years
    pr = pre & T.reset & np.isfinite(T.w); wk = live & ~T.reset & np.isfinite(T.w)
    R['resets_before_the_product'] = dict(weighted=stats(xw[pr]), rule=stats(x[pr & (T.side != 0)])); R['other_weekdays_live'] = dict(weighted=stats(xw[wk]), rule=stats(x[wk & (T.side != 0)]))
    R['reset_minus_other_weekdays'] = diff_p(xw[al], xw[wk], rng); R['live_minus_before'] = diff_p(xw[al], xw[pr], rng)
    xs = np.sign(T.G) * T.last10; R['corr_dose_outcome'] = round(float(np.corrcoef(T.G[al], T.last10[al])[0, 1]), 4) if al.sum() > 10 else None
    q = T.G.abs()[al].rank(pct=True); R['sign_rule_by_size_third'] = [stats(xs[al][(q > lo) & (q <= hi)]) for lo, hi in ((0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1))]
    # other readings of the same days
    ws = (T.G_stale / T.cut).clip(-WCLIP, WCLIP)
    R['stale_volatility_version'] = stats((ws * T.last10)[al & np.isfinite(ws)]); R['week_direction_only'] = stats((np.sign(T.r_week) * T.w.abs() * T.last10)[al])
    R['before_and_after'] = dict(pre_1530_1550=stats((T.w * T.pre)[al]), post_1600_1614=stats((T.w * T.post)[al]))
    R['sides'] = dict(buys=int((al & (T.w > 0)).sum()), sells=int((al & (T.w < 0)).sum()), rule_long=int((tr & (T.side > 0)).sum()), rule_short=int((tr & (T.side < 0)).sum()),
                      sign_equals_week_direction=round(float((np.sign(T.G) == np.sign(T.r_week))[al].mean()), 3))
    if vcc is not None:
        v = vcc.reindex(T.index).fillna(0.0); st = np.where(v == 0, 'flat', np.where(v == np.sign(T.w), 'same', 'opposite'))
        R['against_the_live_vol_control_trade'] = {k: stats(xw[al & (st == k)]) for k in ('flat', 'same', 'opposite')}
        R['against_the_live_vol_control_trade']['its_own_result_on_reset_days'] = stats((v * T.last10)[al & (v != 0)])
        R['against_the_live_vol_control_trade']['its_own_result_on_other_days'] = stats((v * T.last10)[live & ~T.reset & (v != 0)])
    return R


def verdict(R):
    p = R['primary']; m = R['trade_rule'].get('money', {}); up = all((q.get('mean') or -1) > 0 for q in p.get('halves', [{}, {}]))
    if p.get('p_one', 1) <= 0.05 and up and m.get('usd_own_range', -1) > 0:
        return 'SHOWN'
    if p.get('p_one', 1) <= 0.20 and (p.get('mean') or -1) > 0 and m.get('usd_own_range', -1) > 0:
        return 'LEAN'
    return 'NOT SHOWN'


# ---------------------------------------------------------------- stages
def load_nq():
    B = BRM.V.frame('NQ', 'calib'); return B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True)


def counts():
    os.makedirs(OUT, exist_ok=True); T = build(load_nq(), 'NQ'); ok, live, pre = masks(T, 'NQ'); res = {}
    for nm, m in (('live', live), ('before', pre)):
        r = m & T.reset; tr = r & (T.side != 0)
        res[nm] = dict(resets=int(r.sum()), trades=int(tr.sum()), long=int((tr & (T.side > 0)).sum()), short=int((tr & (T.side < 0)).sum()), first=str(T.index[r].min().date()), last=str(T.index[r].max().date()),
                       dose_abs_quartiles=[round(float(v), 4) for v in T.G.abs()[r].quantile([.25, .5, .75])], other_weekday_trades=int((m & ~T.reset & (T.side != 0)).sum()),
                       sign_equals_week_direction=round(float((np.sign(T.G) == np.sign(T.r_week))[tr].mean()), 3), sign_equals_stale=round(float((np.sign(T.G) == np.sign(T.G_stale))[tr].mean()), 3))
    a = np.log(T.ivhat / T.iv_prev); b = np.log(T.iv_close / T.iv_prev); m = np.isfinite(a) & np.isfinite(b) & ok
    res['nowcast'] = dict(beta_median=round(float(T.beta[ok].median()), 2), beta_range=[round(float(T.beta[ok].min()), 2), round(float(T.beta[ok].max()), 2)],
                          corr_with_the_days_real_volatility_change=round(float(np.corrcoef(a[m], b[m])[0, 1]), 3), leverage_median=round(float(np.nanmedian(lev(T.ivhat[ok]))), 2),
                          leverage_range=[round(float(np.nanmin(lev(T.ivhat[ok]))), 2), round(float(np.nanmax(lev(T.ivhat[ok]))), 2)], weekday_of_resets=T.weekday[ok & T.reset].value_counts().sort_index().to_dict())
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def power():
    """Spread only (no signed mean is printed): the smallest true effect found 4 times in 5. For the weighted measure the effect is stated per typical-size reset (w = 1)."""
    T = build(load_nq(), 'NQ'); ok, live, pre = masks(T, 'NQ'); al = live & T.reset & np.isfinite(T.w); tr = al & (T.side != 0); adr = float(T.adr[al].median()); res = dict(median_adr_points=round(adr, 1), cost_adr=round(COST / USD_PT / adr, 5))
    def row(sd, n, scale=1.0):
        out = {}
        for k, z in (('shown_4_in_5', 1.645 + 0.842), ('lean_4_in_5', 0.842 + 0.842)):
            v = z * sd / np.sqrt(n) / scale; out[k] = dict(adr=round(v, 5), points=round(v * adr, 2), usd_before_cost=round(v * adr * USD_PT, 2), usd_at_todays_range=round(v * ADR_TODAY * USD_PT, 2))
        return out
    cen = (T.w * T.last10)[al]; cen = cen - cen.mean(); m2 = float((T.w[al] ** 2).mean())
    res['primary_weighted'] = dict(n=int(al.sum()), sd=round(float(cen.std(ddof=1)), 5), mean_w2=round(m2, 3), effect_per_typical_reset=row(float(cen.std(ddof=1)), int(al.sum()), m2))
    res['trade_rule'] = dict(n=int(tr.sum()), sd=round(float(T.last10[tr].std(ddof=1)), 5), effect=row(float(T.last10[tr].std(ddof=1)), int(tr.sum())))
    json.dump(res, open(os.path.join(OUT, 'power.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10..2025-05-16 NQ + ES 1-minute bars, VXN / VIX daily closes; nothing later', kind='EXPLORE', tests=1,
                            script='scripts/edge_plan/merqube_friday_reset.py', prereg='docs/WEEKLY_VOL_RESET_PREREG_20261213.md', claimSlug=CLAIM, ref='weekly vol reset 20261213',
                            label='Row 494: the weekly reset of a bank volatility-target index (rulebook: week\'s last session, 15:50-16:00); NQ counted, ES and the controls described', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    Bn = load_nq(); Be = VH.S.load('ES', VH.EXP[0], VH.EXP[1], held=False); T = build(Bn, 'NQ')
    days, side = VH.rule(VH.es_daily(Be), Bn, VH.EXP[0], VH.EXP[1])[:2]; vcc = pd.Series(np.asarray(side, float), index=pd.DatetimeIndex(days))
    res = dict(look=int(open(mk).read().strip()), NQ=measure(T, 'NQ', vcc)); res['verdict'] = verdict(res['NQ'])
    Te = build(Be, 'ES'); res['ES_described'] = {k: v for k, v in measure(Te, 'ES').items() if k in ('primary', 'trade_rule', 'resets_before_the_product', 'other_weekdays_live', 'corr_dose_outcome')}
    T.to_parquet(os.path.join(OUT, 'days_NQ.parquet')); Te.to_parquet(os.path.join(OUT, 'days_ES.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ---------------------------------------------------------------- self-test (synthetic bars only)
def synthetic(seed=3, a='2019-01-02', b='2021-03-31', skip=()):
    rng = np.random.default_rng(seed); nyse = FC.nyse(a, b); rows, px = [], 10000.0      # the calendar is wider than the bars, as in build()
    mins = np.arange(570, 1020)      # bar START minutes 09:30..16:59; clock = END minute
    for d in nyse[(nyse >= pd.Timestamp(a)) & (nyse <= pd.Timestamp(b))]:
        if d in skip:
            continue
        step = rng.normal(0, 1.2, len(mins)); c = px + np.cumsum(step); o = np.concatenate([[px], c[:-1]]); px = float(c[-1]) + rng.normal(0, 8)
        ns = (pd.Timestamp(d).tz_localize('America/New_York') + pd.to_timedelta(mins, unit='m')).tz_convert('UTC').asi8
        rows.append(pd.DataFrame(dict(contract='SYN', open=o, high=np.maximum(o, c) + 0.5, low=np.minimum(o, c) - 0.5, close=c, volume=10, trade_date=d, ns=ns, clock=(mins + 1).astype('int32'))))
    B = pd.concat(rows, ignore_index=True); td = pd.DatetimeIndex(sorted(B.trade_date.unique()))
    D = pd.DataFrame(dict(ret=0.0), index=td); day_c = B.groupby('trade_date').close.last(); r = np.log(day_c).diff().fillna(0.0)
    iv = pd.Series(20.0 * np.exp(np.cumsum(-4.0 * r.to_numpy() + rng.normal(0, 0.02, len(r)))), index=pd.to_datetime(day_c.index)).clip(8, 80)
    return B, nyse, D, iv


def selftest():
    ok = []
    ok.append(('leverage: 17.5 implied -> 2.0 (the prospectus example), 5 implied -> capped at 5', abs(float(lev(17.5)) - 2.0) < 1e-12 and float(lev(5.0)) == 5.0))
    ok.append(('dose: volatility down and the week up -> buy', float(dose(20, 16, 0.02)) > 0))
    ok.append(('dose: volatility up and the week down -> sell', float(dose(20, 26, -0.03)) < 0))
    ok.append(('dose: nothing changed -> only the fee drag, tiny and negative', -0.002 < float(dose(20, 20, 0.0)) < 0))
    ok.append(('dose: capped both weeks, flat week -> about zero', abs(float(dose(5, 6, 0.0))) < 0.002))
    B, nyse, D, iv = synthetic(); T = build(B, 'NQ', nyse=nyse, D=D, iv=iv)
    fr = T.index[T.reset]; ok.append(('resets: one a week, all Fridays when no Friday is shut', len(fr) > 100 and set(fr.dayofweek) <= {3, 4} and (fr.dayofweek == 4).mean() > 0.9))
    hol = [d for d in pd.date_range('2019-01-01', '2021-03-31', freq='W-FRI') if d not in set(nyse)]
    ok.append(('a week whose Friday is shut resets on its last open day', all(T.reset.loc[max(x for x in T.index if x < h and (h - x).days < 5)] for h in hol) and len(hol) >= 2))
    f = fr[60]; B2, _, _, _ = synthetic(); miss = B2[~((pd.to_datetime(B2.trade_date) == f))]; T3 = build(miss, 'NQ', nyse=nyse, D=D, iv=iv)
    wk = [x for x in T3.index if x.isocalendar()[:2] == f.isocalendar()[:2]]; ok.append(('a reset day with no bars: no other day of that week is called the reset', not T3.reset.loc[wk].any()))
    # no peeking: change every bar from 15:49 on that Friday, and that Friday's volatility close: its dose and side must not move
    Bx = B.copy(); m = (pd.to_datetime(Bx.trade_date) == f) & (Bx.clock >= 950); Bx.loc[m, ['open', 'high', 'low', 'close']] *= 1.07; ivx = iv.copy(); ivx.loc[f] *= 1.5
    Tx = build(Bx, 'NQ', nyse=nyse, D=D, iv=ivx)
    ok.append(('no peeking: bars from 15:49 and the same-day volatility close do not change the dose', abs(T.G.loc[f] - Tx.G.loc[f]) < 1e-12 and T.side.loc[f] == Tx.side.loc[f] and np.isfinite(T.G.loc[f])))
    ok.append(('...but they do change the ten-minute outcome (the test can see a difference)', abs(T.last10.loc[f] - Tx.last10.loc[f]) > 0 or abs(T.post.loc[f] - Tx.post.loc[f]) > 0))
    By = B.copy(); m = (pd.to_datetime(By.trade_date) == f) & (By.clock == 885); By.loc[m, 'close'] *= 0.97; Ty = build(By, 'NQ', nyse=nyse, D=D, iv=iv)
    ok.append(('a fall by 14:45 raises the nowcast volatility and lowers the dose', Ty.ivhat.loc[f] > T.ivhat.loc[f] and Ty.G.loc[f] < T.G.loc[f]))
    ok.append(('the size cut is known before the day: it uses earlier resets only', abs(T.cut.loc[f] - T.G.abs().where(T.reset).dropna().loc[:f].iloc[:-1].tail(MED_WIN).median()) < 1e-12))
    # a planted effect is found with the right sign, and nothing is found in noise
    Tp = T.copy(); rng = np.random.default_rng(1); Tp['last10'] = 0.08 * np.sign(Tp.G).fillna(0) + rng.normal(0, 0.05, len(Tp))      # 0.08 of the synthetic range is above the 3-dollar cost
    old = LIVE['NQ']; LIVE['NQ'] = '2019-06-01'
    try:
        Rp = measure(Tp, 'NQ'); Tn = T.copy(); Tn['last10'] = rng.normal(0, 0.05, len(Tn)); Rn = measure(Tn, 'NQ')
    finally:
        LIVE['NQ'] = old
    ok.append(('a planted push with the dose is found by both measures (p <= 0.05, right sign) and called SHOWN', Rp['primary']['mean'] > 0.03 and Rp['primary']['p_one'] <= 0.05 and Rp['trade_rule']['mean'] > 0.04 and Rp['trade_rule']['money']['usd_own_range'] > 0 and verdict(Rp) == 'SHOWN'))
    ok.append(('pure noise is not called SHOWN', verdict(Rn) != 'SHOWN'))
    ok.append(('the weight is the dose over the trailing typical size, held to +-2', float(T.w.abs().max()) <= WCLIP and abs(T.w.loc[f] - np.clip(T.G.loc[f] / T.cut.loc[f], -WCLIP, WCLIP)) < 1e-12))
    ok.append(('money: dollars = points x 2 - 3', abs(money(pd.Series([1.0]), pd.DataFrame(dict(last10=[0.01], adr=[500.0])))['usd_own_range'] - (0.01 * 500 * 2 - 3)) < 1e-9))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    print(f'{sum(bool(v) for _, v in ok)} of {len(ok)} passed'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'power': power, 'run': run}[sys.argv[1]]()
