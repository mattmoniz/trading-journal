"""Register row 353: the target pushed out to the nearest recognized level, on the two proven trades (docs/LEVEL_TARGET_PREREG_20261206.md).

Stages: selftest | probe (counts only: no outcome is walked, no look) | run | audit
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_sealed as S  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import target_extender as TE  # noqa: E402            stat(), holm(), last_same_contract()
import target_ratio_sweep as TR  # noqa: E402         walk(), plain_walk(), cell()
import roster_priority as RP  # noqa: E402
import size_on_proven as SP  # noqa: E402

FAMILY = CLAIM = 'level_target_20261206'; PREREG = 'docs/LEVEL_TARGET_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/level_target.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'level_target'); LO, HI, ADR_NOW, TICK, ALPHA = TE.LO, TE.HI, RP.ADR_NOW, 0.25, 0.05
CAP, K, STEP = 3.0, 10, 0.10
KEEP = ('PDH', 'PDL', 'PD_VAH', 'PD_VAL', 'PD_POC', 'PW_HIGH', 'PW_LOW', 'PW_VAH', 'PW_VAL', 'PW_POC')        # from the library's list; PDC, ONH, ONL are added here
GROUP = lambda n: 'overnight' if n.startswith('ON') else ('prior week' if n.startswith('PW') else 'prior day')  # noqa: E731


# ---------------------------------------------------------------- levels and the pick (no outcome)
def level_table(B):
    """{session date: [(name, price), ...]}: the recognized levels of each session, all known by 09:30. Cached (outcome-free)."""
    p = os.path.join(OUT, 'levels.parquet')
    if not os.path.exists(p):
        import good_list as GL
        sm, SS = GL.sessions(B); P, W, wk = GL.profiles(B, SS); h, l, c = (B[x].to_numpy(float) for x in ('high', 'low', 'close')); rows = []
        for i, s in enumerate(SS):
            lv = [(n, float(x)) for n, f, x in GL.levels_for(i, SS, P, W, wk, h, l, c) if n in KEEP]
            if i > 0 and SS[i - 1]['ok'] and SS[i - 1]['k'] == s['k']:
                lv.append(('PDC', float(c[SS[i - 1]['r'][-1]])))
            if s['ok'] and len(s['on']) >= 60:
                lv += [('ONH', float(h[s['on']].max())), ('ONL', float(l[s['on']].min()))]
            rows += [(pd.Timestamp(s['td']), n, x) for n, x in lv]
        os.makedirs(OUT, exist_ok=True); pd.DataFrame(rows, columns=['day', 'name', 'price']).to_parquet(p)
    L = pd.read_parquet(p); out = {}
    for d, n, x in zip(pd.to_datetime(L.day), L.name, L.price):
        out.setdefault(d, []).append((n, float(x)))
    return out


def pick(levels, side, entry, dist, tgt):
    """The nearest recognized level beyond the current target and no further than CAP x the target's distance: (name, price, multiple) or None."""
    best = None
    for name, x in levels:
        x = round(x / TICK) * TICK; m = side * (x - entry) / dist
        if side * (x - tgt) > 1e-9 and m <= CAP + 1e-9 and (best is None or m < best[2]):
            best = (name, x, m)
    return best


def finish(T, LV):
    b = [pick(LV.get(d, []), s, e, x, t) for d, s, e, x, t in zip(T.day, T.side, T.entry, T.dist, T.tgt)]
    T['lvl'] = [q[0] if q else None for q in b]; T['lvl_px'] = [q[1] if q else np.nan for q in b]; T['m'] = [q[2] if q else np.nan for q in b]; return T


def br_table(B, LV):
    Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)].reset_index(drop=True)
    ns, k = B.ns.to_numpy(), B.contract.to_numpy(); a_ = np.searchsorted(ns, Z.ns.to_numpy()) + 1; e_ = np.searchsorted(ns, Z.end_ns.to_numpy()); rows = []
    for n in range(len(Z)):
        a, side, entry, D, risk = int(a_[n]), int(Z.side[n]), float(Z.entry[n]), float(Z.dist[n]), float(Z.risk[n]); e = min(int(e_[n]), TE.last_same_contract(k, a, int(e_[n]) + 1))
        rows.append(dict(a=a, e=e, side=side, entry=entry, stop=entry - side * risk, dist=D, tgt=GBR.grid(entry + side * D, side == 1), day=Z.day[n], adr=float(Z.adr[n]), gross=float(Z.gross[n]), grid=True))
    return finish(pd.DataFrame(rows), LV)


def so_table(B, LV):
    E = pd.read_parquet(RP.SO_BOOK); E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= LO) & (E.day <= HI)].reset_index(drop=True)
    ns, k = B.ns.to_numpy(), B.contract.to_numpy(); i0 = np.searchsorted(ns, E.start_ns.to_numpy()); i1 = np.searchsorted(ns, E.start_ns.to_numpy() + RP.SO_HORIZON * RP.NS); rows = []
    for n in range(len(E)):
        a, s, e0, d = int(i0[n]), int(E.s[n]), float(E.entry[n]), RP.SO_K * float(E.adr[n])
        rows.append(dict(a=a, e=TE.last_same_contract(k, a, int(i1[n])), side=s, entry=e0, stop=e0 - s * d, dist=d, tgt=e0 + s * d, day=E.day[n], adr=float(E.adr[n]), gross=float(E.gross[n]), grid=False))
    return finish(pd.DataFrame(rows), LV)


TABLES = {'SO': so_table, 'BR': br_table}; NAMES = {'SO': 'strong open', 'BR': 'break and run'}


# ---------------------------------------------------------------- the three arms
def g_at(bars, r, tg, through=False):
    px, cd = TR.walk(*bars, r.a, r.e, r.side, r.stop, tg + (r.side * TICK if through else 0.0))
    return r.side * ((tg if (through and cd == 1) else px) - r.entry), cd


def ctl_px(r, m):
    x = r.entry + r.side * m * r.dist; return GBR.grid(x, r.side == 1) if r.grid else x


def arms(bars, T, through=False):
    """Per trade: as it is, with the level target, with the same-distance control (mean of K slid multiples). reach: level, past the level, control, past the control."""
    rows = list(T.itertuples()); n = len(rows); base = np.zeros(n); ctl = np.full(n, np.nan); reach = np.full((n, 4), np.nan); aff = [i for i, r in enumerate(rows) if r.m == r.m]; ms = [rows[i].m for i in aff]
    for i, r in enumerate(rows):
        base[i] = g_at(bars, r, r.tgt, through)[0]
    lev = base.copy()
    for q, i in enumerate(aff):
        r = rows[i]; lev[i], cd = g_at(bars, r, r.lvl_px, through); past = g_at(bars, r, r.lvl_px + r.side * STEP * r.dist, through)[1] == 1; g = []; rc = []; rp = []
        for k in range(1, K + 1):
            m = ms[(q - k) % len(aff)]; x, c1 = g_at(bars, r, ctl_px(r, m), through); g.append(x); rc.append(c1 == 1); rp.append(g_at(bars, r, ctl_px(r, m + STEP), through)[1] == 1)
        ctl[i] = float(np.mean(g)); reach[i] = [cd == 1, past, np.mean(rc), np.mean(rp)]
    return base, lev, ctl, reach


def brief(r):
    return dict(n=r.get('n'), usd=r['usd'], ci90=r['ci90'], p_one=r['p_one'], halves=r['halves'], late=r['late'][1], se=r['se_usd'], by_year=r.get('by_year'), without_best20=r.get('without_best20'))


def study(T, base, lev, ctl, reach, cal=None):
    adr = T.adr.to_numpy(float); days = T.day.to_numpy(); aff = T.m.notna().to_numpy(); u = 2 * ADR_NOW; m = T.m.to_numpy(float)[aff]; d2 = ((lev - ctl) / adr)[aff]
    out = dict(trades=int(len(T)), affected=int(aff.sum()), share=float(aff.mean()), multiple=[float(np.quantile(m, q)) for q in (0.25, 0.5, 0.75)],
               usd_target_now=float(np.median((T.dist.to_numpy(float) / adr)[aff]) * u), usd_target_level=float(np.median((T.m.to_numpy(float) * T.dist.to_numpy(float) / adr)[aff]) * u),
               levels=T.lvl[aff].value_counts().to_dict(), vs_control=brief(TE.stat(d2, days[aff])), vs_now=brief(TE.stat((lev - base) / adr, days)), control_vs_now=brief(TE.stat(((ctl - base) / adr)[aff], days[aff])),
               vs_now_affected=float(((lev - base) / adr)[aff].mean() * u),
               reach=dict(level=float(reach[aff, 0].mean()), control=float(reach[aff, 2].mean()), level_on=float(reach[aff, 1].sum() / max(reach[aff, 0].sum(), 1)), control_on=float(reach[aff, 3].sum() / max(reach[aff, 2].sum(), 1e-9))))
    grp = T.lvl[aff].map(GROUP).to_numpy(); out['groups'] = {g: [int((grp == g).sum()), float(d2[grp == g].mean() * u)] for g in sorted(set(grp))}
    if cal is not None:
        out['book_now'] = {k: v for k, v in TR.cell(base, base, adr, days, cal).items() if k in ('usd', 'ratio', 'deepest', 'usd_session')}
        out['book_level'] = {k: v for k, v in TR.cell(lev, base, adr, days, cal).items() if k in ('usd', 'ratio', 'deepest', 'usd_session')}
    return out


def verdict(R, hp):
    c, w = R['vs_control'], R['vs_now']; pays = w['usd'] > 0 and min(w['halves']) > 0; both = c['usd'] > 0 and min(c['halves']) > 0
    if hp < ALPHA and both and c['late'] > 0 and pays:
        return 'SHOWN'
    if c['p_one'] < ALPHA and both:
        return 'LEAN'
    return 'WIDER, NOT THE LEVEL' if (w['p_one'] < ALPHA and pays) else 'NOT SHOWN'


def show(tag, R):
    c, w, k, r = R['vs_control'], R['vs_now'], R['control_vs_now'], R['reach']
    print(f"{tag}: {R['trades']} trades, {R['affected']} ({100 * R['share']:.0f}%) have a recognized level in reach; the level sits at {R['multiple'][1]:.2f} x the target's distance (quartiles {R['multiple'][0]:.2f} / {R['multiple'][2]:.2f}); "
          f"typical target now {R['usd_target_now']:.0f} dollars, at the level {R['usd_target_level']:.0f}")
    print('   levels chosen:', R['levels'])
    line = lambda nm, x: print(f"   {nm}: {x['usd']:+.2f} a trade (90% {x['ci90'][0]:+.1f} to {x['ci90'][1]:+.1f}), p {x['p_one']:.4f}, halves {x['halves'][0]:+.1f} / {x['halves'][1]:+.1f}, 2023-25 {x['late']:+.1f}, se {x['se']:.2f}")  # noqa: E731
    line('COUNTED level target minus same-distance control (affected trades)', c); line('level target minus the trade as it is (all trades)', w); line('control minus the trade as it is (affected trades)', k)
    print(f"   level minus as it is, affected trades only: {R['vs_now_affected']:+.2f}; by year vs control: {c['by_year']}")
    print(f"   reached: the level {100 * r['level']:.0f}%, control distances {100 * r['control']:.0f}%; of those reached, went on a further {STEP:g} of the target distance: level {100 * r['level_on']:.0f}%, control {100 * r['control_on']:.0f}%")
    print('   by level group (affected trades, level minus control $):', {g: [v[0], round(v[1], 1)] for g, v in R['groups'].items()})
    for nm in ('book_now', 'book_level'):
        if nm in R:
            q = R[nm]; print(f"   {nm}: {q['usd']:+.2f} a trade, {252 * q['usd_session']:,.0f} a year, reward per swing {q['ratio']:.2f}, deepest {q['deepest']:,.0f}")


# ---------------------------------------------------------------- stages
def probe():
    B = RP.bars(); LV = level_table(B)
    for typ in ('SO', 'BR'):
        T = TABLES[typ](B, LV); aff = T.m.notna(); h = T.day < pd.Timestamp(TE.HALF); m = T.m[aff]
        print(f"{NAMES[typ]}: {len(T)} trades; with any level listed {int(T.day.map(lambda d: len(LV.get(d, [])) > 0).sum())}; affected {int(aff.sum())} ({100 * aff.mean():.0f}%; first half {100 * aff[h].mean():.0f}%, second {100 * aff[~h].mean():.0f}%); "
              f"multiple quartiles {m.quantile(0.25):.2f} / {m.median():.2f} / {m.quantile(0.75):.2f}; levels {T.lvl[aff].value_counts().to_dict()}", flush=True)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ 1-min bars + the two saved books (the window both trades were chosen on)', kind='EXPLORE', tests=2,
                                                 label='row 353: the target pushed out to the nearest recognized level against a same-distance control, strong open and break and run', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                 ref=f'{FAMILY}_run', notes='in-sample window; third exit test on the break trade here (rows 348, 349)'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B = RP.bars(); LV = level_table(B); bars = tuple(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); cal = SP.days()[0].index; res = {}
    for typ in ('SO', 'BR'):
        T = TABLES[typ](B, LV); base, lev, ctl, reach = arms(bars, T); par = float(np.isclose(base, T.gross.to_numpy(float)).mean())
        if par != 1.0:
            sys.exit(f'stopped before any result: {NAMES[typ]} as it is reproduces the saved book on {100 * par:.2f}% only')
        R = study(T, base, lev, ctl, reach, cal); bh, lh, ch, _ = arms(bars, T, through=True); aff = T.m.notna().to_numpy(); R['harsher'] = brief(TE.stat(((lh - ch) / T.adr.to_numpy(float))[aff], T.day.to_numpy()[aff])); R['parity'] = par; res[typ] = R
        T.assign(base=base, lev=lev, ctl=ctl, r_level=reach[:, 0], r_ctl=reach[:, 2]).to_parquet(os.path.join(OUT, f'trades_{typ}.parquet'))
    hp = TE.holm([res[t]['vs_control']['p_one'] for t in ('SO', 'BR')])
    for t, h in zip(('SO', 'BR'), hp):
        res[t]['holm_p'] = float(h); res[t]['verdict'] = verdict(res[t], float(h)); show(NAMES[t], res[t]); x = res[t]['harsher']
        print(f"   harsher fills (a target must trade one tick through), level minus control: {x['usd']:+.2f} (p {x['p_one']:.4f}, halves {x['halves'][0]:+.1f} / {x['halves'][1]:+.1f})")
        print(f"   VERDICT: {res[t]['verdict']} (Holm p {res[t]['holm_p']:.4f})", flush=True)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


def audit():
    """Independent recount: prior-day and overnight levels straight from the bars, every pick by a sort, every level-target result by the plain walker written from the document."""
    B = RP.bars(); LV = level_table(B); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); sm = (B.clock.to_numpy() - 1) % 1440; good = True
    D = pd.DataFrame({'day': pd.to_datetime(B.trade_date), 'h': h, 'l': l, 'c': c, 'k': B.contract.to_numpy(), 'rth': (sm >= 570) & (sm < 960), 'on': (sm >= 1080) | (sm < 570)})
    R = D[D.rth].groupby('day').agg(H=('h', 'max'), L=('l', 'min'), C=('c', 'last'), k=('k', 'first'), n=('h', 'size')); O = D[D.on].groupby('day').agg(H=('h', 'max'), L=('l', 'min')); one = D.groupby('day').k.nunique() == 1
    days = list(R.index); bad = tot = 0
    for i in range(1, len(days)):
        d, p = days[i], days[i - 1]; lv = dict(LV.get(d, []))
        for nm, want in (('PDH', R.H[p]), ('PDL', R.L[p]), ('PDC', R.C[p])):
            if nm in lv:
                tot += 1; bad += int(abs(lv[nm] - want) > 1e-9 or R.k[p] != R.k[d])
        for nm, want in (('ONH', O.H.get(d)), ('ONL', O.L.get(d))):
            if nm in lv:
                tot += 1; bad += int(abs(lv[nm] - want) > 1e-9 or not one[d])
    print(f'{tot - bad} of {tot} prior-day and overnight levels equal a recount from the bars'); good &= bad == 0 and tot > 5000
    for typ in ('SO', 'BR'):
        W = pd.read_parquet(os.path.join(OUT, f'trades_{typ}.parquet')); bp = bl = n_aff = 0
        for r in W.itertuples():
            cand = sorted((r.side * (round(x / TICK) * TICK - r.entry) / r.dist, nm) for nm, x in LV.get(r.day, []) if r.side * (round(x / TICK) * TICK - r.tgt) > 1e-9)
            cand = [q for q in cand if q[0] <= CAP + 1e-9]; want = cand[0][0] if cand else None; have = None if r.m != r.m else r.m
            bp += int(not ((want is None and have is None) or (want is not None and have is not None and abs(want - have) < 1e-12)))
            if r.m == r.m:
                rows = [(o[j], h[j], l[j], c[j]) for j in range(r.a, r.e + 1)]; px = TR.plain_walk(rows, r.side, r.stop, r.lvl_px); px = c[r.e] if px is None else px; n_aff += 1; bl += int(abs(r.side * (px - r.entry) - r.lev) > 1e-9)
        print(f'{NAMES[typ]}: picks {len(W) - bp} of {len(W)} equal a recount; level-target results {n_aff - bl} of {n_aff} equal the plain walker'); good &= bp == 0 and bl == 0
    print('audit', 'clean' if good else 'FAILED', flush=True)


def synth(n, seed, wall):
    """Made-up tick walks, one long trade each, a level at a random multiple. wall: after touching the level the walk drifts back (levels stop price)."""
    rng = np.random.default_rng(seed); per, nb, dist, risk = 20, 60, 30.0, 12.0; O, H, L, C, rows = [], [], [], [], []; days = pd.bdate_range('2017-01-02', periods=n)
    for i in range(n):
        m = float(rng.uniform(1.1, 3.0)); lvl = float(round(m * dist)); st = rng.choice([-1.0, 1.0], per * nb)
        if wall:
            p = 0.0; hit = False; back = rng.random(per * nb) < 0.7
            for j in range(per * nb):
                if hit:
                    st[j] = -1.0 if back[j] else 1.0
                p += st[j]; hit = hit or p >= lvl
        P = np.cumsum(st).reshape(nb, per); c = P[:, -1]; o = np.r_[0.0, c[:-1]]; a = len(O); O += list(o); H += list(np.maximum(o, P.max(axis=1))); L += list(np.minimum(o, P.min(axis=1))); C += list(c)
        rows.append(dict(a=a, e=a + nb - 1, side=1, entry=0.0, stop=-risk, dist=dist, tgt=dist, day=days[i], adr=100.0, gross=0.0, grid=False, lvl='PDH', lvl_px=lvl, m=lvl / dist))
    return tuple(np.array(x, float) for x in (O, H, L, C)), pd.DataFrame(rows)


def selftest():
    global K
    ok = []; k0 = K; K = 1; lv = [('A', 105.0), ('B', 112.0), ('C', 118.0), ('D', 141.0)]
    ok.append(('long: the nearest level beyond the target', pick(lv, 1, 100.0, 10.0, 110.0)[:2] == ('B', 112.0) and abs(pick(lv, 1, 100.0, 10.0, 110.0)[2] - 1.2) < 1e-12))
    ok.append(('a level further than 3 x the distance is not used', pick([('D', 141.0)], 1, 100.0, 10.0, 110.0) is None and pick([('D', 130.0)], 1, 100.0, 10.0, 110.0)[0] == 'D'))
    ok.append(('a level at the target itself is not beyond it', pick([('A', 110.0)], 1, 100.0, 10.0, 110.0) is None))
    ok.append(('short mirror', pick([('A', 95.0), ('B', 88.0), ('C', 60.0), ('D', 113.0)], -1, 100.0, 10.0, 90.0)[:2] == ('B', 88.0)))
    o = np.array([100.0, 104, 111, 113, 103]); h = np.array([104.0, 111, 113.5, 113, 104]); l = np.array([99.0, 103, 110, 102, 95]); c = np.array([104.0, 111, 113, 103, 96]); bars = (o, h, l, c)
    T = pd.DataFrame([dict(a=0, e=4, side=1, entry=100.0, stop=97.0, dist=10.0, tgt=110.0, day=pd.Timestamp('2020-01-02'), adr=100.0, gross=10.0, grid=False, lvl='PDH', lvl_px=113.0, m=1.3),
                      dict(a=0, e=4, side=1, entry=100.0, stop=97.0, dist=10.0, tgt=110.0, day=pd.Timestamp('2020-01-03'), adr=100.0, gross=10.0, grid=False, lvl='PDH', lvl_px=114.0, m=1.4)])
    base, lev, ctl, reach = arms(bars, T)
    ok.append(('hand walk: target now +10, level at 113 reached +13, level at 114 missed -> stop -3', list(base) == [10.0, 10.0] and list(lev) == [13.0, -3.0]))
    ok.append(('the control uses the OTHER trade\'s distance', ctl[0] == -3.0 and ctl[1] == 13.0 and reach[0, 0] == 1 and reach[1, 0] == 0 and reach[0, 1] == 0))
    bh, lh, _, _ = arms(bars, T.assign(lvl_px=[113.5, 114.0], m=[1.35, 1.4]), through=True); ok.append(('harsher fills: a target only touched is not filled', lh[0] == -3.0 and bh[0] == 10.0))
    K = k0
    for wall, name in ((False, 'driftless walk: the level target is no better than the control'), (True, 'a built-in wall at the level is found')):
        bars, T = synth(1500, 11 + wall, wall); base, lev, ctl, reach = arms(bars, T); R = study(T, base, lev, ctl, reach); x = R['vs_control']; z = x['usd'] / x['se']
        print(f"   {name}: level minus control {x['usd']:+.2f} (se {x['se']:.2f}, p {x['p_one']:.4f}); reached level {100 * R['reach']['level']:.0f}% / control {100 * R['reach']['control']:.0f}%; went on: {100 * R['reach']['level_on']:.0f}% / {100 * R['reach']['control_on']:.0f}%")
        ok.append((name, (abs(z) < 3 and x['p_one'] > 0.01) if not wall else (z > 3 and x['p_one'] < 0.01 and R['reach']['level_on'] < R['reach']['control_on'])))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}.get(st, lambda: sys.exit('stages: selftest | probe | run | audit'))()
