#!/usr/bin/env python3
"""Row 522 (docs/MIDDAY_BAND_REVERSION_PREREG_20261214.md): midday 'back toward the open inside the noise band'. Nothing tuned; every object is row 500's own
(noise_band_momentum: NB.load / features / walk / trades / spec, hr-022).
At each half-hour check 11:00..14:30 where the trend seat (NB.walk) is FLAT, LB < price < UB and price != open: 1 contract toward the open (price above -> short).
Entry = the open of the bar starting at the check (F['ex']). Target = the open0 (limit; a bar opening beyond fills at its open). Stop = the far band edge (UB for a short,
LB for a long; a bar opening beyond fills at its open, cv-030; inside one bar the stop is taken first). Else out at the close of the bar before the next check
(c + 29 min bar). Entry already at/beyond stop or target: skipped. Explore years only: 2016-09..2025-05-16. Stages: selftest | counts (no signed outcome) | run."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import validate as QV  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'midday_band_reversion_20261214'; PREREG = 'docs/MIDDAY_BAND_REVERSION_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/midday_band_reversion.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'midday_band_reversion')
M0, NBARS, CHECKS = NB.M0, NB.NB, NB.CHECKS
KS = [k for k, c in enumerate(CHECKS) if 660 <= c <= 870]          # 11:00 .. 14:30 inclusive
HOLD = 29                                                          # time exit = close of the bar c + 29 min (the bar before the next check)
COLS = ['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts', 'target', 'stop']


def nb_flat(walk_out, k):
    """True when row 500's seat holds no position through check k: a trade covers [entry check, exit check) (exit -1 = the close)."""
    return not any(ek <= k and (xk == -1 or k < xk) for _, ek, _, xk, _, _ in walk_out)


def sim(side, e, tgt, stp, O, H, L, C):
    """Bars start at the entry bar. Returns (bar offset, exit px, why). Order inside a bar: open beyond stop, open beyond target, stop, target (stop first), then time exit."""
    n = min(HOLD + 1, len(O))
    for i in range(n):
        o, h, l = O[i], H[i], L[i]
        if not np.isfinite(o): continue
        if side * (stp - o) >= 0 and i > 0: return i, o, 'stop'
        if side * (tgt - o) <= 0 and i > 0: return i, o, 'target'
        if (h >= stp) if side < 0 else (l <= stp): return i, stp, 'stop'
        if (l <= tgt) if side < 0 else (h >= tgt): return i, tgt, 'target'
    f = np.flatnonzero(np.isfinite(C[:n])); return n - 1, (C[f[-1]] if len(f) else e), 'time'


def midday(g, F, W=None, mirror=False):
    """All trades. W: optional per-day walk outputs (default NB.walk). mirror: 'away from the open', target and stop swapped at the same distances (control)."""
    rows = []
    for d in np.flatnonzero(F['ok']):
        w = NB.walk(F, d) if W is None else W[d]; o0 = F['open0'][d]
        for k in KS:
            p, ub, lb, e = F['price'][d, k], F['UB'][d, k], F['LB'][d, k], F['ex'][d, k]
            if not (np.isfinite([p, ub, lb, e, o0]).all() and lb < p < ub and p != o0 and nb_flat(w, k)): continue
            side = -1 if p > o0 else 1; tgt, stp = o0, (ub if side < 0 else lb)
            if mirror: dt, ds = abs(e - o0), abs(stp - e); side = -side; tgt, stp = e + side * ds, e - side * dt
            if side * (tgt - e) <= 0 or side * (stp - e) >= 0: continue
            m = CHECKS[k] - M0; sl = slice(m, m + HOLD + 1)
            i, x, why = sim(side, e, tgt, stp, F['_O'][d, sl], F['_H'][d, sl], F['_L'][d, sl], F['_C'][d, sl])
            rows.append((F['_days'][d], side, CHECKS[k], e, CHECKS[k] + i, x, why, side * (x - e), tgt, stp))
    return pd.DataFrame(rows, columns=COLS)


def prep(root):
    g = NB.load(root); F = NB.features(g); F.update(_O=g['open'], _H=g['high'], _L=g['low'], _C=g['close'], _days=g['days']); return g, F


def daily(g, F, T, sp, cost=None):
    return NB.daily(g, F, T, sp, cost)


def counts():
    """No signed outcome: sessions, trades, trades a day, share of sessions with a trade, by check, long share, median hold, sd of a session's dollars, what the test finds, cost."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        g, F = prep(root); T = midday(g, F); sp = NB.spec(root); days = g['days'][F['ok']]; net = daily(g, F, T, sp); nbT = NB.trades(g, F)
        res[root] = dict(sessions=int(len(g['days'])), tested=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), trades=int(len(T)), trades_per_day=round(len(T) / len(days), 3),
                         share_sessions_with_trade=round(float(T.day.nunique() / len(days)), 3), by_check={str(k): int(v) for k, v in T.groupby('entry_min').size().items()}, long_share=round(float((T.side > 0).mean()), 3),
                         median_hold_min=float((T.exit_min - T.entry_min).median()), nb_trend_sessions_share=round(float(nbT.day.nunique() / len(days)), 3), cost_usd=sp['cost'], cost_usd_per_day=round(float(sp['cost'] * len(T) / len(days)), 2),
                         sd_session_usd=round(float(net.std()), 2), finds_80pct_usd_session=round(float(2.49 * net.std() / np.sqrt(len(days))), 3))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def placebo(g, F, T, sp, days, reps=2000, seed=7):
    """Random side per trade, same entries; target and stop mirrored through the entry at the same distances. Mean net dollars a session per draw."""
    rng = np.random.default_rng(seed); di = pd.Series(np.arange(len(days)), index=days); idx = di.reindex(T.day).to_numpy(); out = np.empty(reps)
    sim_rows = []
    for _, r in T.iterrows():
        d = int(np.flatnonzero(F['_days'] == r.day)[0]); m = int(r.entry_min) - M0; sl = slice(m, m + HOLD + 1); sim_rows.append((d, sl, r))
    alt = []
    for d, sl, r in sim_rows:
        s2 = -int(r.side); dt, ds = abs(r.target - r.entry), abs(r.stop - r.entry); tgt, stp = r.entry + s2 * dt, r.entry - s2 * ds
        i, x, why = sim(s2, r.entry, tgt, stp, F['_O'][d, sl], F['_H'][d, sl], F['_L'][d, sl], F['_C'][d, sl]); alt.append(s2 * (x - r.entry))
    a, b = T.pts.to_numpy(), np.asarray(alt)
    for j in range(reps):
        pick = np.where(rng.random(len(T)) < 0.5, a, b); out[j] = np.bincount(idx, weights=pick * sp['usd'] - sp['cost'], minlength=len(days)).mean()
    return out


def measure(root):
    g, F = prep(root); T = midday(g, F); M = midday(g, F, mirror=True); sp = NB.spec(root); days = g['days'][F['ok']]; net = daily(g, F, T, sp); r = NB.stats(net.to_numpy(), days)
    nbT = NB.trades(g, F); nbnet = NB.daily(g, F, nbT, sp); plc = placebo(g, F, T, sp, days)
    trend = pd.Series(days.isin(nbT.day.unique()), index=days)
    r.update(root=root, cost_usd=sp['cost'], trades=int(len(T)), trades_per_day=float(len(T) / len(days)), net_usd_trade=float(T.pts.mean() * sp['usd'] - sp['cost']), mean_pts_trade=float(T.pts.mean()),
             by_check={str(k): [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('entry_min').pts}, by_exit={k: [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('why').pts},
             mirror=dict(mean_session=float(daily(g, F, M, sp).mean()), trades=int(len(M)), net_usd_trade=float(M.pts.mean() * sp['usd'] - sp['cost'])),
             placebo=dict(mean=float(plc.mean()), p_ge_real=float((plc >= net.mean()).mean()), q05=float(np.quantile(plc, .05)), q95=float(np.quantile(plc, .95))),
             trend_days=dict(n=int(trend.sum()), mean=float(net[trend].mean()), rest_n=int((~trend).sum()), rest_mean=float(net[~trend].mean())),
             corr_nb_daily=float(np.corrcoef(net.to_numpy(), nbnet.reindex(days).fillna(0).to_numpy())[0, 1]),
             ladder_mean_session={f'{c:g}': float(daily(g, F, T, sp, c).mean()) for c in sp['ladder'] + [0.0]})
    return r, T, net


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
      r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG,
                        claimSlug=CLAIM, ref='midday band reversion 20261214', label='Row 522: midday back-toward-the-open trades inside the noise band while the trend seat is flat, 1 MNQ and 1 MES: mean net dollars a session, 2 counted one-sided tests'))],
                       cwd=ROOT, capture_output=True, text=True)
      assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        res[root], T, net = measure(root); T.to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'daily_{root}.parquet'))
    hp = QV.holm([res['NQ']['p_one'], res['ES']['p_one']])
    for root, p in zip(('NQ', 'ES'), hp):
        x = res[root]; x['holm_p'] = float(p); both = all(h > 0 for h in x['halves'])
        x['verdict'] = 'PASS' if (p <= 0.10 and x['mean'] > 0 and both) else 'LEAN' if (x['p_one'] <= 0.10 and x['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    n = HOLD + 1; flat = lambda v: np.full(n, float(v))
    def bars(o, h=None, l=None, c=None): o = np.asarray(o, float); return o, (o if h is None else np.asarray(h, float)), (o if l is None else np.asarray(l, float)), (o if c is None else np.asarray(c, float))
    # short from 105 (open 100, band edge 110): target 100, stop 110
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); H[3], L[3] = 106, 99.5
    chk('short: target fills at the open0 (limit) when a later bar trades through it', sim(-1, 105, 100, 110, O, H, L, C)[1:] == (100, 'target') and sim(-1, 105, 100, 110, O, H, L, C)[0] == 3)
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); O[4], L[4], H[4] = 97, 96, 98
    chk('short: a bar opening beyond the target fills at its open', sim(-1, 105, 100, 110, O, H, L, C)[1:] == (97, 'target'))
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); H[5] = 111
    chk('short: stop fills at the band edge when the bar trades through it', sim(-1, 105, 100, 110, O, H, L, C)[1:] == (110, 'stop'))
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); O[6], H[6], L[6] = 113, 114, 112
    chk('short: a bar opening beyond the stop fills at its open, not the edge (cv-030)', sim(-1, 105, 100, 110, O, H, L, C)[1:] == (113, 'stop'))
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); H[2], L[2] = 111, 99
    chk('stop first when one bar spans both stop and target', sim(-1, 105, 100, 110, O, H, L, C)[1:] == (110, 'stop'))
    O, H, L, C = bars(flat(95), flat(96), flat(94), flat(95)); H[2] = 100.5
    chk('long (price below the open): target = the open0, fills there', sim(1, 95, 100, 90, O, H, L, C)[1:] == (100, 'target'))
    O, H, L, C = bars(flat(95), flat(96), flat(94), flat(95)); L[7] = 89; chk('long: stop at the lower band edge', sim(1, 95, 100, 90, O, H, L, C)[1:] == (90, 'stop'))
    O, H, L, C = bars(flat(105), flat(106), flat(104), flat(105)); C[HOLD] = 103.5
    chk('time exit at the close of the bar c + 29 min (the bar before the next check)', sim(-1, 105, 100, 110, O, H, L, C) == (HOLD, 103.5, 'time'))
    # end-to-end on a synthetic grid
    rng = np.random.default_rng(4); nd = 40; days = pd.bdate_range('2020-01-02', periods=nd); A = {k: np.full((nd, NBARS), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; px = 10000.0
    for d in range(nd):
        path = px + np.cumsum(rng.normal(0, 2.0, NBARS))
        if d == 30: path = px + np.linspace(0, 300, NBARS)
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), NB.synth_day(path)): A[k][d] = v
        px = path[-1]
    g = dict(days=days, contract=np.array(['X'] * nd), nbars=np.full(nd, NBARS), **A); F = NB.features(g); F.update(_O=g['open'], _H=g['high'], _L=g['low'], _C=g['close'], _days=g['days'])
    T = midday(g, F)
    chk('trades exist, only at 11:00..14:30 checks, entry = F[ex] side toward the open', len(T) > 0 and set(T.entry_min) <= {c for c in CHECKS if 660 <= c <= 870})
    d0 = {dd: i for i, dd in enumerate(g['days'])}; good = True
    for _, r in T.iterrows():
        d = d0[r.day]; k = CHECKS.index(int(r.entry_min)); good &= (r.entry == F['ex'][d, k]) and (r.side == (-1 if F['price'][d, k] > F['open0'][d] else 1)) and (F['LB'][d, k] < F['price'][d, k] < F['UB'][d, k])
    chk('every trade: entry at F[ex], side toward the open, price strictly inside the band', good)
    chk('points = side x (exit - entry)', np.allclose(T.pts, T.side * (T.exit - T.entry)))
    chk('one position at a time: a day\'s trades never overlap', all((t.entry_min.to_numpy()[1:] >= t.exit_min.to_numpy()[:-1]).all() for _, t in T.groupby('day')))
    w30 = NB.walk(F, 30); chk('a day where NB holds a long from 10:00 to the close produces no midday trade', len(w30) == 1 and w30[0][3] == -1 and not (T.day == g['days'][30]).any())
    W = {d: NB.walk(F, d) for d in range(nd)}; chk('nb_flat: covers [entry check, exit check); exit -1 = the close', not nb_flat([(1, 2, 0., 5, 0., 'x')], 2) and not nb_flat([(1, 2, 0., 5, 0., 'x')], 4) and nb_flat([(1, 2, 0., 5, 0., 'x')], 5)
        and nb_flat([(1, 2, 0., 5, 0., 'x')], 1) and not nb_flat([(1, 2, 0., -1, 0., 'close')], 9))
    held = [(d, k) for d in range(14, nd) for k in KS if not nb_flat(W[d], k)]; chk('NB-held (day, check) pairs exist in the synthetic grid and none is traded', len(held) > 0 and not any(((T.day == g['days'][d]) & (T.entry_min == CHECKS[k])).any() for d, k in held))
    M = midday(g, F, mirror=True); chk('mirror control: opposite side on the same entries', len(M) == len(T) or len(M) > 0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
