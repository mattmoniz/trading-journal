#!/usr/bin/env python3
"""Register row 346 (docs/BREAK_MORE_TRADES_PREREG_20261206.md): three more trades from the break family, each with row 325's frozen shape.
RE  = the second try: the first re-break of the SAME edge after the range's first break trade was stopped.
OPP = the other side: the first break of the OPPOSITE edge after the range's first break.
MID = the afternoon break: the first break of the 11:30-13:29 range, watched from 13:30.
Breaks, fills and the dollar measure are row 325's own functions (range_traverse.first_cross rules, globex_break_run.trades / net).
Stages: selftest | probe (counts only, no candidate outcome) | run (logs the look first) | audit."""
import collections
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import globex_break_run as GBR  # noqa: E402
import good_list as G  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import range_traverse as RT  # noqa: E402

Q, NAN, TICK, F, ADR_NOW, usd = V.Q, float('nan'), RT.TICK, OYC.F, OYC.ADR_NOW, OYC.usd
FAMILY = CLAIM = 'break_more_trades_20261206'; PREREG = 'docs/BREAK_MORE_TRADES_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/break_more_trades.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'break_more_trades')
WINDOW, HALF, RECENT, ALPHA = V.WINDOWS['calib'], V.HALVES_AT['calib'], '2023-01-01', 0.05
MID0, MID1, CUT, NEAR_MIN = 690, 810, RT.CUT_RTH, 5      # midday range = bars starting 11:30..13:29, watched from 13:30; no first break from 15:00 on
KINDS, ROOTS = ('RE', 'OPP', 'MID'), ('NQ', 'ES', 'RTY')
YEARS = (pd.Timestamp(WINDOW[1]) - pd.Timestamp(WINDOW[0])).days / 365.25


# ---------------------------------------------------------------- events
def scan(pc, h, l, H, L, up):
    """The first bar that breaks out through the wanted edge (up = the high) by a tick while its prior close is inside the range.
    Returns its offset, -1 when that bar also breaks the other edge (not used), or None."""
    ins = (pc >= L) & (pc <= H); a, b = ins & (h >= H + TICK), ins & (l <= L - TICK); want, other = (a, b) if up else (b, a)
    if not want.any():
        return None
    j = int(np.argmax(want)); return -1 if other[j] else j


def later_events(B, Z):
    """RE and OPP events from row 325's first-break trades Z (one a session and range). d as in range_traverse: +1 when the far edge is above."""
    sm = (B.clock.to_numpy() - 1) % 1440; ns, h, l, c = (B[x].to_numpy() for x in ('ns', 'high', 'low', 'close'))
    ib, ie = np.searchsorted(ns, Z.ns.to_numpy()), np.searchsorted(ns, Z.end_ns.to_numpy()); rows, tally = [], collections.Counter()

    def find(a, end, H, L, up, tag):
        if a > end:
            tally[f'{tag}|no bars left'] += 1; return None
        w = np.arange(a, end + 1); j = scan(c[w - 1], h[w], l[w], H, L, up)
        if j is None:
            tally[f'{tag}|no break'] += 1; return None
        if j < 0:
            tally[f'{tag}|two at once'] += 1; return None
        if sm[w[j]] >= CUT or w[j] + 1 > end:
            tally[f'{tag}|after the cutoff'] += 1; return None
        return int(w[j])

    for n, z in enumerate(Z.itertuples(index=False)):
        rng, up = z.cell[:2], z.d == -1; x, end = int(ib[n]) + int(z.held), int(ie[n])          # x = the first trade's exit bar (entry bar ib + 1, held bars)
        for kind, go_up, a in (('RE', up, x + 1), ('OPP', not up, int(ib[n]) + 1)):
            tag = f'{kind}_{rng}'; tally[f'{tag}|first breaks'] += 1
            if kind == 'RE' and z.code != -1:
                tally[f'{tag}|first trade not stopped'] += 1; continue
            j = find(a, end, z.H, z.L, go_up, tag)
            if j is not None:
                rows.append(dict(cell=tag, edge='H' if go_up else 'L', trade_date=pd.Timestamp(z.trade_date), ns=int(ns[j]), end_ns=int(z.end_ns), H=float(z.H), L=float(z.L), W=float(z.W),
                                 adr=float(z.adr), d=-1 if go_up else 1, m=int(sm[j]), contract=z.contract, first_ns=int(z.ns)))
    E = pd.DataFrame(rows).sort_values(['cell', 'ns']).reset_index(drop=True) if rows else pd.DataFrame(columns=['cell'])
    return E, dict(tally)


def range_events(B, name, lo, hi, adr=None):
    """The first break of the cash range built on the bars that start in [lo, hi), watched from hi: range_traverse.events' own rules for any such window
    (called with 570, 630 it must give row 322's IB rows: the probe checks that)."""
    sm, SS = G.sessions(B); ns, h, l, c = (B[x].to_numpy() for x in ('ns', 'high', 'low', 'close'))
    if adr is None:
        a20 = Q.adr20(B); adr = dict(zip(a20.index.to_numpy(), a20.to_numpy(float)))
    rows, tally = [], collections.Counter()
    for s in SS:
        A = adr.get(s['td'], np.nan); r = s['r']
        if not s['ok'] or s['thin'] or len(r) < RT.FULL or not (np.isfinite(A) and A > 0):
            continue
        mr = sm[r]; rb = r[(mr >= lo) & (mr < hi)]; tally['sessions'] += 1
        if len(rb) != hi - lo:
            tally['range bars missing'] += 1; continue
        w = r[mr >= hi]; H, L = float(h[rb].max()), float(l[rb].min())
        if H - L < RT.MIN_W:
            tally['too narrow'] += 1; continue
        fc = RT.first_cross(np.r_[c[w[0] - 1], c[w[:-1]]], h[w], l[w], H, L)
        if fc is None:
            tally['no cross'] += 1; continue
        j, kind = fc
        if kind is None:
            tally['two at once'] += 1; continue
        if not sm[w[j]] < CUT or j + 1 >= len(w):
            tally['first cross after the cutoff'] += 1; continue
        rows.append(dict(cell=f'{name}_{kind[0]}', edge=kind[1], trade_date=pd.Timestamp(s['td']), ns=int(ns[w[j]]), end_ns=int(ns[w[-1]]), H=H, L=L, W=H - L, adr=float(A),
                         d=1 if kind[1] == 'L' else -1, m=int(sm[w[j]]), contract=s['k']))
    return (pd.DataFrame(rows) if rows else pd.DataFrame(columns=['cell'])), dict(tally)


def all_events(B, Z, adr=None):
    L, t1 = later_events(B, Z); M, t2 = range_events(B, 'MID', MID0, MID1, adr)
    t2['first cross is a re-entry (off-grid close), not used'] = int((M.cell != 'MID_BO').sum()); M = M[M.cell == 'MID_BO'].reset_index(drop=True)
    ev = {'RE': L[L.cell.str.startswith('RE_')].reset_index(drop=True), 'OPP': L[L.cell.str.startswith('OPP_')].reset_index(drop=True), 'MID': M}
    return ev, {**t1, **{f'MID|{k}': v for k, v in t2.items()}}


# ---------------------------------------------------------------- statistics
def stat(Z, T):
    x = GBR.net(Z); d = pd.to_datetime(Z.trade_date).reset_index(drop=True); r = OYC.one(x, d.to_numpy(), HALF); rec = (d >= pd.Timestamp(RECENT)).to_numpy()
    cd, u, lg, m = Z.code.to_numpy(), 2 * ADR_NOW * x, Z.side.to_numpy() > 0, Z.m.to_numpy()
    r.update(early=[int((~rec).sum()), usd(x[~rec])], recent=[int(rec.sum()), usd(x[rec])], recent_p=float(V.p_one(x[rec], d[rec].to_numpy())[0]) if rec.sum() > 30 else NAN,
             exits={k: [float((cd == v).mean()), float(u[cd == v].mean()) if (cd == v).any() else NAN] for k, v in (('target', 1), ('stop', -1), ('time', 0))},
             long=[int(lg.sum()), usd(x[lg])], short=[int((~lg).sum()), usd(x[~lg])], twin=usd(GBR.net(T)), worse_fill=usd(GBR.net(Z, Q.COST + GBR.WORSE)),
             risk_usd=float(2 * ADR_NOW * (Z.risk / Z.adr).median()), worst=float(u.min()), a_year=[float(len(x) / YEARS), float(u.sum() / YEARS)], days=int(d.nunique()),
             clock={'before 11:00': float((m < 660).mean()), '11:00-12:59': float(((m >= 660) & (m < 780)).mean()), '13:00-14:59': float((m >= 780).mean())})
    r['coin'] = (r['usd'] + r['twin']) / 2
    return r


def overlap(Z, base):
    """How the candidate's day totals sit beside the base book's (dollars on one MNQ), and for RE how many enter within NEAR_MIN minutes of the other range's first break."""
    a = pd.Series(2 * ADR_NOW * GBR.net(Z), index=pd.to_datetime(Z.trade_date).to_numpy()).groupby(level=0).sum(); b = pd.Series(2 * ADR_NOW * GBR.net(base), index=pd.to_datetime(base.trade_date).to_numpy()).groupby(level=0).sum()
    J = pd.concat([a.rename('a'), b.rename('b')], axis=1).fillna(0.0); out = dict(corr_day_totals=float(J.a.corr(J.b)), share_of_days_base_up=float((J.b[J.a != 0] > 0).mean()), usd_when_base_up=float(J.a[J.b > 0].sum() / YEARS), usd_when_base_not_up=float(J.a[J.b <= 0].sum() / YEARS))
    if 'first_ns' in Z.columns and Z.cell.str.startswith('RE_').all():
        other = {(pd.Timestamp(t), c[:2]): n for t, c, n in zip(base.trade_date, base.cell, base.ns)}; near = 0
        for t, c, n in zip(Z.trade_date, Z.cell, Z.ns):
            o = other.get((pd.Timestamp(t), 'IB' if c.endswith('ON') else 'ON')); near += int(o is not None and abs(int(n) - int(o)) <= NEAR_MIN * 60 * 10**9)
        out['re_within_5min_of_other_range_break'] = float(near / max(len(Z), 1))
    return out


def verdict(r, holm_p, es_usd):
    core = r['usd'] > 0 and r['halves'][0] > 0 and r['halves'][1] > 0
    if core and holm_p < ALPHA and r['recent'][1] > 0 and es_usd > 0:
        return 'PASS'
    return 'LEAN' if core and r['p_one'] < ALPHA else 'NOT SHOWN'


# ---------------------------------------------------------------- stages
def look_once(tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES + RTY stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=PREREG,
                                                 claimSlug=CLAIM, ref=f'{FAMILY}_run', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def probe():
    """Counts only: no candidate trade is walked. Parity of the range builder with row 322's IB rows."""
    os.makedirs(OUT, exist_ok=True); out = {}
    for root in ROOTS:
        B = V.frame(root, 'calib'); E, Z, _, _, _ = OYC.book(B); ev, tally = all_events(B, Z)
        if root == 'NQ':
            I, _ = range_events(B, 'IB', 570, 630); R = E[E.cell == 'IB_BO'].reset_index(drop=True); I = I[I.cell == 'IB_BO'].sort_values('ns').reset_index(drop=True)
            same = len(I) == len(R) and all((I[k].to_numpy() == R[k].to_numpy()).all() for k in ('ns', 'end_ns', 'H', 'L', 'd', 'm'))
            print(f'parity: the range builder at 09:30-10:29 gives {len(I)} rows, row 322 has {len(R)}; identical = {same}', flush=True); assert same
        out[root] = dict(base=int(len(Z)), base_stopped=int((Z.code == -1).sum()), tally=tally)
        for k, e in ev.items():
            d = pd.to_datetime(e.trade_date); m = e.m.to_numpy(); rec = (d >= pd.Timestamp(RECENT)).to_numpy()
            out[root][k] = dict(n=int(len(e)), early=int((~rec).sum()), recent=int(rec.sum()), days=int(d.nunique()), by_cell={c: int(v) for c, v in e.cell.value_counts().items()}, up=int((e.d == -1).sum()),
                                clock=[float((m < 660).mean()), float(((m >= 660) & (m < 780)).mean()), float((m >= 780).mean())], median_width_adr=float((e.W / e.adr).median()))
            print(f"{root} {k}: {len(e)} events on {d.nunique()} days (to 2022 {int((~rec).sum())}, 2023-25 {int(rec.sum())}); {out[root][k]['by_cell']}; up breaks {int((e.d == -1).sum())}; "
                  f"clock <11 / 11-13 / 13-15 = {[round(v, 2) for v in out[root][k]['clock']]}; median range width {out[root][k]['median_width_adr']:.3f} ADR", flush=True)
        print(f"{root} base trades {len(Z)}, stopped {int((Z.code == -1).sum())}", flush=True); del B
    json.dump(out, open(os.path.join(OUT, 'probe.json'), 'w'), indent=1)


def run():
    lk = look_once(3, 'Three more trades from the break family (second try, other side, afternoon break of the midday range): mean a trade above zero on NQ, Holm over 3',
                   "user 2026-12-06: 'Yes on 1 and please hunt for another trade'. Row 325's frozen shape; NQ counted, ES a gate, RTY reported; no bar after 2025-05-16, none before 2016-09-09.")
    res = {'look': lk, 'window': list(WINDOW), 'half': HALF}
    for root in ROOTS:
        B = V.frame(root, 'calib'); _, Z, _, _, _ = OYC.book(B); ev, tally = all_events(B, Z); res[root] = {'tally': tally, 'BASE': stat(Z, GBR.trades(B, Z, F, False))}
        for k, e in ev.items():
            W, T = GBR.trades(B, e, F, True), GBR.trades(B, e, F, False); e.to_parquet(os.path.join(OUT, f'events_{root}_{k}.parquet')); W.to_parquet(os.path.join(OUT, f'trades_{root}_{k}_with.parquet')); T.to_parquet(os.path.join(OUT, f'trades_{root}_{k}_twin.parquet'))
            res[root][k] = stat(W, T); res[root][k]['overlap'] = overlap(W, Z)
            if k != 'MID':
                res[root][k]['by_range'] = {c: stat(W[W.cell == c].reset_index(drop=True), T[T.cell == c].reset_index(drop=True)) for c in sorted(W.cell.unique())}
        allz = pd.concat([GBR.trades(B, e, F, True) for e in ev.values()], ignore_index=True); res[root]['ALL_THREE'] = stat(allz, pd.concat([GBR.trades(B, e, F, False) for e in ev.values()], ignore_index=True))
        res[root]['ALL_THREE']['overlap'] = overlap(allz, Z); Z.to_parquet(os.path.join(OUT, f'trades_{root}_BASE_with.parquet')); del B
    hp = GBR.holm([res['NQ'][k]['p_one'] for k in KINDS])
    for k, p in zip(KINDS, hp):
        res['NQ'][k]['holm_p'] = p; res['NQ'][k]['verdict'] = verdict(res['NQ'][k], p, res['ES'][k]['usd'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); show(res)


def show(res):
    for root in ROOTS:
        for k in ('BASE',) + KINDS + ('ALL_THREE',):
            r = res[root][k]; ex = r['exits']
            print(f"{root} {k}: n {r['n']} usd {r['usd']:+.2f} ci90 [{r['ci90'][0]:+.1f}, {r['ci90'][1]:+.1f}] p {r['p_one']:.4f}" + (f" holm {r['holm_p']:.4f} {r['verdict']}" if 'verdict' in r else '')
                  + f" | halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f} | to 2022 {r['early'][1]:+.1f} ({r['early'][0]}) 2023-25 {r['recent'][1]:+.1f} ({r['recent'][0]}, p {r['recent_p']:.3f})"
                  + f" | twin {r['twin']:+.1f} coin {r['coin']:+.1f} worse fill {r['worse_fill']:+.1f} | tgt {ex['target'][0]:.0%} {ex['target'][1]:+.0f} stop {ex['stop'][0]:.0%} {ex['stop'][1]:+.0f} time {ex['time'][0]:.0%} {ex['time'][1]:+.0f}"
                  + f" | long {r['long'][1]:+.1f} ({r['long'][0]}) short {r['short'][1]:+.1f} ({r['short'][0]}) | w/o best20 {r['without_best20']:+.1f} top5 {r['top5_share']:.0%} yrs+ {r['years_pos']}/{r['years']}"
                  + f" | worst {r['worst']:+.0f} risk {r['risk_usd']:.0f} | a year {r['a_year'][0]:.0f} trades {r['a_year'][1]:+.0f} usd", flush=True)
            if 'overlap' in r:
                print('   overlap with the base book:', {a: round(b, 3) for a, b in r['overlap'].items()}, flush=True)
            if 'by_range' in r:
                for c, q in r['by_range'].items():
                    print(f"   {c}: n {q['n']} usd {q['usd']:+.2f} p {q['p_one']:.3f} halves {q['halves'][0]:+.1f} / {q['halves'][1]:+.1f} 2023-25 {q['recent'][1]:+.1f}", flush=True)
            if root == 'NQ' and k in KINDS:
                print('   by year:', {y: v for y, v in r['by_year'].items()}, flush=True)


def audit(n=300, n_days=200):
    """1. Sampled trades equal a bar-by-bar recount (globex_break_run.plain_trade). 2. On sampled base days the events equal a plain loop written from the prereg text."""
    B = V.frame('NQ', 'calib'); ns, o, h, l, c, td = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'trade_date')); sm = (B.clock.to_numpy() - 1) % 1440; bad = 0
    for k in KINDS:
        for name, wb in (('with', True), ('twin', False)):
            Z = pd.read_parquet(os.path.join(OUT, f'trades_NQ_{k}_{name}.parquet')); pick = Z.sample(min(n, len(Z)), random_state=346_009); good = 0
            for row in pick.itertuples():
                a, b = int(np.searchsorted(ns, row.ns)) + 1, int(np.searchsorted(ns, row.end_ns)) + 1; r = GBR.plain_trade(o, h, l, c, a, b, int(row.d), float(row.H if row.d == 1 else row.L), F, wb)
                good += int(r is not None and r[0] == row.code and abs(r[1] - row.gross) < 1e-9)
            bad += len(pick) - good; print(f'{k} {name}: {good} of {len(pick)} trades equal the bar-by-bar recount', flush=True)
    base = pd.read_parquet(os.path.join(OUT, 'trades_NQ_BASE_with.parquet')); saved = pd.concat([pd.read_parquet(os.path.join(OUT, f'events_NQ_{k}.parquet')) for k in KINDS], ignore_index=True)
    days = np.array(sorted(pd.to_datetime(base.trade_date).unique())); pick = np.random.default_rng(346_010).choice(days, min(n_days, len(days)), replace=False); same = 0; found = collections.Counter()
    for day in pick:
        a, b = int(np.searchsorted(td, np.datetime64(day), 'left')), int(np.searchsorted(td, np.datetime64(day), 'right')); cash = [i for i in range(a, b) if 570 <= sm[i] < 960]; got = set()
        mid = [i for i in cash if MID0 <= sm[i] < MID1]
        if len(cash) >= RT.FULL and len(mid) == MID1 - MID0:
            H, L = max(h[i] for i in mid), min(l[i] for i in mid); watch = [i for i in cash if sm[i] >= MID1]
            if H - L >= RT.MIN_W:
                for q, i in enumerate(watch):
                    pc = c[i - 1]; ins = L <= pc <= H; kinds = [ins and h[i] >= H + TICK, ins and l[i] <= L - TICK, pc > H and l[i] <= H - TICK, pc < L and h[i] >= L + TICK]
                    if any(kinds):
                        if sum(kinds) == 1 and (kinds[0] or kinds[1]) and sm[i] < CUT and q + 1 < len(watch):
                            got.add(('MID_BO', int(ns[i])))
                        break
        for z in base[pd.to_datetime(base.trade_date) == pd.Timestamp(day)].itertuples():
            i_b, end = int(np.searchsorted(ns, z.ns)), int(np.searchsorted(ns, z.end_ns)); a0 = i_b + 1; e = o[a0]; D = z.d * ((z.H if z.d == 1 else z.L) - e); side = -z.d
            tg, stp = GBR.grid(e + side * D, side == 1), GBR.grid(e - side * F * D, side != 1); code, x = 0, end
            for j in range(a0, end + 1):
                if (l[j] <= stp) if side == 1 else (h[j] >= stp):
                    code, x = -1, j; break
                if (h[j] >= tg) if side == 1 else (l[j] <= tg):
                    code, x = 1, j; break
            assert code == z.code, 'the base trade does not replay'
            up = z.d == -1
            for kind, go_up, start in (('RE', up, x + 1), ('OPP', not up, i_b + 1)):
                if kind == 'RE' and code != -1:
                    continue
                for j in range(start, end + 1):
                    ins = z.L <= c[j - 1] <= z.H; hi_, lo_ = ins and h[j] >= z.H + TICK, ins and l[j] <= z.L - TICK; want, other = (hi_, lo_) if go_up else (lo_, hi_)
                    if want:
                        if not other and sm[j] < CUT and j + 1 <= end:
                            got.add((f'{kind}_{z.cell[:2]}', int(ns[j])))
                        break
        have = {(r.cell, int(r.ns)) for r in saved[pd.to_datetime(saved.trade_date) == pd.Timestamp(day)].itertuples()}; same += int(got == have)
        for cname, _ in got:
            found[cname[:3].rstrip('_')] += 1
    bad += len(pick) - same; print(f'events: {same} of {len(pick)} sampled days equal the plain rebuild ({dict(found)} events on them)', flush=True); sys.exit(1 if bad else 0)


def walk(n_sess=300, seed=7, sub=6):
    """A driftless tick walk as 1-minute bars 18:00-15:59 (1,320 a session), one contract: no trade of this shape should earn anything on it before costs."""
    rng = np.random.default_rng(seed); mins = np.r_[np.arange(1080, 1440), np.arange(0, 960)]; nb = len(mins) * n_sess
    p = 20000.0 + TICK * np.cumsum(rng.choice((-1.0, 1.0), size=nb * sub)).reshape(nb, sub); cl = p[:, -1]; op = np.r_[20000.0, cl[:-1]]
    hi, lo = np.maximum(op, p.max(1)), np.minimum(op, p.min(1)); si = np.repeat(np.arange(n_sess), len(mins)); k = np.tile(np.arange(len(mins)), n_sess); m = np.tile(mins, n_sess)
    return pd.DataFrame(dict(ns=(si * 2000 + k) * V.NS, trade_date=pd.Timestamp('2020-01-02') + pd.to_timedelta(si, unit='D'), clock=np.where(m < 1439, m + 1, 1440), contract='X', open=op, high=hi, low=lo, close=cl,
                             volume=1.0, thin=False))


def book_synth(B):
    adr = {t: 100.0 for t in np.unique(B.trade_date.to_numpy())}; E, _ = RT.events(B, P={}, adr=adr); X = E[E.cell.isin(OYC.CELLS)].reset_index(drop=True); Z = GBR.trades(B, X, F, True)
    ev, tally = all_events(B, Z, adr); return Z, ev, tally


def selftest():
    ok = []; a = np.array; pc, flat = a([100.0, 100, 100, 100]), a([100.0, 100, 100, 100])
    ok.append(('scan: up break', scan(pc, a([100.0, 104, 105.25, 100]), flat, 105, 95, True) == 2))
    ok.append(('scan: down break', scan(pc, flat, a([100.0, 94.75, 90, 100]), 105, 95, False) == 1))
    ok.append(('scan: touching an edge exactly is not a break', scan(pc, a([100.0, 105, 105, 105]), a([95.0, 95, 95, 95]), 105, 95, True) is None and scan(pc, a([100.0, 105, 105, 105]), a([95.0, 95, 95, 95]), 105, 95, False) is None))
    ok.append(('scan: a prior close outside the range does not count', scan(a([106.0, 106, 100]), a([107.0, 107, 100]), a([106.0, 106, 100]), 105, 95, True) is None))
    ok.append(('scan: one bar through both edges is not used', scan(pc, a([100.0, 106, 100, 100]), a([100.0, 94, 100, 100]), 105, 95, True) == -1))
    ok.append(('scan: the other edge alone is ignored', scan(pc, a([100.0, 100, 106, 100]), a([100.0, 94, 100, 100]), 105, 95, True) == 2))
    over = {}
    for s_ in range(3):
        over[(s_, 1200)] = (100, 110, 100, 100); over[(s_, 1300)] = (100, 100, 95, 100); over[(s_, 640)] = (100, 110.5, 100, 100)
    over.update({(0, 650): (100, 100, 98, 100), (0, 905): (100, 111, 100, 100),
                 (1, 650): (100, 100, 98, 100), (1, 700): (100, 111, 100, 100), (1, 710): (100, 106, 100, 100), (1, 760): (100, 100, 94, 100), (1, 770): (100, 100, 89, 100), (1, 820): (100, 111.5, 100, 100),
                 (1, 830): (100, 100, 97, 100), (2, 700): (100, 111, 100, 100)})
    B = RT.synth(over); Z, ev, tally = book_synth(B); tr = {k: GBR.trades(B, e, F, True) for k, e in ev.items() if len(e)}
    ok.append(('three first breaks of the overnight range: two stopped, the third reaches its target', len(Z) == 3 and list(Z.code) == [-1.0, -1.0, 1.0] and (Z.cell == 'ON_BO').all()))
    ok.append(('second try: one, at 11:40 of the middle session, target +5', len(ev['RE']) == 1 and ev['RE'].m[0] == 700 and ev['RE'].cell[0] == 'RE_ON' and tr['RE'].code[0] == 1 and abs(tr['RE'].gross[0] - 5.0) < 1e-9))
    ok.append(('no second try when the first trade was not stopped', tally.get('RE_ON|first trade not stopped') == 1))
    ok.append(('no second try from 15:00 on', tally.get('RE_ON|after the cutoff') == 1))
    ok.append(('other side: one, at 12:40, short, target +10', len(ev['OPP']) == 1 and ev['OPP'].m[0] == 760 and ev['OPP'].d[0] == 1 and tr['OPP'].side[0] == -1 and tr['OPP'].code[0] == 1 and abs(tr['OPP'].gross[0] - 10.0) < 1e-9))
    ok.append(('afternoon break: one, at 13:40, range 89-111, stopped -2.75', len(ev['MID']) == 1 and ev['MID'].m[0] == 820 and ev['MID'].H[0] == 111 and ev['MID'].L[0] == 89 and tr['MID'].code[0] == -1 and abs(tr['MID'].gross[0] + 2.75) < 1e-9))
    W = walk(); Zw, evw, _ = book_synth(W)
    for k in KINDS:
        g = GBR.trades(W, evw[k], F, True).gross.to_numpy(float); t = g.mean() / (g.std() / np.sqrt(len(g)))
        ok.append((f'driftless walk, {k}: {len(g)} trades, mean {g.mean():+.3f} pt, t {t:+.2f} (no edge by construction)', len(g) >= 30 and abs(t) < 3.0))
    gb = Zw.gross.to_numpy(float); ok.append((f'driftless walk, base: {len(gb)} trades, t {gb.mean() / (gb.std() / np.sqrt(len(gb))):+.2f}', abs(gb.mean() / (gb.std() / np.sqrt(len(gb)))) < 3.0))
    for name, good in ok:
        print('ok  ' if good else 'FAIL', name)
    print(f'{sum(g for _, g in ok)} of {len(ok)} checks pass'); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit('stage: selftest | probe | run | audit'))()
