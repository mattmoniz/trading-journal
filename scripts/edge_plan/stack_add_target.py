#!/usr/bin/env python3
"""Register row 656 (described, in-sample, 0 counted tests; prereg docs/STACK_ADD_TARGET_PREREG_20261217.md, look 1740): a profit TARGET T x ADR20 on every
stacked add of row 651's Q3 rule (stack only onto winners; tight 0.10 ADR20 stop when a holder is up >= 0.10 ADR20). walk_t = row 651's walk() with the target added;
stop checked first in a bar that touches both (fill at the bar's open if it gapped past, cv-030); target filled at the target.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stack_add_target.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import prop_book_brk_stack_winners as PB  # noqa: E402
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'stack_add_target'); M, K = 0.10, 0.10; TS = (None, 0.10, 0.15, 0.20, 0.30, 0.50)


def walk_t(cands, px, adr, lo, hi, usd_stop, T):
    """Row 651 walk(mode='win', M, K) + a target T x adr on every stacked add. Returns kept, usd, stacked, hit-target flags."""
    idx = sorted(range(len(cands)), key=lambda i: (cands[i][2], PB.ORDER.index(cands[i][0])))
    kept, usd, stk, tg = [False] * len(cands), [c[4] for c in cands], [False] * len(cands), [False] * len(cands); live = []
    for i in idx:
        s, side, e, x, _ = cands[i]; blk = False; tight = False; on = False
        for h in live:
            if h[0] == s or not PB.held(h[0], h[2], h[3], e): continue
            if h[1] == -side: blk = True; break
            on = True
            pnl = h[1] * (px(e) - px(h[2]))
            if not (np.isfinite(pnl) and pnl > 0): blk = True; break
            if pnl >= M * adr: tight = True
        if blk: continue
        kept[i] = True; stk[i] = on; live.append(cands[i])
        if not on or not (tight or T is not None): continue
        ent = px(e)
        if not np.isfinite(ent): continue
        stop = ent - side * K * adr if tight else None; tgt = ent + side * T * adr if T is not None else None; j = e
        while j <= min(x, lo.shape[0] - 1):
            if stop is not None and ((side > 0 and np.isfinite(lo[j]) and lo[j] <= stop) or (side < 0 and np.isfinite(hi[j]) and hi[j] >= stop)):
                o = px(j); fill = min(stop, o) if side > 0 and j > e and np.isfinite(o) else (max(stop, o) if side < 0 and j > e and np.isfinite(o) else stop)
                usd[i] = usd_stop(side * (fill - ent)); break
            if tgt is not None and ((side > 0 and np.isfinite(hi[j]) and hi[j] >= tgt) or (side < 0 and np.isfinite(lo[j]) and lo[j] <= tgt)):
                usd[i] = usd_stop(side * (tgt - ent)); tg[i] = True; break
            j += 1
    return kept, usd, stk, tg


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    P = {29: 100.0, 40: 120.0}; px = lambda b: P.get(b, 100.0)  # noqa: E731
    lo = np.full(390, 115.0); hi = np.full(390, 125.0); hi[50] = 131.0; us = lambda p: p  # noqa: E731
    c = [('so', 1, 29, 200, 50.0), ('nb', 1, 40, 200, 7.0)]
    _, u, s, t = walk_t(c, px, 100.0, lo, hi, us, None); chk('NONE = row 651 tight stop only (holder up 20 >= 10, stop 110 not hit): add keeps 7', u[1] == 7.0 and s == [False, True])
    _, u, s, t = walk_t(c, px, 100.0, lo, hi, us, 0.10); chk('target 0.10 x 100 = 130 hit at bar 50: add = +10', u[1] == 10.0 and t[1])
    lo2 = lo.copy(); lo2[45] = 109.0; _, u, s, t = walk_t(c, px, 100.0, lo2, hi, us, 0.10); chk('stop 110 hit first at bar 45 (open 100 < stop): fill at the open, -20', u[1] == -20.0 and not t[1])
    _, u, s, t = walk_t(c, px, 100.0, lo, hi, us, 0.50); chk('target 150 never hit: add keeps its own exit', u[1] == 7.0)
    return all(ok)


def run():
    os.makedirs(OUT, exist_ok=True)
    OP, SB, NB = PB.OP, PB.SB, PB.NB
    days, sess, gap, now = OP.build(); n = len(days)
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; O, Hh, Ll = g['open'], g['high'], g['low']; C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy()
    brk, _, _ = PB.brk_trades(days, adr_s, now); half = days < pd.Timestamp('2021-01-01'); res = {}
    for T in TS:
        ser = {s: np.zeros(n) for s in PB.TB.SEATS + ('brk',)}; adds, hits = [], 0
        for i, S in enumerate(sess):
            c = OP.cands_of(S, gap.get(days[i])) + [('brk', s, e, x, u) for s, e, x, u, dn in brk[i] if dn == 1]
            d = dmap.get(days[i])
            px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and 0 <= b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and 0 < b <= O.shape[1] else np.nan))
            lo = Ll[d] if d is not None else np.full(390, np.nan); hi = Hh[d] if d is not None else np.full(390, np.nan)
            kf, us, sk, tg = walk_t(c, px, adr_s[i], lo, hi, lambda pts, _i=i: float(SB.usd_of(pts, adr_s[_i], now)), T)
            for cc, f, u, st, t in zip(c, kf, us, sk, tg):
                if f: ser[cc[0]][i] += u
                if f and st: adds.append(u); hits += int(t)
        r = PB.race(ser); tot = sum(ser.values()); lab = 'NONE (row 651 Q3)' if T is None else f'T {T:.2f} ADR'
        res[lab] = dict(race=r['race_fresh'], mean=r['mean'], fall=r['fall'], adds=len(adds), add_usd=float(np.mean(adds)) if adds else None, hit_share=hits / max(1, len(adds)), halves=[float(tot[half].mean()), float(tot[~half].mean())])
        print(f"{lab:18s} race FRESH {r['race_fresh'][0]:.1%} pass / {r['race_fresh'][1]:.1%} fail | $/sess {r['mean']:+.2f} [{res[lab]['halves'][0]:+.2f}/{res[lab]['halves'][1]:+.2f}] fall {r['fall']:.0f} | adds {len(adds)} ${res[lab]['add_usd']:+.1f} an add, target hit {res[lab]['hit_share']:.0%}")
    q3 = res['NONE (row 651 Q3)']['race']; assert abs(q3[0] - 0.331) < 0.006 and abs(q3[1] - 0.668) < 0.006, f'GATE: NONE must reproduce row 651 Q3 33.1 / 66.8, got {q3}'
    print('GATE: NONE reproduces row 651 Q3 PASS')
    reading = {k: bool(v['race'][0] - q3[0] >= 0.01 and v['race'][1] <= q3[1]) for k, v in res.items() if k.startswith('T ')}
    json.dump(dict(res=res, reading=reading), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(reading))


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    elif sys.argv[1:] == ['run']: run()
    else: print(__doc__)
