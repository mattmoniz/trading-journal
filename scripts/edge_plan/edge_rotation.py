"""Register row 381 (family edge_rotation_20261207, six counted tests; plan docs/EDGE_ROTATION_PREREG_20261207.md). The user 2026-12-07: "I just feel like the market is like a
rotating sort of lake of edge" and "I don't know what time frames you should be testing for rotations. It could be daily, weekly, monthly, annually, hourly ... Who knows".
DOES A RULE'S RECENT RECORD SAY ANYTHING ABOUT ITS NEXT TRADES, AT ANY TIME SCALE? Every saved per-trade book on NQ 2016-10..2025-05 (the setup library of rows 310 / 317 / 318,
the break family, the overnight breaks, the strong open, the afternoon carry-on): no bar is loaded, no rule is re-run.
  result  z = a trade's gross move per ADR20, divided by its rule's own standard deviation (so no rule dominates)
  scales  SAME DAY (the rule's earlier trades today that were already finished) | the last 1 / 5 / 21 / 63 / 252 trading days (through yesterday)
  switch  B (counted): ON when the rule's mean over the scale is above ITS OWN mean over everything before; OFF when below. Causal.
  gap     per rule, mean z of ON trades minus OFF trades; pooled over rules with weight n_on n_off / (n_on + n_off)
  counted six gaps, TWO-SIDED (carries on, or comes back), block bootstrap over time (blocks of 21 trading days; 63 for the quarter and year scales), Holm 0.10
  described: A the plain switch (ON when the recent mean is above zero), in dollars against taking every trade; C the best third of rules by recent record against the worst third;
             halves; the gap when the order of the days is shuffled (what no stretches at all would give)
Stages: selftest | run (logs ONE look first, hr-023) | audit (a trade-by-trade second method, no new outcome)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_rotation.py <stage>"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import afternoon_carry_vault as AC  # noqa: E402

L = AC.L
EP = os.path.join(L.V.ROOT, 'scratch', 'edge_plan')
OUT = os.path.join(EP, 'edge_rotation')
FAMILY, PREREG, CLAIM = 'edge_rotation_20261207', 'docs/EDGE_ROTATION_PREREG_20261207.md', 'edge_rotation_20261207'
LO, HI, SPLIT = '2016-10-07', '2025-05-16', '2021-01-01'
SCALES = {'1 day': 1, '1 week': 5, '1 month': 21, '1 quarter': 63, '1 year': 252}
MIN_N = {1: 1, 5: 3, 21: 8, 63: 15, 252: 30}
BLOCK = {0: 21, 1: 21, 5: 21, 21: 21, 63: 63, 252: 63}
MIN_EXP, MIN_STATE, N_BOOT, N_PERM, ALPHA = 60, 30, 2000, 300, 0.10
ADR_FULL_NOW = 941.4                                               # the FULL-session ADR20 for the next session, nightly store through 2026-12-04 (look 1039); the library divides by the full-session ADR20
MIN120 = 120 * 60_000_000_000


# ---------------------------------------------------------------- the library (saved books only)
def library():
    """rule -> DataFrame(trade_date, e, end, x, mult): entry and end in ns, x = gross per ADR20 (before cost), mult = dollars per unit on one MNQ today."""
    out = {}

    def add(name, D, e, end=None, x=None, mult=2 * ADR_FULL_NOW):
        e = np.asarray(e, np.int64); F = pd.DataFrame({'trade_date': pd.to_datetime(D.trade_date).to_numpy(), 'e': e, 'end': (e + MIN120) if end is None else np.asarray(end, np.int64),
                                                       'x': (D.gross / D.adr).to_numpy(float) if x is None else np.asarray(x, float), 'mult': mult})
        F = F[np.isfinite(F.x) & (F.trade_date >= pd.Timestamp(LO)) & (F.trade_date <= pd.Timestamp(HI))].sort_values(['trade_date', 'e'], kind='stable').reset_index(drop=True)
        assert name not in out
        if len(F) >= 300:
            out[name] = F
    G = pd.read_parquet(os.path.join(EP, 'good_list', 'calib_NQ.parquet'))
    for c, D in G.groupby('cell', sort=True):
        add('GL1:' + c, D, D.start_ns)
    skip = {'FA_GLINE', 'MPDB'}                                    # superseded by their corrected books (_11, _C)
    for f in sorted(glob.glob(os.path.join(EP, 'good_list_r2', 'rides_*.parquet'))) + sorted(glob.glob(os.path.join(EP, 'good_list_r2b', 'rides_*.parquet'))):
        D = pd.read_parquet(f)
        for c, d in D.groupby('cell', sort=True):
            if c not in skip:
                add('GL2:' + c, d, d.start_ns)
    for f in ('trades_NQ_BASE_with', 'trades_NQ_MID_with', 'trades_NQ_OPP_with', 'trades_NQ_RE_with'):
        D = pd.read_parquet(os.path.join(EP, 'break_more_trades', f + '.parquet'))
        for c, d in D.groupby('cell', sort=True):
            add('BRK:' + c, d, d.ns, d.end_ns)
    for f in ('trades_NQ_EVE_with', 'trades_NQ_GIB_with'):
        D = pd.read_parquet(os.path.join(EP, 'globex_break_run', f + '.parquet'))
        for c, d in D.groupby('cell', sort=True):
            add('GBX:' + c, d, d.ns, d.end_ns)
    S = pd.read_parquet(os.path.join(EP, 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet')); S = S[S.fifth.astype(bool)]; add('STRONG_OPEN', S, S.start_ns)
    A = pd.read_parquet(os.path.join(AC.OUT, 'calib_days.parquet')); A = A[A.strong]
    e = (pd.to_datetime(A.trade_date).dt.tz_localize('America/New_York') + pd.Timedelta(minutes=AC.T_DEC)).dt.tz_convert('UTC').dt.tz_localize(None).astype('datetime64[ns]').astype('int64').to_numpy()
    add('AFTERNOON_CARRY', A, e, e + (AC.T_EXIT - AC.T_DEC) * 60_000_000_000, x=np.sign(A.M) * A.R, mult=2 * AC.ADR_CASH_NOW)
    return out


def panel(lib):
    days = pd.DatetimeIndex(sorted(set().union(*[set(F.trade_date) for F in lib.values()]))); ix = {d: i for i, d in enumerate(days)}; names = list(lib); R, T = len(names), len(days)
    Z, N, U = np.zeros((R, T)), np.zeros((R, T)), np.zeros((R, T)); tr = {}
    for r, n in enumerate(names):
        F = lib[n]; sd = F.x.std(ddof=1); t = F.trade_date.map(ix).to_numpy(); z = (F.x / sd).to_numpy()
        np.add.at(Z[r], t, z); np.add.at(N[r], t, 1.0); np.add.at(U[r], t, (F.x * F.mult - 3.0).to_numpy()); tr[n] = (t, z, F.e.to_numpy(), F.end.to_numpy())
    return names, days, Z, N, U, tr


# ---------------------------------------------------------------- pure pieces
def labels(Z, N, W):
    """Day-level, causal. For each rule and day: the mean over the W trading days before, the mean over everything before, and whether both can be read."""
    R, T = Z.shape; cZ = np.concatenate([np.zeros((R, 1)), np.cumsum(Z, 1)], 1); cN = np.concatenate([np.zeros((R, 1)), np.cumsum(N, 1)], 1); t = np.arange(T); lo = np.maximum(t - W, 0)
    ts, tn, es, en = cZ[:, t] - cZ[:, lo], cN[:, t] - cN[:, lo], cZ[:, t], cN[:, t]
    first = np.where((N > 0).any(1), (N > 0).argmax(1), T); hist = (t[None, :] - first[:, None]) >= max(126, 2 * W)
    with np.errstate(invalid='ignore', divide='ignore'):
        tm, em = ts / tn, es / en
    ok = (tn >= MIN_N[W]) & (en >= MIN_EXP) & hist & (t[None, :] >= W)
    return tm, em, ok


def same_day(tr, names, T, Z, N):
    """Trade-level, causal: ON when the mean of the rule's earlier trades today that had ended before this entry is above its mean over everything before today."""
    R = len(names); cZ = np.concatenate([np.zeros((R, 1)), np.cumsum(Z, 1)], 1); cN = np.concatenate([np.zeros((R, 1)), np.cumsum(N, 1)], 1)
    Zon, Non, Zof, Nof = (np.zeros((R, T)) for _ in range(4)); first = np.where((N > 0).any(1), (N > 0).argmax(1), T)
    for r, n in enumerate(names):
        t, z, e, end = tr[n]; cut = np.flatnonzero(np.diff(t)) + 1; st = np.concatenate([[0], cut]); en_ = np.concatenate([cut, [len(t)]])
        for a, b in zip(st, en_):
            d = t[a]
            if b - a < 2 or cN[r, d] < MIN_EXP or d - first[r] < 126:
                continue
            norm = cZ[r, d] / cN[r, d]
            for i in range(a + 1, b):
                done = end[a:i] <= e[i]
                if done.any():
                    m = z[a:i][done].mean()
                    if m > norm:
                        Zon[r, d] += z[i]; Non[r, d] += 1
                    elif m < norm:
                        Zof[r, d] += z[i]; Nof[r, d] += 1
    return Zon, Non, Zof, Nof


def gap(Zon, Non, Zof, Nof, idx=None):
    if idx is not None:
        Zon, Non, Zof, Nof = Zon[:, idx], Non[:, idx], Zof[:, idx], Nof[:, idx]
    so, no, sf, nf = Zon.sum(1), Non.sum(1), Zof.sum(1), Nof.sum(1); use = (no >= MIN_STATE) & (nf >= MIN_STATE)
    if not use.any():
        return np.nan, 0, 0, 0
    g = so[use] / no[use] - sf[use] / nf[use]; w = no[use] * nf[use] / (no[use] + nf[use])
    return float((g * w).sum() / w.sum()), int(use.sum()), int(no[use].sum()), int(nf[use].sum())


def blocks(T, b, rng):
    k = int(np.ceil(T / b)); s = rng.integers(0, T - b + 1, size=k)
    return (s[:, None] + np.arange(b)[None, :]).ravel()[:T]


def state_arrays(Z, N, W):
    tm, em, ok = labels(Z, N, W); on = ok & (tm > em); off = ok & (tm < em)
    return Z * on, N * on, Z * off, N * off


def test(arr, T, b, days, seed):
    g, nr, n_on, n_off = gap(*arr); rng = np.random.default_rng(seed); bs = np.array([gap(*arr, idx=blocks(T, b, rng))[0] for _ in range(N_BOOT)]); bs = bs[np.isfinite(bs)]
    p = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean()))); h = np.asarray(days < pd.Timestamp(SPLIT))
    return dict(gap_sd_units=round(g, 5), rules=nr, on_trades=n_on, off_trades=n_off, p_two=round(max(p, 1.0 / len(bs)), 4), ci90=[round(float(np.percentile(bs, 5)), 5), round(float(np.percentile(bs, 95)), 5)], se=round(float(bs.std()), 5),
                halves=[round(gap(*arr, idx=np.flatnonzero(h))[0], 5), round(gap(*arr, idx=np.flatnonzero(~h))[0], 5)], direction='carries on' if g > 0 else 'comes back')


def verdict(g, p_raw, p_holm, halves):
    same = all(np.isfinite(h) and np.sign(h) == np.sign(g) for h in halves)
    if p_holm <= ALPHA and same:
        return 'SHOWN'
    return 'LEAN' if p_raw <= ALPHA and same else 'NOT SHOWN'


def shuffled(Z, N, W, n, seed):
    """What no stretches at all would give: the gap after the order of the days is shuffled (every rule together)."""
    rng = np.random.default_rng(seed); T = Z.shape[1]; out = []
    for _ in range(n):
        p = rng.permutation(T); out.append(gap(*state_arrays(Z[:, p], N[:, p], W))[0])
    out = np.array(out); out = out[np.isfinite(out)]
    return dict(mean=round(float(out.mean()), 5), sd=round(float(out.std()), 5))


def plain_switch(Z, N, U, W):
    """A, described: ON when the recent mean is above zero. Dollars a trade on one MNQ today after 3 dollars, ON against OFF against every scored trade."""
    tm, em, ok = labels(Z, N, W); on = ok & (tm > 0); off = ok & (tm <= 0); f = lambda m: round(float((U * m).sum() / max((N * m).sum(), 1)), 2)   # noqa: E731
    return dict(on_usd=f(on), on_trades=int((N * on).sum()), off_usd=f(off), off_trades=int((N * off).sum()), all_usd=f(ok), on_share=round(float((N * on).sum() / max((N * ok).sum(), 1)), 3))


def top_bottom(Z, N, W, b, seed):
    """C, described: each day the best third of rules by their recent mean against the worst third (at least 9 readable rules), the gap in that day's results."""
    tm, em, ok = labels(Z, N, W); T = Z.shape[1]; D = np.full(T, np.nan)
    for t in range(T):
        v = ok[:, t]
        if v.sum() < 9:
            continue
        q1, q2 = np.quantile(tm[v, t], [1 / 3, 2 / 3]); top = v & (tm[:, t] >= q2); bot = v & (tm[:, t] <= q1)
        if N[top, t].sum() > 0 and N[bot, t].sum() > 0:
            D[t] = Z[top, t].sum() / N[top, t].sum() - Z[bot, t].sum() / N[bot, t].sum()
    d = D[np.isfinite(D)]; rng = np.random.default_rng(seed); bs = np.array([d[blocks(len(d), b, rng)].mean() for _ in range(N_BOOT)])
    return dict(days=int(len(d)), gap_sd_units=round(float(d.mean()), 5), se=round(float(bs.std()), 5), p_two=round(float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean()))), 4))


# ---------------------------------------------------------------- stages
def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ, saved per-trade books only (no bar loaded)', kind='EXPLORE', tests=6, script='scripts/edge_plan/edge_rotation.py', prereg=PREREG, claimSlug=CLAIM,
                             label="row 381: does a rule's recent record say anything about its next trades, at six time scales (the user's rotating-edge idea); two-sided, Holm 0.10", ref='register row 381',
                             notes={'reads': 'saved books of rows 310 / 317 / 318 / 325 / 346 / 323 / 296 / 379'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    lib = library(); names, days, Z, N, U, tr = panel(lib); T = len(days); print('look', open(mk).read().strip(), '| rules', len(names), '| trades', int(N.sum()), '| days', T, flush=True)
    res = {'library': {n: int(len(lib[n])) for n in names}, 'counted': {}, 'described': {}}
    arrs = {'same day': (same_day(tr, names, T, Z, N), 0)}; arrs.update({k: (state_arrays(Z, N, W), W) for k, W in SCALES.items()})
    for i, (k, (arr, W)) in enumerate(arrs.items()):
        res['counted'][k] = test(arr, T, BLOCK[W], days, 381 + i)
        if W:
            res['described'][k] = dict(shuffled_days=shuffled(Z, N, W, N_PERM, 900 + i), plain_switch=plain_switch(Z, N, U, W), top_against_bottom_third=top_bottom(Z, N, W, BLOCK[W], 700 + i) if W >= 5 else None)
    order = sorted(res['counted'], key=lambda k: res['counted'][k]['p_two']); runp = 0.0
    for i, k in enumerate(order):
        runp = max(runp, min(1.0, (6 - i) * res['counted'][k]['p_two'])); c = res['counted'][k]; c['p_holm'] = round(runp, 4)
    for k, c in res['counted'].items():
        c['verdict'] = verdict(c['gap_sd_units'], c['p_two'], c['p_holm'], c['halves'])
    res['look'] = open(mk).read().strip(); np.savez_compressed(os.path.join(OUT, 'panel.npz'), Z=Z, N=N, U=U, days=days.strftime('%Y-%m-%d').to_numpy(), names=np.array(names))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k in arrs:
        print(k, json.dumps(res['counted'][k])); print('   ', json.dumps(res['described'].get(k)))


def audit():
    """Second method for the day scales: trade by trade with explicit windows (no cumulative sums), every rule; must equal the saved gaps."""
    lib = library(); names, days, Z, N, U, tr = panel(lib); saved = json.load(open(os.path.join(OUT, 'result.json')))['counted']
    for k, W in SCALES.items():
        num = den = 0.0; nr = 0
        for n in names:
            t, z, _, _ = tr[n]; first = t.min(); on, off = [], []
            for d in np.unique(t):
                if d < W or d - first < max(126, 2 * W):
                    continue
                prev = z[t < d]; win = z[(t >= d - W) & (t < d)]
                if len(prev) < MIN_EXP or len(win) < MIN_N[W]:
                    continue
                a, b = win.mean(), prev.mean(); today = z[t == d]
                (on if a > b else off if a < b else []).extend(today)
            if len(on) >= MIN_STATE and len(off) >= MIN_STATE:
                w = len(on) * len(off) / (len(on) + len(off)); num += w * (np.mean(on) - np.mean(off)); den += w; nr += 1
        g = num / den; print(f'{k}: second method {g:+.5f} on {nr} rules | saved {saved[k]["gap_sd_units"]:+.5f}'); assert abs(g - saved[k]['gap_sd_units']) < 2e-5 and nr == saved[k]['rules'], k
    print('audit: the five day scales equal the saved gaps')


def selftest():
    rng = np.random.default_rng(3); T = 1500
    def one(z, n=None):                                                                                                   # noqa: E306
        Zs = np.asarray(z, float)[None, :]; Ns = np.ones_like(Zs) if n is None else np.asarray(n, float)[None, :]
        return {W: gap(*state_arrays(Zs, Ns, W))[0] for W in (1, 5, 21, 63)}
    g = [one(rng.normal(0.05, 1, T)) for _ in range(40)]; assert all(abs(np.mean([q[W] for q in g])) < 0.04 for W in (1, 5, 21, 63))                    # 1 no stretches: every gap is about zero on average
    reg = np.where((np.arange(T) // 150) % 2 == 0, 0.5, -0.5); gr = one(reg + rng.normal(0, 1, T)); assert gr[21] > 0.15 and gr[63] > 0.1                  # 2 150-day regimes: the month and quarter switches see them
    alt = np.where(np.arange(T) % 2 == 0, 1.0, -1.0) + rng.normal(0, 0.3, T); assert one(alt)[1] < -1.0                                                    # 3 a day-to-day flip-flop reads as 'comes back' at one day
    Zs = rng.normal(0, 1, (1, T)); Ns = np.ones((1, T)); tm, em, ok = labels(Zs, Ns, 21); Z2 = Zs.copy(); Z2[0, 900] += 50; tm2, em2, _ = labels(Z2, Ns, 21)
    assert tm[0, 900] == tm2[0, 900] and em[0, 900] == em2[0, 900] and tm2[0, 901] != tm[0, 901] and not ok[0, :126].any()                                # 4 causal: a day's own result never enters its own label; no label in the first 126 days
    assert verdict(0.05, 0.01, 0.06, [0.02, 0.07]) == 'SHOWN' and verdict(-0.05, 0.04, 0.24, [-0.02, -0.07]) == 'LEAN' and verdict(0.05, 0.01, 0.06, [-0.02, 0.07]) == 'NOT SHOWN'   # 5 the frozen verdict
    b = blocks(1000, 21, rng); assert len(b) == 1000 and b.min() >= 0 and b.max() < 1000                                                                   # 6 the block resample stays inside the days
    e = np.array([0, 10, 200, 400], np.int64) * 60_000_000_000; tr = {'r': (np.array([200, 200, 200, 200]), np.array([1.0, -1.0, 3.0, 5.0]), e, e + MIN120)}
    Zd = np.zeros((1, 201)); Nd = np.zeros((1, 201)); Zd[0, :200] = 0.0; Nd[0, :200] = 1.0; Zo, No, Zf, Nf = same_day(tr, ['r'], 201, Zd, Nd)
    assert No[0, 200] == 1 and Zo[0, 200] == 5.0 and Nf[0, 200] == 0                                                                                       # 7 same day: only finished earlier trades count (the 3rd sees one finished trade at +1... its mean ties nothing; the 4th sees +1, -1, 3)
    print('selftest: 7 cases pass')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'audit': audit}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
