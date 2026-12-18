#!/usr/bin/env python3
"""Register row 655 (described, in-sample, 0 counted tests; prereg docs/SIZE_WHEN_AHEAD_PREREG_20261217.md, look 1739).
Idea 1: the extra contract (noise band NB2, or the four with-the-move seats FOUR2) on only when the ACCOUNT is ahead (UP: above start; CUSHION: within $500 of
its high-water mark), in a rebuild of noise_band_prop.race that lets size depend on the account. Idea 2: a second noise band MNQ at the next half-hour check,
out with the first, only if the first is ahead (P0) / ahead by >= 0.10 ADR20 (P10); P_ANY = always (control).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/size_when_ahead.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'size_when_ahead')
FOUR = ('nb', 'so', 'oob', 'vcc'); HORIZON = 63; TARGET, LIMIT = 3000.0, 2000.0


def race_state(base, extra, rule, paths, block, seed):
    """noise_band_prop.race (same RNG draws, same path runner logic) with the extra series switched by rule(bal, best) BEFORE each session."""
    L = len(base); nb = -(-HORIZON // block); rng = np.random.default_rng(seed); out = np.zeros(paths)
    for k in range(paths):
        st = rng.integers(0, L - block + 1, nb); idx = np.concatenate([np.arange(s, s + block) for s in st])[:HORIZON]
        bal = best = 0.0; res = 0
        for j in idx:
            x = base[j] + (extra[j] if rule(bal, best) else 0.0)
            bal += x
            if bal <= best - LIMIT: res = -1; break
            if bal >= TARGET: res = 1; break
            best = max(best, bal)
        out[k] = res
    return [float((out == 1).mean()), float((out == -1).mean()), float((out == 0).mean())]


RULES = {'ALWAYS': lambda bal, best: True, 'UP': lambda bal, best: bal > 0, 'CUSHION': lambda bal, best: bal - (best - LIMIT) >= 1500.0, 'NEVER': lambda bal, best: False}


def build():
    import prop_book_brk_stack_winners as PB
    import noise_band_stop as NS
    OP, SB, NB = PB.OP, PB.SB, PB.NB
    days, sess, gap, now = OP.build(); n = len(days)
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); F = NB.features(g); adr_nb = NB.adr20(g, F); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}
    O, Hh, Ll = g['open'], g['high'], g['low']; C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy(); KS = list(NS.KS)
    brk, _, _ = PB.brk_trades(days, adr_s, now)
    ser = {s: np.zeros(n) for s in PB.TB.SEATS + ('brk',)}; add = {k: np.zeros(n) for k in ('P_ANY', 'P0', 'P10')}; n_add = {k: 0 for k in add}; miss = 0
    for i, S in enumerate(sess):
        c = OP.cands_of(S, gap.get(days[i])) + [('brk', s, e, x, u) for s, e, x, u, dn in brk[i] if dn == 1]
        d = dmap.get(days[i])
        px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and 0 <= b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and 0 < b <= O.shape[1] else np.nan))
        lo = Ll[d] if d is not None else np.full(390, np.nan); hi = Hh[d] if d is not None else np.full(390, np.nan)
        kf, us, _ = PB.walk(c, 'one', px, adr_s[i], None, None, lo, hi, lambda pts, _i=i: float(SB.usd_of(pts, adr_s[_i], now)))
        for cc, f, u in zip(c, kf, us):
            if not f: continue
            ser[cc[0]][i] += u
            if cc[0] != 'nb' or d is None: continue
            s, e, x = int(cc[1]), int(cc[2]), int(cc[3])
            if e not in KS: miss += 1; continue
            ci = KS.index(e)
            if ci + 1 >= len(KS) - 1 or KS[ci + 1] >= x: continue              # no later check before the exit (the last KS entry is the close, not a check)
            epx = float(F['ex'][d, ci]); pts1 = (u + SB.COST) * adr_s[i] / now / SB.USD_PT; xp = epx + s * pts1
            p2, a2 = float(F['price'][d, ci + 1]), float(F['ex'][d, ci + 1])
            if not (np.isfinite(p2) and np.isfinite(a2)): continue
            ahead = s * (p2 - epx); a_usd = float(SB.usd_of(s * (xp - a2), adr_s[i], now))
            for k, ok in (('P_ANY', True), ('P0', ahead > 0), ('P10', ahead >= 0.10 * float(adr_nb[d]))):
                if ok: add[k][i] += a_usd; n_add[k] += 1
    return days, ser, add, n_add, miss, PB


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    base = np.r_[np.full(50, 100.0), np.full(50, -100.0)]; ex = np.full(100, 50.0)
    a = race_state(base, ex, RULES['NEVER'], 200, 20, 1); b = race_state(base + ex, np.zeros(100), RULES['NEVER'], 200, 20, 1); c = race_state(base, ex, RULES['ALWAYS'], 200, 20, 1)
    chk('ALWAYS on = adding the series up front', b == c); chk('a positive extra never lowers the pass rate here', c[0] >= a[0])
    chk('CUSHION rule: on at start, off $1,600 under the high', RULES['CUSHION'](0, 0) and not RULES['CUSHION'](-600, 1000))
    chk('UP rule', RULES['UP'](1, 0) and not RULES['UP'](0, 0))
    return all(ok)


def run():
    os.makedirs(OUT, exist_ok=True)
    import noise_band_prop as NP
    days, ser, add, n_add, miss, PB = build(); CB, TB, FRESH = PB.CB, PB.TB, PB.FRESH
    cut = lambda v, k: TB.cut(v, FRESH[k])  # noqa: E731
    base = sum(cut(v, k) for k, v in ser.items())
    print(f'sessions {len(days)}; nb legs off the check grid: {miss}; add-ons {n_add}')
    ref = [float(z) for z in CB.run_race(base)]; mine = race_state(base, np.zeros(len(base)), RULES['NEVER'], NP.PATHS, NP.BLOCK, NP.SEED)
    assert np.allclose(ref[:2], mine[:2], atol=1e-4), f'GATE: rebuilt race {mine} != CB.run_race {ref}'
    print(f'GATE: rebuilt race reproduces CB.run_race on BASE PASS ({mine[0]:.1%} / {mine[1]:.1%})')
    res = dict(base=mine, idea1={}, idea2={})
    extras = {'NB2': cut(ser['nb'], 'nb'), 'FOUR2': sum(cut(ser[k], k) for k in FOUR)}
    for en, ex in extras.items():
        al = race_state(base, ex, RULES['ALWAYS'], NP.PATHS, NP.BLOCK, NP.SEED)
        if en == 'NB2':
            chk = [float(z) for z in CB.run_race(base + ex)]; assert np.allclose(chk[:2], al[:2], atol=1e-4), f'GATE: ALWAYS {al} != CB.run_race(base + extra) {chk}'
        res['idea1'][en] = {'ALWAYS': al}
        print(f"{en} ALWAYS   pass {al[0]:.1%} fail {al[1]:.1%} undecided {al[2]:.1%}")
        for rn in ('UP', 'CUSHION'):
            r = race_state(base, ex, RULES[rn], NP.PATHS, NP.BLOCK, NP.SEED); dp, dfl = r[0] - al[0], r[1] - al[1]
            helps = (dfl <= -0.01 and dp >= -0.005) or (dp >= 0.01 and dfl <= 0)
            res['idea1'][en][rn] = dict(race=r, helps=bool(helps))
            print(f"{en} {rn:8s} pass {r[0]:.1%} fail {r[1]:.1%} undecided {r[2]:.1%} (vs ALWAYS {dp:+.1%} / {dfl:+.1%}) -> {'HELPS' if helps else '-'}")
    import validate as QV
    for k in ('P_ANY', 'P0', 'P10'):
        a = cut(add[k], 'nb') if add[k].any() else add[k]; r = race_state(base, a, RULES['ALWAYS'], NP.PATHS, NP.BLOCK, NP.SEED)
        per = add[k][add[k] != 0]; ci = QV.block_ci(add[k]) if add[k].any() else [np.nan, np.nan]
        res['idea2'][k] = dict(race=r, n=int(n_add[k]), usd_per_add=float(add[k].sum() / max(1, n_add[k])), usd_per_session_ci90=ci)
        print(f"add-on {k:6s} n {n_add[k]:4d} ${add[k].sum() / max(1, n_add[k]):+6.1f} an add (raw, per session 90% {ci[0]:+.2f}..{ci[1]:+.2f}) | race pass {r[0]:.1%} fail {r[1]:.1%} (vs BASE {r[0] - mine[0]:+.1%} / {r[1] - mine[1]:+.1%})")
    pa = res['idea2']['P_ANY']['race']
    for k in ('P0', 'P10'):
        r = res['idea2'][k]['race']; res['idea2'][k]['helps'] = bool(r[0] - mine[0] >= 0.01 and r[1] <= mine[1] and r[0] - pa[0] >= 0.01)
        print(f"  {k}: {'HELPS' if res['idea2'][k]['helps'] else 'NOT SHOWN'} (vs P_ANY {r[0] - pa[0]:+.1%} pass)")
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps({'idea1': {e: {r: v[r]['helps'] for r in ('UP', 'CUSHION')} for e, v in res['idea1'].items()}, 'idea2': {k: res['idea2'][k]['helps'] for k in ('P0', 'P10')}}))


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    elif sys.argv[1:] == ['run']: run()
    else: print(__doc__)
