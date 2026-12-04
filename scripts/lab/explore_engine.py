"""Research Lab Factor Explorer engine (design v2 sections 3d / 5; P4, 2026-12-04). Market domain first (setups_recent follows).

Question it answers (market_explore): "when FACTOR is in bucket B at the decision time, does going long / short for the session pay, beyond
random timing?"  (setups_recent): "taking only the fires of a family whose FACTOR is in bucket B: does that beat a random subset of the
same size?" (fires on the LIVE band, real + cluster-primary, blind excluded; halves = before / after the 2026-10-12 confound, hr-061).
  * Decisions: one RTH decision per trade date at 10:00 ET (exit 16:00 ET) and one Globex decision at 18:00 ET (exit 09:00 ET next
    morning; same Lucid trading day, flat before 16:59). Both sessions are ALWAYS evaluated side by side (hr-002).
  * Move = sum of the store's hourly `pts` (same-contract moves, roll-safe; panel.py) over the holding hours; Globex adds its first bar's
    own open-to-close. Units: R = points / ADR20 (mean prior-20-day high-low, past-only) so 2016 and 2025 weigh alike; also $ per micro.
  * Costs (hr-005): Lucid fee per side x 2 (scripts/quant/contract_specs.json prop_lucid) + one tick slippage per side, charged per trade.
  * Factors: only scripts/lab/factors.json, through factor_guard (fail-closed blind masks). Each value uses rows known at the decision
    (cv-118): VIX-family closes at 16:30 ET of their date, COT at its avail_date, va_4h at known_at_utc, daily bars from prior days.
  * Buckets: numeric factors -> past-only percentile among the previous 250 decisions of the same session (min 60; hr-003) -> thirds.
  * Window: EXPLORE rows of the Lab store only (vault and sealed never read; the store has no sealed rows at all).
Statistics and the verdict live in explore_stats.py. Reads outcome-bearing prices, so every run is logged as a Lab trial FIRST (hr-023)."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
sys.path.insert(0, HERE)
import factor_guard as FG  # noqa: E402

STORE = os.path.join(ROOT, 'scratch', 'lab', 'store')
TZ = 'America/New_York'
ROLL_N, MIN_HIST, ADR_N = 250, 60, 20
LEAN_MAX_AGE_H = 8.0        # a lean block older than this at the decision (weekend, data gap) = no reading
MARKET_ROOTS = ('NQ', 'ES')
SESSIONS = {
    'RTH': {'label': 'RTH 10:00-16:00 ET', 'decide_hour': 10, 'hold_hours': list(range(10, 16)), 'min_hours': 6},
    'GLOBEX': {'label': 'Globex 18:00-09:00 ET', 'decide_hour': 18, 'hold_hours': list(range(18, 24)) + list(range(0, 9)), 'min_hours': 14},
}
COT_SERIES = {'NQ': 'NQ_CONSOL', 'ES': 'ES_CONSOL'}
THIRDS = ['Low third', 'Middle third', 'High third']
CATEGORY_LABELS = {'va4h_migration': ['HIGHER', 'LOWER', 'INSIDE', 'OUTSIDE', 'OVERLAP_UP', 'OVERLAP_DOWN', 'UNCHANGED'],
                   'va4h_acceptance': ['ABOVE', 'BELOW', 'INSIDE'], 'day_of_week': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
                   'swing10_tag': ['Tight wall, opening hour', 'Wide wall, opening hour', 'Outside the opening hour']}


class Unavailable(Exception):
    pass


def tbl(name):
    return pd.read_parquet(os.path.join(STORE, f'{name}.parquet'))


def costs(root):
    spec = json.load(open(os.path.join(ROOT, 'scripts', 'quant', 'contract_specs.json')))['roots'][root]
    micro, lucid = spec['micro'], spec['prop_lucid']
    fee_rt = 2 * float(lucid['fee_per_side_usd'])
    slip_pts = 2 * float(micro['tick'])
    upp = float(micro['usd_per_point'])
    return {'symbol': lucid['symbol'], 'usd_per_point': upp, 'fee_rt_usd': fee_rt, 'slip_pts': slip_pts,
            'cost_pts': fee_rt / upp + slip_pts, 'cost_usd': fee_rt + slip_pts * upp,
            'basis': f"Lucid {lucid['symbol']} fee ${fee_rt:.2f} round trip + 1 tick slippage per side"}


def decisions(root, win='EXPLORE'):
    """-> one row per (trade_date, session): decision_utc, pts (move over the hold), adr (ADR20, prior days), win."""
    if root not in MARKET_ROOTS:
        raise Unavailable('the Factor Explorer covers NQ and ES (the markets with Lucid micros and a value-area build)')
    h = tbl('bars_1h')
    h = h[(h.root == root) & (h.win == win)].sort_values('hour_utc').copy()
    h['et'] = h.hour_utc.dt.tz_convert(TZ)
    h['hr'] = h.et.dt.hour
    d = tbl('bars_1d')
    d = d[(d.root == root)].sort_values('trade_date')
    rng = (d.high - d.low).astype(float)
    adr = rng.shift(1).rolling(ADR_N, min_periods=ADR_N).mean()        # prior 20 completed sessions only
    adr = pd.Series(adr.values, index=pd.to_datetime(d.trade_date.values))
    out = []
    for s, spec in SESSIONS.items():
        x = h[h.hr.isin(spec['hold_hours'])]
        for td, g in x.groupby('trade_date', sort=True):
            if len(g) < spec['min_hours'] or g.pts.isna().any():
                continue
            if s == 'RTH':
                pts = float(g.pts.sum())                                # 10:00 bar .. 15:00 bar: close(09:00 bar) -> close(15:00 bar)
                dec = g.et.iloc[0].normalize() + pd.Timedelta(hours=10)
            else:
                first = g.iloc[0]
                if first.hr != 18:
                    continue
                pts = float(first.close - first.open) + float(g.pts.iloc[1:].sum())
                dec = first.et
            out.append({'trade_date': pd.Timestamp(td), 'session': s, 'decision_utc': dec.tz_convert('UTC'), 'pts': pts,
                        'adr': float(adr.get(pd.Timestamp(td), np.nan))})
    df = pd.DataFrame(out).dropna(subset=['adr']).sort_values(['session', 'decision_utc']).reset_index(drop=True)
    df['r'] = df.pts / df.adr
    df['year'] = df.trade_date.dt.year
    return df


FAMILIES = ('ALL', 'VALUE_FADE', 'GLOBEX_LEVEL', 'CONTINUATION_LEGACY', 'FAILED_SWEEP_REVERSAL', 'UNCLASSIFIED')


def fire_decisions(family='ALL', win='RECENT'):
    """setups_recent domain: one row per real fire (ACTIVE / SHADOW, cluster primary, hr-006 / 007) that FILLED on the LIVE band (cv-121),
    blind fires excluded (their outcomes are NULL in the store anyway). y = dollars_LIVE per MNQ, already net of Sim1's $2 round trip."""
    if family not in FAMILIES:
        raise Unavailable(f'unknown setup family {family}')
    f = tbl('fires')
    f = f[(f.win == win) & f.is_cluster_primary.astype(bool) & ~f.blind.astype(bool) & f.filled_LIVE.fillna(False).astype(bool)
          & f.dollars_LIVE.notna()]
    if family != 'ALL':
        f = f[f.bet_class == family]
    t = pd.to_datetime(f.fired_at, format='ISO8601').dt.tz_localize(TZ, ambiguous='NaT', nonexistent='shift_forward')   # naive ET
    dec = pd.DataFrame({'id': f.id.to_numpy(), 'trade_date': pd.to_datetime(f.session_date).to_numpy(), 'session': f.session.to_numpy(),
                        'decision_utc': t.dt.tz_convert('UTC').to_numpy(), 'y': f.dollars_LIVE.astype(float).to_numpy(),
                        'setup_type': f.setup_type.to_numpy(), 'after_confound': f.after_confound.astype(bool).to_numpy()})
    dec = dec.dropna(subset=['decision_utc']).sort_values(['session', 'decision_utc', 'id']).reset_index(drop=True)
    dec['decision_utc'] = pd.to_datetime(dec.decision_utc, utc=True)
    dec['period'] = dec.trade_date.dt.strftime('%Y-%m')
    dec['adr'] = np.nan
    return dec


def _asof(dec, src, t_col, v_col):
    """Attach src[v_col] known at each decision (src[t_col] <= decision_utc), per session order kept."""
    a = dec[['decision_utc']].reset_index().sort_values('decision_utc')
    b = src[[t_col, v_col]].dropna().sort_values(t_col).rename(columns={t_col: 'decision_utc'})
    m = pd.merge_asof(a, b, on='decision_utc', direction='backward', allow_exact_matches=True)
    return m.set_index('index')[v_col].reindex(dec.index)


def _iv(sym):
    iv = tbl('iv_daily')
    iv = iv[iv.symbol == sym].sort_values('trade_date').copy()
    iv['t'] = (pd.to_datetime(iv.trade_date).dt.tz_localize(TZ) + pd.Timedelta(hours=16, minutes=30)).dt.tz_convert('UTC')
    return iv


def factor_values(fid, root, dec):
    """-> (Series aligned to dec, kind 'numeric' | 'category'). Unavailable if the factor cannot be built for this root / domain."""
    if fid in ('vix_level', 'vix_change_5d'):
        iv = _iv('VIX')
        if fid == 'vix_change_5d':
            iv['close'] = iv.close - iv.close.shift(5)
        return _asof(dec, iv, 't', 'close').astype(float), 'numeric'
    if fid == 'vix1d_vix':
        a, b = _iv('VIX1D'), _iv('VIX')
        m = a[['trade_date', 't', 'close']].merge(b[['trade_date', 'close']], on='trade_date', suffixes=('', '_vix'))
        m['ratio'] = m.close / m.close_vix
        return _asof(dec, m, 't', 'ratio').astype(float), 'numeric'
    if fid == 'cot_lev_net':
        c = tbl('cot')
        c = c[c.series == COT_SERIES[root]].copy()
        c['t'] = pd.to_datetime(c.avail_date).dt.tz_localize(TZ).dt.tz_convert('UTC')
        c['v'] = 100.0 * (c.Lev_Money_Positions_Long_All - c.Lev_Money_Positions_Short_All) / c.Open_Interest_All.replace(0, np.nan)
        return _asof(dec, c, 't', 'v').astype(float), 'numeric'
    if fid in ('va4h_migration', 'va4h_acceptance'):
        v = tbl('va_4h')
        v = v[v.root == root].copy()
        v['t'] = pd.to_datetime(v.known_at_utc, utc=True)
        col = 'migration' if fid == 'va4h_migration' else 'acceptance'
        return _asof(dec, v, 't', col), 'category'
    if fid == 'prior_day_range':
        d = tbl('bars_1d')
        d = d[d.root == root].sort_values('trade_date').copy()
        rng = (d.high - d.low).astype(float)
        d['v'] = rng / rng.shift(1).rolling(ADR_N, min_periods=ADR_N).median()
        d['t'] = pd.to_datetime(d.avail_utc, utc=True)
        return _asof(dec, d, 't', 'v').astype(float), 'numeric'
    if fid == 'overnight_gap':
        h = tbl('bars_1h')
        h = h[(h.root == root)].sort_values('hour_utc').copy()
        h['et'] = h.hour_utc.dt.tz_convert(TZ)
        h['cum'] = h.pts.fillna(0).cumsum()
        close_1600 = h[h.et.dt.hour == 15].assign(t=lambda z: z.hour_utc + pd.Timedelta(hours=1))[['t', 'cum']]
        at_1000 = h[h.et.dt.hour == 9].assign(t=lambda z: z.hour_utc + pd.Timedelta(hours=1))[['t', 'cum']]
        prev = _asof(dec, close_1600.rename(columns={'cum': 'c16'}), 't', 'c16')
        now = _asof(dec, at_1000.rename(columns={'cum': 'c10'}), 't', 'c10')
        v = (now - prev) / dec.adr
        v[dec.session != 'RTH'] = np.nan
        return v.astype(float), 'numeric'
    if fid == 'day_of_week':
        return dec.trade_date.dt.day_name().str[:3], 'category'
    if fid == 'daily_lean':                                                # store lean_4h: SEALED and the blind forward log never written
        lt = tbl('lean_4h')
        lt = lt[lt.root == root].copy()
        lt['t'] = pd.to_datetime(lt.decision_ts, utc=True)
        lt['kt'] = lt.t
        v = _asof(dec, lt, 't', 's_lean').astype(float)
        age_h = (dec.decision_utc - _asof(dec, lt, 't', 'kt')).dt.total_seconds() / 3600.0
        return v.where(age_h <= LEAN_MAX_AGE_H), 'numeric'
    if fid == 'swing10_tag':                                               # store swing10_tags: pre-forward tags only (blind stream cut)
        if 'id' not in dec.columns:
            raise Unavailable('the Swing10 tag belongs to setup fires')
        t = tbl('swing10_tags').drop_duplicates('setup_id', keep='last').set_index('setup_id')
        lab = np.where(~t.open_window, 'Outside the opening hour', np.where(t.tight, 'Tight wall, opening hour', 'Wide wall, opening hour'))
        m = pd.Series(lab, index=t.index)
        return pd.Series(dec.id.map(m).to_numpy(), index=dec.index, dtype=object), 'category'
    raise Unavailable(f'{fid} has no history before its blind forward stream yet')


def bucketize(values, kind, dec):
    """numeric -> past-only percentile thirds within each session; category -> its own labels. Returns a Series of labels (NaN = none)."""
    if kind == 'category':
        return values.where(values.notna(), None)
    out = pd.Series(np.nan, index=dec.index, dtype=object)
    for s in dec.session.unique():
        idx = dec.index[dec.session == s]
        v = values.loc[idx].to_numpy(float)
        lab = np.full(len(v), None, dtype=object)
        for i in range(len(v)):
            if np.isnan(v[i]):
                continue
            past = v[max(0, i - ROLL_N):i]
            past = past[~np.isnan(past)]
            if len(past) < MIN_HIST:
                continue
            pct = (past < v[i]).mean() + 0.5 * (past == v[i]).mean()
            lab[i] = 'Low third' if pct < 1 / 3 else ('High third' if pct >= 2 / 3 else 'Middle third')
        out.loc[idx] = lab
    return out


def daily_reference(fid, root, kind_hint=None):
    """The factor read once a day at 10:00 ET over every non-sealed store date (EXPLORE + RECENT): the yardstick setup fires are ranked
    against, so a daily factor is judged at its own frequency (cv-028), not against the last few hundred fires."""
    d = tbl('bars_1d')
    d = d[(d.root == root) & d.win.isin(['EXPLORE', 'RECENT'])].sort_values('trade_date')
    td = pd.to_datetime(d.trade_date)
    grid = pd.DataFrame({'trade_date': td.to_numpy(), 'session': 'RTH',
                         'decision_utc': (td.dt.tz_localize(TZ) + pd.Timedelta(hours=10)).dt.tz_convert('UTC').to_numpy(), 'adr': np.nan})
    grid['decision_utc'] = pd.to_datetime(grid.decision_utc, utc=True)
    v, kind = factor_values(fid, root, grid)
    return grid.trade_date.to_numpy(), v.to_numpy(float), kind


def bucketize_vs_reference(values, dec, ref_dates, ref_vals):
    """Each row's value ranked against the reference readings dated strictly BEFORE its trade date (last 250, min 60) -> thirds."""
    ok = ~np.isnan(ref_vals)
    rd, rv = ref_dates[ok], ref_vals[ok]
    pos = np.searchsorted(rd, dec.trade_date.to_numpy(), side='left')        # count of reference days before the row's date
    v = values.to_numpy(float)
    lab = np.full(len(v), None, dtype=object)
    for i in range(len(v)):
        if np.isnan(v[i]) or pos[i] < MIN_HIST:
            continue
        past = rv[max(0, pos[i] - ROLL_N):pos[i]]
        pct = (past < v[i]).mean() + 0.5 * (past == v[i]).mean()
        lab[i] = 'Low third' if pct < 1 / 3 else ('High third' if pct >= 2 / 3 else 'Middle third')
    return pd.Series(lab, index=dec.index, dtype=object)


def fire_frame(work):
    """Decision frame for an arbitrary fires table (the B0 context's `work`): same columns fire_decisions() builds."""
    t = pd.to_datetime(work.fired_ts, format='ISO8601').dt.tz_localize(TZ, ambiguous='NaT', nonexistent='shift_forward')   # naive ET
    dec = pd.DataFrame({'id': work.id.to_numpy(), 'trade_date': pd.to_datetime(work.eff_session_date).to_numpy(),
                        'session': work.session.astype(str).to_numpy(), 'decision_utc': t.dt.tz_convert('UTC').to_numpy(), 'adr': np.nan},
                       index=work.index)
    dec['decision_utc'] = pd.to_datetime(dec.decision_utc, utc=True)
    return dec


def bucket_fires(dec, fid, factors=None, root='NQ'):
    """Bucket labels for fires (setups_recent rules): blind mask from the stream start, numeric factors ranked against their own daily
    readings (cv-028), categories as they are. Missing reading -> None. Returns (labels, factor_values, kind, factor)."""
    factors = factors or FG.load_factors()
    f = factors[fid]
    if 'setups_recent' not in f['domains'] or f.get('explorerPending'):
        raise Unavailable(f"{f['label']} is not available for setup fires")
    d = dec.sort_values(['session', 'decision_utc']).copy()
    vals, kind = factor_values(fid, root, d)
    if f['mask_from']:
        vals = vals.where(d.trade_date < pd.Timestamp(f['mask_from']))
    if kind == 'numeric':
        rd, rv, _ = daily_reference(fid, root)
        lab = bucketize_vs_reference(vals, d, rd, rv)
    else:
        lab = bucketize(vals, kind, d)
    return lab.reindex(dec.index), vals.reindex(dec.index), kind, f


def build(root, fid, domain='market_explore', family='ALL'):
    factors = FG.load_factors()
    if fid not in factors:
        raise Unavailable(f'unknown factor {fid}')
    f = factors[fid]
    if domain not in f['domains']:
        raise Unavailable(f'{fid} is not offered in the {domain} domain')
    if domain == 'setups_recent':
        dec = fire_decisions(family)                                     # fires are NQ (MNQ); market factors read NQ
        root = 'NQ'
    else:
        dec = decisions(root)
        dec['period'] = dec.year.astype(str)
    vals, kind = factor_values(fid, root, dec)
    if f['mask_from']:                                                   # blind factor: nothing on/after its stream start (fail-closed)
        vals = vals.where(dec.trade_date < pd.Timestamp(f['mask_from']))
    if domain == 'setups_recent' and kind == 'numeric':
        rd, rv, _ = daily_reference(fid, root)
        dec['bucket'] = bucketize_vs_reference(vals, dec, rd, rv)
    else:
        dec['bucket'] = bucketize(vals, kind, dec)
    dec['factor_value'] = vals
    return dec, f, kind
