#!/usr/bin/env python3
"""Row 509 addendum 2 (docs/SEAT_BOOK_TODAY_PREREG_20261213.md section 8): planning arithmetic on the saved per-session dollars of look 1404 (with drops), in-sample, 0 counted tests.
A) one seat per evaluation account: each seat alone at several contract counts, then the chance that at least one account passes inside 63 sessions (same session blocks on every account).
B) a size plan by account state on one account (trend 0-3 contracts, close rule 0-3), fitted by backward induction, scored with the block race in both worlds.
The evaluation rule is opening_half_hour_prop.run_path's (end-of-day trailing limit 2,000, target 3,000); the plan runner repeats that rule with a state-dependent size and must reproduce
noise_band_prop.race for fixed sizes (parity, printed first). Worlds: as measured; a quarter of each seat's edge (x - 0.75 * mean).
Stages: selftest | run.   Run: scripts/msm/guard.sh 1800 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seat_book_plans.py run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import noise_band_prop as NP  # noqa: E402  (sets PR.LIMIT / PR.TARGET = 2000 / 3000)

PR = NP.PR; LIMIT, TARGET, HZ = PR.LIMIT, PR.TARGET, 63
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'seat_book_today'); SEATS = ('nb', 'so', 'vcc', 'oob'); NAMES = dict(nb='trend', so='strong open', vcc='close rule', oob='opening-range break')
KS = (1, 2, 3, 4, 6, 8); STEP = 50.0; KMAX = 3
ACTIONS = [(k, j) for k in range(KMAX + 1) for j in range(KMAX + 1) if k + j > 0]


def quarter(x): return x - 0.75 * x.mean()


def block_paths(L, horizon, rng, paths=NP.PATHS, block=NP.BLOCK):
    """Index paths drawn exactly as noise_band_prop.race draws them (same rng call order), so fixed-size results match it number for number."""
    nb = -(-horizon // block); out = np.empty((paths, horizon), int)
    for p in range(paths):
        st = rng.integers(0, L - block + 1, nb); out[p] = np.concatenate([np.arange(s, s + block) for s in st])[:horizon]
    return out


def race_idx(x, idx):
    """Outcomes (+1 / -1 / 0) of PR.run_path on x[idx[p]] for every path."""
    return np.array([PR.run_path(x[i], 0.0, False)[0] for i in idx])


def fmt(o): return f"{100 * (o == 1).mean():.1f} / {100 * (o == -1).mean():.1f} / {100 * (o == 0).mean():.1f}"


# ---- B: size plan by state ----
def grid():
    best = np.arange(0.0, TARGET, STEP); dd = np.arange(0.0, LIMIT, STEP); return best, dd


def transitions(a, b):
    """For every action and state: next-state index per empirical session (int16); codes: nS = pass, nS + 1 = fail. State = (best, drawdown) on the STEP grid, balance = best - drawdown."""
    best, dd = grid(); nB, nD = len(best), len(dd); nS = nB * nD; B, D = np.meshgrid(best, dd, indexing='ij'); bal0, best0 = (B - D).ravel()[:, None], B.ravel()[:, None]; T = []
    for k, j in ACTIONS:
        x = (k * a + j * b)[None, :]; bal = bal0 + x; nb_ = np.maximum(best0, bal); ib = np.clip(np.rint(nb_ / STEP), 0, nB - 1).astype(np.int32); idd = np.clip(np.rint((nb_ - bal) / STEP), 0, nD - 1).astype(np.int32)
        s = (ib * nD + idd).astype(np.int16); s[bal >= TARGET] = nS; s[bal <= best0 - LIMIT] = nS + 1; T.append(s)
    return T, nS


def fit(a, b, horizon=HZ):
    """Backward induction, sessions drawn independently from the empirical pairs. Returns policy[t, state] = action index and the value at the start state."""
    T, nS = transitions(a, b); V = np.zeros(nS + 2); V[nS] = 1.0; pol = np.zeros((horizon, nS), np.int8)
    for t in range(horizon - 1, -1, -1):
        Q = np.stack([V[s].mean(axis=1) for s in T]); pol[t] = Q.argmax(axis=0); Vn = V.copy(); Vn[:nS] = Q.max(axis=0); V = Vn
    return pol, float(V[0])


NB_, ND_ = int(TARGET / STEP), int(LIMIT / STEP)


def state_of(bal, best):
    """Same rounding as transitions() (round half to even, clipped to the grid)."""
    return min(max(round(best / STEP), 0), NB_ - 1) * ND_ + min(max(round((best - bal) / STEP), 0), ND_ - 1)


def run_plan(a, b, idx, pol):
    """The evaluation rule of PR.run_path with a size chosen each session. pol = None-free: either a fixed (k, j) tuple or a policy table. Returns outcomes and mean contracts used (trend, close)."""
    out = np.zeros(len(idx)); use = np.zeros(2); n = 0
    for p, path in enumerate(idx):
        bal = best = 0.0
        for t, i in enumerate(path):
            k, j = pol if isinstance(pol, tuple) else ACTIONS[pol[t, state_of(bal, best)]]; use += (k, j); n += 1
            bal += k * a[i] + j * b[i]
            if bal <= best - LIMIT: out[p] = -1; break
            if bal >= TARGET: out[p] = 1; break
            best = max(best, bal)
    return out, use / max(n, 1)


def plan_map(pol, t):
    """Readable slice of the plan at session t: for a few (best, drawdown) cells the (trend, close) contracts."""
    bg, dg = grid(); nD = len(dg); rows = {}
    for best in (0, 500, 1000, 1500, 2000, 2500):
        rows[str(best)] = {str(d): list(ACTIONS[pol[t, int(best / STEP) * nD + int(d / STEP)]]) for d in (0, 500, 1000, 1500, 1900)}
    return rows


def log_look():
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='seat_book_today_20261213', dataWindow='2016-10-10..2025-05-05 saved per-session dollars of row 509 (in-sample)', kind='EXPLORE', tests=0,
        script='scripts/edge_plan/seat_book_plans.py', prereg='docs/SEAT_BOOK_TODAY_PREREG_20261213.md', claimSlug='seat_book_today_20261213', ref='seat book plans 20261214',
        label='Row 509 addendum 2, described: (A) one seat per evaluation account, chance at least one passes in 63 sessions; (B) a size plan by account state for trend + close rule; as measured and at a quarter of the edge'))],
        cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; i = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert i is not None, 'look not logged (the ref already exists), nothing read'; return int(i)


def run():
    rp = os.path.join(OUT, 'plans.json'); assert not os.path.exists(rp), 'already run'; look = log_look(); print('look', look)
    S = pd.read_parquet(os.path.join(OUT, 'sessions.parquet')); X = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SEATS}; L = len(S); res = dict(look=look, sessions=L)
    idx = block_paths(L, HZ, np.random.default_rng(NP.SEED))
    # parity with looks 1404 / 1406
    par = {'trend x1 via run_path': fmt(race_idx(X['nb'], idx)), 'trend x1 via plan runner': fmt(run_plan(X['nb'], X['vcc'], idx, (1, 0))[0]), 'trend + close via plan runner': fmt(run_plan(X['nb'], X['vcc'], idx, (1, 1))[0]),
           'trend + close via run_path': fmt(race_idx(X['nb'] + X['vcc'], idx))}
    res['parity'] = par; print('PARITY (want 49.9 / 35.9 and 53.9 / 36.1):', par)
    for world, f in (('as measured', lambda x: x), ('quarter', quarter)):
        W = {k: f(X[k]) for k in SEATS}; r = {}
        # A: each seat alone by contract count
        alone = {k: {str(c): fmt(race_idx(c * W[k], idx)) for c in KS} for k in SEATS}; r['alone pass / fail / undecided'] = alone
        if world == 'as measured':
            pick = {k: max(KS, key=lambda c: (race_idx(c * X[k], idx) == 1).mean()) for k in SEATS}; res['contracts picked (as measured, in-sample)'] = pick
        pick = res['contracts picked (as measured, in-sample)']; O = {k: race_idx(pick[k] * W[k], idx) for k in SEATS}; sets = {}
        for name, ks in (('trend + close rule', ('nb', 'vcc')), ('trend + close rule + strong open', ('nb', 'vcc', 'so')), ('all four', SEATS)):
            P = np.stack([O[k] == 1 for k in ks]); sets[name] = dict(at_least_one=round(100 * float(P.any(axis=0).mean()), 1), all_pass=round(100 * float(P.all(axis=0).mean()), 1), mean_accounts_passed=round(float(P.sum(axis=0).mean()), 2),
                                                                    all_fail=round(100 * float(np.stack([O[k] == -1 for k in ks]).all(axis=0).mean()), 1))
        r['separate accounts'] = sets; r['same seats on ONE account, 1 contract each'] = {name: fmt(race_idx(sum(W[k] for k in ks), idx)) for name, ks in (('trend + close rule', ('nb', 'vcc')), ('all four', SEATS))}
        res[world] = r; print(f'\n=== {world} ===\n' + json.dumps(r, indent=1))
    # B: size plan
    polA, vA = fit(X['nb'], X['vcc']); polQ, vQ = fit(quarter(X['nb']), quarter(X['vcc'])); B = dict(value_at_start_independent_draws={'fitted as measured': round(100 * vA, 1), 'fitted at a quarter': round(100 * vQ, 1)})
    for world, f in (('as measured', lambda x: x), ('quarter', quarter)):
        a, b = f(X['nb']), f(X['vcc']); row = {}
        for lab, pol in (('fixed 1 + 0', (1, 0)), ('fixed 1 + 1', (1, 1)), ('fixed 2 + 2', (2, 2)), ('plan fitted as measured', polA), ('plan fitted at a quarter', polQ)):
            o, use = run_plan(a, b, idx, pol); row[lab] = dict(pass_fail_undecided=fmt(o), mean_contracts=[round(float(u), 2) for u in use])
        B[world] = row
    B['plan fitted as measured: (trend, close) contracts by best balance (rows) and drawdown from it (columns)'] = {f'session {t + 1}': plan_map(polA, t) for t in (0, 20, 40, 55, 62)}
    B['plan fitted at a quarter'] = {f'session {t + 1}': plan_map(polQ, t) for t in (0, 40, 62)}
    res['size plan'] = B; print('\n=== size plan ===\n' + json.dumps(B, indent=1)); json.dump(res, open(rp, 'w'), indent=1)


def selftest():
    ok = []; chk = lambda n, c: (ok.append(bool(c)), print(('PASS ' if c else 'FAIL ') + n))
    rng = np.random.default_rng(3); a = rng.normal(40, 400, 500); b = rng.normal(8, 120, 500); idx = block_paths(500, HZ, np.random.default_rng(NP.SEED), paths=300)
    chk('plan runner with a fixed (1, 0) equals run_path on the same paths', np.array_equal(run_plan(a, b, idx, (1, 0))[0], race_idx(a, idx)))
    chk('plan runner with a fixed (2, 1) equals run_path on 2a + b', np.array_equal(run_plan(a, b, idx, (2, 1))[0], race_idx(2 * a + b, idx)))
    old = NP.PATHS; NP.PATHS = 300; z = NP.race(a, HZ, np.random.default_rng(NP.SEED)); NP.PATHS = old
    chk('block paths reproduce noise_band_prop.race exactly', abs(z['passed'] - (race_idx(a, idx) == 1).mean()) < 1e-12 and abs(z['failed'] - (race_idx(a, idx) == -1).mean()) < 1e-12)
    T, nS = transitions(np.array([5000.0, -5000.0, 0.0]), np.zeros(3)); s0 = T[ACTIONS.index((1, 0))][0]
    chk('transition codes: +5000 passes, -5000 fails, 0 stays', s0[0] == nS and s0[1] == nS + 1 and s0[2] == 0)
    bg, dg = grid(); st = state_of(450.0, 1000.0); chk('state index round trip and grid sizes', st == int(1000 / STEP) * len(dg) + int(550 / STEP) and (len(bg), len(dg)) == (NB_, ND_))
    T2, _ = transitions(np.array([137.0, -263.0, 412.0]), np.array([20.0, -35.0, 5.0])); bal, best = 700.0, 1200.0; a_i = ACTIONS.index((2, 1))
    chk('state_of agrees with transitions() on odd amounts', all(T2[a_i][state_of(bal, best)][i] == state_of(bal + x, max(best, bal + x)) for i, x in enumerate((2 * 137.0 + 20, -2 * 263.0 - 35, 2 * 412.0 + 5))))
    sure = np.full(50, 100.0); pol, v = fit(sure, np.zeros(50), horizon=40); chk('sure +100 a session: value 1 with 40 sessions (needs 30 at 1 contract)', abs(v - 1.0) < 1e-12)
    pol, v = fit(sure, np.zeros(50), horizon=9); chk('sure +100 a session, 9 sessions: impossible at 3 contracts (2,700)', v == 0.0)
    pol, v = fit(sure, np.zeros(50), horizon=10); o, use = run_plan(sure, np.zeros(50), np.zeros((5, 10), int), pol)
    chk('sure +100, 10 sessions: the plan sizes up to 3 and passes', v == 1.0 and (o == 1).all() and use[0] > 2.9)
    coin = np.array([300.0, -300.0]); p1, v1 = fit(coin, np.zeros(2), horizon=63); o, _ = run_plan(coin, np.zeros(2), np.random.default_rng(1).integers(0, 2, (3000, 63)), p1)
    chk('fair coin: fitted value matches a fresh simulation of the plan within 3 points', abs(v1 - (o == 1).mean()) < 0.03)
    chk('fair coin: no plan beats 40% by much (optional stopping bound 2000 / 5000)', v1 <= 0.40 + 0.03)
    print(f'ALL {len(ok)} PASSED' if all(ok) else 'SELFTEST FAILED'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'run': run, 'selftest': selftest}[sys.argv[1]]()
