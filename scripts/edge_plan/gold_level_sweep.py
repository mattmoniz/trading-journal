"""Register row 607 (family gold_level_sweep_20261216; plan docs/GOLD_LEVEL_SWEEP_PREREG_20261216.md). The user 2026-12-16: "can we test more structure setups? ... liquidity
sweeps / failed breakouts around prior highs and lows ... on Gold"; the 10-point checklist was shown first, the user: "Yes".
GOLD SWEEPS OF PRIOR HIGHS / LOWS THAT CLOSE BACK INSIDE WITHIN 60 MINUTES: trade against the sweep. Five level families (PD, ON, PW, PM, SWING), each its own test.
Stages: selftest | walks [n] | parity (2026-11-02..12-16, events only) | pick (2009-01-02..2016-09-08 + 2016-09-09..2020-12-31 beside; logs a look)
        | check --user-go "<words>" (2021-01-04..2025-05-16, ONCE; needs the pick read, a stored review flag)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gold_level_sweep.py <stage>"""
import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from numba import njit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402
import ceiling_failed_poke as CF  # noqa: E402  (row 606: its context splits, ms() and today_adr() are reused, hr-022 / cv-079)

V = L.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'gold_level_sweep')
FAMILY = CLAIM = 'gold_level_sweep_20261216'
PREREG = 'docs/GOLD_LEVEL_SWEEP_PREREG_20261216.md'
WIN = {'pick': ('2009-01-02', '2016-09-08'), 'beside': ('2016-09-09', '2020-12-31'), 'check': ('2021-01-04', '2025-05-16'), 'parity': ('2026-11-02', '2026-12-16')}
HALF = {'pick': '2013-01-01', 'beside': '2019-01-01', 'check': '2023-01-01'}
FAMS = ('PD', 'ON', 'PW', 'PM', 'SWING')
TICK, USD_PT, COST = 0.1, 10.0, 4                                                # MGC: $10 a point, 4 ticks a round trip
BAND, FRAC, POKE_MIN, MAX_AGE, BUF, SHIFT = 1 / 6, 60, 60, 5, 0.05, 0.15
EXIT_ET, ON_END, PIT = 16 * 60 + 55, 3 * 60, (8 * 60 + 20, 13 * 60 + 29)
NS_MIN = L.MIN
GC_DIR = CF.GC_DIR
L.TICK.setdefault('GC', TICK)


# ---------------------------------------------------------------- data (prices in integer ticks)
def load(win, root='GC'):
    a, b = WIN[win]
    if win != 'parity':
        assert pd.Timestamp(b) <= pd.Timestamp('2025-05-16'), 'nothing after 2025-05-16'
    lo = pd.Timestamp(a) - pd.Timedelta(days=45)                                  # warm-up: ADR20 and the prior month; events only from the window start
    d = pd.read_parquet(os.path.join(GC_DIR, 'stitched_1m_GC.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                        filters=[('trade_date', '>=', lo), ('trade_date', '<=', pd.Timestamp(b))])
    cal = pd.read_parquet(os.path.join(GC_DIR, 'roll_GC.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    B = L.frame(d, root); B = B[~B.trade_date.isin(thin)].reset_index(drop=True)
    return B, L.sessions(B, mask=None, min_bars=900)


def arrays(B, T, flip=False):
    """flip=True turns the series upside down (the lows): high' = -low, low' = -high; every level rule is then written for highs only."""
    td = pd.to_datetime(B.trade_date); days = pd.Index(sorted(td.unique())); d = days.get_indexer(td)
    o, h, l, c = (B[x].to_numpy(np.int64) for x in ('open', 'high', 'low', 'close'))
    if flip:
        o, h, l, c = -o, -l, -h, -c
    first = np.r_[0, np.flatnonzero(np.diff(d)) + 1]; last = np.r_[first[1:] - 1, len(d) - 1]
    cid = pd.factorize(B.contract)[0].astype(np.int64); chg = np.flatnonzero(np.diff(cid)) + 1                # bar indices where the contract changes
    return dict(ns=B.ns.to_numpy(np.int64), et=B.et.to_numpy(np.int64), d=d.astype(np.int64), adr=T.adr.reindex(days).to_numpy(float)[d], o=o, h=h, l=l, c=c,
                days=days, first=first, last=last, cid=cid, chg=chg, flip=flip)


def _cut(A, i, end):
    """The last bar <= end before the contract changes after bar i (a level dies at a roll)."""
    k = np.searchsorted(A['chg'], i, 'right')
    return min(end, A['chg'][k] - 1) if k < len(A['chg']) else end


# ---------------------------------------------------------------- engine 1 (the rule): levels as (family, L, count_start, watch_start, end, made_session)
def levels(A):
    h, et, cid, first, last, days = A['h'], A['et'], A['cid'], A['first'], A['last'], A['days']; nb = last - first + 1; out = []
    smax = np.maximum.reduceat(h, first); single = np.array([cid[f] == cid[e] for f, e in zip(first, last)])
    for s in range(1, len(first)):                                                # PD
        p = s - 1
        if nb[p] >= 900 and single[p] and cid[first[p]] == cid[first[s]] and (days[s] - days[p]).days <= 4:
            out.append(('PD', int(smax[p]), first[s], first[s], _cut(A, first[s], last[s]), p))
    for s in range(len(first)):                                                   # ON
        seg = np.arange(first[s], last[s] + 1); on = seg[(et[seg] >= 18 * 60) | (et[seg] < ON_END)]; wa = seg[(et[seg] >= ON_END) & (et[seg] < EXIT_ET)]
        if len(on) >= 300 and len(wa) and cid[on[0]] == cid[on[-1]]:
            out.append(('ON', int(h[on].max()), wa[0], wa[0], _cut(A, wa[0], last[s]), s))
    for fam, key, need in (('PW', np.array([(x - pd.Timedelta(days=x.weekday())).toordinal() for x in days]), 3), ('PM', np.array([x.year * 12 + x.month for x in days]), 12)):
        step = 7 if fam == 'PW' else 1; ks = sorted(set(key))
        for k in ks:
            cur = np.flatnonzero(key == k); prv = np.flatnonzero(key == k - step)
            if not len(prv) or (nb[prv] >= 900).sum() < need or len({cid[first[q]] for q in prv} | {cid[last[q]] for q in prv}) != 1 or cid[first[prv[0]]] != cid[first[cur[0]]]:
                continue
            ws = first[cur[0]]; out.append((fam, int(smax[prv].max()), ws, ws, _cut(A, ws, last[cur[-1]]), int(prv[-1])))
    hs = pd.Series(h, dtype=float); pm = hs.shift(1).rolling(FRAC).max().to_numpy(); nm = hs[::-1].shift(1).rolling(FRAC).max()[::-1].to_numpy()   # SWING
    for i in np.flatnonzero((h > pm) & (h >= nm)):
        s = A['d'][i]; end = last[min(s + MAX_AGE, len(last) - 1)]; end = _cut(A, i, end); ws = i + FRAC + 1
        if ws <= end:
            out.append(('SWING', int(h[i]), i, ws, end, s))
    return out


@njit(cache=False)
def _walk(o, h, l, c, ns, d, adr, lv, cs, ws, end, band, poke_ns):
    """One level: (status 0 not fresh / 1 sweep / 2 breakout / 3 never poked, poke bar, close-back bar, sweep extreme, turn-backs, their sessions)."""
    if o[ws] >= lv:
        return 0, -1, -1, 0, 0, 0
    armed = True; ntb = 0; nsess = 0; last = -1
    for q in range(cs, end + 1):
        if q >= ws and h[q] > lv:
            ext = h[q]; t0 = ns[q]
            for r in range(q, end + 1):
                if ns[r] - t0 >= poke_ns:
                    return 2, q, -1, ext, ntb, nsess
                if h[r] > ext:
                    ext = h[r]
                if c[r] < lv:
                    return 1, q, r, ext, ntb, nsess
            return 2, q, -1, ext, ntb, nsess
        a = adr[q]
        if a == a:
            w = a * band
            if armed:
                if l[q] <= lv - w:
                    ntb += 1; armed = False
                    if d[q] != last:
                        nsess += 1; last = d[q]
            elif h[q] >= lv - 0.5 * w:
                armed = True
    return 3, -1, -1, 0, ntb, nsess


@njit(cache=False)
def _sim(o, h, l, c, et, d, cid, i, side, sd, td, hold, exit_et):
    """Enter at the open of bar i+1 (same session, before the clock); side -1 short / +1 long in the given series; out at the 16:55 open of session d[i]+hold, at a roll
    or a session gap the last close. (entry, exit, how 0 session end / 1 clock / 2 stop / 3 target / 4 data end / -1 no trade). Both touched = stop; a gap fills at the open."""
    j = i + 1; n = len(o)
    if j >= n or d[j] != d[i] or (et[j] >= exit_et and et[j] < 1080):
        return 0.0, 0.0, -1
    e = o[j]; stop = e - side * sd; tgt = e + side * td; dend = d[i] + hold
    for k in range(j, n):
        if d[k] > dend or cid[k] != cid[j]:
            return float(e), float(c[k - 1]), 0
        if d[k] == dend and et[k] >= exit_et and et[k] < 1080:
            return float(e), float(o[k]), 1
        if side > 0:
            adv = l[k] <= stop; fav = h[k] >= tgt
        else:
            adv = h[k] >= stop; fav = l[k] <= tgt
        if adv:
            gap = (o[k] <= stop) if side > 0 else (o[k] >= stop)
            return float(e), float(o[k] if gap else stop), 2
        if fav:
            return float(e), float(tgt), 3
    return float(e), float(c[n - 1]), 4


HOW = {0: 'SESSION_END', 1: 'CLOCK', 2: 'STOP', 3: 'TARGET', 4: 'DATA_END'}


def events(A, start_ns):
    """Every level (and its two shifted copies) walked; one event per family / real-or-shifted / bar (most turn-backs, then the higher level)."""
    o, h, l, c, ns, d, adr = A['o'], A['h'], A['l'], A['c'], A['ns'], A['d'], A['adr']; best = {}
    for fam, lv, cs, ws, end, made in levels(A):
        a0 = adr[ws]; sh = int(round(SHIFT * a0)) if np.isfinite(a0) else None
        for shift, L0 in ((0, lv),) + (((1, lv + sh), (-1, lv - sh)) if sh else ()):
            st, j, k, ext, ntb, nsess = _walk(o, h, l, c, ns, d, adr, L0, cs, ws, end, BAND, POKE_MIN * NS_MIN)
            if st != 1 or ns[k] < start_ns:
                continue
            key = (fam, shift != 0, k); cand = dict(fam=fam, placebo=shift != 0, k=int(k), lv=int(L0), ext=int(ext), ntb=int(ntb), nsess=int(nsess), made=int(made))
            if key not in best or (ntb, L0) > (best[key]['ntb'], best[key]['lv']):
                best[key] = cand
    return list(best.values())


def trades(A, evs):
    o, h, l, c, et, d, cid, adr = A['o'], A['h'], A['l'], A['c'], A['et'], A['d'], A['cid'], A['adr']; rows = []; first = A['first']
    for ev in evs:
        k = ev['k']; a = adr[k]
        if not np.isfinite(a) or k + 1 >= len(o) or d[k + 1] != d[k]:
            continue
        e = o[k + 1]; sd = int(ev['ext'] + math.ceil(BUF * a) - e)
        if sd <= 0:
            continue
        f = first[d[k]]; rng = h[f:k + 1].max() - l[f:k + 1].min(); td = max(float(sd), 0.5 * max(0.0, a - rng))
        m = _sim(o, h, l, c, et, d, cid, k, -1, sd, td, 0, EXIT_ET)
        if m[2] < 0:
            continue
        x = _sim(o, h, l, c, et, d, cid, k, 1, sd, td, 0, EXIT_ET); hd = _sim(o, h, l, c, et, d, cid, k, -1, sd, td, 1, EXIT_ET); sg = -1 if A['flip'] else 1
        rows.append(dict(fam=ev['fam'], placebo=ev['placebo'], side='LONG' if A['flip'] else 'SHORT', level=sg * ev['lv'] * TICK, ns_entry=int(A['ns'][k + 1]), et=int(et[k + 1]),
                         trade_date=A['days'][d[k]], adr=float(a), stop_dist=sd, tgt_dist=td, pnl_ticks=m[0] - m[1], how=HOW[m[2]], ctrl_ticks=x[1] - x[0], hold_ticks=hd[0] - hd[1],
                         ntb=ev['ntb'], nsess=ev['nsess'], depth=(ev['ext'] - ev['lv']) / a,
                         counted=bool(ev['fam'] != 'SWING' or (ev['ntb'] >= 3 and ev['nsess'] >= 2 and ev['made'] < d[k]))))
    return rows


def run(B, T, start):
    s_ns = int(pd.Timestamp(start).tz_localize('America/New_York').value) - 6 * 3600 * 10 ** 9     # the session of `start` opens 18:00 the evening before
    rows = []
    for flip in (False, True):
        A = arrays(B, T, flip); rows += trades(A, events(A, s_ns))
    Z = pd.DataFrame(rows)
    if len(Z):
        Z = Z[pd.to_datetime(Z.trade_date) >= pd.Timestamp(start)].reset_index(drop=True)
        Z['R'] = (Z.pnl_ticks - COST) / Z.adr; Z['R_ctrl'] = (Z.ctrl_ticks - COST) / Z.adr; Z['R_hold'] = (Z.hold_ticks - COST) / Z.adr
        Z['pit'] = (Z.et >= PIT[0]) & (Z.et <= PIT[1])
    return Z


# ---------------------------------------------------------------- engine 2 (the second build: shares no code with levels / _walk / _sim / events / trades; lows coded natively)
def second_build(B, T, start):
    n = len(B); NS, ET = B.ns.to_numpy(np.int64), B.et.to_numpy(np.int64); O, H, Lo, C = (B[x].to_numpy(np.int64) for x in ('open', 'high', 'low', 'close'))
    td = pd.to_datetime(B.trade_date).to_numpy(); D = np.unique(td); sid = np.searchsorted(D, td); CID = pd.factorize(B.contract)[0]
    ADRB = pd.Series(T.adr).reindex(pd.DatetimeIndex(D)).to_numpy(float)[sid]
    nxt = np.empty(n, np.int64); cur = n
    for i in range(n - 1, -1, -1):
        nxt[i] = cur
        if i > 0 and CID[i] != CID[i - 1]:
            cur = i
    S = pd.DataFrame({'sid': sid, 'i': np.arange(n), 'h': H, 'l': Lo, 'c': CID}).groupby('sid').agg(f=('i', 'min'), e=('i', 'max'), hi=('h', 'max'), lo=('l', 'min'),
                                                                                                  c0=('c', 'first'), c1=('c', 'last'), nb=('i', 'size'))
    lv = []                                                                       # (family, level, is_high, count_start, watch_start, end, made_sid)

    def add(fam, hi_px, lo_px, cs, ws, end, made):
        lv.append((fam, hi_px, True, cs, ws, end, made)); lv.append((fam, lo_px, False, cs, ws, end, made))
    for s in range(1, len(S)):
        p = S.iloc[s - 1]; q = S.iloc[s]
        if p.nb >= 900 and p.c0 == p.c1 and p.c0 == q.c0 and (pd.Timestamp(D[s]) - pd.Timestamp(D[s - 1])).days <= 4:
            add('PD', int(p.hi), int(p.lo), int(q.f), int(q.f), int(min(q.e, nxt[q.f] - 1)), s - 1)
    onm = (ET >= 1080) | (ET < ON_END); G = pd.DataFrame({'sid': sid[onm], 'h': H[onm], 'l': Lo[onm], 'c': CID[onm]}).groupby('sid').agg(n=('h', 'size'), hi=('h', 'max'), lo=('l', 'min'), c0=('c', 'first'), c1=('c', 'last'))
    wm = (ET >= ON_END) & (ET < EXIT_ET); W0 = pd.Series(np.flatnonzero(wm)).groupby(sid[wm]).min()
    for s, g in G.iterrows():
        if g.n >= 300 and g.c0 == g.c1 and s in W0.index:
            ws = int(W0[s]); add('ON', int(g.hi), int(g.lo), ws, ws, int(min(S.e[s], nxt[ws] - 1)), int(s))
    for fam, per, need in (('PW', 'W-SUN', 3), ('PM', 'M', 12)):
        P = pd.DatetimeIndex(D).to_period(per); S2 = S.assign(per=P, big=S.nb >= 900)
        A2 = S2.groupby('per').agg(hi=('hi', 'max'), lo=('lo', 'min'), big=('big', 'sum'), f=('f', 'min'), e=('e', 'max'), last_sid=('nb', lambda x: x.index.max()))
        cs_ = S2.groupby('per').apply(lambda x: set(x.c0) | set(x.c1), include_groups=False); first_c = S2.groupby('per').c0.first()
        for p_ in A2.index:
            pr = p_ - 1
            if pr in A2.index and A2.big[pr] >= need and len(cs_[pr]) == 1 and next(iter(cs_[pr])) == first_c[p_]:
                ws = int(A2.f[p_]); add(fam, int(A2.hi[pr]), int(A2.lo[pr]), ws, ws, int(min(A2.e[p_], nxt[ws] - 1)), int(A2.last_sid[pr]))
    from numpy.lib.stride_tricks import sliding_window_view as swv
    mxh, mnl = swv(H, FRAC).max(1), swv(Lo, FRAC).min(1)
    for i in range(FRAC, n - FRAC):
        isH, isL = H[i] > mxh[i - FRAC] and H[i] >= mxh[i + 1], Lo[i] < mnl[i - FRAC] and Lo[i] <= mnl[i + 1]
        if isH or isL:
            end = int(min(S.e.iloc[min(sid[i] + MAX_AGE, len(S) - 1)], nxt[i] - 1))
            if i + FRAC + 1 <= end:
                if isH:
                    lv.append(('SWING', int(H[i]), True, i, i + FRAC + 1, end, int(sid[i])))
                if isL:
                    lv.append(('SWING', int(Lo[i]), False, i, i + FRAC + 1, end, int(sid[i])))

    def walk(L0, hi, cs, ws, end):
        if (O[ws] >= L0) if hi else (O[ws] <= L0):
            return None
        pk = np.flatnonzero(H[ws:end + 1] > L0 if hi else Lo[ws:end + 1] < L0)
        if not len(pk):
            return None
        j = ws + pk[0]; lim = min(end + 1, j + int(np.searchsorted(NS[j:end + 1], NS[j] + POKE_MIN * NS_MIN, 'left')))
        back = np.flatnonzero(C[j:lim] < L0 if hi else C[j:lim] > L0)
        if not len(back):
            return None
        k = j + back[0]; ext = H[j:k + 1].max() if hi else Lo[j:k + 1].min(); w = ADRB[cs:j] * BAND
        tb = (Lo[cs:j] <= L0 - w) if hi else (H[cs:j] >= L0 + w); arm = (H[cs:j] >= L0 - 0.5 * w) if hi else (Lo[cs:j] <= L0 + 0.5 * w)
        armed, cnt, ss = True, 0, set()
        for q in np.flatnonzero(tb | arm):
            if armed and tb[q]:
                cnt += 1; armed = False; ss.add(int(sid[cs + q]))
            elif not armed and arm[q]:
                armed = True
        return int(k), int(ext), cnt, len(ss)

    t0 = np.searchsorted(D, np.datetime64(pd.Timestamp(start))); best = {}
    for fam, L0, hi, cs, ws, end, made in lv:
        a0 = ADRB[ws]; sh = int(round(SHIFT * a0)) if np.isfinite(a0) else 0
        for plc, Lx in ((False, L0),) + (((True, L0 + sh), (True, L0 - sh)) if sh else ()):
            r = walk(Lx, hi, cs, ws, end)
            if r is None or sid[r[0]] < t0:
                continue
            key = (fam, plc, hi, r[0]); rank = (r[2], Lx if hi else -Lx)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, dict(fam=fam, placebo=plc, hi=hi, k=r[0], lv=Lx, ext=r[1], ntb=r[2], nsess=r[3], made=made))

    def exit2(k, side, sd, tg, hold):
        j = k + 1
        if j >= n or sid[j] != sid[k] or (EXIT_ET <= ET[j] < 1080):
            return None
        ent = O[j]; st, tp = ent - side * sd, ent + side * tg; dend = sid[k] + hold
        lim = min(int(np.searchsorted(sid, dend, 'right')), int(nxt[j]), n); seg = np.arange(j, lim)
        ck = seg[(sid[seg] == dend) & (ET[seg] >= EXIT_ET) & (ET[seg] < 1080)]; stp = ck[0] if len(ck) else lim
        adv = np.flatnonzero(Lo[j:stp] <= st if side > 0 else H[j:stp] >= st); fav = np.flatnonzero(H[j:stp] >= tp if side > 0 else Lo[j:stp] <= tp)
        if len(adv) and (not len(fav) or adv[0] <= fav[0]):
            q = j + adv[0]; x = O[q] if ((O[q] <= st) if side > 0 else (O[q] >= st)) else st
        elif len(fav):
            x = tp
        elif len(ck):
            x = O[ck[0]]
        else:
            x = C[lim - 1]
        return float(side * (x - ent))

    out = []
    for _, ev in best.values():
        k = ev['k']; a = ADRB[k]
        if not np.isfinite(a) or k + 1 >= n or sid[k + 1] != sid[k]:
            continue
        ent = O[k + 1]; sd = int(ev['ext'] + math.ceil(BUF * a) - ent) if ev['hi'] else int(ent - (ev['ext'] - math.ceil(BUF * a)))
        if sd <= 0:
            continue
        f = S.f[sid[k]]; tg = max(float(sd), 0.5 * max(0.0, a - (H[f:k + 1].max() - Lo[f:k + 1].min()))); side = -1 if ev['hi'] else 1
        m = exit2(k, side, sd, tg, 0)
        if m is None:
            continue
        out.append(dict(fam=ev['fam'], placebo=ev['placebo'], side='SHORT' if ev['hi'] else 'LONG', ns_entry=int(NS[k + 1]), main=m, ctrl=exit2(k, -side, sd, tg, 0),
                        hold=exit2(k, side, sd, tg, 1), ntb=ev['ntb'], counted=bool(ev['fam'] != 'SWING' or (ev['ntb'] >= 3 and ev['nsess'] >= 2 and ev['made'] < sid[k]))))
    return out


def compare(Z, S):
    a = {(r['fam'], r['placebo'], r['side'], r['ns_entry']): r for r in S}
    b = {(r.fam, r.placebo, r.side, r.ns_entry): r for r in Z.itertuples()} if len(Z) else {}
    both = set(a) & set(b)
    bad = [k for k in both if not (np.isclose(a[k]['main'], b[k].pnl_ticks) and np.isclose(a[k]['ctrl'], b[k].ctrl_ticks) and np.isclose(a[k]['hold'], b[k].hold_ticks)
                                   and a[k]['counted'] == b[k].counted and a[k]['ntb'] == b[k].ntb)]
    return dict(first=len(b), second=len(a), only_first=len(set(b) - set(a)), only_second=len(set(a) - set(b)), mismatches=int(len(set(a) ^ set(b)) + len(bad)),
                example=[str(x) for x in (sorted(set(a) ^ set(b)) + bad)[:3]])


# ---------------------------------------------------------------- statistics
def ms(x, adr):
    return CF.ms(x, adr, 'GC')


def fam_stats(Z, fam, win, adr):
    F = Z[(Z.fam == fam) & ~Z.placebo]; R = F[F.counted]; P = Z[(Z.fam == fam) & Z.placebo & Z.counted]
    if len(R) < 10:
        return dict(family=fam, window=win, n=int(len(R)), mean_adr=float(R.R.mean()) if len(R) else None, note='fewer than 10 counted trades: no test')
    x = R.R.to_numpy(); dts = pd.to_datetime(R.trade_date).to_numpy(); one = L.one(x, dts, HALF[win]); ex = L.one(x - R.R_ctrl.to_numpy(), dts, HALF[win])
    pl = L.diff_boot(x, dts, P.R.to_numpy(), pd.to_datetime(P.trade_date).to_numpy()) if len(P) >= 10 else None
    q = R.depth.quantile([1 / 3, 2 / 3]).to_numpy(); pick = np.random.default_rng(607).integers(0, 2, size=(400, len(R))); yr = pd.to_datetime(R.trade_date).dt.year.to_numpy()
    res = dict(family=fam, window=win, n=int(len(R)), days=int(one['days']), per_year=round(len(R) / max(1e-9, (pd.Timestamp(WIN[win][1]) - pd.Timestamp(WIN[win][0])).days / 365.25), 1),
               mean_adr=round(float(one['mean']), 4), usd_today=round(float(one['mean']) * adr * USD_PT, 2), p_one=round(float(one['p_one']), 4), ci90=[round(float(v), 4) for v in one['ci90']],
               halves=[None if h is None else round(float(h), 4) for h in one['halves']], found_80pct=round(float(one['found_80pct']), 4), sd=round(float(x.std(ddof=1)), 4),
               excess_adr=round(float(ex['mean']), 4), excess_p=round(float(ex['p_one']), 4), continuation=ms(R.R_ctrl, adr),
               shifted=dict(ms(P.R, adr), real_minus_shifted=round(pl[2], 4), p=round(pl[0], 4), ci90=[round(v, 4) for v in pl[1]]) if pl else dict(n=int(len(P))),
               exits=R.how.value_counts().to_dict(), stop_pts_median=round(float(np.median(R.stop_dist)) * TICK, 2), stop_usd_median=round(float(np.median(R.stop_dist)) * TICK * USD_PT, 2))
    res['described'] = {
        'highs swept (short)': ms(R.R[R.side == 'SHORT'], adr), 'lows swept (long)': ms(R.R[R.side == 'LONG'], adr),
        'pit hours 08:20-13:29 entries': ms(R.R[R.pit], adr), 'outside pit hours': ms(R.R[~R.pit], adr),
        'shallow sweep (depth third 1)': ms(R.R[R.depth <= q[0]], adr), 'depth third 2': ms(R.R[(R.depth > q[0]) & (R.depth <= q[1])], adr), 'deep sweep (third 3)': ms(R.R[R.depth > q[1]], adr),
        'turn-backs 0 (all sweeps of the family)': ms(F.R[F.ntb == 0], adr), 'turn-backs 1-2': ms(F.R[F.ntb.between(1, 2)], adr), 'turn-backs 3+': ms(F.R[F.ntb >= 3], adr),
        'random side, same events (mean of 400 draws)': round(float(np.where(pick == 1, x, R.R_ctrl.to_numpy()).mean(axis=1).mean()), 4),
        'held into the next session (same stop / target)': ms(R.R_hold, adr), 'without the best 10 trades': ms(np.sort(x)[:-10], adr) if len(x) > 30 else None,
        'before cost': ms(R.pnl_ticks / R.adr, adr), 'by year': {int(y): [int((yr == y).sum()), round(float(x[yr == y].mean()), 4)] for y in sorted(set(yr))}}
    res['context'] = CF.context(R, 'GC', win)
    return res


def file_hash():
    h = hashlib.sha256()
    for f in (os.path.abspath(__file__), *(os.path.join(HERE, n) for n in ('screen_lib.py', 'ceiling_failed_poke.py', 'other_markets_raw_move.py', 'opening_half_hour_vault.py', 'nq_leads_es_vault.py'))):
        h.update(open(f, 'rb').read())
    return h.hexdigest()


def _log(tests, label, ref, window, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/gold_level_sweep.py', prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def read(win, adr):
    from validate import holm
    CF.WIN = dict(CF.WIN, **WIN); CF.ADR_NOW['GC'] = adr                           # row 606's context() reads its own window table: point it at this row's windows (this process only)
    B, T = load(win); Z = run(B, T, WIN[win][0]); cmp_ = compare(Z, second_build(B, T, WIN[win][0])); print(win, 'second build:', json.dumps(cmp_), flush=True)
    assert cmp_['mismatches'] == 0, 'the two builds differ: no result is computed'
    Z.to_parquet(os.path.join(OUT, f'{win}_trades.parquet')); res = {f: fam_stats(Z, f, win, adr) for f in FAMS}
    ps = [res[f].get('p_one', 1.0) for f in FAMS]
    for f, p in zip(FAMS, holm(ps)):
        res[f]['holm_p'] = round(float(p), 4)
    return dict(window=win, second=cmp_, families=res)


def verdict(pk, ck):
    if 'p_one' not in ck or 'p_one' not in pk:
        return 'NOT SHOWN'
    both = all(h is not None and h > 0 for h in ck['halves']); sh = ck['shifted'].get('real_minus_shifted')
    if ck['mean_adr'] > 0 and ck['holm_p'] <= 0.10 and ck['excess_adr'] > 0 and sh is not None and sh > 0 and both and pk['mean_adr'] > 0:
        return 'PASS'
    if ck['mean_adr'] > 0 and ck['p_one'] <= 0.10 and pk['mean_adr'] > 0:
        return 'LEAN'
    return 'NOT SHOWN'


def show(R):
    for f, x in R['families'].items():
        print(json.dumps({k: v for k, v in x.items() if k not in ('described', 'context')}))
        for k, v in x.get('described', {}).items():
            print('  ', f, k, json.dumps(v))
        for k, v in x.get('context', {}).items():
            print('   context', f, k, json.dumps(v))


# ---------------------------------------------------------------- stages
def parity():
    """Events only (no price after any entry is computed): must find the user's 12-15 sweep of 3739.7 in the SWING family, counted."""
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look_parity.txt')
    look = int(open(lk).read()) if os.path.exists(lk) else _log(0, 'row 607 PARITY: the swing family on the user 12-14/15 gold example, events only, no outcomes', 'register row 607 parity',
                                                                 '2026-11-02..2026-12-16 GC 1-min bars (events only)', {})
    open(lk, 'w').write(str(look)); print('look', look)
    B, T = load('parity'); s_ns = int(pd.Timestamp('2026-12-14').tz_localize('America/New_York').value) - 6 * 3600 * 10 ** 9; hit = False
    for flip in (False, True):
        A = arrays(B, T, flip); sg = -1 if flip else 1
        for ev in sorted(events(A, s_ns), key=lambda e: e['k']):
            if ev['placebo']:
                continue
            k = ev['k']; t = pd.Timestamp(int(A['ns'][k]), tz='UTC').tz_convert('America/New_York'); cnt = ev['fam'] != 'SWING' or (ev['ntb'] >= 3 and ev['nsess'] >= 2 and ev['made'] < A['d'][k])
            print(f"{ev['fam']:5s} {'low ' if flip else 'high'} level {sg * ev['lv'] * TICK:8.1f} close-back bar {t:%m-%d %H:%M} sweep extreme {sg * ev['ext'] * TICK:8.1f} turn-backs {ev['ntb']} on {ev['nsess']} sessions counted {cnt}")
            hit |= (ev['fam'] == 'SWING' and not flip and abs(ev['lv'] * TICK - 3739.7) < 0.05 and f'{t:%m-%d %H:%M}' == '12-15 13:29' and cnt)
    print('PARITY', 'PASS: the user example is found and counted' if hit else 'FAIL: the user example is not found as a counted SWING event')


def walks(n=20):
    """Memoryless random walks: every family reads about minus the cost; the second build must match."""
    per, bad, adrs = {f: [] for f in FAMS}, 0, []
    for sd in range(9200, 9200 + n):  # seeds 9200.. (12 run first; 40 to settle the PM read)
        B = L.synthetic('NQ', 160, sd); T = L.sessions(B, min_bars=900); st = str((pd.to_datetime(B.trade_date).min() + pd.Timedelta(days=35)).date())
        Z = run(B, T, st); bad += compare(Z, second_build(B, T, st))['mismatches']; adrs.append(np.nanmean(T.adr))
        for f in FAMS:
            per[f].append(Z.R[(Z.fam == f) & ~Z.placebo & Z.counted].to_numpy())
    for f in FAMS:
        x = np.concatenate(per[f]); print(f'walks {n} {f}: {len(x)} sweeps, mean R {x.mean():+.4f} (cost alone about {-COST / np.mean(adrs):+.4f}), se {x.std(ddof=1) / np.sqrt(len(x)):.4f}')
    print('second-build mismatches', bad)


def pick():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'pick.json'); lk = os.path.join(OUT, 'look_pick.txt')
    if os.path.exists(rp):
        sys.exit('the pick window was already read: ' + rp)
    adr = CF.today_adr()['GC']['full_adr20_pts']; print('today gold ADR20 (full session):', adr, flush=True)
    look = int(open(lk).read()) if os.path.exists(lk) else _log(5, 'row 607 PICK read: gold sweeps of PD / ON / PW / PM / SWING levels closing back inside within 60 min, trade against; 2016-2020 beside',
                                                                 'register row 607 pick', '2009-01-02..2016-09-08 GC (+ 2016-09-09..2020-12-31 beside, described)', {})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    R = dict(look=look, hash=file_hash(), at=pd.Timestamp.now().isoformat(), adr_now=adr, pick=read('pick', adr), beside=read('beside', adr)); L.jd(R, rp)
    for w in ('pick', 'beside'):
        print('=====', w); show(R[w])
    from scipy.stats import norm
    for f in FAMS:                                                               # power of the CHECK read from the PICK spread and rate (printed before any spend)
        x = R['pick']['families'][f]
        if 'sd' not in x:
            print(f'POWER {f}: too few PICK trades'); continue
        n_ck = x['per_year'] * 4.37; se = x['sd'] / np.sqrt(max(n_ck, 1))
        print(f'POWER {f}: CHECK trades about {n_ck:.0f}, se {se:.4f} ADR20 (${se * adr * USD_PT:.0f}); finds {2.486 * se:+.4f} 80% of the time (one-sided 0.10, before Holm)'
              + (f'; chance p<=0.10 if as in PICK {1 - norm.cdf(1.2816 - x["mean_adr"] / se):.2f}' if x['mean_adr'] > 0 else '; PICK mean not above zero: cannot pass'))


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
    P = json.load(open(ck))
    if not any(P['pick']['families'][f].get('mean_adr', -1) and P['pick']['families'][f].get('mean_adr', -1) > 0 for f in FAMS):
        sys.exit('refused: no family has a PICK mean above zero; none can pass')
    look = int(open(lk).read()) if os.path.exists(lk) else _log(5, 'row 607 CHECK read (ONCE): the frozen rule on gold 2021-2025', 'register row 607 check', '2021-01-04..2025-05-16 GC', {'user_go': user_go})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    R = read('check', P['adr_now'])
    for f in FAMS:
        R['families'][f]['verdict'] = verdict(P['pick']['families'][f], R['families'][f])
    R.update(look=look, user_go=user_go, at=pd.Timestamp.now().isoformat()); L.jd(R, rp); show(R); print('VERDICTS:', {f: R['families'][f]['verdict'] for f in FAMS})


# ---------------------------------------------------------------- selftest (ADR20 fixed at 60 points = 600 ticks: w 10 points, re-arm 5, stop buffer 3, shift 9)
def _flat(day, a, b, px):
    return [(day * 1380 + m, px, px + 0.1, px - 0.1, px) for m in range(a, b)]


def _bar(day, m, o, h, l, c):
    return [(day * 1380 + m, o, h, l, c)]


def _ev(Z, fam, placebo=False):
    return Z[(Z.fam == fam) & (Z.placebo == placebo)].reset_index(drop=True)


def selftest():
    mk = lambda p: CF._bars(p, root='GC')                                       # noqa: E731  (row 606's bar maker: one trade date per 1380 minutes from 18:00 ET, ADR 600 ticks)
    day0 = _flat(0, 0, 600, 90.0) + _bar(0, 600, 90, 100, 90, 99) + _flat(0, 601, 1380, 90.0)
    p1 = day0 + _flat(1, 0, 700, 95.0) + _bar(1, 700, 95, 101, 95, 99) + _flat(1, 701, 1380, 97.0)
    B, T = mk(p1); Z = run(B, T, '2019-03-04'); z = _ev(Z, 'PD')
    assert len(z) == 1 and z.side[0] == 'SHORT' and z.stop_dist[0] == 70 and z.how[0] == 'CLOCK' and z.pnl_ticks[0] == 0 and abs(z.tgt_dist[0] - 269.5) < 1e-9, z   # 1 PD sweep, its prices
    B2, T2 = mk(day0 + _flat(1, 0, 700, 95.0) + _bar(1, 700, 95, 101, 95, 100.5) + _flat(1, 701, 800, 102.0)); assert not len(_ev(run(B2, T2, '2019-03-04'), 'PD'))   # 2 a breakout: no event
    B3, T3 = mk(day0 + _flat(1, 0, 700, 101.0)); assert not len(_ev(run(B3, T3, '2019-03-04'), 'PD'))                                                         # 3 not fresh: no event
    B4 = B.copy(); B4.loc[pd.to_datetime(B4.trade_date) > pd.Timestamp('2019-03-04'), 'contract'] = 'SYN2'; Z4 = run(B4, T, '2019-03-04')
    assert not len(_ev(Z4, 'PD')) and not len(Z4[(Z4.fam == 'SWING') & (Z4.level == 100.0)])                                                                  # 4 a roll kills earlier levels
    p5 = day0 + _flat(1, 0, 200, 95.0) + _bar(1, 200, 95, 98, 95, 95.5) + _flat(1, 201, 800, 95.0) + _bar(1, 800, 95, 98.5, 95, 97) + _flat(1, 801, 1380, 96.0)
    B5, T5 = mk(p5); z5 = _ev(run(B5, T5, '2019-03-04'), 'ON'); z5 = z5[pd.to_datetime(z5.trade_date) == pd.Timestamp('2019-03-05')].reset_index(drop=True); assert len(z5) == 1 and z5.level[0] == 98.0 and z5.side[0] == 'SHORT', z5                       # 5 ON high swept after 03:00
    s0 = _flat(0, 0, 300, 95.0) + _bar(0, 300, 95, 100, 95, 96) + _flat(0, 301, 400, 95.0) + _flat(0, 400, 430, 89.0) + _flat(0, 430, 460, 96.0) + _flat(0, 460, 490, 89.0)
    s0 += _flat(0, 490, 520, 94.0) + _flat(0, 520, 550, 89.0) + _flat(0, 550, 1380, 92.0)
    s1 = lambda push: _flat(1, 0, 100, 92.0) + _flat(1, 100, 130, push) + _flat(1, 130, 160, 89.0) + _flat(1, 160, 190, 96.0) + _flat(1, 190, 600, 93.0) + _bar(1, 600, 93, 101, 93, 95) + _flat(1, 601, 1380, 92.0)   # noqa: E731
    B6, T6 = mk(s0 + s1(96.0)); z6 = _ev(run(B6, T6, '2019-03-04'), 'SWING'); z6 = z6[z6.side == 'SHORT'].reset_index(drop=True)
    assert len(z6) == 1 and z6.level[0] == 100.0 and z6.ntb[0] == 3 and z6.counted[0] and z6.stop_dist[0] == 120, z6                                          # 6 counted swing; 3 levels on one bar = one event
    B7, T7 = mk(s0 + s1(94.0)); z7 = _ev(run(B7, T7, '2019-03-04'), 'SWING'); z7 = z7[(z7.side == 'SHORT') & (z7.level == 100.0)].reset_index(drop=True)
    assert len(z7) == 1 and z7.ntb[0] == 2 and not z7.counted[0], z7                                                                                         # 7 a push short of the upper half does not re-arm
    Bf = B.copy(); Bf[['open', 'close']] = 20000 - Bf[['open', 'close']]; Bf['high'], Bf['low'] = 20000 - B['low'], 20000 - B['high']                         # 8 the mirror: a LONG, same prices
    zf = _ev(run(Bf, T, '2019-03-04'), 'PD'); assert len(zf) == 1 and zf.side[0] == 'LONG' and zf.stop_dist[0] == 70 and zf.pnl_ticks[0] == 0 and zf.level[0] == 1900.0, zf
    o = np.array([100, 100, 130, 100, 100]); one = np.ones(5, np.int64); z5_ = np.zeros(5, np.int64); et = np.array([600, 601, 602, 603, 604])
    assert _sim(o, o + 1, o - 1, o, et, z5_, z5_, 0, -1, 20, 50.0, 0, EXIT_ET) == (100.0, 130.0, 2)                                                         # 9 a stop gapped through fills at the open
    h2 = np.array([101, 101, 125, 101, 101]); l2 = np.array([99, 99, 40, 99, 99]); c2 = np.full(5, 100)
    assert _sim(np.full(5, 100), h2, l2, c2, et, z5_, z5_, 0, -1, 20, 50.0, 0, EXIT_ET) == (100.0, 120.0, 2)                                                  # 10 a bar touching both = the stop
    f5 = np.full(5, 100); et6 = np.array([1010, 1011, 1013, 1015, 1016])
    assert _sim(f5, f5 + 1, f5 - 1, f5, et6, z5_, z5_, 0, -1, 20, 50.0, 0, EXIT_ET) == (100.0, 100.0, 1)                                                     # 11 out at the 16:55 open
    dd = np.array([0, 0, 0, 1, 1]); eth = np.array([1010, 1011, 1015, 1080, 1015]); oh = np.array([100, 100, 100, 104, 105])
    assert _sim(oh, oh + 1, oh - 1, oh, eth, dd, z5_, 0, -1, 20, 50.0, 1, EXIT_ET) == (100.0, 105.0, 1)                                                     # 12 the hold: through 16:55, out at the next one
    assert _sim(oh, oh + 1, oh - 1, oh, eth, dd, np.array([0, 0, 0, 1, 1]), 0, -1, 20, 50.0, 1, EXIT_ET) == (100.0, 100.0, 0)                              # 13 the hold stops at a roll
    for BB, TT in ((B, T), (B2, T2), (B3, T3), (B4, T), (B5, T5), (B6, T6), (B7, T7), (Bf, T)):
        Zx = run(BB, TT, '2019-03-04'); cm = compare(Zx, second_build(BB, TT, '2019-03-04')); assert cm['mismatches'] == 0, cm                                # 14 the second build agrees
    print('selftest: 14 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'check':
        check(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    elif st == 'walks':
        walks(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    else:
        {'selftest': selftest, 'pick': pick, 'parity': parity}[st]()
