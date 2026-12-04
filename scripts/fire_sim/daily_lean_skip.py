"""Tournament challenger B6 (docs/SHADOW_TOURNAMENT_PREREG_20261125.md Amendment 6, 2026-12-04; user 'Ok build it'): B0 + skip every fire whose
direction is AGAINST the current bigger-picture daily lean (row 238's model, replicated on never-scored 2013-19 in row 279, look 837).
Lean at a fire = s_lean of the latest NQ 4-hour block whose decision time is at or before the fire (strictly causal), and no older than
`max_age_hours` (a weekend / data gap gives no lean = never skip). Sources, one model (window 2026, trained through 2025-12-13):
  replay  scratch/stat_model/htf_dir/preds_NQ.parquet (walk-forward OOS, fold 2026; rows before the forward log's first block)
  forward scratch/stat_model/htf_dir/forward/NQ_forward_log.parquet (nightly; a day's blocks land the next night, so a day's B6 result
          is final one night later; the tournament recomputes every night).
Fire direction = fire_sim's explicit `direction` (LONG / SHORT), never parsed from the setup name (cv-083 / cv-084); unknown = never skip."""
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PREDS = os.path.join(ROOT, 'scratch', 'stat_model', 'htf_dir', 'preds_NQ.parquet')
FWD = os.path.join(ROOT, 'scratch', 'stat_model', 'htf_dir', 'forward', 'NQ_forward_log.parquet')
OUTCOMES = os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
MAX_AGE_HOURS = 5.0


def lean_series(preds_path=PREDS, fwd_path=FWD):
    """(decision_ts UTC, s_lean) of every NQ block, replay rows then forward rows, sorted; one model throughout."""
    parts = []
    f = None
    if os.path.exists(fwd_path):
        f = pd.read_parquet(fwd_path, columns=['decision_ts', 's_lean'])
        f['decision_ts'] = pd.to_datetime(f.decision_ts, utc=True)
    if os.path.exists(preds_path):
        p = pd.read_parquet(preds_path, columns=['decision_ts', 's_lean', 'fold'])
        p['decision_ts'] = pd.to_datetime(p.decision_ts, utc=True)
        if f is not None and len(f):
            p = p[p.decision_ts < f.decision_ts.min()]
        parts.append(p[['decision_ts', 's_lean']])
    if f is not None:
        parts.append(f)
    if not parts:
        return pd.DataFrame({'decision_ts': pd.Series([], dtype='datetime64[ns, UTC]'), 's_lean': []})
    s = pd.concat(parts, ignore_index=True).dropna().sort_values('decision_ts', kind='mergesort')
    return s.drop_duplicates('decision_ts', keep='last').reset_index(drop=True)


def fire_directions(df, outcomes_path=OUTCOMES):
    if 'direction' in df.columns:
        return df['direction'].astype(str).str.upper().values
    o = pd.read_parquet(outcomes_path, columns=['id', 'direction']).drop_duplicates('id', keep='last')
    return df[['id']].merge(o, on='id', how='left')['direction'].astype(str).str.upper().values


def lean_at_fires(df, lean=None, max_age_hours=MAX_AGE_HOURS):
    """s_lean known at each fire (NaN when none within max_age_hours). Causal: block decision_ts <= fired_ts."""
    lean = lean_series() if lean is None else lean
    t = pd.to_datetime(df['fired_ts'], utc=True)
    q = pd.DataFrame({'t': t.values, 'i': np.arange(len(df))}).sort_values('t')
    q['t'] = pd.to_datetime(q.t, utc=True)
    m = pd.merge_asof(q, lean.rename(columns={'decision_ts': 'lean_ts'}), left_on='t', right_on='lean_ts', direction='backward')
    age_h = (m['t'] - m['lean_ts']).dt.total_seconds() / 3600.0
    s = np.where((age_h >= 0) & (age_h <= max_age_hours), m.s_lean, np.nan)
    out = np.full(len(df), np.nan)
    out[m.i.to_numpy()] = s
    return out


def skip_ids(df, cfg=None, lean=None):
    """Fire ids to skip: direction against sign(s_lean). No lean / unknown direction / s_lean 0 = keep."""
    cfg = cfg or {}
    if len(df) == 0:
        return set()
    s = lean_at_fires(df, lean=lean, max_age_hours=float(cfg.get('max_age_hours', MAX_AGE_HOURS)))
    d = fire_directions(df)
    sign_f = np.where(d == 'LONG', 1.0, np.where(d == 'SHORT', -1.0, np.nan))
    against = np.isfinite(s) & np.isfinite(sign_f) & (np.sign(s) * sign_f < 0)
    return {int(i) for i in np.asarray(df['id'])[against]}
