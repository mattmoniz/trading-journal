#!/usr/bin/env python3
"""Volatility-filtered SHADOW forward paper log for GLOBEX_FLUSH & GRIND_UP
(docs/VOL_FILTERED_SHADOW_PREREG_20261214.md).

Reads resolved SHADOW/ACTIVE active_setups rows from PostgreSQL (>= 2026-12-14),
attaches strictly causal prior-close CBOE VIX / VIX9D / VXN metrics, and freezes
each trade once by setup_id with its filter pass/fail flag.

Zero live orders, zero edits to detectors or Sim1 server files.

Stages:
  log       nightly after ingest_cboe_iv.py: freeze newly resolved rows >= 2026-12-14
  dry       pre-forward wiring check (< 2026-12-14): prints counts & filter flags ONLY (no outcomes)
  counts    rewrite blind counts atomically into public/forward_shadow_counts.json['volFilteredShadowPaper']
  read      ONE pre-registered read (>= 40 filtered trades or >= 2027-03-31); logs FORWARD look first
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
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))

import noise_band_vix9d_forward as NBV9  # noqa: E402
import validate as QV                   # noqa: E402

FORWARD_FROM = '2026-12-14'
TARGET_FILTERED = 40
READ_BY = '2027-03-31'
MAX_IV_GAP_DAYS = 5
VXN_STOP_SHARE = 0.25

FAMILY = CLAIM = 'vol_filtered_shadow_forward_20261214'
PREREG = 'docs/VOL_FILTERED_SHADOW_PREREG_20261214.md'
IV_DIR = os.path.join(ROOT, 'scratch', 'iv')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_filtered_shadow_forward')
TRADES_PARQUET = os.path.join(OUT, 'trades.parquet')
META_JSON = os.path.join(OUT, 'meta.json')
READ_PATH = os.path.join(OUT, 'read.json')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

TRACKED_TYPES = ('GLOBEX_FLUSH_LONG', 'GLOBEX_FLUSH_SHORT', 'GRIND_UP_LONG')

CODE = (
    'scripts/edge_plan/vol_filtered_shadow_forward.py',
    'scripts/edge_plan/noise_band_vix9d_forward.py',
)
COUNT_KEYS = {
    'prereg', 'since', 'total_trades', 'filtered_trades',
    'globex_flush_total', 'globex_flush_calm',
    'grind_up_total', 'grind_up_vix_down',
    'waiting_iv', 'target_filtered', 'read_by', 'ready_for_read', 'read_done',
    'last_trade_date', 'iv_through', 'rule_sha', 'updated',
}
TRADE_COLS = [
    'setup_id', 'trade_date', 'arm', 'setup_type', 'origin_status', 'fired_at',
    'entry_price', 'stop_level', 'resolution', 'actual_pnl',
    'iv_prior_date', 'vix_prev', 'vix_ma20_prev', 'vix9d_prev', 'vxn_prev',
    'ratio_prev', 'med252_prev', 'regime', 'vix_down', 'pass_filter',
    'vxn_stop_pts', 'rule_sha',
]


def rule_sha():
    h = hashlib.sha256()
    for rel in CODE:
        with open(os.path.join(ROOT, rel), 'rb') as fh:
            h.update(fh.read())
    return h.hexdigest()[:16]


def load_dotenv(path=os.path.join(ROOT, '.env')):
    env = dict(os.environ)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as fh:
            for line in fh:
                s = line.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k, v = s.split('=', 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                env.setdefault(k, v)
    return env


def db_connect():
    env = load_dotenv()
    return psycopg2.connect(
        host=env.get('DB_HOST', 'localhost'),
        port=int(env.get('DB_PORT', '5432')),
        dbname=env.get('DB_NAME', 'trading_journal'),
        user=env.get('DB_USER', 'postgres'),
        password=env.get('DB_PASSWORD'),
    )


def load_iv_with_ma20(iv_dir=IV_DIR):
    """Pure: extend NBV9.load_iv_table with causal trailing 20-close VIX moving average."""
    iv = NBV9.load_iv_table(iv_dir).copy()
    iv['vix_ma20'] = iv['vix'].rolling(20, min_periods=10).mean().shift(1)
    return iv


def align_trades_causal_iv(raw_df, iv_df, max_gap_days=MAX_IV_GAP_DAYS):
    """Pure: attach strictly causal prior-close IV metrics and arm filter flags to resolved trades."""
    if not len(raw_df):
        return pd.DataFrame(columns=TRADE_COLS[:-1]), []

    df = raw_df.copy()
    df['trade_dt'] = pd.to_datetime(df['trade_date'])
    iv_sorted = iv_df.sort_values('iv_date').reset_index(drop=True)
    m = pd.merge_asof(
        df.sort_values(['trade_dt', 'setup_id']),
        iv_sorted,
        left_on='trade_dt',
        right_on='iv_date',
        allow_exact_matches=False,
    )
    gap_days = (m['trade_dt'] - m['iv_date']).dt.days
    iv_ok = (
        m['iv_date'].notna()
        & m['r9_med252'].notna()
        & m['vix_ma20'].notna()
        & m['vxn'].notna()
        & (m['vxn'] > 0)
        & (gap_days >= 1)
        & (gap_days <= max_gap_days)
    )

    waiting_ids = sorted(int(x) for x in m.loc[~iv_ok, 'setup_id'].tolist())
    ok = m.loc[iv_ok].copy()
    if not len(ok):
        return pd.DataFrame(columns=TRADE_COLS[:-1]), waiting_ids

    ok['regime'] = np.where(ok['r9'] > ok['r9_med252'], 'HIGH', 'LOW')
    ok['vix_down'] = (ok['vix'] < ok['vix_ma20']).astype(bool)
    ok['arm'] = np.where(ok['setup_type'] == 'GRIND_UP_LONG', 'grind_up_vix_down', 'globex_flush_calm')
    ok['pass_filter'] = np.where(
        ok['arm'] == 'grind_up_vix_down',
        ok['vix_down'],
        ok['regime'] == 'LOW',
    ).astype(bool)
    ok['vxn_stop_pts'] = np.where(
        ok['entry_price'].notna() & (ok['entry_price'] > 0),
        VXN_STOP_SHARE * ok['entry_price'].astype(float) * (ok['vxn'].astype(float) / 100.0) / np.sqrt(252.0),
        np.nan,
    )

    out = pd.DataFrame({
        'setup_id': ok['setup_id'].astype(int),
        'trade_date': ok['trade_dt'].dt.strftime('%Y-%m-%d'),
        'arm': ok['arm'].astype(str),
        'setup_type': ok['setup_type'].astype(str),
        'origin_status': ok['origin_status'].astype(str),
        'fired_at': ok['fired_at'].astype(str),
        'entry_price': pd.to_numeric(ok['entry_price'], errors='coerce'),
        'stop_level': pd.to_numeric(ok['stop_level'], errors='coerce'),
        'resolution': ok['resolution'].astype(str),
        'actual_pnl': pd.to_numeric(ok['actual_pnl'], errors='coerce'),
        'iv_prior_date': ok['iv_date'].dt.strftime('%Y-%m-%d'),
        'vix_prev': ok['vix'].astype(float),
        'vix_ma20_prev': ok['vix_ma20'].astype(float),
        'vix9d_prev': ok['vix9d'].astype(float),
        'vxn_prev': ok['vxn'].astype(float),
        'ratio_prev': ok['r9'].astype(float),
        'med252_prev': ok['r9_med252'].astype(float),
        'regime': ok['regime'].astype(str),
        'vix_down': ok['vix_down'].astype(bool),
        'pass_filter': ok['pass_filter'].astype(bool),
        'vxn_stop_pts': ok['vxn_stop_pts'].astype(float),
    })
    return out.reset_index(drop=True), waiting_ids


def dedupe_grind_up_first_per_day(raw_df):
    """Pure: keep all GLOBEX_FLUSH rows and only the first resolved GRIND_UP_LONG per trade_date."""
    if not len(raw_df):
        return raw_df
    is_gu = raw_df['setup_type'] == 'GRIND_UP_LONG'
    other = raw_df[~is_gu]
    gu = raw_df[is_gu].sort_values(['trade_date', 'fired_at', 'setup_id']).drop_duplicates('trade_date', keep='first')
    return pd.concat([other, gu], ignore_index=True).sort_values(['trade_date', 'fired_at', 'setup_id']).reset_index(drop=True)


def fetch_resolved_db_rows(start_date, end_date=None):
    sql = """
        SELECT id AS setup_id,
               trade_date::text AS trade_date,
               setup_type,
               origin_status,
               fired_at::text AS fired_at,
               entry_zone_low::float AS entry_price,
               stop_level::float AS stop_level,
               COALESCE(resolution, '') AS resolution,
               actual_pnl::float AS actual_pnl
        FROM active_setups
        WHERE setup_type = ANY(%s)
          AND status = 'RESOLVED'
          AND actual_pnl IS NOT NULL
          AND trade_date >= %s
    """
    params = [list(TRACKED_TYPES), start_date]
    if end_date is not None:
        sql += " AND trade_date <= %s"
        params.append(end_date)
    sql += " ORDER BY trade_date ASC, fired_at ASC, id ASC"
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(
        columns=['setup_id', 'trade_date', 'setup_type', 'origin_status', 'fired_at', 'entry_price', 'stop_level', 'resolution', 'actual_pnl']
    )
    return dedupe_grind_up_first_per_day(df)


def append_frozen(log_df, frozen_ids, ready_df, sha):
    """Pure: freeze each newly resolved setup_id once; existing frozen rows never rewrite."""
    have = set(int(x) for x in (frozen_ids or []))
    if len(ready_df):
        add = ready_df[~ready_df['setup_id'].isin(have)].copy()
    else:
        add = pd.DataFrame(columns=TRADE_COLS[:-1])
    if len(add):
        add['rule_sha'] = sha
        add = add[TRADE_COLS]
        new_ids = sorted(int(x) for x in add['setup_id'].tolist())
        out_df = pd.concat([log_df, add], ignore_index=True) if len(log_df) else add.reset_index(drop=True)
        out_ids = sorted(have | set(new_ids))
        n_new = len(new_ids)
    else:
        out_df = log_df
        out_ids = sorted(have)
        n_new = 0
    return out_df, out_ids, n_new


def read_store():
    log_df = pd.read_parquet(TRADES_PARQUET) if os.path.exists(TRADES_PARQUET) else pd.DataFrame(columns=TRADE_COLS)
    try:
        with open(META_JSON, 'r', encoding='utf-8') as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        meta = {}
    return log_df, meta


def atomic_write_store(log_df, meta):
    os.makedirs(OUT, exist_ok=True)
    tmp_pq = f'{TRADES_PARQUET}.{os.getpid()}.tmp'
    log_df.to_parquet(tmp_pq, index=False)
    os.replace(tmp_pq, TRADES_PARQUET)
    tmp_js = f'{META_JSON}.{os.getpid()}.tmp'
    with open(tmp_js, 'w', encoding='utf-8') as fh:
        json.dump(meta, fh, indent=1)
    os.replace(tmp_js, META_JSON)


def counts_block(log_df, meta, iv_through=None):
    """Blind counts only: no dollars, points, or win rates."""
    done = os.path.exists(READ_PATH)
    n_tot = int(len(log_df))
    gf = log_df[log_df['arm'] == 'globex_flush_calm'] if n_tot else log_df
    gu = log_df[log_df['arm'] == 'grind_up_vix_down'] if n_tot else log_df
    gf_pass = int(gf['pass_filter'].sum()) if len(gf) else 0
    gu_pass = int(gu['pass_filter'].sum()) if len(gu) else 0
    n_filt = gf_pass + gu_pass
    due = (n_filt >= TARGET_FILTERED or datetime.date.today().isoformat() >= READ_BY) and not done
    last_dt = str(log_df['trade_date'].max()) if n_tot else None
    return dict(
        prereg=PREREG,
        since=FORWARD_FROM,
        total_trades=n_tot,
        filtered_trades=n_filt,
        globex_flush_total=int(len(gf)),
        globex_flush_calm=gf_pass,
        grind_up_total=int(len(gu)),
        grind_up_vix_down=gu_pass,
        waiting_iv=int(len(meta.get('waiting_iv', []))),
        target_filtered=TARGET_FILTERED,
        read_by=READ_BY,
        ready_for_read=bool(due),
        read_done=bool(done),
        last_trade_date=last_dt,
        iv_through=iv_through if iv_through is not None else meta.get('iv_through'),
        rule_sha=rule_sha(),
        updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
    )


def write_counts(block, path=COUNTS_PATH):
    """Atomically merge ONLY volFilteredShadowPaper into public/forward_shadow_counts.json."""
    assert set(block) <= COUNT_KEYS, 'refused: non-count field in blind counts block'
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            cur = json.load(fh)
    except (OSError, ValueError):
        cur = {}
    cur['volFilteredShadowPaper'] = block
    tmp = f'{path}.vfs.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(cur, fh, indent=1)
    os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True)
    log_df, meta = read_store()
    iv_df = load_iv_with_ma20()
    iv_through = str(iv_df['iv_date'].max().date()) if len(iv_df) else None
    raw_df = fetch_resolved_db_rows(FORWARD_FROM)
    ready_df, waiting_ids = align_trades_causal_iv(raw_df, iv_df)
    log_df, new_ids, n_new = append_frozen(log_df, meta.get('frozen_ids', []), ready_df, rule_sha())
    still_waiting = sorted(set(waiting_ids) - set(new_ids))
    new_meta = dict(frozen_ids=new_ids, waiting_iv=still_waiting, iv_through=iv_through)
    atomic_write_store(log_df, new_meta)
    blk = counts_block(log_df, new_meta, iv_through=iv_through)
    write_counts(blk)
    print(f'Vol-filtered shadow log: IV through {iv_through}; +{n_new} newly frozen trade(s), waiting_iv={len(still_waiting)}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage(last_n=10):
    """Pre-forward wiring check (< 2026-12-14): prints counts and filter flags ONLY (zero outcomes)."""
    iv_df = load_iv_with_ma20()
    pre_end = (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    raw_df = fetch_resolved_db_rows('2026-10-15', pre_end)
    ready_df, waiting_ids = align_trades_causal_iv(raw_df, iv_df)
    gf = ready_df[ready_df['arm'] == 'globex_flush_calm']
    gu = ready_df[ready_df['arm'] == 'grind_up_vix_down']
    print(
        f'DRY pre-forward (<{FORWARD_FROM}): IV through {iv_df["iv_date"].max().date()}, '
        f'ready={len(ready_df)} (globex_flush={len(gf)}, calm_pass={int(gf["pass_filter"].sum())}; '
        f'grind_up={len(gu)}, vix_down_pass={int(gu["pass_filter"].sum())}), waiting_iv={len(waiting_ids)}'
    )
    for r in ready_df.tail(last_n).itertuples(index=False):
        print(
            f'  {r.trade_date} id={r.setup_id} {r.setup_type:20s} iv_prior={r.iv_prior_date} '
            f'regime={r.regime:4s} vix_down={str(r.vix_down):5s} pass_filter={str(r.pass_filter):5s} '
            f'vxn_stop={r.vxn_stop_pts:.1f}pt'
        )


def read_stats(log_df):
    """Pure: compute filtered vs unfiltered outcome summary per arm."""
    out = dict(total_trades=int(len(log_df)))
    for arm in ('globex_flush_calm', 'grind_up_vix_down'):
        sub = log_df[log_df['arm'] == arm] if len(log_df) else pd.DataFrame(columns=TRADE_COLS)
        filt = sub[sub['pass_filter']]
        unfilt_rej = sub[~sub['pass_filter']]

        def _sum(d):
            if not len(d):
                return dict(n=0, mean_usd=None, total_usd=0.0, wr_pct=None, hac_t=None)
            arr = d['actual_pnl'].to_numpy(float)
            t = float(QV.hac_mean_test(arr)['t']) if len(arr) >= 5 and np.std(arr) > 0 else 0.0
            return dict(
                n=int(len(arr)),
                mean_usd=round(float(np.mean(arr)), 2),
                total_usd=round(float(np.sum(arr)), 2),
                wr_pct=round(float((arr > 0).mean()) * 100.0, 1),
                hac_t=round(t, 2),
            )

        out[arm] = dict(all=_sum(sub), filtered=_sum(filt), rejected=_sum(unfilt_rej))
    return out


def read_stage():
    if os.path.exists(READ_PATH):
        sys.exit(f'refused: the one pre-registered read is already done ({READ_PATH})')
    log_df, meta = read_store()
    blk = counts_block(log_df, meta)
    if not blk['ready_for_read']:
        sys.exit(f"refused: {blk['filtered_trades']} filtered trades logged so far; read requires {TARGET_FILTERED} or {READ_BY}")
    lk = dict(
        family=FAMILY,
        dataWindow=f'FORWARD {FORWARD_FROM}.. resolved active_setups + causal prior CBOE VIX/VIX9D/VXN',
        kind='FORWARD',
        tests=2,
        script=CODE[0],
        prereg=PREREG,
        claimSlug=CLAIM,
        ref=f'{FAMILY}_read',
        label='Vol-filtered shadow forward read: GLOBEX_FLUSH calm nights + GRIND_UP VIX<20dMA',
        notes={'rule_sha': rule_sha(), 'filtered_trades': blk['filtered_trades']},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    res = read_stats(log_df)
    res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat())
    tmp_r = f'{READ_PATH}.{os.getpid()}.tmp'
    with open(tmp_r, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=1)
    os.replace(tmp_r, READ_PATH)
    print(json.dumps(res, indent=1))
    write_counts(counts_block(log_df, meta))


def counts_stage():
    log_df, meta = read_store()
    b = counts_block(log_df, meta)
    write_counts(b)
    print(json.dumps(b, indent=1))


def selftest():
    ok = []

    def chk(nm, cond):
        ok.append(bool(cond))
        print(('ok   ' if cond else 'FAIL ') + nm)

    iv_dates = pd.bdate_range('2026-01-02', periods=100)
    vix_vals = np.concatenate([np.full(80, 20.0), np.linspace(20.0, 15.0, 20)])
    ratios = np.concatenate([np.full(80, 0.95), np.full(20, 0.85)])
    iv_df = pd.DataFrame({
        'iv_date': iv_dates,
        'vix': vix_vals,
        'vix9d': vix_vals * ratios,
        'vxn': np.full(100, 24.0),
        'r9': ratios,
    })
    iv_df['r9_med252'] = iv_df['r9'].rolling(252, min_periods=60).median().shift(1)
    iv_df['vix_ma20'] = iv_df['vix'].rolling(20, min_periods=10).mean().shift(1)

    d_last = iv_dates[-1]
    d_next = (d_last + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    d_stale = (d_last + pd.Timedelta(days=MAX_IV_GAP_DAYS + 2)).strftime('%Y-%m-%d')

    raw = pd.DataFrame([
        {'setup_id': 1, 'trade_date': d_next, 'setup_type': 'GLOBEX_FLUSH_SHORT', 'origin_status': 'SHADOW', 'fired_at': f'{d_next} 02:00:00', 'entry_price': 20000.0, 'stop_level': 20100.0, 'resolution': 'TARGET_HIT', 'actual_pnl': 120.0},
        {'setup_id': 2, 'trade_date': d_next, 'setup_type': 'GRIND_UP_LONG', 'origin_status': 'SHADOW', 'fired_at': f'{d_next} 10:30:00', 'entry_price': 20000.0, 'stop_level': 19900.0, 'resolution': 'TIME_EXPIRED', 'actual_pnl': 80.0},
        {'setup_id': 3, 'trade_date': d_next, 'setup_type': 'GRIND_UP_LONG', 'origin_status': 'SHADOW', 'fired_at': f'{d_next} 13:00:00', 'entry_price': 20050.0, 'stop_level': 19950.0, 'resolution': 'STOP_HIT', 'actual_pnl': -100.0},
        {'setup_id': 4, 'trade_date': d_stale, 'setup_type': 'GLOBEX_FLUSH_LONG', 'origin_status': 'SHADOW', 'fired_at': f'{d_stale} 02:00:00', 'entry_price': 20000.0, 'stop_level': 19900.0, 'resolution': 'TARGET_HIT', 'actual_pnl': 50.0},
    ])

    deduped = dedupe_grind_up_first_per_day(raw)
    chk('GRIND_UP keeps first resolved trade per day only', list(deduped['setup_id']) == [1, 2, 4])

    ready, waiting = align_trades_causal_iv(deduped, iv_df)
    chk('stale IV routed to waiting_iv', waiting == [4] and len(ready) == 2)
    r_gf = ready[ready['setup_id'] == 1].iloc[0]
    r_gu = ready[ready['setup_id'] == 2].iloc[0]
    chk('strict prior iv_date < trade_date', r_gf['iv_prior_date'] < r_gf['trade_date'])
    chk('calm ratio passes globex_flush_calm filter', bool(r_gf['pass_filter']) is True and r_gf['regime'] == 'LOW')
    chk('falling VIX passes grind_up_vix_down filter', bool(r_gu['pass_filter']) is True and bool(r_gu['vix_down']) is True)
    exp_stop = VXN_STOP_SHARE * 20000.0 * 0.24 / np.sqrt(252.0)
    chk('vxn_stop_pts formula exact', abs(float(r_gu['vxn_stop_pts']) - exp_stop) < 1e-6)

    # Freeze-at-first-insert immutability
    l1, ids1, n1 = append_frozen(pd.DataFrame(columns=TRADE_COLS), [], ready, 'sha1')
    l2, ids2, n2 = append_frozen(l1, ids1, ready.assign(actual_pnl=-999.0), 'sha2')
    chk('freeze-at-first-insert keeps original pnl untouched', n1 == 2 and n2 == 0 and ids2 == [1, 2] and float(l2.loc[l2['setup_id'] == 1, 'actual_pnl'].iloc[0]) == 120.0)

    # Blind counts check
    blk = counts_block(l1, {'waiting_iv': waiting}, iv_through=str(d_last.date()))
    chk('blind counts keys match whitelist cleanly', set(blk) <= COUNT_KEYS and blk['globex_flush_calm'] == 1 and blk['grind_up_vix_down'] == 1 and blk['waiting_iv'] == 1)
    try:
        write_counts({'actual_pnl': 10.0}, path=os.devnull)
        chk('outcome field in blind counts rejected', False)
    except AssertionError:
        chk('outcome field in blind counts rejected', True)

    rs = read_stats(l1)
    chk('read_stats per-arm filtered means exact', rs['globex_flush_calm']['filtered']['mean_usd'] == 120.0 and rs['grind_up_vix_down']['filtered']['mean_usd'] == 80.0)

    print(f'{sum(ok)} of {len(ok)} pass')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'log': log_stage, 'dry': dry_stage, 'counts': counts_stage, 'read': read_stage, 'selftest': selftest}.get(
        cmd, lambda: sys.exit(__doc__)
    )()
