"""T1 REASSESS PART 1 (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md, register row 229): does a losing start carry information about the rest of
the session? A BAD START = the first k trades of a session (k = 2 primary; 1 and 3 reported) all lost (R < 0). LATER trades = every trade after the
k-th in that session (trades are sequential: one position at a time). H1 (stop helps): later trades after a bad start minus later trades without
one. H2 (switch helps): the FLIPPED later trades after a bad start (same entry time, opposite side, same fills), and the same flip in sessions
without a bad start as the control.
Populations (never pooled): P1 v1 walk-forward OOS trades (trades_discovery + trades_seen) per (trade_date, session); P2 v2 ES / NQ trades per
trade_date (Globex); P3 (descriptive, H1 only) the real setup fires B0 took 2026-07-09..2026-11-30 per session (blind streams: counts only).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t1_reassess.py [--dry]   (--dry: no look logged, no outcome summary printed)"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

K_PRIMARY = 2


def tag_sessions(T, k, group_cols, r_col):
    """Adds pos (order in the session), bad (the session's first k trades all lost), later (pos >= k)."""
    T = T.sort_values(group_cols + ['decision_ts']).copy()
    T['pos'] = T.groupby(group_cols).cumcount()
    first = T[T.pos < k]
    nfirst = first.groupby(group_cols)[r_col].agg(['size', lambda x: bool((x < 0).all())])
    nfirst.columns = ['n_first', 'all_lost']
    key = T[group_cols].astype(str).agg('|'.join, axis=1)
    nk = nfirst.reset_index()[group_cols].astype(str).agg('|'.join, axis=1)
    bad = set(nk[((nfirst.n_first == k) & nfirst.all_lost).to_numpy()])
    T['bad'] = key.isin(bad)
    T['later'] = T.pos >= k
    return T


def analyse(T, group_cols, r_col, flip_col, day_col='trade_date', k=K_PRIMARY):
    X = tag_sessions(T, k, group_cols, r_col)
    L = X[X.later]
    a, b = L[L.bad], L[~L.bad]
    out = dict(k=k, sessions=int(X.groupby(group_cols).ngroups), sessions_bad=int(X[X.bad].groupby(group_cols).ngroups),
               later_after_bad=len(a), later_no_bad=len(b))
    out['H1_later_bad_minus_nobad'] = C.diff_block(a[r_col], a[day_col], b[r_col], b[day_col])
    out['later_bad_mean'] = C.day_block(a[r_col], a[day_col])
    out['later_nobad_mean'] = C.day_block(b[r_col], b[day_col])
    if flip_col:
        out['H2_flipped_later_after_bad'] = C.day_block(a[flip_col], a[day_col])
        out['H2_flipped_later_no_bad'] = C.day_block(b[flip_col], b[day_col])
        out['H2_flip_bad_minus_flip_nobad'] = C.diff_block(a[flip_col], a[day_col], b[flip_col], b[day_col])
        out['H2_halves'] = C.halves(a, flip_col, day_col)
        out['H2_top5_day_share'] = C.top5_share(a, flip_col, day_col)
    out['H1_halves_bad'] = C.halves(a, r_col, day_col)
    return out


def load_p1():
    T = pd.concat([pd.read_parquet(os.path.join(C.SM, f)) for f in ('trades_discovery.parquet', 'trades_seen.parquet')], ignore_index=True)
    T['trade_date'] = pd.to_datetime(T.trade_date).dt.strftime('%Y-%m-%d')
    return T


def load_p2(root):
    f = 'v2_trades_ES_skill.parquet' if root == 'ES' else 'v2_trades_NQ_describe.parquet'
    T = pd.read_parquet(os.path.join(C.SM, f))
    T['trade_date'] = pd.to_datetime(T.trade_date).dt.strftime('%Y-%m-%d')
    T['session'] = 'GLOBEX'
    return T


def load_p3():
    """B0's taken fires, per fire LIVE dollars, from the card's own engine (unified_account.build; hr-022)."""
    sys.path.insert(0, os.path.join(C.ROOT, 'scripts', 'fire_sim'))
    import unified_account as UA
    f, _ = UA.build('2026-12-01')
    t = f[f['taken'].astype(bool)].copy()
    blind = json.load(open(os.path.join(C.ROOT, 'scratch', 'onoff_journal', 'unified_account.json'))).get('blindTypes', {})
    t['blind'] = [st in blind and str(d) >= blind[st] for st, d in zip(t.setup_type, t.eff_session_date)]
    t['trade_date'] = t.eff_session_date.astype(str)
    t['decision_ts'] = pd.to_datetime(t.fired_at)
    t['R'] = t.pnl.astype(float)
    return t


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); a = ap.parse_args()
    p1, es, nq = load_p1(), load_p2('ES'), load_p2('NQ')
    print('P1 trades', len(p1), 'sessions', p1.groupby(['trade_date', 'session']).ngroups, '| P2 ES', len(es), 'NQ', len(nq))
    if a.dry:
        for name, T, g, r in (('P1', p1, ['trade_date', 'session'], 'R'), ('ES', es, ['trade_date'], 'R_STRESS'), ('NQ', nq, ['trade_date'], 'R_STRESS')):
            X = tag_sessions(T.assign(_z=-1.0), K_PRIMARY, g, '_z')                       # structure only: every trade 'lost' -> max possible bad sessions
            print(name, 'sessions with >= 3 trades', int((X.groupby(g).size() > K_PRIMARY).sum()))
        return
    look = C.log_look('T1', 'reassess part 1: losing start vs rest of session (v1 OOS, v2 ES/NQ, B0 fires)', '2017-12-14..2026-11-30', tests=1)
    res = dict(look=look, generated_at=pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'))
    res['P1'] = {f'k{k}': analyse(p1, ['trade_date', 'session'], 'R', 'R_placebo', k=k) for k in (1, 2, 3)}
    res['P1_by_session'] = {s: analyse(p1[p1.session == s], ['trade_date', 'session'], 'R', 'R_placebo') for s in ('RTH', 'GLOBEX')}
    res['P1_no2018'] = analyse(p1[~p1.trade_date.str.startswith('2018')], ['trade_date', 'session'], 'R', 'R_placebo')
    res['P2_ES'] = {f'k{k}': analyse(es, ['trade_date'], 'R_STRESS', 'R_flipped', k=k) for k in (1, 2, 3)}
    res['P2_NQ'] = {f'k{k}': analyse(nq, ['trade_date'], 'R_STRESS', 'R_flipped', k=k) for k in (1, 2, 3)}
    try:
        p3 = load_p3()
        vis = p3[~p3.blind]
        res['P3_B0_fires'] = dict(fires=len(p3), blind_fires_counts_only=int(p3.blind.sum()),
                                  visible=analyse(vis, ['trade_date', 'session'], 'R', None))
    except Exception as e:
        res['P3_B0_fires'] = dict(error=repr(e)[:300])
    os.makedirs(C.OUT, exist_ok=True)
    p = os.path.join(C.OUT, 't1_reassess.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('wrote', p, 'look', look)


if __name__ == '__main__':
    main()
