"""Research Lab Visual Setup Sandbox engine (Strategy Builder interactive mode).

Powers multi-dial interactive exploration over non-blind RECENT setup fires (fires.parquet + b0_context.pkl).
Respects all repo data-integrity rules:
  * Real fires only (ACTIVE/SHADOW), is_cluster_primary (hr-006 / hr-007), blind excluded, no sealed dates.
  * Excludes 16:00-18:00 ET post-close flood rows 2026-07-09..2026-09-16 (cv-051).
  * Causal market/volatility joins via explore_engine (hr-020 / hr-022 / cv-028): VIX, VIX1D/VIX, VIX 5d chg,
    prior-day range vs 20d median, ADR20, 4H VA migration & acceptance.
  * Apples-to-apples Baseline vs Dialed computed in the same pass (hr-041); sum(pnl)/N for $/trade (hr-062);
    day-blocked bootstrap 90% CI (hr-038 / cv-025); RTH vs Globex split (hr-002); 10-12 confound split (hr-061).
"""
import json
import math
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'fire_sim'), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import b0_context as B  # noqa: E402
import explore_engine as E  # noqa: E402
import explore_stats as S  # noqa: E402

CONFOUND_DATE = '2026-10-12'
SIM1_FEE_RT = 2.0
TICK_USD_MNQ = 0.50
DOW_ORDER = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri']
THIRD_ORDER = ['Low third', 'Middle third', 'High third']
_CACHE = {'key': None, 'df': None, 'meta': None}


def _manifest_id():
    with open(os.path.join(E.STORE, 'manifest.json')) as fh:
        return json.load(fh).get('build_id')


def _compute_adr20_causal(dec):
    d = E.tbl('bars_1d')
    d = d[d.root == 'NQ'].sort_values('trade_date').copy()
    rng = (d.high - d.low).astype(float)
    d['adr20'] = rng.rolling(E.ADR_N, min_periods=E.ADR_N).mean()
    d['adr20_med'] = d['adr20'].rolling(E.ROLL_N, min_periods=E.MIN_HIST).median()
    d['t'] = pd.to_datetime(d.avail_utc, utc=True)
    vals = E._asof(dec, d, 't', 'adr20').astype(float)
    meds = E._asof(dec, d, 't', 'adr20_med').astype(float)
    ref_d = d[d.win.isin(['EXPLORE', 'RECENT'])].sort_values('trade_date')
    ref_dates = pd.to_datetime(ref_d.trade_date).to_numpy()
    ref_vals = ref_d.adr20.shift(1).to_numpy(float)
    lab = E.bucketize_vs_reference(vals, dec, ref_dates, ref_vals)
    return vals, meds, lab


def _load_frame():
    b0_mtime = os.path.getmtime(B.PATH) if os.path.exists(B.PATH) else 0
    key = (_manifest_id(), b0_mtime)
    if _CACHE['key'] == key and _CACHE['df'] is not None:
        return _CACHE['df'], _CACHE['meta']

    f = E.tbl('fires')
    f = f[(f.win == 'RECENT') & f.is_cluster_primary.astype(bool) & ~f.blind.astype(bool)].copy()
    t_et = pd.to_datetime(f.fired_at, format='ISO8601').dt.tz_localize(E.TZ, ambiguous='NaT', nonexistent='shift_forward')
    f['et_ts'] = t_et
    f = f.dropna(subset=['et_ts']).copy()
    f['et_hour'] = f['et_ts'].dt.hour.astype(int)
    f['et_min'] = (f['et_ts'].dt.hour * 60 + f['et_ts'].dt.minute).astype(int)
    f['et_time_str'] = f['et_ts'].dt.strftime('%H:%M')
    f['session_date_str'] = pd.to_datetime(f.session_date).dt.strftime('%Y-%m-%d')

    # cv-051: exclude 16:00-18:00 ET post-close flood rows 2026-07-09..2026-09-16
    flood = (
        (f['session_date_str'] >= '2026-07-09')
        & (f['session_date_str'] <= '2026-09-16')
        & (f['et_hour'] >= 16)
        & (f['et_hour'] < 18)
    )
    f = f[~flood].reset_index(drop=True)

    # Tag B0 membership from b0_context.pkl if available
    b0_ids = set()
    forward_start = '2026-11-16'
    if os.path.exists(B.PATH):
        ctx = B.load()
        w = ctx['work']
        b0_mask = np.asarray(ctx['b0_mask'], bool)
        b0_ids = set(int(i) for i in w.id.to_numpy()[b0_mask])
        forward_start = str(ctx.get('forward_start', forward_start))
    f['in_b0'] = f['id'].isin(b0_ids)

    # Build causal decision frame for explore_engine factor joins (hr-020 / hr-022)
    dec = pd.DataFrame({
        'id': f.id.to_numpy(),
        'trade_date': pd.to_datetime(f.session_date).to_numpy(),
        'session': f.session.astype(str).to_numpy(),
        'decision_utc': f['et_ts'].dt.tz_convert('UTC').to_numpy(),
        'adr': np.nan,
    }, index=f.index)
    dec['decision_utc'] = pd.to_datetime(dec['decision_utc'], utc=True)

    for fid, col_val, col_bkt in (
        ('vix_level', 'vix_level', 'vix_level_b'),
        ('vix1d_vix', 'vix1d_vix', 'vix1d_vix_b'),
        ('vix_change_5d', 'vix_change_5d', 'vix_change_5d_b'),
        ('prior_day_range', 'prior_day_range', 'prior_day_range_b'),
    ):
        lab, vals, _, _ = E.bucket_fires(dec, fid)
        f[col_val] = vals.astype(float)
        f[col_bkt] = lab.astype(object)

    for fid in ('va4h_migration', 'va4h_acceptance'):
        lab, _, _, _ = E.bucket_fires(dec, fid)
        f[fid] = lab.astype(object)

    adr_vals, adr_meds, adr_lab = _compute_adr20_causal(dec)
    f['adr20'] = adr_vals.astype(float)
    f['adr20_med'] = adr_meds.astype(float)
    f['adr20_b'] = adr_lab.astype(object)

    # Calendar labels
    td = pd.to_datetime(f['session_date_str'])
    f['dow'] = f['et_ts'].dt.day_name().str[:3]
    f['month'] = td.dt.strftime('%Y-%m')
    iso = td.dt.isocalendar()
    f['week'] = iso.year.astype(str) + '-W' + iso.week.astype(str).str.zfill(2)
    f['direction'] = f['direction'].fillna('UNKNOWN').astype(str).str.upper()
    f['session'] = f['session'].fillna('UNKNOWN').astype(str).str.upper()
    f['bet_class'] = f['bet_class'].fillna('UNCLASSIFIED').astype(str)
    f['setup_type'] = f['setup_type'].fillna('UNKNOWN').astype(str)
    f['origin_status'] = f['origin_status'].fillna('SHADOW').astype(str).str.upper()
    f = f.sort_values(['session_date_str', 'et_ts', 'id']).reset_index(drop=True)

    # Build catalog metadata on LIVE-filled rows
    live = f[f['filled_LIVE'].fillna(False).astype(bool) & f['dollars_LIVE'].notna()]
    fam_counts = live['bet_class'].value_counts()
    families = [{'id': 'ALL', 'count': int(len(live))}] + [
        {'id': str(k), 'count': int(v)} for k, v in fam_counts.items()
    ]
    setups = []
    for st, g in live.groupby('setup_type'):
        setups.append({
            'id': str(st),
            'family': str(g['bet_class'].mode().iloc[0]) if len(g) else 'UNCLASSIFIED',
            'count': int(len(g)),
            'b0_count': int(g['in_b0'].sum()),
            'rth': int((g['session'] == 'RTH').sum()),
            'globex': int((g['session'] == 'GLOBEX').sum()),
            'long': int((g['direction'] == 'LONG').sum()),
            'short': int((g['direction'] == 'SHORT').sum()),
        })
    setups.sort(key=lambda x: (-x['count'], x['id']))

    def _rng(col):
        s = live[col].dropna()
        if not len(s):
            return None
        return {
            'min': round(float(s.min()), 2),
            'p25': round(float(s.quantile(0.25)), 2),
            'p50': round(float(s.quantile(0.50)), 2),
            'p75': round(float(s.quantile(0.75)), 2),
            'max': round(float(s.max()), 2),
        }

    meta = {
        'build_id': key[0],
        'date_min': str(live['session_date_str'].min()),
        'date_max': str(live['session_date_str'].max()),
        'forward_start': forward_start,
        'confound_date': CONFOUND_DATE,
        'total_fires': int(len(live)),
        'b0_fires': int(live['in_b0'].sum()),
        'families': families,
        'setups': setups,
        'ranges': {
            'vix_level': _rng('vix_level'),
            'vix1d_vix': _rng('vix1d_vix'),
            'prior_day_range': _rng('prior_day_range'),
            'adr20': _rng('adr20'),
        },
        'dows': DOW_ORDER,
        'thirds': THIRD_ORDER,
        'va_migrations': E.CATEGORY_LABELS['va4h_migration'],
        'va_acceptances': E.CATEGORY_LABELS['va4h_acceptance'],
    }
    _CACHE.update({'key': key, 'df': f, 'meta': meta})
    return f, meta


def get_meta():
    _, meta = _load_frame()
    return meta


def _parse_hhmm(s):
    if not s or ':' not in s:
        return None
    try:
        h, m = s.split(':', 1)
        hh, mm = int(h), int(m)
        if 0 <= hh <= 24 and 0 <= mm <= 59:
            return hh * 60 + mm
    except ValueError:
        return None
    return None


def _apply_sizing_and_costs(df, band, fee_rt, slip_ticks, hv_slip_ticks, vol_sizing, contracts):
    raw = df[f'dollars_{band}'].to_numpy(float)
    fee_adj = SIM1_FEE_RT - float(fee_rt)
    base_slip_usd = float(slip_ticks) * 2.0 * TICK_USD_MNQ
    hv_mask = (df['vix_level_b'].to_numpy() == 'High third') | (df['adr20_b'].to_numpy() == 'High third')
    lv_mask = df['vix_level_b'].to_numpy() == 'Low third'
    extra_hv_usd = np.where(hv_mask, float(hv_slip_ticks) * 2.0 * TICK_USD_MNQ, 0.0)
    per_ct = raw + fee_adj - base_slip_usd - extra_hv_usd

    if vol_sizing == 'half_hv':
        mult = np.where(hv_mask, 0.5, 1.0)
    elif vol_sizing == 'inv_adr':
        adr = df['adr20'].to_numpy(float)
        med = df['adr20_med'].to_numpy(float)
        ok = np.isfinite(adr) & np.isfinite(med) & (adr > 0) & (med > 0)
        mult = np.where(ok, np.clip(med / np.where(ok, adr, 1.0), 0.25, 2.0), 1.0)
    elif vol_sizing == 'double_lv':
        mult = np.where(lv_mask, 2.0, 1.0)
    else:
        mult = np.ones(len(df), float)

    size = mult * float(contracts)
    return per_ct * size, size


def _apply_daily_caps(df, pnl, max_trades, stop_losses, dll, profit_lock):
    if not any(v is not None for v in (max_trades, stop_losses, dll, profit_lock)):
        return np.ones(len(df), bool)
    dates = df['session_date_str'].to_numpy()
    keep = np.zeros(len(df), bool)
    cur_day = None
    day_n = 0
    day_losses = 0
    day_pnl = 0.0
    stopped = False
    for i in range(len(df)):
        d = dates[i]
        if d != cur_day:
            cur_day = d
            day_n = 0
            day_losses = 0
            day_pnl = 0.0
            stopped = False
        if stopped:
            continue
        if max_trades is not None and day_n >= max_trades:
            stopped = True
            continue
        keep[i] = True
        v = float(pnl[i])
        day_n += 1
        day_pnl += v
        if v < 0:
            day_losses += 1
        if stop_losses is not None and day_losses >= stop_losses:
            stopped = True
        if dll is not None and day_pnl <= -abs(dll):
            stopped = True
        if profit_lock is not None and day_pnl >= abs(profit_lock):
            stopped = True
    return keep


def _prop_eval_sim(pnl, target=3000.0, dd_limit=2000.0):
    passes = 0
    busts = 0
    eq = 0.0
    peak = 0.0
    for v in pnl:
        eq += float(v)
        if eq > peak:
            peak = eq
        if eq >= target:
            passes += 1
            eq = 0.0
            peak = 0.0
        elif (peak - eq) >= dd_limit:
            busts += 1
            eq = 0.0
            peak = 0.0
    return {'passes': passes, 'busts': busts, 'open_eq': round(eq, 2)}


def _bootstrap_per_trade(dates, pnl, n_boot=400, seed=42):
    if len(pnl) < 5:
        return {'ci90_lo': None, 'ci90_hi': None, 'p_value': None}
    g = pd.DataFrame({'d': dates, 'y': pnl}).groupby('d', sort=True)
    day_sum = g['y'].sum().to_numpy(float)
    day_cnt = g['y'].size().to_numpy(float)
    nd = len(day_sum)
    if nd < 3:
        return {'ci90_lo': None, 'ci90_hi': None, 'p_value': None}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, nd, size=(n_boot, nd))
    tot_y = day_sum[idx].sum(axis=1)
    tot_n = np.maximum(day_cnt[idx].sum(axis=1), 1.0)
    means = tot_y / tot_n
    lo, hi = np.quantile(means, [0.05, 0.95])
    obs = float(pnl.sum() / len(pnl))
    if obs >= 0:
        p = float((1 + np.sum(means <= 0)) / (n_boot + 1)) * 2.0
    else:
        p = float((1 + np.sum(means >= 0)) / (n_boot + 1)) * 2.0
    return {'ci90_lo': round(float(lo), 2), 'ci90_hi': round(float(hi), 2), 'p_value': round(min(1.0, p), 4)}


def _metrics(df, pnl, band):
    n = int(len(pnl))
    if n == 0:
        return {
            'n': 0, 'days': 0, 'net': 0.0, 'per_trade': None, 'per_day': None,
            'win_rate': None, 'wins': 0, 'losses': 0, 'avg_win': None, 'avg_loss': None,
            'profit_factor': None, 'max_dd': 0.0, 'sharpe_ann': None,
            'jackknife_net': None, 'best_day': None, 'worst_day': None,
            'avg_mfe': None, 'avg_mae': None, 'low_n': True,
            'boot': {'ci90_lo': None, 'ci90_hi': None, 'p_value': None},
            'prop_eval': {'passes': 0, 'busts': 0, 'open_eq': 0.0},
        }
    dates = df['session_date_str'].to_numpy()
    daily = pd.Series(pnl).groupby(dates, sort=True).sum()
    days = int(len(daily))
    net = float(pnl.sum())
    wins_mask = pnl > 0
    loss_mask = pnl < 0
    wins = int(wins_mask.sum())
    losses = int(loss_mask.sum())
    gross_win = float(pnl[wins_mask].sum()) if wins else 0.0
    gross_loss = float(abs(pnl[loss_mask].sum())) if losses else 0.0
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else None)

    cum = np.cumsum(pnl)
    peaks = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    max_dd = float(np.max(np.maximum(0.0, peaks - cum))) if n else 0.0
    d_sd = float(daily.std(ddof=1)) if days > 1 else 0.0
    sharpe = round(float(daily.mean() / d_sd * math.sqrt(252.0)), 2) if d_sd > 1e-9 else None
    best_day = float(daily.max())
    worst_day = float(daily.min())
    mfe_col, mae_col = f'mfe_pts_{band}', f'mae_pts_{band}'
    avg_mfe = round(float(df[mfe_col].dropna().mean()), 2) if mfe_col in df and df[mfe_col].notna().any() else None
    avg_mae = round(float(df[mae_col].dropna().mean()), 2) if mae_col in df and df[mae_col].notna().any() else None

    return {
        'n': n,
        'days': days,
        'net': round(net, 2),
        'per_trade': round(net / n, 2),
        'per_day': round(net / max(days, 1), 2),
        'win_rate': round(100.0 * wins / n, 1),
        'wins': wins,
        'losses': losses,
        'avg_win': round(gross_win / wins, 2) if wins else None,
        'avg_loss': round(-gross_loss / losses, 2) if losses else None,
        'profit_factor': pf,
        'max_dd': round(max_dd, 2),
        'sharpe_ann': sharpe,
        'jackknife_net': round(net - best_day, 2),
        'best_day': round(best_day, 2),
        'worst_day': round(worst_day, 2),
        'avg_mfe': avg_mfe,
        'avg_mae': avg_mae,
        'low_n': n < 20,
        'boot': _bootstrap_per_trade(dates, pnl),
        'prop_eval': _prop_eval_sim(pnl),
    }


def _breakdown(df_dial, pnl_dial, df_base, pnl_base, col, order=None, limit=None):
    b_map = pd.Series(pnl_base).groupby(df_base[col].astype(str).to_numpy()).sum().to_dict() if len(df_base) else {}
    rows = []
    if len(df_dial):
        tmp = pd.DataFrame({'k': df_dial[col].astype(str).to_numpy(), 'y': pnl_dial})
        for k, g in tmp.groupby('k', sort=True):
            if k in ('None', 'nan', 'NaN'):
                continue
            ys = g['y'].to_numpy(float)
            n = int(len(ys))
            net = float(ys.sum())
            wins = int((ys > 0).sum())
            gw = float(ys[ys > 0].sum()) if wins else 0.0
            gl = float(abs(ys[ys < 0].sum())) if (ys < 0).any() else 0.0
            rows.append({
                'label': k,
                'n': n,
                'net': round(net, 2),
                'base_net': round(float(b_map.get(k, 0.0)), 2),
                'avg': round(net / n, 2),
                'wr': round(100.0 * wins / n, 1),
                'pf': round(gw / gl, 2) if gl > 0 else (99.0 if gw > 0 else None),
            })
    if order is not None:
        pos = {k: i for i, k in enumerate(order)}
        rows.sort(key=lambda r: (pos.get(r['label'], 999), r['label']))
    elif limit is not None:
        rows.sort(key=lambda r: (-r['n'], r['label']))
        rows = rows[:limit]
    return rows


def run_sandbox(q):
    t0 = time.time()
    df, meta = _load_frame()
    get1 = lambda k, d='': (q.get(k, [d])[0] or d).strip()
    get_float = lambda k: (float(get1(k)) if get1(k) != '' else None)
    get_int = lambda k: (int(float(get1(k))) if get1(k) != '' else None)
    get_list = lambda k: [x.strip() for x in get1(k).replace('|', ',').split(',') if x.strip()]

    book = get1('book', 'all').lower()
    family = get1('family', 'ALL').upper()
    setup = get1('setup', 'ALL')
    band = get1('band', 'LIVE').upper()
    if band not in ('LIVE', 'S', 'R'):
        raise ValueError('band must be LIVE, S, or R')

    date_from = get1('date_from')
    date_to = get1('date_to')
    fee_rt = get_float('fee_rt')
    if fee_rt is None:
        fee_rt = 1.0
    slip_ticks = get_float('slip_ticks') or 0.0
    hv_slip_ticks = get_float('hv_slip_ticks') or 0.0
    vol_sizing = get1('vol_sizing', 'flat').lower()
    contracts = max(0.25, min(20.0, get_float('contracts') or 1.0))

    # Universe mask (shared by Baseline & Dialed for apples-to-apples comparison, hr-041)
    u = df[f'filled_{band}'].fillna(False).astype(bool) & df[f'dollars_{band}'].notna()
    if book == 'b0':
        u &= df['in_b0']
    elif book == 'active':
        u &= (df['origin_status'] == 'ACTIVE')
    elif book == 'shadow':
        u &= (df['origin_status'] == 'SHADOW')
    if family and family != 'ALL':
        u &= (df['bet_class'] == family)
    if setup and setup != 'ALL':
        setups_sel = [s.strip() for s in setup.replace('|', ',').split(',') if s.strip()]
        if setups_sel:
            u &= df['setup_type'].isin(setups_sel)
    if date_from:
        u &= (df['session_date_str'] >= date_from)
    if date_to:
        u &= (df['session_date_str'] <= date_to)

    base_df = df[u].reset_index(drop=True)
    # Baseline uses flat 1x contracts + chosen fee_rt (no extra stress slippage or filters)
    base_pnl, _ = _apply_sizing_and_costs(base_df, band, fee_rt, 0.0, 0.0, 'flat', contracts)

    # Interactive Dial filters on top of Universe
    m = np.ones(len(base_df), bool)
    session = get1('session', 'ALL').upper()
    if session in ('RTH', 'GLOBEX'):
        m &= (base_df['session'] == session).to_numpy()
    direction = get1('direction', 'ALL').upper()
    if direction in ('LONG', 'SHORT'):
        m &= (base_df['direction'] == direction).to_numpy()

    dows = get_list('dows')
    if dows and len(dows) < len(DOW_ORDER):
        m &= base_df['dow'].isin(dows).to_numpy()

    t_from = _parse_hhmm(get1('time_from'))
    t_to = _parse_hhmm(get1('time_to'))
    if t_from is not None and t_to is not None and t_from != t_to:
        em = base_df['et_min'].to_numpy()
        if t_from < t_to:
            m &= (em >= t_from) & (em < t_to)
        else:
            m &= (em >= t_from) | (em < t_to)
    elif t_from is not None:
        m &= (base_df['et_min'].to_numpy() >= t_from)
    elif t_to is not None:
        m &= (base_df['et_min'].to_numpy() < t_to)

    for param, col in (
        ('vix_buckets', 'vix_level_b'),
        ('vix1d_buckets', 'vix1d_vix_b'),
        ('vix5d_buckets', 'vix_change_5d_b'),
        ('pdr_buckets', 'prior_day_range_b'),
        ('adr_buckets', 'adr20_b'),
        ('va_mig', 'va4h_migration'),
        ('va_acc', 'va4h_acceptance'),
    ):
        vals = get_list(param)
        if vals:
            m &= base_df[col].isin(vals).to_numpy()

    for pmin, pmax, col in (
        ('vix_min', 'vix_max', 'vix_level'),
        ('vix1d_min', 'vix1d_max', 'vix1d_vix'),
        ('pdr_min', 'pdr_max', 'prior_day_range'),
        ('adr_min', 'adr_max', 'adr20'),
    ):
        lo, hi = get_float(pmin), get_float(pmax)
        if lo is not None:
            m &= (base_df[col].to_numpy(float) >= lo)
        if hi is not None:
            m &= (base_df[col].to_numpy(float) <= hi)

    dial_df = base_df[m].reset_index(drop=True)
    dial_pnl_raw, dial_size_raw = _apply_sizing_and_costs(
        dial_df, band, fee_rt, slip_ticks, hv_slip_ticks, vol_sizing, contracts
    )
    cap_keep = _apply_daily_caps(
        dial_df, dial_pnl_raw,
        get_int('max_trades_day'), get_int('stop_after_losses'), get_float('dll'), get_float('profit_lock')
    )
    dial_df = dial_df[cap_keep].reset_index(drop=True)
    dial_pnl = dial_pnl_raw[cap_keep]
    dial_size = dial_size_raw[cap_keep]

    base_m = _metrics(base_df, base_pnl, band)
    dial_m = _metrics(dial_df, dial_pnl, band)

    # Aligned daily curve (Baseline vs Dialed)
    all_dates = sorted(set(base_df['session_date_str'].unique()) | set(dial_df['session_date_str'].unique()))
    b_day = pd.Series(base_pnl).groupby(base_df['session_date_str'].to_numpy()).sum() if len(base_df) else pd.Series(dtype=float)
    d_day = pd.Series(dial_pnl).groupby(dial_df['session_date_str'].to_numpy()).sum() if len(dial_df) else pd.Series(dtype=float)
    b_cnt = base_df.groupby('session_date_str').size() if len(base_df) else pd.Series(dtype=int)
    d_cnt = dial_df.groupby('session_date_str').size() if len(dial_df) else pd.Series(dtype=int)
    curve = []
    bc, bp, dc, dp = 0.0, 0.0, 0.0, 0.0
    for d in all_dates:
        bv, dv = float(b_day.get(d, 0.0)), float(d_day.get(d, 0.0))
        bc += bv; bp = max(bp, bc)
        dc += dv; dp = max(dp, dc)
        curve.append({
            'date': d,
            'base_day': round(bv, 2), 'base_cum': round(bc, 2), 'base_dd': round(-(bp - bc), 2), 'base_n': int(b_cnt.get(d, 0)),
            'dial_day': round(dv, 2), 'dial_cum': round(dc, 2), 'dial_dd': round(-(dp - dc), 2), 'dial_n': int(d_cnt.get(d, 0)),
        })

    # Delta bootstrap (Dialed - Baseline daily PnL over all universe days)
    delta_boot = {'ci90_lo': None, 'ci90_hi': None, 'p_value': None}
    if len(all_dates) >= 5:
        diffs = np.array([float(d_day.get(d, 0.0) - b_day.get(d, 0.0)) for d in all_dates], float)
        rng = np.random.default_rng(42)
        idx = rng.integers(0, len(diffs), size=(400, len(diffs)))
        bs = diffs[idx].sum(axis=1)
        lo, hi = np.quantile(bs, [0.05, 0.95])
        obs = float(diffs.sum())
        p = float((1 + np.sum(bs <= 0 if obs >= 0 else bs >= 0)) / 401.0) * 2.0
        delta_boot = {'ci90_lo': round(float(lo), 2), 'ci90_hi': round(float(hi), 2), 'p_value': round(min(1.0, p), 4)}

    # Stability splits (First Half / Second Half, Pre / Post 10-12, RTH / Globex)
    def _split_stat(mask_arr):
        sub_df = dial_df[mask_arr]
        sub_y = dial_pnl[mask_arr]
        n = int(len(sub_y))
        if n == 0:
            return {'n': 0, 'net': 0.0, 'avg': None, 'wr': None}
        net = float(sub_y.sum())
        return {'n': n, 'net': round(net, 2), 'avg': round(net / n, 2), 'wr': round(100.0 * float((sub_y > 0).sum()) / n, 1)}

    mid_date = all_dates[len(all_dates) // 2] if all_dates else CONFOUND_DATE
    ds = dial_df['session_date_str'].to_numpy() if len(dial_df) else np.array([])
    splits = {
        'mid_date': mid_date,
        'first_half': _split_stat(ds < mid_date) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
        'second_half': _split_stat(ds >= mid_date) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
        'pre_confound': _split_stat(ds < CONFOUND_DATE) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
        'post_confound': _split_stat(ds >= CONFOUND_DATE) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
        'rth': _split_stat((dial_df['session'] == 'RTH').to_numpy()) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
        'globex': _split_stat((dial_df['session'] == 'GLOBEX').to_numpy()) if len(ds) else {'n': 0, 'net': 0.0, 'avg': None, 'wr': None},
    }

    # Session x Direction matrix
    dial_sd = dial_df.assign(sess_dir=dial_df['session'] + ' ' + dial_df['direction']) if len(dial_df) else dial_df.assign(sess_dir=pd.Series(dtype=str))
    base_sd = base_df.assign(sess_dir=base_df['session'] + ' ' + base_df['direction']) if len(base_df) else base_df.assign(sess_dir=pd.Series(dtype=str))
    dial_hr = dial_df.assign(hour_lbl=dial_df['et_hour'].map(lambda h: f'{h:02d}:00')) if len(dial_df) else dial_df.assign(hour_lbl=pd.Series(dtype=str))
    base_hr = base_df.assign(hour_lbl=base_df['et_hour'].map(lambda h: f'{h:02d}:00')) if len(base_df) else base_df.assign(hour_lbl=pd.Series(dtype=str))

    breakdowns = {
        'by_dow': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'dow', order=DOW_ORDER),
        'by_hour': _breakdown(dial_hr, dial_pnl, base_hr, base_pnl, 'hour_lbl', order=[f'{h:02d}:00' for h in range(24)]),
        'by_vix': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'vix_level_b', order=THIRD_ORDER),
        'by_vix1d': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'vix1d_vix_b', order=THIRD_ORDER),
        'by_pdr': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'prior_day_range_b', order=THIRD_ORDER),
        'by_adr': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'adr20_b', order=THIRD_ORDER),
        'by_va_mig': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'va4h_migration', order=E.CATEGORY_LABELS['va4h_migration']),
        'by_session_dir': _breakdown(dial_sd, dial_pnl, base_sd, base_pnl, 'sess_dir',
                                     order=['RTH LONG', 'RTH SHORT', 'GLOBEX LONG', 'GLOBEX SHORT']),
        'by_week': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'week'),
        'by_month': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'month'),
        'by_setup': _breakdown(dial_df, dial_pnl, base_df, base_pnl, 'setup_type', limit=30),
    }

    # Recent trades drilldown (newest first, up to 250)
    out_col = f'outcome_{band}'
    mfe_col = f'mfe_pts_{band}'
    mae_col = f'mae_pts_{band}'
    trades = []
    if len(dial_df):
        tail_idx = np.arange(len(dial_df) - 1, max(-1, len(dial_df) - 251), -1)
        for i in tail_idx:
            r = dial_df.iloc[i]
            trades.append({
                'id': int(r['id']),
                'date': str(r['session_date_str']),
                'time': str(r['et_time_str']),
                'dow': str(r['dow']),
                'setup': str(r['setup_type']),
                'family': str(r['bet_class']),
                'session': str(r['session']),
                'dir': str(r['direction']),
                'in_b0': bool(r['in_b0']),
                'outcome': str(r[out_col]) if pd.notna(r[out_col]) else '--',
                'net': round(float(dial_pnl[i]), 2),
                'size': round(float(dial_size[i]), 2),
                'mfe': round(float(r[mfe_col]), 2) if pd.notna(r[mfe_col]) else None,
                'mae': round(float(r[mae_col]), 2) if pd.notna(r[mae_col]) else None,
                'vix': round(float(r['vix_level']), 1) if pd.notna(r['vix_level']) else None,
                'vix1d': round(float(r['vix1d_vix']), 2) if pd.notna(r['vix1d_vix']) else None,
                'adr20': round(float(r['adr20']), 0) if pd.notna(r['adr20']) else None,
                'va_mig': str(r['va4h_migration']) if pd.notna(r['va4h_migration']) else '--',
            })

    return S.nan_none({
        'window': {
            'from': all_dates[0] if all_dates else meta['date_min'],
            'to': all_dates[-1] if all_dates else meta['date_max'],
            'days': len(all_dates),
            'forward_start': meta['forward_start'],
        },
        'baseline': base_m,
        'dialed': dial_m,
        'delta': {
            'net': round(dial_m['net'] - base_m['net'], 2),
            'n_diff': dial_m['n'] - base_m['n'],
            'kept_pct': round(100.0 * dial_m['n'] / max(base_m['n'], 1), 1),
            'boot': delta_boot,
        },
        'splits': splits,
        'curve': curve,
        'breakdowns': breakdowns,
        'trades': trades,
        'trades_total': len(dial_df),
        'ms': round((time.time() - t0) * 1000.0, 1),
    })
