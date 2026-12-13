"""Tussle design studio data (user 2026-12-12: 'work on this graphically with you'): 30 random NQ tussles (row-453 v2 boxes) live during 10:00-10:59 ET,
2016-2026 minus the sealed window and replay-picker days, for a minute-by-minute replay page. No dates leave this script (clock times only).
Per tussle: minute bars (o h l c, volume, buy - sell) from 30 min before the box window to 120 min after the box ends (cap 15:58), big orders (30+ lots),
and per minute: buyer-vs-seller flow over the last 5 min, the last 15 min, and since the box window began (= OI_EP, parity-checked against the box file),
ROUNDS and EDGE (box file, in-box minutes), the computer's side and how many readings are strong, where the strict (3 of 3) and loose (1 of 3) rules
first fire, and each rule's trade (row 467 bracket). Display only (one ledger look, tests 0). data/ref.json: the 150 reference boxes' per-minute volume and buy - sell, from 30 min before the window
to the box end, so the page derives the 'strong' bar for any flow window the user dials (2026-12-12).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_studio_export.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import store, level_fight_shelves as SH, box_break_location as BL  # noqa: E402
import tussle_10am_es as X, tussle_inside_flow as TI, tussle_inside_looser as LO, tussle_scaled_bracket as TS, chart_bubbles as CB, tug_of_war as T  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_studio'); N_SHOW, N_REF, SEED = 30, 150, 20261214
PRE, POST, BUBMIN = 30, 120, 30; S10 = (960, 1020)      # session slots of 10:00..10:59 ET (slot 930 = 09:30)


def flow(delta, vol, a, z):
    v = vol[a:z + 1].sum(); return float(delta[a:z + 1].sum() / v) if v > 0 else None


def day_minutes(td, ws, m0, m1):
    """minute arrays indexed by rel = slot - ws, from bars_for (ticks), missing minutes = 0 volume."""
    B = CB.bars_for(td, ws, m0, m1); n = m1 - m0
    o = np.full(n, np.nan); h = o.copy(); l = o.copy(); c = o.copy(); vol = np.zeros(n); dl = np.zeros(n)
    for r in B:
        i = r[0] - m0
        if 0 <= i < n: o[i], h[i], l[i], c[i], vol[i], dl[i] = r[1], r[2], r[3], r[4], r[5], r[6]
    return o, h, l, c, vol, dl


def shelves(td, prev, adr):
    """Thin walls = volume-profile shelf edges, the replay picker's own function (level_fight_shelves.day_levels via box_break_location.day_pass, hr-022):
    [[price, thin_dir (+1 thin above), 'PDP' prior RTH profile (known from the first bar) | 'ONP' overnight profile (known from 09:30)]].
    ADR20 comes from the box file (same 20-day full-session mean; picker_lasthere.adr20 also counts evening-missing days)."""
    keep = store.TICKS; dps = []
    try:
        for d in (prev, td):
            store.TICKS = CB.OLD_TICKS if d < CB.NEW_FROM else keep; dps.append(BL.day_pass(d))
    finally:
        store.TICKS = keep
    if None in dps: return []
    return [[round(float(px), 2), int(dr), fam] for px, dr, fam in SH.day_levels(dps, 1, adr)['RTH']]


def context(td, ws, m0, MALL, tds, adr=None):
    """Wider view (user 2026-12-12 'a larger timeframe ... is it at the end of a move'): this session's 1-min bars from the 18:00 open up to the
    first main-data minute (all strictly before the replay starts), the prior RTH day's 1-min bars, and levels known before the window began."""
    g = MALL.get(td); i = tds.index(td); pg = MALL.get(tds[i - 1]) if i > 0 else None
    row = lambda r, a: [int(r), *(round(float(x), 2) for x in a)]  # noqa: E731
    sess = [row(sl - ws, (o, h, l, c)) for sl, o, h, l, c in zip(g.slot, g.o, g.h, g.l, g.c) if sl < ws + m0 and np.isfinite(o)]
    prior = [] if pg is None else [row(sl - 930, (o, h, l, c)) for sl, o, h, l, c in zip(pg.slot, pg.o, pg.h, pg.l, pg.c) if 930 <= sl < 1320 and np.isfinite(o)]
    on = g[g.slot < 930]; lv = {'onh': float(on.h.max()), 'onl': float(on.l.min()), 'open930': float(g[g.slot == 930].o.iloc[0])}
    if prior: lv.update({'pdh': max(b[2] for b in prior), 'pdl': min(b[3] for b in prior), 'pdc': prior[-1][4]})
    return {'sess': sess, 'prior': prior, 'lv': lv, 'ws_slot': int(ws), 'shelf': shelves(td, tds[i - 1], adr) if (i > 0 and adr) else []}


def build_one(ep, H, K, qt, Dd, rp, MALL=None, tds=None):
    g = H[H.ep == ep].sort_values('t'); td = g.td.iloc[0]; t0 = int(g.t.min()); ws = t0 - 19; last_in = int(g.t.max())
    k = K[K.ep == ep]; j = int(k.j.min()) if len(k) else None; d = int(k.dir.iloc[0]) if len(k) else 0
    end = j if j is not None else last_in; cut_slot = int(T.cut_sec(end * 60) // 60)
    fires = {}
    for nm, kk in (('strict', 3), ('loose', 1)):
        E = LO.events(g, qt, kk, '2/3')
        if not len(E): fires[nm] = None; continue
        Tr = X.trades_from(g, Dd, None, X.MKT['NQ']['cost'], '', E=E)
        e = E.iloc[0]; fires[nm] = {'sig': int(e.t) - ws, 'side': int(e.read)}
        if len(Tr):
            t_ = Tr.iloc[0]; tgt = float(t_.px + t_.side * X.KT * t_.adr)
            xp, _, xj = X.TL.walk_idx(Dd[td], int(e.t) + 1, int(t_.side), float(t_.stop), tgt)
            fires[nm].update({'net': round(float(t_.net), 2), 'why': t_.why, 'entry_rel': int(e.t) + 1 - ws, 'px': float(t_.px), 'stop': float(t_.stop),
                              'tgt': round(tgt, 2), 'exit_rel': int(xj) - ws, 'exit_px': round(float(xp), 2)})
        else: fires[nm]['note'] = 'no trade (next open outside the box or past the cut)'
    xr = [f['exit_rel'] for f in fires.values() if f and 'exit_rel' in f]
    m0, m1 = -PRE, min(max([end - ws + POST] + [x + 10 for x in xr]), cut_slot - ws) + 1   # show every rule trade to its exit
    o, h, l, c, vol, dl = day_minutes(td, ws, m0, m1); off = -m0
    rel = np.arange(m0, m1)
    f5 = [flow(dl, vol, max(0, i - 4), i) for i in range(len(rel))]; f15 = [flow(dl, vol, max(0, i - 14), i) for i in range(len(rel))]
    fs = [flow(dl, vol, off, i) if rel[i] >= 19 else None for i in range(len(rel))]
    # parity: since-start flow vs the box file's OI_EP at in-box minutes (OI_EP counts ticks from the window start to the decision instant)
    par = [(fs[(int(t) - ws) + off], float(x)) for t, x in zip(g.t, g.OI_EP) if 0 <= (int(t) - ws) + off < len(rel) and fs[(int(t) - ws) + off] is not None and np.isfinite(x)]
    gi = {int(t) - ws: r for t, r in zip(g.t, g.itertuples())}
    rounds = [float(gi[r].ROUNDS) if r in gi and np.isfinite(gi[r].ROUNDS) else None for r in rel]
    edge = [float(gi[r].EDGE) if r in gi and np.isfinite(gi[r].EDGE) else None for r in rel]
    side, nstrong = [], []
    for r in rel:
        if r not in gi: side.append(0); nstrong.append(0); continue
        x = gi[r]; v = [x.OI_EP, x.ROUNDS, x.EDGE]; sg = np.sign(v)
        agree = sg[0] != 0 and sg[0] == sg[1] == sg[2]
        side.append(int(sg[0]) if agree else 0); nstrong.append(int(sum(abs(v[i]) >= qt['2/3'][f]['RTH'] for i, f in enumerate(TI.FL))))
    clock0 = int((18 * 60 + ws) % 1440)
    bars = [[int(r), *(round(float(x), 2) for x in (o[i], h[i], l[i], c[i])), int(vol[i]), int(dl[i])] for i, r in enumerate(rel) if np.isfinite(o[i])]
    bub = [b for b in CB.bubbles_for(td, ws, m0, m1) if b[2] >= BUBMIN]
    rd = lambda a: [None if x is None else round(x, 4) for x in a]  # noqa: E731
    return {'clock0': clock0, 'm0': int(m0), 'm1': int(m1), 'box': {'lo': float(g.lo.iloc[0]), 'hi': float(g.hi.iloc[0]), 'buf': float(g.b.iloc[0]), 'start': 0, 'set': 19,
            'end': end - ws, 'brk_dir': d, 'adr': float(g.adr.iloc[0])}, 'bars': bars, 'bubbles': bub,
            'ctx': context(td, ws, m0, MALL, tds, float(g.adr.iloc[0])) if MALL is not None else None,
            'read': {'f5': rd(f5), 'f15': rd(f15), 'fs': rd(fs), 'rounds': rd(rounds), 'edge': rd(edge), 'side': side, 'nstrong': nstrong}, 'fires': fires}, par


SHOWN = os.path.join(OUT, 'shown_days_private.json')   # every day any studio set shows (private: dates never published); later tests exclude them


def record_shown(sid, days):
    S = json.load(open(SHOWN)) if os.path.exists(SHOWN) else {}
    S[sid] = sorted(set(days)); json.dump(S, open(SHOWN, 'w'), indent=1)


def main():
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'row-453 v2 NQ boxes live 10:00-10:59, 2016-09..2026-12 minus sealed, minus picker days', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Tussle design studio data: 30 random 10:00-hour tussles with minute bars, big orders, 5 / 15 min / since-start flow, rounds, edge, rule fires and trades; replay page, display only',
            'script': 'scripts/tape_state/tussle_studio_export.py', 'prereg': 'docs/TUSSLE_INSIDE_LOOSER_READINGS_PREREG_20261212.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    rp = X.BE.picker_days(); qt = LO.qtabs('NQ'); rng = np.random.default_rng(SEED); pool = []
    for w in X.BE.WINS:
        H = X.unsealed(pd.read_parquet(X.path('NQ', w, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + TI.FL)); H = H[(H.sess == 'RTH') & ~H.td.isin(rp)]
        live = H[(H.t >= S10[0]) & (H.t < S10[1])].ep.unique(); pool += [(w, e) for e in live]
    pick = [pool[i] for i in rng.choice(len(pool), N_SHOW + N_REF, replace=False)]; show, ref = pick[:N_SHOW], pick[N_SHOW:]
    print('pool', len(pool), 'boxes live in the 10:00 hour', flush=True)
    MALL = {}
    for w in X.BE.WINS: MALL.update({td: g.sort_values('slot') for td, g in pd.read_parquet(X.path('NQ', w, 'minutes')).groupby('td')})
    TDS = sorted(MALL)
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True); cache = {}; items = []; par_all = []; ref_f5, ref_f15 = [], []; refs = []; shown = []
    for kind, lst in (('show', show), ('ref', ref)):
        for i, (w, ep) in enumerate(lst):
            if w not in cache:
                H = X.unsealed(pd.read_parquet(X.path('NQ', w, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + TI.FL))
                K = pd.read_parquet(X.path('NQ', w, 'breaks'), columns=['ep', 'j', 'dir']); M = pd.read_parquet(X.path('NQ', w, 'minutes')); cache[w] = (H, K, M)
            H, K, M = cache[w]; td = H[H.ep == ep].td.iloc[0]; Dd = TS.mk_days(M[M.td == td])
            it, par = build_one(ep, H, K, qt, Dd, rp, MALL if kind == 'show' else None, TDS); par_all += par
            if kind == 'show':
                it['n'] = i + 1; items.append(it); shown.append(td)
            else:
                bx = it['box']; inb = [k for k, r in enumerate(range(it['m0'], it['m1'])) if bx['set'] <= r <= bx['end']]
                ref_f5 += [abs(it['read']['f5'][k]) for k in inb if it['read']['f5'][k] is not None]; ref_f15 += [abs(it['read']['f15'][k]) for k in inb if it['read']['f15'][k] is not None]
                bv = {b[0]: (b[5], b[6]) for b in it['bars']}; rr = range(it['m0'], bx['end'] + 1)           # per-minute volume / buy - sell for the page's own window dial
                refs.append({'v': [bv.get(r, (0, 0))[0] for r in rr], 'd': [bv.get(r, (0, 0))[1] for r in rr], 'set': bx['set'] - it['m0'], 'end': bx['end'] - it['m0']})
            if (i + 1) % 10 == 0: print(kind, i + 1, flush=True)
    pa = np.array(par_all); err = np.abs(pa[:, 0] - pa[:, 1])
    print('since-start flow vs OI_EP: n', len(pa), 'median abs diff', float(np.median(err)), 'p95', float(np.quantile(err, 0.95)), 'corr', float(np.corrcoef(pa[:, 0], pa[:, 1])[0, 1]), flush=True)
    bars_q = {'f5': float(np.quantile(ref_f5, 2 / 3)), 'f15': float(np.quantile(ref_f15, 2 / 3)), 'fs': float(qt['2/3']['OI_EP']['RTH']),
              'rounds': float(qt['2/3']['ROUNDS']['RTH']), 'edge': float(qt['2/3']['EDGE']['RTH'])}
    for it in items: json.dump(it, open(os.path.join(OUT, 'data', f"t{it['n']}.json"), 'w'), separators=(',', ':'))
    meta = {'n': len(items), 'bars': bars_q, 'pre': PRE, 'post': POST, 'bubmin': BUBMIN, 'tick': T.TICK, 'usd_pt': T.USD_PT,
            'parity': {'n': int(len(pa)), 'median_abs_diff': float(np.median(err)), 'corr': float(np.corrcoef(pa[:, 0], pa[:, 1])[0, 1])},
            'rule_counts': {nm: sum(1 for it in items if it['fires'][nm]) for nm in ('strict', 'loose')}}
    json.dump(refs, open(os.path.join(OUT, 'data', 'ref.json'), 'w'), separators=(',', ':'))
    record_shown('ten', shown)
    json.dump(meta, open(os.path.join(OUT, 'data', 'meta.json'), 'w'), indent=1); print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main()
