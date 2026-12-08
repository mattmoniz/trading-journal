"""Register row 396 (family break_run_model_20261208, claim break_run_advisor_20261208; plan docs/BREAK_RUN_MODEL_DESIGN_20261208.md section 10).
The PAPER ADVISOR beside break and run: for every paper trade of completed cash sessions from FORWARD_FROM, what the frozen model (break_run_advisor model.json)
said at entry and at each milestone, beside what each fixed plan paid on that trade. No orders. Rebuilt from bars on every run (deterministic).
The trade is break_run_forward's own book and the walk is break_run_advisor.trade_walk (the code that built the history labels; hr-022).
Inputs with no live feed or stale at the trade/point timestamp are logged as MISSING with their reason (filled with the training median by advise).
  log     after a close: rebuild the log (prints counts only)
  dry     wiring check on the last sessions BEFORE FORWARD_FROM: counts, trades, n_missing, missing_why
  show    counts and the model's calls by kind (no dollars)
  read    at 30 / 60 logged trades: differences between plans and the calls against what happened (break and run's own dollars stay hidden)
  parity  compare newly fed entry & in-trade inputs on 20 saved trades (2025-03-01..2025-05-16) against map_factors & labels_points
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_advisor_forward.py log|dry|show|read|parity"""
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_ROOT = '/home/mmoniz/trading-journal'
for _p in (os.path.join(MAIN_ROOT, 'scripts'), os.path.join(MAIN_ROOT, 'scripts', 'quant'), os.path.join(MAIN_ROOT, 'scripts', 'edge_plan'), HERE):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

import trade_path_map as TPM  # noqa: E402
import trade_path_map_factors as TMF  # noqa: E402
import break_run_model as BRM  # noqa: E402
import break_run_forward as BRF  # noqa: E402     (the paper book, the held-back-safe bar window, completed sessions)
import break_run_advisor as ADV  # noqa: E402     (trade_walk, advise, the input lists)
import globex_break_run as GBR  # noqa: E402
import break_run_context_table as BCT  # noqa: E402     (the +1R-close walk: hold / breakeven / bank)
import break_run_move_position as BMP  # noqa: E402     (where in the day's move / the swing / the kind of day the break fired)
import break_run_reach as BRR  # noqa: E402     (longer targets: 6R / 8R / none, look 1079)

FORWARD_FROM, READS = '2026-12-09', (30, 60)
FAMILY, CLAIM, PREREG = 'break_run_model_20261208', 'break_run_advisor_20261208', 'docs/BREAK_RUN_MODEL_DESIGN_20261208.md'
OUT = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'break_run_advisor_forward')
LOG_T, LOG_P = os.path.join(OUT, 'trades.parquet'), os.path.join(OUT, 'points.parquet')
NQ_STRUCT = ('bb_rng', 'bb_close_loc', 'touches', 'pre30_range_adr', 'rvol30_clock', 'd_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc', 'overnight_gap_adr', 'd_vwap_rth')
NQ_POINT = ('minutes_since_entry', 'worst_dd_r', 'pace_r_per_min', 'pullbacks_so_far')
MIN = ADV.BRM.MIN
MAX_BAR_LAG_NS = 5 * MIN


def _read_path(*parts):
    p = os.path.join(BRF.ROOT, *parts)
    return p if os.path.exists(p) else os.path.join(MAIN_ROOT, *parts)


MODEL = _read_path('scratch', 'edge_plan', 'break_run_advisor', 'model.json')
CTX = _read_path('scratch', 'edge_plan', 'break_run_context_table', 'result.json')
MOVE_RESULT = _read_path('scratch', 'edge_plan', 'break_run_move_position', 'result.json')
CPI_CSV = _read_path('scripts', 'quant', 'data', 'us_cpi_empsit_release_dates_2016_2025.csv')
FOMC_CSV = _read_path('scripts', 'quant', 'data', 'fomc_scheduled_2010_2025.csv')


def _assert_not_sealed(a, b):
    s0, s1 = (pd.Timestamp(x) for x in BRF.V.SEALED)
    ta, tb = pd.Timestamp(a), pd.Timestamp(b)
    assert tb < s0 or ta > s1, f'refused: window [{a}, {b}] touches sealed {BRF.V.SEALED}'


def _load_window(root, a, b):
    _assert_not_sealed(a, b)
    orig = BRF.V.STITCHED
    if not os.path.exists(orig):
        BRF.V.STITCHED = os.path.join(MAIN_ROOT, 'scratch', 'quant', 'roll')
    try:
        return BRF.OHF.load_window(root, a, b)
    finally:
        BRF.V.STITCHED = orig


def _load_macro_window(root, a, b):
    _assert_not_sealed(a, b)
    ta, tb = pd.Timestamp(a), pd.Timestamp(b)
    p = os.path.join(TMF.SM_DIR, f'stitched_1m_{root}.parquet')
    if not os.path.exists(p):
        return None
    df = pd.read_parquet(p, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'],
                         filters=[('trade_date', '>=', ta), ('trade_date', '<=', tb)])
    return df if len(df) else None


def _load_dotenv():
    if os.environ.get('DB_HOST'):
        return
    env_p = _read_path('.env')
    if not os.path.exists(env_p):
        return
    with open(env_p) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k not in os.environ:
                os.environ[k] = v


def _load_iv_daily(a, b):
    _assert_not_sealed(a, b)
    try:
        _load_dotenv()
        import psycopg2
        conn = psycopg2.connect(
            host=os.environ['DB_HOST'],
            port=os.environ['DB_PORT'],
            dbname=os.environ['DB_NAME'],
            user=os.environ['DB_USER'],
            password=os.environ['DB_PASSWORD'],
        )
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT trade_date, symbol, close FROM iv_daily_history "
                "WHERE symbol IN ('VIX', 'VIX9D', 'VIX1D', 'VXN') AND trade_date >= %s AND trade_date <= %s "
                "ORDER BY trade_date, symbol",
                (pd.Timestamp(a).date(), pd.Timestamp(b).date()),
            )
            rows = cur.fetchall()
        finally:
            conn.close()
        df = pd.DataFrame(rows, columns=['trade_date', 'symbol', 'close'])
        if len(df):
            df['trade_date'] = pd.to_datetime(df['trade_date'])
            df['close'] = df['close'].astype(float)
        return df, None
    except Exception as e:
        return None, f'{type(e).__name__}: {str(e)[:120]}'


def _xnys_prev_sessions(trade_dates):
    import exchange_calendars as xc
    cal = xc.get_calendar('XNYS')
    td = pd.DatetimeIndex(pd.to_datetime(trade_dates))
    sess = cal.sessions_in_range(td.min() - pd.Timedelta(days=15), td.max())
    sess = pd.DatetimeIndex(sess).tz_localize(None) if sess.tz is not None else pd.DatetimeIndex(sess)
    s_np = sess.to_numpy()
    pos = np.searchsorted(s_np, td.to_numpy(), side='left') - 1
    return [pd.Timestamp(s_np[p]) if p >= 0 else None for p in pos]


def _bar_fresh_mask(B, e_ns, e_td, max_lag_ns=MAX_BAR_LAG_NS):
    if B is None or not len(B):
        return np.zeros(len(e_ns), dtype=bool), None
    b_ns = B['ns'].to_numpy(np.int64) if 'ns' in B.columns else B.index.tz_convert('UTC').as_unit('ns').asi8
    b_td = pd.to_datetime(B['trade_date']).to_numpy()
    pos = np.searchsorted(b_ns, e_ns, side='right') - 1
    fresh = np.zeros(len(e_ns), dtype=bool)
    for n in range(len(e_ns)):
        k = int(pos[n])
        if k >= 0 and b_td[k] == e_td[n] and (e_ns[n] - b_ns[k]) <= max_lag_ns:
            fresh[n] = True
    max_td = str(pd.Timestamp(B['trade_date'].max()).date())
    return fresh, max_td


def event_calendar():
    """CPI / NFP / FOMC_DECISION dates from the DB table event_calendar (read-only), with the covered span; empty on any failure (the inputs then log MISSING)."""
    out = {'CPI': set(), 'NFP': set(), 'FOMC_DECISION': set(), 'lo': None, 'hi': None}
    try:
        import psycopg2
        env = {}
        for line in open(os.path.join(BRF.ROOT, '.env')):
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
        conn = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=env.get('DB_PORT', 5432), user=env['DB_USER'], password=env['DB_PASSWORD'], dbname=env['DB_NAME'])
        C = pd.read_sql("SELECT event_date, event_type FROM event_calendar WHERE event_type IN ('CPI','NFP','FOMC_DECISION')", conn); conn.close()
        C['event_date'] = pd.to_datetime(C.event_date)
        for t in ('CPI', 'NFP', 'FOMC_DECISION'):
            out[t] = set(C.loc[C.event_type == t, 'event_date'].dt.strftime('%Y-%m-%d'))
        if len(C):
            out['lo'] = pd.Timestamp(C.event_date.min().year, 1, 1); out['hi'] = pd.Timestamp(C.event_date.max().year, 12, 31)
    except Exception as e:   # never hidden: printed, and the inputs log MISSING
        print('NOTE: event_calendar not read (%s)' % type(e).__name__)
    return out


def entry_inputs(B, Z, i0, i1, hist_from=BRF.HIST_FROM, last_day=None, B_es=None, B_rty=None):
    """Build all 43 entry inputs using the history map's own functions; missing/stale inputs are omitted and explained in missing_why."""
    ns = B.ns.to_numpy(np.int64)
    clk = B.clock.to_numpy(int)
    h_arr = B.high.to_numpy(float)
    l_arr = B.low.to_numpy(float)
    b_td = pd.to_datetime(B['trade_date']).to_numpy()
    if last_day is None:
        last_day = pd.Timestamp(B.trade_date.max()).date().isoformat()

    hist_from_ns = pd.Timestamp(hist_from, tz='UTC').value
    cutoff_ns = pd.Timestamp(last_day, tz='UTC').value + 24 * 3600 * 1_000_000_000 - 1
    cutoff_date = pd.Timestamp(last_day)

    S = {}
    try:
        S = TMF.compute_nq_break_and_structure(B, Z, i0, i1)
    except Exception as e:
        print('NOTE: the NQ structure tags could not be built (%s: %s); they are logged as missing' % (type(e).__name__, str(e)[:120]))

    range_used = TPM.compute_range_used(b_td, ns, h_arr, l_arr, Z['trade_date'], i0, Z['adr'].to_numpy(float))

    dc = B.groupby('trade_date').close.last()
    dc.index = pd.to_datetime(dc.index)
    td = pd.to_datetime(Z.trade_date).values
    pos = dc.index.searchsorted(td)
    prev = np.where(pos >= 1, dc.to_numpy()[np.clip(pos - 1, 0, None)], np.nan)
    side = Z.side.to_numpy(int)
    edge = np.where(side == 1, Z.H.to_numpy(float), Z.L.to_numpy(float))

    e_ns = Z['ns'].to_numpy(np.int64)
    e_td = pd.to_datetime(Z['trade_date']).to_numpy()

    # Cross-index (ES, RTY)
    if B_es is None:
        B_es = _load_window('ES', hist_from, last_day)
    if B_rty is None:
        B_rty = _load_window('RTY', hist_from, last_day)
    es_fresh, es_max = _bar_fresh_mask(B_es, e_ns, e_td)
    rty_fresh, rty_max = _bar_fresh_mask(B_rty, e_ns, e_td)
    if B_es is not None and len(B_es):
        es_confirm, es_sess_ret = TMF.compute_other_index_tags(B_es, Z)
        nq_minus_es_sess = (S['nq_sess_ret_adr'] - es_sess_ret) if 'nq_sess_ret_adr' in S else np.full(len(Z), np.nan)
    else:
        es_confirm = np.full(len(Z), np.nan)
        nq_minus_es_sess = np.full(len(Z), np.nan)
    if B_rty is not None and len(B_rty):
        rty_confirm, _ = TMF.compute_other_index_tags(B_rty, Z, min_date=TMF.RTY_START)
    else:
        rty_confirm = np.full(len(Z), np.nan)

    # Macro returns (ZN, 6E)
    B_zn = _load_macro_window('ZN', hist_from, last_day)
    B_6e = _load_macro_window('6E', hist_from, last_day)
    zn_fresh, zn_max = _bar_fresh_mask(B_zn, e_ns, e_td)
    e6_fresh, e6_max = _bar_fresh_mask(B_6e, e_ns, e_td)
    zn_tags = TMF.compute_macro_returns(B_zn, Z, 'zn') if B_zn is not None else {'zn_ret_30m': np.full(len(Z), np.nan), 'zn_ret_sess': np.full(len(Z), np.nan)}
    e6_tags = TMF.compute_macro_returns(B_6e, Z, '6e') if B_6e is not None else {'6e_ret_30m': np.full(len(Z), np.nan), '6e_ret_sess': np.full(len(Z), np.nan)}

    # VX term structure
    vx_tags = TMF.compute_vx_tags(Z, min_ns=hist_from_ns, cutoff_ns=cutoff_ns)

    # VIX / VIX9D / VXN from DB iv_daily_history
    iv_start = '2026-06-15' if pd.Timestamp(hist_from) > pd.Timestamp(BRF.V.SEALED[1]) else (pd.Timestamp(hist_from) - pd.Timedelta(days=30)).date().isoformat()
    iv_df, iv_err = _load_iv_daily(iv_start, last_day)
    prev_xnys = _xnys_prev_sessions(Z['trade_date'])
    if iv_df is not None and len(iv_df):
        vix_tags = TPM.compute_vix_tags(Z['trade_date'], iv_df)
        vxn_df = iv_df[iv_df['symbol'] == 'VXN'][['trade_date', 'close']]
        vix_only_df = iv_df[iv_df['symbol'] == 'VIX'][['trade_date', 'close']]
        vol_tags = TMF.compute_daily_vol_tags(Z['trade_date'], None, vxn_df, vix_only_df, cutoff_date=cutoff_date)
        iv_dates = {sym: iv_df.loc[iv_df['symbol'] == sym, 'trade_date'].sort_values().to_numpy() for sym in ('VIX', 'VIX9D', 'VXN')}
    else:
        vix_tags = {'vix': np.full(len(Z), np.nan), 'vix9d_ratio': np.full(len(Z), np.nan)}
        vol_tags = {'vxn_vix_ratio': np.full(len(Z), np.nan)}
        iv_dates = {}

    # Calendar + nq_roll_week
    roll_df = pd.read_parquet(TMF.ROLL_NQ_PATH, columns=['trade_date', 'roll'],
                              filters=[('trade_date', '>=', pd.Timestamp(hist_from)), ('trade_date', '<=', pd.Timestamp(last_day))])
    cal_tags = TMF.compute_calendar_tags(Z['trade_date'], roll_df, cutoff_date=cutoff_date)
    roll_max = pd.to_datetime(roll_df['trade_date']).max() if len(roll_df) else None

    # GEX / CPI / NFP / FOMC coverage check
    gex_df = pd.read_csv(TMF.GEX_CSV, usecols=['date', 'gex'])
    gex_df['date'] = pd.to_datetime(gex_df['date'])
    gex_max = gex_df['date'].max()
    gex_vals = TMF.compute_daily_vol_tags(Z['trade_date'], gex_df, pd.DataFrame(columns=['trade_date', 'close']), pd.DataFrame(columns=['trade_date', 'close']), cutoff_date=cutoff_date)['gex']

    rel_df = pd.read_csv(CPI_CSV)
    rel_df['date'] = pd.to_datetime(rel_df['date'])
    rel_max = rel_df['date'].max()
    cpi_dates = set(rel_df.loc[rel_df['series'].str.upper().str.contains('CPI'), 'date'].dt.strftime('%Y-%m-%d'))
    nfp_dates = set(rel_df.loc[~rel_df['series'].str.upper().str.contains('CPI'), 'date'].dt.strftime('%Y-%m-%d'))

    fomc_df = pd.read_csv(FOMC_CSV, parse_dates=['event_date'])
    fomc_max = fomc_df['event_date'].max()
    fomc_dates = set(fomc_df['event_date'].dt.strftime('%Y-%m-%d'))
    cal = event_calendar()   # 2026 on: the live event_calendar table (CPI / NFP / FOMC_DECISION), same flag = 'the trade date is a release date'

    out, why_list = [], []
    for n in range(len(Z)):
        d = pd.Timestamp(td[n])
        d_str = d.strftime('%Y-%m-%d')
        px_prev = prev_xnys[n]
        m = int(clk[i0[n]]) - 1
        why = {}

        x = dict(
            cell=str(Z.cell.iloc[n]),
            side=float(side[n]),
            entry_min_et=float(m),
            min_to_close=float(960 - m),
            adr=float(Z.adr.iloc[n]),
            d_over_adr=float(4.0 * Z.risk.iloc[n] / Z.adr.iloc[n]),
            month=float(d.month),
            weekday=float(d.dayofweek),
        )
        epc = float(side[n] * (edge[n] - prev[n]) / Z.adr.iloc[n])
        if np.isfinite(epc):
            x['edge_vs_pclose_adr'] = epc
        else:
            why['edge_vs_pclose_adr'] = 'no prior NQ session'

        if np.isfinite(range_used[n]):
            x['range_used'] = float(range_used[n])
        else:
            why['range_used'] = 'no prior bars in session'

        for k in NQ_STRUCT:
            if k in S and np.isfinite(S[k][n]):
                x[k] = float(S[k][n])
            else:
                why[k] = 'insufficient NQ history'

        # ES / RTY
        if es_fresh[n] and np.isfinite(es_confirm[n]):
            x['es_confirm'] = float(es_confirm[n])
        else:
            why['es_confirm'] = f'ES bars missing/stale at break (max {es_max})'
        if es_fresh[n] and np.isfinite(nq_minus_es_sess[n]):
            x['nq_minus_es_sess_adr'] = float(nq_minus_es_sess[n])
        else:
            why['nq_minus_es_sess_adr'] = f'ES bars missing/stale at break (max {es_max})'
        if rty_fresh[n] and np.isfinite(rty_confirm[n]):
            x['rty_confirm'] = float(rty_confirm[n])
        else:
            why['rty_confirm'] = f'RTY bars missing/stale at break (max {rty_max})'

        # ZN / 6E
        for k, arr, fresh, mx, sym in (
            ('zn_ret_30m', zn_tags['zn_ret_30m'], zn_fresh[n], zn_max, 'ZN'),
            ('zn_ret_sess', zn_tags['zn_ret_sess'], zn_fresh[n], zn_max, 'ZN'),
            ('6e_ret_30m', e6_tags['6e_ret_30m'], e6_fresh[n], e6_max, '6E'),
            ('6e_ret_sess', e6_tags['6e_ret_sess'], e6_fresh[n], e6_max, '6E'),
        ):
            if fresh and np.isfinite(arr[n]):
                x[k] = float(arr[n])
            elif not fresh:
                why[k] = f'{sym} bars missing/stale at break (max {mx})'
            else:
                why[k] = f'{sym} contract roll or 30m gap'

        # VX
        for k in ('vx_front_minus_second', 'vx_fms_chg_30m'):
            if np.isfinite(vx_tags[k][n]):
                x[k] = float(vx_tags[k][n])
            else:
                why[k] = 'VX bars missing/stale (>30m gap or contract roll)'

        # VIX / VIX9D / VXN
        if iv_err is not None:
            for k in ('vix', 'vix9d_ratio', 'vxn_vix_ratio'):
                why[k] = f'iv_daily_history unavailable ({iv_err})'
        else:
            def _iv_latest(sym):
                arr = iv_dates.get(sym)
                if arr is None or not len(arr):
                    return None
                p = int(np.searchsorted(arr, d.to_datetime64(), side='left')) - 1
                return pd.Timestamp(arr[p]) if p >= 0 else None

            lv_vix, lv_9d, lv_vxn = _iv_latest('VIX'), _iv_latest('VIX9D'), _iv_latest('VXN')
            vix_fresh = lv_vix is not None and (px_prev is None or lv_vix >= px_prev)
            v9d_fresh = lv_9d is not None and (px_prev is None or lv_9d >= px_prev)
            vxn_fresh = lv_vxn is not None and (px_prev is None or lv_vxn >= px_prev)

            if vix_fresh and np.isfinite(vix_tags['vix'][n]):
                x['vix'] = float(vix_tags['vix'][n])
            else:
                why['vix'] = f'iv_daily_history VIX stale (latest {lv_vix.date() if lv_vix else None} < {px_prev.date() if px_prev else None})'

            if vix_fresh and v9d_fresh and np.isfinite(vix_tags['vix9d_ratio'][n]):
                x['vix9d_ratio'] = float(vix_tags['vix9d_ratio'][n])
            else:
                why['vix9d_ratio'] = why.get('vix') or f'iv_daily_history VIX9D stale (latest {lv_9d.date() if lv_9d else None} < {px_prev.date() if px_prev else None})'

            if vix_fresh and vxn_fresh and np.isfinite(vol_tags['vxn_vix_ratio'][n]):
                x['vxn_vix_ratio'] = float(vol_tags['vxn_vix_ratio'][n])
            else:
                why['vxn_vix_ratio'] = why.get('vix') or f'iv_daily_history VXN stale (latest {lv_vxn.date() if lv_vxn else None} < {px_prev.date() if px_prev else None})'

        # Calendar
        for k in ('opex_day', 'quad_witch', 'month_end', 'quarter_end'):
            x[k] = float(bool(cal_tags[k][n]))
        if roll_max is not None and d <= roll_max:
            x['nq_roll_week'] = float(bool(cal_tags['nq_roll_week'][n]))
        else:
            why['nq_roll_week'] = f'roll_NQ stale (max {roll_max.date() if roll_max is not None else None})'

        # GEX / CPI / NFP / FOMC
        if px_prev is not None and gex_max >= px_prev and np.isfinite(gex_vals[n]):
            x['gex'] = float(gex_vals[n])
        else:
            why['gex'] = 'no 2026 source' if d.year >= 2026 else f'DIX.csv stale (max {gex_max.date()})'

        if d <= rel_max:
            x['cpi'] = float(d_str in cpi_dates)
            x['nfp'] = float(d_str in nfp_dates)
        elif cal['lo'] is not None and cal['lo'] <= d <= cal['hi']:
            x['cpi'] = float(d_str in cal['CPI'])
            x['nfp'] = float(d_str in cal['NFP'])
        else:
            why['cpi'] = 'no 2026 source' if d.year >= 2026 else f'release CSV stale (max {rel_max.date()})'
            why['nfp'] = 'no 2026 source' if d.year >= 2026 else f'release CSV stale (max {rel_max.date()})'

        if d <= fomc_max:
            x['fomc'] = float(d_str in fomc_dates)
        elif cal['lo'] is not None and cal['lo'] <= d <= cal['hi']:
            x['fomc'] = float(d_str in cal['FOMC_DECISION'])
        else:
            why['fomc'] = 'no 2026 source' if d.year >= 2026 else f'FOMC CSV stale (max {fomc_max.date()})'

        out.append({k: v for k, v in x.items() if k in ADV.ALL_ENTRY_INPUTS})
        why_list.append({k: why[k] for k in ADV.ALL_ENTRY_INPUTS if k not in out[-1] and k in why})
    return out, why_list, B_es, B_rty


def _intrade_context(B, B_es, B_rty, hist_from, last_day):
    nq = ADV.BRM._build_nq_session_structures(B)
    es_cache = ADV.BRM._build_other_index_cache(B_es) if B_es is not None and len(B_es) else None
    rty_cache = ADV.BRM._build_other_index_cache(B_rty, min_date=ADV.BRM.RTY_START) if B_rty is not None and len(B_rty) else None
    hist_from_ns = pd.Timestamp(hist_from, tz='UTC').value
    cutoff_ns = pd.Timestamp(last_day, tz='UTC').value + 24 * 3600 * 1_000_000_000 - 1
    vx_series = ADV.BRM._compute_vx_series(min_ns=hist_from_ns, cutoff_ns=cutoff_ns)
    es_max = str(pd.Timestamp(B_es['trade_date'].max()).date()) if B_es is not None and len(B_es) else None
    rty_max = str(pd.Timestamp(B_rty['trade_date'].max()).date()) if B_rty is not None and len(B_rty) else None
    return dict(nq=nq, es_cache=es_cache, rty_cache=rty_cache, vx_series=vx_series, es_max=es_max, rty_max=rty_max)


def _point_inputs(ctx, ns, n_trade, i0_n, z, q):
    k = int(q['pt_bar_idx'])
    td_n = pd.to_datetime(z.trade_date).to_datetime64()
    side = int(z.side)
    e = float(z.entry)
    D = abs((z.H if z.d == 1 else z.L) - e)
    stp = GBR.grid(e - side * GBR.F * D, side != 1)
    risk = abs(e - stp)

    pt_in = {col: float(q[col]) for col in NQ_POINT}
    pt_why = {}

    nq_in = ADV.BRM._compute_in_trade_nq_inputs(ctx['nq'], n_trade, int(i0_n), k, side, e, risk, float(z.adr), 0.0, 0, float(q['mfe_r_at_pt']), td_n)
    if np.isfinite(nq_in['rvol_since_entry']):
        pt_in['rvol_since_entry'] = float(nq_in['rvol_since_entry'])
    else:
        pt_why['rvol_since_entry'] = 'insufficient NQ volume history'

    pt_ns = np.array([int(ns[k])], dtype=np.int64)
    pt_td = np.array([td_n])
    pt_cell = np.array([str(z.cell)], dtype=object)
    pt_side = np.array([side], dtype=int)
    pt_entry_ns = np.array([int(ns[int(i0_n)])], dtype=np.int64)
    pt_brk_ns = np.array([int(z.ns)], dtype=np.int64)
    pt_nq_ret = np.array([float(q['nq_ret_adr_at_pt'])], dtype=float)

    if ctx['es_cache'] is not None:
        es_c, nq_es = ADV.BRM._eval_other_index_at_points(ctx['es_cache'], pt_ns, pt_td, pt_cell, pt_side, pt_entry_ns, pt_nq_ret)
        es_fresh = _point_bar_fresh(ctx['es_cache'], int(ns[k]), td_n)
        if es_fresh and np.isfinite(es_c[0]):
            pt_in['es_confirm_now'] = float(es_c[0])
        else:
            pt_why['es_confirm_now'] = f"ES bars missing/stale at point (max {ctx['es_max']})"
        if es_fresh and np.isfinite(nq_es[0]):
            pt_in['nq_minus_es_since_entry'] = float(nq_es[0])
        else:
            pt_why['nq_minus_es_since_entry'] = f"ES bars missing/stale at point (max {ctx['es_max']})"
    else:
        pt_why['es_confirm_now'] = 'ES bars unavailable'
        pt_why['nq_minus_es_since_entry'] = 'ES bars unavailable'

    if ctx['rty_cache'] is not None:
        rty_c, _ = ADV.BRM._eval_other_index_at_points(ctx['rty_cache'], pt_ns, pt_td, pt_cell, pt_side)
        rty_fresh = _point_bar_fresh(ctx['rty_cache'], int(ns[k]), td_n)
        if rty_fresh and np.isfinite(rty_c[0]):
            pt_in['rty_confirm_now'] = float(rty_c[0])
        else:
            pt_why['rty_confirm_now'] = f"RTY bars missing/stale at point (max {ctx['rty_max']})"
    else:
        pt_why['rty_confirm_now'] = 'RTY bars unavailable'

    vx_chg = ADV.BRM._eval_vx_chg_since_entry(ctx['vx_series'], pt_ns, pt_brk_ns)
    if np.isfinite(vx_chg[0]):
        pt_in['vx_fms_chg_since_entry'] = float(vx_chg[0])
    else:
        pt_why['vx_fms_chg_since_entry'] = 'VX bars missing/stale (>30m gap or contract roll)'

    return pt_in, pt_why


def _point_bar_fresh(cache, pt_ns_val, td_val):
    ns_arr = cache['ns']
    td_arr = cache['td']
    pos = int(np.searchsorted(ns_arr, pt_ns_val, side='right')) - 1
    return pos >= 0 and td_arr[pos] == td_val and (pt_ns_val - int(ns_arr[pos])) <= MAX_BAR_LAG_NS


def build(first_day, last_day=None, hist_from=BRF.HIST_FROM):
    model = json.load(open(MODEL))
    ctx = json.load(open(CTX))['market_entry']
    mpc = json.load(open(MOVE_RESULT))['cuts']
    end_day = pd.Timestamp(last_day) if last_day is not None else pd.Timestamp(datetime.date.today())
    B = _load_window(BRF.SYM, hist_from, end_day)
    assert B is not None, 'no bars'
    through = pd.Timestamp(B.trade_date.max()).date().isoformat()
    _, Z, _, _, _ = BRF.OYC.book(B)
    td = pd.to_datetime(Z.trade_date)
    keep = (td >= pd.Timestamp(first_day)) & td.isin(BRF.completed(B)) & np.isfinite(Z.gross.to_numpy(float))
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    Z = Z[keep].sort_values('ns').reset_index(drop=True)
    T, P = [], []
    if not len(Z):
        return pd.DataFrame(), pd.DataFrame(), through
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    i0 = np.searchsorted(ns, Z.ns.to_numpy()) + 1
    i1 = np.searchsorted(ns, Z.end_ns.to_numpy()) + 1
    X, why_list, B_es, B_rty = entry_inputs(B, Z, i0, i1, hist_from=hist_from, last_day=through)
    pt_ctx = _intrade_context(B, B_es, B_rty, hist_from=hist_from, last_day=through)
    MP = BMP.readings(B, Z[['ns', 'trade_date', 'side', 'entry']], BMP.adr20_table(B))
    for n, z in enumerate(Z.itertuples(index=False)):
        side, e = int(z.side), float(z.entry)
        D = abs((z.H if z.d == 1 else z.L) - e)
        tg, stp = GBR.grid(e + side * D, side == 1), GBR.grid(e - side * GBR.F * D, side != 1)
        W = ADV.trade_walk(ns, o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, tg, float(z.adr))
        p0 = W['plans']['P0']
        assert p0['code'] == int(z.code) and abs(p0['gross'] - float(z.gross)) < 1e-9, f'{z.trade_date} {z.cell}: the walk does not reproduce the paper book'
        hb, be, bk, trig = BCT.walk(o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, tg)
        assert abs(hb - float(z.gross)) < 1e-9, 'the +1R walk does not reproduce the paper book'
        a = ADV.advise(model, X[n])
        tid = f"{pd.Timestamp(z.trade_date).date()}_{z.cell}"
        t_row = dict(
            trade=tid, trade_date=pd.Timestamp(z.trade_date), cell=z.cell, side=side,
            d_over_adr=X[n]['d_over_adr'], pre30_range_adr=X[n].get('pre30_range_adr', np.nan),
            entry_call=a['call'], entry_plan=a['plan'],
            pred_p0=a['pred_p0'], pred_p1_diff=a['pred_p1_diff'], pred_p2_diff=a['pred_p2_diff'],
            n_missing=a['n_missing'], n_inputs=len(ADV.ALL_ENTRY_INPUTS),
            missing_why=json.dumps(why_list[n], sort_keys=True),
            usd_p0=p0['usd'], usd_p1=W['plans']['P1']['usd'], usd_p2=W['plans']['P2']['usd'],
            **context_tags(ctx, X[n], side, z.cell), **move_tags(MP.iloc[n], mpc),
            closed_1r=bool(trig), usd_be_at_1r_close=float(BRF_usd(be, z.adr)), usd_bank_at_1r_close=float(BRF_usd(bk, z.adr)),
            **{f'usd_target_{nm}': BRR.usd_at(o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, float(z.adr), rt, D / 4.0) for nm, rt in (('6r', 6.0), ('8r', 8.0), ('none', 1e6))},
        )
        for col in ADV.ALL_ENTRY_INPUTS:
            if col not in t_row:
                t_row[col] = X[n].get(col, np.nan)
        T.append(t_row)
        for q in W['points']:
            pt_in, pt_why = _point_inputs(pt_ctx, ns, n, i0[n], z, q)
            b = ADV.advise(model, X[n], pt_in, q['pt_type'])
            comb_why = dict(why_list[n])
            comb_why.update(pt_why)
            p_row = dict(
                trade=tid, trade_date=pd.Timestamp(z.trade_date), pt_type=q['pt_type'],
                mfe_r_at_pt=q['mfe_r_at_pt'], minutes=q['minutes_since_entry'],
                call=b['call'], p_hold_beats_exit=b['p_hold_beats_exit'],
                p_ends_loser=b['p_ends_loser'], p_target_first=b['p_target_first'],
                pred_exit_diff=b['pred_exit_diff'], pred_be_diff=b['pred_be_diff'], pred_prev_diff=b['pred_prev_diff'],
                n_missing=b['n_missing'], missing_why=json.dumps(comb_why, sort_keys=True),
                usd_hold=q['usd_hold'], usd_exit=q['usd_exit'], usd_be=q['usd_tighten_be'], usd_prev=q['usd_tighten_prev'],
            )
            for col in ADV.ALL_INTRADE_INPUTS:
                p_row[col] = pt_in.get(col, np.nan)
            P.append(p_row)
    return pd.DataFrame(T), pd.DataFrame(P), through


def BRF_usd(g, adr):
    return ADV.BRM._to_usd(g, adr)


def third_of(v, cuts, names):
    return 'na' if v is None or not np.isfinite(v) else (names[0] if v <= cuts[0] else names[1] if v <= cuts[1] else names[2])


def context_tags(ctx, x, side, cell):
    """Each live trade's context in the history table's own buckets (cuts frozen from 2016-10..2025-05), and what history showed there at a +1R close (breakeven minus hold,
    dollars a trade, day-blocked 90 % range). Labels to accumulate and compare as trades arrive; never a verdict on their own."""
    out = {}
    for key, col, names in (('run_up', 'pre30_range_adr', ('quiet', 'middle', 'big')), ('clock', 'entry_min_et', ('early', 'mid', 'late')), ('target_size', 'd_over_adr', ('near', 'middle', 'far')),
                            ('touches', 'touches', ('few', 'middle', 'many'))):
        b = third_of(x.get(col, np.nan), ctx[key]['cuts'], names)
        out[f'ctx_{key}'] = b
        out[f'hist_be_minus_hold_{key}'] = json.dumps(ctx[key][b]['be_minus_hold']) if b != 'na' else None
    out['ctx_side'] = 'long' if side == 1 else 'short'
    out['ctx_range'] = 'overnight' if cell == 'ON_BO' else 'first_hour'
    return out


def move_tags(r, cuts):
    """Where the break sat in its move (look 1076's buckets): the day's move so far / ADR20 in quarters, the swing so far against a typical swing (book quartiles), the kind of day."""
    dm, sw, dt = float(r.day_move), float(r.swing_ratio), float(r.day_type)
    return dict(day_move_adr=dm, swing_ratio=sw, day_type_ratio=dt, ctx_day_move='na' if not np.isfinite(dm) else ['0-25%', '25-50%', '50-75%', '75%+'][int(np.searchsorted([.25, .5, .75], dm, side='left'))],
                ctx_swing='na' if not np.isfinite(sw) else ['1st quarter', '2nd', '3rd', '4th'][int(np.searchsorted(cuts['swing_ratio'], sw, side='left'))],
                ctx_day_type='na' if not np.isfinite(dt) else ['quiet', 'normal', 'wild'][int(np.searchsorted(cuts['day_type'], dt, side='left'))])


def counts(T, P, through, since):
    return dict(bars_through=through, since=since, trades=int(len(T)), points=int(len(P)), entry_calls=T.entry_call.value_counts().to_dict() if len(T) else {}, entry_plans=T.entry_plan.value_counts().to_dict() if len(T) else {},
                point_calls=P.call.value_counts().to_dict() if len(P) else {}, inputs_missing_median=float(T.n_missing.median()) if len(T) else None, inputs_total=int(T.n_inputs.iloc[0]) if len(T) else None,
                next_read=next((r for r in READS if len(T) < r), None), run_up=T.ctx_run_up.value_counts().to_dict() if len(T) and 'ctx_run_up' in T else {},
                closed_1r=int(T.closed_1r.sum()) if len(T) and 'closed_1r' in T else 0)


def log():
    os.makedirs(OUT, exist_ok=True)
    T, P, through = build(FORWARD_FROM)
    T.to_parquet(LOG_T)
    P.to_parquet(LOG_P)
    print(json.dumps(counts(T, P, through, FORWARD_FROM)))


def dry(last_n=4):
    T, P, through = build('2026-11-20', (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).date().isoformat())
    d = sorted(pd.to_datetime(T.trade_date).unique())[-last_n:]
    T = T[pd.to_datetime(T.trade_date).isin(d)]
    P = P[pd.to_datetime(P.trade_date).isin(d)]
    k = counts(T, P, through, 'dry')
    k.update(
        sessions_checked=len(d),
        walk_reproduces_the_paper_book=True,
        odds_between_0_and_1=bool(P[['p_hold_beats_exit', 'p_ends_loser', 'p_target_first']].apply(lambda s: s.between(0, 1).all()).all()) if len(P) else None,
        predictions_finite=bool(np.isfinite(T[['pred_p0', 'pred_p1_diff', 'pred_p2_diff']].to_numpy()).all()),
        n_missing_by_trade=[dict(trade=r.trade, n_missing=int(r.n_missing), missing_why=json.loads(r.missing_why)) for r in T.itertuples(index=False)],
        point_n_missing_median=float(P.n_missing.median()) if len(P) else None,
    )
    print(json.dumps(k))


def show():
    assert os.path.exists(LOG_T), 'no log yet: run the log stage after a close'
    T, P = pd.read_parquet(LOG_T), pd.read_parquet(LOG_P)
    print(json.dumps(counts(T, P, 'saved log', FORWARD_FROM)))


def read():
    assert os.path.exists(LOG_T), 'no log yet'
    T, P = pd.read_parquet(LOG_T), pd.read_parquet(LOG_P)
    if len(T) < READS[0]:
        sys.exit(f'refused: {len(T)} trades logged; the first read is at {READS[0]}')
    mk = os.path.join(OUT, f'look_read_{max(r for r in READS if len(T) >= r)}.txt')
    if not os.path.exists(mk):
        import subprocess
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ, the paper advisor log, {len(T)} trades', kind='FORWARD', tests=0, script='scripts/edge_plan/break_run_advisor_forward.py',
                                                                                 prereg=PREREG, claimSlug=CLAIM, ref=f'register row 396 read at {len(T)}', label='row 396: the paper advisor read (differences between plans, calls against outcomes); description', notes={}))],
                           cwd=BRF.ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'the look was not logged: nothing is read'
        lk = json.loads(r.stdout.strip().splitlines()[-1])['id']
        open(mk, 'w').write(str(lk))
    print(f'{len(T)} trades | differences against today\'s rule, dollars a trade: 1R target {(T.usd_p1 - T.usd_p0).mean():+.1f}, 2R target {(T.usd_p2 - T.usd_p0).mean():+.1f}')
    for pt, G in P.groupby('pt_type'):
        print(f"  at {pt:5s} n {len(G):3d}: bank - hold {(G.usd_exit - G.usd_hold).mean():+.1f}, breakeven - hold {(G.usd_be - G.usd_hold).mean():+.1f} | hold beat banking {((G.usd_hold > G.usd_exit).mean()):.0%} (model said {G.p_hold_beats_exit.mean():.0%}) | "
              f"ended a loser {((G.usd_hold < 0).mean()):.0%} (model said {G.p_ends_loser.mean():.0%}) | calls {G.call.value_counts().to_dict()}")
        for call, H in G[G.call != 'hold'].groupby('call'):
            col = {'bank': 'usd_exit', 'breakeven': 'usd_be', 'trail': 'usd_prev'}[call]
            print(f"      when it said {call} (n {len(H)}): that choice minus holding {(H[col] - H.usd_hold).mean():+.1f}")


def parity():
    """Compare forward input path on 20 saved trades (2025-03-01..2025-05-16) against map_factors.parquet & labels_points.parquet."""
    mf = pd.read_parquet(_read_path('scratch', 'edge_plan', 'trade_path_map', 'map_factors.parquet'))
    lp = pd.read_parquet(_read_path('scratch', 'edge_plan', 'break_run_model', 'labels_points.parquet'))
    sub = mf[(mf['trade_date'] >= pd.Timestamp('2025-03-01')) & (mf['trade_date'] <= pd.Timestamp('2025-05-16'))].sort_values('ns').tail(20).reset_index(drop=True)
    assert len(sub) == 20, f'expected 20 saved trades, got {len(sub)}'
    T, P, _ = build('2025-03-01', last_day='2025-05-16', hist_from='2024-09-01')
    t_sub = T.tail(20).reset_index(drop=True)
    assert len(t_sub) == 20 and list(t_sub['cell']) == list(sub['cell']) and list(pd.to_datetime(t_sub['trade_date'])) == list(pd.to_datetime(sub['trade_date']))

    newly_fed_entry = [
        'range_used', 'vix', 'vix9d_ratio', 'vxn_vix_ratio', 'vx_front_minus_second', 'vx_fms_chg_30m',
        'gex', 'es_confirm', 'rty_confirm', 'nq_minus_es_sess_adr', 'zn_ret_30m', 'zn_ret_sess',
        '6e_ret_30m', '6e_ret_sess', 'cpi', 'nfp', 'fomc', 'opex_day', 'quad_witch', 'month_end', 'quarter_end', 'nq_roll_week',
    ]
    entry_counts = {}
    for col in newly_fed_entry:
        a = t_sub[col].to_numpy(float)
        b = sub[col].to_numpy(float)
        ok = np.isclose(a, b, atol=1e-9, rtol=0.0, equal_nan=True)
        entry_counts[col] = f'{int(ok.sum())}/20'

    # Compare in-trade inputs on matching trades
    sub_idx = set(mf.index[(mf['trade_date'] >= pd.Timestamp('2025-03-01')) & (mf['trade_date'] <= pd.Timestamp('2025-05-16'))].tolist()[-20:])
    lp_sub = lp[lp['trade_idx'].isin(sub_idx)].copy()
    lp_sub['trade'] = lp_sub['trade_date'].dt.strftime('%Y-%m-%d') + '_' + lp_sub['cell'].astype(str)
    m_pts = P.merge(lp_sub, on=['trade', 'pt_type'], suffixes=('_fwd', '_ref'))
    intrade_counts = {}
    for col in ('es_confirm_now', 'rty_confirm_now', 'nq_minus_es_since_entry', 'vx_fms_chg_since_entry', 'rvol_since_entry'):
        a = m_pts[f'{col}_fwd'].to_numpy(float)
        b = m_pts[f'{col}_ref'].to_numpy(float)
        ok = np.isclose(a, b, atol=1e-9, rtol=0.0, equal_nan=True)
        intrade_counts[col] = f'{int(ok.sum())}/{len(m_pts)}'

    print(json.dumps(dict(trades=20, points=len(m_pts), entry_parity=entry_counts, intrade_parity=intrade_counts), indent=2))


if __name__ == '__main__':
    {'log': log, 'dry': dry, 'show': show, 'read': read, 'parity': parity}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
