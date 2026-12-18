#!/usr/bin/env python3
"""Register row 651 (described, in-sample, 0 counted tests): the user 2026-12-17 'Yes we can turn this on: down-week break and run for the prop account' and
'turn on same direction trades that are doing well ... a tight stop if the price has moved a lot from the original positive trade'.
Row 579's five-seat book in the 50K race (FRESH haircuts), plus a sixth seat: break and run (house book, NQ, one MNQ) in weeks after a DOWN week
(break_down_week_vault.week_flag), FRESH share 0.25 like the other newer seats (frozen here; 0.50 printed beside). Questions, readings frozen before the run:
 Q1 adding down-week break and run under the live one-position rule: HELPS the prop if pass >= B + 1.0 point and fail rises less than pass.
 Q2 same-side stacking only onto a WINNING position (open result > 0 at the new entry's open), and Q3 the same with a TIGHT STOP on the added trade when the
    first position is already up >= M x ADR20 (moved a lot): the added trade is stopped at k x ADR20 from its own entry (fill at the stop, or the bar's open if it
    gapped past, cv-030). M in {0 (every stack), 0.10, 0.20}, k in {0.05, 0.10}. A stacking rule HELPS if pass >= Q1-book + 2.0 points and fail not above it.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/prop_book_brk_stack_winners.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import one_position_rule_book as OP  # noqa: E402
SB, TB, NB, CB = OP.SB, OP.TB, OP.NB, OP.CB
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'prop_book_brk_stack_winners')
ORDER = ('gap', 'so', 'brk', 'nb', 'oob', 'vcc'); FRESH = dict(TB.FRESH, brk=0.25); M0 = 570


def held(kind, e, x, b):
    return (e <= b <= x) if kind in ('so', 'gap', 'brk') else (e < b <= x)


def walk(cands, mode, px=None, adr=None, M=None, k=None, lo=None, hi=None, usd_stop=None):
    """mode 'one' (live) | 'same' (opposite side skipped only) | 'win' (same side stacks only onto WINNING holders). With M/k: an added trade whose holder is up
    >= M x adr at its entry gets a tight stop k x adr from its own entry. Returns (kept flags, usd list after any tight stop, stacked flags)."""
    idx = sorted(range(len(cands)), key=lambda i: (cands[i][2], ORDER.index(cands[i][0])))
    kept, usd, stk = [False] * len(cands), [c[4] for c in cands], [False] * len(cands); live = []
    for i in idx:
        s, side, e, x, _ = cands[i]; blk = False; tight = False; on = False
        for h in live:
            if h[0] == s or not held(h[0], h[2], h[3], e): continue
            if h[1] == -side or mode == 'one': blk = True; break
            on = True
            if mode == 'win':
                pnl = h[1] * (px(e) - px(h[2]))
                if not (np.isfinite(pnl) and pnl > 0): blk = True; break
                if M is not None and pnl >= M * adr: tight = True
        if blk: continue
        kept[i] = True; stk[i] = on; live.append(cands[i])
        if tight and k is not None:
            ent, stop = px(e), px(e) - side * k * adr; j = e
            while j <= min(x, lo.shape[0] - 1):
                if (side > 0 and np.isfinite(lo[j]) and lo[j] <= stop) or (side < 0 and np.isfinite(hi[j]) and hi[j] >= stop):
                    o = px(j); fill = min(stop, o) if side > 0 and j > e and np.isfinite(o) else (max(stop, o) if side < 0 and j > e and np.isfinite(o) else stop)
                    usd[i] = usd_stop(side * (fill - ent)); break
                j += 1
    return kept, usd, stk


def brk_trades(days, adr_s, now):
    """House break book (older_years_checks.book) on NQ calib bars, down-week flag attached; per book session: list of (side, e_bar, x_bar, usd, down)."""
    import opening_half_hour_vault as V, older_years_checks as OYC  # noqa: E401,E402
    from break_down_week_vault import week_flag  # noqa: E402
    B = V.frame('NQ', 'calib'); D = week_flag(B); Z = OYC.book(B)[1]
    ns, clk = B.ns.to_numpy(), B.clock.to_numpy(); a = np.searchsorted(ns, Z.ns.to_numpy()) + 1
    em = (clk[np.minimum(a, len(clk) - 1)] - 1) % 1440 - M0; Z = Z.assign(e=em, x=em + Z.held.astype(int) - 1, down=Z.trade_date.map(D.down))
    pos = {d: i for i, d in enumerate(days)}; out = {i: [] for i in range(len(days))}; n_in = 0
    for r in Z.itertuples():
        i = pos.get(pd.Timestamp(r.trade_date))
        if i is None or not (0 <= r.e <= 389): continue
        out[i].append((int(r.side), int(r.e), int(min(r.x, 389)), float(SB.usd_of(float(r.gross), adr_s[i], now)), r.down)); n_in += 1
    return out, n_in, int(len(Z))


def race(ser):
    f = sum(TB.cut(v, FRESH[k]) for k, v in ser.items()); f5 = sum(TB.cut(v, 0.5 if k == 'brk' else FRESH[k]) for k, v in ser.items()); st = CB.series_stats(sum(ser.values()))
    return dict(mean=st['mean'], sd=st['sd'], fall=st['fall'], fresh_mean=float(f.mean()), race_fresh=[float(x) for x in CB.run_race(f)], race_brk_half=[float(x) for x in CB.run_race(f5)])


def run():
    os.makedirs(OUT, exist_ok=True)
    days, sess, gap, now = OP.build(); n = len(days)
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; O, Hh, Ll = g['open'], g['high'], g['low']; C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy()
    brk, n_in, n_all = brk_trades(days, adr_s, now); print(f'break trades in book sessions: {n_in} of {n_all}; down-week share {np.mean([t[4] == 1 for v in brk.values() for t in v]):.3f}')
    half = days < pd.Timestamp('2021-01-01'); books = {}
    specs = [('B live one position (5 seats)', False, None, 'one', None, None), ('B + break and run ALL weeks, one position', True, 'all', 'one', None, None),
             ('Q1 B + break and run DOWN weeks, one position', True, 'down', 'one', None, None), ('C Q1 book, always stack same side', True, 'down', 'same', None, None),
             ('Q2 Q1 book, stack only onto winners', True, 'down', 'win', None, None)]
    specs += [(f'Q3 winners, tight stop {k:.2f} ADR if first up >= {M:.2f} ADR', True, 'down', 'win', M, k) for M in (0.0, 0.10, 0.20) for k in (0.05, 0.10)]
    for lab, use_brk, which, mode, M, k in specs:
        seats = TB.SEATS + (('brk',) if use_brk else ()); ser = {s: np.zeros(n) for s in seats}; stacked = skipped = 0
        for i, S in enumerate(sess):
            c = OP.cands_of(S, gap.get(days[i]))
            if use_brk: c += [('brk', s, e, x, u) for s, e, x, u, dn in brk[i] if which == 'all' or dn == 1]
            d = dmap.get(days[i])
            px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and 0 <= b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and 0 < b <= O.shape[1] else np.nan))
            lo = Ll[d] if d is not None else np.full(390, np.nan); hi = Hh[d] if d is not None else np.full(390, np.nan)
            kf, us, sk = walk(c, mode, px, adr_s[i], M, k, lo, hi, lambda pts, _i=i: float(SB.usd_of(pts, adr_s[_i], now)))
            for cc, f, u in zip(c, kf, us):
                if f: ser[cc[0]][i] += u
            stacked += sum(sk); skipped += sum(1 for f in kf if not f)
        r = race(ser); tot = sum(ser.values()); r.update(stacked=stacked, skipped=skipped, halves=[float(tot[half].mean()), float(tot[~half].mean())], brk_mean=float(ser['brk'].mean()) if use_brk else None); books[lab] = r
    b = books['B live one position (5 seats)']; q1 = books['Q1 B + break and run DOWN weeks, one position']
    assert abs(b['race_fresh'][0] - 0.306) < 0.006 and abs(b['race_fresh'][1] - 0.667) < 0.006, f"GATE: B must reproduce row 579 (30.6/66.7), got {b['race_fresh']}"
    print('GATE: B reproduces row 579 PASS')
    for kx, r in books.items():
        ref = b if kx.startswith(('B', 'Q1')) else q1
        print(f"{kx:52s} $/sess {r['mean']:+7.2f} [{r['halves'][0]:+.2f}/{r['halves'][1]:+.2f}] sd {r['sd']:4.0f} fall {r['fall']:6.0f} | FRESH {r['race_fresh'][0]:.1%}/{r['race_fresh'][1]:.1%} "
              f"(vs {'B' if ref is b else 'Q1'} {r['race_fresh'][0] - ref['race_fresh'][0]:+.1%}/{r['race_fresh'][1] - ref['race_fresh'][1]:+.1%}) | brk at 0.50 {r['race_brk_half'][0]:.1%}/{r['race_brk_half'][1]:.1%} | stacked {r['stacked']}")
    dq = (q1['race_fresh'][0] - b['race_fresh'][0], q1['race_fresh'][1] - b['race_fresh'][1])
    reading = dict(q1_helps=bool(dq[0] >= 0.01 and dq[1] < dq[0]), q1_delta=dq,
                   stack_helps={kx: bool(r['race_fresh'][0] - q1['race_fresh'][0] >= 0.02 and r['race_fresh'][1] <= q1['race_fresh'][1]) for kx, r in books.items() if kx.startswith(('Q2', 'Q3'))})
    print('READING', json.dumps(reading, default=float))
    json.dump(dict(now=now, sessions=n, brk_in=n_in, books=books, reading=reading), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    P = {29: 100.0, 40: 120.0, 41: 119.0, 60: 90.0}; px = lambda b: P.get(b, 100.0)  # noqa: E731
    lo = np.full(390, 115.0); hi = np.full(390, 130.0); lo[45] = 111.0; P[45] = 113.0; us = lambda pts: pts * 10.0  # noqa: E731
    so = ('so', 1, 29, 120, 5.0); nbw = ('nb', 1, 40, 200, 7.0); nbl = ('nb', 1, 60, 200, 7.0)
    chk('one: same side blocked', walk([so, nbw], 'one')[0] == [True, False])
    chk('same: same side stacks', walk([so, nbw], 'same')[0] == [True, True])
    chk('win: stacks onto a winner (+20)', walk([so, nbw], 'win', px, 1000.0)[0] == [True, True])
    chk('win: blocked onto a loser (-10)', walk([so, nbl], 'win', px, 1000.0)[0] == [True, False])
    chk('win: opposite side always blocked', walk([so, ('nb', -1, 40, 200, 1.0)], 'win', px, 1000.0)[0] == [True, False])
    k, u, s = walk([so, nbw], 'win', px, 1000.0, 0.01, 0.008, lo, hi, us)
    chk('tight stop: first up 20 >= M 10, added stop 120-8=112, low 111 at bar 45 (open 113) -> fill 112', u[1] == us(112.0 - 120.0) and s == [False, True])
    P[45] = 108.0; k, u, s = walk([so, nbw], 'win', px, 1000.0, 0.01, 0.008, lo, hi, us)
    chk('tight stop gapped through (open 108 < stop 112): fill at the open (cv-030)', u[1] == us(108.0 - 120.0)); P[45] = 113.0
    lo2 = np.full(390, 115.0); P.pop(45); k, u, s = walk([so, nbw], 'win', px, 1000.0, 0.01, 0.008, lo2, hi, us)
    chk('tight stop not reached: original result kept', u[1] == 7.0)
    k, u, s = walk([so, nbw], 'win', px, 1000.0, 0.05, 0.008, lo, hi, us)
    chk('first up 20 < M 50: no tight stop', u[1] == 7.0)
    chk('tie order: gap before so before brk before nb', ORDER.index('gap') < ORDER.index('so') < ORDER.index('brk') < ORDER.index('nb'))
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
