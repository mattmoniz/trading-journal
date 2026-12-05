"""The good list, round 2 (register row 317; FROZEN prereg docs/GOOD_LIST_R2_PREREG_20261205.md; family / claim good_list_r2_20261205).
Each cell = one library setup's trigger (live parameters) on NQ one-minute bars 2016-09-09..2025-05-16, taken in the setup's own
direction at the next bar's open, +-0.25 ADR20, 120 minutes. Two-sided, Benjamini-Hochberg across the batch.
Stages: selftest | screenA (logs its look first) | shape <cell>.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_r2.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

Q = V.Q; FAMILY = CLAIM = 'good_list_r2_20261205'; PREREG = 'docs/GOOD_LIST_R2_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'good_list_r2')
K, HZ, FLOOR, QMAX, HALF, ADRS = 0.25, 120, 0.05, 0.10, '2021-01-01', (637.9, 910.4)
A_MULT, A_HOLD, IN_BAND, OUT_BAND = 0.25, 2, 0.03, 0.01                              # live ACD settings (risk_settings); pullback band in ADR20
CELLS_A = ['OD5_GO', 'OD5_PB', 'OD15_GO', 'OD15_PB', 'A_FIRE', 'C_PAIRED', 'TRT']


def call(hi, lo, last, orh, orl):
    """Port of classifyACDOpeningCall (server/services/openingCallClassifier.js): +1 / -1 for an OPEN_DRIVE up / down, else 0; plus the type."""
    rng = orh - orl
    if len(hi) < 5 or not rng > 0:
        return 0, None
    ext, ext50 = 0.3 * rng, 0.5 * rng; above, below = hi.max() - orh, orl - lo.min()
    if above > ext and below > ext:
        return 0, 'OPEN_TEST_DRIVE'
    if (above > ext50 and below < 0.3 * ext) or (below > ext50 and above < 0.3 * ext):
        return (1 if above > below else -1), 'OPEN_DRIVE'
    return 0, ('OPEN_REJECTION_REVERSE' if (above > ext or below > ext) and abs(last - (orh + orl) / 2) < 0.4 * rng else 'OPEN_AUCTION')


def a_fire(mn, hi, lo, orh, orl):
    """Port of the A state machine in computeACDFromBars (server/services/acdService.js) on bars 09:35-10:59: (index, +1 / -1) or (-1, 0)."""
    rng = orh - orl; up, dn = orh + A_MULT * rng, orl - A_MULT * rng; ur = dr = None
    for i in range(len(mn)):
        if not 575 <= mn[i] < 660:
            continue
        if dr is None:
            if ur is None and hi[i] >= up:
                ur = mn[i]
            if ur is not None:
                if lo[i] < orh:
                    ur = None
                elif mn[i] - ur >= A_HOLD:
                    return i, 1
        if ur is None:
            if dr is None and lo[i] <= dn:
                dr = mn[i]
            if dr is not None:
                if hi[i] > orl:
                    dr = None
                elif mn[i] - dr >= A_HOLD:
                    return i, -1
    return -1, 0


def day_events(mn, hi, lo, cl, adr):
    """One cash session (mn = each bar's START minute, ET). Returns {cell: (bar index of the trigger, side)} and the 15-minute drive's size."""
    out = {}; first = lambda a, b: np.flatnonzero((mn >= a) & (mn < b))                # noqa: E731
    def band(side, edge, start):
        j = np.flatnonzero((mn >= start) & (mn < 900) & ((cl >= edge - IN_BAND * adr) & (cl <= edge + OUT_BAND * adr) if side > 0 else (cl <= edge + IN_BAND * adr) & (cl >= edge - OUT_BAND * adr)))
        return int(j[0]) if len(j) else -1
    o5, c15, o15, c45 = first(570, 575), first(570, 585), first(570, 585), first(570, 615); mag = np.nan
    if len(o5) == 5 and len(c15) == 15:
        orh, orl = hi[o5].max(), lo[o5].min(); s, _ = call(hi[c15], lo[c15], cl[c15[-1]], orh, orl)
        if s:
            out['OD5_GO'] = (int(c15[-1]), s); j = band(s, orh if s > 0 else orl, 585)
            if j >= 0:
                out['OD5_PB'] = (j, s)
        i, a = a_fire(mn, hi, lo, orh, orl)
        if a:
            out['A_FIRE'] = (i, a); j = np.flatnonzero((np.arange(len(mn)) > i) & (mn >= 600) & (mn < 960) & ((cl > orh) if a > 0 else (cl < orl)))
            if len(j):
                out['C_PAIRED'] = (int(j[0]), a); t = np.flatnonzero((np.arange(len(mn)) > j[0]) & (mn < 960) & ((cl < orl) if a > 0 else (cl > orh)))
                if len(t):
                    out['TRT'] = (int(t[0]), -a)
    if len(o15) == 15 and len(c45) == 45:
        orh, orl = hi[o15].max(), lo[o15].min(); s, _ = call(hi[c45], lo[c45], cl[c45[-1]], orh, orl)
        if s:
            out['OD15_GO'] = (int(c45[-1]), s); mag = s * (cl[c45[-1]] - (orh if s > 0 else orl)) / (orh - orl); j = band(s, orh if s > 0 else orl, 615)
            if j >= 0:
                out['OD15_PB'] = (j, s)
    return out, mag


def events(B):
    adr = Q.adr20(B); R = B[(B.clock >= 571) & (B.clock <= 960) & ~B.thin]; rows = []
    for td, g in R.groupby('trade_date', sort=True):
        a = float(adr.get(td, np.nan))
        if not a > 0 or len(g) < 60:
            continue
        ev, mag = day_events(g.clock.to_numpy() - 1, g.high.to_numpy(float), g.low.to_numpy(float), g.close.to_numpy(float), a); ns = g.ns.to_numpy()
        rows += [dict(cell=c, ns=int(ns[i]), trade_date=td, adr=a, s=s, mag=mag) for c, (i, s) in ev.items()]
    return pd.DataFrame(rows)


CELLS_B = ['BRACKET_BO', 'VWAP_RECLAIM', 'STOP_SWEEP']
BO_BEYOND, VW_AWAY, SW_MIN, SW_MAX, SW_BOUNCE = 0.01, 0.03, 0.006, 0.10, 0.03          # ADR20 fractions of the live point thresholds (5 / 15 / 3 / 50 / 15 points)


def first_true(m):
    j = np.flatnonzero(m); return int(j[0]) if len(j) else -1


def day_events_b(mn, hi, lo, cl, vol, adr, bracket, levels):
    """One cash session. bracket = (top, bottom) or None; levels = {name: (price, side, first minute it exists)}. Returns [(cell, bar index, side)]."""
    out = []
    if bracket is not None:
        for s, m in ((1, (mn >= 575) & (cl > bracket[0] + BO_BEYOND * adr)), (-1, (mn >= 575) & (cl < bracket[1] - BO_BEYOND * adr))):
            j = first_true(m)
            if j >= 0:
                out.append(('BRACKET_BO', j, s))
    b = (mn - 570) // 5; last = np.flatnonzero(np.r_[b[1:] != b[:-1], True]); full = last[np.r_[True, np.diff(last) == 5] & ((mn[last] - 570) % 5 == 4)]    # last minute of each complete 5-minute bar
    if len(full) >= 3:
        st = np.r_[0, last[:-1] + 1]; idx = {int(e): int(a) for a, e in zip(st, last)}; H = np.array([hi[idx[e]:e + 1].max() for e in full]); L = np.array([lo[idx[e]:e + 1].min() for e in full]); C = cl[full]
        Vv = np.array([max(vol[idx[e]:e + 1].sum(), 1.0) for e in full]); vw = np.cumsum((H + L + C) / 3 * Vv) / np.cumsum(Vv); below, above = C < vw, C > vw; lastfire = {1: -10**9, -1: -10**9}
        for i in range(2, len(full)):
            s = -1 if (below[i] and below[i - 1] and above[i - 2]) else 1 if (above[i] and above[i - 1] and below[i - 2]) else 0
            if s and abs(C[i] - vw[i]) > VW_AWAY * adr and mn[full[i]] - lastfire[s] >= 30:
                out.append(('VWAP_RECLAIM', int(full[i]), s)); lastfire[s] = mn[full[i]]
    rl, rh = pd.Series(lo).rolling(10).min().to_numpy(), pd.Series(hi).rolling(10).max().to_numpy(); t = np.arange(len(mn)) >= 29
    for name, (P, side, start) in levels.items():
        if not np.isfinite(P):
            continue
        if side == 'LOW':
            m = t & (mn >= start) & (rl < P - SW_MIN * adr) & (P - rl < SW_MAX * adr) & (cl > P) & (cl - rl > SW_BOUNCE * adr)
        else:
            m = t & (mn >= start) & (rh > P + SW_MIN * adr) & (rh - P < SW_MAX * adr) & (cl < P) & (rh - cl > SW_BOUNCE * adr)
        j = first_true(m)
        if j >= 0:
            out.append(('STOP_SWEEP', j, 1 if side == 'LOW' else -1))
    return out


def events_b(B):
    adr = Q.adr20(B); rows = []; ors = []; pd_hl = None; G = B[~B.thin]
    for td, g in G.groupby('trade_date', sort=True):
        ck = g.clock.to_numpy(); r = (ck >= 571) & (ck <= 960); a = float(adr.get(td, np.nan)); R = g[r]
        if len(R) < 60:
            continue
        mn, hi, lo, cl = R.clock.to_numpy() - 1, R.high.to_numpy(float), R.low.to_numpy(float), R.close.to_numpy(float); vol = (R.askv.fillna(0) + R.bidv.fillna(0)).to_numpy(float); ov = g[(ck > 1080) | (ck <= 570)]
        o5 = (mn >= 570) & (mn < 575); ib = (mn >= 570) & (mn < 630)
        if a > 0:
            lv = {'ONL': (ov.low.min() if len(ov) else np.nan, 'LOW', 570), 'ONH': (ov.high.max() if len(ov) else np.nan, 'HIGH', 570), 'PDL': (pd_hl[1] if pd_hl else np.nan, 'LOW', 570), 'PDH': (pd_hl[0] if pd_hl else np.nan, 'HIGH', 570),
                  'IBL': (lo[ib].min() if ib.sum() == 60 else np.nan, 'LOW', 630), 'IBH': (hi[ib].max() if ib.sum() == 60 else np.nan, 'HIGH', 630)}
            br = (max(x[0] for x in ors[-5:]), min(x[1] for x in ors[-5:])) if len(ors) >= 3 else None; ns = R.ns.to_numpy()
            rows += [dict(cell=c, ns=int(ns[i]), trade_date=td, adr=a, s=s, mag=np.nan) for c, i, s in day_events_b(mn, hi, lo, cl, vol, a, br, lv)]
        if o5.sum() == 5:
            ors.append((hi[o5].max(), lo[o5].min()))
        pd_hl = (hi.max(), lo.min())
    return pd.DataFrame(rows)


CELLS_C = [f + x for f in ('GVWAP', 'WOPEN', 'MOPEN', 'WVWAP', 'MVWAP') for x in ('_O', '_C')] + ['ORMID_C', 'IBMID_C']


def touches_any(L, lo2, hi2, pc, cl, elig, early, away, start=0, need_away=False):
    """good_list.touches for a level that may move bar by bar (L an array, NaN = no level yet). need_away: even the window's first touch
    needs an earlier close at least `away` from the level (a moving average is 'touched' all the time otherwise)."""
    import good_list as G
    L = np.broadcast_to(np.asarray(L, float), lo2.shape); ok = np.isfinite(L); inb = ok & (lo2 <= L) & (L <= hi2); inb[:start] = False; t = np.flatnonzero(inb)
    if not len(t):
        return []
    cf = np.cumsum(ok & (np.abs(cl - L) >= away) & ~inb); out = []; last = -10**9
    for n, j in enumerate(t):
        if (n or need_away) and cf[j] - (cf[t[n - 1]] if n else 0) <= 0:
            continue
        if elig[j] and pc[j] != L[j] and j - last >= G.HORIZON and not (early is not None and early[j]):
            out.append((int(j), -1 if pc[j] < L[j] else 1, n == 0)); last = j
    return out


def events_c(B):
    import good_list as G
    sm, S = G.sessions(B); wk = G.week_of(S); ns, kk = B.ns.to_numpy(), B.contract.to_numpy(); o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume'))
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); rows = []; cw = cm = None; wpv = wv = mpv = mv = 0.0; wopen = mopen = np.nan; AW = G.AWAY
    for i, s in enumerate(S):
        a, b = s['a'], s['b']; td = pd.Timestamp(s['td']); wfirst = wk[i] != cw
        if wfirst:
            cw, wpv, wv, wopen = wk[i], 0.0, 0.0, o[a]
        if (td.year, td.month) != cm:
            cm, mpv, mv, mopen = (td.year, td.month), 0.0, 0.0, o[a]
        wvw, mvw = (wpv / wv if wv > 0 else np.nan), (mpv / mv if mv > 0 else np.nan); A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']; tp = (h[a:b] + l[a:b] + c[a:b]) / 3; vv = np.maximum(v[a:b], 1.0)
        if s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) and r[0] > a:
            vw = np.cumsum(tp * vv) / np.cumsum(vv); vwp = np.r_[np.nan, vw[:-1]]                          # 24-hour VWAP through the previous bar, by position in the session
            def add(name, sess, L, base, lo2, hi2, pc, el, ea, need=False, start=0):
                for t in touches_any(L, lo2, hi2, pc, c[base], el, ea, AW * A, start, need):
                    rows.append(dict(cell=f'{name}_{sess}', ns=int(ns[base[t[0]]]), trade_date=td, adr=A, s=t[1], mag=np.nan))
            mr = sm[r]; pc = np.r_[c[r[0] - 1], c[r[:-1]]]; lo2, hi2 = np.fmin(l[r], pc), np.fmax(h[r], pc); el = (mr >= G.C_FIRST) & (mr <= G.C_LAST); ea = mr < G.C_FIRST
            add('GVWAP', 'C', vwp[r - a], r, lo2, hi2, pc, el, ea, True)
            for nm, L in (('WOPEN', wopen), ('MOPEN', mopen), ('WVWAP', wvw), ('MVWAP', mvw)):
                add(nm, 'C', L, r, lo2, hi2, pc, el, ea)
            for n in (5, 10):
                q = r[mr < 570 + n]
                if len(q) == n:
                    add('ORMID', 'C', (h[q].max() + l[q].min()) / 2, r, lo2, hi2, pc, (mr >= 570 + n) & (mr <= G.C_LAST), None, False, n)
            q = r[mr < 630]
            if len(q) == 60:
                add('IBMID', 'C', (h[q].max() + l[q].min()) / 2, r, lo2, hi2, pc, (mr >= 630) & (mr <= G.C_LAST), None, False, 60)
            if len(on) >= 60:
                mo = sm[on]; p0 = c[on[0] - 1] if (on[0] > 0 and kk[on[0] - 1] == s['k']) else o[on[0]]; pc = np.r_[p0, c[on[:-1]]]; lo2, hi2 = np.fmin(l[on], pc), np.fmax(h[on], pc)
                el = (mo >= G.O_FIRST) | (mo <= G.O_LAST); ea = (mo >= G.GLX0) & (mo < G.O_FIRST); add('GVWAP', 'O', vwp[on - a], on, lo2, hi2, pc, el, ea, True)
                for nm, L in (('WOPEN', np.nan if wfirst else wopen), ('MOPEN', mopen), ('WVWAP', wvw), ('MVWAP', mvw)):
                    add(nm, 'O', L, on, lo2, hi2, pc, el, ea)
        wpv += float((tp * vv).sum()); wv += float(vv.sum()); mpv += float((tp * vv).sum()); mv += float(vv.sum())
    return pd.DataFrame(rows)


def stat(Z):
    """Z = V.rides rows of one cell (ride / gross in the setup's own direction)."""
    x = Z.ride.to_numpy(float); p1, ci, _ = V.p_one(x, Z.trade_date.to_numpy()); p2, _, _ = V.p_one(-x, Z.trade_date.to_numpy()); h = Z.trade_date < pd.Timestamp(HALF); late = Z.trade_date >= pd.Timestamp('2023-01-01')
    usd = lambda q, sign, adr: float(2 * ((sign * q.gross / q.adr).mean() * adr - Q.COST)) if len(q) else np.nan      # noqa: E731
    side = 1 if x.mean() >= 0 else -1
    return dict(n=int(len(Z)), effect=float(x.mean()), ci90=ci, p=float(min(1.0, 2 * min(p1, p2))), won=int((x > 0).sum()), lost=int((x < 0).sum()), halves=[float(x[h].mean()), float(x[~h].mean())],
                late=[int(late.sum()), float(x[late].mean()) if late.any() else np.nan, usd(Z[late], side, ADRS[0])], side=side, usd={str(a): usd(Z, side, a) for a in ADRS})


def bh(ps):
    ps = np.asarray(ps, float); o = np.argsort(ps); q = np.empty(len(ps)); run = 1.0
    for rank in range(len(ps) - 1, -1, -1):
        run = min(run, ps[o[rank]] * len(ps) / (rank + 1)); q[o[rank]] = run
    return [float(v) for v in q]


def show(c, r):
    print(f"{c}: n {r['n']} | targets minus stops {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] two-sided p {r['p']:.4f} q {r.get('q', float('nan')):.4f} | won / lost {r['won']} / {r['lost']} | halves {r['halves'][0]:+.3f} / {r['halves'][1]:+.3f} | "
          f"2023-25: n {r['late'][0]}, {r['late'][1]:+.3f}, ${r['late'][2]:+.2f} | the paying side = {'the setup' if r['side'] > 0 else 'AGAINST the setup'}: $ per MNQ at ADR 637.9 {r['usd']['637.9']:+.2f}, at 910 {r['usd']['910.4']:+.2f} -> {r.get('verdict', '')}", flush=True)


def screen(cells, tag):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{tag}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars', kind='EXPLORE', tests=len(cells), label=f'Row 317 {tag}: good list round 2, {len(cells)} cells ({", ".join(cells)}), two-sided, BH 0.10',
                                                 script='scripts/edge_plan/good_list_r2.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{tag}1', notes=dict(k=K, horizon=HZ)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = {'screenA': events, 'screenB': events_b, 'screenC': events_c}[tag](B); E.to_parquet(os.path.join(OUT, f'events_{tag}.parquet')); res = {}
    for c in cells:
        Z = V.rides(B, E[E.cell == c].sort_values('ns').reset_index(drop=True), 0, K, HZ); Z.to_parquet(os.path.join(OUT, f'rides_{c}.parquet')); res[c] = stat(Z)
    for c, q in zip(cells, bh([res[c]['p'] for c in cells])):
        r = res[c]; r['q'] = q; side_ok = r['halves'][0] * r['halves'][1] > 0 and r['usd']['637.9'] > 0
        r['survives'] = bool(q < QMAX and abs(r['effect']) >= FLOOR and side_ok); r['verdict'] = 'SURVIVES the screen' if r['survives'] else 'does not survive'; show(c, r)
    for c in cells:
        Z = pd.read_parquet(os.path.join(OUT, f'rides_{c}.parquet')); print(f"   {c} by direction (described): long n {int((Z.s == 1).sum())}, {Z[Z.s == 1].ride.mean():+.3f}; short n {int((Z.s == -1).sum())}, {Z[Z.s == -1].ride.mean():+.3f}")
    Z = pd.read_parquet(os.path.join(OUT, 'rides_OD15_GO.parquet')) if tag == 'screenA' else pd.DataFrame()
    if 'mag' in Z.columns:
        big = Z.mag >= 0.479; print(f"   OD15_GO by the live magnitude split (described): at or above 0.479 OR n {int(big.sum())}, {Z[big].ride.mean():+.3f}; below n {int((~big).sum())}, {Z[~big].ride.mean():+.3f}")
    json.dump(res, open(os.path.join(OUT, f'screen_{tag}.json'), 'w'), indent=1, default=float)


def shape(c):
    """A survivor's reworked forms (read under the screen look's charge; replaces the base only at 1.5x the dollars with both halves)."""
    B = V.frame('NQ', 'calib'); E = pd.read_parquet(os.path.join(OUT, [f for f in sorted(os.listdir(OUT)) if f.startswith('events_')][0])); E = pd.concat([pd.read_parquet(os.path.join(OUT, f)) for f in os.listdir(OUT) if f.startswith('events_')])
    E = E[E.cell == c].sort_values('ns').reset_index(drop=True)
    for k, hz in ((0.25, 120), (0.10, 60), (0.25, 240)):
        for d in (0, 1, 5):
            r = stat(V.rides(B, E, d, k, hz)); print(f"{c} +-{k} ADR20 / {hz} min, entry {d} min later: n {r['n']} | {r['effect']:+.3f} | halves {r['halves'][0]:+.3f} / {r['halves'][1]:+.3f} | 2023-25 {r['late'][1]:+.3f} | $ at 637.9 {r['usd']['637.9']:+.2f} (side {r['side']:+d})", flush=True)


VAULT_FROM, RES_V, CHK_V = '2011-02-01', os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'vault_check_ok.json')


def code_hash():
    import hashlib
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def mopen(stage, first=None):
    """Amendment A1: the monthly-open overnight cell on one window. Returns the base-form rides, their statistics, the break side's one-sided p and two described forms."""
    B = V.frame('NQ', stage); E = events_c(B); E = E[E.cell == 'MOPEN_O']; E = (E[E.trade_date >= pd.Timestamp(first)] if first else E).sort_values('ns').reset_index(drop=True)
    Z = V.rides(B, E, 0, K, HZ); r = stat(Z); p_break, _, _ = V.p_one(-Z.ride.to_numpy(float), Z.trade_date.to_numpy()); alt = {'+-0.10 / 60 min': stat(V.rides(B, E, 0, 0.10, 60)), 'entry 5 min later': stat(V.rides(B, E, 5, K, HZ))}
    return Z, r, float(p_break), alt


def mopen_show(Z, r, p_break, alt):
    ok = bool(p_break < 0.05 and r['effect'] <= -FLOOR and r['side'] < 0 and r['usd']['637.9'] > 0); v = 'CONFIRMED' if ok else 'SAME DIRECTION, UNDER THE BAR' if r['effect'] < 0 else 'NOT SUPPORTED'
    print(f"MOPEN_O, the fade's ride: n {r['n']} | {r['effect']:+.4f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] | the break side one-sided p {p_break:.4f} | fade targets / stops {r['won']} / {r['lost']} | halves {r['halves'][0]:+.3f} / {r['halves'][1]:+.3f} | "
          f"break side $ per MNQ at ADR 637.9 {r['usd']['637.9']:+.2f}, at 910 {r['usd']['910.4']:+.2f} -> {v}")
    print('   by year [n, fade ride]: ' + ' | '.join(f"{y}: {len(g)}, {g.ride.mean():+.3f}" for y, g in Z.groupby(Z.trade_date.dt.year)) + ' | ' + ' | '.join(f"{k}: {a['effect']:+.3f} (n {a['n']})" for k, a in alt.items()), flush=True)
    return v


def check():
    Z, r, p, alt = mopen('calib'); mopen_show(Z, r, p, alt); ok = bool(r['n'] == 356 and abs(r['effect'] + 0.0758) < 5e-4)
    print('CHECK on the screen years (already read): n 356 and -0.076 reproduced:', 'PASS' if ok else 'FAIL')
    if ok:
        json.dump(dict(hash=code_hash()), open(CHK_V, 'w'))
    sys.exit(0 if ok else 1)


def vault(user_go):
    if os.path.exists(RES_V):
        sys.exit('2011-2016 was already opened for this family (' + RES_V + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(CHK_V)) if os.path.exists(CHK_V) else {}).get('hash') != code_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    mk = os.path.join(OUT, 'look_vault.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        a, b = V.WINDOWS['vault']; open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'VAULT {a}..{b} NQ 1-min bars (full-history stitched series)', kind='EXPLORE', tests=1,
                                                                             label='Row 317 Amendment A1: MOPEN_O, the break side of the monthly open overnight, on 2011-02..2016-09-08, one-sided 0.05', script='scripts/edge_plan/good_list_r2.py',
                                                                             prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_vault1', notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Z, r, p, alt = mopen('vault', VAULT_FROM); v = mopen_show(Z, r, p, alt); Z.to_parquet(os.path.join(OUT, 'vault_MOPEN_O.parquet'))
    C = pd.read_parquet(os.path.join(OUT, 'rides_MOPEN_O.parquet')); A = pd.concat([Z, C], ignore_index=True); ra = stat(A); print(f"   2011-2025 pooled: n {ra['n']}, fade ride {ra['effect']:+.4f}, targets / stops {ra['won']} / {ra['lost']}, break side $ at 637.9 {ra['usd']['637.9']:+.2f}")
    json.dump(dict(result=r, p_break=p, verdict=v, user_go=user_go, pooled=ra), open(RES_V, 'w'), indent=1, default=float)


def selftest():
    hi, lo = np.array([105.0] * 4 + [112.0] * 11), np.array([100.0] * 15); assert call(hi, lo, 111.0, 105.0, 100.0) == (1, 'OPEN_DRIVE')            # +7 above a 5-point OR, nothing below
    assert call(np.array([108.0] * 15), np.array([96.0] * 15), 102.0, 105.0, 100.0)[1] == 'OPEN_TEST_DRIVE' and call(hi[:4], lo[:4], 1, 105, 100) == (0, None)
    mn = np.arange(570, 700); h = np.full(130, 104.0); l = np.full(130, 101.0); h[10:] = 107.0; l[10:] = 105.5                                            # from 09:40: above A up (106.25), never back under 105
    assert a_fire(mn, h, l, 105.0, 100.0) == (12, 1); l[11] = 104.0; assert a_fire(mn, h, l, 105.0, 100.0) == (14, 1)                                    # a dip under the OR high restarts the clock
    c = np.full(130, 102.0); c[10:40] = 106.0; c[40:] = 99.0; ev, _ = day_events(mn, np.r_[np.full(5, 105.0), np.full(5, 104.0), np.full(120, 107.0)], np.r_[np.full(5, 100.0), np.full(5, 101.0), np.full(120, 105.5)], c, 500.0)
    assert ev['A_FIRE'][1] == 1 and ev['C_PAIRED'] == (30, 1) and ev['TRT'] == (40, -1), ev
    assert [round(v, 3) for v in bh([0.01, 0.04, 0.03, 0.5])] == [0.04, 0.053, 0.053, 0.5]
    mn2 = np.arange(570, 700); n2 = len(mn2); h2 = np.full(n2, 101.0); l2 = np.full(n2, 100.0); c2 = np.full(n2, 100.4); v2 = np.ones(n2)
    c2[40:] = 110.0; h2[40:] = 110.5; l2[40:] = 109.5; l2[60] = 97.0; c2[60] = 99.9; c2[61] = 109.9; l2[61] = 99.9                                # a break at bar 40; a spike under 99 at bar 60, back at bar 61
    ev = day_events_b(mn2, h2, l2, c2, v2, 100.0, (105.0, 95.0), {'L99': (99.0, 'LOW', 570)}); assert ('BRACKET_BO', 40, 1) in ev and ('STOP_SWEEP', 61, 1) in ev, ev     # bar 60 closes back inside but only 2.9 off its low; bar 61 clears the 3.0 bounce
    assert any(c == 'VWAP_RECLAIM' and s == 1 and i == 49 for c, i, s in ev), ev                                                                    # two 5-minute closes above VWAP after one below
    import good_list as G
    rng = np.random.default_rng(5); px = 100 + np.cumsum(rng.normal(0, 1, 600)); hi3, lo3 = px + 0.7, px - 0.7; pc3 = np.r_[px[0], px[:-1]]; lo4, hi4 = np.fmin(lo3, pc3), np.fmax(hi3, pc3); el3 = np.ones(600, bool)
    for Lv in (98.0, 101.5, 104.0):
        assert touches_any(Lv, lo4, hi4, pc3, px, el3, None, 3.0) == G.touches(Lv, lo4, hi4, pc3, px, el3, None, 3.0), Lv                       # a fixed level: identical to round 1's rule
    assert len(touches_any(np.full(600, px[0]), lo4, hi4, pc3, px, el3, None, 3.0, 0, True)) <= len(G.touches(px[0], lo4, hi4, pc3, px, el3, None, 3.0))
    print('selftest ok: the opening call, the A clock (with its restart), C after 10:00, TRT through the other side, and BH as written')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st in ('check', 'vault'):
        check() if st == 'check' else vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
        sys.exit(0)
    selftest() if st == 'selftest' else screen(CELLS_A, 'screenA') if st == 'screenA' else screen(CELLS_B, 'screenB') if st == 'screenB' else screen(CELLS_C, 'screenC') if st == 'screenC' else shape(sys.argv[2])
