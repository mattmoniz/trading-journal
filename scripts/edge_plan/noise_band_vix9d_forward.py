#!/usr/bin/env python3
"""Noise-band VIX9D/VIX calm-day half-size FORWARD paper log (docs/NOISE_BAND_VIX9D_FORWARD_PREREG_20261214.md).

Reuses the frozen functions in noise_band_momentum.py, noise_band_stop.py, and noise_band_forward.py (hr-022)
without modifying them or noiseBandPaper's rule_sha. Adds the causal prior-close CBOE VIX9D/VIX > 252d-median
tilt (1.0x on HIGH days, 0.5x on calm LOW days) on top of the 0.25-ADR20 / 2-stop-out NQ seat rule.

Stages:
  log       nightly, after refresh_prices.sh & ingest_cboe_iv.py: append newly completed frozen sessions from 2026-12-14 -> sessions.parquet
  dry       pre-forward wiring check (< 2026-12-14): prints date, prior IV date, regime, size_mult, and trade count ONLY
  counts    rewrite blind counts atomically into public/forward_shadow_counts.json['noiseBandVix9dPaper']
  read      ONE pre-registered read (>= 60 NQ forward sessions or >= 2027-03-31); logs FORWARD look first; refuses second read
  selftest  synthetic unit tests only
"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))

import noise_band_forward as NF   # noqa: E402
import noise_band_momentum as NB  # noqa: E402
import noise_band_stop as NS      # noqa: E402
import validate as QV             # noqa: E402

FORWARD_FROM = '2026-12-14'
HIST_FROM = '2026-10-15'
STOP_SHARE = 0.25
CALM_TARGET_SHARE = 0.50
MAX_STOPS = 2
USD_PT = 2.0
COST_USD = 2.0
TARGET_SESSIONS = 60
READ_BY = '2027-03-31'
MAX_IV_GAP_DAYS = 5

FAMILY = CLAIM = 'noise_band_vix9d_forward_20261214'
PREREG = 'docs/NOISE_BAND_VIX9D_FORWARD_PREREG_20261214.md'
IV_DIR = os.path.join(ROOT, 'scratch', 'iv')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_vix9d_forward')
SESS_PARQUET = os.path.join(OUT, 'sessions.parquet')
SESS_JSON = os.path.join(OUT, 'sessions.json')
READ_PATH = os.path.join(OUT, 'read.json')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

CODE = (
    'scripts/edge_plan/noise_band_vix9d_forward.py',
    'scripts/edge_plan/noise_band_stop.py',
    'scripts/edge_plan/noise_band_momentum.py',
    'scripts/edge_plan/noise_band_forward.py',
)
COUNT_KEYS = {
    'prereg', 'since', 'sessions', 'high_sessions', 'low_sessions', 'n', 'high_n', 'low_n',
    'waiting_iv', 'target_sessions', 'read_by', 'ready_for_read', 'read_done',
    'last_session', 'bars_through', 'iv_through', 'rule_sha', 'updated',
}
SESS_COLS = [
    'day', 'iv_prior_date', 'vix9d_prev', 'vix_prev', 'vxn_prev', 'ratio_prev', 'med252_prev',
    'regime', 'size_mult', 'n_trades', 'n_long', 'n_short', 'n_hard_stops',
    'adr20', 'imp_move_pts', 'vxn_stop_pts',
    'pts_flat', 'net_usd_flat', 'net_usd_tilted',
    'n_trades_vxn_stop', 'n_hard_stops_vxn', 'net_usd_vxn_stop',
    'n_trades_calm_tp', 'n_targets_calm_tp', 'net_usd_calm_tp',
    'rule_sha',
]


def rule_sha():
    h = hashlib.sha256()
    for rel in CODE:
        with open(os.path.join(ROOT, rel), 'rb') as fh:
            h.update(fh.read())
    return h.hexdigest()[:16]


def load_iv_table(iv_dir=IV_DIR):
    """Pure: read VIX, VIX9D, and VXN daily closes and compute causal trailing 252d median ratio."""
    vix = pd.read_csv(os.path.join(iv_dir, 'iv_daily_VIX.csv'), usecols=['trade_date', 'close']).rename(columns={'close': 'vix'})
    v9 = pd.read_csv(os.path.join(iv_dir, 'iv_daily_VIX9D.csv'), usecols=['trade_date', 'close']).rename(columns={'close': 'vix9d'})
    vxn = pd.read_csv(os.path.join(iv_dir, 'iv_daily_VXN.csv'), usecols=['trade_date', 'close']).rename(columns={'close': 'vxn'})
    vix['iv_date'] = pd.to_datetime(vix['trade_date'])
    v9['iv_date'] = pd.to_datetime(v9['trade_date'])
    vxn['iv_date'] = pd.to_datetime(vxn['trade_date'])
    iv = (
        vix[['iv_date', 'vix']]
        .merge(v9[['iv_date', 'vix9d']], on='iv_date', how='inner')
        .merge(vxn[['iv_date', 'vxn']], on='iv_date', how='inner')
        .dropna(subset=['vix', 'vix9d', 'vxn'])
        .sort_values('iv_date')
        .drop_duplicates('iv_date', keep='last')
        .reset_index(drop=True)
    )
    iv = iv[(iv['vix'] > 0) & (iv['vix9d'] > 0) & (iv['vxn'] > 0)].reset_index(drop=True)
    iv['r9'] = iv['vix9d'] / iv['vix']
    iv['r9_med252'] = iv['r9'].rolling(252, min_periods=60).median().shift(1)
    return iv


def align_causal_iv(days, iv_df, max_gap_days=MAX_IV_GAP_DAYS):
    """Pure: strictly causal alignment (iv_date < day) within max_gap_days."""
    if not len(days):
        return pd.DataFrame(columns=['day', 'iv_prior_date', 'vix9d_prev', 'vix_prev', 'vxn_prev', 'ratio_prev', 'med252_prev', 'iv_ok', 'regime', 'size_mult'])
    sd = pd.DataFrame({'day': pd.to_datetime(sorted(pd.to_datetime(days)))})
    iv_sorted = iv_df.sort_values('iv_date').reset_index(drop=True)
    m = pd.merge_asof(sd.sort_values('day'), iv_sorted, left_on='day', right_on='iv_date', allow_exact_matches=False)
    gap_days = (m['day'] - m['iv_date']).dt.days
    vxn_ok = m['vxn'].notna() & (m['vxn'] > 0) if 'vxn' in m.columns else pd.Series(False, index=m.index)
    iv_ok = m['iv_date'].notna() & m['r9_med252'].notna() & vxn_ok & (gap_days >= 1) & (gap_days <= max_gap_days)
    is_high = m['r9'] > m['r9_med252']
    return pd.DataFrame({
        'day': m['day'],
        'iv_prior_date': m['iv_date'],
        'vix9d_prev': m['vix9d'],
        'vix_prev': m['vix'],
        'vxn_prev': m['vxn'] if 'vxn' in m.columns else np.nan,
        'ratio_prev': m['r9'],
        'med252_prev': m['r9_med252'],
        'iv_ok': iv_ok.to_numpy(dtype=bool),
        'regime': np.where(iv_ok, np.where(is_high, 'HIGH', 'LOW'), None),
        'size_mult': np.where(iv_ok, np.where(is_high, 1.0, 0.5), np.nan),
    })


def walk_stop_target(g, F, d, stop_pts, max_stops=MAX_STOPS, target_pts=np.inf):
    """Exact mirror of NS.walk_stop with an optional profit target (conservative: stop wins same-bar ties)."""
    O, H, Lo = g['open'][d], g['high'][d], g['low'][d]
    pos, em, epx, out, last, ns = 0, -1, np.nan, [], 0, 0
    for i, k in enumerate(NS.KS):
        if pos != 0:
            a = max(em, last)
            js, jt = None, None
            slvl = epx - pos * stop_pts
            tlvl = epx + pos * target_pts
            if np.isfinite(stop_pts):
                with np.errstate(invalid='ignore'):
                    hit_s = (Lo[a:k] <= slvl) if pos > 0 else (H[a:k] >= slvl)
                if hit_s.any():
                    js = a + int(np.argmax(hit_s))
            if np.isfinite(target_pts):
                with np.errstate(invalid='ignore'):
                    hit_t = (H[a:k] >= tlvl) if pos > 0 else (Lo[a:k] <= tlvl)
                if hit_t.any():
                    jt = a + int(np.argmax(hit_t))
            if js is not None and (jt is None or js <= jt):
                gap = js > em and np.isfinite(O[js]) and pos * (O[js] - slvl) < 0
                out.append((pos, em, epx, js, O[js] if gap else slvl, 'hard_stop'))
                pos = 0
                ns += 1
            elif jt is not None:
                gap = jt > em and np.isfinite(O[jt]) and pos * (O[jt] - tlvl) > 0
                out.append((pos, em, epx, jt, O[jt] if gap else tlvl, 'target'))
                pos = 0
        if i == len(NB.CHECKS):
            break
        p, ub, lb, vw, x = F['price'][d, i], F['UB'][d, i], F['LB'][d, i], F['vwap'][d, i], F['ex'][d, i]
        want = pos
        if pos == 0:
            want = 0 if (max_stops is not None and ns >= max_stops) else 1 if p > ub else -1 if p < lb else 0
        elif pos == 1:
            want = -1 if p < lb else 0 if p < max(ub, vw) else 1
        else:
            want = 1 if p > ub else 0 if p > min(lb, vw) else -1
        if want != pos:
            if pos != 0:
                out.append((pos, em, epx, k, x, 'reverse' if want != 0 else 'stop'))
            if want != 0:
                em, epx = k, x
            pos = want
        last = k
    if pos != 0:
        out.append((pos, em, epx, NB.NB, F['final'][d], 'close'))
    return out


def _prior_rth_close(g, d):
    """Strictly causal prior session close (last finite RTH close bar of session d-1)."""
    for prev in range(d - 1, -1, -1):
        c = g['close'][prev]
        valid = c[np.isfinite(c)]
        if len(valid):
            return float(valid[-1])
    o = g['open'][d]
    valid = o[np.isfinite(o)]
    return float(valid[0]) if len(valid) else np.nan


def build_session_rows(g, iv_df, first_day, last_day=None):
    """Pure: compute session-level flat, tilted, vxn_stop, and calm_tp rows on tested NQ sessions."""
    F = NB.features(g)
    adr = NB.adr20(g, F)
    valid = F['ok'] & np.isfinite(adr)
    all_days = g['days']
    m = (all_days >= pd.Timestamp(first_day)) & valid
    if last_day is not None:
        m &= all_days <= pd.Timestamp(last_day)
    idx = np.flatnonzero(m)
    days = all_days[idx]
    if not len(days):
        return pd.DataFrame(columns=SESS_COLS[:-1]), []

    T = NS.trades(g, F, idx, STOP_SHARE, adr, MAX_STOPS)
    day_to_idx = dict(zip(all_days[idx], idx))
    adr_map = dict(zip(all_days[idx], adr[idx]))
    iv_aligned = align_causal_iv(days, iv_df)

    rows = []
    waiting_days = []
    for rec in iv_aligned.itertuples(index=False):
        d = rec.day
        if not rec.iv_ok:
            waiting_days.append(str(d.date()))
            continue
        di = int(day_to_idx[d])
        adr_d = float(adr_map[d])
        td = T[T['day'] == d] if len(T) else pd.DataFrame(columns=['day', 'side', 'why', 'pts'])
        n_trades = int(len(td))
        n_long = int((td['side'] > 0).sum()) if n_trades else 0
        n_short = int((td['side'] < 0).sum()) if n_trades else 0
        n_hard_stops = int((td['why'] == 'hard_stop').sum()) if n_trades else 0
        pts_flat = float(td['pts'].sum()) if n_trades else 0.0
        net_flat = pts_flat * USD_PT - n_trades * COST_USD
        mult = float(rec.size_mult)

        # Shadow companion 1: forward-looking VXN 1-day implied-move stop (0.25 * imp_move_pts, no target)
        prior_c = _prior_rth_close(g, di)
        vxn_prev = float(rec.vxn_prev)
        imp_move_pts = float(prior_c * (vxn_prev / 100.0) / np.sqrt(252.0))
        vxn_stop_pts = float(STOP_SHARE * imp_move_pts)
        vxn_legs = walk_stop_target(g, F, di, vxn_stop_pts, MAX_STOPS, np.inf)
        n_tr_vxn = len(vxn_legs)
        n_hs_vxn = sum(1 for leg in vxn_legs if leg[5] == 'hard_stop')
        pts_vxn = sum(float(leg[0] * (leg[4] - leg[2])) for leg in vxn_legs)
        net_vxn = pts_vxn * USD_PT - n_tr_vxn * COST_USD

        # Shadow companion 2: calm-day 0.50 x ADR20 target / stress-day ride (same 0.25 x ADR20 stop)
        tp_pts = float(CALM_TARGET_SHARE * adr_d) if str(rec.regime) == 'LOW' else np.inf
        tp_legs = walk_stop_target(g, F, di, STOP_SHARE * adr_d, MAX_STOPS, tp_pts)
        n_tr_tp = len(tp_legs)
        n_tgt_tp = sum(1 for leg in tp_legs if leg[5] == 'target')
        pts_tp = sum(float(leg[0] * (leg[4] - leg[2])) for leg in tp_legs)
        net_tp = pts_tp * USD_PT - n_tr_tp * COST_USD

        rows.append({
            'day': d,
            'iv_prior_date': rec.iv_prior_date,
            'vix9d_prev': float(rec.vix9d_prev),
            'vix_prev': float(rec.vix_prev),
            'vxn_prev': vxn_prev,
            'ratio_prev': float(rec.ratio_prev),
            'med252_prev': float(rec.med252_prev),
            'regime': str(rec.regime),
            'size_mult': mult,
            'n_trades': n_trades,
            'n_long': n_long,
            'n_short': n_short,
            'n_hard_stops': n_hard_stops,
            'adr20': adr_d,
            'imp_move_pts': imp_move_pts,
            'vxn_stop_pts': vxn_stop_pts,
            'pts_flat': pts_flat,
            'net_usd_flat': float(net_flat),
            'net_usd_tilted': float(net_flat * mult),
            'n_trades_vxn_stop': int(n_tr_vxn),
            'n_hard_stops_vxn': int(n_hs_vxn),
            'net_usd_vxn_stop': float(net_vxn),
            'n_trades_calm_tp': int(n_tr_tp),
            'n_targets_calm_tp': int(n_tgt_tp),
            'net_usd_calm_tp': float(net_tp),
        })
    ready_df = pd.DataFrame(rows, columns=SESS_COLS[:-1]) if rows else pd.DataFrame(columns=SESS_COLS[:-1])
    return ready_df, waiting_days


def append_frozen(log_df, sess_list, ready_df, sha):
    """Pure: freeze each newly completed session at first insert; existing frozen dates never rewrite."""
    have = set(sess_list or [])
    if len(ready_df):
        day_strs = ready_df['day'].apply(lambda d: str(pd.Timestamp(d).date()))
        mask_new = ~day_strs.isin(have)
        add = ready_df[mask_new].copy()
    else:
        add = pd.DataFrame(columns=SESS_COLS[:-1])
    if len(add):
        add['rule_sha'] = sha
        add = add[SESS_COLS]
        new_days = sorted({str(pd.Timestamp(d).date()) for d in add['day']})
        out_df = pd.concat([log_df, add], ignore_index=True) if len(log_df) else add.reset_index(drop=True)
        out_sess = sorted(have | set(new_days))
        n_new = len(new_days)
    else:
        out_df = log_df
        out_sess = sorted(have)
        n_new = 0
    return out_df, out_sess, n_new


def read_store():
    log_df = pd.read_parquet(SESS_PARQUET) if os.path.exists(SESS_PARQUET) else pd.DataFrame(columns=SESS_COLS)
    try:
        with open(SESS_JSON, 'r', encoding='utf-8') as fh:
            sess_meta = json.load(fh)
    except (OSError, ValueError):
        sess_meta = {}
    return log_df, sess_meta


def counts_block(log_df, sess_meta, bars_through=None, iv_through=None):
    """Counts only (blind): no points, dollars, or exit outcomes."""
    sess_list = sess_meta.get('sessions', [])
    waiting_iv = sess_meta.get('waiting_iv', [])
    done = os.path.exists(READ_PATH)
    n_sess = int(len(log_df))
    high_df = log_df[log_df['regime'] == 'HIGH'] if n_sess else log_df
    low_df = log_df[log_df['regime'] == 'LOW'] if n_sess else log_df
    due = (n_sess >= TARGET_SESSIONS or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(
        prereg=PREREG,
        since=FORWARD_FROM,
        sessions=n_sess,
        high_sessions=int(len(high_df)),
        low_sessions=int(len(low_df)),
        n=int(log_df['n_trades'].sum()) if n_sess else 0,
        high_n=int(high_df['n_trades'].sum()) if len(high_df) else 0,
        low_n=int(low_df['n_trades'].sum()) if len(low_df) else 0,
        waiting_iv=int(len(waiting_iv)),
        target_sessions=TARGET_SESSIONS,
        read_by=READ_BY,
        ready_for_read=bool(due),
        read_done=bool(done),
        last_session=(sess_list or [None])[-1],
        bars_through=bars_through if bars_through is not None else sess_meta.get('bars_through'),
        iv_through=iv_through if iv_through is not None else sess_meta.get('iv_through'),
        rule_sha=rule_sha(),
        updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
    )


def write_counts(block, path=COUNTS_PATH):
    """Atomically merge ONLY noiseBandVix9dPaper into public/forward_shadow_counts.json (cv-130)."""
    assert set(block) <= COUNT_KEYS, 'refused: non-count field in blind counts block'
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            cur = json.load(fh)
    except (OSError, ValueError):
        cur = {}
    cur['noiseBandVix9dPaper'] = block
    tmp = f'{path}.nbv9.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(cur, fh, indent=1)
    os.replace(tmp, path)


def atomic_write_store(log_df, sess_meta):
    os.makedirs(OUT, exist_ok=True)
    tmp_pq = f'{SESS_PARQUET}.{os.getpid()}.tmp'
    log_df.to_parquet(tmp_pq, index=False)
    os.replace(tmp_pq, SESS_PARQUET)
    tmp_js = f'{SESS_JSON}.{os.getpid()}.tmp'
    with open(tmp_js, 'w', encoding='utf-8') as fh:
        json.dump(sess_meta, fh, indent=1)
    os.replace(tmp_js, SESS_JSON)


def log_stage():
    os.makedirs(OUT, exist_ok=True)
    log_df, sess_meta = read_store()
    iv_df = load_iv_table()
    iv_through = str(iv_df['iv_date'].max().date()) if len(iv_df) else None
    g, last = NF.load_window('NQ', HIST_FROM, pd.Timestamp(datetime.date.today()))
    bars_through = str(last.date())
    ready_df, waiting_days = build_session_rows(g, iv_df, FORWARD_FROM)
    log_df, new_sess, n_new = append_frozen(log_df, sess_meta.get('sessions', []), ready_df, rule_sha())
    # Exclude any date already frozen from waiting_iv
    still_waiting = sorted(set(waiting_days) - set(new_sess))
    new_meta = dict(sessions=new_sess, waiting_iv=still_waiting, bars_through=bars_through, iv_through=iv_through)
    atomic_write_store(log_df, new_meta)
    blk = counts_block(log_df, new_meta, bars_through=bars_through, iv_through=iv_through)
    write_counts(blk)
    print(f'NQ VIX9D/VIX log: bars through {bars_through}, IV through {iv_through}; +{n_new} new frozen session(s), waiting_iv={len(still_waiting)}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage(last_n=6):
    """Pre-forward wiring check (< 2026-12-14): prints date, prior IV date, regime, size_mult, stop widths, and trade counts ONLY."""
    iv_df = load_iv_table()
    pre_end = pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)
    g, last = NF.load_window('NQ', HIST_FROM, pre_end)
    ready_df, waiting_days = build_session_rows(g, iv_df, HIST_FROM, pre_end)
    print(f'DRY pre-forward NQ: bars through {last.date()}, IV through {iv_df["iv_date"].max().date()}, ready sessions={len(ready_df)}, waiting_iv={len(waiting_days)}')
    for row in ready_df.tail(last_n).itertuples(index=False):
        print(
            f'  {row.day.date()}: iv_prior={row.iv_prior_date.date()} regime={row.regime:4s} '
            f'size={row.size_mult:.1f}x adr_stop={STOP_SHARE * row.adr20:.1f}pt vxn_stop={row.vxn_stop_pts:.1f}pt '
            f'trades(base/vxn/tp)={int(row.n_trades)}/{int(row.n_trades_vxn_stop)}/{int(row.n_trades_calm_tp)} '
            f'targets={int(row.n_targets_calm_tp)}'
        )


def read_stats(log_df):
    """Pure: compute tilted vs flat primary summary + descriptive quiet-day companions (vxn_stop, calm_tp)."""
    df = log_df.sort_values('day').iloc[:TARGET_SESSIONS].copy()
    n = int(len(df))
    if not n:
        return dict(sessions=0, verdict='NO_DATA')

    flat = df['net_usd_flat'].to_numpy(float)
    tilted = df['net_usd_tilted'].to_numpy(float)
    diff = tilted - flat

    def _summary(arr):
        m = float(np.mean(arr))
        sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        sh = float(m / sd * np.sqrt(252.0)) if sd > 0 else 0.0
        return dict(mean_usd=m, sd_usd=sd, sharpe_annual=sh, total_usd=float(np.sum(arr)))

    def _paired(arr):
        d = arr - flat
        hac = QV.hac_mean_test(d) if len(d) >= 5 and np.std(d) > 0 else {'t': 0.0, 'p_one': 0.5}
        return dict(mean_usd=float(np.mean(d)), hac_t=float(hac['t']), p_one=float(hac['p_one']))

    hi = df[df['regime'] == 'HIGH']['net_usd_flat'].to_numpy(float)
    lo = df[df['regime'] == 'LOW']['net_usd_flat'].to_numpy(float)
    hi_mean = float(np.mean(hi)) if len(hi) else None
    lo_mean = float(np.mean(lo)) if len(lo) else None
    spread = float(hi_mean - lo_mean) if (hi_mean is not None and lo_mean is not None) else None

    out = dict(
        sessions=n,
        n_trades=int(df['n_trades'].sum()),
        high_sessions=int(len(hi)),
        low_sessions=int(len(lo)),
        flat=_summary(flat),
        tilted=_summary(tilted),
        paired_diff=_paired(tilted),
        high_mean_flat_usd=hi_mean,
        low_mean_flat_usd=lo_mean,
        high_minus_low_usd=spread,
    )
    if 'net_usd_vxn_stop' in df.columns and df['net_usd_vxn_stop'].notna().all():
        vxn_arr = df['net_usd_vxn_stop'].to_numpy(float)
        out['vxn_stop_descriptive'] = dict(summary=_summary(vxn_arr), vs_flat=_paired(vxn_arr))
    if 'net_usd_calm_tp' in df.columns and df['net_usd_calm_tp'].notna().all():
        tp_arr = df['net_usd_calm_tp'].to_numpy(float)
        out['calm_tp_descriptive'] = dict(summary=_summary(tp_arr), vs_flat=_paired(tp_arr))
    return out


def read_stage():
    if os.path.exists(READ_PATH):
        sys.exit(f'refused: the one pre-registered read is already done ({READ_PATH})')
    log_df, sess_meta = read_store()
    blk = counts_block(log_df, sess_meta)
    if not blk['ready_for_read']:
        sys.exit(f"refused: {blk['sessions']} NQ sessions logged so far; read requires {TARGET_SESSIONS} sessions or {READ_BY}")
    lk = dict(
        family=FAMILY,
        dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars + causal prior CBOE VIX9D/VIX, first {TARGET_SESSIONS} sessions (or by {READ_BY})',
        kind='FORWARD',
        tests=1,
        script=CODE[0],
        prereg=PREREG,
        claimSlug=CLAIM,
        ref=f'{FAMILY}_read',
        label='Noise-band VIX9D/VIX calm-day half-size forward read: tilted (1.0x HIGH / 0.5x LOW) vs flat 1.0x',
        notes={'rule_sha': rule_sha(), 'sessions_at_read': blk['sessions'], 'n_trades_at_read': blk['n']},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    res = read_stats(log_df)
    res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), sessions_logged=int(len(log_df)))
    tmp_r = f'{READ_PATH}.{os.getpid()}.tmp'
    with open(tmp_r, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=1)
    os.replace(tmp_r, READ_PATH)
    print(json.dumps(res, indent=1))
    write_counts(counts_block(log_df, sess_meta))


def counts_stage():
    log_df, sess_meta = read_store()
    b = counts_block(log_df, sess_meta)
    write_counts(b)
    print(json.dumps(b, indent=1))


def selftest():
    ok = []

    def chk(nm, cond):
        ok.append(bool(cond))
        print(('ok   ' if cond else 'FAIL ') + nm)

    # Synthetic IV table (100 days): first 70 days around ratio 0.90, last 30 include sharp moves
    iv_dates = pd.bdate_range('2026-01-02', periods=100)
    ratios = np.concatenate([np.full(70, 0.90), np.linspace(0.85, 1.05, 30)])
    iv_df = pd.DataFrame({
        'iv_date': iv_dates,
        'vix': np.full(100, 20.0),
        'vix9d': 20.0 * ratios,
        'vxn': np.full(100, 25.0),
        'r9': ratios,
    })
    iv_df['r9_med252'] = iv_df['r9'].rolling(252, min_periods=60).median().shift(1)

    # 1. Strict prior-date merge_asof (iv_date < day; never same day) + shift(1) on 252d median
    d_exact = iv_dates[-1]
    d_next = d_exact + pd.Timedelta(days=1)
    al = align_causal_iv([d_exact, d_next], iv_df)
    chk('strict prior date merge_asof never matches same-day close', pd.Timestamp(al.iloc[0]['iv_prior_date']) < d_exact)
    chk('shift(1) on r9_med252 excludes current iv_date observation', pd.notna(al.iloc[1]['med252_prev']) and abs(float(al.iloc[1]['med252_prev']) - float(iv_df.loc[98, 'r9_med252'])) < 1e-12)
    chk('last date with high r9 classifies HIGH 1.0x', al.iloc[1]['regime'] == 'HIGH' and float(al.iloc[1]['size_mult']) == 1.0)

    # 2. Calm ratio <= med252 classifies LOW 0.5x
    iv_low = iv_df.copy()
    iv_low.loc[iv_low.index[-1], 'r9'] = 0.70
    al_low = align_causal_iv([d_next], iv_low)
    chk('calm ratio <= med252 classifies LOW 0.5x', al_low.iloc[0]['regime'] == 'LOW' and float(al_low.iloc[0]['size_mult']) == 0.5)

    # 3. Stale IV (> MAX_IV_GAP_DAYS) fails soft into waiting_iv (not iv_ok)
    d_stale = d_exact + pd.Timedelta(days=MAX_IV_GAP_DAYS + 2)
    al_stale = align_causal_iv([d_stale], iv_df)
    chk('stale IV (>5 calendar days) marks iv_ok=False for waiting_iv', bool(al_stale.iloc[0]['iv_ok']) is False and pd.isna(al_stale.iloc[0]['size_mult']))

    # 4. Freeze-at-first-insert immutability
    row_a = pd.DataFrame([{
        'day': pd.Timestamp('2026-12-14'), 'iv_prior_date': pd.Timestamp('2026-12-11'),
        'vix9d_prev': 21.0, 'vix_prev': 20.0, 'vxn_prev': 25.0, 'ratio_prev': 1.05, 'med252_prev': 0.90,
        'regime': 'HIGH', 'size_mult': 1.0, 'n_trades': 2, 'n_long': 1, 'n_short': 1, 'n_hard_stops': 0,
        'adr20': 600.0, 'imp_move_pts': 350.0, 'vxn_stop_pts': 87.5,
        'pts_flat': 50.0, 'net_usd_flat': 96.0, 'net_usd_tilted': 96.0,
        'n_trades_vxn_stop': 2, 'n_hard_stops_vxn': 0, 'net_usd_vxn_stop': 102.0,
        'n_trades_calm_tp': 2, 'n_targets_calm_tp': 0, 'net_usd_calm_tp': 96.0,
    }])
    empty_log = pd.DataFrame(columns=SESS_COLS)
    l1, s1, n1 = append_frozen(empty_log, [], row_a, 'sha1')
    l2, s2, n2 = append_frozen(l1, s1, row_a.assign(net_usd_flat=-999.0, net_usd_tilted=-999.0), 'sha2')
    chk('freeze-at-first-insert keeps original row untouched', n1 == 1 and n2 == 0 and s2 == ['2026-12-14'] and float(l2.iloc[0]['net_usd_flat']) == 96.0)

    # 5. Blind counts assertion rejects outcome fields
    blk = counts_block(l1, {'sessions': s1, 'waiting_iv': ['2026-12-15']}, bars_through='2026-12-15', iv_through='2026-12-11')
    chk('blind counts keys match whitelist cleanly', set(blk) <= COUNT_KEYS and blk['sessions'] == 1 and blk['high_sessions'] == 1 and blk['waiting_iv'] == 1)
    try:
        write_counts({'net_usd_tilted': 10.0}, path=os.devnull)
        chk('outcome field in blind counts rejected', False)
    except AssertionError:
        chk('outcome field in blind counts rejected', True)

    # 6. read_stats 1.0x HIGH / 0.5x LOW + vxn_stop & calm_tp descriptive math
    df_stat = pd.DataFrame([
        {
            'day': pd.Timestamp('2026-12-14'), 'regime': 'HIGH', 'size_mult': 1.0, 'n_trades': 1,
            'net_usd_flat': 100.0, 'net_usd_tilted': 100.0, 'net_usd_vxn_stop': 120.0, 'net_usd_calm_tp': 100.0,
        },
        {
            'day': pd.Timestamp('2026-12-15'), 'regime': 'LOW', 'size_mult': 0.5, 'n_trades': 1,
            'net_usd_flat': -80.0, 'net_usd_tilted': -40.0, 'net_usd_vxn_stop': -60.0, 'net_usd_calm_tp': 40.0,
        },
    ])
    rs = read_stats(df_stat)
    chk('read_stats 1.0x HIGH / 0.5x LOW mean and spread exact', abs(rs['flat']['mean_usd'] - 10.0) < 1e-9 and abs(rs['tilted']['mean_usd'] - 30.0) < 1e-9 and abs(rs['high_minus_low_usd'] - 180.0) < 1e-9)
    chk(
        'read_stats descriptive vxn_stop and calm_tp means exact',
        abs(rs['vxn_stop_descriptive']['summary']['mean_usd'] - 30.0) < 1e-9
        and abs(rs['calm_tp_descriptive']['summary']['mean_usd'] - 70.0) < 1e-9,
    )

    # 6b. walk_stop_target exact parity with NS.walk_stop (target=inf) and target hit on finite target
    nbars = NB.NB
    O = np.full((2, nbars), 20000.0)
    H = np.full((2, nbars), 20010.0)
    Lo = np.full((2, nbars), 19990.0)
    C = np.full((2, nbars), 20000.0)
    # Bar 35 (after 10:00 check k=30): rallies +120 pts to 20120, then falls back to 20000
    H[1, 35] = 20120.0
    C[1, 35] = 20090.0
    g_syn = {'open': O, 'high': H, 'low': Lo, 'close': C}
    nchk = len(NB.CHECKS)
    F_syn = {
        'price': np.full((2, nchk), 20000.0),
        'UB': np.full((2, nchk), 20050.0),
        'LB': np.full((2, nchk), 19950.0),
        'vwap': np.full((2, nchk), 20000.0),
        'ex': np.full((2, nchk), 20000.0),
        'final': np.array([20000.0, 20000.0]),
    }
    F_syn['price'][1, 0] = 20060.0  # trigger LONG at 10:00 (k=30)
    F_syn['ex'][1, 0] = 20000.0
    legs_ns = NS.walk_stop(g_syn, F_syn, 1, 50.0, MAX_STOPS)
    legs_inf = walk_stop_target(g_syn, F_syn, 1, 50.0, MAX_STOPS, np.inf)
    legs_tp = walk_stop_target(g_syn, F_syn, 1, 50.0, MAX_STOPS, 100.0)
    chk('walk_stop_target(target=inf) matches NS.walk_stop exactly', legs_ns == legs_inf)
    chk('walk_stop_target hits finite profit target cleanly', len(legs_tp) == 1 and legs_tp[0][5] == 'target' and abs(legs_tp[0][4] - 20100.0) < 1e-9)

    # 7. Window before 2026-10-01 refused via NF.load_window
    try:
        NF.load_window('NQ', '2026-06-01', '2026-12-01')
        chk('window before 2026-10-01 refused', False)
    except AssertionError:
        chk('window before 2026-10-01 refused', True)

    print(f'{sum(ok)} of {len(ok)} pass')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'log': log_stage, 'dry': dry_stage, 'counts': counts_stage, 'read': read_stage, 'selftest': selftest}.get(
        cmd, lambda: sys.exit(__doc__)
    )()
