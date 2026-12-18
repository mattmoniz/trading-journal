"""Register row 606 (family ceiling_failed_poke_20261216; plan docs/CEILING_FAILED_POKE_PREREG_20261216.md). The user 2026-12-16 on the gold chart: "a good pattern to consider if price
keeps having a hard time to bust through"; checklist shown first, "yea sounds good".
A CEILING THAT KEEPS TURNING PRICE BACK, THEN A FAILED POKE ABOVE: short as price falls back under (mirror: long under a floor). Gold, NQ, ES; 3 counted tests.
Stages: selftest | walks [n] | pick (2016-09-09..2020-12-31, logs a look) | check --user-go "<words>" (2021-01-04..2025-05-16, ONCE, needs the pick read and a stored review flag)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ceiling_failed_poke.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402

V = L.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'ceiling_failed_poke')
FAMILY = CLAIM = 'ceiling_failed_poke_20261216'
PREREG = 'docs/CEILING_FAILED_POKE_PREREG_20261216.md'
WIN = {'pick': ('2016-09-09', '2020-12-31'), 'check': ('2021-01-04', '2025-05-16')}
HALF = {'pick': '2019-01-01', 'check': '2023-01-01'}
MARKETS = ('GC', 'NQ', 'ES')
TICK = {'GC': 0.1, 'NQ': 0.25, 'ES': 0.25}
USD_PT = {'GC': 10.0, 'NQ': 2.0, 'ES': 5.0}                                    # the micros: MGC, MNQ, MES
COST_TICKS = {'GC': 4, 'NQ': 6, 'ES': 3}
GC_DIR = os.path.join(V.ROOT, 'scratch', 'stat_model')
BAND, DROP, MIN_FAIL, MIN_FAIL_DAYS, POKE_MIN, MAX_AGE, EXIT_ET = 1 / 6, 2 / 6, 3, 2, 60, 5, 16 * 60 + 55
NS_MIN = L.MIN
for k, v in TICK.items():
    L.TICK.setdefault(k, v)                                                     # gold is not in screen_lib's table; runtime only, the shared file is not edited


# ---------------------------------------------------------------- data (prices in integer ticks)
def load(root, win):
    a, b = WIN[win]
    assert pd.Timestamp(b) <= pd.Timestamp('2025-05-16'), 'nothing after 2025-05-16'
    if root in ('NQ', 'ES'):
        B = L.load(root, a, b)
    else:
        d = pd.read_parquet(os.path.join(GC_DIR, 'stitched_1m_GC.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                            filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
        cal = pd.read_parquet(os.path.join(GC_DIR, 'roll_GC.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
        B = L.frame(d, 'GC'); B = B[~B.trade_date.isin(thin)].reset_index(drop=True)
    T = L.sessions(B, mask=None, min_bars=900)
    return B, T


def arrays(B, T, flip=False):
    """Bar arrays for the engine. flip=True turns the series upside down (the floor side): high' = -low, low' = -high."""
    td = pd.to_datetime(B.trade_date); days = pd.Index(sorted(td.unique())); d = days.get_indexer(td)
    adr = T.adr.reindex(days).to_numpy(float)[d]
    o, h, l, c = (B[x].to_numpy(np.int64) for x in ('open', 'high', 'low', 'close'))
    if flip:
        o, h, l, c = -o, -l, -h, -c
    return dict(ns=B.ns.to_numpy(np.int64), et=B.et.to_numpy(), d=d, adr=adr, o=o, h=h, l=l, c=c, days=days)


# ---------------------------------------------------------------- engine 1 (the rule)
def engine(A):
    """Walk the bars once; return every failed poke (counted or not) with its features. Short side in the given (possibly flipped) series."""
    ns, d, adr, h, l, c = A['ns'], A['d'], A['adr'], A['h'], A['l'], A['c']; n = len(ns)
    dayhi = {}; H = None; Hday = -1; fails = []; inband = True; poke = None; out = []
    for i in range(n):
        di = d[i]; a = adr[i]
        if not np.isfinite(a):
            H = None; poke = None; dayhi[di] = max(dayhi.get(di, h[i]), h[i]); continue
        w = a * BAND
        if poke is not None and ns[i] - poke[0] >= POKE_MIN * NS_MIN:     # 60 minutes passed without a close back under: breakout
            H, Hday, fails, inband, poke = poke[1], di, [], True, None
        if H is None:
            H, Hday, fails, inband = h[i], di, [], True
        elif poke is None and di - Hday > MAX_AGE:                         # too old: the highest high of the last 5 sessions (today so far included)
            prev = [dayhi[k] for k in range(di - MAX_AGE + 1, di) if k in dayhi]; cand = max(prev + [max(dayhi.get(di, h[i]), h[i])])
            Hday = next((k for k in range(di - MAX_AGE + 1, di) if dayhi.get(k) == cand), di); H, fails = cand, []; inband = l[i] > H - DROP * a
        dayhi[di] = max(dayhi.get(di, h[i]), h[i])
        if poke is not None:
            poke = (poke[0], max(poke[1], h[i]))
            if c[i] < H:
                out.append(dict(i=i, H=H, Hday=Hday, poke_hi=poke[1], n_fail=len(fails), fail_days=len(set(fails)), w=w)); H, Hday, fails, inband, poke = poke[1], di, [], True, None
            continue
        if h[i] > H:
            if c[i] < H:                                                       # poked and closed back inside the same bar
                out.append(dict(i=i, H=H, Hday=Hday, poke_hi=h[i], n_fail=len(fails), fail_days=len(set(fails)), w=w)); H, Hday, fails, inband = h[i], di, [], True
            else:
                poke = (ns[i], h[i])
            continue
        if inband and l[i] <= H - DROP * a:
            fails.append(di); inband = False
        elif not inband and h[i] >= H - BAND * a:
            inband = True
    return out


def simulate(A, i, side, stop_dist, tgt_dist):
    """Enter at the open of bar i+1 (same session) on `side` (-1 short / +1 long in the given series); stop / target distances in ticks from the entry; out at the 16:55 open.
    Returns (entry, exit, how) or None. A bar touching both = the stop; a stop gapped through fills at the bar's open (cv-030)."""
    ns, et, d, o, h, l = A['ns'], A['et'], A['d'], A['o'], A['h'], A['l']; j = i + 1
    if j >= len(ns) or d[j] != d[i] or (EXIT_ET <= et[j] < 18 * 60):
        return None
    e = o[j]; stop = e - side * stop_dist; tgt = e + side * tgt_dist
    for k in range(j, len(ns)):
        if d[k] != d[i]:
            return e, A['c'][k - 1], 'SESSION_END'
        if et[k] == EXIT_ET or (et[k] > EXIT_ET and et[k] < 18 * 60):
            return e, o[k], 'CLOCK'
        adv, fav = (l[k], h[k]) if side > 0 else (h[k], l[k])
        if (side > 0 and adv <= stop) or (side < 0 and adv >= stop):
            fill = o[k] if ((side > 0 and o[k] <= stop) or (side < 0 and o[k] >= stop)) else stop
            return e, fill, 'STOP'
        if (side > 0 and fav >= tgt) or (side < 0 and fav <= tgt):
            return e, tgt, 'TARGET'
    return e, A['c'][-1], 'DATA_END'


def trades(A, events, root, flip):
    """Every failed poke -> the rule's short (in the given series) and the both-sides control (long, same distances). Prices back in real ticks."""
    rows = []; d, h, l = A['d'], A['h'], A['l']; sess_hi, sess_lo = {}, {}
    first = np.r_[0, np.flatnonzero(np.diff(d)) + 1]; hi_run = np.empty(len(d), np.int64); lo_run = np.empty(len(d), np.int64)
    for s, t in zip(first, np.r_[first[1:], len(d)]):
        hi_run[s:t] = np.maximum.accumulate(h[s:t]); lo_run[s:t] = np.minimum.accumulate(l[s:t])
    for ev in events:
        i = ev['i']
        if i + 1 >= len(d) or d[i + 1] != d[i]:
            continue
        e = A['o'][i + 1]; stop_dist = ev['poke_hi'] + 1 - e
        if stop_dist <= 0:
            continue
        left = max(0.0, A['adr'][i] - (hi_run[i] - lo_run[i])); tgt_dist = max(float(stop_dist), 0.5 * left)
        main = simulate(A, i, -1, stop_dist, tgt_dist); ctrl = simulate(A, i, +1, stop_dist, tgt_dist)
        if main is None or ctrl is None:
            continue
        sgn = -1 if flip else 1                                                 # real side: short for ceilings, long for floors
        rows.append(dict(root=root, kind='FLOOR' if flip else 'CEILING', side='LONG' if flip else 'SHORT', ns_entry=int(A['ns'][i + 1]), et=int(A['et'][i + 1]),
                         trade_date=A['days'][d[i]], adr=float(A['adr'][i]), entry=sgn * e, stop_dist=int(stop_dist), tgt_dist=float(tgt_dist),
                         pnl_ticks=float(main[0] - main[1]), how=main[2], ctrl_ticks=float(ctrl[1] - ctrl[0]), ctrl_how=ctrl[2],
                         n_fail=ev['n_fail'], fail_days=ev['fail_days'], H_earlier=bool(ev['Hday'] < d[i]),
                         counted=bool(ev['n_fail'] >= MIN_FAIL and ev['fail_days'] >= MIN_FAIL_DAYS and ev['Hday'] < d[i])))
    return rows


def run_market(root, win, B=None, T=None):
    if B is None:
        B, T = load(root, win)
    rows = []
    for flip in (False, True):
        A = arrays(B, T, flip); rows += trades(A, engine(A), root, flip)
    Z = pd.DataFrame(rows)
    if len(Z):
        Z['rth'] = (Z.et >= 570) & (Z.et < 960); Z['R'] = (Z.pnl_ticks - COST_TICKS[root]) / Z.adr; Z['R_ctrl'] = (Z.ctrl_ticks - COST_TICKS[root]) / Z.adr
    return Z, B, T


# ---------------------------------------------------------------- engine 2 (the second build: floors coded natively on lows, its own state and exit walk; shares no code with engine / simulate / trades)
def second_build(B, T, root):
    td = pd.to_datetime(B.trade_date).to_numpy(); days = np.unique(td); dix = {x: k for k, x in enumerate(days)}
    adr_of = T.adr.to_dict(); ns, et = B.ns.to_numpy(np.int64), B.et.to_numpy(); O, Hh, Ll, C = (B[x].to_numpy(np.int64) for x in ('open', 'high', 'low', 'close'))
    k_of = np.array([dix[x] for x in td]); res = []
    for kind, s in (('CEILING', 1), ('FLOOR', -1)):
        ext = Hh if s == 1 else Ll; opp = Ll if s == 1 else Hh                 # the extreme toward the level / the side away from it
        lvl = None; lday = -1; failed = []; near = True; pk_t = None; pk_x = None; best = {}; sess_ext = {}; sess_opp = {}
        for n in range(len(ns)):
            k = k_of[n]; a = adr_of.get(pd.Timestamp(td[n]), np.nan)
            sess_ext[k] = ext[n] if k not in sess_ext else (max(sess_ext[k], ext[n]) if s == 1 else min(sess_ext[k], ext[n]))
            sess_opp[k] = opp[n] if k not in sess_opp else (min(sess_opp[k], opp[n]) if s == 1 else max(sess_opp[k], opp[n]))
            rng_now = abs(sess_ext[k] - sess_opp[k])
            if not np.isfinite(a):
                lvl = None; pk_t = None; best[k] = ext[n] if k not in best else (max(best[k], ext[n]) if s == 1 else min(best[k], ext[n])); continue
            if pk_t is not None and ns[n] - pk_t >= 60 * NS_MIN:
                lvl, lday, failed, near, pk_t = pk_x, k, [], True, None
            if lvl is None:
                lvl, lday, failed, near = ext[n], k, [], True
            elif pk_t is None and k - lday > 5:
                cands = [(best[q], q) for q in range(k - 4, k) if q in best] + [(best.get(k, ext[n]) if s == 1 else best.get(k, ext[n]), k)]
                if k in best:
                    cands[-1] = ((max(best[k], ext[n]) if s == 1 else min(best[k], ext[n])), k)
                v = max(x[0] for x in cands) if s == 1 else min(x[0] for x in cands); lday = min(q for x, q in cands if x == v); lvl, failed = v, []
                near = (s * (opp[n] - (lvl - s * a / 3))) > 0
            best[k] = ext[n] if k not in best else (max(best[k], ext[n]) if s == 1 else min(best[k], ext[n]))
            through = (lambda x: x > lvl) if s == 1 else (lambda x: x < lvl)
            ev_x = None
            if pk_t is not None:
                pk_x = max(pk_x, ext[n]) if s == 1 else min(pk_x, ext[n])
                if not through(C[n]) and C[n] != lvl:
                    ev_x = pk_x
                else:
                    continue
            elif through(ext[n]):
                if not through(C[n]) and C[n] != lvl:
                    ev_x = ext[n]
                else:
                    pk_t, pk_x = ns[n], ext[n]; continue
            if ev_x is not None:
                cnt, cdays, earlier = len(failed), len(set(failed)), lday < k
                lvl, lday, failed, near, pk_t = ev_x, k, [], True, None
                if n + 1 < len(ns) and k_of[n + 1] == k:
                    ent = O[n + 1]; rk = s * (ev_x - ent) + 1
                    if rk > 0:
                        tg = max(float(rk), 0.5 * max(0.0, a - rng_now))
                        res.append(dict(kind=kind, ns_entry=int(ns[n + 1]), counted=bool(cnt >= 3 and cdays >= 2 and earlier),
                                        main=_walk2(ns, et, k_of, O, Hh, Ll, C, n + 1, -s, rk, tg), ctrl=_walk2(ns, et, k_of, O, Hh, Ll, C, n + 1, s, rk, tg)))
                continue
            if near and s * (opp[n] - lvl) <= -a / 3:
                failed.append(k); near = False
            elif not near and s * (ext[n] - lvl) >= -a / 6:
                near = True
    return res


def _walk2(ns, et, k_of, O, Hh, Ll, C, j, side, rk, tg):
    """side +1 long / -1 short in REAL prices; returns realized ticks (with the side), or None when the entry bar is already at / past the clock."""
    if 16 * 60 + 55 <= et[j] < 18 * 60:
        return None
    ent = O[j]; st, tp = ent - side * rk, ent + side * tg
    for q in range(j, len(ns)):
        if k_of[q] != k_of[j]:
            return float(side * (C[q - 1] - ent))
        if 16 * 60 + 55 <= et[q] < 18 * 60:
            return float(side * (O[q] - ent))
        lo_hit = Ll[q] <= st if side > 0 else Hh[q] >= st
        if lo_hit:
            gap = O[q] <= st if side > 0 else O[q] >= st
            return float(side * ((O[q] if gap else st) - ent))
        if (Hh[q] >= tp) if side > 0 else (Ll[q] <= tp):
            return float(side * (tp - ent))
    return float(side * (C[-1] - ent))


def compare(Z, S):
    a = {(r['kind'], r['ns_entry']): r for r in S if r['main'] is not None and r['ctrl'] is not None}
    b = {(r.kind, r.ns_entry): r for r in Z.itertuples()} if len(Z) else {}
    bad = len(set(a) ^ set(b)); bad += sum(1 for k in set(a) & set(b) if not (np.isclose(a[k]['main'], b[k].pnl_ticks) and np.isclose(a[k]['ctrl'], b[k].ctrl_ticks) and a[k]['counted'] == b[k].counted))
    return dict(first=len(b), second=len(a), only_first=len(set(b) - set(a)), only_second=len(set(a) - set(b)), mismatches=int(bad))


# ---------------------------------------------------------------- statistics
def today_adr():
    """Outcome-free: the full-session ADR20 (the rule's) and the cash-hours one, from the stored bars through the last session, per market."""
    out = {}
    for r in MARKETS:
        src = os.path.join(GC_DIR if r == 'GC' else V.STITCHED, f'stitched_1m_{r}.parquet')
        d = pd.read_parquet(src, columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2026-10-15'))]); B = L.frame(d, r)
        nxt = lambda T: float(T.rng.where(T.usable).dropna().iloc[-20:].mean() * TICK[r])   # noqa: E731
        out[r] = dict(full_adr20_pts=round(nxt(L.sessions(B, min_bars=900)), 2), cash_adr20_pts=round(nxt(L.sessions(B, mask=(B.et >= 570) & (B.et <= 959), min_bars=300)), 2), last=str(pd.to_datetime(B.trade_date).max().date()))
    return out


def ms(x, adr_pts, r):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), mean_adr=round(float(x.mean()), 4), se=round(float(x.std(ddof=1) / np.sqrt(len(x))), 4), usd=round(float(x.mean()) * adr_pts * USD_PT[r], 2),
                up=round(float((x > 0).mean()), 3)) if len(x) > 1 else dict(n=int(len(x)))


def context(Z, r, win):
    """Described only: prior-day VIX9D/VIX and VXN/VIX (rank among the prior 250 days) and the 60-minute volume before entry against the same clock's prior 20 sessions."""
    out = {}
    try:
        import nq_leads_es_vault as NL
        W = NL._iv(); idx = pd.to_datetime(Z.trade_date)
        for nm, col in (('VIX9D/VIX', 'r9'), ('VXN/VIX', 'rn')):
            s = W[col].dropna(); rk = pd.Series(L.prior_rank(s.to_numpy(), ref=250, min_ref=100), index=s.index).reindex(idx).to_numpy(); out[nm] = _thirds(Z, rk, r)
        a, b = WIN[win]; src = os.path.join(GC_DIR if r == 'GC' else V.STITCHED, f'stitched_1m_{r}.parquet')
        d = pd.read_parquet(src, columns=['volume', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(a) - pd.Timedelta(days=40)), ('trade_date', '<=', pd.Timestamp(b))])
        ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).as_unit('ns'); t_ns = ts.asi8; o = np.argsort(t_ns); t_ns = t_ns[o]
        cv = np.r_[0, np.cumsum(d.volume.to_numpy(float)[o])]; v60 = lambda t: cv[np.searchsorted(t_ns, t, 'left')] - cv[np.searchsorted(t_ns, t - 60 * NS_MIN, 'left')]   # noqa: E731
        cur = v60(Z.ns_entry.to_numpy(np.int64)); ref = []
        for t in Z.ns_entry.to_numpy(np.int64):
            past = v60(np.array([t - k * 86_400 * 10 ** 9 for k in range(1, 29)], np.int64)); past = past[past > 0][:20]
            ref.append(np.median(past) if len(past) >= 10 else np.nan)
        rv = cur / np.array(ref); out['volume 60 min vs same clock prior 20 sessions'] = _thirds(Z, pd.Series(rv).rank(pct=True).to_numpy(), r, note='ranked within the window (described only)')
    except Exception as e:
        out['error'] = repr(e)
    return out


def _thirds(Z, rk, r, note=None):
    res = {} if note is None else {'note': note}
    for nm, lo, hi in (('low', 0, 1 / 3), ('mid', 1 / 3, 2 / 3), ('top', 2 / 3, 1.01)):
        k = np.isfinite(rk) & (rk >= lo) & (rk < hi); res[nm] = ms(Z.R.to_numpy()[k], ADR_NOW[r], r)
    return res


ADR_NOW = {}


def stats(Z, r, win):
    C = Z[Z.counted]; x = C.R.to_numpy(); dts = pd.to_datetime(C.trade_date).to_numpy(); one = L.one(x, dts, HALF[win]); ex = L.one(x - C.R_ctrl.to_numpy(), dts, HALF[win])
    rng = np.random.default_rng(606); pick = rng.integers(0, 2, size=(400, len(C)))
    res = dict(market=r, window=win, n=int(len(C)), days=int(one['days']), mean_adr=round(float(one['mean']), 4), usd_today=round(float(one['mean']) * ADR_NOW[r] * USD_PT[r], 2), p_one=round(float(one['p_one']), 4),
               ci90=[round(float(v), 4) for v in one['ci90']], halves=[None if h is None else round(float(h), 4) for h in one['halves']], found_80pct=round(float(one['found_80pct']), 4), sd=round(float(x.std(ddof=1)), 4),
               excess_adr=round(float(ex['mean']), 4), excess_p=round(float(ex['p_one']), 4), ctrl=ms(C.R_ctrl, ADR_NOW[r], r), exits=C.how.value_counts().to_dict(),
               stop_pts_median=round(float(np.median(C.stop_dist)) * TICK[r], 2), stop_usd_median=round(float(np.median(C.stop_dist)) * TICK[r] * USD_PT[r], 2))
    yr = pd.to_datetime(C.trade_date).dt.year.to_numpy()
    res['described'] = {
        'ceilings (short)': ms(C.R[C.kind == 'CEILING'], ADR_NOW[r], r), 'floors (long)': ms(C.R[C.kind == 'FLOOR'], ADR_NOW[r], r),
        'cash hours': ms(C.R[C.rth], ADR_NOW[r], r), 'overnight': ms(C.R[~C.rth], ADR_NOW[r], r),
        'all failed pokes, failures 0-1 (no-failure control)': ms(Z.R[Z.n_fail <= 1], ADR_NOW[r], r), 'failures 2': ms(Z.R[Z.n_fail == 2], ADR_NOW[r], r),
        'failures 3': ms(Z.R[Z.n_fail == 3], ADR_NOW[r], r), 'failures 4+': ms(Z.R[Z.n_fail >= 4], ADR_NOW[r], r),
        'random side, same events (mean of 400 draws)': round(float(np.mean(np.where(pick == 1, x, C.R_ctrl.to_numpy()).mean(axis=1))), 4) if len(C) else None,
        'without the best 10 trades': ms(np.sort(x)[:-10], ADR_NOW[r], r) if len(x) > 30 else None, 'before cost': ms(C.pnl_ticks / C.adr, ADR_NOW[r], r),
        'by year': {int(y): [int((yr == y).sum()), round(float(x[yr == y].mean()), 4)] for y in sorted(set(yr))}}
    res['context'] = context(C, r, win)
    return res


def file_hash():
    h = hashlib.sha256()
    for f in (os.path.abspath(__file__), *(os.path.join(HERE, n) for n in ('screen_lib.py', 'other_markets_raw_move.py', 'opening_half_hour_vault.py', 'nq_leads_es_vault.py'))):
        h.update(open(f, 'rb').read())
    return h.hexdigest()


def _log(tests, win, label, ref, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{WIN[win][0]}..{WIN[win][1]} GC/NQ/ES 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/ceiling_failed_poke.py',
                         prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def read(win, look):
    from validate import holm
    ADR_NOW.update({k: v['full_adr20_pts'] for k, v in today_adr().items()}); print('today ADR20:', json.dumps(ADR_NOW), flush=True)
    res = {}
    for r in MARKETS:
        Z, B, T = run_market(r, win); cmp_ = compare(Z, second_build(B, T, r)); print(r, 'second build:', json.dumps(cmp_), flush=True)
        assert cmp_['mismatches'] == 0, 'the two builds differ: no result is computed'
        Z.to_parquet(os.path.join(OUT, f'{win}_{r}.parquet')); res[r] = stats(Z, r, win); res[r]['second'] = cmp_; del B, T
    hp = holm([res[r]['p_one'] for r in MARKETS])
    for r, p in zip(MARKETS, hp):
        res[r]['holm_p'] = round(float(p), 4)
    return dict(window=win, look=look, hash=file_hash(), at=pd.Timestamp.now().isoformat(), adr_now=dict(ADR_NOW), markets=res)


def verdict(pk, ck):
    both = all(h is not None and h > 0 for h in ck['halves'])
    if ck['mean_adr'] > 0 and ck['holm_p'] <= 0.10 and ck['excess_adr'] > 0 and both and pk['mean_adr'] > 0:
        return 'PASS'
    if ck['mean_adr'] > 0 and ck['p_one'] <= 0.10 and pk['mean_adr'] > 0:
        return 'LEAN'
    return 'NOT SHOWN'


def show(R):
    for r, x in R['markets'].items():
        print(json.dumps({k: v for k, v in x.items() if k not in ('described', 'context')}))
        for k, v in x['described'].items():
            print('  ', r, k, json.dumps(v))
        for k, v in x['context'].items():
            print('   context', r, k, json.dumps(v))


# ---------------------------------------------------------------- stages
def walks(n=30):
    """Memoryless random walks: counted trades should read about minus the cost; the second build must match."""
    per, bad = [], 0
    for sd in range(9100, 9100 + n):
        B = L.synthetic('NQ', 160, sd); T = L.sessions(B, min_bars=900); Z, _, _ = run_market('NQ', 'pick', B, T); bad += compare(Z, second_build(B, T, 'NQ'))['mismatches']
        if len(Z):
            per.append(Z.R.to_numpy())
    x = np.concatenate(per); print(f'walks {n}: {len(x)} failed pokes, mean R {x.mean():+.4f} (cost alone about {-COST_TICKS["NQ"] / np.nanmean(T.adr):+.4f}), se {x.std(ddof=1) / np.sqrt(len(x)):.4f}; second-build mismatches {bad}')


def pick():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'pick.json'); lk = os.path.join(OUT, 'look_pick.txt')
    if os.path.exists(rp):
        sys.exit('the pick window was already read: ' + rp)
    look = int(open(lk).read()) if os.path.exists(lk) else _log(3, 'pick', 'row 606 PICK read: ceiling turned back 3+ times over 2+ sessions, then a failed poke (and the floor mirror), gold / NQ / ES', 'register row 606 pick', {})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    R = read('pick', look); L.jd(R, rp); show(R)
    for r in MARKETS:                                                           # power of the CHECK read, from the PICK spread and rate (printed before the spend)
        x = R['markets'][r]; n_ck = x['n'] * 4.4 / 4.3; se = x['sd'] / np.sqrt(max(n_ck, 1)); from scipy.stats import norm
        print(f'POWER {r}: CHECK trades about {n_ck:.0f}, se {se:.4f} ADR20, finds {2.486 * se:+.4f} 80% of the time (alpha 0.10 one-sided, before Holm); chance p<=0.10 if as in PICK '
              f'{1 - norm.cdf(1.2816 - x["mean_adr"] / se):.2f}' if x['mean_adr'] > 0 else f'POWER {r}: PICK mean not above zero; CHECK se about {se:.4f}')


def check(user_go):
    rp, ck, lk, rv = (os.path.join(OUT, f) for f in ('check.json', 'pick.json', 'look_check.txt', 'review_ok.txt'))
    if os.path.exists(rp):
        sys.exit('the check window was already read: ' + rp)
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash():
        sys.exit('refused: the PICK read must have run on this exact file')
    if not os.path.exists(rv):
        sys.exit('refused: the review-only pass (hr-031) has not been recorded in ' + rv)
    look = int(open(lk).read()) if os.path.exists(lk) else _log(3, 'check', 'row 606 CHECK read (ONCE): the frozen rule on 2021-2025', 'register row 606 check', {'user_go': user_go})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    R = read('check', look); P = json.load(open(ck))
    for r in MARKETS:
        R['markets'][r]['verdict'] = verdict(P['markets'][r], R['markets'][r])
    R['user_go'] = user_go; L.jd(R, rp); show(R); print('VERDICTS:', {r: R['markets'][r]['verdict'] for r in MARKETS})


# ---------------------------------------------------------------- selftest
def _bars(path, start='2019-03-04', root='NQ'):
    """path: list of (minute_offset_from_start, o, h, l, c) in points; one trade date per 1380-minute block from 18:00 ET. Returns a screen_lib frame and sessions with a fixed ADR."""
    rows = []
    for off, o, h, l, c in path:
        day = pd.Timestamp(start) + pd.Timedelta(days=off // 1380); t = (day - pd.Timedelta(days=1)).replace(hour=18).tz_localize('America/New_York') + pd.Timedelta(minutes=off % 1380)
        rows.append(dict(ts=t.tz_convert('UTC'), contract='SYN', open=o, high=h, low=l, close=c, trade_date=day))
    d = pd.DataFrame(rows).set_index('ts'); B = L.frame(d, root)
    T = pd.DataFrame({'adr': 60.0 / TICK[root], 'usable': True}, index=pd.Index(sorted(pd.to_datetime(B.trade_date).unique()), name='trade_date'))
    return B, T


def _flat(day, a, b, px):
    return [(day * 1380 + m, px, px + 0.25, px - 0.25, px) for m in range(a, b)]


def selftest():
    # ADR 60 points: band w = 10, a failure needs a drop to H - 20. Ceiling 100 made day 0; failures day 0, day 1, day 1; poke day 2 at 15:00 ET (minute 1260), back under at 15:05.
    p = _flat(0, 0, 10, 90.0) + [(10, 90, 100, 90, 99)] + _flat(0, 11, 40, 78.0) + _flat(0, 40, 60, 95.0) + _flat(0, 60, 90, 78.0)
    p += _flat(1, 0, 30, 95.0) + _flat(1, 30, 60, 78.0) + _flat(1, 60, 90, 96.0) + _flat(1, 90, 120, 78.0) + _flat(2, 0, 1260, 90.0)
    p += [(2 * 1380 + 1260, 95, 104, 95, 103)] + _flat(2, 1261, 1265, 102.0) + [(2 * 1380 + 1265, 102, 102.5, 98, 99)] + _flat(2, 1266, 1380, 92.0)
    B, T = _bars(p); A = arrays(B, T); ev = engine(A)
    cnt = [e for e in ev if e['n_fail'] >= 3]; assert len(cnt) == 1 and cnt[0]['n_fail'] == 4 and cnt[0]['fail_days'] == 2 and cnt[0]['poke_hi'] == 104 / 0.25, ev   # 1 four turn-backs over two days, poke high 104
    Z = pd.DataFrame(trades(A, ev, 'NQ', False)); z = Z[Z.counted].iloc[0]
    assert z.side == 'SHORT' and z.stop_dist == (104 / 0.25 + 1) - 92 / 0.25 and z.how == 'CLOCK' and z.pnl_ticks == 0                                                  # 2 entry 92 at the next open, stop one tick over 104, flat to the clock
    q = _flat(0, 0, 10, 90.0) + [(10, 90, 100, 90, 99)] + _flat(0, 11, 40, 78.0) + _flat(1, 0, 30, 95.0) + _flat(1, 30, 60, 78.0) + _flat(1, 60, 90, 96.0) + _flat(1, 90, 120, 78.0)
    q += [(1 * 1380 + 200, 95, 104, 95, 103)] + _flat(1, 201, 300, 103.0) + _flat(1, 300, 330, 101.0)
    B2, T2 = _bars(q); e2 = engine(arrays(B2, T2)); assert not any(e['n_fail'] >= 3 for e in e2)                                                                     # 3 a poke that holds 60 minutes = breakout, no event
    r = _flat(0, 0, 10, 90.0) + [(10, 90, 100, 90, 99)] + _flat(0, 11, 40, 78.0) + _flat(0, 40, 60, 95.0) + _flat(0, 60, 90, 78.0) + _flat(0, 90, 120, 95.0) + _flat(0, 120, 150, 78.0)
    r += [(200, 95, 104, 95, 99)] + _flat(0, 201, 300, 92.0)
    B3, T3 = _bars(r); Z3 = pd.DataFrame(trades(arrays(B3, T3), engine(arrays(B3, T3)), 'NQ', False)); Z3 = Z3[Z3.n_fail >= 3].reset_index(drop=True); assert len(Z3) == 1 and not Z3.counted[0] and Z3.fail_days[0] == 1   # 4 failures on one session only: not counted
    Bf = B.copy(); Bf[['open', 'close']] = 2000 - Bf[['open', 'close']]; Bf['high'], Bf['low'] = 2000 - B['low'], 2000 - B['high']                                        # 5 the floor mirror: same event, a LONG, same P&L
    Zf = pd.DataFrame(trades(arrays(Bf, T, True), engine(arrays(Bf, T, True)), 'NQ', True)); zf = Zf[Zf.counted].iloc[0]; assert zf.side == 'LONG' and zf.pnl_ticks == z.pnl_ticks and zf.stop_dist == z.stop_dist
    A4 = dict(ns=np.arange(5) * NS_MIN, et=np.array([600, 601, 602, 603, 604]), d=np.zeros(5, int), o=np.array([100, 100, 130, 100, 100]), h=np.array([101, 101, 131, 101, 101]), l=np.array([99, 99, 129, 99, 99]), c=np.array([100, 100, 130, 100, 100]))
    assert simulate(A4, 0, -1, 20, 50) == (100, 130, 'STOP')                                                                                                       # 6 a stop gapped through fills at the open
    A5 = dict(A4, o=np.array([100, 100, 100, 100, 100]), h=np.array([101, 101, 125, 101, 101]), l=np.array([99, 99, 40, 99, 99]))
    assert simulate(A5, 0, -1, 20, 50) == (100, 120, 'STOP')                                                                                                       # 7 a bar touching both = the stop
    A6 = dict(A4, o=np.full(5, 100), h=np.full(5, 101), l=np.full(5, 99), c=np.full(5, 100), et=np.array([1010, 1011, 1013, 1015, 1016]))
    assert simulate(A6, 0, -1, 20, 50) == (100, 100, 'CLOCK')                                                                                                       # 8 out at the 16:55 open
    for BB, TT in ((B, T), (B2, T2), (B3, T3)):
        Zx, _, _ = run_market('NQ', 'pick', BB, TT); assert compare(Zx, second_build(BB, TT, 'NQ'))['mismatches'] == 0                                         # 9 the second build agrees
    print('selftest: 9 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'check':
        check(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    elif st == 'walks':
        walks(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    else:
        {'selftest': selftest, 'pick': pick}[st]()
