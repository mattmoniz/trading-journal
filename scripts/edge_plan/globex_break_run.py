"""Row 323 (docs/GLOBEX_BREAK_RUN_PREREG_20261205.md): overnight, go WITH the first break of a range that has just formed, small stop, let it run.
User 2026-12-05 about 19:10: "There has to be a better way to spot a move in globex with tick data or probability of a busy night and a move".

Ranges (both edges known before the watch starts; session minutes count from 18:00 ET):
  GIB = the reopen hour's high / low (18:00-18:59), watched 19:00-09:24        EVE = the Asian hours' high / low (18:00-01:59), watched 02:00-09:24
Event = the FIRST watch bar that trades through an edge by a tick, bar start before 08:30. Trade = the shape row 322 saw in cash hours, frozen: entry at the
next bar's open, WITH the break, D = the distance from the entry back to the far edge, target = D beyond the entry, stop = 0.25 x D (moved out to the tick
grid), out at the close of the watch's last bar (09:24). Counted: dollars a trade after costs above zero for each range (one-sided, Holm over two); and BUSY
minus QUIET (the 30 minutes of volume into the break ranked against the same clock on the prior 60 sessions), two-sided, Holm over two.
Stages: selftest | describe (counts only) | audit (events and ranks by plain loops, no outcome) | screen (logs its look first) | recount (trades by plain loops).
"""
import collections
import json
import os
import statistics
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import range_traverse as RT  # noqa: E402

Q, NS, NAN, BIG, TICK = V.Q, V.NS, float('nan'), 10**9, 0.25
FAMILY = CLAIM = 'globex_break_run_20261205'; PREREG = 'docs/GLOBEX_BREAK_RUN_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'globex_break_run')
WINDOW = V.WINDOWS['calib']; HALF, LATE, ADR_NOW = V.HALVES_AT['calib'], '2023-01-01', 910.4
RANGES = {'GIB': (60, 50), 'EVE': (480, 400)}                                      # range = session minutes [0, end); bars the range needs
M_EXIT, M_CUT, F, SHAPES, MIN_W, MIN_WATCH, ALPHA, SD_D, SHARPE_CASH, WORSE, MIN_N = 924, 870, 0.25, (0.25, 0.5, 1.0), 1.0, 30, 0.05, 0.46, (0.070, 0.058), 0.5, 300
PARTS = (('evening 19:00-01:59', 60, 479), ('Europe 02:00-07:59', 480, 839), ('pre-open 08:00-08:29', 840, 869))


# ---------------------------------------------------------------- events (no outcome: nothing after the cross bar is read)
def events(B, adr=None):
    """One row per session and range: the first break. d = +1 when the far edge is above (the low was broken: the trade with the break is short)."""
    sm, SS = G.sessions(B); ms = (sm - G.GLX0) % 1440; ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    if adr is None:
        a20 = Q.adr20(B); adr = dict(zip(a20.index.to_numpy(), a20.to_numpy(float)))
    rows, tally = [], collections.Counter()
    for s in SS:
        A = adr.get(s['td'], np.nan)
        if not s['ok'] or s['thin'] or not (np.isfinite(A) and A > 0):
            continue
        on = s['on']; mo = ms[on]
        for cell, (end, need) in RANGES.items():
            tally[f'{cell}|sessions'] += 1; rg = on[mo < end]; w = on[(mo >= end) & (mo <= M_EXIT)]
            if len(rg) < need or len(w) < MIN_WATCH:
                tally[f'{cell}|too few bars'] += 1; continue
            H, L = float(h[rg].max()), float(l[rg].min())
            if H - L < MIN_W:
                tally[f'{cell}|too narrow'] += 1; continue
            fc = RT.first_cross(np.r_[c[rg[-1]], c[w[:-1]]], h[w], l[w], H, L)
            if fc is None:
                tally[f'{cell}|no break'] += 1; continue
            j, kind = fc
            if kind is None or kind[0] != 'BO':
                tally[f'{cell}|two at once'] += 1; continue
            if ms[w[j]] >= M_CUT or j + 1 >= len(w):
                tally[f'{cell}|first break after the cutoff'] += 1; continue
            rows.append(dict(cell=cell, edge=kind[1], trade_date=pd.Timestamp(s['td']), ns=int(ns[w[j]]), end_ns=int(ns[w[-1]]), H=H, L=L, W=H - L, adr=float(A), d=1 if kind[1] == 'L' else -1,
                             m=int(ms[w[j]]), contract=s['k']))
    E = pd.DataFrame(rows).sort_values(['cell', 'ns']).reset_index(drop=True) if rows else pd.DataFrame()
    return E, dict(tally)


def tag(B, E):
    """The two busy readings at the break bar's close (row 321's ranks): the last 30 minutes, and the session so far."""
    days, cum, thin = OBQ.volume_table(B); m = E.m.to_numpy() + 1
    return E.assign(rank=OBQ.busy_rank(days, cum, thin, E.trade_date, m)[0], rank_sess=OBQ.busy_rank(days, cum, thin, E.trade_date, m, None)[0])


# ---------------------------------------------------------------- outcomes
def grid(x, up):
    k = x / TICK; return float(TICK * (np.ceil(k - 1e-9) if up else np.floor(k + 1e-9)))


def trades(B, E, f=F, withb=True, tm=1.0):
    """Entry at the open of the bar after the break bar; D = the distance from the entry back to the far edge. withb: the trade goes with the break, target = D
    beyond the entry, stop = f x D back toward the range. Not withb (the twin): the opposite side, target = the far edge, stop = f x D beyond the entry. Target
    and stop are moved AWAY from the entry to the tick grid. tm (2026-12-17, row 649): target = tm x D (default 1.0 = unchanged). Fills: the barrier, or the bar's open if it opened beyond it; stop and target inside one bar = the
    stop. Out at the close of the watch's last bar. code +1 target, -1 stop, 0 time; gross = points with the trade before costs; risk = entry to stop."""
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); a = np.searchsorted(ns, E.ns.to_numpy()) + 1; b = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    n_ev = len(E); code, gross, entry, dist, held, risk, side_ = (np.full(n_ev, np.nan) for _ in range(7)); dd, HH, LL = E.d.to_numpy(), E.H.to_numpy(), E.L.to_numpy()
    for n in range(n_ev):
        i0, i1, d = a[n], b[n], dd[n]
        if i0 >= i1:
            continue
        e = float(o[i0]); D = d * ((HH[n] if d == 1 else LL[n]) - e)
        if D <= 0:
            continue
        side = -d if withb else d; tg = grid(e + side * tm * D, side == 1); stp = grid(e - side * f * D, side != 1)
        hs = (l[i0:i1] <= stp) if side == 1 else (h[i0:i1] >= stp); ht = (h[i0:i1] >= tg) if side == 1 else (l[i0:i1] <= tg)
        fs, ft = (int(np.argmax(hs)) if hs.any() else BIG), (int(np.argmax(ht)) if ht.any() else BIG)
        if fs <= ft and fs < BIG:
            code[n] = -1; px = min(stp, o[i0 + fs]) if side == 1 else max(stp, o[i0 + fs]); j = fs
        elif ft < fs:
            code[n] = 1; px = max(tg, o[i0 + ft]) if side == 1 else min(tg, o[i0 + ft]); j = ft
        else:
            code[n] = 0; px = c[i1 - 1]; j = i1 - 1 - i0
        entry[n], gross[n], dist[n], held[n], risk[n], side_[n] = e, side * (px - e), D, j + 1, abs(e - stp), side
    Z = E.assign(entry=entry, code=code, gross=gross, dist=dist, held=held, risk=risk, side=side_)
    return Z[Z.code.notna()].reset_index(drop=True)


def net(Z, cost=None):
    """Share of ADR20 a trade after costs at today's range (1.0 point a round trip unless given)."""
    return (Z.gross / Z.adr).to_numpy(float) - (Q.COST if cost is None else cost) / ADR_NOW


def usd(x):
    return float(2.0 * ADR_NOW * np.mean(x)) if len(x) else NAN


def stat(Z):
    """One cell under one shape, dollars on one MNQ at ADR20 910.4 after costs."""
    x = net(Z); d = Z.trade_date; hh = (d < pd.Timestamp(HALF)).to_numpy(); late = (d >= pd.Timestamp(LATE)).to_numpy(); u = 2.0 * ADR_NOW * x; srt = np.sort(u)[::-1]; cd = Z.code.to_numpy()
    p, ci, mde = V.p_one(x, d.to_numpy()); lg = (Z.side.to_numpy() > 0); yr = d.dt.year.to_numpy(); m = Z.m.to_numpy()
    return dict(n=int(len(x)), usd=usd(x), ci90=[2 * ADR_NOW * ci[0], 2 * ADR_NOW * ci[1]], p_one=float(p), found_80pct_usd=float(2 * ADR_NOW * mde), halves=[usd(x[hh]), usd(x[~hh])], late=[int(late.sum()), usd(x[late])],
                median=float(np.median(u)), sharpe=float(x.mean() / x.std()), exits={k: [float((cd == v).mean()), float(u[cd == v].mean()) if (cd == v).any() else NAN] for k, v in (('target', 1), ('stop', -1), ('time', 0))},
                top5_share=float(srt[:5].sum() / u.sum()) if u.sum() > 0 else NAN, without_best20=float(srt[20:].mean()), long=[int(lg.sum()), usd(x[lg])], short=[int((~lg).sum()), usd(x[~lg])],
                by_year={str(y): [int((yr == y).sum()), usd(x[yr == y])] for y in sorted(set(yr))}, parts={name: [int(((m >= a) & (m <= b)).sum()), usd(x[(m >= a) & (m <= b)])] for name, a, b in PARTS},
                worse_fill=usd(net(Z, Q.COST + WORSE)), risk_usd=float(2.0 * ADR_NOW * (Z.risk / Z.adr).median()), held=float(Z.held.median()))


def holm(ps):
    order = np.argsort(ps); out = np.empty(len(ps)); run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i])); out[i] = run
    return [float(v) for v in out]


# ---------------------------------------------------------------- stages
def describe():
    """COUNTS ONLY: the event tables with their busy ranks, the rank thirds and the power. No bar after a break bar is read."""
    os.makedirs(OUT, exist_ok=True); res = {'counts': {}, 'tally': {}, 'cuts': {}, 'power': {}}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E, tally = events(B); E = tag(B, E); E.to_parquet(os.path.join(OUT, f'events_{root}.parquet')); res['tally'][root] = tally; del B
        print(f'{root} tally: ' + ', '.join(f'{k} {v}' for k, v in sorted(tally.items())))
        for cell in RANGES:
            X = E[E.cell == cell]; wa = X.W / X.adr; parts = {name: int(((X.m >= a) & (X.m <= b)).sum()) for name, a, b in PARTS}
            res['counts'][f'{root}_{cell}'] = dict(n=int(len(X)), low_first=int((X.edge == 'L').sum()), high_first=int((X.edge == 'H').sum()), w_adr_median=float(wa.median()), late=int((X.trade_date >= pd.Timestamp(LATE)).sum()), parts=parts,
                                                  ranked=int(X['rank'].notna().sum()), by_year={str(y): int(n) for y, n in X.groupby(X.trade_date.dt.year).size().items()})
            print(f"{root} {cell}: n {len(X)} | low broken first {int((X.edge == 'L').sum())}, high {int((X.edge == 'H').sum())} | median width {wa.median():.3f} ADR20 | 2023-25 {res['counts'][f'{root}_{cell}']['late']} | {parts} | ranked {int(X['rank'].notna().sum())}", flush=True)
            if root == 'NQ':
                res['cuts'][cell] = {col: [round(float(X[col].quantile(1 / 3)), 4), round(float(X[col].quantile(2 / 3)), 4)] for col in ('rank', 'rank_sess')}
                sd = SD_D * float(wa.median()); se = sd / np.sqrt(len(X)); z = statistics.NormalDist().inv_cdf(1 - ALPHA / len(RANGES)); nd = statistics.NormalDist()
                res['power'][cell] = dict(n=int(len(X)), sd_adr=sd, found_80pct_usd=float(2 * ADR_NOW * (z + 0.84) * se), power_at_cash_size=[float(nd.cdf(k * sd / se - z)) for k in SHARPE_CASH], power_at_half=[float(nd.cdf(0.5 * k * sd / se - z)) for k in SHARPE_CASH],
                                          usd_at_cash_size=[float(2 * ADR_NOW * k * sd) for k in SHARPE_CASH])
                print(f"POWER {cell}: spread a trade about {sd:.4f} ADR20 (${2 * ADR_NOW * sd:.0f}); found 80% of the time from ${res['power'][cell]['found_80pct_usd']:.2f} a trade; at the cash-hours size (${res['power'][cell]['usd_at_cash_size'][0]:.2f} / ${res['power'][cell]['usd_at_cash_size'][1]:.2f}) "
                      f"power {res['power'][cell]['power_at_cash_size'][0]:.2f} / {res['power'][cell]['power_at_cash_size'][1]:.2f}; at half that {res['power'][cell]['power_at_half'][0]:.2f} / {res['power'][cell]['power_at_half'][1]:.2f}")
    print('rank thirds (NQ):', res['cuts']); json.dump(res, open(os.path.join(OUT, 'describe.json'), 'w'), indent=1)


def audit(n=200):
    """No outcome: the ranges and first breaks of random sessions, and the stored busy ranks, against plain recounts from the raw bars."""
    bad = 0
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E = pd.read_parquet(os.path.join(OUT, f'events_{root}.parquet')); sm = (B.clock.to_numpy() - 1) % 1440; B = B.assign(sm=sm, ms=(sm - 1080) % 1440)
        dates = pd.Series(E.trade_date.unique()).sample(n, random_state=323_007); good = tot = 0
        for td in dates:
            g = B[B.trade_date == td]; on = g[(g.sm >= 1080) | (g.sm < 570)]; Ed = E[E.trade_date == td]
            for cell, (end, need) in RANGES.items():
                q = Ed[Ed.cell == cell]; tot += 1; rg = on[on.ms < end]; w = on[(on.ms >= end) & (on.ms <= M_EXIT)]
                if len(rg) < need or len(w) < MIN_WATCH or rg.high.max() - rg.low.min() < MIN_W:
                    good += int(len(q) == 0); continue
                H, L = float(rg.high.max()), float(rg.low.min()); pf = RT.plain_first(list(zip(w.ns, w.ms, w.open, w.high, w.low, w.close)), H, L, float(rg.close.iloc[-1]))
                if pf is None or pf[3] is None or pf[2] >= M_CUT or pf[0] + 1 >= len(w):
                    good += int(len(q) == 0); continue
                good += int(len(q) == 1 and int(q.ns.iloc[0]) == int(pf[1]) and q.edge.iloc[0] == pf[3][1] and abs(q.H.iloc[0] - H) < 1e-9 and abs(q.L.iloc[0] - L) < 1e-9 and int(q.end_ns.iloc[0]) == int(w.ns.iloc[-1]))
        bad += tot - good; print(f'{root}: {good} of {tot} session-range checks equal the plain recount ({len(dates)} sessions)', flush=True)
        m = OBQ.sm(B.clock.to_numpy()); ok = (m >= 1) & (m <= 1380); byday = {d: (g.m.to_numpy(), g.volume.to_numpy(float)) for d, g in B[ok].assign(m=m[ok]).groupby('trade_date')}; order = sorted(byday)
        thin = B.groupby('trade_date').thin.first().to_dict(); pick = E.sample(min(n, len(E)), random_state=323_008)
        for col, win in (('rank', OBQ.WIN), ('rank_sess', None)):
            r = np.array([OBQ.plain_rank(byday, order, thin, row.trade_date, int(row.m) + 1, win) for row in pick.itertuples()]); s = pick[col].to_numpy(float)
            eq = int(((np.abs(r - s) < 1e-12) | (np.isnan(r) & np.isnan(s))).sum()); bad += len(pick) - eq; print(f'{root} {col}: {eq} of {len(pick)} ranks equal the plain-loop recount', flush=True)
        del B
    sys.exit(1 if bad else 0)


def look_once(name, tests, label, notes):
    mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/globex_break_run.py', prereg=PREREG,
                                                 claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def screen():
    D = json.load(open(os.path.join(OUT, 'describe.json'))); res = {}
    look_once('screen', 4, 'Row 323: overnight break of the reopen-hour range and of the Asian-hours range, traded WITH the break at the quarter stop; busy against quiet volume into the break',
              dict(cells=list(RANGES), shape='with the break, target D, stop 0.25 D on the tick grid, out at 09:25', cuts=D['cuts']))
    B = V.frame('NQ', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_NQ.parquet')); BE = V.frame('ES', 'calib'); EE = pd.read_parquet(os.path.join(OUT, 'events_ES.parquet'))
    for cell in RANGES:
        Z = trades(B, E[E.cell == cell]); Z.to_parquet(os.path.join(OUT, f'trades_NQ_{cell}_with.parquet')); T = trades(B, E[E.cell == cell], F, False); T.to_parquet(os.path.join(OUT, f'trades_NQ_{cell}_twin.parquet'))
        r = stat(Z); r['twin'] = dict(n=int(len(T)), usd=usd(net(T)), win=float((T.code > 0).mean())); x = net(Z); c = D['cuts'][cell]
        for col in ('rank', 'rank_sess'):
            rk = Z[col].to_numpy(float); a, b = rk >= c[col][1], rk <= c[col][0]; t = OBQ.diff_test(x, a, b, Z.trade_date.to_numpy())
            r[f'busy_{col}'] = dict(busy=[int(a.sum()), usd(x[a])], quiet=[int(b.sum()), usd(x[b])], diff_usd=2 * ADR_NOW * t['diff'], ci90=[2 * ADR_NOW * v for v in t['ci90']], p_two=t['p_two'], found_80pct_usd=2 * ADR_NOW * t['mde80'],
                                    late=[usd(x[a & (Z.trade_date >= pd.Timestamp(LATE)).to_numpy()]), usd(x[b & (Z.trade_date >= pd.Timestamp(LATE)).to_numpy()])])
        r['shapes'] = {str(f): usd(net(trades(B, E[E.cell == cell], f))) for f in SHAPES}
        ZE = trades(BE, EE[EE.cell == cell]); ge = (ZE.gross / ZE.adr).to_numpy(float); hh = (ZE.trade_date < pd.Timestamp(HALF)).to_numpy(); lt = (ZE.trade_date >= pd.Timestamp(LATE)).to_numpy(); pe, cie, _ = V.p_one(ge, ZE.trade_date.to_numpy())
        r['es'] = dict(n=int(len(ZE)), gross_adr=float(ge.mean()), ci90=cie, p_one=float(pe), halves=[float(ge[hh].mean()), float(ge[~hh].mean())], late=float(ge[lt].mean())); r['nq_gross_adr'] = float((Z.gross / Z.adr).mean()); res[cell] = r
    hp = holm([res[c]['p_one'] for c in RANGES]); hb = holm([res[c]['busy_rank']['p_two'] for c in RANGES])
    for k, cell in enumerate(RANGES):
        r = res[cell]; r['holm'] = hp[k]; r['busy_rank']['holm'] = hb[k]
        r['lead'] = bool(hp[k] < ALPHA and r['usd'] > 0 and min(r['halves']) > 0 and r['late'][1] > 0 and r['es']['gross_adr'] > 0 and r['without_best20'] > 0 and not r['twin']['usd'] > 0)
        print(f"\n=== {cell}: {'LEAD' if r['lead'] else 'NOT SHOWN'} | n {r['n']} | ${r['usd']:+.2f} a trade [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f} Holm {hp[k]:.4f} | found 80% from ${r['found_80pct_usd']:.2f} | halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | 2023-25 {r['late'][1]:+.2f} (n {r['late'][0]})")
        print(f"   median ${r['median']:+.2f} | risk ${r['risk_usd']:.0f} | exits " + ', '.join(f'{a} {100 * v[0]:.1f}% (${v[1]:+.0f})' for a, v in r['exits'].items()) + f" | top 5 nights {r['top5_share']:.2f} of the total | without best 20 ${r['without_best20']:+.2f} | worse fill ${r['worse_fill']:+.2f} | held {r['held']:.0f} min")
        print(f"   long {r['long'][1]:+.2f} (n {r['long'][0]}), short {r['short'][1]:+.2f} (n {r['short'][0]}) | twin (other direction) ${r['twin']['usd']:+.2f} | shapes " + ', '.join(f'{a}: {v:+.2f}' for a, v in r['shapes'].items()) + ' | parts ' + ', '.join(f'{a} {v[1]:+.2f} (n {v[0]})' for a, v in r['parts'].items()))
        print('   years ' + ', '.join(f'{y} {v[1]:+.1f}' for y, v in r['by_year'].items()))
        print(f"   ES gross {r['es']['gross_adr']:+.5f} ADR20 [{r['es']['ci90'][0]:+.5f}, {r['es']['ci90'][1]:+.5f}] p {r['es']['p_one']:.3f}, halves {r['es']['halves'][0]:+.5f} / {r['es']['halves'][1]:+.5f}, 2023-25 {r['es']['late']:+.5f} | NQ gross {r['nq_gross_adr']:+.5f}")
        for col in ('rank', 'rank_sess'):
            q = r[f'busy_{col}']; print(f"   {col}: BUSY {q['busy'][1]:+.2f} (n {q['busy'][0]}) vs QUIET {q['quiet'][1]:+.2f} (n {q['quiet'][0]}): diff {q['diff_usd']:+.2f} [{q['ci90'][0]:+.2f}, {q['ci90'][1]:+.2f}] p {q['p_two']:.3f}" + (f" Holm {q['holm']:.3f}" if 'holm' in q else '') + f" | found 80% from ${q['found_80pct_usd']:.2f} | 2023-25 {q['late'][0]:+.2f} vs {q['late'][1]:+.2f}")
    json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def plain_trade(o, h, l, c, a, b, d, far, f, withb):
    """One trade bar by bar from the prereg text."""
    if a >= b:
        return None
    e = o[a]; D = d * (far - e)
    if D <= 0:
        return None
    side = -d if withb else d; k = (e + side * D) / TICK; tg = TICK * (np.ceil(k - 1e-9) if side == 1 else np.floor(k + 1e-9)); k = (e - side * f * D) / TICK; stp = TICK * (np.floor(k + 1e-9) if side == 1 else np.ceil(k - 1e-9))
    for j in range(a, b):
        if (l[j] <= stp) if side == 1 else (h[j] >= stp):
            return -1, side * ((min(stp, o[j]) if side == 1 else max(stp, o[j])) - e)
        if (h[j] >= tg) if side == 1 else (l[j] <= tg):
            return 1, side * ((max(tg, o[j]) if side == 1 else min(tg, o[j])) - e)
    return 0, side * (c[b - 1] - e)


def recount(n=300):
    B = V.frame('NQ', 'calib'); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); bad = 0
    for cell in RANGES:
        for name, wb in (('with', True), ('twin', False)):
            Z = pd.read_parquet(os.path.join(OUT, f'trades_NQ_{cell}_{name}.parquet')); pick = Z.sample(min(n, len(Z)), random_state=323_009); good = 0
            for row in pick.itertuples():
                a = int(np.searchsorted(ns, row.ns)) + 1; b = int(np.searchsorted(ns, row.end_ns)) + 1; r = plain_trade(o, h, l, c, a, b, int(row.d), float(row.H if row.d == 1 else row.L), F, wb)
                good += int(r is not None and r[0] == row.code and abs(r[1] - row.gross) < 1e-9)
            bad += len(pick) - good; print(f'{cell} {name}: {good} of {len(pick)} trades equal the bar-by-bar recount', flush=True)
    sys.exit(1 if bad else 0)


def rigor():
    """After look 933, description only: how much the tick-grid stop matters. This row's trades with row 322's off-grid fills, and row 322's cash-hours
    with-the-break trades (overnight range, IB) with this row's on-grid fills. No new cell, no verdict."""
    look_once('rigor', 0, 'Row 323 rigor (no verdict): the tick-grid stop against the off-grid stop, on this row and on the cash-hours with-the-break trades of row 322', dict(cells=list(RANGES) + ['ON_BO', 'IB_BO']))
    B = V.frame('NQ', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_NQ.parquet')); R = pd.read_parquet(os.path.join(V.ROOT, 'scratch', 'edge_plan', 'range_traverse', 'events_NQ.parquet')); res = {}
    for cell, X in [(c, E[E.cell == c]) for c in RANGES] + [(c, R[R.cell == c]) for c in ('ON_BO', 'IB_BO')]:
        Zg = trades(B, X); Zo = RT.trades(B, X, F, toward=False); xg = net(Zg); xo = (Zo.gross / Zo.adr).to_numpy(float) - Q.COST / ADR_NOW; d = Zg.trade_date; p, ci, _ = V.p_one(xg, d.to_numpy())
        hh = (d < pd.Timestamp(HALF)).to_numpy(); lt = (d >= pd.Timestamp(LATE)).to_numpy(); u = np.sort(2 * ADR_NOW * xg)[::-1]
        res[cell] = dict(n=int(len(xg)), on_grid=usd(xg), off_grid=usd(xo), ci90=[2 * ADR_NOW * ci[0], 2 * ADR_NOW * ci[1]], p_one=float(p), halves=[usd(xg[hh]), usd(xg[~hh])], late=usd(xg[lt]), without_best20=float(u[20:].mean()),
                         win=float((Zg.code > 0).mean()), stop=float((Zg.code < 0).mean()), risk_usd=float(2 * ADR_NOW * (Zg.risk / Zg.adr).median()))
        r = res[cell]; print(f"{cell}: n {r['n']} | on the tick grid ${r['on_grid']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f} | off the grid ${r['off_grid']:+.2f} | halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | 2023-25 {r['late']:+.2f} "
                                f"| without best 20 {r['without_best20']:+.2f} | targets {100 * r['win']:.1f}%, stops {100 * r['stop']:.1f}% | risk ${r['risk_usd']:.0f}", flush=True)
    json.dump(res, open(os.path.join(OUT, 'rigor.json'), 'w'), indent=1)


def selftest():
    ok = []; adr = {np.datetime64(pd.Timestamp('2020-01-02') + pd.Timedelta(days=i)): 100.0 for i in range(3)}
    def run(over):
        B = RT.synth(over); B['trade_date'] = B.trade_date.to_numpy().astype('datetime64[ns]'); E, t = events(B, {pd.Timestamp(k).to_datetime64(): v for k, v in adr.items()})
        return B, (E if len(E) else pd.DataFrame(columns=['cell', 'trade_date'])), t
    base = {(1, 1100): (100, 104, 100, 100), (1, 1110): (100, 100, 97, 100)}                                  # reopen hour: high 104 at 18:20, low 97 at 18:30
    B, E, t = run({**base, (1, 1170): (100, 105, 100, 104.5), (1, 1171): (104.5, 106, 104.5, 105)}); g = E[(E.cell == 'GIB') & (E.trade_date == pd.Timestamp('2020-01-03'))]
    ok.append(('reopen-hour range is 18:00-18:59 only, first break at 19:30 through the high', len(g) == 1 and g.H.iloc[0] == 104 and g.L.iloc[0] == 97 and g.edge.iloc[0] == 'H' and g.d.iloc[0] == -1 and g.m.iloc[0] == 90))
    ev = E[(E.cell == 'EVE') & (E.trade_date == pd.Timestamp('2020-01-03'))]; ok.append(('a move before 02:00 is part of the Asian-hours range, not a break', len(ev) == 0 and t.get('EVE|no break', 0) >= 1))
    Z = trades(B, g); ok.append(('with the break = long after a high break; entry next open 104.5, D 7.5, target 112, stop 102.5 (grid)', len(Z) == 1 and Z.side.iloc[0] == 1 and Z.entry.iloc[0] == 104.5 and Z.dist.iloc[0] == 7.5 and abs(Z.risk.iloc[0] - 2.0) < 1e-9))
    ok.append(('price falls straight back: the stop fills at the next open (a gap), not at the stop price', Z.code.iloc[0] == -1 and abs(Z.gross.iloc[0] - (100 - 104.5)) < 1e-9))
    hold = {(1, int(m)): (105, 105, 105, 105) for m in np.r_[np.arange(1172, 1440), np.arange(0, 565)]}; Bh, Eh, _ = run({**base, (1, 1170): (100, 105, 100, 104.5), (1, 1171): (104.5, 106, 104.5, 105), **hold})
    gh = Eh[(Eh.cell == 'GIB') & (Eh.trade_date == pd.Timestamp('2020-01-03'))]; Zh = trades(Bh, gh)
    ok.append(('no barrier reached: out at the close of the 09:24 bar, +0.5', Zh.code.iloc[0] == 0 and abs(Zh.gross.iloc[0] - 0.5) < 1e-9 and int(Bh.clock[Bh.ns == gh.end_ns.iloc[0]].iloc[0]) == 565 and Zh.held.iloc[0] == 834))
    B2, E2, _ = run({**base, (1, 1170): (100, 105, 100, 104.5), (1, 1171): (104.5, 104.5, 102, 103)}); Z2 = trades(B2, E2[(E2.cell == 'GIB') & (E2.trade_date == pd.Timestamp('2020-01-03'))])
    ok.append(('stop hit: -2.0 points at the grid stop 102.5', Z2.code.iloc[0] == -1 and abs(Z2.gross.iloc[0] + 2.0) < 1e-9))
    B3, E3, _ = run({**base, (1, 1170): (100, 105, 100, 104.5), (1, 1171): (104.5, 113, 104.5, 112.5)}); g3 = E3[(E3.cell == 'GIB') & (E3.trade_date == pd.Timestamp('2020-01-03'))]; Z3 = trades(B3, g3)
    ok.append(('target hit: +7.5 points', Z3.code.iloc[0] == 1 and abs(Z3.gross.iloc[0] - 7.5) < 1e-9)); T3 = trades(B3, g3, F, False)
    ok.append(('the twin is short to the far edge 97 with its stop 1.875 above, on the grid 106.5', T3.side.iloc[0] == -1 and abs(T3.risk.iloc[0] - 2.0) < 1e-9 and T3.code.iloc[0] == -1))
    B4, E4, t4 = run({**base, (1, 510): (100, 105, 100, 100)}); ok.append(('a first break at 08:30 or later is not used', len(E4[(E4.cell == 'GIB') & (E4.trade_date == pd.Timestamp('2020-01-03'))]) == 0 and t4.get('GIB|first break after the cutoff', 0) == 1))
    B5, E5, _ = run({**base, (1, 509): (100, 105, 100, 100)}); ok.append(('a first break at 08:29 is used', len(E5[(E5.cell == 'GIB') & (E5.trade_date == pd.Timestamp('2020-01-03'))]) == 1))
    B6, E6, _ = run({(1, 1100): (100, 104, 100, 100), (1, 1300): (100, 100, 95, 100), (1, 200): (100, 100, 94.5, 95)}); e6 = E6[(E6.cell == 'EVE') & (E6.trade_date == pd.Timestamp('2020-01-03'))]
    ok.append(('Asian-hours range 18:00-01:59 (104 / 95), break of the low at 03:20: the trade with it is short', len(e6) == 1 and e6.H.iloc[0] == 104 and e6.L.iloc[0] == 95 and e6.edge.iloc[0] == 'L' and e6.d.iloc[0] == 1 and e6.m.iloc[0] == 560 and trades(B6, e6).side.iloc[0] == -1))
    ok.append(('grid moves a long stop down and a short stop up', grid(102.625, False) == 102.5 and grid(102.625, True) == 102.75 and grid(102.5, False) == 102.5 and grid(102.5, True) == 102.5))
    ok.append(('Holm over two', holm([0.01, 0.04]) == [0.02, 0.04] and holm([0.04, 0.03]) == [0.06, 0.06]))
    rng = np.random.default_rng(323); tot = []                                                                        # a no-drift walk in single ticks: the shape itself must not pay
    for k in range(4000):
        p = 20000 + np.r_[0, np.cumsum(rng.choice(np.array([-TICK, TICK]), size=930 * 8))]; q = p[:-1].reshape(930, 8); o_, c_ = q[:, 0], np.r_[q[1:, 0], p[-1]]; h_ = np.maximum(q.max(1), c_); l_ = np.minimum(q.min(1), c_); H, L = h_[:60].max(), l_[:60].min()
        fc = RT.first_cross(np.r_[c_[59], c_[60:924]], h_[60:925], l_[60:925], H, L)
        if fc is None or fc[1] is None or 60 + fc[0] >= M_CUT:
            continue
        j = 60 + fc[0]; d = 1 if fc[1][1] == 'L' else -1; r = plain_trade(o_, h_, l_, c_, j + 1, 925, d, H if d == 1 else L, F, True)
        if r is not None:
            tot.append(r[1] / (H - L))
    tot = np.array(tot); se = tot.std() / np.sqrt(len(tot)); ok.append((f'a no-drift tick walk pays nothing at this shape (mean {tot.mean():+.4f} widths, se {se:.4f}, n {len(tot)})', abs(tot.mean()) < 3 * se and len(tot) > 3000))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'{sum(g for _, g in ok)} of {len(ok)} checks pass'); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'audit': audit, 'screen': screen, 'recount': recount, 'rigor': rigor}[sys.argv[1]]()
