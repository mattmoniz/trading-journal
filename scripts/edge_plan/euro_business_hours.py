#!/usr/bin/env python3
"""Row 493 (docs/EURO_BUSINESS_HOURS_PREREG_20261213.md): the euro's BUSINESS-HOURS pattern on the euro future (6E), the raw move first, before any stop or target.
Source rule: Breedon & Ranaldo's home-hours effect as stated by QuantRocket (Brian Stanley: sell EUR/USD 03:00-11:00 New York, buy 11:00-16:00) and as traded on a desk
2009-2017 (Brent Donnelly, 2025-04-25). Mechanism: firms are net buyers of FOREIGN currency in their own business hours, so the euro falls while Europe works and rises
while only the US works.
  S  SHORT the euro 03:00 -> 11:00 New York. Entry = the open of the first bar that starts 03:00-03:04, exit = the open of the first bar that starts 11:00-11:04.
  L  LONG  the euro 11:00 -> 16:00 New York. Entry = that 11:00 open, exit = the open of the first bar that starts 16:00-16:04.
Counted: each leg's move AFTER costs as a share of ADR20, 2 tests, Holm 0.10, verdict by screen_lib.verdict (row 360's frozen order: PASS needs the Holm p, a positive
excess over the clock baseline with its own p, and both halves; LEAN the raw p, a positive excess, both halves). Cost and window are row 360's (euro_london_fix.COST:
one tick a side + the Lucid fee on the one approved contract). Beside, counted 0: before costs, the cost ladder, the SAME rule started at every other hour of the
session (the clock baseline), both legs as one day, the hour-by-hour map, halves, years.
Stages: selftest | power (no signed outcome read) | run. Explore years only: 2016-09-16..2025-05-16."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import euro_london_fix as EF  # noqa: E402  (row 360: the frozen 6E cost, cost ladder, window, halves date; hr-022)
import screen_lib as L  # noqa: E402

V = L.V
FAMILY = CLAIM = 'euro_business_hours_20261213'; PREREG = 'docs/EURO_BUSINESS_HOURS_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/euro_business_hours.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'euro_business_hours')
ROOT, LO, HI, HALF, ALPHA, COST, LADDER = EF.ROOT, EF.LO, EF.HI, EF.HALF, EF.ALPHA, EF.COST, EF.LADDER
GRACE = 4                                                   # a clock's bar = the first bar that starts within 4 minutes after it
ORDER = [h * 60 for h in (18, 19, 20, 21, 22, 23)] + [h * 60 for h in range(0, 17)]      # the session's clock hours in order, 18:00 .. 16:00 New York (23 opens)
LEGS = {'S': (180, 8, -1.0), 'L': (660, 5, +1.0)}           # leg: (start minute New York, hours held, side)


def hour_opens(B):
    """Per trade date: the open (ticks) of the first bar that starts in the first 5 minutes of each New York clock hour; columns in session order, NaN when no such bar."""
    Z = B[(B.et % 60) <= GRACE]; Z = Z.assign(hr=(Z.et // 60) * 60)
    O = Z.groupby(['trade_date', 'hr'], sort=True).open.first().unstack('hr').astype(float)
    return O.reindex(columns=ORDER)


def window_moves(O, hours):
    """Pure: for every start position i of the session with i + hours inside it, the move (ticks) from that hour's open to the open `hours` later. Columns = start minute."""
    return pd.DataFrame({ORDER[i]: O[ORDER[i + hours]] - O[ORDER[i]] for i in range(len(ORDER) - hours)}, index=O.index)


def leg_table(O, T, leg):
    """Per usable session with both opens: the leg's move with its side as a share of ADR20 (gross), the cost share, and the clock baseline = the same side and holding
    time started at every OTHER hour of the same session (mean of those that exist)."""
    start, hours, side = LEGS[leg]; W = window_moves(O, hours); adr = T.adr.reindex(O.index)
    ok = T.usable.reindex(O.index).fillna(False).to_numpy(bool) & adr.notna().to_numpy() & W[start].notna().to_numpy()
    G = pd.DataFrame({'gross': side * W[start] / adr, 'base': side * W.drop(columns=[start]).mean(axis=1) / adr, 'adr': adr, 'n_base': W.drop(columns=[start]).notna().sum(axis=1)})[ok]
    G['cost'] = COST / G.adr
    return G


def leg_stats(G):
    d = G.index.to_numpy(); ex = (G.gross - G.base).to_numpy(); pe, cie, _ = L.p_one(ex, pd.to_datetime(pd.Series(d)).to_numpy())
    return L.summary(G.gross.to_numpy(), G.cost.to_numpy(), d, HALF, LADDER, G.adr.to_numpy(), dict(
        excess=float(ex.mean()), excess_p=float(pe), excess_ci90=cie, baseline=float(G.base.mean()), baseline_starts_mean=float(G.n_base.mean()),
        usd_net_per_trade=float(((G.gross - G.cost) * G.adr).mean() * 6.25), usd_gross_per_trade=float((G.gross * G.adr).mean() * 6.25)))


def hour_map(O, T):
    """Described: each clock hour's mean move (open to the next hour's open) as a share of ADR20, with a plain t."""
    adr = T.adr.reindex(O.index); ok = T.usable.reindex(O.index).fillna(False) & adr.notna(); out = {}
    for a, b in zip(ORDER[:-1], ORDER[1:]):
        x = ((O[b] - O[a]) / adr)[ok].dropna().to_numpy()
        out[f'{a // 60:02d}:00'] = [int(len(x)), float(x.mean()), float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))]
    return out


def measure():
    B = L.load(ROOT, LO, HI); T = L.sessions(B); O = hour_opens(B)
    return B, T, O, {k: leg_table(O, T, k) for k in LEGS}


def show(res):
    for k, name in (('S', 'SHORT the euro 03:00 -> 11:00 New York'), ('L', 'LONG the euro 11:00 -> 16:00 New York')):
        r = res[k]
        print(f"{k} {name}: n {r['n']} | BEFORE costs {r['gross']:+.4f} of ADR20 (p {r['gross_p']:.4f}) | cost {r['cost']:.4f} | AFTER costs {r['mean']:+.4f} (90% {r['ci90'][0]:+.4f} to {r['ci90'][1]:+.4f}), p {r['p_one']:.4f}"
              + (f" Holm {r['holm_p']:.4f}" if 'holm_p' in r else '') + f" | finds from {r['found_80pct']:.4f} | halves {' / '.join('n/a' if h is None else f'{h:+.4f}' for h in r['halves'])} | above zero {r['above_zero']:.3f}")
        print(f"     clock baseline {r['baseline']:+.4f} | excess over it {r['excess']:+.4f} (p {r['excess_p']:.4f}) | dollars a trade before / after costs {r['usd_gross_per_trade']:+.2f} / {r['usd_net_per_trade']:+.2f} | cost ladder after costs {r['ladder_net']}")
        print(f"     by year (n, before costs): {r['by_year']}" + (f" | VERDICT: {r['verdict']}" if 'verdict' in r else ''))
    if 'both' in res:
        b = res['both']; print(f"both legs as one day (counted 0): n {b['n']} | after costs {b['mean']:+.4f} (p {b['p_one']:.4f}) | halves {b['halves']}")
    if 'hour_map' in res:
        print('hour map (n, mean share of ADR20, t): ' + ' | '.join(f'{h} {v[1]:+.4f} ({v[2]:+.1f})' for h, v in res['hour_map'].items()))


def power():
    """No signed outcome: usable sessions per leg, the cost share, and the spread of each leg's move (its sd, direction-free) -> what the test finds 80% of the time."""
    os.makedirs(OUT, exist_ok=True); B, T, O, G = measure(); ok = T.index[T.usable & T.adr.notna()]; adr = T.adr[ok]
    res = dict(sessions=int(len(T)), usable=int(len(ok)), on_grid=L.on_grid(ROOT, LO, HI), adr_ticks_median=float(adr.median()), adr_ticks_last250=float(adr.tail(250).median()), cost_ticks=COST,
               cost_share_median=float((COST / adr).median()), ladder_share={f'{t:.2f}': float((t / adr).median()) for t in LADDER},
               legs={k: dict(n=int(len(g)), first=str(g.index.min().date()), last=str(g.index.max().date()), sd_move=float(g.gross.abs().pow(2).mean() ** 0.5),
                             found_80pct=float(2.80 * g.gross.abs().pow(2).mean() ** 0.5 / np.sqrt(len(g))), baseline_starts=float(g.n_base.mean())) for k, g in G.items()})
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1)); return res


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: the look of row 493 was spent (' + rp + ')')
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first (prereg section 3)'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(L.log_look(dict(family=FAMILY, dataWindow='6E 2016-09-16..2025-05-16, 1-minute bars (explore; the euro by clock hour)', kind='EXPLORE', tests=2,
                                                label='row 493: the euro business-hours pattern, short 03:00-11:00 and long 11:00-16:00 New York, raw move after costs', script=SCRIPT, prereg=PREREG,
                                                claimSlug=CLAIM, ref=FAMILY, notes='2 counted tests, Holm 0.10; the clock baseline, both legs together and the hour map are described, counted 0'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B, T, O, G = measure(); res = {k: leg_stats(g) for k, g in G.items()}
    adj = L.OM.VAL.holm([res['S']['p_one'], res['L']['p_one']])
    for k, a in zip(('S', 'L'), adj):
        res[k]['holm_p'] = float(a); res[k]['verdict'] = L.verdict(res[k], ALPHA)
    J = G['S'].join(G['L'], lsuffix='_s', rsuffix='_l', how='inner'); res['both'] = L.one((J.gross_s + J.gross_l - J.cost_s - J.cost_l).to_numpy(), J.index.to_numpy(), HALF)
    res['hour_map'] = hour_map(O, T); res['look'] = open(mk).read().strip()
    for k, g in G.items():
        g.to_parquet(os.path.join(OUT, f'moves_{k}.parquet'))
    L.jd(res, rp); show(res)


def selftest():
    ok_all = True
    def check(name, ok, info=None):
        nonlocal ok_all; ok_all &= bool(ok); print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    B = L.synthetic(ROOT, n_days=120); T = L.sessions(B); O = hour_opens(B)
    check('23 clock hours a session in order 18:00 .. 16:00; every synthetic session has all of them', list(O.columns) == ORDER and len(ORDER) == 23 and bool(O.notna().all().all()), len(O))
    d = O.index[60]; g = B[B.trade_date == d]
    check('an hour open = the open of the bar that starts on the hour (03:00, 11:00, 16:00 checked by hand)',
          all(O.loc[d, m] == float(g[g.et == m].open.iloc[0]) for m in (180, 660, 960)), [float(O.loc[d, m]) for m in (180, 660, 960)])
    B2 = B[~((B.trade_date == d) & (B.et >= 180) & (B.et <= 181))]; O2 = hour_opens(B2)
    B3 = B[~((B.trade_date == d) & (B.et >= 180) & (B.et <= 184))]; O3 = hour_opens(B3)
    check('a missing 03:00 bar: the 03:02 bar is used (inside the 4-minute grace); nothing inside the grace -> no open, the day drops from leg S only',
          O2.loc[d, 180] == float(g[g.et == 182].open.iloc[0]) and np.isnan(O3.loc[d, 180]) and d not in leg_table(O3, L.sessions(B3), 'S').index and d in leg_table(O3, L.sessions(B3), 'L').index, None)
    Wm = {k: window_moves(O, LEGS[k][1]) for k in LEGS}
    check('clock baseline: 15 start hours fit an 8-hour hold (14 others), 18 fit a 5-hour hold (17 others)', Wm['S'].shape[1] == 15 and Wm['L'].shape[1] == 18 and 180 in Wm['S'] and 660 in Wm['L'], None)
    Oh = O.copy(); Oh[660] = Oh[180] - 40.0; Oh[960] = Oh[660] + 25.0; GS, GL = leg_table(Oh, T, 'S'), leg_table(Oh, T, 'L')
    check('planted: euro down 40 ticks 03:00->11:00 and up 25 ticks 11:00->16:00 -> leg S gross = +40 / ADR20, leg L gross = +25 / ADR20, cost = row 360 cost / ADR20',
          np.allclose(GS.gross * GS.adr, 40.0) and np.allclose(GL.gross * GL.adr, 25.0) and np.allclose(GS.cost * GS.adr, COST) and abs(COST - (2.0 + 4.80 / 6.25)) < 1e-12, float(COST))
    check('only sessions with a known ADR20 (15+ prior usable sessions) are scored', len(GS) == int((T.usable & T.adr.notna()).sum()) and GS.index.min() > O.index[14], len(GS))
    rs = leg_stats(GS); rn = leg_stats(leg_table(O, T, 'S'))
    check('summary: planted leg has net = gross - cost > 0 and both halves; the random walk has |mean| inside its own 80% detection size',
          abs(rs['mean'] - (rs['gross'] - rs['cost'])) < 1e-9 and rs['mean'] > 0 and abs(rn['gross']) < rn['found_80pct'] * 1.5, {'planted_net': rs['mean'], 'random_gross': rn['gross'], 'finds': rn['found_80pct']})
    hm = hour_map(O, T)
    check('hour map: 22 hour-to-hour cells', len(hm) == 22, None)
    print(json.dumps({'summary': 'PASS' if ok_all else 'FAIL'})); return ok_all


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif stage == 'power':
        power()
    elif stage == 'run':
        run()
    else:
        sys.exit('usage: euro_business_hours.py selftest | power | run')
