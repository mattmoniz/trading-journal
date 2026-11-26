#!/usr/bin/env python3
"""AMT tell bar-speed skip -- forward SHADOW log (prereg docs/TELL_BAR_SPEED_SKIP_FORWARD_PREREG_20261126.md).

User go 2026-11-26 ("Yes it should"). LOG ONLY: places no order and changes nothing about the live tell.

For every Sim1 tell fire (amt_tell_trades, bar_rule='split', book='V1', trade_date >= FORWARD_START) it records
whether the frozen J107 PRIMARY rule (dur_z <= -1.5 AND dur_accel_3 < 0 at the signal bar's close) WOULD have
skipped it. Features come from the shared J107 functions (hr-022): bar_duration_features.compute_features_for_events
and evaluate_stress_gate. The tagger reads NO outcome column; counts only go to public/forward_shadow_counts.json
(key tellBarSpeed). The single read (--read) logs one FORWARD look before joining outcomes.

Usage:
  scripts/msm/guard.sh 1200 scratch/.venv/bin/python -W ignore scripts/amt_tell_live/bar_speed_shadow_tag.py --nightly
  scripts/msm/guard.sh 1200 scratch/.venv/bin/python -W ignore scripts/amt_tell_live/bar_speed_shadow_tag.py --read   (refuses before the trigger)
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm'), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bar_duration_features as BDF  # noqa: E402
import engine_b_ml as EB  # noqa: E402

PREREG = 'docs/TELL_BAR_SPEED_SKIP_FORWARD_PREREG_20261126.md'
FORWARD_START = '2026-11-27'
READ_TARGET_FLAGGED = 40
READ_CAP_DATE = '2027-09-30'
LOOK_FAMILY = 'tell_bar_speed_forward_20261126'
CODE_VERSION = 'tell_bar_speed_v1_20261126'
# Frozen rule = J107 P2 PRIMARY_G_FAST15_ACCEL3, applied to the tell (not fades-only).
GATE_PARAMS = {'speed_col': 'dur_z', 'k_fast': 1.5, 'accel_mode': 'accel3_lt_0', 'bp_mode': 'none', 'fades_only': False}
TAGS_PATH = os.path.join(ROOT, 'scratch', 'amt_tell_live', 'bar_speed_tags.jsonl')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
BARS_DIR = os.path.join(ROOT, 'scratch', 'amt_tell_live')
CACHE_DIR = os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_dur_session_cache')


def connect():
    e = EB.load_env()
    return psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)),
                            dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])


def load_tell_fires(conn, since=FORWARD_START):
    """Tell fires of the Sim1 book. Deliberately selects NO outcome column (blind)."""
    q = """SELECT id, trade_date::text AS trade_date, sig_idx, direction
           FROM amt_tell_trades
           WHERE bar_rule = 'split' AND book = 'V1' AND trade_date >= %s
           ORDER BY trade_date, sig_idx, id"""
    return pd.read_sql(q, conn, params=[since])


def load_tags(path=TAGS_PATH):
    out = {}
    if os.path.exists(path):
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    r = json.loads(line)
                    out[int(r['tell_id'])] = r
    return out


def signal_bar_end_sec(d_str, sig_idx, bars_dir=BARS_DIR):
    """End second (since 18:00 ET session open) of the signal bar in the live split bar file; None if unavailable."""
    p = os.path.join(bars_dir, f'{d_str}.split.bars.tsv')
    if not os.path.exists(p):
        return None
    arr = np.loadtxt(p, delimiter='\t', ndmin=2)
    if sig_idx is None or sig_idx < 0 or sig_idx >= len(arr):
        return None
    return float(arr[int(sig_idx), 2])


def tag_fires(fires, session_dates, bars_dir=BARS_DIR, cache_dir=CACHE_DIR):
    """Pure-ish: compute features at each fire's signal-bar close and the frozen skip flag. Returns list of tag dicts."""
    if fires.empty:
        return []
    ev = fires.copy()
    ev['eff_session_date'] = ev['trade_date'].astype(str)
    ev['t_dec_sec'] = [signal_bar_end_sec(d, s, bars_dir) for d, s in zip(ev['eff_session_date'], ev['sig_idx'])]
    ok = ev['t_dec_sec'].notna()
    tags = []
    feats = pd.DataFrame()
    if ok.any():
        feats = BDF.compute_features_for_events(
            ev.loc[ok, ['id', 'eff_session_date', 't_dec_sec']].reset_index(drop=True),
            session_dates=session_dates, cache_dir=cache_dir, strict_less_than_bar_end=False, id_col='id')
    merged = ev.merge(feats[['id', 'dur_z', 'dur_accel_3']] if len(feats) else pd.DataFrame(columns=['id', 'dur_z', 'dur_accel_3']),
                      on='id', how='left')
    flags = BDF.evaluate_stress_gate(merged, params=GATE_PARAMS)
    now = dt.datetime.now().isoformat(timespec='seconds')
    for (_, r), f in zip(merged.iterrows(), flags):
        z = r.get('dur_z')
        a = r.get('dur_accel_3')
        tags.append({
            'tell_id': int(r['id']),
            'trade_date': str(r['trade_date']),
            'direction': int(r['direction']),
            'sig_idx': int(r['sig_idx']),
            't_dec_sec': None if pd.isna(r['t_dec_sec']) else float(r['t_dec_sec']),
            'dur_z': None if pd.isna(z) else round(float(z), 4),
            'dur_accel_3': None if pd.isna(a) else round(float(a), 4),
            'would_skip': bool(f),
            'status': 'TAGGED' if not pd.isna(r['t_dec_sec']) and not pd.isna(z) and not pd.isna(a) else 'NO_FEATURES',
            'code_version': CODE_VERSION,
            'computed_at': now,
        })
    return tags


def write_counts(tags, counts_path=COUNTS_PATH):
    """Counts only (blind): no P&L, no feature values."""
    rows = list(tags.values())
    tagged = [r for r in rows if r['status'] == 'TAGGED']
    flagged = [r for r in tagged if r['would_skip']]
    block = {
        'prereg': PREREG,
        'since': FORWARD_START,
        'fires': len(rows),
        'tagged': len(tagged),
        'flagged': len(flagged),
        'no_features': len(rows) - len(tagged),
        'sessions': len({r['trade_date'] for r in rows}),
        'target_flagged': READ_TARGET_FLAGGED,
        'cap_date': READ_CAP_DATE,
        'ready_for_read': len(flagged) >= READ_TARGET_FLAGGED or dt.date.today().isoformat() >= READ_CAP_DATE,
        'updated': dt.datetime.now().isoformat(timespec='seconds'),
    }
    try:
        with open(counts_path) as fh:
            allc = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        allc = {}
    allc['tellBarSpeed'] = block
    tmp = counts_path + '.tmp'
    with open(tmp, 'w') as fh:
        json.dump(allc, fh, indent=2)
    os.replace(tmp, counts_path)
    return block


def run_nightly():
    conn = connect()
    try:
        fires = load_tell_fires(conn)
    finally:
        conn.close()
    have = load_tags()
    todo = fires[~fires['id'].astype(int).isin(set(have))]
    # Retry earlier NO_FEATURES rows too (e.g. bar file landed late); TAGGED rows are never recomputed (frozen).
    retry_ids = {k for k, v in have.items() if v['status'] == 'NO_FEATURES'}
    todo = pd.concat([todo, fires[fires['id'].astype(int).isin(retry_ids)]]).drop_duplicates('id')
    if len(todo):
        first = (pd.Timestamp(todo['trade_date'].min()) - pd.Timedelta(days=60)).strftime('%Y-%m-%d')
        sess = BDF._discover_trading_dates(first, todo['trade_date'].max())
        for t in tag_fires(todo, sess):
            have[t['tell_id']] = t
        os.makedirs(os.path.dirname(TAGS_PATH), exist_ok=True)
        tmp = TAGS_PATH + '.tmp'
        with open(tmp, 'w') as fh:
            for k in sorted(have):
                fh.write(json.dumps(have[k]) + '\n')
        os.replace(tmp, TAGS_PATH)
    block = write_counts(have)
    print(f"tell_bar_speed: fires={block['fires']} tagged={block['tagged']} flagged={block['flagged']} "
          f"no_features={block['no_features']} sessions={block['sessions']} target={READ_TARGET_FLAGGED} ready={block['ready_for_read']}")


def run_read():
    tags = load_tags()
    flagged = [r for r in tags.values() if r['status'] == 'TAGGED' and r['would_skip']]
    if not (len(flagged) >= READ_TARGET_FLAGGED or dt.date.today().isoformat() >= READ_CAP_DATE):
        print(f'tell_bar_speed: NOT READY ({len(flagged)}/{READ_TARGET_FLAGGED} flagged, cap {READ_CAP_DATE}); refusing to read outcomes.')
        return 2
    dates = sorted({r['trade_date'] for r in tags.values()})
    payload = {'family': LOOK_FAMILY, 'dataWindow': f'tell V1 split {dates[0]}..{dates[-1]} ({len(tags)} fires)',
               'kind': 'FORWARD', 'tests': 1, 'label': 'tell bar-speed skip forward read',
               'script': 'scripts/amt_tell_live/bar_speed_shadow_tag.py', 'prereg': PREREG}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], capture_output=True, text=True)
    if r.returncode != 0:
        print('tell_bar_speed: look logging FAILED, not reading outcomes:', r.stderr.strip())
        return 1
    print('look logged:', r.stdout.strip())
    conn = connect()
    try:
        ids = [int(k) for k in tags]
        out = pd.read_sql('SELECT id, trade_date::text AS trade_date, net_dollars::float AS net FROM amt_tell_trades WHERE id = ANY(%s) AND status = %s',
                          conn, params=[ids, 'CLOSED'])
    finally:
        conn.close()
    t = pd.DataFrame(list(tags.values())).rename(columns={'tell_id': 'id'})
    df = out.merge(t[['id', 'would_skip', 'status']], on='id')
    df = df[df['status'] == 'TAGGED']
    fl = df[df['would_skip']]
    gain_by_day = (-fl.groupby('trade_date')['net'].sum()).reindex(sorted(df['trade_date'].unique()), fill_value=0.0)
    rng = np.random.default_rng(20261126)
    v = gain_by_day.values
    boots = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(10000)]) if len(v) else np.zeros(1)
    p_one = float((boots <= 0).mean())
    half = sorted(df['trade_date'].unique())
    mid = half[len(half) // 2] if half else ''
    h1 = float(-fl[fl['trade_date'] < mid]['net'].sum())
    h2 = float(-fl[fl['trade_date'] >= mid]['net'].sum())
    sd = float(fl['net'].std(ddof=1)) if len(fl) > 1 else float('nan')
    mde = 2.49 * sd / np.sqrt(max(len(fl), 1))   # one-sided alpha 0.10 + 80% power, per-fire mean
    passed = fl['net'].sum() < 0 and p_one < 0.10 and h1 > 0 and h2 > 0
    res = {'flagged': int(len(fl)), 'tagged': int(len(df)), 'flagged_net': round(float(fl['net'].sum()), 2),
           'skip_gain': round(float(-fl['net'].sum()), 2), 'p_one_sided_dayblock': round(p_one, 4),
           'half1_gain': round(h1, 2), 'half2_gain': round(h2, 2), 'mde_per_fire': round(mde, 2),
           'explore_effect_per_fire': -19.86, 'verdict': 'PASS' if passed else 'NOT SHOWN'}
    print(json.dumps(res, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--nightly', action='store_true')
    ap.add_argument('--read', action='store_true')
    a = ap.parse_args()
    if a.read:
        sys.exit(run_read())
    run_nightly()


if __name__ == '__main__':
    main()
