#!/usr/bin/env python3
"""Row 509 addendum 2, the three checks of docs/SEAT_BOOK_TODAY_PREREG_20261213.md section 8a (described, in-sample, 0 counted tests):
1) a NO-EDGE world for every figure of look 1408 (how much of "several accounts" and of the size plan is luck from large bets); 2) "at least one account passes" re-derived with separate
code, another seed and 10,000 paths; 3) the size plan fitted on one half of the sessions and scored on paths from the other half.
Run: scripts/msm/guard.sh 1800 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seat_book_plans_check.py run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import seat_book_plans as SP  # noqa: E402

NP_, OUT, ROOT, HZ, SEATS = SP.NP, SP.OUT, SP.ROOT, SP.HZ, SP.SEATS
WORLDS = (('as measured', lambda x: x), ('quarter', SP.quarter), ('no edge', lambda x: x - x.mean()))


def own_race(x, idx, limit=2000.0, target=3000.0):
    """Separate implementation of the evaluation rule (no shared code): vectorised over paths. +1 pass / -1 fail / 0 undecided."""
    bal = np.zeros(len(idx)); best = np.zeros(len(idx)); out = np.zeros(len(idx)); live = np.ones(len(idx), bool)
    for t in range(idx.shape[1]):
        bal = np.where(live, bal + x[idx[:, t]], bal); f = live & (bal <= best - limit); p = live & ~f & (bal >= target); out[f], out[p] = -1, 1; live &= ~(f | p); best = np.where(live, np.maximum(best, bal), best)
    return out


def own_paths(L, horizon, paths, block, seed):
    rng = np.random.default_rng(seed); nb = -(-horizon // block); st = rng.integers(0, L - block + 1, (paths, nb)); return (st[:, :, None] + np.arange(block)[None, None, :]).reshape(paths, -1)[:, :horizon]


def run():
    rp = os.path.join(OUT, 'plans_check.json'); assert not os.path.exists(rp), 'already run'; first = json.load(open(os.path.join(OUT, 'plans.json'))); pick = first['contracts picked (as measured, in-sample)']
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='seat_book_today_20261213', dataWindow='2016-10-10..2025-05-05 saved per-session dollars of row 509 (in-sample)', kind='EXPLORE', tests=0,
        script='scripts/edge_plan/seat_book_plans_check.py', prereg='docs/SEAT_BOOK_TODAY_PREREG_20261213.md', claimSlug='seat_book_today_20261213', ref='seat book plans check 20261214',
        label='Row 509 addendum 2 checks, described: a no-edge world for the several-accounts and size-plan figures, a second derivation, the plan fitted on one half and scored on the other'))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look is not None, 'look not logged (ref exists), nothing read'
    S = pd.read_parquet(os.path.join(OUT, 'sessions.parquet')); X = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SEATS}; L = len(S); res = dict(look=int(look), picked=pick)
    idx = SP.block_paths(L, HZ, np.random.default_rng(NP_.SEED)); idx2 = own_paths(L, HZ, 10_000, NP_.BLOCK, 77_001)
    chk = np.array_equal(own_race(X['nb'], idx), SP.race_idx(X['nb'], idx)) and np.array_equal(own_race(3 * X['vcc'] + X['nb'], idx), SP.race_idx(3 * X['vcc'] + X['nb'], idx)); res['own race equals run_path on the same paths'] = bool(chk)
    sets = (('trend + close rule', ('nb', 'vcc')), ('trend + close rule + strong open', ('nb', 'vcc', 'so')), ('all four', SEATS)); f = SP.fmt
    # 1 + 2: worlds x arrangements, on look 1408's paths and on fresh paths with separate code
    for world, fn in WORLDS:
        W = {k: fn(X[k]) for k in SEATS}; O = {k: own_race(pick[k] * W[k], idx2) for k in SEATS}; row = dict(alone_at_picked={SP.NAMES[k]: f'{pick[k]} contracts: ' + f(O[k]) for k in SEATS})
        row['separate accounts, at least one passes (fresh paths, own code)'] = {n: round(100 * float(np.stack([O[k] == 1 for k in ks]).any(axis=0).mean()), 1) for n, ks in sets}
        row['separate accounts at ONE contract each, at least one passes'] = {n: round(100 * float(np.stack([own_race(W[k], idx2) == 1 for k in ks]).any(axis=0).mean()), 1) for n, ks in sets}
        row['one account, fixed 1 + 1 (trend, close rule)'] = f(own_race(W['nb'] + W['vcc'], idx2)); res[world] = row
    # size plan: fitted per world, scored in every world (look 1408's paths, the plan runner)
    pols = {w: SP.fit(fn(X['nb']), fn(X['vcc']))[0] for w, fn in WORLDS}; B = {}
    for world, fn in WORLDS:
        a, b = fn(X['nb']), fn(X['vcc']); B[world] = {'fixed 1 + 1': f(SP.run_plan(a, b, idx, (1, 1))[0]), 'fixed 3 + 3': f(SP.run_plan(a, b, idx, (3, 3))[0]), **{f'plan fitted on {w}': f(SP.run_plan(a, b, idx, pols[w])[0]) for w in pols}}
    res['size plan by world scored'] = B
    # 3: fitted on one half, scored on the other (as measured and quarter)
    h = L // 2; halves = ((slice(0, h), slice(h, L), 'fit first half, score second'), (slice(h, L), slice(0, h), 'fit second half, score first')); C = {}
    for world, fn in WORLDS[:2]:
        a, b = fn(X['nb']), fn(X['vcc'])
        for fit_s, sc_s, lab in halves:
            pol = SP.fit(a[fit_s], b[fit_s])[0]; a2, b2 = a[sc_s], b[sc_s]; ix = SP.block_paths(len(a2), HZ, np.random.default_rng(NP_.SEED + 1))
            C[f'{world} | {lab}'] = {'fixed 1 + 1': f(SP.run_plan(a2, b2, ix, (1, 1))[0]), 'plan': f(SP.run_plan(a2, b2, ix, pol)[0]), 'means a session (trend, close) fit / score': [round(float(a[fit_s].mean()), 1), round(float(b[fit_s].mean()), 1), round(float(a2.mean()), 1), round(float(b2.mean()), 1)]}
    res['size plan across halves'] = C; json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    run() if sys.argv[1] == 'run' else sys.exit('usage: run')
