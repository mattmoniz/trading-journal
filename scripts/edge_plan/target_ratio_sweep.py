"""The two proven trades at different target ratios (register row 349; FROZEN prereg docs/TARGET_RATIO_SWEEP_PREREG_20261206.md; family
target_ratio_sweep_20261206). User 2026-12-06 after row 348: 'Test it at different target ratios'.
Break and run: target = m x D, stop a quarter of D, out at the 15:59 close. Strong open: target = m x 0.25 ADR20, stop 0.25 ADR20, out at 11:59. m in
0.5 .. 3 and no target; m = 1 must reproduce each saved book. Plus row 348's fast-only extender at 1.25 .. 3 and no cap (same touches, same FAST flags).
Bars: opening_half_hour_vault.frame('NQ', 'calib') (refuses the held-back year), 2016-11-18..2025-05-16. No 2010-2016 file is opened.
Stages:  selftest  made-up bars only.   probe  parity at m = 1 only.   run  logs the look FIRST, then the sweep.   audit  plain recounts.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/target_ratio_sweep.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import roster_priority as RP  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import target_extender as TE  # noqa: E402            extend(), stat(), holm(), the saved touches of row 348
import size_on_proven as SP  # noqa: E402             days() calendar, deepest()

FAMILY = CLAIM = 'target_ratio_sweep_20261206'; PREREG = 'docs/TARGET_RATIO_SWEEP_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/target_ratio_sweep.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'target_ratio_sweep')
RATIOS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, None)                  # None = no target
EXT = (1.25, 1.5, 2.0, 2.5, 3.0, None)                                     # the fast-only extender; 1.5 is row 348's own cell (shown, not counted again)
LO, HI, LATE, HALF, ADR_NOW, COST, NS, ALPHA = TE.LO, TE.HI, TE.LATE, TE.HALF, RP.ADR_NOW, RP.COST, RP.NS, 0.05
key = lambda m: 'none' if m is None else f'{m:g}'  # noqa: E731


def walk(o, h, l, c, a, e, side, stop, target):
    """From the entry bar a to the last bar e. Returns (exit price, code): +1 target, -1 stop, 0 time (the close of e). Stop first when both are inside a bar.
    Fills: the barrier, or the bar's open when it opened beyond it. target None = no target."""
    up = side == 1
    for j in range(a, e + 1):
        if (l[j] <= stop) if up else (h[j] >= stop):
            return (min(stop, o[j]) if up else max(stop, o[j])), -1
        if target is not None and ((h[j] >= target) if up else (l[j] <= target)):
            return (max(target, o[j]) if up else min(target, o[j])), 1
    return c[e], 0


def br_sweep(B, ratios=RATIOS):
    Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)].reset_index(drop=True)
    ns, o, h, l, c, k = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract')); a_ = np.searchsorted(ns, Z.ns.to_numpy()) + 1; e_ = np.searchsorted(ns, Z.end_ns.to_numpy())
    G = {key(m): np.zeros(len(Z)) for m in ratios}; C = {key(m): np.zeros(len(Z), int) for m in ratios}
    for n in range(len(Z)):
        a, side, entry, D, risk = int(a_[n]), int(Z.side[n]), float(Z.entry[n]), float(Z.dist[n]), float(Z.risk[n]); e = min(int(e_[n]), TE.last_same_contract(k, a, int(e_[n]) + 1))
        for m in ratios:
            px, cd = walk(o, h, l, c, a, e, side, entry - side * risk, None if m is None else GBR.grid(entry + side * m * D, side == 1)); G[key(m)][n] = side * (px - entry); C[key(m)][n] = cd
    return Z, G, C, float(np.isclose(G['1'], Z.gross.to_numpy(float)).mean()) if '1' in G else float('nan')


def so_sweep(B, ratios=RATIOS):
    E = pd.read_parquet(RP.SO_BOOK); E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= LO) & (E.day <= HI)].reset_index(drop=True)
    ns, o, h, l, c, k = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract')); i0 = np.searchsorted(ns, E.start_ns.to_numpy()); i1 = np.searchsorted(ns, E.start_ns.to_numpy() + RP.SO_HORIZON * NS)
    G = {key(m): np.zeros(len(E)) for m in ratios}; C = {key(m): np.zeros(len(E), int) for m in ratios}
    for n in range(len(E)):
        a, s, e0, d = int(i0[n]), int(E.s[n]), float(E.entry[n]), RP.SO_K * float(E.adr[n]); e = TE.last_same_contract(k, a, int(i1[n]))
        for m in ratios:
            px, cd = walk(o, h, l, c, a, e, s, e0 - s * d, None if m is None else e0 + s * m * d); G[key(m)][n] = s * (px - e0); C[key(m)][n] = cd
    return E, G, C, float(np.isclose(G['1'], E.gross.to_numpy(float)).mean()) if '1' in G else float('nan')


def cell(g, base, adr, days, cal):
    """One ratio: dollars a trade over all trades, the paired difference against the trade as it is, and the book's daily ratio and deepest drawdown."""
    x = g / adr - COST / ADR_NOW; r = TE.stat(x, days); d = (g - base) / adr; out = dict(usd=r['usd'], ci90=r['ci90'], halves=r['halves'], late=r['late'][1], without_best20=r['without_best20'], win=r['win'], worst=r['worst'])
    if np.any(d != 0):
        q = TE.stat(d, days); out['diff'] = dict(usd=q['usd'], ci90=q['ci90'], p_one=q['p_one'], halves=q['halves'], late=q['late'][1], se=q['se_usd'])
    day = pd.Series(2 * ADR_NOW * x, index=pd.to_datetime(days)).groupby(level=0).sum().reindex(cal).fillna(0.0).to_numpy()
    out['ratio'] = float(day.mean() / day.std() * np.sqrt(252)); out['deepest'] = SP.deepest(day); out['usd_session'] = float(day.mean()); return out


def ext_cells(typ, n_trades, base_usd):
    """Row 348's fast-only extender at the other ratios, on its saved touches."""
    T = pd.read_parquet(os.path.join(TE.OUT, f'touches_{typ}.parquet')); f = (T.fast == 1).to_numpy(); days = T.day.to_numpy(); out = {}
    for m in EXT:
        legs = np.zeros(len(T))
        for i, r in enumerate(T.itertuples()):
            te = None if m is None else (GBR.grid(r.entry + r.side * m * r.dist, r.side == 1) if typ == 'BR' else r.entry + r.side * m * r.dist)
            legs[i] = r.side * (TE.extend(BARS[0], BARS[1], BARS[2], BARS[3], r.x, r.end, r.side, te, r.stop, r.banked)[0] - r.banked) / r.adr
        q = TE.stat(legs[f], days[f]); out[key(m)] = dict(n=q['n'], usd=q['usd'], ci90=q['ci90'], p_one=q['p_one'], halves=q['halves'], late=q['late'][1], without_best20=q['without_best20'], worst=q['worst'],
                                                         book_usd=float(base_usd + 2 * ADR_NOW * legs[f].sum() / n_trades))
    return out


BARS = None


def look_once(tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ stitched 1-min bars + the saved strong-open and break-book trades', kind='EXPLORE', tests=tests, label=label,
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def probe():
    """Parity only: the walker at m = 1 against the two saved books (no other ratio is walked)."""
    B = RP.bars()
    for typ, fn in (('BR', br_sweep), ('SO', so_sweep)):
        X, G, C, par = fn(B, ratios=(1.0,)); print(typ, 'trades', len(X), 'm = 1 equals the saved book on', f'{100 * par:.2f}%', flush=True)


def run():
    global BARS
    look_once(26, 'Row 349: the two proven trades at target ratios 0.5 to 3 and no target, and the fast-only extender at 1.25 to 3 and no cap (26 counted cells, Holm)', dict(stage='run', ratios=[key(m) for m in RATIOS], ext=[key(m) for m in EXT]))
    B = RP.bars(); BARS = tuple(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); cal = SP.days()[0].index; res = {}; os.makedirs(OUT, exist_ok=True)
    for typ, fn in (('BR', br_sweep), ('SO', so_sweep)):
        X, G, C, par = fn(B); adr = X.adr.to_numpy(float); days = X.day.to_numpy(); r = dict(trades=int(len(X)), parity=par, ratios={}, ends={})
        pd.DataFrame({**{f'g_{k}': v for k, v in G.items()}, **{f'c_{k}': v for k, v in C.items()}, 'day': X.day, 'adr': adr}).to_parquet(os.path.join(OUT, f'sweep_{typ}.parquet'))
        for m in RATIOS:
            r['ratios'][key(m)] = cell(G[key(m)], G['1'], adr, days, cal); r['ends'][key(m)] = [float((C[key(m)] == v).mean()) for v in (1, -1, 0)]
        r['ext'] = ext_cells(typ, len(X), r['ratios']['1']['usd']); res[typ] = r
    names, ps = [], []
    for typ in ('BR', 'SO'):
        for m in RATIOS:
            if m != 1.0:
                names.append((typ, 'ratios', key(m))); ps.append(res[typ]['ratios'][key(m)]['diff']['p_one'])
        for m in EXT:
            if m != 1.5:
                names.append((typ, 'ext', key(m))); ps.append(res[typ]['ext'][key(m)]['p_one'])
    for (typ, grp, k), hp in zip(names, TE.holm(ps)):
        c_ = res[typ][grp][k]; d = c_['diff'] if grp == 'ratios' else c_; good = d['usd'] > 0 and min(d['halves']) > 0
        c_['holm_p'] = float(hp); c_['verdict'] = 'BEATS' if (hp < ALPHA and good and d['late'] > 0) else ('LEAN' if (d['p_one'] < ALPHA and good) else 'NOT SHOWN')
    res['counted'] = len(ps); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float); show(res)


def show(res):
    for typ in ('BR', 'SO'):
        r = res[typ]; print(f"== {typ}: trades {r['trades']}, m = 1 equals the book on {100 * r['parity']:.2f}%")
        for m in RATIOS:
            c_ = r['ratios'][key(m)]; e = r['ends'][key(m)]; d = c_.get('diff')
            print(f"  m {key(m):>4s}: ${c_['usd']:+6.2f} a trade [{c_['ci90'][0]:+.0f}, {c_['ci90'][1]:+.0f}] halves {c_['halves'][0]:+.0f}/{c_['halves'][1]:+.0f} 23-25 {c_['late']:+.0f} | ends {100 * e[0]:.0f}/{100 * e[1]:.0f}/{100 * e[2]:.0f} win {100 * c_['win']:.0f}% | no best 20 {c_['without_best20']:+.1f} | "
                  f"ratio {c_['ratio']:.2f} deepest {c_['deepest']:,.0f}" + (f" | vs now {d['usd']:+.2f} [{d['ci90'][0]:+.1f}, {d['ci90'][1]:+.1f}] p {d['p_one']:.3f} halves {d['halves'][0]:+.1f}/{d['halves'][1]:+.1f} 23-25 {d['late']:+.1f} Holm {c_['holm_p']:.3f} {c_['verdict']}" if d else ''))
        for m in EXT:
            c_ = r['ext'][key(m)]
            print(f"  fast-only ext {key(m):>4s}: n {c_['n']}, ${c_['usd']:+.1f} an extended trade [{c_['ci90'][0]:+.0f}, {c_['ci90'][1]:+.0f}] p {c_['p_one']:.3f} halves {c_['halves'][0]:+.0f}/{c_['halves'][1]:+.0f} 23-25 {c_['late']:+.0f} no best 20 {c_['without_best20']:+.0f} worst {c_['worst']:+.0f} | book ${c_['book_usd']:+.2f} a trade"
                  + (f" | Holm {c_['holm_p']:.3f} {c_['verdict']}" if 'verdict' in c_ else ' | (row 348)'), flush=True)


def plain_walk(rows, side, stop, target):
    """Written from the prereg's words, not from walk(): rows = [(open, high, low, close), ...] from the entry bar to the last bar."""
    for op, hi, lo, cl in rows:
        if side == 1:
            if lo <= stop:
                return op if op < stop else stop
            if target is not None and hi >= target:
                return op if op > target else target
        else:
            if hi >= stop:
                return op if op > stop else stop
            if target is not None and lo <= target:
                return op if op < target else target
    return rows[-1][3]


def away(x, side):
    """To the 0.25 tick grid, away from the entry (up for a long's target, down for a short's)."""
    k = x / 0.25; return 0.25 * (np.ceil(k - 1e-9) if side == 1 else np.floor(k + 1e-9))


def audit():
    B = RP.bars(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kk = B.contract.to_numpy(); at = {int(v): i for i, v in enumerate(B.ns.to_numpy())}; good = True
    for typ in ('BR', 'SO'):
        W = pd.read_parquet(os.path.join(OUT, f'sweep_{typ}.parquet')); bad = tot = 0
        if typ == 'BR':
            X = pd.read_parquet(RP.BR_BOOK); X = X[(pd.to_datetime(X.trade_date) >= LO) & (pd.to_datetime(X.trade_date) <= HI)].reset_index(drop=True)
        else:
            X = pd.read_parquet(RP.SO_BOOK); X = X[X.fifth.astype(bool)]; X = X[(pd.to_datetime(X.trade_date) >= LO) & (pd.to_datetime(X.trade_date) <= HI)].reset_index(drop=True)
        assert len(X) == len(W)
        for n, r in enumerate(X.itertuples()):
            if typ == 'BR':
                a = at[int(r.ns)] + 1; e = at[int(r.end_ns)]; side = int(r.side); entry = float(r.entry); dist = float(r.dist); stop = entry - side * float(r.risk)
            else:
                a = at[int(r.start_ns)]; e = a + RP.SO_HORIZON - 1; side = int(r.s); entry = float(r.entry); dist = RP.SO_K * float(r.adr); stop = entry - side * dist
                while B.ns.iat[e] >= int(r.start_ns) + RP.SO_HORIZON * NS:                       # a session with missing minutes: the 120-minute window ends earlier
                    e -= 1
            while kk[e] != kk[a]:
                e -= 1
            rows = [(o[j], h[j], l[j], c[j]) for j in range(a, e + 1)]
            for m in RATIOS:
                tg = None if m is None else (away(entry + side * m * dist, side) if typ == 'BR' else entry + side * m * dist)
                tot += 1; bad += int(abs(side * (plain_walk(rows, side, stop, tg) - entry) - W[f'g_{key(m)}'].iat[n]) > 1e-9)
        print(f'{typ}: {tot - bad} of {tot} trade-by-ratio results equal a plain recount', flush=True); good &= bad == 0
    return good


def walk_test(m, n_ev=3000, seed=9, A=40, per=20):
    """A driftless tick walk: stop A ticks away, target m x A (or none), 120 bars. The mean result must be zero at every ratio."""
    rng = np.random.default_rng(seed); out = []
    for _ in range(n_ev):
        P = np.cumsum(rng.choice([-1, 1], per * 120)).reshape(-1, per); c = P[:, -1].astype(float); o = np.concatenate([[0.0], c[:-1]]); h = np.maximum(o, P.max(axis=1)); l = np.minimum(o, P.min(axis=1))
        out.append(walk(o, h, l, c, 0, len(c) - 1, 1, -float(A), None if m is None else m * A)[0])
    out = np.asarray(out); return float(out.mean()), float(out.std() / np.sqrt(len(out)))


def selftest():
    ok = []
    o, h, l, c = np.array([100., 101, 104, 103]), np.array([102., 105, 107, 104]), np.array([99., 100, 102, 101]), np.array([101., 104, 103, 102])
    ok.append(('target on the second bar', walk(o, h, l, c, 0, 3, 1, 95.0, 105.0) == (105.0, 1)))
    ok.append(('a wider target is reached later', walk(o, h, l, c, 0, 3, 1, 95.0, 107.0) == (107.0, 1)))
    ok.append(('no target = the last close', walk(o, h, l, c, 0, 3, 1, 95.0, None) == (102.0, 0) and walk(o, h, l, c, 0, 3, 1, 95.0, 110.0) == (102.0, 0)))
    ok.append(('stop and target inside one bar = the stop', walk(o, h, l, c, 0, 3, 1, 99.5, 101.5) == (99.5, -1)))
    ok.append(('a bar that opens beyond the target fills at its open', walk(o, h, l, c, 1, 3, 1, 95.0, 100.5) == (101.0, 1)))
    ok.append(('short mirror', walk(-o, -l, -h, -c, 0, 3, -1, -95.0, -105.0) == (-105.0, 1) and walk(-o, -l, -h, -c, 0, 3, -1, -99.5, -101.5) == (-99.5, -1)))
    rng = np.random.default_rng(3); same = True
    for _ in range(400):
        P = np.cumsum(rng.normal(0, 3, 60 * 5)).reshape(-1, 5) + 100; cc = P[:, -1]; oo = np.concatenate([[100.0], cc[:-1]]); hh = np.maximum(oo, P.max(axis=1)); ll = np.minimum(oo, P.min(axis=1))
        for side in (1, -1):
            for tg in (None, 100 + side * 8, 100 + side * 20):
                same &= walk(oo, hh, ll, cc, 0, 59, side, 100 - side * 6, tg)[0] == plain_walk(list(zip(oo, hh, ll, cc)), side, 100 - side * 6, tg)
    ok.append(('the plain rewrite agrees on 2,400 made-up trades', bool(same)))
    ok.append(('away() equals the break book grid', all(away(x, s) == GBR.grid(x, s == 1) for x in (100.1, 100.25, 99.99, 100.0) for s in (1, -1))))
    for m in (0.5, 1.0, 2.0, None):
        mu, se = walk_test(m); ok.append((f'driftless walk at ratio {key(m)}: mean {mu:+.2f} ticks (3 standard errors = {3 * se:.2f})', abs(mu) < 3 * se))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'{sum(g for _, g in ok)} of {len(ok)}'); return all(g for _, g in ok)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif stage == 'probe':
        probe()
    elif stage == 'run':
        run()
    elif stage == 'audit':
        sys.exit(0 if audit() else 1)
    else:
        print(__doc__); sys.exit(2)
