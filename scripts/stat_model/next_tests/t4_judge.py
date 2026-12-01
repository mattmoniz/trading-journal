"""T4 B (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, register row 232): v2's score as a judge of the real Globex setup fires.
Fires: fire_sim_outcomes LIVE band, session GLOBEX, 2026-07-09..2026-11-30, cluster primaries (hr-007), filled on the LIVE band, valid geometry.
Score: the v2 walk-forward s (fold 2026 model, trained only on earlier years) of the LATEST scored NQ event with decision_ts <= the fire time and
>= fire time - 15 min, same trade date (causal; cv-010: fire times are sub-minute, event times on the minute, so the match is by time, never equality).
AGREE = sign(s) equals the fire's side. Primary: mean LIVE dollars AGREE minus DISAGREE (day-block, one-sided > 0). Blind SIM_FORWARD_TEST streams
(unified_account blindTypes, from their blind date) are counted only: their dollars never enter a printed number or the primary.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t4_judge.py [--dry]   (--dry: coverage only, reads no dollars)"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

WINDOW_MIN = 15


def load():
    f = pd.read_parquet(os.path.join(C.ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'),
                        columns=['id', 'session', 'direction', 'fired_at', 'session_date', 'is_cluster_primary', 'setup_type', 'valid_geometry', 'filled_LIVE'])
    f = f[(f.session == 'GLOBEX') & (f.is_cluster_primary == True) & f.valid_geometry.astype(bool) & f.filled_LIVE.fillna(False).astype(bool)  # noqa: E712
          & f.direction.isin(['LONG', 'SHORT'])].copy()
    f['t'] = pd.to_datetime(f.fired_at, format='ISO8601').dt.tz_localize('America/New_York').dt.tz_convert('UTC').dt.as_unit('us')
    f['side'] = np.where(f.direction == 'LONG', 1, -1)
    blind = json.load(open(os.path.join(C.ROOT, 'scratch', 'onoff_journal', 'unified_account.json'))).get('blindTypes', {})
    f['blind'] = [st in blind and str(d) >= blind[st] for st, d in zip(f.setup_type, f.session_date)]
    p = pd.read_parquet(os.path.join(C.SM, 'v2_preds_NQ_describe.parquet'), columns=['eid', 'trade_date', 'decision_ts', 's', 'fold'])
    p = p[p.decision_ts >= pd.Timestamp('2026-07-01', tz='UTC')].sort_values('decision_ts')
    p['t'] = p.decision_ts.dt.as_unit('us')
    f = f.sort_values('t')
    m = pd.merge_asof(f, p[['t', 's', 'eid', 'trade_date']].rename(columns={'t': 't_ev', 'trade_date': 'ev_trade_date'}), left_on='t', right_on='t_ev',
                      direction='backward', tolerance=pd.Timedelta(minutes=WINDOW_MIN))
    m['same_session'] = pd.to_datetime(m.ev_trade_date).dt.strftime('%Y-%m-%d') == m.session_date.astype(str)
    m.loc[~m.same_session, 's'] = np.nan
    m['scored'] = m.s.notna()
    m['agree'] = np.where(m.scored, np.sign(m.s) == m.side, np.nan)
    return m


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); a = ap.parse_args()
    m = load()
    cov = dict(fires=len(m), scored=int(m.scored.sum()), agree=int((m.agree == 1).sum()), disagree=int((m.agree == 0).sum()), blind=int(m.blind.sum()),
               blind_scored=int((m.blind & m.scored).sum()), sessions=int(m.session_date.nunique()))
    print('coverage', json.dumps(cov))
    if a.dry:
        return
    look = C.log_look('T4', 'B: v2 score as judge of Globex setup fires (AGREE vs DISAGREE, LIVE band)', '2026-07-09..2026-11-30', tests=1)
    o = pd.read_parquet(os.path.join(C.ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'), columns=['id', 'dollars_LIVE', 'dollars_R'])
    m = m.merge(o, on='id', how='left')
    v = m[m.scored & ~m.blind]
    A, D = v[v.agree == 1], v[v.agree == 0]
    res = dict(look=look, coverage=cov,
               primary_agree_minus_disagree_LIVE=C.diff_block(A.dollars_LIVE, A.session_date, D.dollars_LIVE, D.session_date),
               agree_LIVE=C.day_block(A.dollars_LIVE, A.session_date), disagree_LIVE=C.day_block(D.dollars_LIVE, D.session_date),
               agree_minus_disagree_R=C.diff_block(A.dollars_R, A.session_date, D.dollars_R, D.session_date),
               halves_agree=C.halves(A.rename(columns={'session_date': 'trade_date'}), 'dollars_LIVE'),
               halves_disagree=C.halves(D.rename(columns={'session_date': 'trade_date'}), 'dollars_LIVE'))
    v = v.assign(abs_s=v.s.abs())
    v['terc'] = pd.qcut(v.abs_s, 3, labels=['low', 'mid', 'high'])
    res['by_abs_s_tercile'] = {str(t): dict(agree=C.day_block(g[g.agree == 1].dollars_LIVE, g[g.agree == 1].session_date),
                                            disagree=C.day_block(g[g.agree == 0].dollars_LIVE, g[g.agree == 0].session_date)) for t, g in v.groupby('terc', observed=True)}
    os.makedirs(C.OUT, exist_ok=True)
    p = os.path.join(C.OUT, 't4_judge.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look)


if __name__ == '__main__':
    main()
