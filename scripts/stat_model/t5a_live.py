"""T5A Move-Size Forecast live scorer for NQ (read-only; NEVER places, changes, or reads orders; no DB writes).
Every minute (closed 1-minute bars only, cv-118) it:
  1. Builds today's session so far from live Sierra .scid ticks (sidecar.live_session / ingest_scid chunked tail, hr-028).
  2. Detects today's CUSUM events with events.py (same H_ADR and causal adr20, reset at session start / contract change).
  3. Computes the exact nightly feature row (features_bars + features_v3_fix + features_htf + features_ticks + t5_size x1/x2).
  4. Predicts with the in-force window model (model_t5a_NQ_<window>.txt) and computes causal pct60 (trailing 60 sessions + earlier today).
  5. Writes scratch/stat_model/v3/live/NQ_t5a_live.json atomically and serves health JSON on 127.0.0.1:8909.
FAIL CLOSED: if history (stitched_1m_NQ / events_NQ / features_bars_NQ_v3 / features_htf_NQ) is older than the previous trading day,
state = STALE_HISTORY and nothing is scored.

Usage:
  scratch/.venv/bin/python -I scripts/stat_model/t5a_live.py [--port 8909] [--out PATH] [--data-dir DIR]
  scratch/.venv/bin/python -I scripts/stat_model/t5a_live.py --replay 2026-11-27 [--source store|scid] [--data-dir DIR]
"""
import argparse
import datetime
import glob
import json
import math
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for sub in (HERE, os.path.join(HERE, 'next_tests'), os.path.join(ROOT, 'scripts', 'msm'),
            os.path.join(ROOT, 'scripts', 'grind_up'), os.path.join(ROOT, 'scripts')):
    if sub not in sys.path:
        sys.path.insert(0, sub)

import importlib.util as _ilu
import store  # noqa: E402
_ev_spec = _ilu.spec_from_file_location('sm_events', os.path.join(HERE, 'events.py'))
SM_EV = _ilu.module_from_spec(_ev_spec)
_ev_spec.loader.exec_module(SM_EV)
import features_bars as FB  # noqa: E402
import features_v3_fix as FV3  # noqa: E402
import features_htf as FH  # noqa: E402
import features_ticks as FT  # noqa: E402
import forward_model as FM  # noqa: E402
import break_inside_live as BIL  # noqa: E402  (row 249 break-or-inside probability, display only)
import forward_shadow_v3 as FSV3  # noqa: E402
import forward_size_t5a as FST  # noqa: E402
import t5_size as T5  # noqa: E402
import ingest_scid as ISCID  # noqa: E402

DEFAULT_SM = os.path.join(ROOT, 'scratch', 'stat_model')
DEFAULT_OUT = os.path.join(DEFAULT_SM, 'v3', 'live', 'NQ_t5a_live.json')
CONTRACT_MAP = os.path.join(ROOT, 'scratch', 'contract_by_date_20261020.json')
SETTLE_S = 4
SETTLE_MAX_S = 20
POLL_S = 2.0
STALE_RETRY_S = 600
TOP_DRIVERS_N = 11

PLAIN_LABELS = {
    'rv_30': '30-min realized vol',
    'rv_15': '15-min realized vol',
    'msess': 'Minutes in session',
    'x1': 'Usual move size (prior 20d)',
    'rv_sess': 'Session realized vol',
    'rv_60': '60-min realized vol',
    'min_since_rth_open': 'Minutes since RTH open',
    'min_to_halt': 'Minutes to halt',
    'rvol_sess': 'Session relative volume',
    'vix_chg5': 'VIX 5-day change',
    'vix9d_vix': 'VIX9D / VIX ratio',
    'd_sess_high': 'Distance from session high',
    'bar_range_adr': '1-min bar range / ADR',
    'd_pd_rth_high': 'Distance from prior RTH high',
    'x2': 'last 60 min vs usual',
}

STATUS = dict(
    ok=False, state='STARTING', trade_date=None, started=time.time(),
    last_eval=None, last_t=None, events=0, errors=0, lastError=None,
    history_last=None, pid=os.getpid(),
)


def log(*a):
    print('[t5a-live]', datetime.datetime.now(store.ET).strftime('%H:%M:%S'), *a, flush=True)


def _configure_data_dir(data_dir):
    data_dir = os.path.abspath(data_dir)
    FB.ROOT = os.path.dirname(os.path.dirname(data_dir))
    store.ROOT = FB.ROOT
    FB.SM = data_dir
    FSV3.V.SM = data_dir
    FSV3.FWD = os.path.join(data_dir, 'v3', 'forward')
    FST.V3.OUT = os.path.join(data_dir, 'v3')
    FST.FWD = FSV3.FWD
    T5.C.SM = data_dir
    FT.SM = data_dir
    FT.store.TICKS = os.path.join(data_dir, 'ticks')
    store.TICKS = os.path.join(data_dir, 'ticks')
    return data_dir


def prev_trading_day(d):
    days = store.trading_days((datetime.date.fromisoformat(d) - datetime.timedelta(days=10)).isoformat(), d)
    days = [x for x in days if x < d]
    return days[-1] if days else None


def atomic_write_json(path, payload):
    real_p = os.path.realpath(path)
    if os.path.islink(path):
        raise RuntimeError(f'refusing to write through symlink: {path}')
    os.makedirs(os.path.dirname(real_p), exist_ok=True)
    tmp = f'{real_p}.tmp.{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(payload, f, indent=2, default=str)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, real_p)


def evening_other_contract(d, contract):
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    cmap = os.path.join(FB.ROOT, 'scratch', 'contract_by_date_20261020.json')
    try:
        m = json.load(open(cmap))
    except (OSError, ValueError):
        return False
    return bool(contract and m.get(prev) and m[prev] != contract)


def session_like_store(SC, d, contract):
    s = SC.live_session(d, contract)
    if s is None or not len(s) or not evening_other_contract(d, contract):
        return s
    t = s[s.sec >= 21600].copy()
    t.attrs = dict(s.attrs)
    t.attrs.update(evening_missing=True, evening_other_contract=True)
    return t


def contract_now_ro(d, root='NQ', data_dir=DEFAULT_SM):
    """Read-only front contract lookup: today's DB RTH majority if available, else sidecar front_contracts, else roll_<root>.parquet."""
    if root not in ('NQ', 'ES'):
        # price_bars_es holds ES only: the DB branch below handed ZN the ES contract (ESZ6), so ZN features were built from ES prices
        # (found by the 2026-12-02 scid parity replay). Other roots use the nightly roll table; live, today's row is not written until
        # tonight, so on a roll day itself the outgoing contract is used for that one session (documented, ZN features only).
        rp = os.path.join(data_dir, f'roll_{root}.parquet')
        if os.path.exists(rp):
            rl = pd.read_parquet(rp, columns=['trade_date', 'contract'])
            rl = rl[rl.trade_date <= pd.Timestamp(d)]
            if len(rl):
                return str(rl.sort_values('trade_date').iloc[-1]['contract'])
        return None
    try:
        from ml_meta_labeling.db import get_connection
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                if root == 'NQ':
                    cur.execute(
                        "SELECT contract, count(*) FROM price_bars_primary WHERE symbol = 'NQ' "
                        "AND ts >= %s::date + time '09:30' AND ts < %s::date + time '16:00' "
                        "GROUP BY 1 ORDER BY 2 DESC LIMIT 1", (d, d),
                    )
                else:
                    cur.execute(
                        "SELECT contract, sum(volume) FROM price_bars_es "
                        "WHERE ts >= %s::date + time '09:30' AND ts < %s::date + time '16:00' "
                        "GROUP BY 1 ORDER BY 2 DESC LIMIT 1", (d, d),
                    )
                r = cur.fetchone()
                if r and r[0]:
                    return r[0]
            import sidecar as SC
            fc = SC.front_contracts(d).get(root)
            if fc:
                return fc
        finally:
            conn.close()
    except Exception:
        pass
    rp = os.path.join(data_dir, f'roll_{root}.parquet')
    if os.path.exists(rp):
        rl = pd.read_parquet(rp, columns=['trade_date', 'contract'])
        rl = rl[rl.trade_date <= pd.Timestamp(d)]
        if len(rl):
            return str(rl.sort_values('trade_date').iloc[-1]['contract'])
    return None


def _yr2(contract):
    """Stitched history names contracts with a 2-digit year (NQZ26, ESZ26, ZNH27); Sierra / the DB can give 1-digit (NQZ6, ESZ6). The
    feature code compares contract names bar to bar (same = contract.eq(shift)), so a 1-digit name on today's bars broke every rolling
    value spanning the history -> today boundary (2026-12-02 scid parity replay). Always use the 2-digit form on today's frames."""
    if not contract or len(contract) < 4:
        return contract
    root, mon, yr = contract[:2], contract[2], contract[3:]
    return f'{root}{mon}{yr}' if len(yr) == 2 else f'{root}{mon}2{yr}'


def scid_minute_bars(path, root, start_us, end_us, contract, trade_date_ts, chunk_size=500_000):
    """Chunked .scid tail reader (hr-028) returning 1-minute bars in stitched_1m schema for [start_us, end_us)."""
    if not path or not os.path.exists(path):
        return pd.DataFrame()
    recs, _ = ISCID.open_records(path)
    if recs is None or len(recs) == 0:
        return pd.DataFrame()
    scale = ISCID.detect_scale(recs, root)
    target_sc = int(start_us) + ISCID.EPOCH_SHIFT_US
    end_sc = int(end_us) + ISCID.EPOCH_SHIFT_US
    # Binary search memmap for start_us (dt is monotonic in .scid)
    idx = int(np.searchsorted(recs['dt'], target_sc, side='left'))
    parts = []
    n = len(recs)
    while idx < n:
        hi = min(idx + chunk_size, n)
        chunk = np.array(recs[idx:hi])
        idx = hi
        if len(chunk) == 0:
            break
        if int(chunk['dt'][0]) >= end_sc:
            break
        m_keep = (chunk['dt'] >= target_sc) & (chunk['dt'] < end_sc)
        if not m_keep.any():
            continue
        out, _ = ISCID.chunk_minutes(chunk[m_keep], scale)
        parts.append(out)
        if int(chunk['dt'][-1]) >= end_sc:
            break
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts).sort_index()
    if df.index.duplicated().any():
        # Combine minute aggregates across chunk boundaries
        g = df.groupby(level=0, sort=True)
        df = pd.DataFrame({
            'open': g['open'].first(), 'high': g['high'].max(), 'low': g['low'].min(),
            'close': g['close'].last(), 'volume': g['volume'].sum(),
            'bid_volume': g['bid_volume'].sum(), 'ask_volume': g['ask_volume'].sum(),
            'trades': g['trades'].sum(),
        })
    df.index = pd.to_datetime(df.index * 60, unit='s', utc=True).as_unit('ms')   # match stitched_1m's ms index (cv-135)
    df.index.name = 'ts_utc'
    df['contract'] = _yr2(contract)
    df['trade_date'] = trade_date_ts
    df['roll'] = False
    return df[['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trades', 'trade_date', 'roll']]


def ticks_to_bars(ticks_closed, d, contract):
    """Convert closed tick DataFrame (sec < t_sec) into stitched_1m_NQ schema."""
    if ticks_closed is None or not len(ticks_closed):
        return pd.DataFrame()
    mb = store.minute_bars(ticks_closed).reset_index()
    if not len(mb):
        return pd.DataFrame()
    open_us = store.session_open_utc_us(d)
    mb['ts_utc'] = pd.to_datetime(open_us + mb['sec'].to_numpy(np.int64) * 1_000_000, unit='us', utc=True).as_unit('ms')   # stitched_1m stores ms (cv-135); a us index broke merge_asof vs ms history
    mb = mb.set_index('ts_utc').rename(columns={
        'o': 'open', 'h': 'high', 'l': 'low', 'c': 'close',
        'v': 'volume', 'buy': 'ask_volume', 'sell': 'bid_volume', 'n': 'trades',
    })
    mb['contract'] = _yr2(contract)
    mb['trade_date'] = pd.Timestamp(d)
    mb['roll'] = False
    return mb[['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trades', 'trade_date', 'roll']]


def _enrich_stitched_cols(st):
    st = st.copy()
    et = st.index.tz_convert(FB.ET)
    st['msess'] = ((et.tz_localize(None) + pd.Timedelta(hours=6)) - pd.DatetimeIndex(st.trade_date)).total_seconds().astype(int) // 60
    st['etmin'] = et.hour * 60 + et.minute
    st['rth'] = (st.etmin >= 570) & (st.etmin < 960)
    same = st.contract.eq(st.contract.shift())
    st['dclose'] = st.close.diff().where(same)
    return st


def _load_other_hist(root, d_ts, n_days=30):
    st = pd.read_parquet(os.path.join(FB.SM, f'stitched_1m_{root}.parquet'))
    st = st[st.trade_date < d_ts]
    adr_series = (st.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')).pipe(lambda x: x.h - x.l)).sort_index()
    adr_d = float(adr_series.tail(20).mean())
    adr = adr_series.shift(1).rolling(20, min_periods=20).mean().rename('adr20')
    tds = sorted(st.trade_date.unique())
    st = st[st.trade_date >= tds[-min(len(tds), n_days)]].copy()
    return st, adr, adr_d


def _other_minutes_df(root, st_full, adr_hist, adr_d, d_ts):
    o = st_full.join(adr_hist, on='trade_date')
    o.loc[o.trade_date == d_ts, 'adr20'] = adr_d
    same = o.contract.eq(o.contract.shift())
    o['dclose'] = o.close.diff().where(same)
    f = pd.DataFrame(index=o.index)
    a = o.adr20
    same15 = o.contract.eq(o.contract.shift(15))
    same60 = o.contract.eq(o.contract.shift(60))
    f[f'{root}_ret_15'] = (o.close.diff(15) / a).where(same15)
    f[f'{root}_ret_60'] = (o.close.diff(60) / a).where(same60)
    f[f'{root}_ret_sess'] = (o.close - o.groupby('trade_date').open.transform('first')) / a
    v = o.volume.astype(float)
    f[f'{root}_delta_15'] = (FB.roll_sum(o.ask_volume.astype(float), 15) - FB.roll_sum(o.bid_volume.astype(float), 15)) / (FB.roll_sum(v, 15) + FB.EPS)
    f[f'_{root}_r1'] = o.dclose / a
    return f


def _vx_term_structure_df(vx_hist_wide, vx_today_dict):
    """Build VX term structure from preloaded history wide frame + optional today {contract: Series}."""
    wide = vx_hist_wide
    if vx_today_dict:
        today_cols = pd.DataFrame(vx_today_dict).sort_index()
        wide = pd.concat([wide, today_cols]).sort_index()
        wide = wide[~wide.index.duplicated(keep='last')]
    wide = wide.ffill(limit=30)
    exp = pd.Series({c: FB.vx_expiry(c) for c in wide.columns})
    td = (wide.index.tz_convert(FB.ET).tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    order = exp.sort_values()
    f1 = np.full(len(wide), np.nan)
    f2 = np.full(len(wide), np.nan)
    fn = np.full(len(wide), '', dtype=object)
    names = list(order.index)
    ex = order.to_numpy()
    for d in np.unique(td):
        live = [n for n, e in zip(names, ex) if e > d][:2]
        rows = np.where(td == d)[0]
        if len(live) == 2 and live[0] in wide and live[1] in wide:
            f1[rows] = wide[live[0]].to_numpy()[rows]
            f2[rows] = wide[live[1]].to_numpy()[rows]
            fn[rows] = live[0]
    out = pd.DataFrame({'vx_front': f1, 'vx_second': f2}, index=wide.index)
    out['vx_spread'] = out.vx_second - out.vx_front
    out['vx_slope'] = out.vx_spread / out.vx_front
    prev_t = out.index - pd.Timedelta(minutes=15)
    prev_v = out.vx_front.reindex(prev_t).to_numpy()
    prev_n = pd.Series(fn, index=out.index).reindex(prev_t).to_numpy()
    out['vx_front_chg_15'] = np.where(prev_n == fn, out.vx_front.to_numpy() - prev_v, np.nan)
    return out


class DayState:
    """History state for trade date d (< d), loaded once per session; fail-closed if stale."""

    def __init__(self, d, data_dir=DEFAULT_SM, replay_mode=False):
        self.d = d
        self.d_ts = pd.Timestamp(d)
        self.data_dir = _configure_data_dir(data_dir)
        self.replay_mode = replay_mode
        self.need = prev_trading_day(d)
        self.stale = False
        self.stale_reason = None
        self.history_last = None
        self._cache = {}

        st_p = os.path.join(self.data_dir, 'stitched_1m_NQ.parquet')
        ev_p = os.path.join(self.data_dir, 'events_NQ.parquet')
        fb_p = os.path.join(self.data_dir, 'features_bars_NQ_v3.parquet')
        fh_p = os.path.join(self.data_dir, 'features_htf_NQ.parquet')
        for p in (st_p, ev_p, fb_p, fh_p):
            if not os.path.exists(p):
                self.stale = True
                self.stale_reason = f'missing history file: {os.path.basename(p)}'
                return

        st_all = pd.read_parquet(st_p)
        st_hist = st_all[st_all.trade_date < self.d_ts]
        ev_all = pd.read_parquet(ev_p)
        ev_all['eid'] = np.arange(len(ev_all), dtype=np.int64)
        ev_hist = ev_all[ev_all.trade_date < self.d_ts]

        if not len(st_hist) or not len(ev_hist):
            self.stale = True
            self.stale_reason = 'empty NQ history before trade_date'
            return

        last_st = str(pd.Timestamp(st_hist.trade_date.max()).date())
        last_ev = str(pd.Timestamp(ev_hist.trade_date.max()).date())
        self.history_last = min(last_st, last_ev)
        if self.need is None or self.history_last < self.need:
            self.stale = True
            self.stale_reason = f'STALE_HISTORY: need {self.need}, bars={last_st}, events={last_ev}'
            return

        # Check features_bars and features_htf alignment & freshness
        fb = pd.read_parquet(fb_p)
        fh = pd.read_parquet(fh_p)
        if len(fb) != len(ev_all) or len(fh) != len(ev_all):
            self.stale = True
            self.stale_reason = f'feature/event length mismatch: fb={len(fb)}, fh={len(fh)}, ev={len(ev_all)}'
            return
        fb_hist = fb[ev_all.trade_date < self.d_ts]
        fh_hist = fh[ev_all.trade_date < self.d_ts]

        # ADR20 & adr_regime for today d (strictly from < d)
        rng_hist = st_hist.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')).sort_index()
        adr_series = (rng_hist.h - rng_hist.l).rolling(20, min_periods=20).mean()
        self.adr20_d = float(adr_series.iloc[-1])
        adr_hist_med = float(adr_series.shift(1).rolling(250, min_periods=60).median().iloc[-1])
        self.adr_regime_d = self.adr20_d / adr_hist_med if np.isfinite(adr_hist_med) and adr_hist_med > 0 else np.nan
        self.adr_by_td = adr_series.shift(1).rename('adr20')
        self.adr_by_td.loc[self.d_ts] = self.adr20_d

        # Slice NQ history tails
        tds = sorted(st_hist.trade_date.unique())
        self.st_fb_hist = st_hist[st_hist.trade_date >= tds[-min(len(tds), 45)]].copy()
        # Precompute prior RTH levels (< d) so Globex events before 09:30 ET get the exact pd_rth_* columns
        last_rth = _enrich_stitched_cols(self.st_fb_hist)
        last_rth = last_rth[last_rth.rth]
        if len(last_rth):
            ld = last_rth.trade_date.max()
            g_last = last_rth[last_rth.trade_date == ld]
            prof = FB.compute_profile(g_last.high.to_numpy(float), g_last.low.to_numpy(float), g_last.volume.to_numpy(float))
            self.pd_rth_d = dict(
                pd_rth_contract=g_last.contract.iloc[-1], pd_rth_high=g_last.high.max(),
                pd_rth_low=g_last.low.min(), pd_rth_close=g_last.close.iloc[-1],
                pd_poc=prof[0] if prof else np.nan, pd_vah=prof[1] if prof else np.nan, pd_val=prof[2] if prof else np.nan,
            )
        else:
            self.pd_rth_d = {}
        # HTF: align start_idx to multiple of 60 so hourly[::60] matches full-history phase
        start_htf = max(0, ((len(st_hist) - 105_000) // 60) * 60)
        self.st_htf_hist = st_hist.iloc[start_htf:].copy()
        self.offs_htf_hist = FH.roll_offsets(self.st_htf_hist)

        # T5 x1/x2 tail (last 40 sessions)
        self.t5_min_date = tds[-min(len(tds), 40)]
        self.st_t5_hist = st_hist[st_hist.trade_date >= self.t5_min_date][['contract', 'high', 'low', 'trade_date']].copy()
        self.ev_t5_hist = ev_hist[ev_hist.trade_date >= self.t5_min_date][['eid', 'decision_ts', 'trade_date', 'contract', 'adr20']].copy()

        # Model for today
        self.window_name = FM.window_for(self.d_ts)[0]
        self.model, self.meta = FST.load_t5a_model('NQ', self.window_name)
        self.mcols = self.meta['features']
        gains = sorted(zip(self.mcols, self.model.feature_importance('gain')), key=lambda x: -x[1])
        self.top_drivers = gains[:TOP_DRIVERS_N]
        if not any(f == 'x2' for f, _ in self.top_drivers):
            g_x2 = dict(gains).get('x2', 0.0)
            self.top_drivers.append(('x2', g_x2))

        # Trailing 60 completed sessions (< d) for pct60 (forecast + driver features)
        ev_tds = np.array(sorted(ev_hist.trade_date.unique()))
        t60_start = ev_tds[max(0, len(ev_tds) - FST.V.TRAIL_SESSIONS)]
        ev_t60 = ev_hist[ev_hist.trade_date >= t60_start].sort_values(['trade_date', 'decision_ts']).copy()
        self.ev_t60 = ev_t60

        # As-of forecast cache (< d)
        asof_fc = {}
        log_name = 'NQ_t5a_forecast_replay.parquet' if replay_mode else 'NQ_t5a_forecast.parquet'
        log_p = os.path.join(FST.FWD, log_name)
        if os.path.exists(log_p):
            lg = pd.read_parquet(log_p)
            for ts, fc in zip(pd.to_datetime(lg['decision_ts'], utc=True), lg['forecast']):
                asof_fc[ts] = float(fc) if np.isfinite(fc) else np.nan
        hist_preds = FST._load_hist_preds('NQ', ev_all)
        for ts, fc in hist_preds.items():
            ts_u = pd.Timestamp(ts).tz_convert('UTC') if pd.Timestamp(ts).tzinfo else pd.Timestamp(ts, tz='UTC')
            if ts_u not in asof_fc:
                asof_fc[ts_u] = float(fc) if np.isfinite(fc) else np.nan

        # Feature matrix for trailing 60 sessions (< d) for driver pct60 + any uncached forecast prediction
        X_t60 = fb_hist.loc[ev_t60.index].join(fh_hist.loc[ev_t60.index].drop(columns=['decision_ts']))
        tk_hist = pd.read_parquet(os.path.join(self.data_dir, 'features_ticks_NQ.parquet'))
        tk_hist = tk_hist.assign(decision_ts=ev_all.decision_ts.reindex(tk_hist.eid).to_numpy()).drop(columns='eid')
        tk_fwd_p = os.path.join(FST.FWD, f'NQ_ticks_{"replay" if replay_mode else "fwd"}.parquet')
        tk_fwd = pd.read_parquet(tk_fwd_p) if os.path.exists(tk_fwd_p) else pd.DataFrame(columns=['decision_ts'] + FT.COLS)
        TK = pd.concat([tk_hist, tk_fwd], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype('float32')
        TK, _ = FSV3.fill_ticks('NQ', ev_t60, TK, pd.DataFrame(columns=['decision_ts'] + FT.COLS))
        X_t60 = X_t60.set_index('decision_ts').join(TK, how='left')
        x12_t60 = T5.build_causal_x1_x2('NQ', ev_t60, min_date=t60_start, max_date=ev_t60.trade_date.max(), bars_df=st_hist).set_index('eid')
        X_t60['x1'] = x12_t60['x1'].reindex(ev_t60.eid).to_numpy(float)
        X_t60['x2'] = x12_t60['x2'].reindex(ev_t60.eid).to_numpy(float)
        self.X_t60 = X_t60

        pred_t60 = np.full(len(ev_t60), np.nan, float)
        miss_pos = []
        for idx_h, ts_h in enumerate(ev_t60.decision_ts):
            ts_u = pd.Timestamp(ts_h).tz_convert('UTC') if pd.Timestamp(ts_h).tzinfo else pd.Timestamp(ts_h, tz='UTC')
            if ts_u in asof_fc:
                pred_t60[idx_h] = asof_fc[ts_u]
            else:
                miss_pos.append(idx_h)
        if miss_pos:
            h_miss = ev_t60.iloc[miss_pos]
            ok_n = np.isfinite(X_t60['x1'].to_numpy(float)) & np.isfinite(X_t60['x2'].to_numpy(float))
            m_cache = {self.window_name: (self.model, self.meta)}
            for td_g, grp_ix in h_miss.groupby('trade_date').groups.items():
                wg = FM.window_for(pd.Timestamp(td_g))[0]
                if wg not in m_cache:
                    m_cache[wg] = FST.load_t5a_model('NQ', wg)
                Mg, metag = m_cache[wg]
                pos_arr = np.array([ev_t60.index.get_loc(ix) for ix in grp_ix], dtype=int)
                ok_g = ok_n[pos_arr]
                if ok_g.any():
                    preds_g = Mg.predict(X_t60.iloc[pos_arr[ok_g]][metag['features']])
                    for kp, pv in zip(pos_arr[ok_g], preds_g):
                        pred_t60[kp] = float(pv)
        self.trail60_preds = pred_t60

        # Cross-market & static/daily inputs
        self.es_hist, self.es_adr_hist, self.es_adr_d = _load_other_hist('ES', self.d_ts, n_days=10)
        self.zn_hist, self.zn_adr_hist, self.zn_adr_d = _load_other_hist('ZN', self.d_ts, n_days=10)

        # VX history wide frame (last 7 calendar days before d)
        vx_cut = self.d_ts - pd.Timedelta(days=10)
        vx_frames = []
        for p in glob.glob(os.path.join(self.data_dir, 'bars_1m', 'VX*_FUT_CFE.parquet')):
            b = pd.read_parquet(p, columns=['close'])
            b = b[(b.index >= vx_cut.tz_localize('UTC')) & (b.index < self.d_ts.tz_localize('UTC'))]
            if len(b):
                b['c'] = os.path.basename(p).split('_')[0]
                vx_frames.append(b)
        self.vx_hist_wide = pd.concat(vx_frames).reset_index().pivot_table(index='ts_utc', columns='c', values='close', aggfunc='last').sort_index() if vx_frames else pd.DataFrame()
        self.vixd = FB.f_vix_daily([self.d_ts])

    def _compute_features_for_events(self, evd, st_today, ticks_closed, es_today=None, zn_today=None, vx_today=None):
        """Compute exact nightly feature matrix for today's CUSUM events `evd`."""
        ts = pd.DatetimeIndex(evd.bar_ts)
        # 1. NQ bar features + v3 fixes
        st_fb = pd.concat([self.st_fb_hist, st_today]).sort_index()
        st_fb = _enrich_stitched_cols(st_fb)
        st_fb['adr20'] = st_fb['trade_date'].map(self.adr_by_td).astype(float)

        parts = [evd[['decision_ts', 'trade_date', 'session', 'cusum_side', 'adr20']].reset_index(drop=True)]
        orig_prior_rth = FB.prior_rth_levels

        def _prior_rth_with_globex(st_arg):
            lv = orig_prior_rth(st_arg)
            if self.d_ts not in lv.index and self.pd_rth_d:
                row = dict(self.pd_rth_d, rth_open=np.nan, ib_high=np.nan, ib_low=np.nan)
                lv = pd.concat([lv, pd.DataFrame([row], index=pd.DatetimeIndex([self.d_ts]))]).sort_index()
            return lv

        FB.prior_rth_levels = _prior_rth_with_globex
        try:
            for fn in (FB.f_volatility, FB.f_flow, FB.f_levels, FB.f_shape, FB.f_clock):
                parts.append(FB.at(fn(st_fb), ts).astype('float32'))
            lv = FB.prior_rth_levels(st_fb)
        finally:
            FB.prior_rth_levels = orig_prior_rth
        parts[1]['adr_regime'] = np.float32(self.adr_regime_d)

        # Apply features_v3_fix bar masks
        L = st_fb[['trade_date']].join(lv, on='trade_date')
        same_pd = (L.pd_rth_contract == st_fb.contract).astype(float)
        same_s15 = (st_fb.trade_date.eq(st_fb.trade_date.shift(15)) & st_fb.contract.eq(st_fb.contract.shift(15))).astype(float)
        masks = FB.at(pd.DataFrame({'same_pd': same_pd, 'same_s15': same_s15}, index=st_fb.index), ts)
        sp_ev = masks.same_pd.fillna(0.0).to_numpy() > 0.5
        s15_ev = masks.same_s15.fillna(0.0).to_numpy() > 0.5
        parts[3].loc[~sp_ev, 'gap_adr'] = np.nan
        parts[3].loc[~sp_ev, 'open_vs_prior_value'] = np.nan
        parts[3].loc[~s15_ev, 'vwap_sess_slope_15'] = np.nan

        nq_r1 = (st_fb.dclose / st_fb.adr20).rename('_r1')

        # 2. Cross-market (ES, ZN, VX)
        es_full = pd.concat([self.es_hist, es_today]).sort_index() if (es_today is not None and len(es_today)) else self.es_hist
        es_m = _other_minutes_df('ES', es_full, self.es_adr_hist, self.es_adr_d, self.d_ts)
        es_r1 = es_m.pop('_ES_r1')
        parts.append(FB.at(es_m, ts, tol_min=5).astype('float32'))
        j = pd.concat([nq_r1, es_r1], axis=1, join='inner')
        corr = j.iloc[:, 0].rolling(60, min_periods=30).corr(j.iloc[:, 1]).rename('self_x_corr_60')
        parts.append(FB.at(corr.to_frame(), ts, tol_min=5).astype('float32'))

        zn_full = pd.concat([self.zn_hist, zn_today]).sort_index() if (zn_today is not None and len(zn_today)) else self.zn_hist
        zn_m = _other_minutes_df('ZN', zn_full, self.zn_adr_hist, self.zn_adr_d, self.d_ts)
        zn_m.pop('_ZN_r1')
        parts.append(FB.at(zn_m, ts, tol_min=5).astype('float32'))

        vx_df = _vx_term_structure_df(self.vx_hist_wide, vx_today)
        parts.append(FB.at(vx_df, ts, tol_min=30).astype('float32'))

        F = pd.concat(parts, axis=1)
        F['self_minus_x_sess'] = F.d_sess_open - F['ES_ret_sess']
        F = F.join(self.vixd, on='trade_date')
        F['vx_basis'] = F.vx_front - F.vix
        F = pd.concat([F, FB.f_calendar(evd).reset_index(drop=True), FV3.f_cot_v3(evd).reset_index(drop=True)], axis=1)

        # 3. HTF features
        st_htf = pd.concat([self.st_htf_hist, st_today]).sort_index()
        st_htf['adr20'] = st_htf['trade_date'].map(self.adr_by_td).astype(float)
        offs = dict(self.offs_htf_hist)
        # Check if contract switched inside today or at boundary of st_htf_hist
        ct_htf = st_htf.contract.to_numpy()
        n_hist = len(self.st_htf_hist)
        for sw_i in np.flatnonzero(ct_htf[1:] != ct_htf[:-1]) + 1:
            if sw_i >= n_hist and int(sw_i) not in offs:
                offs[int(sw_i)] = None
        F_htf = FB.at(FH.compute(st_htf, offs), ts).astype('float32')
        F_htf['min_to_halt'] = FH.min_to_halt(evd, 'NQ')
        F = pd.concat([F, F_htf], axis=1)

        # 4. Tick features
        FT.SYM = 'NQ'
        tk_rows = FT.session_features_df(self.d, evd, ticks_closed)
        tk_df = pd.DataFrame(tk_rows, columns=['eid'] + FT.COLS).set_index('eid')
        for c in FT.COLS:
            F[c] = tk_df[c].reindex(evd.eid).to_numpy(dtype=np.float32)

        # 5. Causal x1, x2
        ev_t5 = pd.concat([self.ev_t5_hist, evd[['eid', 'decision_ts', 'trade_date', 'contract', 'adr20']]], ignore_index=True)
        bars_t5 = pd.concat([self.st_t5_hist, st_today[['contract', 'high', 'low', 'trade_date']]]).sort_index()
        max_dec = pd.Timestamp(evd.decision_ts.max())
        if max_dec > bars_t5.index.max():
            pad = pd.DataFrame(
                {'contract': [evd.contract.iloc[-1]], 'high': [np.nan], 'low': [np.nan], 'trade_date': [self.d_ts]},
                index=pd.DatetimeIndex([max_dec], name=bars_t5.index.name),
            )
            bars_t5 = pd.concat([bars_t5, pad])
        x12 = T5.build_causal_x1_x2('NQ', ev_t5, min_date=self.t5_min_date, max_date=self.d_ts, bars_df=bars_t5).set_index('eid')
        F['x1'] = x12['x1'].reindex(evd.eid).to_numpy(float)
        F['x2'] = x12['x2'].reindex(evd.eid).to_numpy(float)
        return F

    def evaluate(self, session_ticks, t_sec, bars_today=None, es_today=None, zn_today=None, vx_today=None):
        """Evaluate all closed bars up to t_sec (bar_start + 60 <= t_sec). Returns (payload_dict, evd_df)."""
        if self.stale:
            return dict(
                state='STALE_HISTORY', reason=self.stale_reason,
                generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
                trade_date=self.d, latest=None, events=[], drivers=[],
            ), pd.DataFrame()

        ticks_closed = session_ticks[session_ticks.sec < t_sec] if (session_ticks is not None and len(session_ticks)) else session_ticks
        if bars_today is not None:
            t_utc = pd.to_datetime(store.session_open_utc_us(self.d) + int(t_sec) * 1_000_000, unit='us', utc=True)
            st_today = bars_today[bars_today.index + pd.Timedelta(seconds=60) <= t_utc].copy()
        else:
            contract = (session_ticks.attrs.get('code') if session_ticks is not None else None) or 'NQ'
            st_today = ticks_to_bars(ticks_closed, self.d, contract)

        if not len(st_today):
            return dict(
                state='NO_EVENT_YET', reason='no closed bars yet',
                generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
                trade_date=self.d, latest=None, events=[], drivers=[],
            ), pd.DataFrame()

        # Detect CUSUM events with events.py
        adr_arr = np.full(len(st_today), self.adr20_d, dtype=float)
        side = SM_EV.cusum(
            st_today.close.to_numpy(float), adr_arr,
            st_today.trade_date.to_numpy(), st_today.contract.to_numpy(object), SM_EV.H_ADR,
        )
        evd = st_today[side != 0].copy()
        if not len(evd):
            return dict(
                state='NO_EVENT_YET', reason='no CUSUM event yet today',
                generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
                trade_date=self.d, latest=None, events=[], drivers=[],
            ), pd.DataFrame()

        evd['cusum_side'] = side[side != 0]
        evd['bar_ts'] = evd.index
        evd['decision_ts'] = evd.index + pd.Timedelta(seconds=60)
        evd['adr20'] = self.adr20_d
        et = evd.index.tz_convert(FB.ET)
        m_et = et.hour * 60 + et.minute
        evd['session'] = np.where((m_et >= 570) & (m_et < 960), 'RTH', 'GLOBEX')
        evd = evd.reset_index(drop=True)
        evd['eid'] = np.arange(10_000_000, 10_000_000 + len(evd), dtype=np.int64)

        # Check cache for unseen events
        key = tuple(pd.DatetimeIndex(evd.decision_ts).asi8.tolist())
        if key not in self._cache:
            F_ev = self._compute_features_for_events(evd, st_today, ticks_closed, es_today=es_today, zn_today=zn_today, vx_today=vx_today)
            x1 = F_ev['x1'].to_numpy(float)
            x2 = F_ev['x2'].to_numpy(float)
            ok = np.isfinite(x1) & np.isfinite(x2)
            fc = np.full(len(evd), np.nan, float)
            if ok.any():
                fc[ok] = self.model.predict(F_ev.loc[ok, self.mcols])
            is_struct = FST._is_structural_missing(evd.decision_ts).to_numpy()

            ev_rows = []
            pcts = []
            if getattr(self, 'brk', None) is None:
                self.brk = BIL.BreakScorer(self.d)
            for j in range(len(evd)):
                f_j = float(fc[j]) if np.isfinite(fc[j]) else np.nan
                if np.isfinite(f_j):
                    w = np.concatenate([self.trail60_preds, fc[:j]])
                    w = w[np.isfinite(w)]
                    pct = float(np.sum(w < f_j) / len(w)) if len(w) > 0 else np.nan
                    reason = None
                else:
                    pct = np.nan
                    reason = 'structural' if is_struct[j] else 'data'
                pcts.append(pct)
                ts_et = pd.Timestamp(evd.decision_ts.iloc[j]).tz_convert(FB.ET)
                ev_rows.append(dict(
                    time=ts_et.strftime('%H:%M'),
                    decision_ts=ts_et.isoformat(timespec='seconds'),
                    forecast_log=None if np.isnan(f_j) else f_j,
                    pred_pts=None if np.isnan(f_j) else float(math.exp(f_j) * self.adr20_d),
                    pct60=None if np.isnan(pct) else pct,
                    forecast_reason=reason,
                    **{'break': self.brk.score(evd.bar_ts.iloc[j], evd.decision_ts.iloc[j], float(evd.close.iloc[j]), float(self.adr20_d),
                                               None if np.isnan(f_j) else f_j, st_today)},
                ))
            self._cache[key] = (F_ev, fc, pcts, ev_rows)

        F_ev, fc, pcts, ev_rows = self._cache[key]
        fin_idx = np.flatnonzero(np.isfinite(fc))
        if not len(fin_idx):
            return dict(
                state='NO_EVENT_YET', reason='no finite-forecast event yet today',
                generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
                trade_date=self.d, latest=None, events=ev_rows, drivers=[],
            ), evd

        j_lat = int(fin_idx[-1])
        fc_lat = float(fc[j_lat])
        x1_lat = float(F_ev['x1'].iloc[j_lat])
        ts_lat = pd.Timestamp(evd.decision_ts.iloc[j_lat]).tz_convert(FB.ET)
        latest = dict(
            decision_ts=ts_lat.isoformat(timespec='seconds'),
            forecast_log=fc_lat,
            pred_pts=float(math.exp(fc_lat) * self.adr20_d),
            usual_pts=float(math.exp(x1_lat) * self.adr20_d) if np.isfinite(x1_lat) else None,
            ratio_vs_usual=float(math.exp(fc_lat - x1_lat)) if np.isfinite(x1_lat) else None,
            pct60=None if np.isnan(pcts[j_lat]) else float(pcts[j_lat]),
            adr20=float(self.adr20_d),
            **{'break': ev_rows[j_lat].get('break')},
        )

        drivers = []
        for feat, gain in self.top_drivers:
            val = float(F_ev[feat].iloc[j_lat]) if feat in F_ev.columns and np.isfinite(F_ev[feat].iloc[j_lat]) else None
            if val is not None and feat in self.X_t60.columns:
                hist_vals = self.X_t60[feat].to_numpy(float)
                cur_vals = F_ev[feat].iloc[:j_lat].to_numpy(float)
                w_f = np.concatenate([hist_vals, cur_vals])
                w_f = w_f[np.isfinite(w_f)]
                dpct = float(np.sum(w_f < val) / len(w_f)) if len(w_f) > 0 else None
            else:
                dpct = None
            drivers.append(dict(
                feature=feat,
                label=PLAIN_LABELS.get(feat, feat.replace('_', ' ')),
                gain=round(float(gain), 2),
                value=val,
                pct60=dpct,
            ))

        payload = dict(
            state='OK', reason=None,
            generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
            trade_date=self.d,
            latest=latest,
            events=ev_rows,
            drivers=drivers,
        )
        return payload, evd


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(STATUS, default=str).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _live_other_bars(d, data_dir):
    """Read today's 1-minute bars for ES, ZN, and active VX contracts from Sierra .scid tails."""
    import sidecar as SC
    open_us = store.session_open_utc_us(d)
    close_us = store.session_close_utc_us(d)
    d_ts = pd.Timestamp(d)

    es_c = contract_now_ro(d, 'ES', data_dir)
    zn_c = contract_now_ro(d, 'ZN', data_dir)
    es_b = scid_minute_bars(SC.scid_path(es_c), 'ES', open_us, close_us, es_c, d_ts) if es_c else pd.DataFrame()
    zn_b = scid_minute_bars(SC.scid_path(zn_c), 'ZN', open_us, close_us, zn_c, d_ts) if zn_c else pd.DataFrame()

    vx_today = {}
    for p in glob.glob('/mnt/c/SierraChart-DTC/Data/VX*_FUT_CFE.scid'):
        cname = os.path.basename(p).split('_')[0]
        try:
            if FB.vx_expiry(cname) > d_ts:
                vb = scid_minute_bars(p, 'VX', open_us, close_us, cname, d_ts)
                if len(vb):
                    vx_today[cname] = vb['close']
        except Exception:
            continue
    return es_b, zn_b, vx_today


def live(port, out_path, data_dir):
    import sidecar as SC
    threading.Thread(target=lambda: HTTPServer(('127.0.0.1', port), Health).serve_forever(), daemon=True).start()
    global BREAK_LOG
    # A test run with a non-default --out keeps its forward log next to its own file, never in the production 1,000-point log (J195)
    BREAK_LOG = BIL.BreakLog() if os.path.abspath(out_path) == os.path.abspath(DEFAULT_OUT) else \
        BIL.BreakLog(os.path.join(os.path.dirname(os.path.abspath(out_path)), 'NQ_t5a_break_log.jsonl'))
    day, contract, loaded_at = None, None, 0.0
    while True:
        try:
            now = datetime.datetime.now(store.ET)
            d = (now + datetime.timedelta(hours=6)).date().isoformat()
            sod = now.hour * 3600 + now.minute * 60 + now.second
            if not store.trading_days(d, d):
                STATUS.update(ok=True, state='NO_SESSION_TODAY', trade_date=d, lastError=None)
                time.sleep(30)
                continue
            if day is None or day.d != d or (day.stale and time.time() - loaded_at > STALE_RETRY_S):
                STATUS.update(state='LOADING_HISTORY', trade_date=d)
                day, loaded_at = DayState(d, data_dir=data_dir), time.time()
                SC.TAILS.clear()
                STATUS.update(history_last=day.history_last)
                log(f'day {d}: history through {day.history_last}, stale={day.stale}')
                if day.stale:
                    payload, _ = day.evaluate(None, 0)
                    atomic_write_json(out_path, payload)
                    STATUS.update(ok=False, state='STALE_HISTORY', lastError=day.stale_reason)
            t_sec = int((sod - SETTLE_S) // 60) * 60 + 21600
            if sod >= 18 * 3600:
                t_sec = int((sod - SETTLE_S - 18 * 3600) // 60) * 60
            now_msm = (sod - 18 * 3600) if sod >= 18 * 3600 else (sod + 21600)
            if day.stale:
                STATUS.update(ok=False, state='STALE_HISTORY', lastError=day.stale_reason)
            elif t_sec != STATUS['last_t'] and 60 <= t_sec <= 82800:
                c_now = contract_now_ro(d, 'NQ', day.data_dir)
                if c_now != contract:
                    log(f'contract {contract} -> {c_now}')
                    contract = c_now
                    SC.TAILS.clear()
                session = session_like_store(SC, d, contract) if contract else None
                if session is None or not len(session):
                    STATUS.update(ok=False, state='NO_TICKS', lastError=f'NO_TICKS for {contract}')
                elif float(session.sec.iloc[-1]) < t_sec and now_msm < t_sec + SETTLE_MAX_S:
                    pass
                else:
                    t0 = time.time()
                    es_b, zn_b, vx_b = _live_other_bars(d, day.data_dir)
                    payload, evd = day.evaluate(session, t_sec, es_today=es_b, zn_today=zn_b, vx_today=vx_b)
                    atomic_write_json(out_path, payload)
                    if payload.get('events') and getattr(day, 'brk', None) is not None and day.brk.m:
                        try:
                            BREAK_LOG.append(d, payload['events'], day.brk.m.get('fit_through'))
                        except Exception as e:      # the forward log must never stop the 2h forecast
                            log('break log append failed', repr(e)[:200])
                    STATUS.update(
                        ok=payload['state'] in ('OK', 'NO_EVENT_YET'),
                        state=payload['state'], last_t=t_sec,
                        last_eval=now.strftime('%H:%M:%S'), eval_s=round(time.time() - t0, 2),
                        events=len(payload['events']), lastError=payload.get('reason') if payload['state'] == 'ERROR' else None,
                    )
        except Exception as e:
            STATUS.update(ok=False, state='ERROR', errors=STATUS['errors'] + 1, lastError=repr(e)[:300])
            log('ERROR', repr(e)[:300])
            traceback.print_exc()
            try:
                atomic_write_json(out_path, dict(
                    state='ERROR', reason=repr(e)[:300],
                    generatedAt=datetime.datetime.now(store.ET).isoformat(timespec='seconds'),
                    trade_date=STATUS.get('trade_date'), latest=None, events=[], drivers=[],
                ))
            except Exception:
                pass
            time.sleep(10)
        time.sleep(POLL_S)


def replay(d, source='store', data_dir=DEFAULT_SM, out_path=None):
    """Minute-by-minute parity replay over completed session d against NQ_t5a_forecast_replay.parquet (and NQ_t5a_forecast.parquet)."""
    day = DayState(d, data_dir=data_dir, replay_mode=True)
    if day.stale:
        out = dict(date=d, source=source, stale=True, reason=day.stale_reason, identical=False)
        print(json.dumps(out), flush=True)
        return out

    d_ts = pd.Timestamp(d)
    if source == 'scid':
        import sidecar as SC
        SC.TAILS.clear()
        contract = contract_now_ro(d, 'NQ', day.data_dir)
        session = session_like_store(SC, d, contract)
        bars_today = None
        es_b, zn_b, vx_b = _live_other_bars(d, day.data_dir)
    else:
        session = store.load_session(d, 'NQ')
        st_all = pd.read_parquet(os.path.join(day.data_dir, 'stitched_1m_NQ.parquet'))
        bars_today = st_all[st_all.trade_date == d_ts].sort_index()
        es_all = pd.read_parquet(os.path.join(day.data_dir, 'stitched_1m_ES.parquet'))
        es_b = es_all[es_all.trade_date == d_ts].sort_index()
        zn_all = pd.read_parquet(os.path.join(day.data_dir, 'stitched_1m_ZN.parquet'))
        zn_b = zn_all[zn_all.trade_date == d_ts].sort_index()
        vx_b = {}
        for p in glob.glob(os.path.join(day.data_dir, 'bars_1m', 'VX*_FUT_CFE.parquet')):
            b = pd.read_parquet(p, columns=['close'])
            b = b[(b.index >= d_ts.tz_localize('UTC') - pd.Timedelta(hours=6)) & (b.index < d_ts.tz_localize('UTC') + pd.Timedelta(hours=24))]
            if len(b):
                vx_b[os.path.basename(p).split('_')[0]] = b['close']

    # Walk minute by minute from 18:01 ET (t_sec=60) through 17:00 ET (t_sec=82800)
    emitted = {}
    changed_after_emit = 0
    t0 = time.time()
    last_payload = None
    for t_sec in range(60, 82801, 60):
        payload, _ = day.evaluate(session, t_sec, bars_today=bars_today, es_today=es_b, zn_today=zn_b, vx_today=vx_b)
        last_payload = payload
        for ev in payload.get('events', []):
            k = ev['decision_ts']
            v = (ev['forecast_log'], ev['pct60'])
            if k in emitted and emitted[k] != v:
                changed_after_emit += 1
            emitted.setdefault(k, v)

    if out_path:
        atomic_write_json(out_path, last_payload)

    # Compare against nightly NQ_t5a_forecast_replay.parquet (and NQ_t5a_forecast.parquet if present)
    ref_p = os.path.join(FST.FWD, 'NQ_t5a_forecast_replay.parquet')
    if not os.path.exists(ref_p):
        ref_p = os.path.join(FST.FWD, 'NQ_t5a_forecast.parquet')
    ref = pd.read_parquet(ref_p)
    ref = ref[ref.trade_date.astype(str) == d].sort_values('decision_ts')

    live_ev = {}
    for ev in (last_payload or {}).get('events', []):
        ts_utc = pd.Timestamp(ev['decision_ts']).tz_convert('UTC').isoformat()
        live_ev[ts_utc] = (ev['forecast_log'], ev['pct60'])
    ref_ev = {}
    for r in ref.itertuples():
        ts_utc = pd.Timestamp(r.decision_ts).tz_convert('UTC').isoformat()
        fc_r = None if pd.isna(r.forecast) else float(r.forecast)
        pc_r = None if pd.isna(r.pct60) else float(r.pct60)
        ref_ev[ts_utc] = (fc_r, pc_r)

    common = sorted(set(live_ev) & set(ref_ev))
    fc_diffs = [abs(live_ev[k][0] - ref_ev[k][0]) for k in common if live_ev[k][0] is not None and ref_ev[k][0] is not None]
    pc_diffs = [abs(live_ev[k][1] - ref_ev[k][1]) for k in common if live_ev[k][1] is not None and ref_ev[k][1] is not None]
    max_fc_diff = max(fc_diffs) if fc_diffs else 0.0
    max_pc_diff = max(pc_diffs) if pc_diffs else 0.0
    nan_mismatch = sum(
        1 for k in common
        if (live_ev[k][0] is None) != (ref_ev[k][0] is None) or (live_ev[k][1] is None) != (ref_ev[k][1] is None)
    )
    times_ok = set(live_ev) == set(ref_ev)
    identical = times_ok and nan_mismatch == 0 and max_fc_diff <= 1e-6 and max_pc_diff <= 1e-12 and changed_after_emit == 0

    out = dict(
        date=d, source=source, live_events=len(live_ev), ref_events=len(ref_ev),
        times_identical=times_ok, max_forecast_diff=max_fc_diff, max_pct60_diff=max_pc_diff,
        nan_mismatch=nan_mismatch, changed_after_emit=changed_after_emit,
        identical=identical, seconds=round(time.time() - t0, 1),
    )
    print(json.dumps(out), flush=True)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8909)
    ap.add_argument('--out', default=None, help='live: defaults to the phone file; --replay writes ONLY when given (a replay once overwrote the live file, 2026-12-02)')
    ap.add_argument('--data-dir', default=DEFAULT_SM)
    ap.add_argument('--replay', help='Comma-separated YYYY-MM-DD dates for minute-by-minute parity replay')
    ap.add_argument('--source', choices=['store', 'scid'], default='store')
    A = ap.parse_args()
    if A.replay:
        ok_all = True
        for d in A.replay.split(','):
            res = replay(d.strip(), source=A.source, data_dir=A.data_dir, out_path=A.out if len(A.replay.split(',')) == 1 else None)
            ok_all &= bool(res.get('identical'))
        sys.exit(0 if ok_all else 2)
    live(A.port, A.out or DEFAULT_OUT, A.data_dir)
