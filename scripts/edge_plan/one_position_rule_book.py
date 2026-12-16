#!/usr/bin/env python3
"""Row 579 (docs/ONE_POSITION_RULE_BOOK_PREREG_20261215.md): the five-seat book in the 50K race under the LIVE one-MNQ-position rule vs same-side stacking.
Described, in-sample, 0 counted tests. Stages: selftest (synthetic only) | run.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/one_position_rule_book.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import seat_book_today as SB  # noqa: E402  (row 509: the session rebuild, holds, usd_of)
import seat_book_gap as SG  # noqa: E402
import trimmed_book as TB  # noqa: E402
CB, CE, NB = SB.CB, SB.CE, SB.NB
FAMILY = CLAIM = 'one_position_rule_book_20261215'; LOOK = 1544
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'one_position_rule_book')
ORDER = ('gap', 'so', 'nb', 'oob', 'vcc')   # same-bar tie order (prereg)
GAP_E, GAP_X = 0, 29                        # 09:30 open -> 09:59 close, bars indexed from 09:30


def held(kind, e, x, b):
    """Row 509's convention; the gap seat enters at the open of its first bar like the strong open."""
    return SB.holds('so' if kind in ('so', 'gap') else kind, e, x, b)


def walk(cands, mode, exempt=(), cap=None):
    """cands: list of (seat, side, e, x, usd). mode 'one' = skip when ANY other seat's kept position is open at the entry bar (live rule);
    'same' = skip only when another seat holds the OPPOSITE side (one account nets). A seat never blocks its own legs; seats in `exempt` are never
    blocked and never block. cap (row 580): once the kept trades that have EXITED before an attempt's entry bar sum to <= -cap dollars, that attempt and every
    later one is skipped (a realized daily loss stop; an open trade is never cut). Returns the list of kept flags in the input order."""
    idx = sorted(range(len(cands)), key=lambda i: (cands[i][2], ORDER.index(cands[i][0])))
    kept = [False] * len(cands); live = []
    for i in idx:
        s, side, e, x, _ = cands[i]
        if cap is not None and sum(h[4] for h in live if h[3] < e) <= -cap: continue
        if s in exempt: kept[i] = True; continue
        blk = any(h[0] != s and held(h[0], h[2], h[3], e) and (mode == 'one' or h[1] == -side) for h in live)
        if not blk: kept[i] = True; live.append(cands[i])
    return kept


def seat_sums(cands, kept, seats):
    return {k: sum(c[4] for c, f in zip(cands, kept) if f and c[0] == k) for k in seats}


def build():
    """Row 509's run() session rebuild, step for step (its own calls), plus the gap seat. Returns (days, sess, gap dict)."""
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); ref = json.load(open(os.path.join(SB.CB_OUT, 'result.json')))
    now = float(ref['rth_adr20_next']); days = pd.DatetimeIndex(pd.to_datetime(df.day)); sess_set = set(days); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); F = NB.features(g); adr = NB.adr20(g, F); day_to_d = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}
    legs, kept = SB.nb_legs_and_oob(df, g, F, adr, day_to_d)
    X = CE.Ctx(); rows, _ = CE.trades(X); so = {}
    for t in rows:
        if t['setup'] != 'SO' or t['day'] not in sess_set: continue
        pts, xo, _ = CE.walk(t, X.arrays(t['i'])); so[t['day']] = (int(t['side']), int(t['a']), int(xo), float(pts))
    vd, vside, vtr, vl10, vadr = SB.vcc_table(); vcc = {}
    for d, s_, t_, l_, a_ in zip(vd, vside, vtr, vl10, vadr):
        if t_ and pd.Timestamp(d) in sess_set: vcc[pd.Timestamp(d)] = (int(s_), SB.VCC_BAR, SB.VCC_OUT, SB.vcc_points(int(s_), float(l_), float(a_)))
    sess = []
    for i, d in enumerate(days):
        cv = lambda pts, n=1, _i=i: SB.usd_of(pts, adr_s[_i], now, n)  # noqa: E731
        o = (int(df.oob_side[i]), int(df.oob_ao[i]), int(df.oob_xo[i]), cv(float(df.oob_pts_alone[i]))) if kept[i] else None
        sess.append(dict(nb=[(s, e, x, cv(p)) for s, e, x, p in legs[i]], so=(so[d][:3] + (cv(so[d][3]),)) if d in so else None, vcc=(vcc[d][:3] + (cv(vcc[d][3]),)) if d in vcc else None, oob=o))
    G = SG.gap_points(); G = G[G.day.isin(sess_set)].set_index('day')
    gap = {d: (int(r.side), GAP_E, GAP_X, float(SB.usd_of(float(r.pts), float(r.adr), now))) for d, r in G.iterrows()}
    return days, sess, gap, now


def cands_of(S, gp):
    c = [('nb',) + tuple(l) for l in S['nb']]
    for k in ('so', 'oob', 'vcc'):
        if S[k]: c.append((k,) + tuple(S[k]))
    if gp: c.append(('gap',) + tuple(gp))
    return c


def race(ser):
    f = sum(TB.cut(v, TB.FRESH[k]) for k, v in ser.items()); meas = sum(ser.values()); st = CB.series_stats(meas)
    return dict(mean=st['mean'], sd=st['sd'], fall=st['fall'], fresh_mean=float(f.mean()), race_fresh=[float(x) for x in CB.run_race(f)])


def run():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    days, sess, gap, now = build(); n = len(days); seats = TB.SEATS
    saved = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet')); assert (pd.DatetimeIndex(saved.day) == days).all()
    # G1: row 509's own drop rule on the rebuilt sessions == saved *_usd_drops
    drops = SB.book_series(sess, SB.SEATS, True); dif = max(float(np.abs(drops[k][0] - saved[f'{k}_usd_drops'].to_numpy(float)).max()) for k in SB.SEATS)
    print(f'GATE G1 rebuilt drops == saved: max diff {dif:.2e}', 'PASS' if dif < 1e-6 else 'FAIL'); assert dif < 1e-6
    on = np.array([d in gap for d in days]); gp = np.array([gap[d][3] if d in gap else 0.0 for d in days])
    A = {k: saved[f'{k}_usd_drops'].to_numpy(float) for k in SB.SEATS}; A['gap'] = gp; A['_on'] = on
    rA = TB.book(A, seats); r570 = [r for r in json.load(open(os.path.join(TB.OUT, 'result.json')))['rows'] if r['keep'] == '+'.join(seats)][0]
    ok = np.allclose(rA['race_fresh'], r570['race_fresh'])
    print('GATE G2 five-seat FRESH race == row 570:', 'PASS' if ok else 'FAIL', rA['race_fresh'], r570['race_fresh']); assert ok
    books = {'A row 570 (opposite-side drops, as quoted)': dict(mean=rA['mean'], sd=rA['sd'], fall=rA['fall'], fresh_mean=rA['fresh_mean'], race_fresh=list(rA['race_fresh']))}
    skip = {}
    for lab, mode, ex in (('B LIVE one MNQ position', 'one', ()), ('B2 live, close rule exempt', 'one', ('vcc',)), ('C same-side stacking', 'same', ())):
        ser = {k: np.zeros(n) for k in seats}; sk = np.zeros(n, bool); cnt = {k: 0 for k in seats}
        for i, S in enumerate(sess):
            c = cands_of(S, gap.get(days[i])); kf = walk(c, mode, ex)
            for k, v in seat_sums(c, kf, seats).items(): ser[k][i] = v
            for cc, f in zip(c, kf):
                if not f: cnt[cc[0]] += 1; sk[i] = True
        books[lab] = race(ser); books[lab]['skipped_trades'] = cnt; books[lab]['seat_mean'] = {k: float(v.mean()) for k, v in ser.items()}; skip[lab] = sk
    c0 = {k: saved[f'{k}_usd_plain'].to_numpy(float) for k in SB.SEATS}; c0['gap'] = gp; books['C0 no drops (upper bound, not one account)'] = race(c0)
    for k, r in books.items():
        print(f"{k:44s} $/sess {r['mean']:+7.2f} sd {r['sd']:5.0f} fall {r['fall']:7.0f} | FRESH $/sess {r['fresh_mean']:+6.2f} pass/fail {r['race_fresh'][0]:.1%}/{r['race_fresh'][1]:.1%}" + (f"  skipped {r['skipped_trades']}" if 'skipped_trades' in r else ''))
    a, b, c = books['A row 570 (opposite-side drops, as quoted)'], books['B LIVE one MNQ position'], books['C same-side stacking']
    dCB = (c['race_fresh'][0] - b['race_fresh'][0], c['race_fresh'][1] - b['race_fresh'][1]); dBA = b['race_fresh'][0] - a['race_fresh'][0]
    stack = dCB[0] >= 0.02 and dCB[1] < dCB[0]
    print(f"READING: C - B pass {dCB[0]:+.1%} fail {dCB[1]:+.1%} -> {'STACKING WOULD HELP' if stack else 'the live rule costs nothing that matters'}; B - A pass {dBA:+.1%} -> {'RESTATE the quoted figure as B' if dBA < -0.02 else 'quoted figure stands'}")
    # context beside: share of sessions with a live-rule skip by VXN tercile (prior close)
    try:
        import zn_auction_concession as ZN  # noqa: E402
        v = ZN.iv_close('VXN'); vx = pd.Series(np.asarray(v.reindex(days - pd.Timedelta(days=1), method='ffill'), float), index=days)
        t = pd.qcut(vx.rank(method='first'), 3, labels=['low', 'mid', 'high']); ctx = {str(k): float(skip['B LIVE one MNQ position'][(t == k).to_numpy()].mean()) for k in ['low', 'mid', 'high']}
    except Exception as ex:  # noqa: BLE001
        ctx = dict(error=str(ex)[:200])
    print('share of sessions with a live-rule skip, by prior VXN tercile:', ctx)
    json.dump(dict(look=LOOK, now=now, sessions=n, gap_days=int(on.sum()), books=books, reading=dict(c_minus_b=dCB, b_minus_a=dBA, stacking_helps=bool(stack), restate=bool(dBA < -0.02)), skip_by_vxn=ctx),
              open(rp, 'w'), indent=1, default=str)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    so = ('so', -1, 29, 120, 50.0); nb = ('nb', -1, 30, 200, 80.0); nb2 = ('nb', 1, 200, 389, 30.0); vcc = ('vcc', 1, 380, 389, 5.0); gp = ('gap', 1, 0, 29, 20.0)
    chk('live: trend short skipped while strong open holds', walk([so, nb], 'one') == [True, False])
    chk('same-side: trend short kept beside strong-open short', walk([so, nb], 'same') == [True, True])
    chk('same-side: opposite side still skipped', walk([so, ('nb', 1, 30, 200, 1.0)], 'same') == [True, False])
    chk('a seat never blocks its own reversal leg', walk([nb, nb2], 'one') == [True, True])
    chk('close rule blocked by an open trend leg (live), kept when exempt', walk([nb2, vcc], 'one') == [True, False] and walk([nb2, vcc], 'one', ('vcc',)) == [True, True])
    chk('gap at 09:30 holds through bar 29 and blocks strong open entering at 29', walk([so, gp], 'one') == [False, True])
    chk('a skipped seat does not block later seats', walk([so, nb, ('oob', -1, 130, 200, 1.0)], 'one') == [True, False, True])
    chk('tie order: gap before strong open at the same bar', walk([('so', 1, 0, 5, 1.0), ('gap', 1, 0, 29, 1.0)], 'one') == [False, True])
    los = ('gap', 1, 0, 29, -600.0); late = ('nb', 1, 40, 200, 90.0); opn = ('so', 1, 20, 120, -50.0)
    chk('cap: a realized loss past the cap blocks a later entry', walk([los, late], 'one', cap=500) == [True, False])
    chk('cap: a loss under the cap does not', walk([los, late], 'one', cap=700) == [True, True])
    chk('cap: an OPEN losing trade does not count until it exits', walk([('gap', 1, 0, 385, -900.0), ('vcc', 1, 380, 389, 5.0)], 'same', cap=500) == [True, True])
    chk('cap=None is the row 579 walk', walk([so, nb, opn], 'one') == walk([so, nb, opn], 'one', cap=None))
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
