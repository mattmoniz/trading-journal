"""Quant toolkit step 2: the multi-market panel (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 7.2, 12.2, 14; register row 261).
OUTCOME-BLIND data assembly: reads per-contract 1-minute bars + the causal front-month calendars and writes hourly and daily bars. It
reads no labels and runs no test, so it logs no look (hr-023); its checks are coverage / price scale / clocks / rolls only (no returns read).

Outputs (scratch/quant/panel/):  daily_<ROOT>.parquet, hourly_<ROOT>.parquet for NQ ES RTY ZN 6E; daily_VX.parquet, hourly_VX.parquet
(front + second month, `vx_pair_valid`); manifest.json (sources + checks).

Two price series (J212 / J213):
  * RAW contract prices (open/high/low/close, `mark`) + `contract` + `roll`, and `pts` = the move IN THE SAME CONTRACT since the previous
    row (diff-adjusted points). On a roll row `pts` is the NEW contract's own move, so $ P&L = pts x $/pt with one extra round trip per roll
    held through (charged by the evaluator). `roll_gap_pts` = new minus old contract at the previous mark (information only).
  * `ret` / `ret_log` = the same-contract return and `px_ratio` = the forward-compounded index of `ret` (starts at 1.0): equal to a ratio
    back-adjusted series up to a constant, but causal (no later roll rescales an earlier value). Signals use px_ratio / ret, never raw levels
    across contracts. `ret` is NaN (`ret_break`) when the contract's previous mark is not the panel's previous mark (no double counting).
Causality (cv-118): bars are stamped at their START. The daily mark is the close of the last bar starting in [T-15min, T-1min] where T is
the root's mark time (contract_specs.json `mark_et`), so it is known at `avail_utc` = that bar's start + 1 min; an hourly row is known at its
last minute's start + 1 min. A decision at time t may use only rows with avail_utc <= t: use `asof()`.
Front month: the causal latched volume roll (scripts/stat_model/roll.py run over the full history by scripts/quant/roll_full.py into
scratch/quant/roll/; the 2010-2016 contracts sit in scratch/stat_model/bars_1m_vault so the live / nightly stat-model files never see them). VX: the two nearest unexpired monthly
contracts by the CFE expiry rule, holiday-aware via exchange_calendars XCBF (checked against each contract's last bar).
Windows: `sealed` (scripts/lib/vxHistRegime.mjs SEALED_START..SEALED_END) and `vault` (before each root's current coverage start = the
2010-2016 download) are flagged on every row; `load()` drops them unless the caller names the window (a sealed read still needs the user's
go + spendSealedLook, hr-023; a vault read needs the user's go per use).
Usage: scratch/.venv/bin/python scripts/quant/panel.py --build [--root NQ ...]     (no --root = all six)
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
import time

import exchange_calendars as xc
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SM = os.path.join(REPO, 'scratch', 'stat_model')
BARS = os.path.join(REPO, 'scratch', 'quant', 'bars_1m_all')      # bars_1m + bars_1m_vault (scripts/quant/roll_full.py links them)
ROLL_DIR = os.path.join(REPO, 'scratch', 'quant', 'roll')          # full-history causal roll (roll_full.py); scratch/stat_model stays untouched
OUT = os.path.join(REPO, 'scratch', 'quant', 'panel')
sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
import roll as ROLL  # noqa: E402  (the one causal front-month roll + contract-file filter, hr-022)
from halt_calendar import SCHEDULED_EARLY_LAST_BAR  # noqa: E402  (house list of published early-close last-bar times, Opus J164 M1)

SPECS = json.load(open(os.path.join(HERE, 'contract_specs.json')))['roots']
ET = 'America/New_York'
QUARTERLY = ['NQ', 'ES', 'RTY', 'ZN', '6E']
ALL_ROOTS = QUARTERLY + ['VX']
VX_MONTHS = {c: i + 1 for i, c in enumerate('FGHJKMNQUVXZ')}
MARK_TOL_MIN = 15          # data availability, not a trading threshold: the mark bar must start within 15 min before the mark time
# Frozen 2026-12-03: each root's coverage start before the 2010-2016 download (roll_<ROOT>.summary.json covered_from; VX = the first
# session whose front contract file exists, VXN16 after VXM16 expired 2016-06-15). Rows before these dates are the VAULT.
VAULT_BEFORE = {'NQ': '2016-09-09', 'ES': '2016-09-09', 'RTY': '2017-06-08', 'ZN': '2016-08-26', '6E': '2016-09-16', 'VX': '2016-06-16'}


def sealed_window():
    """The repo's one sealed-year definition (scripts/lib/vxHistRegime.mjs), read rather than retyped."""
    txt = open(os.path.join(REPO, 'scripts', 'lib', 'vxHistRegime.mjs')).read()
    s = re.search(r"SEALED_START = '(\d{4}-\d{2}-\d{2})'", txt).group(1)
    e = re.search(r"SEALED_END = '(\d{4}-\d{2}-\d{2})'", txt).group(1)
    return pd.Timestamp(s), pd.Timestamp(e)


def trade_date_of(idx_utc):
    """Globex trade date: 18:00 ET opens the next day's session (same rule as roll.py)."""
    return (idx_utc.tz_convert(ET) + pd.Timedelta(hours=6)).tz_localize(None).normalize()


def third_friday(y, m):
    d = pd.Timestamp(y, m, 1)
    return d + pd.Timedelta(days=(4 - d.dayofweek) % 7 + 14)


def vx_expiry(code, sessions):
    """CFE VX final settlement date: the Wednesday 30 days before the third Friday of the following month; if that Friday is not a
    session, 30 days before the session preceding it; if the result is not a session, the session preceding it. `code` = 'VXF21'.
    The holiday handling is checked against each expired contract's last bar (manifest checks.VX.expiry_vs_last_bar)."""
    m, y = VX_MONTHS[code[2]], 2000 + int(code[3:5])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    f = third_friday(ny, nm)
    while f not in sessions:
        f -= pd.Timedelta(days=1)
    w = f - pd.Timedelta(days=30)
    while w not in sessions:
        w -= pd.Timedelta(days=1)
    return w


def contract_files(root):
    if root == 'VX':
        return {os.path.basename(p).split('_')[0]: p for p in sorted(glob.glob(os.path.join(BARS, 'VX*_FUT_CFE.parquet')))}
    return {os.path.basename(p)[:-8]: p for p in sorted(glob.glob(os.path.join(BARS, f'{root}*.parquet')))
            if ROLL._is_root_contract_file(os.path.basename(p), root)}


def calendar_info(cal_name, start, end):
    """Sessions (naive dates) and early-close dates of an exchange calendar over [start, end]."""
    start = max(pd.Timestamp(start).normalize(), pd.Timestamp('2006-01-02'))
    cal = xc.get_calendar(cal_name, start=start, end=pd.Timestamp(end).normalize())
    naive = lambda ix: set(pd.DatetimeIndex(ix).tz_localize(None) if getattr(ix, 'tz', None) else pd.DatetimeIndex(ix))  # noqa: E731
    return naive(cal.sessions), naive(cal.early_closes)


def off_schedule(idx_utc):
    """Bars outside every panel market's weekly schedule (closed Friday 17:00 -> Sunday 18:00 ET): stray weekend prints in the old
    Sierra files (e.g. Sunday ~07:10 ET in 2011-2012). Dropped before anything is built; the count is reported."""
    et = idx_utc.tz_convert(ET)
    mins = et.hour * 60 + et.minute
    return (et.dayofweek == 5) | ((et.dayofweek == 6) & (mins < 18 * 60)) | ((et.dayofweek == 4) & (mins >= 17 * 60))


def minutes_frame(df):
    """Adds trade date and ET minute-of-day to a 1-minute bar frame (ts_utc index, bar START stamps)."""
    et = df.index.tz_convert(ET)
    out = df.copy()
    out['trade_date'] = trade_date_of(df.index)
    out['et_min'] = et.hour * 60 + et.minute
    out['et_date'] = et.tz_localize(None).normalize()
    return out


def contract_daily(m, contract, mark_et):
    """Per trade date of one contract: session OHLC / volume / bar count, last bar, and the causal mark (see module doc)."""
    hh, mm = map(int, mark_et.split(':'))
    t_min = hh * 60 + mm
    m = m.assign(_ts=m.index)
    g = m.groupby('trade_date')
    d = pd.DataFrame({'sess_open': g.open.first(), 'sess_high': g.high.max(), 'sess_low': g.low.min(), 'sess_last': g.close.last(),
                      'volume': g.volume.sum(), 'n_min': g.close.size(),
                      'last_start_utc': g._ts.max()})
    w = m[(m.et_min >= t_min - MARK_TOL_MIN) & (m.et_min <= t_min - 1) & (m.et_date == m.trade_date)]
    gw = w.groupby('trade_date')
    d['mark'] = gw.close.last()
    d['mark_start_utc'] = gw._ts.max()
    d['contract'] = contract
    return d.reset_index()


def contract_hourly(m, contract):
    """Hourly bars of one contract (hour start in UTC: ET offsets are whole hours, so UTC and ET hour boundaries coincide)."""
    h = m.index.floor('h')
    g = m.assign(_ts=m.index).groupby(h)
    out = pd.DataFrame({'open': g.open.first(), 'high': g.high.max(), 'low': g.low.min(), 'close': g.close.last(),
                        'volume': g.volume.sum(), 'n_min': g.close.size(), 'trade_date': g.trade_date.first(),
                        'last_start_utc': g._ts.max()})
    out.index.name = 'hour_utc'
    out['contract'] = contract
    return out.reset_index()


def halt_window_counts(m, root):
    """Weekday bars starting 16:15-16:29 ET, before / from 2021-06-28 (clock check; equity indices should have ~0 before)."""
    wk = m.index.tz_convert(ET).dayofweek < 5
    inwin = wk & (m.et_min >= 975) & (m.et_min < 990)
    old = m.trade_date < pd.Timestamp('2021-06-28')
    return int((inwin & old).sum()), int((inwin & ~old).sum())


def tick_share(px, tick):
    """Share of prices on the contract's tick grid (price-scale check). Bars are float32 (~7 significant digits), so 'on grid' means within
    0.05 tick; a wrong price scale puts prices randomly off the grid (~10% within 0.05 tick)."""
    q = np.asarray(px, float) / tick
    q = q[np.isfinite(q)]
    return float(np.mean(np.abs(q - np.round(q)) < 0.05)) if len(q) else float('nan')


def read_contracts(root):
    """One contract file at a time (hr-028): returns concatenated per-contract daily + hourly frames and clock counts."""
    spec = SPECS[root]
    D, H, halt_old, halt_new, ticks, dropped = [], [], 0, 0, {}, 0
    for c, p in contract_files(root).items():
        df = pd.read_parquet(p, columns=['open', 'high', 'low', 'close', 'volume'])
        off = off_schedule(df.index)
        dropped += int(off.sum())
        df = df[~off]
        if df.empty:
            continue
        m = minutes_frame(df)
        D.append(contract_daily(m, c, spec['mark_et']))
        H.append(contract_hourly(m, c))
        a, b = halt_window_counts(m, root)
        halt_old += a; halt_new += b
        ticks[c] = tick_share(m.close.to_numpy()[:: max(1, len(m) // 5000)], spec['full'].get('print_grid', spec['full']['tick']))
    return pd.concat(D, ignore_index=True), pd.concat(H, ignore_index=True), (halt_old, halt_new, dropped), ticks


def add_prev(df, key, val):
    """Per contract: the previous row's value and key among rows where `val` exists (same contract only)."""
    v = df[df[val].notna()].sort_values(['contract', key])
    g = v.groupby('contract')
    v = v.assign(prev_val=g[val].shift(1), prev_key=g[key].shift(1))
    return df.merge(v[['contract', key, 'prev_val', 'prev_key']], on=['contract', key], how='left')


def chain(front, key, val):
    """Same-contract returns / points along the front series, with the double-count guard (module doc). `front` sorted by key."""
    f = front.sort_values(key).reset_index(drop=True)
    ok = f[val].notna()
    pk = f[key].where(ok).ffill().shift(1)                       # the panel's previous key that had a value
    pv = f[val].where(ok).ffill().shift(1)
    pc = f['contract'].where(ok).ffill().shift(1)
    good = ok & f.prev_key.notna() & (f.prev_key == pk)
    f['ret'] = np.where(good, f[val] / f.prev_val - 1.0, np.nan)
    f['ret_log'] = np.log1p(f['ret'])
    f['pts'] = np.where(good, f[val] - f.prev_val, np.nan)
    f['roll'] = ok & pc.notna() & (f.contract != pc)
    f['roll_gap_pts'] = np.where(f['roll'] & good, f.prev_val - pv, np.nan)
    f['ret_break'] = ok & pk.notna() & ~good
    f['px_ratio'] = np.where(ok, (1.0 + f['ret'].fillna(0.0)).cumprod(), np.nan)
    f['px_ratio'] = f['px_ratio'].ffill()
    return f.drop(columns=['prev_val', 'prev_key'])


def flag_windows(df, date_col, root):
    s, e = sealed_window()
    d = pd.to_datetime(df[date_col])
    df['sealed'] = ((d >= s) & (d <= e)).to_numpy()
    df['vault'] = (d < pd.Timestamp(VAULT_BEFORE[root])).to_numpy()
    return df


def fill_early_marks(D, early, sessions):
    """No bar in the mark window:
    EARLY_CLOSE = the session ended early on schedule (exchange-calendar early close, or its last bar starts at one of the published
                  early-close times, halt_calendar.SCHEDULED_EARLY_LAST_BAR): the session's last close is the mark;
    NON_SESSION = trading on a day the exchange calendar has no session (e.g. CFE holiday mornings): no mark, by design;
    MISSING     = anything else (an outage, or today's incomplete file): no mark.
    A day without a mark does not break the chain: the next mark's return spans both days."""
    last_et = pd.to_datetime(D.last_start_utc).dt.tz_convert(ET).dt.strftime('%H:%M')
    D['mark_kind'] = np.where(D.mark.notna(), 'SCHEDULED', np.where(D.trade_date.isin(sessions), 'MISSING', 'NON_SESSION'))
    e = D.mark.isna() & D.sess_last.notna() & (D.trade_date.isin(early) | last_et.isin(SCHEDULED_EARLY_LAST_BAR))
    D.loc[e, 'mark'] = D.loc[e, 'sess_last']
    D.loc[e, 'mark_start_utc'] = D.loc[e, 'last_start_utc']
    D.loc[e, 'mark_kind'] = 'EARLY_CLOSE'
    return D


def build_quarterly(root):
    spec = SPECS[root]
    D, H, halts, ticks = read_contracts(root)
    sessions, early = calendar_info(spec['calendar'], D.trade_date.min(), D.trade_date.max())
    D = fill_early_marks(D, early, sessions)
    D = add_prev(D, 'trade_date', 'mark')
    cal = pd.read_parquet(os.path.join(ROLL_DIR, f'roll_{root}.parquet'))[['trade_date', 'contract', 'thin_front']]
    day = chain(cal.merge(D, on=['trade_date', 'contract'], how='left'), 'trade_date', 'mark')
    day['mark_kind'] = day['mark_kind'].fillna('MISSING')
    day['avail_utc'] = day.mark_start_utc + pd.Timedelta(minutes=1)
    day['xc_session'] = day.trade_date.isin(sessions)
    ghost = day.n_min.isna() & ~day.xc_session            # roll-calendar dates made only of dropped off-schedule prints
    day = flag_windows(day[~ghost], 'trade_date', root).set_index('trade_date')
    H = add_prev(H, 'hour_utc', 'close')
    hr = chain(H.merge(cal, on=['trade_date', 'contract'], how='inner'), 'hour_utc', 'close')
    hr['avail_utc'] = hr.last_start_utc + pd.Timedelta(minutes=1)
    hr['xc_session'] = hr.trade_date.isin(sessions)
    hr = flag_windows(hr, 'trade_date', root).set_index('hour_utc')
    return day, hr, checks_quarterly(root, day, hr, sessions, early, halts, ticks)


def checks_quarterly(root, day, hr, sessions, early, halts, ticks):
    """Coverage / clocks / scale / rolls only. No returns are read here."""
    rng = [d for d in sorted(sessions) if day.index.min() <= d <= day.index.max()]
    not_sess = [str(d.date()) for d in day.index if d not in sessions]
    missing = [str(d.date()) for d in rng if d not in day.index]
    r = day[day.roll]
    gap_pct = (r.roll_gap_pts.abs() / (r.mark - r.pts)).dropna()
    return {'root': root, 'days': int(len(day)), 'first': str(day.index.min().date()), 'last': str(day.index.max().date()),
            'mark_kind': {k: int(v) for k, v in day.mark_kind.value_counts().items()},
            'missing_mark_dates': [str(d.date()) for d in day.index[day.mark_kind == 'MISSING']][:20],
            'calendar_early_close_days_by_mark_kind': {k: int(v) for k, v in day[day.index.isin(list(early))].mark_kind.value_counts().items()},
            'days_not_exchange_sessions': {'n': len(not_sess), 'examples': not_sess[:10]},
            'exchange_sessions_missing': {'n': len(missing), 'examples': missing[:10]},
            'rolls': int(day.roll.sum()), 'roll_gap_abs_pct_median': float(gap_pct.median()) if len(gap_pct) else None,
            'roll_gap_abs_pct_max': float(gap_pct.max()) if len(gap_pct) else None,
            'ret_break_daily': int(day.ret_break.sum()), 'ret_break_hourly': int(hr.ret_break.sum()),
            'thin_front_days': int(day.thin_front.sum()),
            'tick_grid_share_min': float(np.nanmin(list(ticks.values()))), 'tick_grid_share_median': float(np.nanmedian(list(ticks.values()))),
            'bars_1615_1629_weekday': {'before_2021_06_28': halts[0], 'from_2021_06_28': halts[1]},
            'off_schedule_bars_dropped': halts[2],
            'hourly_rows': int(len(hr)), 'hourly_duplicate_hours': int(hr.index.duplicated().sum()),
            'hours_per_day_median': float(hr.groupby('trade_date').size().median()),
            'sealed_days': int(day.sealed.sum()), 'vault_days': int(day.vault.sum())}


def vx_assignments(dates, contracts, sessions):
    """Per trade date: front (vx1) and second (vx2) = the two nearest contracts with expiry AFTER the date."""
    exp = pd.Series({c: vx_expiry(c, sessions) for c in contracts}).sort_values()
    names, ex = list(exp.index), exp.to_numpy()
    rows = []
    for d in dates:
        live = [n for n, e in zip(names, ex) if e > d][:2]
        rows.append({'trade_date': d, 'vx1': live[0] if live else None, 'vx2': live[1] if len(live) > 1 else None})
    a = pd.DataFrame(rows)
    a['vx1_expiry'] = a.vx1.map(exp)
    return a, exp


def build_vx():
    D, H, halts, ticks = read_contracts('VX')
    sessions, early = calendar_info('XCBF', D.trade_date.min() - pd.Timedelta(days=60), '2028-06-30')
    D = fill_early_marks(D, early, sessions)
    D = add_prev(D, 'trade_date', 'mark')
    dates = sorted(D.loc[D.n_min > 0, 'trade_date'].unique())
    a, exp = vx_assignments(dates, sorted(D.contract.unique()), sessions)
    day = chain(a.rename(columns={'vx1': 'contract'}).merge(D, on=['trade_date', 'contract'], how='left'), 'trade_date', 'mark')
    sec = D[['trade_date', 'contract', 'mark', 'mark_start_utc']].rename(columns={'contract': 'vx2', 'mark': 'vx2_mark', 'mark_start_utc': 'vx2_mark_start_utc'})
    day = day.merge(sec, on=['trade_date', 'vx2'], how='left')
    day['mark_kind'] = day['mark_kind'].fillna('MISSING')
    day['vx_pair_valid'] = day.mark.notna() & day.vx2_mark.notna()
    day['vx_spread'] = day.vx2_mark - day.mark                       # raw, never back-adjusted (J212)
    day['days_to_expiry'] = (day.vx1_expiry - day.trade_date).dt.days
    day['avail_utc'] = day.mark_start_utc + pd.Timedelta(minutes=1)
    day['pair_avail_utc'] = day[['mark_start_utc', 'vx2_mark_start_utc']].max(axis=1) + pd.Timedelta(minutes=1)
    day['xc_session'] = day.trade_date.isin(sessions)
    day = flag_windows(day, 'trade_date', 'VX').set_index('trade_date')
    H = add_prev(H, 'hour_utc', 'close')
    hr = chain(H.merge(a[['trade_date', 'vx1']].rename(columns={'vx1': 'contract'}), on=['trade_date', 'contract'], how='inner'), 'hour_utc', 'close')
    h2 = H.merge(a[['trade_date', 'vx2']].rename(columns={'vx2': 'contract'}), on=['trade_date', 'contract'], how='inner')
    h2 = h2[['hour_utc', 'contract', 'close', 'last_start_utc']].rename(columns={'contract': 'vx2', 'close': 'vx2_close', 'last_start_utc': 'vx2_last_start_utc'})
    hr = hr.merge(h2, on='hour_utc', how='left')
    hr['vx_pair_valid'] = hr.close.notna() & hr.vx2_close.notna()
    hr['avail_utc'] = hr.last_start_utc + pd.Timedelta(minutes=1)
    hr['pair_avail_utc'] = hr[['last_start_utc', 'vx2_last_start_utc']].max(axis=1) + pd.Timedelta(minutes=1)
    hr['xc_session'] = hr.trade_date.isin(sessions)
    hr = flag_windows(hr, 'trade_date', 'VX').set_index('hour_utc')
    ck = checks_quarterly('VX', day.drop(columns=['thin_front'], errors='ignore').assign(thin_front=False), hr,
                          {d for d in sessions if d <= day.index.max()}, early, halts, ticks)
    ck.update(checks_vx(day, D, exp, sessions))
    return day, hr, ck


def checks_vx(day, D, exp, sessions):
    """Expiry rule vs the data (last bar of each expired contract) and vs the older features_bars.vx_expiry; pair coverage by year.
    The data shows the expiring contract's last trade on the session BEFORE settlement through VXV14 and on the settlement morning from
    VXX14 on; both are consistent with the rule (the front switch is the same: the contract is front through its last trading session)."""
    last = D[D.n_min > 0].groupby('contract').trade_date.max()
    cutoff = D.trade_date.max() - pd.Timedelta(days=3)
    ss = sorted(sessions)
    prev = {b: a for a, b in zip(ss[:-1], ss[1:])}
    expired = [c for c in exp.index if exp[c] < cutoff and c in last]
    day_before = [c for c in expired if last[c] == prev.get(exp[c])]
    mism = [f'{c}: rule {exp[c].date()} last bar {last[c].date()}' for c in expired if last[c] != exp[c] and c not in day_before]
    try:
        import features_bars as FB                                     # the older copy (holidays ignored); compared, not replaced
        diff = [f'{c}: here {exp[c].date()} features_bars {FB.vx_expiry(c).date()}' for c in exp.index if FB.vx_expiry(c) != exp[c]]
    except Exception as e:                                              # noqa: BLE001  (comparison is informational)
        diff = [f'features_bars import failed: {e!r}']
    nv = day[~day.vault]
    by_year = nv.groupby(nv.index.year).agg(days=('vx_pair_valid', 'size'), pair_valid=('vx_pair_valid', 'mean'),
                                            front_mark=('mark', lambda s: float(s.notna().mean())))
    return {'expiry_vs_last_bar_mismatches': mism, 'expired_contracts': len(expired), 'last_trade_on_settlement_day': len(expired) - len(day_before) - len(mism),
            'last_trade_session_before_settlement': day_before, 'expiry_rule_vs_features_bars': diff,
            'pair_valid_by_year': {int(y): {k: (round(float(v), 4) if k != 'days' else int(v)) for k, v in r.items()} for y, r in by_year.iterrows()}}


def load(root, freq='daily', allow=()):
    """The panel for research. Drops sealed-year and vault rows unless named in `allow` (('sealed',) needs the user's go +
    spendSealedLook; ('vault',) needs the user's go per use)."""
    df = pd.read_parquet(os.path.join(OUT, f'{freq}_{root}.parquet'))
    for w in ('sealed', 'vault'):
        if w not in allow:
            df = df[~df[w]]
    return df


def asof(df, t):
    """Rows known at decision time t (tz-aware): avail_utc <= t (cv-118)."""
    return df[df.avail_utc <= pd.Timestamp(t)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--build', action='store_true', required=True)
    ap.add_argument('--root', action='append', choices=ALL_ROOTS)
    roots = ap.parse_args().root or ALL_ROOTS
    os.makedirs(OUT, exist_ok=True)
    mpath = os.path.join(OUT, 'manifest.json')
    man = json.load(open(mpath)) if os.path.exists(mpath) else {'roots': {}}
    for root in roots:
        t0 = time.time()
        day, hr, ck = build_vx() if root == 'VX' else build_quarterly(root)
        day.to_parquet(os.path.join(OUT, f'daily_{root}.parquet'))
        hr.to_parquet(os.path.join(OUT, f'hourly_{root}.parquet'))
        files = contract_files(root)
        ck['source'] = {'contract_files': len(files), 'bytes': int(sum(os.path.getsize(p) for p in files.values())),
                        'roll_calendar': None if root == 'VX' else f'scratch/quant/roll/roll_{root}.parquet'}
        ck['seconds'] = round(time.time() - t0, 1)
        ck['built_at_et'] = datetime.datetime.now(datetime.timezone.utc).astimezone(__import__('zoneinfo').ZoneInfo(ET)).isoformat(timespec='seconds')
        man['roots'][root] = ck
        print(json.dumps(ck, default=str), flush=True)
    man['specs'] = 'scripts/quant/contract_specs.json'
    man['sealed_window'] = [str(x.date()) for x in sealed_window()]
    man['vault_before'] = VAULT_BEFORE
    json.dump(man, open(mpath, 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
