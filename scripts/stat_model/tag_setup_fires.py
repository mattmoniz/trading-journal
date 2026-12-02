"""Watch-only tagger, step 3: nightly after forward_size_t5a (docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md; register row 240).
NO ORDERS, NO GATING, NO SIZING, NO OUTCOMES READ.
Reads active_setups fires since TAG_START (2026-12-02) with origin_status IN ('ACTIVE', 'SHADOW') and is_cluster_primary IS TRUE.
Setup side is derived solely from stored price geometry (t1_level > stop_level => +1, t1_level < stop_level => -1; never parses setup_type, cv-083/084).
Attaches the latest NQ v3 event with decision_ts <= date_trunc('minute', fired_at) (cv-010/118), plus its T5A forecast and pct60.
Upserts v3/forward/setup_fire_tags.parquet by active_setups.id (cv-023) and writes COUNTS-ONLY v3/forward/setup_fire_tags_summary.json.
--replay START END writes v3/forward/setup_fire_tags_replay.parquet (and prints counts-only summary).
Usage: scratch/.venv/bin/python scripts/stat_model/tag_setup_fires.py [--replay START END]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v3 as V3  # noqa: E402
import forward_shadow as FS2  # noqa: E402
import forward_shadow_v3 as FSV3  # noqa: E402
V = V3.V

FWD = FSV3.FWD
TAG_START = '2026-12-02'
MAX_AGE_MIN = 120.0
ET = 'America/New_York'


def db_connect():
    return psycopg2.connect(
        host=os.environ.get('PGHOST', 'localhost'),
        port=int(os.environ.get('PGPORT', 5432)),
        database=os.environ.get('PGDATABASE', 'trading_journal'),
        user=os.environ.get('PGUSER', 'gemini_readonly'),
        password=os.environ.get('PGPASSWORD', 'gemini_ro_2026'),
    )


def fetch_fires(start_date, end_date):
    """Outcome-blind read of active_setups fires (never selects actual_pnl, exit price, or RESOLVED outcomes)."""
    sql = """
        SELECT id, trade_date::text AS trade_date, fired_at, setup_type, origin_status,
               COALESCE(bet_class, 'UNCLASSIFIED') AS bet_class,
               stop_level::float AS stop_level, t1_level::float AS t1_level
        FROM active_setups
        WHERE trade_date BETWEEN %s AND %s
          AND origin_status IN ('ACTIVE', 'SHADOW')
          AND is_cluster_primary IS TRUE
        ORDER BY fired_at, id
    """
    with db_connect() as conn:
        df = pd.read_sql_query(sql, conn, params=(start_date, end_date))
    return df


def load_nq_streams(live):
    if live:
        v3_p = os.path.join(FWD, 'NQ_forward_log.parquet')
        t5a_p = os.path.join(FWD, 'NQ_t5a_forecast.parquet')
        v3_df = pd.read_parquet(v3_p) if os.path.exists(v3_p) else pd.DataFrame()
        t5a_df = pd.read_parquet(t5a_p) if os.path.exists(t5a_p) else pd.DataFrame()
    else:
        v3_p = os.path.join(FWD, 'NQ_replay_log.parquet')
        if os.path.exists(v3_p):
            v3_df = pd.read_parquet(v3_p)
        else:
            p_full = os.path.join(V3.OUT, 'v3_preds_NQ_describe_full.parquet')
            v3_df = pd.read_parquet(p_full) if os.path.exists(p_full) else pd.DataFrame()
            if len(v3_df) and 'fold' in v3_df.columns and 'window' not in v3_df.columns:
                v3_df = v3_df.rename(columns={'fold': 'window'})
        t5a_p = os.path.join(FWD, 'NQ_t5a_forecast_replay.parquet')
        t5a_df = pd.read_parquet(t5a_p) if os.path.exists(t5a_p) else pd.DataFrame()
    return v3_df, t5a_df


def build_tags(fires, v3_df, t5a_df):
    if not len(fires):
        return pd.DataFrame(columns=[
            'id', 'trade_date', 'fired_at', 'fired_floor_utc', 'session', 'setup_type',
            'origin_status', 'bet_class', 'setup_side', 'event_decision_ts', 'age_min',
            's', 'thr', 's_over_thr', 'v3_side', 'v3_agree', 'v3_window',
            'forecast', 'pct60', 't5a_window', 'missing_reason',
        ])
    f = fires.copy()
    f['fired_at_et'] = pd.to_datetime(f['fired_at']).dt.tz_localize(ET, ambiguous='infer', nonexistent='shift_forward')
    f['fired_floor_utc'] = f['fired_at_et'].dt.floor('min').dt.tz_convert('UTC').dt.as_unit('us')
    hm = f['fired_at_et'].dt.hour * 60 + f['fired_at_et'].dt.minute
    f['session'] = np.where((hm >= 570) & (hm < 960), 'RTH', 'GLOBEX')
    f['setup_side'] = np.where(
        f['t1_level'].notna() & f['stop_level'].notna() & (f['t1_level'] != f['stop_level']),
        np.where(f['t1_level'] > f['stop_level'], 1.0, -1.0),
        np.nan,
    )
    f = f.sort_values(['fired_floor_utc', 'id']).reset_index(drop=True)

    if len(v3_df):
        v = v3_df.copy()
        v['decision_ts'] = pd.to_datetime(v['decision_ts'], utc=True).dt.as_unit('us')
        v = v.sort_values('decision_ts').drop_duplicates('decision_ts', keep='last')
        keep_v = ['decision_ts', 's', 'thr'] + [c for c in ('side', 'window', 'short_session', 'low_label_cover') if c in v.columns]
        m = pd.merge_asof(
            f, v[keep_v].rename(columns={'decision_ts': 'event_decision_ts', 'side': 'v3_side_raw', 'window': 'v3_window'}),
            left_on='fired_floor_utc', right_on='event_decision_ts',
            direction='backward', allow_exact_matches=True,
        )
    else:
        m = f.copy()
        m['event_decision_ts'] = pd.Series(pd.NaT, index=m.index, dtype='datetime64[us, UTC]')
        m['s'] = np.nan
        m['thr'] = np.nan
        m['v3_side_raw'] = np.nan
        m['v3_window'] = None

    m['event_decision_ts'] = pd.to_datetime(m['event_decision_ts'], utc=True).dt.as_unit('us')
    if len(t5a_df):
        t = t5a_df.copy()
        t['decision_ts'] = pd.to_datetime(t['decision_ts'], utc=True).dt.as_unit('us')
        t = t.sort_values('decision_ts').drop_duplicates('decision_ts', keep='last')
        t_cols = ['decision_ts', 'forecast', 'pct60', 't5a_window'] + [c for c in ('short_session', 'forecast_reason') if c in t.columns]
        m = m.merge(
            t[t_cols].rename(columns={'decision_ts': 'event_decision_ts', 'short_session': 't5a_short_session'}),
            on='event_decision_ts', how='left',
        )
    else:
        m['forecast'] = np.nan
        m['pct60'] = np.nan
        m['t5a_window'] = None
        m['t5a_short_session'] = False
        m['forecast_reason'] = None

    m['age_min'] = (m['fired_floor_utc'] - m['event_decision_ts']).dt.total_seconds() / 60.0
    no_ev = m['event_decision_ts'].isna() | (m['age_min'] > MAX_AGE_MIN)

    # Clear stale (>120m) event fields so no stale event is ever treated as a tag
    for c in ('s', 'thr', 'v3_window', 'forecast', 'pct60', 't5a_window', 'forecast_reason'):
        if c in m.columns:
            m.loc[no_ev, c] = np.nan if m[c].dtype.kind in 'fi' else None
    if 'v3_side_raw' in m.columns:
        m.loc[no_ev, 'v3_side_raw'] = np.nan

    m['s_over_thr'] = np.where(np.isfinite(m['s']) & np.isfinite(m['thr']) & (m['thr'] > 0), np.abs(m['s']) / m['thr'], np.nan)
    m['v3_side'] = np.where(np.isfinite(m['s']), np.where(m['s'] >= 0, 1.0, -1.0), np.nan)
    both_sides = np.isfinite(m['v3_side']) & np.isfinite(m['setup_side'])
    m['v3_agree'] = pd.Series(np.where(both_sides, m['v3_side'] == m['setup_side'], pd.NA), dtype='boolean')

    short_flag = m.get('short_session', pd.Series(False, index=m.index)).fillna(False).astype(bool) | m.get('t5a_short_session', pd.Series(False, index=m.index)).fillna(False).astype(bool)
    low_cov = m.get('low_label_cover', pd.Series(False, index=m.index)).fillna(False).astype(bool)
    fc_reason = m.get('forecast_reason', pd.Series(None, index=m.index))
    hm_ev = m['event_decision_ts'].dt.tz_convert(ET).dt.hour * 60 + m['event_decision_ts'].dt.tz_convert(ET).dt.minute
    is_struct = (fc_reason == 'structural') | (fc_reason.isna() & (((hm_ev >= 900) & (hm_ev < 1020)) | ((hm_ev >= 1080) & (hm_ev < 1110))))
    no_fc = (~no_ev) & (~np.isfinite(m['forecast']))
    m['missing_reason'] = np.where(
        no_ev, 'no_event_120min',
        np.where(no_fc & is_struct, 'structural',
                 np.where(no_fc & (short_flag | low_cov), 'data_health',
                          np.where(no_fc, 'data', None))),
    )

    out_cols = [
        'id', 'trade_date', 'fired_at', 'fired_floor_utc', 'session', 'setup_type',
        'origin_status', 'bet_class', 'setup_side', 'event_decision_ts', 'age_min',
        's', 'thr', 's_over_thr', 'v3_side', 'v3_agree', 'v3_window',
        'forecast', 'pct60', 't5a_window', 'missing_reason',
    ]
    return m[out_cols].sort_values(['fired_at', 'id']).reset_index(drop=True)


def summarise(df, start_date, end_date, live=True):
    n = int(len(df))
    tagged = df[df['missing_reason'].isna()] if n else df
    nt = int(len(tagged))
    elig = df[df['missing_reason'] != 'structural'] if n else df
    n_elig = int(len(elig))

    def grp_counts(col):
        if not n:
            return {}
        out = {}
        for k, g in df.groupby(col, dropna=False):
            gt = g[g['missing_reason'].isna()]
            ge = g[g['missing_reason'] != 'structural']
            out[str(k)] = {'fires': int(len(g)), 'eligible_fires': int(len(ge)), 'tagged': int(len(gt)),
                           'tagged_share': round(len(gt) / len(ge), 4) if len(ge) else None}
        return out

    ag = tagged['v3_agree'].dropna() if nt else pd.Series(dtype=bool)
    p60 = tagged['pct60'].dropna() if nt else pd.Series(dtype=float)
    return {
        'generated_at': pd.Timestamp.now(tz=ET).isoformat(timespec='seconds'),
        'tag_start': TAG_START,
        'window': [start_date, end_date],
        'fires': n,
        'eligible_fires': n_elig,
        'tagged': nt,
        'tagged_share': round(nt / n_elig, 4) if n_elig else None,
        'tagged_share_all': round(nt / n, 4) if n else None,
        'missing_reasons': {str(k): int(v) for k, v in df['missing_reason'].dropna().value_counts().items()} if n else {},
        'by_session': grp_counts('session'),
        'by_origin_status': grp_counts('origin_status'),
        'by_setup_family': grp_counts('bet_class'),
        'agree_share': {'n': int(len(ag)), 'agree': int(ag.sum()), 'share': round(float(ag.mean()), 4) if len(ag) else None},
        'pct60_halves': {'top_half': int((p60 >= 0.5).sum()), 'bottom_half': int((p60 < 0.5).sum())},
        'data_warnings': FS2.data_health() if live else [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--replay', nargs=2, metavar=('START', 'END'))
    a = ap.parse_args()
    os.makedirs(FWD, exist_ok=True)
    if a.replay:
        start_d, end_d = a.replay[0], a.replay[1]
        fires = fetch_fires(start_d, end_d)
        v3_df, t5a_df = load_nq_streams(live=False)
        tags = build_tags(fires, v3_df, t5a_df)
        out_p = os.path.join(FWD, 'setup_fire_tags_replay.parquet')
        assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
        V.LB.store.atomic_write(out_p, lambda t: tags.to_parquet(t, index=False))
        print(json.dumps(summarise(tags, start_d, end_d, live=False), default=str))
        return

    end_d = (pd.Timestamp.now(tz=ET).tz_localize(None).normalize() - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    if end_d < TAG_START:
        out_p = os.path.join(FWD, 'setup_fire_tags.parquet')
        empty = build_tags(pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
        if not os.path.exists(out_p):
            assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
            V.LB.store.atomic_write(out_p, lambda t: empty.to_parquet(t, index=False))
        S = summarise(empty, TAG_START, end_d, live=True)
        sum_p = os.path.join(FWD, 'setup_fire_tags_summary.json')
        assert not os.path.islink(sum_p), f'refusing to write through symlink: {sum_p}'
        with open(sum_p + '.tmp', 'w') as fh:
            json.dump(S, fh, indent=1, default=str)
        os.replace(sum_p + '.tmp', sum_p)
        print(json.dumps({k: S[k] for k in ('fires', 'tagged', 'tagged_share', 'data_warnings')}, default=str))
        return

    fires = fetch_fires(TAG_START, end_d)
    v3_df, t5a_df = load_nq_streams(live=True)
    new_tags = build_tags(fires, v3_df, t5a_df)
    out_p = os.path.join(FWD, 'setup_fire_tags.parquet')
    if os.path.exists(out_p):
        prev = pd.read_parquet(out_p)
        all_tags = pd.concat([prev, new_tags], ignore_index=True).drop_duplicates('id', keep='last')
        all_tags = all_tags.sort_values(['fired_at', 'id']).reset_index(drop=True)
    else:
        all_tags = new_tags
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    V.LB.store.atomic_write(out_p, lambda t: all_tags.to_parquet(t, index=False))
    S = summarise(all_tags, TAG_START, end_d, live=True)
    sum_p = os.path.join(FWD, 'setup_fire_tags_summary.json')
    assert not os.path.islink(sum_p), f'refusing to write through symlink: {sum_p}'
    with open(sum_p + '.tmp', 'w') as fh:
        json.dump(S, fh, indent=1, default=str)
    os.replace(sum_p + '.tmp', sum_p)
    print(json.dumps({k: S[k] for k, _ in [('fires', 0), ('tagged', 0), ('tagged_share', 0), ('data_warnings', 0)]}, default=str))


if __name__ == '__main__':
    main()
