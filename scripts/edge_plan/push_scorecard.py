"""Push scorecard: who keeps getting nowhere and who moves it easily, counted until it breaks (register row 291, FROZEN prereg
docs/PUSH_SCORECARD_PREREG_20261204.md, family / claim push_scorecard_20261204). User 2026-12-04: "it kind of goes side by side with
absorption too ... if the market's moving down and the buyer's not getting anywhere, but the sellers come in and the market moves in that
direction pretty easily, kind of tells you something, and if it happens 2 3 times, 4 times, eventually it's going to break, and you'll
probably be able to identify that moment where it breaks and what that bid aggression versus sell aggression looks like".
Push = row 288's BIG PUSH on the 10-second grid (30 s of one-sided aggressor flow in the top 1 percent, stalled_push.events, unchanged).
Episode = a big push at least 30 s after the previous episode of its part. Graded against the prior 20 sessions' big pushes (same part):
GOT NOWHERE = price progress in the bottom third, MOVED EASILY = top third. Evidence e of one episode: buyers got nowhere -1, sellers moved
it easily -1, sellers got nowhere +1, buyers moved it easily +1. SCORE S = sum of e over the last 60 minutes of the part (S_fail and
S_easy = the two halves on their own).
T1 (trade): the first episode where |S| >= 2 AND |S| is at or above the 95th percentile of the prior 20 sessions' episode readings (same
part); 60-minute refractory; trade the side the score points to at the next minute bar's open, row 284's ride (+-0.25 ADR20, 120 min, costs).
T2 (the break): for every row 284 wake-up trigger, the score read before the burst's 15-minute window began: does its sign match the break?
Stages: selftest | count (episodes and events only) | run (logs ONE look first, hr-023). Needs row 288's `buckets` cache.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/push_scorecard.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402
import stalled_push as SP  # noqa: E402
import ease_asym as EA  # noqa: E402

FAMILY = 'push_scorecard_20261204'
PREREG = 'docs/PUSH_SCORECARD_PREREG_20261204.md'
EXPLORE, ERAS, NS_MIN, NS_B = Q.EXPLORE, W.ERAS, DA.NS_MIN, SP.NS_B
EP_GAP_B, LOOK_MIN, T_LO, T_HI, EXT_PCT, MIN_S, REFRACT, PRE_MIN, FLOOR, HIT_FLOOR, SEED = 3, 60, 1 / 3, 2 / 3, 0.95, 2, 60, 14, 0.05, 0.03, 291_001
LEVELS = (1, 2, 3, 4)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'push_scorecard')
KEY = ['trade_date', 'part']


# ---------------------------------------------------------------- episodes, score, events (no outcome)
def episodes(G):
    """Graded big pushes of one grid frame. easy / fail are signed evidence: + = up, - = down."""
    R, _ = SP.events(G)                                                        # readings + dn_big (progress of every big push); its F / C events are not used
    q = Q.prior_quantiles(R, 'dn_big', [T_LO, T_HI])
    ns, g = R.ns.to_numpy(), R._g.to_numpy()
    keep, last = [], {}
    for i in np.flatnonzero(R.dn_big.notna().to_numpy() & np.isfinite(q[:, 0])):
        if g[i] in last and ns[i] - last[g[i]] < EP_GAP_B * NS_B:
            continue
        last[g[i]] = ns[i]; keep.append(i)
    E = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'adr', 'net', 'dn']].copy()
    side, dn = np.sign(E.net.to_numpy()), E.dn.to_numpy()
    E['easy'] = side * (dn >= q[keep, 1])                                      # the pushing side moved it easily: evidence for its side
    E['fail'] = -side * (dn <= q[keep, 0])                                     # the pushing side got nowhere: evidence for the other side
    E['e'] = E.easy + E.fail
    return E.reset_index(drop=True)


def score(E):
    """Trailing 60-minute sums of the evidence within each (trade date, part), the current episode included."""
    E = E.sort_values('ns', kind='stable').reset_index(drop=True)
    ns = E.ns.to_numpy(); out = {c: np.zeros(len(E)) for c in ('S', 'S_easy', 'S_fail')}
    for idx in E.groupby(KEY, sort=False).indices.values():
        t = ns[idx]; lo = np.searchsorted(t, t - LOOK_MIN * NS_MIN, 'right')
        for c, src in (('S', 'e'), ('S_easy', 'easy'), ('S_fail', 'fail')):
            cs = np.r_[0.0, np.cumsum(E[src].to_numpy(float)[idx])]
            out[c][idx] = cs[1:] - cs[lo]
    return E.assign(**out)


def next_bar(ns):
    """Start of the first minute bar that begins at or after the episode's 10-second bucket has ended."""
    return -(-(np.asarray(ns) + NS_B) // NS_MIN) * NS_MIN


def take(E, mask):
    """First masked episode per (trade date, part), then none for 60 minutes; direction = the side the score points to."""
    ns, key = E.ns.to_numpy(), pd.factorize(pd.MultiIndex.from_frame(E[KEY]))[0]
    keep, last = [], {}
    for i in np.flatnonzero(np.asarray(mask)):
        if key[i] in last and ns[i] - last[key[i]] < REFRACT * NS_MIN:
            continue
        last[key[i]] = ns[i]; keep.append(i)
    T = E.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'contract', 'adr', 'S', 'S_easy', 'S_fail']].copy()
    T['s'] = np.sign(T.S).astype(int)
    T['both'] = (np.sign(T.S_easy) == T.s) & (np.sign(T.S_fail) == T.s)        # the user's full pattern: one side fails AND the other moves it easily
    T['start_ns'] = next_bar(T.ns.to_numpy())
    return T.reset_index(drop=True)


def ext_events(E):
    aS = E.S.abs()
    thr = Q.prior_quantiles(E.assign(aS=aS), 'aS', [EXT_PCT])[:, 0]
    return take(E, (aS >= MIN_S) & (aS >= thr))


def level_events(E, k):
    return take(E, E.S.abs() >= k)


def lean_before(E, Tg):
    """For each wake-up trigger: the score just before its 15-minute window began (pre) and at the trigger bar's close (at)."""
    by = {k: (x.ns.to_numpy(), {c: np.r_[0.0, np.cumsum(x[c].to_numpy(float))] for c in ('e', 'easy', 'fail')}) for k, x in E.groupby(KEY)}
    rows = []
    for d, p, ns, s in zip(Tg.trade_date, Tg.part, Tg.ns.to_numpy(), Tg.s.to_numpy()):
        if (d, p) not in by:
            rows.append((d, p, s, 0.0, 0.0, 0.0, 0.0)); continue
        t, cs = by[(d, p)]
        def win(end):                                                           # episodes whose bucket had ended by `end`, in the 60 minutes before it
            hi, lo = np.searchsorted(t, end - NS_B, 'right'), np.searchsorted(t, end - LOOK_MIN * NS_MIN, 'right')
            return {c: cs[c][hi] - cs[c][min(lo, hi)] for c in cs}
        a, b = win(ns - PRE_MIN * NS_MIN), win(ns + NS_MIN)
        rows.append((d, p, s, a['e'], a['easy'], a['fail'], b['e']))
    return pd.DataFrame(rows, columns=['trade_date', 'part', 's', 'S_pre', 'easy_pre', 'fail_pre', 'S_at'])


def collect(root):
    Es = []
    for lo, G in SP.chunks(root):
        E = episodes(G); Es.append(E[E.trade_date >= lo])
        print(root, lo, len(Es[-1]), flush=True)
        del G, E; gc.collect()
    return score(pd.concat(Es, ignore_index=True))


def counts(E):
    T = ext_events(E)
    return {p: dict(episodes=int((E.part == p).sum()), days=int(E[E.part == p].trade_date.nunique()),
                    easy=int((E[E.part == p].easy != 0).sum()), got_nowhere=int((E[E.part == p].fail != 0).sum()),
                    abs_score_share={str(k): float((E[E.part == p].S.abs() >= k).mean()) for k in LEVELS},
                    events=int((T.part == p).sum()), points_up=int(((T.part == p) & (T.s == 1)).sum()), points_down=int(((T.part == p) & (T.s == -1)).sum()),
                    both_halves=int(((T.part == p) & T.both).sum()),
                    per_year={str(y): int(n) for y, n in T[T.part == p].trade_date.dt.year.value_counts().sort_index().items()}) for p in ('RTH', 'GLX')}


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        E = collect(root); E.to_parquet(os.path.join(OUT, f'episodes_{root}.parquet'))
        out[root] = counts(E)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES every trade (10-second grid) + 1-min bars {EXPLORE[0]}..{EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Push scorecard: graded big pushes (got nowhere / moved easily) summed over 60 minutes; T1 trade the side an extreme score points to, T2 score before a wake-up trigger vs the break direction; two-sided; RTH, Globex',
        script='scripts/edge_plan/push_scorecard.py', prereg=PREREG, claimSlug=FAMILY, ref='push_scorecard_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def outcomes(root, E, levels=False):
    B = W.explore_minutes(root)
    out = dict(T=EA.with_rides(B, ext_events(E)), L=lean_before(E, Q.triggers(B)))
    if levels:
        out['levels'] = {k: EA.with_rides(B, level_events(E, k)) for k in LEVELS}
    return out


def trio(X):
    return [int(len(X)), float(X.ride_a.mean()) if len(X) else float('nan'), float(X.usd.mean()) if len(X) else float('nan')]


def t1_stat(X, Y, lv):
    m = Q.boot_mean(X.ride_a.to_numpy(float), X.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(X.ride_a.to_numpy(float), X.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    return dict(effect=float(X.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=EA.two_sided(m), p_month=EA.two_sided(mm),
                n=int(len(X)), days=int(X.trade_date.nunique()), usd=float(X.usd.mean()), usd_rev=float(X.usd_rev.mean()), mde=2.80 * float(np.std(m)),
                eras={k: float(X[(X.trade_date >= lo) & (X.trade_date <= hi)].ride_a.mean()) for k, lo, hi in ERAS}, es=float(Y.ride_a.mean()),
                by_side={'score points up (long)': trio(X[X.s == 1]), 'score points down (short)': trio(X[X.s == -1])},
                by_halves={'one side fails AND the other moves it easily': trio(X[X.both]), 'one half only': trio(X[~X.both])},
                first_time_score_reaches={f'{k}+' if k == LEVELS[-1] else str(k): trio(v) for k, v in lv.items()})


def hits(X, col):
    Z = X[X[col] != 0]
    return [int(len(Z)), float((np.sign(Z[col]) == Z.s).mean()) if len(Z) else float('nan')]


def t2_stat(L, Ls):
    X, Y = L[L.S_pre != 0], Ls[Ls.S_pre != 0]
    h = (np.sign(X.S_pre) == X.s).to_numpy(float)
    m = Q.boot_mean(h - 0.5, X.trade_date.to_numpy(), seed=SEED)
    a = X.S_pre.abs()
    return dict(effect=float(h.mean() - 0.5), hit=float(h.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=EA.two_sided(m),
                n=int(len(X)), triggers=int(len(L)), mde=2.80 * float(np.std(m)),
                eras={k: float(h[((X.trade_date >= lo) & (X.trade_date <= hi)).to_numpy()].mean() - 0.5) for k, lo, hi in ERAS},
                es=float((np.sign(Y.S_pre) == Y.s).mean() - 0.5),
                by_count={'1': hits(X[a == 1], 'S_pre'), '2': hits(X[a == 2], 'S_pre'), '3+': hits(X[a >= 3], 'S_pre')},
                halves={'who moved it easily': hits(L, 'easy_pre'), 'who got nowhere': hits(L, 'fail_pre')},
                at_the_break=dict(hit=hits(L, 'S_at'), mean_score_toward_break_before=float((L.s * L.S_pre).mean()), mean_score_toward_break_at=float((L.s * L.S_at).mean())))


def tests(N, E):
    res = {}
    for p in ('RTH', 'GLX'):
        res[f'T1_{p}'] = t1_stat(N['T'][N['T'].part == p], E['T'][E['T'].part == p], {k: v[v.part == p] for k, v in N['levels'].items()})
        res[f'T2_{p}'] = t2_stat(N['L'][N['L'].part == p], E['L'][E['L'].part == p])
    for (k, r), a in zip(res.items(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect']); same = all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
        r['holm'] = float(a)
        if k[:2] == 'T1':
            r['lead'] = bool(a < 0.10 and abs(r['effect']) >= FLOOR and same and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
            r['direction'] = 'with the score' if sg > 0 else 'against the score'
        else:
            r['pass'] = bool(a < 0.10 and abs(r['effect']) >= HIT_FLOOR and same)
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Es = {r: pd.read_parquet(os.path.join(OUT, f'episodes_{r}.parquet')) for r in ('NQ', 'ES')}      # the count stage's outcome-free episodes
    N = outcomes('NQ', Es['NQ'], levels=True); N['T'].to_parquet(os.path.join(OUT, 'events_NQ.parquet')); N['L'].to_parquet(os.path.join(OUT, 'breaks_NQ.parquet'))
    E = outcomes('ES', Es['ES']); E['T'].to_parquet(os.path.join(OUT, 'events_ES.parquet'))
    res = tests(N, E)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k, r in res.items():
        if k[:2] == 'T1':
            print(f"{k}: ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] two-sided p {r['p']:.4f} Holm {r['holm']:.3f} month-p {r['p_month']:.4f} n {r['n']} / {r['days']} d "
                  f"$ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} MDE {r['mde']:.3f} eras {json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} | "
                  f"{r['by_side']} | {r['by_halves']} | first time the score reaches {r['first_time_score_reaches']} | LEAD {r['lead']} ({r['direction']})")
        else:
            print(f"{k}: score matched the break {r['hit']:.3f} ({r['effect']:+.3f} vs a coin) [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] two-sided p {r['p']:.4f} Holm {r['holm']:.3f} "
                  f"n {r['n']} of {r['triggers']} triggers MDE {r['mde']:.3f} eras {json.dumps({e: round(v, 3) for e, v in r['eras'].items()})} ES {r['es']:+.3f} | by count {r['by_count']} | "
                  f"{r['halves']} | at the break {r['at_the_break']} | PASS {r['pass']}")


# ---------------------------------------------------------------- selftest (synthetic only)
def psynth(n_days, seed, plant=False, lam=0.02):
    """RTH-only 10-s grid, random flow. plant: on ~half the days three rounds, four minutes apart, of 'buyers push and get nowhere, then
    sellers push and it gives way', followed by a 40-minute fall."""
    rng = np.random.default_rng(seed); nb = 2340; n = n_days * nb
    sv = rng.normal(0, 10, n).round(); r = lam * sv + rng.normal(0, 0.5, n)
    for d in range(n_days if plant else 0):
        if rng.random() < 0.5:
            b0 = d * nb + int(rng.integers(500, 1500))
            for a in (b0, b0 + 24, b0 + 48):
                sv[a:a + 3] = 80; r[a:a + 3] = -0.1; sv[a + 9:a + 12] = -80; r[a + 9:a + 12] = -1.2
            r[b0 + 72:b0 + 312] -= 0.15
    c = 20000.0 + np.cumsum(r); o = np.r_[20000.0, c[:-1]]
    days = pd.bdate_range('2024-01-02', periods=n_days)
    t0 = np.repeat([pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:30', tz=DA.ET).tz_convert('UTC').as_unit('ns').value for d in days], nb)
    i = np.tile(np.arange(nb), n_days)
    return pd.DataFrame({'ns': t0 + i * NS_B, 'trade_date': np.repeat(days, nb), 'clock': 571 + i // 6, 'contract': 'NQH24', 'adr': 30.0, 'bad': False,
                         'open': o, 'high': np.maximum(o, c), 'low': np.minimum(o, c), 'close': c, 'vol': np.abs(sv) + 5, 'sv': sv, 'n': 5.0})


def minutes_from_grid(G):
    return G.assign(m=G.ns.to_numpy() // NS_MIN * NS_MIN).groupby('m', sort=True).agg(
        open=('open', 'first'), high=('high', 'max'), low=('low', 'min'), close=('close', 'last'), trade_date=('trade_date', 'first'),
        clock=('clock', 'first'), contract=('contract', 'first')).rename_axis('ns').reset_index()


def selftest():
    d = pd.Timestamp('2024-01-02')
    E = pd.DataFrame({'ns': np.array([0, 10, 20, 70, 75]) * NS_MIN, 'trade_date': d, 'part': 'RTH', 'e': [-1, -1, -1, -1, 1], 'easy': [-1, 0, -1, 0, 1], 'fail': [0, -1, 0, -1, 0]})
    S = score(E)
    assert list(S.S) == [-1, -2, -3, -2, -1] and list(S.S_easy) == [-1, -1, -2, -1, 0] and list(S.S_fail) == [0, -1, -1, -1, -1]
    assert list(next_bar(np.array([5 * NS_MIN, 5 * NS_MIN + 4 * NS_B, 5 * NS_MIN + 5 * NS_B]))) == [6 * NS_MIN] * 3
    Tg = pd.DataFrame({'trade_date': d, 'part': 'RTH', 'ns': np.array([40, 24]) * NS_MIN, 's': [-1, -1]})
    L = lean_before(E.iloc[:3], Tg)
    assert list(L.S_pre) == [-3, -1] and list(L.S_at) == [-3, -3]
    print('S1 score, entry bar and the read before a break exact on hand-built episodes')
    G = psynth(40, 1); E1 = score(episodes(G)); t0 = G.ns.iloc[39 * 2340 + 1200]
    G2 = G.copy(); late = G2.ns > t0
    G2.loc[late, ['sv', 'n']] *= 7; G2.loc[late, SP.PX] += 50
    E2 = score(episodes(G2)); cols = ['ns', 'e', 'S', 'S_easy', 'S_fail']
    a, b = E1[E1.ns <= t0][cols], E2[E2.ns <= t0][cols]
    assert len(a) > 50 and len(a) == len(b) and np.allclose(a.to_numpy(float), b.to_numpy(float))
    print('S2 causal ok (%d episodes before the change are identical)' % len(a))
    G = psynth(300, 2); T = EA.with_rides(minutes_from_grid(G), ext_events(score(episodes(G))))
    print('S3 null: events %d, ride %+.3f (bound %.3f)' % (len(T), T.ride_a.mean(), 3 / np.sqrt(len(T))))
    assert len(T) >= 30 and abs(T.ride_a.mean()) < 3 / np.sqrt(len(T))
    G = psynth(300, 3, plant=True); E = score(episodes(G)); T = EA.with_rides(minutes_from_grid(G), ext_events(E)); f = T[T.s == -1]
    m = Q.boot_mean(f.ride_a.to_numpy(float), f.trade_date.to_numpy())
    print('S4 planted (buyers fail, sellers move it, three rounds, then a fall): down-pointing events %d (both halves %d), ride %+.3f, p %.4f; up-pointing %d' % (
        len(f), int(f.both.sum()), f.ride_a.mean(), W.pval(m), int((T.s == 1).sum())))
    assert len(f) >= 30 and f.ride_a.mean() > 0.3 and W.pval(m) < 0.01 and f.both.mean() > 0.5
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
