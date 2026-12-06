"""The old 1.5x target extender on the two proven trades (register row 348; FROZEN prereg docs/TARGET_EXTENDER_PREREG_20261206.md; family
target_extender_20261206). User 2026-12-06: 'apply the old t1.5 target extender if the trade picks up momentum'.
For every strong-open and break-and-run trade of the saved NQ books (2016-11-18..2025-05-16) that reached its target: if it got there FAST (pace at or above
the median of its own previous 60 target touches), do not bank it; target -> 1.5 x the first target's distance, the ORIGINAL stop stays, the trade's own
time exit stays. Measured: the extension leg = final exit minus the price banked at the first target, with the trade, as a share of ADR20.
Bars: opening_half_hour_vault.frame('NQ', 'calib') (refuses the held-back year). No 2010-2016 file is opened.
Stages:  selftest  made-up bars only.   probe  counts only (no leg is walked).   run  logs the look FIRST, then the two counted tests.   audit  plain recounts.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/target_extender.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import roster_priority as RP  # noqa: E402            the saved books, the window, bars()
import opening_half_hour_vault as V  # noqa: E402     HALVES_AT, p_one
import older_years_checks as OYC  # noqa: E402        one(): dollars, band, house p, halves, years
import globex_break_run as GBR  # noqa: E402          grid(): the break trade's tick grid
import opening_half_hour_sealed as S  # noqa: E402    log_look

FAMILY = CLAIM = 'target_extender_20261206'; PREREG = 'docs/TARGET_EXTENDER_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/target_extender.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'target_extender')
MULT, ROLL, MIN_PRIOR, ALPHA = 1.5, 60, 20, 0.05
LO, HI, LATE, HALF, ADR_NOW, NS = RP.LO, RP.HI, RP.LATE, V.HALVES_AT['calib'], RP.ADR_NOW, RP.NS
COLS = ('ns', 'open', 'high', 'low', 'close', 'contract', 'askv', 'bidv')


def extend(o, h, l, c, x, e, side, t_ext, stop, px0, floor=None):
    """From bar x (the bar that touched the first target, banked price px0) to the last bar e. Returns (exit price, code): +1 the extended target, -1 the stop,
    0 the time exit at the close of e. t_ext None = no extended target. floor = a stop price that replaces the original stop from the bar AFTER x.
    Fills: the barrier, or the bar's open when it opened beyond it; stop and extended target inside one bar = the stop."""
    up = side == 1
    if t_ext is not None and ((h[x] >= t_ext) if up else (l[x] <= t_ext)):
        return (max(t_ext, px0) if up else min(t_ext, px0)), 1
    st = stop if floor is None else floor
    for j in range(x + 1, e + 1):
        if (l[j] <= st) if up else (h[j] >= st):
            return (min(st, o[j]) if up else max(st, o[j])), -1
        if t_ext is not None and ((h[j] >= t_ext) if up else (l[j] <= t_ext)):
            return (max(t_ext, o[j]) if up else min(t_ext, o[j])), 1
    return c[e], 0


def leg_row(typ, day, side, adr, entry, banked, stop, t_ext, dist, a, x, end, A):
    o, h, l, c, av, bv = A; side = int(side)
    pa, ca = extend(o, h, l, c, x, end, side, t_ext, stop, banked); pf, cf = extend(o, h, l, c, x, end, side, t_ext, stop, banked, floor=entry); pr, cr = extend(o, h, l, c, x, end, side, None, stop, banked)
    mins = x - a + 1; tot = float(av[x] + bv[x])
    return dict(type=typ, day=day, side=side, adr=adr, dist=dist, mins=int(mins), pace=(dist / adr) / mins, imb=side * float(av[x] - bv[x]) / tot if tot > 0 else 0.0,
                leg=side * (pa - banked) / adr, code=int(ca), leg_floor=side * (pf - banked) / adr, code_floor=int(cf), leg_run=side * (pr - banked) / adr, code_run=int(cr), x=int(x), end=int(end), a=int(a), entry=float(entry), banked=float(banked), stop=float(stop), t_ext=float(t_ext))


def last_same_contract(k, a, b):
    """The last bar index in [a, b) on the entry bar's contract."""
    d = k[a:b] != k[a]; return (a + int(np.argmax(d)) - 1) if d.any() else b - 1


def so_touches(B, walk=True):
    E = pd.read_parquet(RP.SO_BOOK); E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= LO) & (E.day <= HI)].reset_index(drop=True)
    ns, o, h, l, c, k, av, bv = (B[x].to_numpy() for x in COLS); i0 = np.searchsorted(ns, E.start_ns.to_numpy()); assert (ns[i0] == E.start_ns.to_numpy()).all()
    i1 = np.searchsorted(ns, E.start_ns.to_numpy() + RP.SO_HORIZON * NS); rows = []; same = 0
    for n in range(len(E)):
        a, s, e0, adr = int(i0[n]), int(E.s[n]), float(E.entry[n]), float(E.adr[n]); d = RP.SO_K * adr; end = last_same_contract(k, a, int(i1[n])); x = None; ride = 0.0
        for i in range(a, end + 1):
            hu, hd = h[i] >= e0 + d, l[i] <= e0 - d
            if hu or hd:
                ride = 0.0 if (hu and hd) else (1.0 if hu else -1.0) * s; x = i; break
        same += int(ride == float(E.ride[n]))
        if ride == 1.0:
            rows.append(leg_row('SO', E.day[n], s, adr, e0, e0 + s * d, e0 - s * d, e0 + s * MULT * d, d, a, x, end, (o, h, l, c, av, bv)) if walk else dict(type='SO', day=E.day[n]))
    return pd.DataFrame(rows), dict(trades=int(len(E)), touches=int(len(rows)), parity=same / len(E))


def br_touches(B, walk=True):
    Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)].reset_index(drop=True)
    ns, o, h, l, c, k, av, bv = (B[x].to_numpy() for x in COLS); a_ = np.searchsorted(ns, Z.ns.to_numpy()) + 1; e_ = np.searchsorted(ns, Z.end_ns.to_numpy()); rows = []; ok = 0
    for n in np.flatnonzero(Z.code.to_numpy() == 1):
        a, side, entry, D, risk, adr = int(a_[n]), int(Z.side[n]), float(Z.entry[n]), float(Z.dist[n]), float(Z.risk[n]), float(Z.adr[n]); x = a + int(Z.held[n]) - 1
        end = min(int(e_[n]), last_same_contract(k, a, int(e_[n]) + 1)); tg = GBR.grid(entry + side * D, side == 1); banked = entry + side * float(Z.gross[n])
        ok += int((h[x] >= tg) if side == 1 else (l[x] <= tg))
        rows.append(leg_row('BR', Z.day[n], side, adr, entry, banked, entry - side * risk, GBR.grid(entry + side * MULT * D, side == 1), D, a, x, end, (o, h, l, c, av, bv)) if walk else dict(type='BR', day=Z.day[n]))
    return pd.DataFrame(rows), dict(trades=int(len(Z)), touches=int(len(rows)), parity=ok / max(len(rows), 1))


def flags(T):
    """FAST / with-pressure against the median of the trade's own PREVIOUS touches (causal)."""
    T = T.sort_values(['day', 'x']).reset_index(drop=True)
    for col, name in (('pace', 'fast'), ('imb', 'press')):
        med = T[col].shift(1).rolling(ROLL, min_periods=MIN_PRIOR).median(); T[name] = np.where(med.isna(), np.nan, (T[col] >= med).astype(float))
    return T


def stat(x, days):
    x = np.asarray(x, float)
    if len(x) < 10:
        return dict(n=int(len(x)))
    r = OYC.one(x, days, HALF); d = pd.to_datetime(pd.Series(np.asarray(days))); late = (d >= pd.Timestamp(LATE)).to_numpy()
    r['late'] = [int(late.sum()), float(2 * ADR_NOW * x[late].mean()) if late.any() else float('nan')]; r['worst'] = float(2 * ADR_NOW * x.min()); return r


def holm(ps):
    order = np.argsort(ps); out = [0.0] * len(ps); run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i])); out[i] = run
    return out


def verdict(r, hp):
    good = r['usd'] > 0 and min(r['halves']) > 0
    return 'PASS' if (hp < ALPHA and good and r['late'][1] > 0) else ('LEAN' if (r['p_one'] < ALPHA and good) else 'NOT SHOWN')


def look_once(tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ stitched 1-min bars + the saved strong-open and break-book trades', kind='EXPLORE', tests=tests, label=label,
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def probe():
    """Counts only: how many trades reached the target. No extension leg is walked."""
    B = RP.bars()
    for typ, fn in (('SO', so_touches), ('BR', br_touches)):
        T, info = fn(B, walk=False); d = pd.to_datetime(T.day); print(typ, info, 'to 2022', int((d < LATE).sum()), '2023-25', int((d >= LATE).sum()), flush=True)


def book(T, info):
    days = T.day.to_numpy(); x = T.leg.to_numpy(float); f, s = (T.fast == 1).to_numpy(), (T.fast == 0).to_numpy(); p, q = (T.press == 1).to_numpy(), (T.press == 0).to_numpy()
    sub = lambda col, m: stat(T[col].to_numpy(float)[m], days[m])  # noqa: E731
    ends = lambda col, m: {str(v): float((T[col].to_numpy()[m] == v).mean()) for v in (1, -1, 0)}  # noqa: E731
    return dict(info=info, touches=int(len(T)), unclassified=int(T.fast.isna().sum()), fast=sub('leg', f), slow=sub('leg', s), all=sub('leg', np.ones(len(T), bool)), fast_floor=sub('leg_floor', f), fast_run=sub('leg_run', f),
                all_run=sub('leg_run', np.ones(len(T), bool)), press_yes=sub('leg', p), press_no=sub('leg', q), fast_press=sub('leg', f & p), ends_fast=ends('code', f), ends_slow=ends('code', s), ends_fast_floor=ends('code_floor', f),
                added_per_trade=float(2 * ADR_NOW * x[f].sum() / info['trades']), added_per_trade_all=float(2 * ADR_NOW * x.sum() / info['trades']), mins_fast=float(np.median(T.mins[f])), mins_slow=float(np.median(T.mins[s])))


def run():
    look_once(2, 'Row 348: the old 1.5x target extender on FAST target touches of the strong open and of break and run (2 counted tests, Holm)', dict(stage='run', mult=MULT, roll=ROLL, min_prior=MIN_PRIOR))
    B = RP.bars(); res = {}
    for typ, fn in (('SO', so_touches), ('BR', br_touches)):
        T, info = fn(B); T = flags(T); T.to_parquet(os.path.join(OUT, f'touches_{typ}.parquet')); res[typ] = book(T, info)
    hp = holm([res[t]['fast']['p_one'] for t in ('SO', 'BR')])
    for t, p in zip(('SO', 'BR'), hp):
        res[t]['holm_p'] = float(p); res[t]['verdict'] = verdict(res[t]['fast'], p)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float); show(res)


def show(res):
    f1 = lambda r: (f"n {r['n']}, ${r['usd']:+.1f} [{r['ci90'][0]:+.0f}, {r['ci90'][1]:+.0f}], p {r['p_one']:.3f}, halves {r['halves'][0]:+.0f} / {r['halves'][1]:+.0f}, 2023-25 {r['late'][1]:+.0f} ({r['late'][0]}), "  # noqa: E731
                    f"years {r['years_pos']}/{r['years']}, no best 20 {r['without_best20']:+.0f}, worst {r['worst']:+.0f}, findable {r['found_80pct_usd']:.0f}") if r.get('n', 0) >= 10 else f"n {r.get('n', 0)}"
    for t in ('SO', 'BR'):
        r = res[t]; print(f"== {t}: {r['verdict']} (Holm p {r['holm_p']:.3f}) | trades {r['info']['trades']}, touches {r['touches']} (unclassified {r['unclassified']}), parity {r['info']['parity']:.4f}, minutes to target fast {r['mins_fast']:.0f} / slow {r['mins_slow']:.0f}")
        for name in ('fast', 'slow', 'all', 'fast_floor', 'fast_run', 'all_run', 'press_yes', 'press_no', 'fast_press'):
            print(f'  {name:11s} {f1(r[name])}')
        print(f"  ends fast (ext target / stop / time): {100 * r['ends_fast']['1']:.0f}% / {100 * r['ends_fast']['-1']:.0f}% / {100 * r['ends_fast']['0']:.0f}%; slow {100 * r['ends_slow']['1']:.0f}% / {100 * r['ends_slow']['-1']:.0f}% / {100 * r['ends_slow']['0']:.0f}%; "
              f"floor form fast {100 * r['ends_fast_floor']['1']:.0f}% / {100 * r['ends_fast_floor']['-1']:.0f}% / {100 * r['ends_fast_floor']['0']:.0f}% | adds per trade over ALL trades: fast only ${r['added_per_trade']:+.2f}, every touch ${r['added_per_trade_all']:+.2f}", flush=True)


def plain_exit(rows, side, banked, t_ext, stop):
    """Written from the prereg's words, not from extend(): rows = [(open, high, low, close), ...] from the touching bar to the last bar."""
    for n, (op, hi, lo, cl) in enumerate(rows):
        if n == 0:
            if (side == 1 and hi >= t_ext) or (side == -1 and lo <= t_ext):
                return t_ext if side * (t_ext - banked) >= 0 else banked
            continue
        if side == 1:
            if lo <= stop:
                return op if op < stop else stop
            if hi >= t_ext:
                return op if op > t_ext else t_ext
        else:
            if hi >= stop:
                return op if op > stop else stop
            if lo <= t_ext:
                return op if op < t_ext else t_ext
    return rows[-1][3]


def audit():
    B = RP.bars(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); good = True
    for typ in ('SO', 'BR'):
        T = pd.read_parquet(os.path.join(OUT, f'touches_{typ}.parquet')); bad = lev = flg = 0
        for r in T.itertuples():
            rows = [(o[j], h[j], l[j], c[j]) for j in range(r.x, r.end + 1)]; px = plain_exit(rows, r.side, r.banked, r.t_ext, r.stop)
            bad += int(abs(r.side * (px - r.banked) / r.adr - r.leg) > 1e-12)
            want = r.entry + r.side * MULT * (RP.SO_K * r.adr if typ == 'SO' else r.dist)
            lev += int(abs(r.t_ext - want) > (1e-9 if typ == 'SO' else GBR.TICK) or r.side * (r.t_ext - r.banked) <= 0 or r.side * (r.banked - r.stop) <= 0)
        pace = T.pace.to_numpy(float)
        for i in range(len(T)):
            prev = pace[max(0, i - ROLL):i]; want = float('nan') if len(prev) < MIN_PRIOR else float(pace[i] >= np.median(prev))
            flg += int(not ((np.isnan(want) and np.isnan(T.fast[i])) or want == T.fast[i]))
        print(f'{typ}: {len(T) - bad} of {len(T)} extension legs equal a plain recount; levels wrong on {lev}; FAST flag differs from a plain loop on {flg}'); good &= bad == 0 and lev == 0 and flg == 0
    return good


def walk_test(n_ev=4000, seed=5, A=40, per=20, after=60):
    """A driftless tick walk: trades that reached +A before -A, then the extender. The mean extension leg must be zero."""
    rng = np.random.default_rng(seed); legs = []
    for _ in range(n_ev):
        p = np.cumsum(rng.choice([-1, 1], per * 400)); up, dn = p >= A, p <= -A
        if not up.any() or (dn.any() and np.argmax(dn) < np.argmax(up)):
            continue
        P = p.reshape(-1, per); c = P[:, -1].astype(float); o = np.concatenate([[0.0], c[:-1]]); h = np.maximum(o, P.max(axis=1)); l = np.minimum(o, P.min(axis=1)); x = int(np.argmax(up)) // per
        if x + after >= len(c):
            continue
        px, _ = extend(o, h, l, c, x, x + after, 1, MULT * A, -A, float(A)); legs.append(px - A)
    legs = np.asarray(legs); return float(legs.mean()), float(legs.std() / np.sqrt(len(legs))), int(len(legs))


def selftest():
    ok = []; z = np.zeros
    o, h, l, c = np.array([100., 110, 112, 111]), np.array([110., 113, 116, 112]), np.array([99., 108, 111, 110]), np.array([110., 112, 111, 111])
    ok.append(('extended target on a later bar', extend(o, h, l, c, 0, 3, 1, 115.0, 90.0, 110.0) == (115.0, 1)))
    ok.append(('time exit at the last close', extend(o, h, l, c, 0, 3, 1, 120.0, 90.0, 110.0) == (111.0, 0)))
    ok.append(('the touching bar itself reaches the extended target', extend(o, h, l, c, 0, 3, 1, 110.0, 90.0, 110.0) == (110.0, 1)))
    ok.append(('stop on a later bar', extend(o, h, l, c, 0, 3, 1, 120.0, 108.0, 110.0) == (108.0, -1)))
    o2, h2, l2, c2 = np.array([100., 105, 100]), np.array([110., 116, 101]), np.array([99., 104, 99]), np.array([110., 105, 100])
    ok.append(('stop and extended target inside one bar = the stop', extend(o2, h2, l2, c2, 0, 2, 1, 115.0, 104.5, 110.0) == (104.5, -1)))
    ok.append(('a bar that opens beyond the stop fills at its open', extend(o2, h2, l2, c2, 0, 2, 1, 130.0, 106.0, 110.0) == (105.0, -1)))
    ok.append(('the floor replaces the stop only from the next bar', extend(o, h, l, c, 0, 3, 1, 120.0, 90.0, 110.0, floor=109.0) == (109.0, -1) and extend(o, h, l, c, 0, 0, 1, 120.0, 90.0, 110.0, floor=109.0) == (110.0, 0)))
    ok.append(('no extended target runs to the close', extend(o, h, l, c, 0, 3, 1, None, 90.0, 110.0) == (111.0, 0)))
    ok.append(('short mirror', extend(-o, -l, -h, -c, 0, 3, -1, -115.0, -90.0, -110.0) == (-115.0, 1) and extend(-o2, -l2, -h2, -c2, 0, 2, -1, -115.0, -104.5, -110.0) == (-104.5, -1)))
    ok.append(('the plain rewrite agrees on the hand-made bars', all(plain_exit(list(zip(oo, hh, ll, cc)), 1, 110.0, te, st) == extend(oo, hh, ll, cc, 0, len(oo) - 1, 1, te, st, 110.0)[0]
                                                               for oo, hh, ll, cc in ((o, h, l, c), (o2, h2, l2, c2)) for te in (110.0, 115.0, 120.0, 130.0) for st in (90.0, 104.5, 106.0, 108.0))))
    T = pd.DataFrame(dict(day=pd.date_range('2020-01-01', periods=200), x=np.arange(200), pace=np.random.default_rng(1).random(200), imb=np.random.default_rng(2).random(200)))
    F1 = flags(T); T2 = T.copy(); T2.loc[150:, 'pace'] = 9.0; F2 = flags(T2)
    ok.append(('FAST uses only earlier touches (changing later ones leaves earlier flags alone; the first 20 are unclassified)', F1.fast[:150].equals(F2.fast[:150]) and F1.fast[:MIN_PRIOR].isna().all() and F1.fast[MIN_PRIOR:].notna().all()))
    ok.append(('Holm of two', holm([0.01, 0.04]) == [0.02, 0.04] and holm([0.04, 0.01]) == [0.04, 0.02] and holm([0.6, 0.7]) == [1.0, 1.0]))
    m, se, n = walk_test(); ok.append((f'driftless walk: mean extension leg {m:+.2f} ticks on {n} trades (3 standard errors = {3 * se:.2f})', abs(m) < 3 * se and n > 1000))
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
