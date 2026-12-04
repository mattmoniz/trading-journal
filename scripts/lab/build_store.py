"""Research Lab store (P2, docs/RESEARCH_LAB_DESIGN_20261204.md v2 section 2). Nightly; writes scratch/lab/store/*.parquet + manifest.json,
read by the lab-query sidecar (scripts/lab/lab_query.py). The guardrails are applied HERE, at build time, so no query can undo them:
  * SEALED (panel.sealed_window(), 2025-05-17..2026-06-14) rows are never written (asserted after the write).
  * every row carries `win`: VAULT (before panel.VAULT_BEFORE[root]) / EXPLORE (to the day before SEALED) / RECENT (after SEALED).
  * setup fires: ACTIVE / SHADOW only (fire_sim already excludes BACKFILL), cv-051 flood rows dropped (leaderboard.is_cv051_flood),
    `after_confound` = session_date >= 2026-10-12 (hr-061); BLIND rows (tournament.compute_blind_mask + public/lab_blind_registry.json
    setup types from their start date) keep counts / time / tags but every outcome column is written as NULL.
Prices come from the multi-market panel (scripts/quant/panel.py; prices only via its loader) at 1d and 1h; 4h = six ET clock blocks per
Globex session (18-22, 22-02, 02-06, 06-10, 10-14, 14-18). Builds nothing statistical. Usage: scratch/.venv/bin/python scripts/lab/build_store.py"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import panel as P  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import factor_guard as FG  # noqa: E402

STORE = os.path.join(ROOT, 'scratch', 'lab', 'store')
ROOTS = ['NQ', 'ES', 'RTY', 'ZN', '6E', 'VX']
CONFOUND = pd.Timestamp('2026-10-12')
MARKET_VAULT = 'ES'          # IV / COT use the ES vault boundary (the index-volatility market)
OUTCOME_PREFIXES = ('filled_', 'fill_mode_', 'outcome_', 'dollars_', 'entry_', 'exit_', 't_entry_', 't_exit_', 'mae_pts_', 'mfe_pts_')


def windows(dates, root):
    s, e = P.sealed_window()
    d = pd.to_datetime(pd.Series(dates)).dt.tz_localize(None) if getattr(pd.Series(dates).dt, 'tz', None) is not None else pd.to_datetime(pd.Series(dates))
    w = np.where(d < pd.Timestamp(P.VAULT_BEFORE[root]), 'VAULT', np.where(d < s, 'EXPLORE', np.where(d > e, 'RECENT', 'SEALED')))
    return w


def bars(root):
    d = P.load(root, 'daily', allow=('vault',)).reset_index()
    d = d[['trade_date', 'sess_open', 'sess_high', 'sess_low', 'sess_last', 'volume', 'ret_log', 'avail_utc', 'contract']].rename(
        columns={'sess_open': 'open', 'sess_high': 'high', 'sess_low': 'low', 'sess_last': 'close'})
    d['root'] = root
    d['win'] = windows(d.trade_date, root)
    h = P.load(root, 'hourly', allow=('vault',)).reset_index()
    h = h[['hour_utc', 'trade_date', 'open', 'high', 'low', 'close', 'volume', 'avail_utc', 'contract', 'pts', 'roll']].copy()   # pts: same-contract move (P4 engine)
    h['root'] = root
    h['win'] = windows(h.trade_date, root)
    et = h.hour_utc.dt.tz_convert('America/New_York')
    h['block'] = (((et.dt.hour - 18) % 24) // 4).astype(int)
    g = h.sort_values('hour_utc').groupby(['trade_date', 'block'], sort=True)
    b4 = g.agg(start_utc=('hour_utc', 'first'), open=('open', 'first'), high=('high', 'max'), low=('low', 'min'), close=('close', 'last'),
               volume=('volume', 'sum'), n_hours=('hour_utc', 'size'), avail_utc=('avail_utc', 'max'), contract=('contract', 'last')).reset_index()
    b4['root'] = root
    b4['win'] = windows(b4.trade_date, root)
    return d, h.drop(columns=['block']), b4


def iv_table():
    iv = pd.read_parquet(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_history.parquet'))
    iv['trade_date'] = pd.to_datetime(iv.trade_date)
    iv['win'] = windows(iv.trade_date, MARKET_VAULT)
    return iv[['trade_date', 'symbol', 'open', 'high', 'low', 'close', 'win']]


def cot_table():
    c = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'cot_tff_2016_2026.parquet'))
    c['as_of_date'] = pd.to_datetime(c.as_of_date)
    c['avail_date'] = c.as_of_date + pd.Timedelta(days=7)      # conservative availability (row 238 / 279 convention: as_of + 7 d)
    w_asof, w_avail = windows(c.as_of_date, MARKET_VAULT), windows(c.avail_date, MARKET_VAULT)
    c['win'] = np.where(w_avail == 'SEALED', 'SEALED', w_asof)  # a report published inside the sealed year is sealed
    keep = ['series', 'as_of_date', 'avail_date', 'Open_Interest_All'] + [k for k in c.columns if k.endswith('_All') and ('Positions' in k)] + ['win']
    for k in keep:
        if k in c.columns and pd.api.types.is_string_dtype(c[k]) and k not in ('series', 'win'):
            c[k] = pd.to_numeric(c[k], errors='coerce')
    return c[[k for k in dict.fromkeys(keep) if k in c.columns]]


def lean_table(mask_from):
    """Daily-lean model output per 4-hour block (row 238's model) for NQ / ES via daily_lean_skip.lean_series (hr-022: the tournament's
    own loader). SEALED rows dropped below like every table; rows on/after the forward shadow's start (`mask_from`, the blind registry) are
    never written, so the explorer cannot join the blind forward stream."""
    import daily_lean_skip as DLS
    htf = os.path.join(ROOT, 'scratch', 'stat_model', 'htf_dir')
    parts = []
    for r in ('NQ', 'ES'):
        fwd = os.path.join(htf, 'forward', f'{r}_forward_log.parquet')
        s = DLS.lean_series(os.path.join(htf, f'preds_{r}.parquet'), fwd).copy()
        if os.path.exists(fwd):          # the forward log IS the blind stream: nothing at or after its first block, whatever its ET date
            first = pd.to_datetime(pd.read_parquet(fwd, columns=['decision_ts']).decision_ts, utc=True).min()
            if pd.notna(first):
                s = s[s.decision_ts < first]
        s['root'] = r
        parts.append(s)
    lt = pd.concat(parts, ignore_index=True)
    et_date = lt.decision_ts.dt.tz_convert('America/New_York').dt.tz_localize(None).dt.normalize()
    keep = (et_date < pd.Timestamp(mask_from)) if mask_from else pd.Series(True, index=lt.index)
    lt, et_date = lt[keep].copy(), et_date[keep]
    lt['win'] = ''
    for r in ('NQ', 'ES'):
        m = (lt.root == r).to_numpy()
        lt.loc[m, 'win'] = windows(et_date[m].reset_index(drop=True), r)
    return lt[['root', 'decision_ts', 's_lean', 'win']].reset_index(drop=True)


def swing10_table(mask_from):
    """Swing10 wall tags (rows 117-119) for fires BEFORE the blind forward stream: is_forward = false AND trade_date < the registry's
    stream start. Forward tags (tournament B7's evidence) never reach the store. Read-only DB query; .env credentials (never in code)."""
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        t = pd.read_sql('SELECT setup_id, trade_date, tight, open_window FROM swing10_fade_tags WHERE NOT is_forward AND trade_date < %s',
                        c, params=(mask_from or '1900-01-01',))
    finally:
        c.close()
    t['win'] = windows(pd.to_datetime(t.trade_date), 'NQ')
    return t


def fires_table():
    import leaderboard as LB
    import tournament as T
    f = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    n0 = len(f)
    f = f[f.origin_status.isin(['ACTIVE', 'SHADOW'])]
    f = f[~LB.is_cv051_flood(f)].copy()
    sd = pd.to_datetime(f.session_date)
    f['win'] = windows(sd, 'NQ')
    f['after_confound'] = (sd >= CONFOUND).to_numpy()
    blind = T.compute_blind_mask(f)
    reg = json.load(open(os.path.join(ROOT, 'public', 'lab_blind_registry.json')))['streams']
    for s in reg:
        st, since = s.get('setupType'), s.get('since')
        if st:
            blind |= ((f.setup_type == st) & (sd >= pd.Timestamp(since or '1900-01-01'))).to_numpy()
    f['blind'] = blind
    for c in [c for c in f.columns if c.startswith(OUTCOME_PREFIXES)]:
        f[c] = f[c].astype('float64') if pd.api.types.is_numeric_dtype(f[c]) and not pd.api.types.is_bool_dtype(f[c]) else f[c].astype(object)
        f.loc[f.blind, c] = None
    return f, {'source_rows': n0, 'kept': len(f), 'blind_rows': int(blind.sum())}


def write(df, name):
    assert 'win' in df.columns and not (df.win == 'SEALED').any(), f'{name}: sealed rows must never reach the store'
    path = os.path.join(STORE, f'{name}.parquet')
    df.to_parquet(path + '.tmp', index=False)
    os.replace(path + '.tmp', path)
    return {'rows': int(len(df)), 'bytes': os.path.getsize(path), 'wins': {k: int(v) for k, v in df.win.value_counts().items()}}


def main():
    os.makedirs(STORE, exist_ok=True)
    # factor registry first, fail-closed (design section 8: blind TAGS): a factor without a blindStream declaration, or naming a stream the
    # blind registry does not list, stops the build before anything is written
    factors = FG.load_factors()
    man = {'built_at': datetime.now(timezone.utc).isoformat(), 'sealed': [str(x.date()) for x in P.sealed_window()], 'vault_before': P.VAULT_BEFORE,
           'market_vault_root': MARKET_VAULT, 'confound_from': str(CONFOUND.date()), 'tables': {}, 'dropped_sealed': {},
           'factors': {k: {'label': v['label'], 'domains': v['domains'], 'role': v['role'], 'mask_from': v['mask_from']} for k, v in factors.items()}}
    D, H, B4 = [], [], []
    for r in ROOTS:
        d, h, b4 = bars(r)
        D.append(d); H.append(h); B4.append(b4)
    for name, parts in (('bars_1d', D), ('bars_1h', H), ('bars_4h', B4)):
        df = pd.concat(parts, ignore_index=True)
        man['dropped_sealed'][name] = int((df.win == 'SEALED').sum())
        man['tables'][name] = write(df[df.win != 'SEALED'], name)
    iv = iv_table(); man['dropped_sealed']['iv_daily'] = int((iv.win == 'SEALED').sum()); man['tables']['iv_daily'] = write(iv[iv.win != 'SEALED'], 'iv_daily')
    cot = cot_table(); man['dropped_sealed']['cot'] = int((cot.win == 'SEALED').sum()); man['tables']['cot'] = write(cot[cot.win != 'SEALED'], 'cot')
    lt = lean_table(factors['daily_lean']['mask_from']); man['dropped_sealed']['lean_4h'] = int((lt.win == 'SEALED').sum())
    man['tables']['lean_4h'] = write(lt[lt.win != 'SEALED'], 'lean_4h')
    sw = swing10_table(factors['swing10_tag']['mask_from']); man['dropped_sealed']['swing10_tags'] = int((sw.win == 'SEALED').sum())
    man['tables']['swing10_tags'] = write(sw[sw.win != 'SEALED'], 'swing10_tags')
    f, finfo = fires_table(); man['dropped_sealed']['fires'] = int((f.win == 'SEALED').sum()); man['tables']['fires'] = {**write(f[f.win != 'SEALED'], 'fires'), **finfo}
    va = os.path.join(STORE, 'va_4h.parquet')     # written by scripts/lab/build_va4h.py (runs first, nightly)
    if os.path.exists(va):
        v = pd.read_parquet(va, columns=['win', 'root'])
        assert not (v.win == 'SEALED').any(), 'va_4h holds sealed rows'
        man['tables']['va_4h'] = {'rows': int(len(v)), 'bytes': os.path.getsize(va), 'wins': {k: int(n) for k, n in v.win.value_counts().items()},
                                  'mtime': datetime.fromtimestamp(os.path.getmtime(va), timezone.utc).isoformat()}
    man['build_id'] = hashlib.sha1(json.dumps(man['tables'], sort_keys=True).encode()).hexdigest()[:12]
    tmp = os.path.join(STORE, 'manifest.json.tmp')
    json.dump(man, open(tmp, 'w'), indent=1)
    os.replace(tmp, os.path.join(STORE, 'manifest.json'))
    print('[lab store]', man['build_id'], json.dumps({k: v['rows'] for k, v in man['tables'].items()}), 'sealed dropped', json.dumps(man['dropped_sealed']))


if __name__ == '__main__':
    main()
