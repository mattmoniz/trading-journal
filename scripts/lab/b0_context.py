"""Research Lab P5: the B0 context the Strategy Builder replays (design v2 section 3e; 2026-12-04).

The nightly tournament (scripts/fire_sim/tournament.py build()) writes scratch/lab/b0_context.pkl as a side output: B0's exact prepared
fires, days, causal unit stats, skip sets, champion spec and B0 mask (blind-masked fires' outcomes zeroed). This script rebuilds the same
file on demand WITHOUT touching the tournament: same prepare_frames(), state loaded read-only, kills off, nothing else written.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/lab/b0_context.py [--window-end YYYY-MM-DD]"""
import argparse
import datetime as dt
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
PATH = os.path.join(ROOT, 'scratch', 'lab', 'b0_context.pkl')


def refresh(window_end=None):
    import tournament as T
    we = window_end or (dt.date.today() + dt.timedelta(days=1)).isoformat()
    fires, scm, p2, p2v2, nq_moves = T.prepare_frames(we)
    state = T.init_or_load_state(T.STATE_PATH, queue_cfg=T.load_queue_config(T.QUEUE_PATH), persist=False)
    T.run_tournament_from_frames(fires, state, sig_class_map=scm, p2_skip_set=p2, p2_v2_skip_set=p2v2,
                                 queue_cfg=T.load_queue_config(T.QUEUE_PATH), forward_start=T.FORWARD_START, apply_kills=False,
                                 n_rand_seeds=1, nq_moves=nq_moves, context_out=PATH)
    return PATH


def load():
    import pickle
    with open(PATH, 'rb') as fh:
        return pickle.load(fh)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-end')
    a = ap.parse_args()
    t0 = time.time()
    p = refresh(a.window_end)
    c = load()
    print(f"[b0_context] {p}: {len(c['work'])} fires, {len(c['all_days'])} days, B0 takes {int(c['b0_mask'].sum())}, "
          f"blind {int(c['blind_mask'].sum())}, {os.path.getsize(p) // 1024} KB, {time.time() - t0:.0f} s")
