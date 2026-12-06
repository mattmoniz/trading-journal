"""Row 322 (docs/RANGE_TRAVERSE_PREREG_20261205.md): after price crosses one edge of a range, what are the odds it then crosses the other edge?
User 2026-12-05 about 18:50: "I also want to see with the right shape for odds that if price crossess ovn low it then crossess ovn high or vice versa and
same for ib low and ib high and val and vah".

Ranges (both edges known before the watch starts):
  ON = the session's overnight high / low (18:00-09:29), watched in cash hours      IB = the first cash hour's high / low (09:30-10:29), watched from 10:30
  VA = the prior cash session's value area (the app's computeProfile), watched in cash hours; VA_O = the same edges watched overnight (described)
Event = the FIRST bar of the watch that trades through an edge by a tick. BO = price was inside and broke out; RE = price was outside and came back in
(only the value area can start outside: its RE case is the Market Profile "80% rule"). The far edge is the other edge; the mirror is one range width
beyond the crossed edge. Trade = entry at the next bar's open, target = the far edge, stop = f x the distance to the target (f 1.0 / 0.5 / 0.25), out at the
session's last watch bar. Counted: f = 1.0 (an even race between the far edge and an equal move the other way), targets minus stops per trade.
Stages: selftest | describe (counts only) | audit (events recounted by plain loops, no outcome) | screen (logs its look first) | recount (trades by plain loops).
"""
import collections
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

sys.path.insert(0, os.path.join(V.ROOT, 'scripts', 'quant'))
import validate as VAL  # noqa: E402

Q, NS, NAN, BIG, TICK = V.Q, V.NS, float('nan'), 10**9, 0.25
FAMILY = CLAIM = 'range_traverse_20261205'; PREREG = 'docs/RANGE_TRAVERSE_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'range_traverse')
WINDOW = V.WINDOWS['calib']; HALF, LATE, ADR_CAL, ADR_NOW = V.HALVES_AT['calib'], '2023-01-01', 637.9, 910.4
FULL, ON_MIN, CUT_RTH, CUT_O, MIN_W, SHAPES, FLOOR, ALPHA, MIN_N, SD_TRADE = 385, 300, 900, 449, 1.0, (1.0, 0.5, 0.25), 0.05, 0.10, 300, 0.85
COUNTED, DESCRIBED = ('ON_BO', 'IB_BO', 'VA_BO', 'VA_RE'), ('VA_O_BO', 'VA_O_RE'); CELLS = COUNTED + DESCRIBED; KINDS = (('BO', 'H'), ('BO', 'L'), ('RE', 'H'), ('RE', 'L'))
CLOCKS = (('before 11:00', 0, 659), ('11:00-12:59', 660, 779), ('13:00-14:59', 780, 899))


# ---------------------------------------------------------------- events (no outcome: nothing after the cross bar is read)
def first_cross(pc, h, l, H, L):
    """The first bar that trades through an edge by a tick. pc = each bar's prior close. Returns None (no cross) or (bar, kind): kind ('BO' | 'RE', 'H' | 'L'),
    or None when one bar does two of these at once (not used)."""
    ins = (pc >= L) & (pc <= H); T = np.vstack([ins & (h >= H + TICK), ins & (l <= L - TICK), (pc > H) & (l <= H - TICK), (pc < L) & (h >= L + TICK)]); hit = T.any(0)
    if not hit.any():
        return None
    j = int(np.argmax(hit)); k = np.flatnonzero(T[:, j])
    return j, (KINDS[k[0]] if len(k) == 1 else None)


def events(B, P=None, adr=None):
    """One row per session and range: the first cross. d = +1 when the far edge is above (the low edge was crossed), -1 when it is below."""
    sm, SS = G.sessions(B)
    if P is None:
        P, _, _ = G.profiles(B, SS)
    ns, o, h, l, c, kk = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract'))
    if adr is None:
        a20 = Q.adr20(B); adr = dict(zip(a20.index.to_numpy(), a20.to_numpy(float)))
    rows, tally = [], collections.Counter()

    def add(cell, s, A, H, L, w, okbar):
        tally[f'{cell}|sessions'] += 1
        if not (np.isfinite(H) and np.isfinite(L)) or H - L < MIN_W:
            tally[f'{cell}|too narrow'] += 1; return
        p0 = c[w[0] - 1] if (w[0] > 0 and kk[w[0] - 1] == s['k']) else o[w[0]]; fc = first_cross(np.r_[p0, c[w[:-1]]], h[w], l[w], H, L)
        if fc is None:
            tally[f'{cell}|no cross'] += 1; return
        j, kind = fc
        if kind is None:
            tally[f'{cell}|two at once'] += 1; return
        if not okbar[j] or j + 1 >= len(w):
            tally[f'{cell}|first cross after the cutoff'] += 1; return
        rows.append(dict(cell=f'{cell}_{kind[0]}', edge=kind[1], trade_date=pd.Timestamp(s['td']), ns=int(ns[w[j]]), end_ns=int(ns[w[-1]]), H=float(H), L=float(L), W=float(H - L), adr=float(A),
                         d=1 if kind[1] == 'L' else -1, m=int(sm[w[j]]), contract=s['k']))

    for i, s in enumerate(SS):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not s['ok'] or s['thin'] or len(r) < FULL or not (np.isfinite(A) and A > 0):
            continue
        mr = sm[r]
        if len(on) >= ON_MIN:
            add('ON', s, A, h[on].max(), l[on].min(), r, mr < CUT_RTH)
        ib = r[mr < 630]
        if len(ib) == 60:
            w = r[mr >= 630]; add('IB', s, A, h[ib].max(), l[ib].min(), w, sm[w] < CUT_RTH)
        p = P.get(f'D|{i - 1}', {}) if (i > 0 and SS[i - 1]['ok'] and SS[i - 1]['k'] == s['k']) else {}
        if p.get('vah') is not None and p.get('val') is not None:
            add('VA', s, A, float(p['vah']), float(p['val']), r, mr < CUT_RTH)
            if len(on) >= ON_MIN:
                mo = sm[on]; add('VA_O', s, A, float(p['vah']), float(p['val']), on, (mo >= G.GLX0) | (mo <= CUT_O))
    E = pd.DataFrame(rows).sort_values(['cell', 'ns']).reset_index(drop=True) if rows else pd.DataFrame()
    return E, dict(tally)


# ---------------------------------------------------------------- outcomes
def later(B, E):
    """After the cross bar and through the watch's last bar: did price trade through the far edge (by a tick), did it reach the mirror (one range width
    beyond the crossed edge), and which came first."""
    ns, h, l = (B[x].to_numpy() for x in ('ns', 'high', 'low')); a = np.searchsorted(ns, E.ns.to_numpy()) + 1; b = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    far, mir, first, mins = np.zeros(len(E), bool), np.zeros(len(E), bool), np.full(len(E), 'neither', dtype=object), np.full(len(E), np.nan)
    for n, (d, H, L, W) in enumerate(zip(E.d.to_numpy(), E.H.to_numpy(), E.L.to_numpy(), E.W.to_numpy())):
        hf = (h[a[n]:b[n]] >= H + TICK) if d == 1 else (l[a[n]:b[n]] <= L - TICK); hm = (l[a[n]:b[n]] <= L - W) if d == 1 else (h[a[n]:b[n]] >= H + W)
        tf, tm = (int(np.argmax(hf)) if hf.any() else BIG), (int(np.argmax(hm)) if hm.any() else BIG); far[n], mir[n] = tf < BIG, tm < BIG
        first[n] = 'far' if tf < tm else 'mirror' if tm < tf else 'neither' if tf == BIG else 'same bar'
        if tf < BIG:
            mins[n] = tf + 1
    return E.assign(far=far, mirror=mir, first=first, far_min=mins)


def trades(B, E, f, toward=True):
    """Entry at the open of the bar after the cross bar. D = the distance from the entry to the far edge. toward: target = the far edge, stop = f x D the other
    way. not toward (the mirror trade): target = D away from the range, stop = f x D toward the far edge. Out at the close of the watch's last bar.
    Fills: the barrier, or the bar's open if it opened beyond it; stop and target inside one bar = no result at f = 1 (out at that bar's close), the stop
    otherwise. Rows whose entry is already at or past the far edge are dropped. code +1 target, -1 stop, 0 time; gross = points with the trade before costs."""
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); a = np.searchsorted(ns, E.ns.to_numpy()) + 1; b = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    n_ev = len(E); code, gross, entry, dist, held = (np.full(n_ev, np.nan) for _ in range(5)); dd, HH, LL = E.d.to_numpy(), E.H.to_numpy(), E.L.to_numpy()
    for n in range(n_ev):
        i0, i1, d = a[n], b[n], dd[n]
        if i0 >= i1:
            continue
        e = float(o[i0]); F = HH[n] if d == 1 else LL[n]; D = d * (F - e)
        if D <= 0:
            continue
        side, tg, stp = (d, F, e - d * f * D) if toward else (-d, e - d * D, e + d * f * D)
        hs = (l[i0:i1] <= stp) if side == 1 else (h[i0:i1] >= stp); ht = (h[i0:i1] >= tg) if side == 1 else (l[i0:i1] <= tg)
        fs, ft = (int(np.argmax(hs)) if hs.any() else BIG), (int(np.argmax(ht)) if ht.any() else BIG)
        if fs == ft and fs < BIG and f == 1.0:
            code[n] = 0; px = c[i0 + fs]; j = fs
        elif fs <= ft and fs < BIG:
            code[n] = -1; px = min(stp, o[i0 + fs]) if side == 1 else max(stp, o[i0 + fs]); j = fs
        elif ft < fs:
            code[n] = 1; px = max(tg, o[i0 + ft]) if side == 1 else min(tg, o[i0 + ft]); j = ft
        else:
            code[n] = 0; px = c[i1 - 1]; j = i1 - 1 - i0
        entry[n], gross[n], dist[n], held[n] = e, side * (px - e), D, j + 1
    Z = E.assign(entry=entry, code=code, gross=gross, dist=dist, held=held)
    return Z[Z.code.notna()].reset_index(drop=True)


# ---------------------------------------------------------------- statistics
def usd(ga, adr_ref):
    return float(2.0 * (np.mean(ga) * adr_ref - Q.COST)) if len(ga) else NAN


def stat(Z, f):
    """One cell under one shape. effect = targets minus stops per trade; dollars a trade on one MNQ after 1.0 point of costs, gross scaled by ADR20."""
    if len(Z) < 20:
        return dict(n=int(len(Z)))
    x = Z.code.to_numpy(float); ga = (Z.gross / Z.adr).to_numpy(float); d = Z.trade_date; hh = (d < pd.Timestamp(HALF)).to_numpy(); late = (d >= pd.Timestamp(LATE)).to_numpy(); mm = lambda q: float(q.mean()) if len(q) else NAN   # noqa: E731
    pp, ci, mde = V.p_one(x, d.to_numpy()); pn = V.p_one(-x, d.to_numpy())[0]; pu, cu, _ = V.p_one(ga, d.to_numpy())
    return dict(n=int(len(x)), effect=mm(x), ci90=ci, p_two=float(min(1.0, 2.0 * min(pp, pn))), mde80=float(mde), win=float((x > 0).mean()), stop=float((x < 0).mean()), time=float((x == 0).mean()), breakeven=float(f / (1.0 + f)),
                halves=[mm(x[hh]), mm(x[~hh])], late=[int(late.sum()), mm(x[late])], usd_cal=usd(ga, ADR_CAL), usd_now=usd(ga, ADR_NOW), usd_ci_now=[float(2 * (cu[0] * ADR_NOW - Q.COST)), float(2 * (cu[1] * ADR_NOW - Q.COST))],
                usd_halves=[usd(ga[hh], ADR_NOW), usd(ga[~hh], ADR_NOW)], usd_late=usd(ga[late], ADR_NOW), p_usd_pos=float(pu), held=float(Z.held.median()), dist_adr=float((Z.dist / Z.adr).median()),
                win_late=float((x[late] > 0).mean()) if late.any() else NAN)


def odds(X):
    """The plain odds of one group of events after `later`."""
    if not len(X):
        return dict(n=0)
    late = X[X.trade_date >= pd.Timestamp(LATE)]; f = lambda q: {k: float((q['first'] == k).mean()) for k in ('far', 'mirror', 'neither', 'same bar')}   # noqa: E731
    return dict(n=int(len(X)), far=float(X.far.mean()), mirror=float(X.mirror.mean()), first=f(X), far_late=float(late.far.mean()) if len(late) else NAN, mirror_late=float(late.mirror.mean()) if len(late) else NAN, n_late=int(len(late)),
                w_adr=float((X.W / X.adr).median()), far_min=float(X.far_min.median()) if X.far.any() else NAN)


# ---------------------------------------------------------------- stages
def describe():
    """COUNTS ONLY: builds the event tables, the width thirds, the counted list and the power. No bar after a cross bar is read."""
    import statistics
    os.makedirs(OUT, exist_ok=True); res = {'counts': {}, 'tally': {}, 'width_cuts': {}}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E, tally = events(B); E.to_parquet(os.path.join(OUT, f'events_{root}.parquet')); res['tally'][root] = tally; del B
        print(f'{root} tally: ' + ', '.join(f'{k} {v}' for k, v in sorted(tally.items())))
        for cell in CELLS:
            X = E[E.cell == cell]
            if not len(X):
                res['counts'][f'{root}_{cell}'] = dict(n=0); continue
            wa = X.W / X.adr
            if root == 'NQ':
                res['width_cuts'][cell] = [round(float(wa.quantile(1 / 3)), 3), round(float(wa.quantile(2 / 3)), 3)]
            clk = {name: int(((X.m >= a) & (X.m <= b)).sum()) for name, a, b in CLOCKS} if not cell.startswith('VA_O') else {}
            res['counts'][f'{root}_{cell}'] = dict(n=int(len(X)), low_first=int((X.edge == 'L').sum()), high_first=int((X.edge == 'H').sum()), w_adr_median=float(wa.median()), clocks=clk, late=int((X.trade_date >= pd.Timestamp(LATE)).sum()),
                                                  by_year={str(y): int(n) for y, n in X.groupby(X.trade_date.dt.year).size().items()})
            print(f"{root} {cell}: n {len(X)} | low edge first {int((X.edge == 'L').sum())}, high edge first {int((X.edge == 'H').sum())} | median width {wa.median():.3f} ADR20 | 2023-25 {res['counts'][f'{root}_{cell}']['late']} | {clk}", flush=True)
    counted = [c for c in COUNTED if res['counts'][f'NQ_{c}']['n'] >= MIN_N]; res['counted'] = counted; z = statistics.NormalDist().inv_cdf(1 - ALPHA / (2 * max(len(counted), 1)))
    for c in counted:
        n = res['counts'][f'NQ_{c}']['n']; se = SD_TRADE / np.sqrt(n); res[f'power_{c}'] = dict(n=n, se=float(se), found_80pct=float((z + 0.84) * se))
        print(f'POWER {c}: n {n}, standard error about {se:.3f}; a true effect of {(z + 0.84) * se:.3f} either way is found 80% of the time')
    print('counted:', counted, '| width thirds (W / ADR20):', res['width_cuts'])
    json.dump(res, open(os.path.join(OUT, 'describe.json'), 'w'), indent=1)


def plain_first(bars, H, L, p0):
    """The first cross again, bar by bar, from the prereg text. bars: (ns, start minute, open, high, low, close) in time order."""
    pc = p0
    for n, (t, m, _, hh, ll, cc) in enumerate(bars):
        ins = L <= pc <= H; hits = [k for k, ok in ((('BO', 'H'), ins and hh >= H + TICK), (('BO', 'L'), ins and ll <= L - TICK), (('RE', 'H'), pc > H and ll <= H - TICK), (('RE', 'L'), pc < L and hh >= L + TICK)) if ok]
        if hits:
            return n, t, m, (hits[0] if len(hits) == 1 else None)
        pc = cc
    return None


def audit(n=200):
    """No outcome: the overnight and IB edges and every first cross of random sessions against a plain recount from the raw bars."""
    bad = 0
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E = pd.read_parquet(os.path.join(OUT, f'events_{root}.parquet')); sm = (B.clock.to_numpy() - 1) % 1440; B = B.assign(sm=sm, row=np.arange(len(B))); close = B.close.to_numpy(float); kk = B.contract.to_numpy()
        dates = pd.Series(E.trade_date.unique()).sample(n, random_state=322_007); good = tot = 0
        for td in dates:
            g = B[B.trade_date == td]; on = g[(g.sm >= 1080) | (g.sm < 570)]; r = g[(g.sm >= 570) & (g.sm < 960)]; ib = r[r.sm < 630]; Ed = E[E.trade_date == td]
            watch = {'ON': (r, on.high.max(), on.low.min(), CUT_RTH), 'IB': (r[r.sm >= 630], ib.high.max(), ib.low.min(), CUT_RTH)}
            for cell in ('VA', 'VA_O'):
                q = Ed[Ed.cell.str.startswith(cell + '_B') | Ed.cell.str.startswith(cell + '_R')]
                if len(q):
                    watch[cell] = ((r if cell == 'VA' else on), float(q.H.iloc[0]), float(q.L.iloc[0]), CUT_RTH if cell == 'VA' else None)
            for cell, (w, H, L, cut) in watch.items():
                q = Ed[Ed.cell.isin([f'{cell}_BO', f'{cell}_RE'])]; tot += 1
                if not len(w) or H - L < MIN_W:
                    good += int(len(q) == 0); continue
                r0 = int(w.row.iloc[0]); p0 = close[r0 - 1] if (r0 > 0 and kk[r0 - 1] == kk[r0]) else float(w.open.iloc[0])
                pf = plain_first(list(zip(w.ns, w.sm, w.open, w.high, w.low, w.close)), H, L, p0)
                okcut = pf is not None and pf[3] is not None and pf[0] + 1 < len(w) and ((pf[2] < cut) if cut else (pf[2] >= 1080 or pf[2] <= CUT_O))
                if not okcut:
                    good += int(len(q) == 0); continue
                good += int(len(q) == 1 and int(q.ns.iloc[0]) == int(pf[1]) and q.cell.iloc[0] == f'{cell}_{pf[3][0]}' and q.edge.iloc[0] == pf[3][1] and abs(q.H.iloc[0] - H) < 1e-9 and abs(q.L.iloc[0] - L) < 1e-9)
        bad += tot - good; print(f'{root}: {good} of {tot} session-range checks equal the plain recount ({len(dates)} sessions)', flush=True); del B
    sys.exit(1 if bad else 0)


def look_once(name, tests, label, notes):
    mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/range_traverse.py', prereg=PREREG,
                                                 claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def third(X, cuts):
    wa = (X.W / X.adr).to_numpy(float); return np.where(wa <= cuts[0], 'narrow', np.where(wa <= cuts[1], 'middle', 'wide'))


def screen():
    D = json.load(open(os.path.join(OUT, 'describe.json'))); counted = D['counted']
    look = look_once('screen', len(counted), f'Row 322: after the first cross of a range edge (overnight range, IB, prior-day value area), the far edge against an equal move the other way; counted cells {", ".join(counted)}, two-sided, Holm {ALPHA}; plain odds and two tighter stops described',
                     dict(counted=counted, shapes=list(SHAPES)))
    res = {'look': look, 'counted': counted, 'odds': {}, 'trades': {}, 'ES': {}}; B = V.frame('NQ', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_NQ.parquet')); X = later(B, E); X.to_parquet(os.path.join(OUT, 'later_NQ.parquet')); T = {}
    for f in SHAPES:
        for tw in (True, False):
            T[(f, tw)] = trades(B, E, f, tw); T[(f, tw)].to_parquet(os.path.join(OUT, f"trades_NQ_{'toward' if tw else 'away'}_{f}.parquet"))
    for cell in CELLS:
        Xc = X[X.cell == cell]
        if not len(Xc):
            continue
        cuts = D['width_cuts'][cell]; th = third(Xc, cuts); res['odds'][cell] = {'ALL': odds(Xc), 'low edge first': odds(Xc[Xc.edge == 'L']), 'high edge first': odds(Xc[Xc.edge == 'H'])}
        res['odds'][cell].update({f'width {k}': odds(Xc[th == k]) for k in ('narrow', 'middle', 'wide')})
        if not cell.startswith('VA_O'):
            res['odds'][cell].update({f'first cross {name}': odds(Xc[(Xc.m >= a) & (Xc.m <= b)]) for name, a, b in CLOCKS})
        res['trades'][cell] = {f"{'TOWARD' if tw else 'AWAY'}|{f}": stat(Z[Z.cell == cell], f) for (f, tw), Z in T.items()}; Z1 = T[(1.0, True)]; Z1 = Z1[Z1.cell == cell]; t1 = third(Z1, cuts)
        res['trades'][cell].update({'TOWARD|1.0|low edge first': stat(Z1[Z1.edge == 'L'], 1.0), 'TOWARD|1.0|high edge first': stat(Z1[Z1.edge == 'H'], 1.0)})
        res['trades'][cell].update({f'TOWARD|1.0|width {k}': stat(Z1[t1 == k], 1.0) for k in ('narrow', 'middle', 'wide')})
        res['trades'][cell]['by_year'] = {str(y): [int(len(q)), float(q.code.mean())] for y, q in Z1.groupby(Z1.trade_date.dt.year)}
    del B
    B = V.frame('ES', 'calib'); Ee = pd.read_parquet(os.path.join(OUT, 'events_ES.parquet')); Xe = later(B, Ee); Ze = trades(B, Ee, 1.0, True); del B
    for cell in CELLS:
        if (Ee.cell == cell).any():
            res['ES'][cell] = dict(odds=odds(Xe[Xe.cell == cell]), trade=stat(Ze[Ze.cell == cell], 1.0))
    for cell, hp in zip(counted, VAL.holm([res['trades'][c]['TOWARD|1.0']['p_two'] for c in counted])):
        r = res['trades'][cell]['TOWARD|1.0']; sg = 1.0 if r['effect'] >= 0 else -1.0; w = r if sg > 0 else res['trades'][cell]['AWAY|1.0']; es = res['ES'].get(cell, {}).get('trade', {}).get('effect', NAN)
        r.update(holm=float(hp), winner='TOWARD the far edge' if sg > 0 else 'AWAY from the range', es_effect=float(es))
        r['lead'] = bool(hp < ALPHA and abs(r['effect']) >= FLOOR and min(sg * r['halves'][0], sg * r['halves'][1]) > 0 and sg * r['late'][1] > 0 and w['usd_cal'] > 0 and w['usd_late'] > 0 and np.sign(es) == sg)
        r['verdict'] = f"LEAD ({r['winner']})" if r['lead'] else 'NOT SHOWN'
    for cell in CELLS:
        if cell not in res['odds']:
            continue
        print(f"===== {cell} ({'COUNTED' if cell in counted else 'described'}) =====")
        for k, v in res['odds'][cell].items():
            if v.get('n', 0) >= 20:
                print(f"   odds | {k:26s} n {v['n']:5d} | far edge crossed later {v['far']:.3f} (2023-25 {v['far_late']:.3f}, n {v['n_late']}) | one more width the other way {v['mirror']:.3f} (2023-25 {v['mirror_late']:.3f}) | "
                      f"first: far {v['first']['far']:.3f}, other way {v['first']['mirror']:.3f}, neither {v['first']['neither']:.3f} | median width {v['w_adr']:.3f} ADR20 | median minutes to the far edge {v['far_min']:.0f}")
        for k, v in res['trades'][cell].items():
            if k != 'by_year' and v.get('n', 0) >= 20:
                print(f"   trade | {k:28s} n {v['n']:5d} | win {v['win']:.3f} (needs {v['breakeven']:.3f}; 2023-25 {v['win_late']:.3f}) stop {v['stop']:.3f} time {v['time']:.3f} | targets minus stops {v['effect']:+.4f} [90% {v['ci90'][0]:+.3f}, {v['ci90'][1]:+.3f}] p {v['p_two']:.4f}"
                      + (f" Holm {v['holm']:.4f} -> {v['verdict']} (ES {v['es_effect']:+.3f})" if 'holm' in v else '') + f" | halves {v['halves'][0]:+.3f} / {v['halves'][1]:+.3f} | 2023-25 n {v['late'][0]} {v['late'][1]:+.3f} | "
                      f"$ per MNQ at ADR {ADR_NOW} {v['usd_now']:+.2f} [90% {v['usd_ci_now'][0]:+.2f}, {v['usd_ci_now'][1]:+.2f}] (halves {v['usd_halves'][0]:+.2f} / {v['usd_halves'][1]:+.2f}, 2023-25 {v['usd_late']:+.2f}) | median target distance {v['dist_adr']:.3f} ADR20, held {v['held']:.0f} min")
        if cell in res['ES']:
            e = res['ES'][cell]; print(f"   ES | far edge crossed later {e['odds']['far']:.3f}, other way {e['odds']['mirror']:.3f} (n {e['odds']['n']}) | even race: targets minus stops {e['trade'].get('effect', NAN):+.4f} (n {e['trade'].get('n', 0)})")
        print('   by year, even race toward the far edge [n, targets minus stops]: ' + ', '.join(f'{y} {v[0]} {v[1]:+.3f}' for y, v in res['trades'][cell]['by_year'].items()), flush=True)
    json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def plain_trade(o, h, l, c, a, b, d, F, f, toward):
    """One trade bar by bar from the prereg text."""
    e = o[a]; D = d * (F - e)
    if D <= 0 or a >= b:
        return None
    side, tg, stp = (d, F, e - d * f * D) if toward else (-d, e - d * D, e + d * f * D)
    for j in range(a, b):
        hs = l[j] <= stp if side == 1 else h[j] >= stp; ht = h[j] >= tg if side == 1 else l[j] <= tg
        if hs and ht and f == 1.0:
            return 0, side * (c[j] - e)
        if hs:
            return -1, side * ((min(stp, o[j]) if side == 1 else max(stp, o[j])) - e)
        if ht:
            return 1, side * ((max(tg, o[j]) if side == 1 else min(tg, o[j])) - e)
    return 0, side * (c[b - 1] - e)


def recount_ok(B, Z, f, toward, n=300, seed=322_009):
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); pick = Z.sample(min(n, len(Z)), random_state=seed); good = 0
    for row in pick.itertuples():
        a = int(np.searchsorted(ns, row.ns)) + 1; b = int(np.searchsorted(ns, row.end_ns)) + 1; r = plain_trade(o, h, l, c, a, b, int(row.d), float(row.H if row.d == 1 else row.L), f, toward)
        good += int(r is not None and r[0] == row.code and abs(r[1] - row.gross) < 1e-9)
    return good, len(pick)


def recount():
    B = V.frame('NQ', 'calib'); bad = 0
    for f in SHAPES:
        for tw in (True, False):
            name = f"{'toward' if tw else 'away'}_{f}"; g, n = recount_ok(B, pd.read_parquet(os.path.join(OUT, f'trades_NQ_{name}.parquet')), f, tw); bad += n - g; print(f'{name}: {g} of {n} trades equal the bar-by-bar recount', flush=True)
    sys.exit(1 if bad else 0)


# ---------------------------------------------------------------- rigor diagnostics (added after look 930; description only, no verdict)
WITH_CROSS = (('ON_BO', False), ('IB_BO', False), ('VA_BO', False), ('VA_RE', True))   # the trade in the direction of the first cross


def rigor():
    """How much the described 'with the cross' dollars rest on a few days, on which years, on which exit, and whether ES agrees. No new cell, no verdict."""
    look_once('rigor', 0, 'Row 322 rigor diagnostics on the described with-the-cross dollars (no verdict): top-day share, by year, by exit, long / short, ES at the same shapes', dict(shapes=list(SHAPES), cells=[c for c, _ in WITH_CROSS]))
    res = {}; dollars = lambda ga: 2.0 * (ga * ADR_NOW - Q.COST)   # noqa: E731
    for cell, tw in WITH_CROSS:
        for f in SHAPES:
            Z = pd.read_parquet(os.path.join(OUT, f"trades_NQ_{'toward' if tw else 'away'}_{f}.parquet")); Z = Z[Z.cell == cell]; u = dollars((Z.gross / Z.adr).to_numpy(float)); o = np.sort(u)[::-1]; n = len(u); long_ = ((Z.d.to_numpy() > 0) == tw)
            r = dict(n=n, mean=float(u.mean()), median=float(np.median(u)), top5_share=float(o[:5].sum() / u.sum()) if u.sum() else NAN, mean_wo_top5=float(o[5:].mean()), mean_wo_top20=float(o[20:].mean()), mean_wo_top1pct=float(o[max(1, n // 100):].mean()),
                     by_exit={k: [float((Z.code.to_numpy() == c).mean()), float(u[Z.code.to_numpy() == c].mean())] for k, c in (('target', 1), ('stop', -1), ('time', 0))},
                     long=[int(long_.sum()), float(u[long_].mean())], short=[int((~long_).sum()), float(u[~long_].mean())],
                     by_year={str(y): [int(len(q)), float(dollars((q.gross / q.adr).to_numpy(float)).mean())] for y, q in Z.groupby(Z.trade_date.dt.year)})
            res[f'{cell}|{f}'] = r
            print(f"{cell} with the cross f {f} | n {n} | $ mean {r['mean']:+.2f} median {r['median']:+.2f} | top 5 days = {r['top5_share']:.0%} of the total | without top 5 {r['mean_wo_top5']:+.2f}, top 20 {r['mean_wo_top20']:+.2f}, top 1% {r['mean_wo_top1pct']:+.2f} | "
                  f"exits [share, $]: " + ', '.join(f"{k} {v[0]:.2f} {v[1]:+.0f}" for k, v in r['by_exit'].items()) + f" | long n {r['long'][0]} {r['long'][1]:+.2f}, short n {r['short'][0]} {r['short'][1]:+.2f}", flush=True)
            print('      by year [n, $]: ' + ', '.join(f"{y} {v[0]} {v[1]:+.1f}" for y, v in r['by_year'].items()), flush=True)
    B = V.frame('ES', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_ES.parquet')); res['ES'] = {}
    for cell, tw in WITH_CROSS:
        for f in SHAPES:
            Zn = pd.read_parquet(os.path.join(OUT, f"trades_NQ_{'toward' if tw else 'away'}_{f}.parquet")); Zn = Zn[Zn.cell == cell]; gn = (Zn.gross / Zn.adr).to_numpy(float); pn, cn, _ = V.p_one(gn, Zn.trade_date.to_numpy())
            Ze = trades(B, E[E.cell == cell], f, tw); ge = (Ze.gross / Ze.adr).to_numpy(float); pe, ce, _ = V.p_one(ge, Ze.trade_date.to_numpy()); hh = (Ze.trade_date < pd.Timestamp(HALF)).to_numpy(); lt = (Ze.trade_date >= pd.Timestamp(LATE)).to_numpy()
            res['ES'][f'{cell}|{f}'] = dict(n=int(len(ge)), mean=float(ge.mean()), ci90=[float(ce[0]), float(ce[1])], p_one=float(pe), halves=[float(ge[hh].mean()), float(ge[~hh].mean())], late=float(ge[lt].mean()), nq_mean=float(gn.mean()), nq_ci90=[float(cn[0]), float(cn[1])], nq_p_one=float(pn))
            print(f"{cell} with the cross f {f} | gross, share of ADR20 | NQ {gn.mean():+.4f} [90% {cn[0]:+.4f}, {cn[1]:+.4f}] one-sided p {pn:.4f} | ES n {len(ge)} {ge.mean():+.4f} [90% {ce[0]:+.4f}, {ce[1]:+.4f}] one-sided p {pe:.4f} "
                  f"(halves {ge[hh].mean():+.4f} / {ge[~hh].mean():+.4f}, 2023-25 {ge[lt].mean():+.4f})", flush=True)
    json.dump(res, open(os.path.join(OUT, 'rigor.json'), 'w'), indent=1)


# ---------------------------------------------------------------- selftest (synthetic only)
def synth(over):
    """Three flat sessions at 100: overnight 18:00-09:29 then cash 09:30-15:59. over = {(session, start minute): (open, high, low, close)}."""
    mins = np.r_[np.arange(1080, 1440), np.arange(0, 960)]; rows = []
    for si in range(3):
        for k, m in enumerate(mins):
            a, b, c2, d = over.get((si, int(m)), (100.0, 100.0, 100.0, 100.0)); rows.append(((si * 2000 + k) * NS, pd.Timestamp('2020-01-02') + pd.Timedelta(days=si), (int(m) + 1) if m < 1439 else 1440, 'X', a, b, c2, d, 1.0, False))
    return pd.DataFrame(rows, columns=['ns', 'trade_date', 'clock', 'contract', 'open', 'high', 'low', 'close', 'volume', 'thin'])


def selftest():
    ok = []; a = np.array; pc = a([100.0, 100, 100, 100]); flat = a([100.0, 100, 100, 100])
    ok.append(('break out through the high', first_cross(pc, a([100.0, 104, 105.25, 100]), flat, 105, 95) == (2, ('BO', 'H'))))
    ok.append(('break out through the low', first_cross(pc, flat, a([100.0, 94.75, 90, 100]), 105, 95) == (1, ('BO', 'L'))))
    ok.append(('touching an edge exactly is not a cross', first_cross(pc, a([100.0, 105, 105, 105]), a([95.0, 95, 95, 95]), 105, 95) is None))
    ok.append(('coming back in from below', first_cross(a([90.0, 90, 90, 96]), a([91.0, 95, 95.25, 99]), a([89.0, 89, 89, 96]), 105, 95) == (2, ('RE', 'L'))))
    ok.append(('coming back in from above', first_cross(a([110.0, 110, 110]), a([111.0, 111, 111]), a([106.0, 104.75, 100]), 105, 95) == (1, ('RE', 'H'))))
    ok.append(('one bar through both edges is not used', first_cross(pc, a([100.0, 106, 100, 100]), a([100.0, 94, 100, 100]), 105, 95) == (1, None)))
    over = {(1, 1200): (100, 110, 100, 100), (1, 1300): (100, 100, 95, 100), (1, 575): (100, 101.5, 100, 100), (1, 600): (100, 104, 99, 100), (1, 645): (100, 105, 100, 100), (1, 720): (100, 100, 94, 100), (1, 721): (96, 97, 95.5, 96)}
    B = synth(over); P = {'D|0': {'vah': 103.0, 'val': 101.0, 'poc': 102.0}}; adr = {d: 50.0 for d in B.trade_date.unique()}; E, tally = events(B, P, adr); g = lambda c: E[E.cell == c].iloc[0] if (E.cell == c).any() else None   # noqa: E731
    on, ib, va, vo = g('ON_BO'), g('IB_BO'), g('VA_RE'), g('VA_O_RE')
    ok.append(('overnight range and its first cash-hours cross', on is not None and (on.H, on.L, on.edge, on.m, on.d) == (110.0, 94.99999 + 0.00001, 'L', 720, 1)))
    ok.append(('IB range and its first cross after 10:30', ib is not None and (ib.H, ib.L, ib.edge, ib.m, ib.d) == (104.0, 99.0, 'H', 645, -1)))
    ok.append(('value area entered from below at 09:35', va is not None and (va.edge, va.m, va.d) == ('L', 575, 1)))
    ok.append(('value area overnight: entered from below at 20:00', vo is not None and (vo.edge, vo.m) == ('L', 1200)))
    ok.append(('a flat session gives no event', not (E.trade_date == B.trade_date.min()).any()))
    B2 = B.copy(); late = (B2.trade_date == E.trade_date.iloc[0]) & (((B2.clock - 1) % 1440) >= 722) & (((B2.clock - 1) % 1440) < 960); B2.loc[late, ['open', 'high', 'low', 'close']] *= 3.0; E2, _ = events(B2, P, adr)
    ok.append(('bars after the cross bars change no event', E.drop(columns='end_ns').equals(E2.drop(columns='end_ns'))))
    X = later(B, E); xo = X[X.cell == 'ON_BO'].iloc[0]; ok.append(('later: neither the far edge nor the mirror on a flat tail', (not xo.far) and (not xo.mirror) and xo['first'] == 'neither'))
    Bt = B.copy(); row = Bt[(Bt.trade_date == on.trade_date) & (((Bt.clock - 1) % 1440) == 800)].index[0]; Bt.loc[row, ['high']] = 111.0; Xt = later(Bt, E); xt = Xt[Xt.cell == 'ON_BO'].iloc[0]
    ok.append(('later: the far edge crossed 79 bars after the cross bar', bool(xt.far) and xt['first'] == 'far' and xt.far_min == 80))
    Eo = E[E.cell == 'ON_BO']; z = trades(Bt, Eo, 1.0, True).iloc[0]; ok.append(('toward: entry 96, target the overnight high 110 (+14)', z.entry == 96.0 and z.code == 1 and abs(z.gross - 14) < 1e-9 and abs(z.dist - 14) < 1e-9))
    z = trades(Bt, Eo, 1.0, False).iloc[0]; ok.append(('away: the mirror trade is stopped at the far edge (-14)', z.code == -1 and abs(z.gross + 14) < 1e-9))
    Bs = B.copy(); row = Bs[(Bs.trade_date == on.trade_date) & (((Bs.clock - 1) % 1440) == 730)].index[0]; Bs.loc[row, ['low']] = 92.0
    z = trades(Bs, Eo, 0.25, True).iloc[0]; ok.append(('toward with a quarter stop: stopped at 92.5 (-3.5)', z.code == -1 and abs(z.gross + 3.5) < 1e-9))
    z = trades(Bs, Eo, 1.0, True).iloc[0]; ok.append(('toward with the even stop: not stopped, out at the close (+4)', z.code == 0 and abs(z.gross - 4) < 1e-9))
    z = trades(Bs, Eo, 0.25, False).iloc[0]; ok.append(('away with a quarter stop: stopped when price returns to 100, filled at that bar open (-4)', z.code == -1 and abs(z.gross + 4) < 1e-9))
    for f in SHAPES:
        for tw in (True, False):
            for Bx in (Bt, Bs):
                gd, n = recount_ok(Bx, trades(Bx, E, f, tw), f, tw); ok.append((f'bar-by-bar recount equals the trade walker (f {f}, toward {tw}: {gd} / {n})', gd == n and n > 0))
    for name, good in ok:
        print('ok  ' if good else 'FAIL', name)
    sys.exit(0 if all(g2 for _, g2 in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'audit': audit, 'screen': screen, 'recount': recount, 'rigor': rigor}[sys.argv[1]]()
