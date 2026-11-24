"""Setup selector, data + features. Prereg docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md (family setup_selector_wf_20261124).
Rows: active_setups through the canonical REAL_TRADE_FILTER (exported by scripts/setup_selector/export_meta.mjs, hr-022), cluster primaries, 2026-07-09..2026-11-23, no 16:00-18:00 ET fires.
Features at fired_at use only 1-minute bars that ENDED before the fire's minute (ts <= floor(fired_at) - 1 min, cv-010 / cv-118) and only 5-minute tick bars that ended at or before it."""
import os, sys, json, glob
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from ml_meta_labeling.db import get_connection

META = os.path.join(ROOT, 'scratch', 'setup_selector', 'meta.json')
BARS5 = os.path.join(ROOT, 'scratch', 'poc_escape', 'bars5m')
FROM, TO = '2026-07-09', '2026-11-23'
SLIPPAGE_USD = 2.0                     # assumed; actual_pnl already nets the $2 MNQ commission (checked per family in the run)
GROUP = {'CONTINUATION_LEGACY': 'CONT', 'OPENING_DRIVE_15MIN': 'CONT', 'VALUE_FADE': 'FADE', 'GLOBEX_LEVEL': 'FADE',
         'FAILED_SWEEP_REVERSAL': 'FADE', 'IB_LOW_PNR': 'FADE', 'UNCLASSIFIED': 'OTHER'}       # fixed before the run (prereg section 4)
LEVEL_CLASSES = {'VALUE_FADE', 'GLOBEX_LEVEL'}
# Hand-set baseline (c), fixed before the run: every type that sent a Sim1 entry 2026-11-10..11-24 plus every SIM_FORWARD_TEST key (setupEligibility.js).
HAND_SET = {'VACUUM_EXP_SHORT', 'VACUUM_EXP_LONG', 'VACUUM_EXP_TURN_LONG', 'VACUUM_EXP_TURN_SHORT', 'GLOBEX_VWAP_FADE_SHORT', 'AMT_TELL_LONG', 'AMT_TELL_SHORT',
            'FLOOR_PIVOT_FADE_SHORT_OVERNIGHT', 'MAJOR_PIVOT_DEFENDED_BREAK_SHORT', 'STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT',
            'STACK_VOL_BREAK_LIVE_LONG', 'STACK_VOL_BREAK_LIVE_SHORT', 'IB_HIGH_FADE_SHORT', 'OPEN_DRIVE_LONG', 'OPEN_DRIVE_SHORT', 'PD_SESSION_MID_FADE_SHORT_OVERNIGHT',
            'VALUE_AREA_RESPONSIVE_SHORT', 'CAM_S1_FADE_LONG', 'PD_LOW_FADE_SHORT', 'FLOOR_R3_FADE_SHORT'}
FEATS = ['er60', 'volx', 'esc', 'comp']


def meta():
    return json.load(open(META))


def direction(setup_type):
    s = setup_type.upper()
    if '_LONG' in s or s.endswith('LONG'): return 1
    if '_SHORT' in s or s.endswith('SHORT'): return -1
    return 0


def load_rows(with_labels):
    """with_labels=False returns no outcome column (for counts / feature checks)."""
    m = meta(); cols = 'id, setup_type, fired_at, resolved_at, is_rth, trade_date' + (', actual_pnl::float AS pnl, entry_zone_low::float AS ezl, entry_zone_high::float AS ezh, price_at_resolution::float AS px_res' if with_labels else '')
    sql = f"""SELECT {cols} FROM active_setups WHERE {m['REAL_TRADE_FILTER']} AND is_cluster_primary AND actual_pnl IS NOT NULL
              AND trade_date >= %s AND trade_date <= %s AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') ORDER BY fired_at, id"""
    cur = get_connection().cursor(); cur.execute(sql, (FROM, TO))
    df = pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])
    df['fired_at'] = pd.to_datetime(df.fired_at); df['resolved_at'] = pd.to_datetime(df.resolved_at)
    df['bet_class'] = df.setup_type.map(m['betClass']).fillna('UNCLASSIFIED'); df['group'] = df.bet_class.map(GROUP).fillna('OTHER')
    df['dir'] = df.setup_type.map(direction)
    hr = df.fired_at.dt.hour * 60 + df.fired_at.dt.minute
    df['sess'] = np.where(df.is_rth.isna(), np.where((hr >= 570) & (hr < 960), 'RTH', 'GLX'), np.where(df.is_rth == True, 'RTH', 'GLX'))   # noqa: E712
    df['cell'] = df.setup_type + '|' + df.sess
    wk = (df.fired_at.dt.normalize() - pd.to_timedelta(df.fired_at.dt.weekday, unit='D'))
    df['week'] = wk.dt.strftime('%Y-%m-%d')
    if with_labels: df['net'] = df.pnl - SLIPPAGE_USD
    return df


def load_1m(frm='2026-06-01', to='2026-11-25'):
    cur = get_connection().cursor(); out = []
    for a, b in zip(pd.date_range(frm, to, freq='MS').strftime('%Y-%m-%d').tolist() + [], pd.date_range(frm, to, freq='MS').shift(1, freq='MS').strftime('%Y-%m-%d').tolist()):
        cur.execute("SELECT ts, high::float, low::float, close::float FROM price_bars_primary WHERE symbol='NQ' AND ts >= %s::timestamp AND ts < %s::timestamp ORDER BY ts", (a, b))
        out += cur.fetchall()
    b = pd.DataFrame(out, columns=['ts', 'h', 'l', 'c']); b['ts'] = pd.to_datetime(b.ts)
    b = b.drop_duplicates('ts').set_index('ts').sort_index()
    pc = b.c.shift(1); b['tr'] = np.maximum.reduce([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()])
    return b


def load_5m(frm='2026-06-01', to='2026-11-23'):
    fs = [f for f in sorted(glob.glob(os.path.join(BARS5, '*.parquet'))) if frm <= os.path.basename(f)[:10] <= to]
    d = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True); d['bar'] = pd.to_datetime(d.bar)
    d = d.drop_duplicates('bar').set_index('bar').sort_index()
    pc = d.c.shift(1); d['tr'] = np.maximum.reduce([d.h - d.l, (d.h - pc).abs(), (d.l - pc).abs()])
    return d


def features(rows, b1, b5):
    """Per fire, using bars that ended BEFORE the fire minute only. Same-time-of-day references use the previous 20 sessions' bars at that clock minute
    (groupby minute, shift(1): strictly earlier days). Returns a DataFrame aligned to rows (NaN where history is short)."""
    b1 = b1.copy(); b1['m'] = b1.index.hour * 60 + b1.index.minute; b1['tr5'] = b1.tr.rolling(5).sum()
    b1['tr5_ref'] = b1.groupby('m')['tr5'].transform(lambda s: s.shift(1).rolling(20, min_periods=15).median())
    b1['trsum60'] = b1.tr.rolling(60).sum(); b1['c60'] = b1.c.shift(60)
    b5 = b5.copy(); b5['m'] = b5.index.hour * 60 + b5.index.minute
    b5['tr_ref'] = b5.groupby('m')['tr'].transform(lambda s: s.shift(1).rolling(20, min_periods=15).median())
    t_min = rows.fired_at.dt.floor('min').values
    j = np.searchsorted(b1.index.values, t_min) - 1                      # last 1-minute bar starting before the fire minute
    q = np.searchsorted(b5.index.values, t_min - np.timedelta64(5, 'm'), side='right') - 1   # last 5-minute bar ended by the fire minute
    out = pd.DataFrame(index=rows.index, columns=FEATS, dtype=float)
    ok1 = j >= 60; jj = np.where(ok1, j, 0)
    r1 = b1.iloc[jj]
    with np.errstate(invalid='ignore', divide='ignore'):
        out['er60'] = np.where(ok1 & (r1.trsum60.values > 0), np.abs(r1.c.values - r1.c60.values) / r1.trsum60.values, np.nan)
        out['volx'] = np.where(ok1 & (r1.tr5_ref.values > 0), r1.tr5.values / r1.tr5_ref.values, np.nan)
    ok5 = (q >= 0); qq = np.where(ok5, q, 0); r5 = b5.iloc[qq]
    fresh = ok5 & ((t_min - b5.index.values[qq]) <= np.timedelta64(15, 'm'))
    d = np.where(rows.dir.values == 0, 1, rows.dir.values)
    with np.errstate(invalid='ignore', divide='ignore'):
        out['esc'] = np.where(fresh & (r5.tr_ref.values > 0), d * (r5.c.values - r5.poc.values) / r5.tr_ref.values, np.nan)
        out['comp'] = np.where(fresh, 1 - (r5.vah.values - r5.val.values) / np.maximum(r5.h.values - r5.l.values, 0.25), np.nan)
    return out
