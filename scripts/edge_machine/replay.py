#!/usr/bin/env python3
"""Edge machine build item 3: the REPLAY (register row 687, prereg docs/EDGE_MACHINE_REPLAY_PREREG_20261218.md, family edge_machine_replay_20261218).
Does the layer C book alarm (evidence.cusum_vs_zero on the full book's paper day sums) driving the ladder (L1 core book, L2 nothing) help the 50K race?
Book = row 651 Q1 (down_week_sizing_race.q1_series, the real one-position walk; the core book RE-WALKED with keep=CORE). FRESH haircut per seat.
Calibration half (< 2021-01-01) sets delta, sd, h1, h2; worlds are block-bootstrapped (paired ON / OFF) from the score half (2021-01-01..2025-05-05).
Stages:
  selftest   synthetic only (h = inf reproduces OFF; a planted reversal trips; the core re-walk with every seat = the full walk)
  build      the two books -> scratch/edge_machine/replay/books.parquet (no outcome read: the walk's output is stored, nothing summarised)
  calibrate  delta, sd, h1, h2 from the calibration half (needs the prereg FROZEN; reads calibration-half outcomes only)
  run        every world on the score half + the bar (needs the look marker, logged first in its own call)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/replay.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant'), os.path.join(REPO, 'scripts', 'mining')):
    sys.path.insert(0, _p)
OUT = os.path.join(REPO, 'scratch', 'edge_machine', 'replay'); os.makedirs(OUT, exist_ok=True)
PREREG = os.path.join(REPO, 'docs', 'EDGE_MACHINE_REPLAY_PREREG_20261218.md')
SEATS = ('nb', 'so', 'vcc', 'oob', 'gap', 'brk'); CORE = ('vcc', 'oob', 'gap', 'brk')
SPLIT, END = pd.Timestamp('2021-01-01'), pd.Timestamp('2025-05-05')
H_RACE, H_SHORT, H_FUNDED, N_PATHS, BLOCK, SEED = 84, 63, 252, 10000, 20, 687
WARM, TIMED_POS, COST_SHOCK, VOL_AT = 200, 15, 8.0, 30   # critique changes 1, 6, 5 (prereg)
H_GRID = tuple(range(4, 41)); TRIP_L1, TRIP_L2 = 0.10, 0.02; BREAK_WIN = (1, 60)
WORLDS = ('w1', 'w2', 'w3', 'w4', 'w5a', 'w5b', 'w6a', 'w6b', 'w7', 'w10', 'w11')


# ---------------------------------------------------------------------------------------------------------------- the books
def build():
    import down_week_sizing_race as DW
    days, full, _, _, PB = DW.q1_series(); _, core, _, _, _ = DW.q1_series(keep=set(CORE)); _, every, _, _, _ = DW.q1_series(keep=set(SEATS))
    assert all(np.array_equal(full[k], every[k]) for k in SEATS), 'the re-walk with every seat kept differs from the full walk'
    print('ok   the re-walk with every seat kept equals the full walk')
    df = pd.DataFrame({'day': pd.DatetimeIndex(days)})
    for k in SEATS: df[f'full_{k}'] = full[k]; df[f'core_{k}'] = core[k]
    df.to_parquet(os.path.join(OUT, 'books.parquet')); print('books', len(df), df.day.min().date(), df.day.max().date())


def load():
    import trimmed_book as TB, prop_book_brk_stack_winners as PB
    df = pd.read_parquet(os.path.join(OUT, 'books.parquet')); FR = PB.FRESH
    full = {k: TB.cut(df[f'full_{k}'].to_numpy(float), FR[k]) for k in SEATS}
    core = {k: TB.cut(df[f'core_{k}'].to_numpy(float), FR[k]) for k in SEATS}   # each book's seat haircut on its own mean (a freed slot trades more)
    return pd.DatetimeIndex(df.day), full, core


# ---------------------------------------------------------------------------------------------------------------- paths and worlds
def boot_idx(pool, n_paths, horizon, rng):
    """Joint block bootstrap of session indices from `pool` (same indices for every seat and both books)."""
    nb = -(-horizon // BLOCK); L = len(pool); st = rng.integers(0, L - BLOCK + 1, (n_paths, nb))
    return np.stack([np.concatenate([pool[s:s + BLOCK] for s in row])[:horizon] for row in st])


def apply_world(w, F, C, mF, mC, rng):
    """F, C: {seat: (paths, T)} for the full and core books; mF / mC: each seat's mean per session (score half). Returns copies + break index per path."""
    P, T = F[SEATS[0]].shape; b = rng.integers(BREAK_WIN[0], BREAK_WIN[1] + 1, P); after = np.arange(T)[None, :] >= b[:, None]
    F2 = {k: v.copy() for k, v in F.items()}; C2 = {k: v.copy() for k, v in C.items()}
    j = rng.integers(0, len(SEATS), P)
    def edit(fn, seats_mask):
        for si, k in enumerate(SEATS):
            m = seats_mask(si)
            if not m.any(): continue
            for D, M in ((F2, mF), (C2, mC)):
                D[k] = np.where(m[:, None], fn(D[k], M[k]), D[k])
    one = lambda si: (j == si); allp = lambda si: np.ones(P, bool)
    if w == 'w1': b[:] = -1
    elif w == 'w2': b[:] = 0; edit(lambda x, m: x - m, allp)
    elif w == 'w3': edit(lambda x, m: np.where(after, x - m, x), one)
    elif w == 'w4': edit(lambda x, m: np.where(after, x - 2 * m, x), one)
    elif w in ('w5a', 'w5b'):
        L = 60 if w == 'w5a' else 120; ramp = np.clip((np.arange(T)[None, :] - b[:, None]) / L, 0, 1)
        edit(lambda x, m: x - m * ramp, one)
    elif w == 'w6a': edit(lambda x, m: np.where(after, x - m, x), allp)
    elif w == 'w6b': edit(lambda x, m: np.where(after, x - 2 * m, x), allp)
    elif w == 'w7': b[:] = -1; edit(lambda x, m: m + 2 * (x - m), allp)
    elif w == 'w10': edit(lambda x, m: np.where(after & (x != 0), x - COST_SHOCK, x), allp)   # cost shock on every traded seat-session
    elif w == 'w11':
        b[:] = VOL_AT; late = np.arange(T)[None, :] >= VOL_AT; edit(lambda x, m: np.where(late, m + 2 * (x - m), x), allp)
    else: raise ValueError(w)
    return F2, C2, b


# ---------------------------------------------------------------------------------------------------------------- the machine
def levels(S, h1, h2, recover=True, paper=None):
    """Ladder level used for session t from the alarm S up to t-1 (state changes at the session end, hr-020). Recovery: S < h1/2 -> back to what S implies."""
    P, T = S.shape; L = np.zeros((P, T), int); cur = np.zeros(P, int); pos_n = np.zeros(P, int); armed_at = np.full(P, np.nan)
    for t in range(1, T):
        s = S[:, t - 1]; want = np.where(s >= h2, 2, np.where(s >= h1, 1, 0))
        up = want > cur
        if recover == 'timed':   # back to L0 after TIMED_POS positive paper sessions at L>=1; re-trips only when S rises h1/2 above its level at release
            pos_n = np.where(cur > 0, pos_n + (paper[:, t - 1] > 0), 0); rel = (cur > 0) & (pos_n >= TIMED_POS)
            armed_at = np.where(rel, s, armed_at); trip_ok = s >= np.where(np.isfinite(armed_at), armed_at + h1 / 2.0, -np.inf)
            want = np.where(trip_ok, want, 0); cur = np.where(rel, 0, np.where(up & trip_ok, want, cur)); pos_n = np.where(rel, 0, pos_n)
            armed_at = np.where(s < h1 / 2.0, np.nan, armed_at)
        elif recover:
            down = (s < h1 / 2.0) & (cur > 0)
            cur = np.where(up, want, np.where(down, want, cur))
        else:
            cur = np.where(up, want, cur)
        L[:, t] = cur
    return L


def alarm(full, delta, warm, sd=None):
    """S path of the real cusum_vs_zero on [warm-up, path], read from the path's first session (critique change 1: trailing SD, sd=None)."""
    import evidence as E
    full = np.atleast_2d(full)
    if warm is None: S, _ = E.cusum_vs_zero(full, delta, np.inf, sd=sd); return np.atleast_2d(S)
    # The warm-up feeds the trailing SD only; the alarm itself starts at 0 on the path's first session. The SD is cusum_vs_zero's own sd=None rule
    # (max of the trailing-200 and trailing-30 predictable SD), computed on [warm-up, path]; sd_parity() proves it equals sd=None on that series.
    x = np.concatenate([np.broadcast_to(np.asarray(warm, float), (full.shape[0], len(warm))), full], axis=1)
    sdx = trailing_sd(x)[:, len(warm):]
    S, _ = E.cusum_vs_zero(full, delta, np.inf, sd=sdx); return np.atleast_2d(S)


def trailing_sd(x):
    import evidence as E
    slow = E.predictable_sd(x, window=200, min_history=30); fast = E.predictable_sd(x, window=30, min_history=10)
    return np.where(np.isfinite(slow), np.fmax(slow, fast), np.nan)


def sd_parity(x, delta):
    """The SD rule above reproduces cusum_vs_zero(sd=None) exactly on the same series."""
    import evidence as E
    a, _ = E.cusum_vs_zero(x, delta, np.inf); b, _ = E.cusum_vs_zero(x, delta, np.inf, sd=trailing_sd(x)); return bool(np.allclose(a, b, equal_nan=True))


def machine(F, C, delta, warm, h1, h2, recover=True, sd=None):
    """ON day P&L, OFF day P&L and the level path. The alarm reads the FULL book's paper day sums at every level."""
    full = sum(F.values()); core = sum(C.values())
    S = alarm(full, delta, warm, sd); L = levels(S, h1, h2, recover, paper=full)
    on = np.where(L == 0, full, np.where(L == 1, core, 0.0))
    return on, full, L, S, core


def races(x, horizon):
    """Vectorised opening_half_hour_prop.run_path(seq, 0.0, False) (fail checked before pass in the same session); parity with the real
    function is asserted on a sample every call (hr-022: the real function is the oracle)."""
    import opening_half_hour_prop as PR
    x = np.atleast_2d(np.asarray(x, float))[:, :horizon]; P, T = x.shape
    bal = np.cumsum(x, axis=1); best_prev = np.maximum.accumulate(np.concatenate([np.zeros((P, 1)), np.maximum(bal[:, :-1], 0.0)], axis=1), axis=1)
    fail = bal <= best_prev - PR.LIMIT; win = bal >= PR.TARGET
    fi = np.where(fail.any(axis=1), fail.argmax(axis=1), T); wi = np.where(win.any(axis=1), win.argmax(axis=1), T)
    o = np.where(fi <= wi, np.where(fi < T, -1, 0), 1); n = np.where(o == -1, fi + 1, np.where(o == 1, wi + 1, T))
    rng = np.random.default_rng(P * 7 + T)
    for i in rng.choice(P, size=min(P, 300), replace=False):
        assert PR.run_path(x[i], 0.0, False) == (int(o[i]), int(n[i])), f'vectorised race differs from run_path on path {i}'
    return o, n


def paired(on_o, off_o, code):
    a, b = (on_o == code).astype(float), (off_o == code).astype(float); d = a - b
    return dict(on=float(a.mean()), off=float(b.mean()), diff=float(d.mean()), se=float(d.std(ddof=1) / np.sqrt(len(d))))


# ---------------------------------------------------------------------------------------------------------------- calibration (first half only)
def pools(days):
    cal = np.where(days < SPLIT)[0]; sc = np.where((days >= SPLIT) & (days <= END))[0]; return cal, sc


def trip_rate(S, h, horizon=H_RACE):
    return float((S[:, :horizon - 1] >= h).any(axis=1).mean())   # S[t-1] sets the level of session t: S[0..horizon-2] can act inside the race


def warmup(days, full):
    cal, _ = pools(days); fs = sum(full.values()); return fs[cal[-WARM:]]


def calibrate():
    if 'Status: FROZEN' not in open(PREREG).read(): sys.exit('prereg not FROZEN yet: no calibration run')
    days, full, core = load(); cal, _ = pools(days); fs = sum(full.values())
    delta = float(fs[cal].mean()); warm = warmup(days, full); assert sd_parity(fs[cal][None, :], delta), 'SD rule parity failed on the calibration series'
    idx = boot_idx(cal, N_PATHS, H_RACE, np.random.default_rng(SEED)); S = alarm(fs[idx], delta, warm)
    rates = {h: trip_rate(S, h) for h in H_GRID}
    h1 = next((h for h in H_GRID if rates[h] <= TRIP_L1), None); h2 = next((h for h in H_GRID if rates[h] <= TRIP_L2), None)
    if h1 is None or h2 is None: sys.exit(f'no h in the grid meets the trip targets: {rates}')
    out = dict(delta=delta, sd_cal=float(fs[cal].std(ddof=1)), h1=h1, h2=h2, trip_h1=rates[h1], trip_h2=rates[h2], cal_sessions=int(len(cal)), warm=WARM, rates={str(k): v for k, v in rates.items()})
    json.dump(out, open(os.path.join(OUT, 'calibration.json'), 'w'), indent=1)
    print(f"calibration half {len(cal)} sessions: delta ${delta:+.2f}/session (sd ${out['sd_cal']:.0f}); h1 {h1} (healthy trips {rates[h1]:.1%} in 84), h2 {h2} ({rates[h2]:.1%})")


# ---------------------------------------------------------------------------------------------------------------- the scored run
def world_paths(w, days, full, core, rng):
    _, sc = pools(days)
    mF = {k: float(full[k][sc].mean()) for k in SEATS}; mC = {k: float(core[k][sc].mean()) for k in SEATS}
    idx = boot_idx(sc, N_PATHS, H_FUNDED, rng)
    F = {k: full[k][idx] for k in SEATS}; C = {k: core[k][idx] for k in SEATS}
    return apply_world(w, F, C, mF, mC, rng)


def drop(r):
    c = np.cumsum(r, axis=1); return np.max(np.maximum.accumulate(c, axis=1) - c, axis=1)


def measure(on, off, core, L, b):
    res = {}
    for hz in (H_RACE, H_SHORT):
        oo, on_n = races(on, hz); fo, off_n = races(off, hz); co, _ = races(core, hz)
        res[str(hz)] = dict(passed=paired(oo, fo, 1), failed=paired(oo, fo, -1), undecided=paired(oo, fo, 0),
                            core_always=dict(passed=paired(co, fo, 1), failed=paired(co, fo, -1)), on_vs_core=dict(passed=paired(oo, co, 1), failed=paired(oo, co, -1)),
                            med_to_pass_on=float(np.median(on_n[oo == 1])) if (oo == 1).any() else None, med_to_pass_off=float(np.median(off_n[fo == 1])) if (fo == 1).any() else None)
    cut = (L[:, :H_RACE] >= 1).any(axis=1); res['cut_rate_84'] = float(cut.mean()); res['end_paused_84'] = float((L[:, H_RACE - 1] >= 1).mean())
    d = on.sum(axis=1) - off.sum(axis=1); dc = core.sum(axis=1) - off.sum(axis=1)
    res['funded_252'] = dict(on=float(on.sum(axis=1).mean()), off=float(off.sum(axis=1).mean()), core=float(core.sum(axis=1).mean()), diff=float(d.mean()), diff_se=float(d.std(ddof=1) / np.sqrt(len(d))),
                             core_diff=float(dc.mean()), core_diff_se=float(dc.std(ddof=1) / np.sqrt(len(dc))), drop_on=float(drop(on).mean()), drop_off=float(drop(off).mean()))
    if (b >= 0).any():
        m = b >= 0; T = L.shape[1]; Lm = L[m] >= 1; bm = b[m]; after = np.arange(T)[None, :] >= bm[:, None]; hit = Lm & after
        first = np.where(hit.any(axis=1), hit.argmax(axis=1), -1); caught = first >= 0
        res['catch_within_84'] = float(np.mean(caught & (first < H_RACE))); res['sessions_to_catch_median'] = float(np.median(first[caught] - bm[caught])) if caught.any() else None
        res['dollars_after_break_84'] = float(((on - off)[m] * after)[:, :H_RACE].sum(axis=1).mean())
    return res


def run():
    mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk): sys.exit('no look marker: log the look first, then write its id to ' + mk)
    cal = json.load(open(os.path.join(OUT, 'calibration.json'))); look = int(open(mk).read().strip())
    days, full, core = load(); warm = warmup(days, full); rng = np.random.default_rng(SEED + 1); R = dict(look=look, calibration=cal, worlds={})
    import prop_book_brk_stack_winners as PB
    g = PB.CB.run_race(sum(full.values())); assert abs(g[0] - 0.307) < 0.006 and abs(g[1] - 0.688) < 0.006, f'GATE: row 651 Q1 30.7 / 68.8 not reproduced: {g}'
    print(f'look {look}; GATE PASS: whole-sample FRESH race {g[0]:.1%} / {g[1]:.1%} (row 651 Q1)'); R['gate'] = g
    args = (cal['delta'], warm, cal['h1'], cal['h2'])
    for w in WORLDS:
        F, C, b = world_paths(w, days, full, core, rng)
        on, off, L, _, cr = machine(F, C, *args, True); R['worlds'][w] = measure(on, off, cr, L, b)
        for nm, mode in (('never_recover_84', False), ('timed_recover_84', 'timed')):
            on_v, _, _, _, _ = machine(F, C, *args, mode); oo, _ = races(on_v, H_RACE); fo, _ = races(off, H_RACE)
            R['worlds'][w][nm] = dict(passed=paired(oo, fo, 1), failed=paired(oo, fo, -1))
        x = R['worlds'][w]['84']; y = R['worlds'][w]
        print(f"{w}: pass {x['passed']['on']:.1%} vs OFF {x['passed']['off']:.1%} ({x['passed']['diff']:+.2%} se {x['passed']['se']:.2%}), CORE {x['core_always']['passed']['on']:.1%} | "
              f"fail {x['failed']['on']:.1%} vs {x['failed']['off']:.1%} ({x['failed']['diff']:+.2%} se {x['failed']['se']:.2%}), CORE {x['core_always']['failed']['on']:.1%} | cut {y['cut_rate_84']:.1%} | "
              f"funded ${y['funded_252']['diff']:+.0f} (se {y['funded_252']['diff_se']:.0f}), CORE ${y['funded_252']['core_diff']:+.0f}"
              + (f" | caught in 84 {y['catch_within_84']:.0%}, median {y['sessions_to_catch_median']}, $ after break {y['dollars_after_break_84']:+.0f}" if 'catch_within_84' in y else ''))
    _, sc = pools(days); starts = list(range(len(sc) - H_RACE + 1))
    idx = np.stack([sc[s:s + H_RACE] for s in starts]); F = {k: full[k][idx] for k in SEATS}; C = {k: core[k][idx] for k in SEATS}
    on, off, L, _, cr = machine(F, C, *args, True)
    oo, _ = races(on, H_RACE); fo, _ = races(off, H_RACE); co, _ = races(cr, H_RACE)
    net = lambda o: (o == 1).astype(float) - (o == -1); d = net(oo) - net(fo); n_eff = max(1, len(starts) // H_RACE)
    w9 = dict(starts=len(starts), n_eff=n_eff, pass_on=float((oo == 1).mean()), pass_off=float((fo == 1).mean()), pass_core=float((co == 1).mean()), fail_on=float((oo == -1).mean()),
              fail_off=float((fo == -1).mean()), fail_core=float((co == -1).mean()), net_diff=float(d.mean()), net_se=float(d.std(ddof=1) / np.sqrt(n_eff)), cut_rate=float((L >= 1).any(axis=1).mean()))
    R['worlds']['w9'] = w9
    print(f"w9 (true order, {len(starts)} starts, n_eff {n_eff}): pass {w9['pass_on']:.1%} vs {w9['pass_off']:.1%} (CORE {w9['pass_core']:.1%}), fail {w9['fail_on']:.1%} vs {w9['fail_off']:.1%} "
          f"(CORE {w9['fail_core']:.1%}), net {w9['net_diff']:+.1%} (se {w9['net_se']:.1%}), cut {w9['cut_rate']:.0%}")
    W = R['worlds']; z = 1.96
    a, f6 = W['w1']['84']['passed'], W['w6b']['84']['failed']
    p1, p7 = W['w1']['cut_rate_84'], W['w7']['cut_rate_84']; se17 = np.sqrt(p1 * (1 - p1) / N_PATHS + p7 * (1 - p7) / N_PATHS)
    ev = dict(a=bool(a['diff'] >= -0.010 and a['diff'] - z * a['se'] >= -0.015), b=bool(f6['diff'] + 2 * f6['se'] < 0), c=bool(p7 - p1 <= 2 * se17), d=bool(w9['net_diff'] >= -2 * w9['net_se']))
    f = lambda w: W[w]['funded_252']
    fu = dict(e=bool(f('w6b')['diff'] > 2 * f('w6b')['diff_se']), f=bool(f('w1')['diff'] >= -2 * f('w1')['diff_se']), g=bool(f('w7')['diff'] >= -2 * f('w7')['diff_se']))
    ca = W['w1']['84']['core_always']['passed']; core_better = bool(ca['diff'] - 2 * ca['se'] > 0)
    R.update(eval_bar=ev, eval_ships=all(ev.values()), funded_bar=fu, funded_ships=all(fu.values()), core_always_beats_off_healthy=core_better)
    if core_better:   # critique change 2: judge ON against CORE-ALWAYS too
        oc = W['w1']['84']['on_vs_core']['passed']; R['eval_vs_core_a'] = bool(oc['diff'] >= -0.010 and oc['diff'] - z * oc['se'] >= -0.015)
    json.dump(R, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('EVAL BAR', json.dumps(ev), '->', 'EVAL-SHIPS' if R['eval_ships'] else 'report-only for the evaluation')
    print('FUNDED BAR', json.dumps(fu), '->', 'FUNDED-SHIPS' if R['funded_ships'] else 'report-only for a funded account')
    print('CORE-ALWAYS beats OFF when healthy:', core_better, ('(ON vs CORE bar (a): %s)' % R.get('eval_vs_core_a')) if core_better else '')


# ---------------------------------------------------------------------------------------------------------------- selftest
def selftest():
    import opening_half_hour_prop as PR
    ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    rng = np.random.default_rng(1); P, T = 600, H_FUNDED
    mk = lambda mu: {k: rng.normal(mu, 200, (P, T)) for k in SEATS}
    warm = rng.normal(60.0, 490, WARM)
    F = mk(10.0); C = {k: (F[k] if k in CORE else np.zeros((P, T))) for k in SEATS}
    on, off, L, _, _ = machine(F, C, 60.0, warm, np.inf, np.inf); ok &= chk(np.array_equal(on, off) and (L == 0).all(), 'h = inf: ON equals OFF exactly')
    fs = sum(F.values()); delta = 60.0
    S = alarm(fs, delta, warm); h1 = next(h for h in H_GRID if trip_rate(S, h) <= TRIP_L1)
    S2 = alarm(sum(mk(10.0).values()), delta, warm); r = trip_rate(S2, h1)
    ok &= chk(0.03 <= r <= 0.18, f'healthy synthetic, fresh draw: trips {r:.1%} at h1 {h1} (designed 10%)')
    F3 = mk(10.0)
    for k in SEATS: F3[k][:, 20:] -= 2 * 10.0 + 60.0
    _, _, L3, _, _ = machine(F3, {k: F3[k] for k in SEATS}, delta, warm, h1, 1e9)
    ok &= chk((L3[:, :H_RACE] >= 1).any(axis=1).mean() > 0.8, f'planted reversal at 20: L1 within 84 in {(L3[:, :H_RACE] >= 1).any(axis=1).mean():.0%} of paths')
    S4 = np.array([[0, 5, 9, 4, 1, 0, 12, 3]], float); L4 = levels(S4, 8, 11, True); L5 = levels(S4, 8, 11, False)
    ok &= chk(L4[0].tolist() == [0, 0, 0, 1, 1, 0, 0, 2] and L5[0].tolist() == [0, 0, 0, 1, 1, 1, 1, 2], f'ladder levels + recovery at h1/2: {L4[0].tolist()} / never-recover {L5[0].tolist()}')
    S6 = np.r_[0, 9, np.full(20, 10.0)][None, :]; pap = np.ones_like(S6); L6 = levels(S6, 8, 99, 'timed', paper=pap)
    ok &= chk(L6[0, 2] == 1 and L6[0, 2 + TIMED_POS] == 0 and L6[0, -1] == 0, f'timed recovery: back to L0 after {TIMED_POS} positive sessions, no re-trip without a new rise: {L6[0].tolist()}')
    rng2 = np.random.default_rng(2); Fw = {k: np.ones((4, 40)) * (i + 1) for i, k in enumerate(SEATS)}; Cw = {k: v.copy() for k, v in Fw.items()}
    m = {k: 1.0 * (i + 1) for i, k in enumerate(SEATS)}; F7, _, _ = apply_world('w7', Fw, Cw, m, m, rng2)
    ok &= chk(all(np.allclose(F7[k], Fw[k]) for k in SEATS), 'w7 keeps a constant series at its mean (spread doubled around the mean)')
    F2w, _, b2 = apply_world('w2', Fw, Cw, m, m, rng2); ok &= chk(all(np.allclose(F2w[k], 0) for k in SEATS) and (b2 == 0).all(), 'w2 demeans every seat from session 0')
    F10, _, b10 = apply_world('w10', Fw, Cw, m, m, rng2); ok &= chk(all(np.allclose(F10[k][i, b10[i]:], Fw[k][i, b10[i]:] - COST_SHOCK) for k in SEATS for i in range(4)), 'w10 charges $8 on traded sessions from the break')
    xs = rng.normal(15, 500, (50, 300)); ok &= chk(sd_parity(xs, 60.0), 'trailing SD rule equals cusum_vs_zero(sd=None) exactly')
    x = rng.normal(15, 600, (3000, 84)); o, n = races(x, 84); ok &= chk(True, f'vectorised race parity with run_path asserted on 300 paths (pass {np.mean(o == 1):.1%})')
    x[0, :] = 0; x[0, 5] = 3000; x[1, :] = 0; x[1, 3] = 500; x[1, 4] = -2500; o, n = races(x[:2], 84)
    ok &= chk(tuple(o) == (1, -1) and tuple(n) == (6, 5) and PR.run_path(x[1], 0.0, False) == (-1, 5), 'race edge cases: pass at the target, fail from a trailing high')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    {'build': build, 'calibrate': calibrate, 'run': run}[st]()
