"""Statistical Edge Model, bar-based features at every decision point (docs/STAT_MODEL_DESIGN_20261130.md section 12; events from events.py).
Causal: a feature at an event uses the stitched 1-minute bars with start <= the event's bar_ts (that bar closed at the decision time, cv-118), daily
series strictly before the event's trade date (VIX family, prior-session levels), CFTC reports only from their release time, calendar events by their
scheduled time. Relative: ADR20 units, or a ratio to the median of the same session minute over the prior 20 sessions (hr-003). No outcome is read.
Families here: volatility / day size, VIX + VX term structure (contango), pace + RVOL + minute order flow (bars carry buyer / seller volume),
support / resistance distances, auction / profile, move shape, calendar, clock, cross-market (ES, ZN, VX), positioning (COT).
Tick-only families (large trades, 500-contract bar speed, defended-level fights) are in features_ticks.py.
Writes scratch/stat_model/features_bars_<ROOT>.parquet (one row per event, keyed by decision_ts).
Usage: scratch/.venv/bin/python scripts/stat_model/features_bars.py --root NQ"""
import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_value_area import compute_profile  # noqa: E402  (house computeProfile convention, hr-021 / hr-022)
import importlib.util as _ilu  # noqa: E402
_spec = _ilu.spec_from_file_location('sm_events', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'events.py'))   # not scripts/msm/events.py
_sme = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_sme)
adr20_by_session = _sme.adr20_by_session
ET = 'America/New_York'
EPS = 1e-9


# ---------- shared helpers ----------
def load_stitched(root):
    st = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'))
    st = st.join(adr20_by_session(st), on='trade_date')
    et = st.index.tz_convert(ET)
    st['msess'] = ((et.tz_localize(None) + pd.Timedelta(hours=6)) - pd.DatetimeIndex(st.trade_date)).total_seconds().astype(int) // 60   # minutes since 18:00 ET
    st['etmin'] = et.hour * 60 + et.minute
    st['rth'] = (st.etmin >= 570) & (st.etmin < 960)
    same = st.contract.eq(st.contract.shift())
    st['dclose'] = st.close.diff().where(same)
    return st


def same_minute_ratio(st, col, window=20):
    """x / median of x at the same session minute over the prior `window` sessions (causal: shift by one session)."""
    pv = st.pivot_table(index='trade_date', columns='msess', values=col, aggfunc='first')
    med = pv.rolling(window, min_periods=window // 2).median().shift(1)
    m = med.stack().rename('_med').reset_index()
    j = st[['trade_date', 'msess']].merge(m, on=['trade_date', 'msess'], how='left')['_med'].to_numpy()
    return st[col].to_numpy(float) / (j + EPS)


def roll_sum(s, k):
    return s.rolling(k, min_periods=max(1, k // 2)).sum()


# ---------- volatility / day size ----------
def f_volatility(st):
    f = pd.DataFrame(index=st.index)
    a = st.adr20
    sq = st.dclose ** 2
    for k in (5, 15, 30, 60):
        f[f'rv_{k}'] = np.sqrt(roll_sum(sq, k)) / a
    g = st.groupby('trade_date')
    f['rv_sess'] = np.sqrt(g['dclose'].transform(lambda x: (x ** 2).cumsum())) / a
    f['range_sess_adr'] = (g['high'].cummax() - g['low'].cummin()) / a
    st['_rv15'] = f['rv_15']
    f['rv_15_rel'] = same_minute_ratio(st, '_rv15')
    daily = st.groupby('trade_date').adr20.first()
    f['adr_regime'] = (st.adr20 / st.trade_date.map(daily.rolling(250, min_periods=60).median().shift(1))).to_numpy()
    f['bar_range_adr'] = (st.high - st.low) / a
    return f


# ---------- pace, RVOL, minute order flow ----------
def f_flow(st):
    f = pd.DataFrame(index=st.index)
    v, buy, sell, n = st.volume.astype(float), st.ask_volume.astype(float), st.bid_volume.astype(float), st.trades.astype(float)
    for k in (1, 5, 15, 60):
        f[f'delta_{k}'] = (roll_sum(buy, k) - roll_sum(sell, k)) / (roll_sum(v, k) + EPS)
    for k in (5, 15, 60):
        st[f'_v{k}'] = roll_sum(v, k)
        f[f'rvol_{k}'] = same_minute_ratio(st, f'_v{k}')
    st['_n15'] = roll_sum(n, 15)
    f['trades_15_rel'] = same_minute_ratio(st, '_n15')
    f['avg_trade_size_15'] = roll_sum(v, 15) / (roll_sum(n, 15) + EPS)
    st['_ats'] = f['avg_trade_size_15']
    f['avg_trade_size_15_rel'] = same_minute_ratio(st, '_ats')
    g = st.groupby('trade_date')
    cv = g['volume'].cumsum().astype(float)
    st['_cv'] = cv
    f['rvol_sess'] = same_minute_ratio(st, '_cv')
    f['cum_delta_sess'] = (g['ask_volume'].cumsum() - g['bid_volume'].cumsum()) / (cv + EPS)
    px15 = st.close.diff(15).where(st.contract.eq(st.contract.shift(15))) / st.adr20
    f['ret_15_adr'] = px15
    f['flow_price_div_15'] = np.sign(f['delta_15']) - np.sign(px15)          # -2 .. 2: flow and price disagree
    f['vol_accel'] = roll_sum(v, 5) / (roll_sum(v, 15) / 3 + EPS)              # last 5 min vs the 15-min pace
    return f


# ---------- support / resistance, auction / profile ----------
def prior_rth_levels(st):
    """Per trade date: the PRIOR RTH session's high, low, close and value area (house computeProfile), plus this session's RTH open / IB."""
    rows = {}
    for d, g in st[st.rth].groupby('trade_date'):
        prof = compute_profile(g.high.to_numpy(float), g.low.to_numpy(float), g.volume.to_numpy(float))
        ib = g[g.etmin < 630]
        rows[d] = dict(rth_contract=g.contract.iloc[-1], rth_high=g.high.max(), rth_low=g.low.min(), rth_close=g.close.iloc[-1], rth_open=g.open.iloc[0],
                       poc=prof[0] if prof else np.nan, vah=prof[1] if prof else np.nan, val=prof[2] if prof else np.nan,
                       ib_high=ib.high.max() if len(ib) >= 55 else np.nan, ib_low=ib.low.min() if len(ib) >= 55 else np.nan)
    lv = pd.DataFrame.from_dict(rows, orient='index').sort_index()
    prior = lv[['rth_contract', 'rth_high', 'rth_low', 'rth_close', 'poc', 'vah', 'val']].shift(1).add_prefix('pd_')
    return prior.join(lv[['rth_open', 'ib_high', 'ib_low']])


def vwap(st, mask_start):
    """Session-anchored VWAP and its volume-weighted sd; anchored at each session start (mask_start rows begin a new anchor)."""
    tp = (st.high + st.low + st.close) / 3
    v = st.volume.astype(float)
    key = mask_start.cumsum()
    cv = v.groupby(key).cumsum()
    w = (tp * v).groupby(key).cumsum() / (cv + EPS)
    var = ((tp ** 2) * v).groupby(key).cumsum() / (cv + EPS) - w ** 2
    return w, np.sqrt(var.clip(lower=0))


def f_levels(st):
    f = pd.DataFrame(index=st.index)
    a, c = st.adr20, st.close
    lv = prior_rth_levels(st)
    L = st[['trade_date']].join(lv, on='trade_date')
    same_pd = (L.pd_rth_contract == st.contract).to_numpy()            # M5 (Opus review): a level from another contract is NaN (roll gap)
    for k in ('pd_rth_high', 'pd_rth_low', 'pd_rth_close', 'pd_poc', 'pd_vah', 'pd_val'):
        f[f'd_{k}'] = ((c - L[k]) / a).where(same_pd)
    after_ib = st.etmin >= 630
    f['d_ib_high'] = ((c - L.ib_high) / a).where(after_ib & st.rth)
    f['d_ib_low'] = ((c - L.ib_low) / a).where(after_ib & st.rth)
    f['ib_range_adr'] = ((L.ib_high - L.ib_low) / a).where(after_ib & st.rth)
    g = st.groupby('trade_date')
    on = st.msess < 930                                   # Globex part of the session before 09:30
    on_hi = st.high.where(on).groupby(st.trade_date).transform('max')
    on_lo = st.low.where(on).groupby(st.trade_date).transform('min')
    f['d_on_high'] = ((c - on_hi) / a).where(~on)
    f['d_on_low'] = ((c - on_lo) / a).where(~on)
    f['on_range_adr'] = ((on_hi - on_lo) / a).where(~on)
    f['d_sess_high'] = (c - g['high'].cummax()) / a
    f['d_sess_low'] = (c - g['low'].cummin()) / a
    f['gap_adr'] = ((L.rth_open - L.pd_rth_close) / a).where(st.rth)
    f['open_vs_prior_value'] = np.select([L.rth_open > L.pd_vah, L.rth_open < L.pd_val], [1.0, -1.0], 0.0)
    f.loc[~st.rth, 'open_vs_prior_value'] = np.nan
    f['d_rth_open'] = ((c - L.rth_open) / a).where(st.rth)
    sess_open = g['open'].transform('first')
    f['d_sess_open'] = (c - sess_open) / a
    w, sd = vwap(st, st.trade_date.ne(st.trade_date.shift()))
    f['d_vwap_sess'] = (c - w) / a
    f['z_vwap_sess'] = (c - w) / (sd + EPS)
    f['vwap_sess_slope_15'] = (w - w.shift(15)) / a
    rth_start = st.rth & ~st.rth.shift(fill_value=False)
    wr, sdr = vwap(st, rth_start | (st.trade_date.ne(st.trade_date.shift())))
    f['d_vwap_rth'] = ((c - wr) / a).where(st.rth)
    f['z_vwap_rth'] = ((c - wr) / (sdr + EPS)).where(st.rth)
    td = pd.to_datetime(st.trade_date)
    wk = td.dt.to_period('W-SUN')
    mo = td.dt.to_period('M')
    wopen = st.open.groupby(wk).transform('first')
    mopen = st.open.groupby(mo).transform('first')
    wct = st.contract.groupby(wk).transform('first')
    mct = st.contract.groupby(mo).transform('first')
    f['d_week_open'] = ((c - wopen) / a).where(wct == st.contract)      # M5: NaN when the week / month opened on another contract
    f['d_month_open'] = ((c - mopen) / a).where(mct == st.contract)
    whl = st.groupby(wk).agg(h=('high', 'max'), l=('low', 'min'), c0=('contract', 'first'), n=('contract', 'nunique')).shift(1)
    pw_ok = (wk.map(whl.c0).to_numpy() == st.contract.to_numpy()) & (wk.map(whl.n).to_numpy() == 1)
    f['d_pw_high'] = ((c - wk.map(whl.h).to_numpy()) / a).where(pw_ok)
    f['d_pw_low'] = ((c - wk.map(whl.l).to_numpy()) / a).where(pw_ok)
    f['d_round_100'] = ((c - (c / 100).round() * 100) / a)
    lvl = f[[k for k in f.columns if k.startswith('d_') and k not in ('d_round_100', 'd_sess_open', 'd_rth_open')]]
    f['confluence_005'] = (lvl.abs() < 0.05).sum(axis=1)
    f['pullback_from_high'] = (g['high'].cummax() - c) / (g['high'].cummax() - g['low'].cummin() + EPS)
    f['va_width_prior_adr'] = (L.pd_vah - L.pd_val) / a
    f['ext_beyond_ib'] = (np.maximum(st.high.groupby(st.trade_date).cummax() - L.ib_high, 0) / a
                          - np.maximum(L.ib_low - st.low.groupby(st.trade_date).cummin(), 0) / a).where(after_ib & st.rth)
    return f


# ---------- move shape ----------
def f_shape(st):
    """Consecutive higher 15-minute lows / lower highs among the COMPLETED 15-minute blocks of the session (the grind), and block-level
    pullback depth. A block is complete once its last minute has closed, so a minute uses only blocks before its own."""
    f = pd.DataFrame(index=st.index)
    blk = st.msess // 15
    bl = st.groupby([st.trade_date, blk]).agg(lo=('low', 'min'), hi=('high', 'max'))
    hl = np.zeros(len(bl)); lh = np.zeros(len(bl))
    prev_d = None; run_h = run_l = 0; plo = phi = None
    for i, ((d, b), r) in enumerate(bl.iterrows()):
        if d != prev_d:
            run_h = run_l = 0; plo = phi = None
        if plo is not None:
            run_h = run_h + 1 if r.lo > plo else 0
            run_l = run_l + 1 if r.hi < phi else 0
        hl[i], lh[i] = run_h, run_l
        plo, phi, prev_d = r.lo, r.hi, d
    bl['hl_run'], bl['lh_run'] = hl, lh
    key = pd.MultiIndex.from_arrays([st.trade_date, blk - 1])      # the last COMPLETED block (cv-118 at block level)
    j = bl.reindex(key)
    f['higher_lows_15m'] = j.hl_run.to_numpy()
    f['lower_highs_15m'] = j.lh_run.to_numpy()
    f.loc[(st.msess % 15 == 14).to_numpy(), 'higher_lows_15m'] = bl.reindex(pd.MultiIndex.from_arrays([st.trade_date, blk])).hl_run.to_numpy()[(st.msess % 15 == 14).to_numpy()]
    f.loc[(st.msess % 15 == 14).to_numpy(), 'lower_highs_15m'] = bl.reindex(pd.MultiIndex.from_arrays([st.trade_date, blk])).lh_run.to_numpy()[(st.msess % 15 == 14).to_numpy()]
    return f


# ---------- clock ----------
def f_clock(st):
    f = pd.DataFrame(index=st.index)
    f['msess'] = st.msess
    f['min_since_rth_open'] = st.etmin - 570
    f['dow'] = pd.to_datetime(st.trade_date).dt.dayofweek
    em = st.etmin
    f['phase'] = np.select([(em >= 1080) | (em < 120), em < 300, em < 510, em < 570, em < 600, em < 690, em < 810, em < 900, em < 960],
                           [0, 1, 2, 3, 4, 5, 6, 7, 8], 9)       # Asia, London, Europe late, pre-open, open, morning, lunch, afternoon, close, post
    return f


# ---------- calendar ----------
def load_calendar():
    a = pd.read_csv(os.path.join(ROOT, 'scripts', 'stat_model', 'data', 'event_calendar_2016_2022.csv'))
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'ml_meta_labeling'))
    from db import get_connection
    cur = get_connection().cursor()
    cur.execute("SELECT event_date::text, event_type, event_time_et::text FROM event_calendar WHERE event_type IN ('CPI','NFP','FOMC_DECISION','FOMC_UNSCHED')")
    b = pd.DataFrame(cur.fetchall(), columns=['event_date', 'event_type', 'event_time_et'])
    # Opus final review MF-E: event_calendar (DB) ends 2026-12-10 and nothing adds future dates; official 2027 BLS / Fed dates (fetched 2026-12-01)
    # fill in only AFTER the DB's last date, so the DB wins once the 2027 rows are loaded there (flag event_calendar_2027_dates_20261201).
    c = pd.read_csv(os.path.join(ROOT, 'scripts', 'stat_model', 'data', 'event_calendar_2027.csv'))
    c = c[c.event_date > b.event_date.max()]
    cal = pd.concat([a[['event_date', 'event_type', 'event_time_et']], b[b.event_date > '2022-12-31'], c[['event_date', 'event_type', 'event_time_et']]],
                    ignore_index=True)
    cal['ts'] = pd.to_datetime(cal.event_date + ' ' + cal.event_time_et.str.slice(0, 5)).dt.tz_localize(ET).dt.tz_convert('UTC')
    cal['kind'] = cal.event_type.str.replace('_DECISION', '').str.replace('_UNSCHED', '')
    return cal.sort_values('ts')


def third_friday(y, m):
    d = pd.Timestamp(y, m, 1)
    return d + pd.Timedelta(days=(4 - d.dayofweek) % 7 + 14)


def f_calendar(ev):
    """Per event (decision_ts): minutes to the next / since the last scheduled release of each kind (capped at two days), release-day flags,
    OPEX / quad witching, days to the quarterly expiry, month end. All schedules are public in advance."""
    f = pd.DataFrame(index=ev.index)
    cal = load_calendar()
    t = ev.decision_ts.dt.tz_convert('UTC').dt.as_unit('ns').astype('int64').to_numpy()          # ns since epoch (tz-aware -> int, no object arrays)
    cap = 2880.0
    sched = cal.event_type != 'FOMC_UNSCHED'                           # M6 (Opus review): an unscheduled action is unknown before it happens
    for k in ('CPI', 'NFP', 'FOMC'):
        ts = np.sort(cal.ts[cal.kind == k].dt.tz_convert('UTC').dt.as_unit('ns').astype('int64').to_numpy())
        tss = np.sort(cal.ts[(cal.kind == k) & sched].dt.tz_convert('UTC').dt.as_unit('ns').astype('int64').to_numpy())
        i = np.searchsorted(ts, t, side='left')
        j = np.searchsorted(tss, t, side='left')
        nxt = np.where(j < len(tss), (tss[np.minimum(j, len(tss) - 1)] - t) / 6e10, cap)
        prv = np.where(i > 0, (t - ts[np.maximum(i - 1, 0)]) / 6e10, cap)
        f[f'min_to_{k.lower()}'] = np.minimum(nxt, cap)
        f[f'min_since_{k.lower()}'] = np.minimum(prv, cap)
        days = set(cal.event_date[(cal.kind == k) & sched])
        f[f'{k.lower()}_day'] = ev.trade_date.dt.strftime('%Y-%m-%d').isin(days).astype(int)
    td = ev.trade_date
    tf = td.map(lambda d: third_friday(d.year, d.month))
    f['opex_day'] = (td == tf).astype(int)
    f['quad_witch'] = ((td == tf) & td.dt.month.isin([3, 6, 9, 12])).astype(int)
    qm = ((td.dt.month - 1) // 3 + 1) * 3
    qexp = [third_friday(y, m) for y, m in zip(td.dt.year, qm)]
    qexp = pd.Series(qexp, index=td.index)
    qexp = qexp.where(qexp >= td, [third_friday(y + (m == 12), 3 if m == 12 else m + 3) for y, m in zip(td.dt.year, qm)])
    f['days_to_quarterly_expiry'] = (qexp - td).dt.days
    f['month_end'] = (td + pd.offsets.BDay(1)).dt.month.ne(td.dt.month).astype(int)
    return f


# ---------- cross-market ----------
def other_root_minutes(root):
    o = load_stitched(root)
    f = pd.DataFrame(index=o.index)
    a = o.adr20
    same15 = o.contract.eq(o.contract.shift(15)); same60 = o.contract.eq(o.contract.shift(60))
    f[f'{root}_ret_15'] = (o.close.diff(15) / a).where(same15)
    f[f'{root}_ret_60'] = (o.close.diff(60) / a).where(same60)
    f[f'{root}_ret_sess'] = (o.close - o.groupby('trade_date').open.transform('first')) / a
    v = o.volume.astype(float)
    f[f'{root}_delta_15'] = (roll_sum(o.ask_volume.astype(float), 15) - roll_sum(o.bid_volume.astype(float), 15)) / (roll_sum(v, 15) + EPS)
    f[f'_{root}_r1'] = o.dclose / a
    return f


VX_MONTHS = {c: i + 1 for i, c in enumerate('FGHJKMNQUVXZ')}


def vx_expiry(code):
    """CBOE VX final settlement: the Wednesday 30 days before the third Friday of the FOLLOWING month (public schedule; exchange-holiday shifts ignored).
    Replaces the last-bar-date proxy, which made still-trading contracts expire 'today' (front / second could swap, Opus review S2)."""
    m, y = VX_MONTHS[code[2]], 2000 + int(code[3:5])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return (third_friday(ny, nm) - pd.Timedelta(days=30)).normalize()


def vx_term_structure():
    """Per minute: VX front and second contract (the two nearest expiries after the trade date), their last closes (forward-filled within 30
    minutes), spread and slope (contango > 0), and the front's 15-MINUTE change (time-based, NaN across a front-contract switch)."""
    frames = []
    for p in glob.glob(os.path.join(SM, 'bars_1m', 'VX*_FUT_CFE.parquet')):
        b = pd.read_parquet(p, columns=['close'])
        b['c'] = os.path.basename(p).split('_')[0]
        frames.append(b)
    vx = pd.concat(frames)
    exp = pd.Series({c: vx_expiry(c) for c in vx.c.unique()})
    wide = vx.reset_index().pivot_table(index='ts_utc', columns='c', values='close', aggfunc='last').sort_index().ffill(limit=30)
    td = (wide.index.tz_convert(ET).tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    order = exp.sort_values()
    f1 = np.full(len(wide), np.nan); f2 = np.full(len(wide), np.nan); fn = np.full(len(wide), '', dtype=object)
    names = list(order.index); ex = order.to_numpy()
    for d in np.unique(td):
        live = [n for n, e in zip(names, ex) if e > d][:2]
        rows = np.where(td == d)[0]
        if len(live) == 2 and live[0] in wide and live[1] in wide:
            f1[rows] = wide[live[0]].to_numpy()[rows]; f2[rows] = wide[live[1]].to_numpy()[rows]; fn[rows] = live[0]
    out = pd.DataFrame({'vx_front': f1, 'vx_second': f2}, index=wide.index)
    out['vx_spread'] = out.vx_second - out.vx_front
    out['vx_slope'] = out.vx_spread / out.vx_front
    prev_t = out.index - pd.Timedelta(minutes=15)
    prev_v = out.vx_front.reindex(prev_t).to_numpy()
    prev_n = pd.Series(fn, index=out.index).reindex(prev_t).to_numpy()
    out['vx_front_chg_15'] = np.where(prev_n == fn, out.vx_front.to_numpy() - prev_v, np.nan)
    return out


# ---------- VIX family (daily, prior closes) ----------
def f_vix_daily(trade_dates):
    s = {}
    for sym in ('VIX', 'VIX9D', 'VXN', 'VVIX'):
        d = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', f'iv_daily_{sym}.csv'), usecols=['trade_date', 'close'])
        s[sym] = d.set_index(pd.to_datetime(d.trade_date)).close.astype(float).sort_index()
    df = pd.DataFrame(s)
    out = pd.DataFrame(index=df.index)
    out['vix'] = df.VIX
    out['vix_chg1'] = np.log(df.VIX / df.VIX.shift(1))
    out['vix_chg5'] = np.log(df.VIX / df.VIX.shift(5))
    out['vix_trend_down'] = (df.VIX < df.VIX.rolling(5).mean()).astype(float)
    out['vix_pct_252'] = df.VIX.rolling(252, min_periods=126).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)
    out['vix9d_vix'] = df.VIX9D / df.VIX
    out['vix_vxn'] = df.VIX / df.VXN
    out['vvix'] = df.VVIX
    prior = out.shift(1)                                              # known before the trade date's session: the PRIOR close
    idx = pd.DatetimeIndex(sorted(set(trade_dates)))
    res = prior.reindex(prior.index.union(idx)).ffill().reindex(idx)
    # MF-B (Opus final review 2026-12-01): CBOE publishes trade date d's row only after the 16:20 forward run, so for a d past the file's last
    # date the shift(1)+ffill above would hand d the close from TWO rows back. The close known before d is the file's last close (history,
    # where d always has its own row, is unchanged).
    late = idx > out.index.max()
    if late.any():
        res.loc[late] = out.ffill().iloc[-1].values
    return res


# ---------- positioning (CFTC TFF) ----------
def f_cot(ev):
    c = pd.read_parquet(os.path.join(SM, 'cot_tff_2016_2026.parquet'))
    out = pd.DataFrame(index=ev.index)
    t = ev.decision_ts.dt.tz_convert(ET).dt.tz_localize(None)
    for ser, tag in (('NQ_CONSOL', 'nq'), ('ES_CONSOL', 'es'), ('VX', 'vx')):
        g = c[c.series == ser].sort_values('as_of_date').copy()
        oi = g.Open_Interest_All.astype(float)
        g['lev'] = (g.Lev_Money_Positions_Long_All - g.Lev_Money_Positions_Short_All) / oi
        g['am'] = (g.Asset_Mgr_Positions_Long_All - g.Asset_Mgr_Positions_Short_All) / oi
        g['dl'] = (g.Dealer_Positions_Long_All - g.Dealer_Positions_Short_All) / oi
        for k in ('lev', 'am', 'dl'):
            g[f'{k}_pct'] = g[k].rolling(156, min_periods=52).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)
        g['lev_chg'] = g.lev.diff()
        g['avail'] = pd.to_datetime(g.available_from_et)
        g['asof_dt'] = pd.to_datetime(g.as_of_date)
        g = g.sort_values(['avail', 'asof_dt'], kind='mergesort')
        g = g[g['asof_dt'] >= g['asof_dt'].cummax()]                              # S1 (Opus review): a stale backlog report never replaces a newer one
        m = pd.merge_asof(pd.DataFrame({'t': t.values, 'i': np.arange(len(t))}).sort_values('t'), g[['avail', 'lev', 'lev_pct', 'am_pct', 'dl_pct', 'lev_chg']],
                          left_on='t', right_on='avail', direction='backward').sort_values('i')
        for k in ('lev', 'lev_pct', 'am_pct', 'dl_pct', 'lev_chg'):
            out[f'cot_{tag}_{k}'] = m[k].to_numpy()
    d = ev.trade_date.reset_index(drop=True)
    shut = ((d >= '2018-12-22') & (d <= '2019-03-22')) | ((d >= '2025-10-01') & (d <= '2026-01-13'))   # S1: shutdown + 8 weeks, catch-up dates not fetched
    out.loc[shut.to_numpy(), :] = np.nan
    return out


# ---------- assembly ----------
def at(frame, ts, tol_min=0):
    """Rows of a minute-indexed frame at the event bar starts; with tol_min > 0 the last row at or before each ts within tol_min minutes."""
    frame = frame[~frame.index.duplicated(keep='last')].sort_index()
    if tol_min == 0:
        return frame.reindex(ts).reset_index(drop=True)
    m = pd.merge_asof(pd.DataFrame({'ts': ts}), frame.rename_axis('fts').reset_index(), left_on='ts', right_on='fts',
                      direction='backward', tolerance=pd.Timedelta(minutes=tol_min))
    return m.drop(columns=['ts', 'fts'])


def build(root, tag='v2'):
    ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'))
    ts = pd.DatetimeIndex(ev.bar_ts)
    st = load_stitched(root)
    parts = [ev[['decision_ts', 'trade_date', 'session', 'cusum_side', 'adr20']].reset_index(drop=True)]
    for fn in (f_volatility, f_flow, f_levels, f_shape, f_clock):
        parts.append(at(fn(st), ts).astype('float32'))
        print('  family', fn.__name__, 'done', flush=True)
    nq_r1 = (st.dclose / st.adr20).rename('_r1')
    del st
    xidx = 'ES' if root == 'NQ' else 'NQ'                              # the other equity index; bonds are always ZN
    for other in (xidx, 'ZN'):
        o = other_root_minutes(other)
        r1 = o.pop(f'_{other}_r1')
        parts.append(at(o, ts, tol_min=5).astype('float32'))
        if other == xidx:
            j = pd.concat([nq_r1, r1], axis=1, join='inner')
            corr = j.iloc[:, 0].rolling(60, min_periods=30).corr(j.iloc[:, 1]).rename('self_x_corr_60')
            parts.append(at(corr.to_frame(), ts, tol_min=5).astype('float32'))
        print('  cross', other, 'done', flush=True)
    parts.append(at(vx_term_structure(), ts, tol_min=30).astype('float32'))
    F = pd.concat(parts, axis=1)
    F['self_minus_x_sess'] = F.d_sess_open - F[f'{xidx}_ret_sess']
    vixd = f_vix_daily(ev.trade_date)
    F = F.join(vixd, on='trade_date')
    F['vx_basis'] = F.vx_front - F.vix
    F = pd.concat([F, f_calendar(ev).reset_index(drop=True), f_cot(ev).reset_index(drop=True)], axis=1)
    F.to_parquet(os.path.join(SM, f'features_bars_{root}_{tag}.parquet'), index=False)
    return F


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    F = build(ap.parse_args().root)
    na = F.isna().mean().sort_values(ascending=False)
    print(F.shape, 'features; most-missing:', na.head(12).round(3).to_dict())
