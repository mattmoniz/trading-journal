"""Register row 363: Gemini's situations 1, 2 and 3 of the field guide (docs/FIELD_GUIDE_DECISION_POINTS_20261207.md), one batch, 3 counted tests (Holm 0.10), plus the
user's multi-day value idea read the documented way (described only). Pre-registration: docs/FAILED_BREAKS_PREREG_20261207.md.

All have one shape: price pokes past a reference edge, price closes back inside, fade the poke. Gemini's sign: another market does not go with the poke.
  S1 the opening break that fails: the overnight range (18:00-09:29). A trade beyond it 09:30-09:59. The other market = ES against its own overnight range.
  S2 a push out of yesterday's value area that bonds ignore: yesterday's cash value area (70% of volume; the app's own profile function). A trade beyond it 09:30-15:00
     from inside value. The others = the 10-year note and the euro, each inside its own range of the 30 minutes before.
  S3 a first-hour break only the giants carry: the 09:30-10:29 range. A one-minute CLOSE beyond it 10:30-15:00. The other = the Russell against its own first-hour range.
  B5 / B10 (described, the user's idea by the CBOT guide's reading): the last 5 / 10 sessions' value areas overlap (a balance); a trade beyond the balance's top or bottom
     from inside it. No other-market sign.
Trade (row 362's form): the close back inside must come within 30 minutes of the poke; enter at the next minute's open against the poke; wrong one tick beyond the poke's
extreme; target 2 x the risk; else the open of the 15:59 bar. Risk at least 3% of ADR20. One event a session and situation: the first that qualifies.
Everything is computed in a LONG frame: prices x f, with f = +1 for a poke under a floor (a long) and f = -1 for a poke over a ceiling (a short, mirrored).

Stages: selftest | power | run | audit | dryrun."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import grind_shakeout as GS  # noqa: E402  (row 362: cash(), volumes(), _exit(), compute_profile, mde, the house statistics)

L, V = GS.L, GS.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'failed_breaks')
LO, HI, HALF, ALPHA = '2016-09-09', '2025-05-16', '2021-01-01', 0.10
SITS, DESCRIBED = ('S1', 'S2', 'S3'), ('B5', 'B10')
C0, C1, FH_END = 570, 959, 630
RECLAIM, LAST_ENTRY, MIN_RISK, RR = 30, 930, 0.03, 2.0
WIN = {'S1': (570, 599), 'S2': (570, 900), 'S3': (630, 900), 'B5': (570, 900), 'B10': (570, 900)}      # when the poke may start (New York minute of the day)
NIGHT_MIN, FH_BARS, OTHER_FH_MIN, OTHER_BACK, VAL_BACK = 300, 60, 45, 30, 60
QUICK = 2                                                                       # amendment A1: a reclaim within this many minutes of the poke is 'quick' (Gemini's two minutes)
DESC_MIN = 30                                                                   # a described arm with fewer cases than this is reported as a count only
ARM_MIN = 20                                                                    # a scored situation needs this many events in each arm, checked BEFORE the look
ADR_NOW, COST_PTS, COST_NOW, LADDER_PTS, ERAS = GS.ADR_NOW, GS.COST_PTS, GS.COST_NOW, GS.LADDER_PTS, GS.ERAS
MIN = L.MIN


def other(root, lo, hi):
    """Float one-minute highs and lows of another market (the Russell, the 10-year note, the euro). Only 'inside its own range or not' is read from them. Refuses anything
    after 2025-05-16 and starts no earlier than that market's vault date."""
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); a = max(a, pd.Timestamp(json.load(open(L.MANIFEST))['vault_before'][root])); assert b <= pd.Timestamp(L.HI)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    ns = GS._ns(d.index); o = np.argsort(ns, kind='stable'); assert ns.max() < GS.CUT_NS
    return dict(ns=ns[o], high=d.high.to_numpy(float)[o], low=d.low.to_numpy(float)[o], first=a)


def balance(val, vah, need):
    """Pure. The value areas (low, high) of several days. If at least `need` of them share a price, the balance is those days: (top = their highest value-area high,
    bottom = their lowest value-area low). Otherwise None. (CBOT guide, Part II: value 'unchanged' from day to day = the market in balance; its top and bottom are the
    'parameters' the market either trades through or reverses from.)"""
    val, vah = np.asarray(val, float), np.asarray(vah, float)
    if len(val) < need or np.isnan(val).any() or np.isnan(vah).any():
        return None
    best, at = 0, None
    for p in np.unique(np.r_[val, vah]):
        n = int(((val <= p) & (vah >= p)).sum())
        if n > best:
            best, at = n, p
    if best < need:
        return None
    m = (val <= at) & (vah >= at); return float(vah[m].max()), float(val[m].min())


def refs(B, Z, T):
    """Pure, per trade date, each known before it is used: the overnight range (18:00-09:29), the first-hour range (09:30-10:29), the 09:30 stamp, the session's own value
    area (used only by LATER sessions), yesterday's value area, and the 5 / 10 session balance edges. Prices in NQ ticks."""
    R = {}; ng = B[(B.et >= 1080) | (B.et < C0)].groupby('trade_date'); nt = pd.DataFrame({'onh': ng.high.max(), 'onl': ng.low.min(), 'n': ng.size()})
    hp, lp, vol = Z.high.to_numpy() * 0.25, Z.low.to_numpy() * 0.25, Z.vol.to_numpy(); va = {}
    for td, g in Z.groupby('trade_date', sort=True):
        i0, i1 = int(g.index[0]), int(g.index[-1]) + 1; fh = g[g.et < FH_END]; p = GS.compute_profile(hp[i0:i1], lp[i0:i1], vol[i0:i1]) if bool(T.usable.get(td, False)) else None
        va[td] = None if p is None else (int(round(p[1] / 0.25)), int(round(p[2] / 0.25)))            # (value-area high, value-area low)
        n = nt.loc[td] if td in nt.index else None
        R[td] = dict(i0=i0, i1=i1, ns_open=int(g.ns.iloc[0]) - (int(g.et.iloc[0]) - C0) * MIN, onh=None if n is None or n.n < NIGHT_MIN else int(n.onh), onl=None if n is None or n.n < NIGHT_MIN else int(n.onl),
                     fhh=int(fh.high.max()) if len(fh) == FH_BARS else None, fhl=int(fh.low.min()) if len(fh) == FH_BARS else None)
    days = [d for d in T.index if bool(T.usable.get(d, False)) and d in va and va[d] is not None]
    for i, td in enumerate(days):
        prev = [va[d] for d in days[max(0, i - 10):i]]; R[td]['yva'] = prev[-1] if prev else None
        for nm, nd, need in (('b5', 5, 5), ('b10', 10, 8)):
            w = prev[-nd:]; R[td][nm] = balance([x[1] for x in w], [x[0] for x in w], need) if len(w) == nd else None
    for td in R:
        for k in ('yva', 'b5', 'b10'):
            R[td].setdefault(k, None)
    return R


def frames(Z):
    """The cash bars in both frames: f = +1 as they are (a long), f = -1 mirrored (a short reads as a long: its high is minus the low)."""
    o, h, l, c = (Z[x].to_numpy().astype(np.int64) for x in ('open', 'high', 'low', 'close'))
    return {1: (o, h, l, c), -1: (-o, -l, -h, -c)}


def pokes(et, O, Lo, C, level, far, t0, t1, by_close):
    """Pure, long frame, one session's cash bars. A poke starts at bar k (t0 <= et[k] <= t1) when price goes UNDER the floor `level` (by_close: a close under it; otherwise
    any trade under it) and the bar before closed at or above the floor (and, when `far` is given, at or under that far edge: 'from inside'). For the session's first bar the
    bar's own open stands in for the bar before. It is reclaimed at the first bar j (j >= k, or j > k when by_close) that closes back above the floor, if that close comes
    within RECLAIM minutes of k. Returns the (k, j) of every reclaimed poke, in time order."""
    n, out, k = len(et), [], 0
    while k < n:
        ref = C[k - 1] if k > 0 else O[0]; inside = ref >= level and (far is None or ref <= far); under = (C[k] < level) if by_close else (Lo[k] < level)
        if under and inside and t0 <= et[k] <= t1:
            j = k + 1 if by_close else k
            while j < n and et[j] - et[k] <= RECLAIM and not C[j] > level:
                j += 1
            if j < n and et[j] - et[k] <= RECLAIM:
                out.append((k, j)); k = j + 1; continue
        k += 1
    return out


def edges(sit, r):
    """The floor and the ceiling of a situation on one session (ticks), or None when the reference is missing."""
    if sit == 'S1':
        return None if r['onh'] is None else (r['onl'], r['onh'])
    if sit == 'S3':
        return None if r['fhh'] is None else (r['fhl'], r['fhh'])
    if sit == 'S2':
        return None if r['yva'] is None else (r['yva'][1], r['yva'][0])
    b = r['b5' if sit == 'B5' else 'b10']; return None if b is None else (int(round(b[1])), int(round(b[0])))


def find(Z, T, R, sit):
    """OUTCOME-BLIND. One event a session at most: the first reclaimed poke (either side) whose entry comes by 15:30 and whose risk is at least MIN_RISK of ADR20. Entry, stop
    and level are in the event's own frame (x f for real prices). A session where both sides give the same entry bar is not used."""
    fr = frames(Z); et_all, ns_all = Z.et.to_numpy(), Z.ns.to_numpy(); t0, t1 = WIN[sit]; rows = []
    for td in T.index[T.usable & T.adr.notna()]:
        r = R.get(td); e = None if r is None else edges(sit, r)
        if e is None or not e[1] > e[0]:
            continue
        i0, i1, adr = r['i0'], r['i1'], float(T.adr[td]); et = et_all[i0:i1]; cand = []
        for f in (1, -1):
            O, H, Lo, C = (x[i0:i1] for x in fr[f]); level, far = (e[0], e[1]) if f == 1 else (-e[1], -e[0])
            for k, j in pokes(et, O, Lo, C, level, far if sit in ('S2', 'B5', 'B10') else None, t0, t1, sit == 'S3'):
                if j + 1 >= len(et) or et[j + 1] > LAST_ENTRY:
                    break
                entry, stop = int(O[j + 1]), int(Lo[k:j + 1].min()) - 1
                if entry - stop >= MIN_RISK * adr:
                    cand.append(dict(sit=sit, f=f, trade_date=td, ik=i0 + k, ij=i0 + j, ie=i0 + j + 1, ns_k=int(ns_all[i0 + k]), ns_j=int(ns_all[i0 + j]), ns_e=int(ns_all[i0 + j + 1]), et_k=int(et[k]),
                                     et_e=int(et[j + 1]), entry=entry, stop=stop, risk=entry - stop, adr=adr, level=int(level), mins=int(et[j] - et[k]))); break
        if cand and not (len(cand) == 2 and cand[0]['ie'] == cand[1]['ie']):
            rows.append(min(cand, key=lambda x: x['ie']))
    return pd.DataFrame(rows)


def es_night(ES):
    g = ES[(ES.et >= 1080) | (ES.et < C0)].groupby('trade_date'); t = pd.DataFrame({'h': g.high.max(), 'l': g.low.min(), 'n': g.size()}); t = t[t.n >= NIGHT_MIN]
    return {td: (int(h), int(lo)) for td, h, lo in zip(t.index, t.h, t.l)}


def refusals(Ev, R, ES, OTH):
    """Pure. The other market(s) from the poke's first bar through the reclaim bar. S1: ES beyond its own overnight extreme on the poke's side = joined. S3: the Russell
    beyond its own first-hour extreme on the poke's side = joined. S2: the 10-year note or the euro outside its own range of the OTHER_BACK minutes before = joined.
    Otherwise refused. A missing reading = 'no reading'. B5 / B10 carry no such sign ('all')."""
    en, eh, el, night, arm, e = ES.ns.to_numpy(), ES.high.to_numpy(), ES.low.to_numpy(), es_night(ES), [], GS._ext
    for r in Ev.itertuples():
        a, b, a0 = r.ns_k, r.ns_j + MIN, R[r.trade_date]['ns_open']; v = 'no reading'
        if r.sit == 'S1' and r.trade_date in night:
            x = e(en, el, a, b, np.min) if r.f == 1 else e(en, eh, a, b, np.max)
            if np.isfinite(x):
                v = 'joined' if (x < night[r.trade_date][1] if r.f == 1 else x > night[r.trade_date][0]) else 'refused'
        elif r.sit == 'S3':
            o = OTH['RTY']; i, j = np.searchsorted(o['ns'], a0), np.searchsorted(o['ns'], a0 + FH_BARS * MIN)
            x = e(o['ns'], o['low'], a, b, np.min) if r.f == 1 else e(o['ns'], o['high'], a, b, np.max)
            if j - i >= OTHER_FH_MIN and np.isfinite(x):
                v = 'joined' if (x < o['low'][i:j].min() if r.f == 1 else x > o['high'][i:j].max()) else 'refused'
        elif r.sit == 'S2':
            q = []
            for root in ('ZN', '6E'):
                o = OTH[root]; hb, lb, hd, ld = e(o['ns'], o['high'], a - OTHER_BACK * MIN, a, np.max), e(o['ns'], o['low'], a - OTHER_BACK * MIN, a, np.min), e(o['ns'], o['high'], a, b, np.max), e(o['ns'], o['low'], a, b, np.min)
                q.append(np.nan if not np.isfinite([hb, lb, hd, ld]).all() else float(hd <= hb and ld >= lb))
            if np.isfinite(q).all():
                v = 'refused' if min(q) == 1.0 else 'joined'
        elif r.sit in DESCRIBED:
            v = 'all'
        arm.append(v)
    return Ev.assign(arm=arm)


def context(Z, Ev, R):
    """Described signs, each known before the entry. value_with: the developing cash value area's middle at the poke start against VAL_BACK minutes earlier (not before
    10:00; no reading under 30 minutes apart) moved in the poke's direction (the user's 'value migrating'). cbot: the fade read against YESTERDAY's value area as the CBOT
    guide does: 'responsive' = selling above value / buying below it, 'initiating' = selling below value / buying above it, else 'inside'. bal5: a 5-session balance exists."""
    hp, lp, vol, et = Z.high.to_numpy() * 0.25, Z.low.to_numpy() * 0.25, Z.vol.to_numpy(), Z.et.to_numpy(); vw, cb, b5, qk, ft = [], [], [], [], []; bid, ask = Z.bid.to_numpy(float), Z.ask.to_numpy(float)
    for r in Ev.itertuples():
        x = R[r.trade_date]; a, k = x['i0'], r.ik; cut = max(et[k] - VAL_BACK, 600); m = a + int(np.searchsorted(et[a:k], cut)); s = np.nan
        if et[k] - cut >= 30 and m - a >= 20:
            now, then = GS.compute_profile(hp[a:k], lp[a:k], vol[a:k]), GS.compute_profile(hp[a:m], lp[a:m], vol[a:m])
            if now is not None and then is not None:
                s = float(np.sign((now[1] + now[2]) - (then[1] + then[2])))
        vw.append(np.nan if np.isnan(s) else float(s == -r.f)); px = r.f * r.entry; y = x['yva']
        cb.append('none' if y is None else ('inside' if y[1] <= px <= y[0] else ('responsive' if (px > y[0]) == (r.f == -1) else 'initiating'))); b5.append(float(x['b5'] is not None))
        qk.append(float(r.mins <= QUICK)); d = ask[r.ij] - bid[r.ij]; ft.append(np.nan if not np.isfinite(d) else float(r.f * d > 0))   # amendment A1: the reclaim bar is closed before the entry
    return Ev.assign(value_with=vw, cbot=cb, bal5=b5, quick=qk, flow_turn=ft)


def build(B, Vv, ES, OTH):
    """OUTCOME-BLIND: every situation's events with their readings (entry, stop and signs only; nothing after the entry bar's open)."""
    Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= C0) & (B.et <= C1), min_bars=300); R = refs(B, Z, T); parts = []
    for sit in SITS + DESCRIBED:
        E = find(Z, T, R, sit)
        if len(E):
            parts.append(context(Z, refusals(E, R, ES, OTH), R))
    Ev = pd.concat(parts, ignore_index=True); Ev['risk_adr'] = Ev.risk / Ev.adr; Ev['side'] = np.where(Ev.f == 1, 'under the floor (long)', 'over the ceiling (short)')
    return Ev, T, Z


def walk(Z, Ev):
    """Pure, ticks, in each event's own frame (so a short is scored as a mirrored long by row 362's audited exit walk). pnl = stop, target at RR x risk, else the 15:59 open.
    pnl_stop_only = no target."""
    fr, et, td, out = frames(Z), Z.et.to_numpy(), Z.trade_date.to_numpy(), []
    for r in Ev.itertuples():
        O, H, Lo, C = fr[r.f]; px, why, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.stop, r.entry + int(RR * r.risk)); pso, whyso, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.stop, None)
        out.append(dict(pnl=px - r.entry, pnl_why=why, pnl_stop_only=pso - r.entry, pnl_stop_only_why=whyso))
    return pd.concat([Ev.reset_index(drop=True), pd.DataFrame(out)], axis=1)


def score(Z, Ev):
    """The outcomes. Called only after the look is logged."""
    Ev = walk(Z, Ev); Ev['gross'], Ev['gross_stop_only'], Ev['R'] = Ev.pnl / Ev.adr, Ev.pnl_stop_only / Ev.adr, Ev.pnl / Ev.risk
    return Ev


def load_all():
    B = L.load('NQ', LO, HI)
    return B, GS.volumes('NQ', LO, HI), L.load('ES', LO, HI), {r: other(r, LO, HI) for r in ('RTY', 'ZN', '6E')}


def counts(Ev):
    vc = lambda s: {str(k): int(v) for k, v in s.value_counts(dropna=False).items()}; out = {}
    for sit in SITS + DESCRIBED:
        X = Ev[Ev.sit == sit]; A = X[X.arm == 'refused'] if sit in SITS else X
        out[sit] = dict(events=int(len(X)), arms=vc(X.arm), sides=vc(X.side), first=str(X.trade_date.min())[:10] if len(X) else None, by_year={str(int(y)): int(n) for y, n in A.trade_date.dt.year.value_counts().sort_index().items()},
                        risk_adr_median={a: float(X.risk_adr[X.arm == a].median()) for a in sorted(set(X.arm))}, minutes_to_reclaim_median=float(X.mins.median()) if len(X) else None,
                        value_with=vc(X.value_with), cbot=vc(X.cbot), bal5=vc(X.bal5), quick_refused=vc(A.quick), flow_turn_refused=vc(A.flow_turn))
    return out


def power():
    """OUTCOME-BLIND: entries, stops and signs only. No result is computed."""
    os.makedirs(OUT, exist_ok=True); Ev, T, _ = build(*load_all()); assert Ev.trade_date.max() <= pd.Timestamp(HI)
    res = dict(window=[LO, HI], sessions_usable=int(T.usable.sum()), counts=counts(Ev), adr_now=ADR_NOW, cost_now=COST_NOW)
    for sit in SITS + DESCRIBED:
        X = Ev[Ev.sit == sit]; A = X[X.arm == 'refused'] if sit in SITS else X; res[f'{sit}_finds'] = GS.mde(A.risk_adr.to_numpy()); res[f'{sit}_finds']['finds_usd_today'] = res[f'{sit}_finds']['finds_adr'] * ADR_NOW * 2.0
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1))


def stats(Ev):
    def S(X, extra=None):
        x = X.gross.to_numpy(); r = L.summary(x, np.full(len(X), COST_NOW), X.trade_date.to_numpy(), HALF, (), X.adr.to_numpy(), extra)
        own = COST_PTS / (X.adr.to_numpy() * 0.25); w = X.pnl_why
        r.update(R_mean=float(X.R.mean()), target=float((w == 'target').mean()), stop=float((w == 'stop').mean()), timed=float((w == 'time').mean()), net_at_own_range=float((x - own).mean()),
                 usd_today=float((x.mean() - COST_NOW) * ADR_NOW * 2.0), win_usd_today=float(((x - COST_NOW)[x > COST_NOW]).mean() * ADR_NOW * 2.0) if (x > COST_NOW).any() else None,
                 loss_usd_today=float(((x - COST_NOW)[x <= COST_NOW]).mean() * ADR_NOW * 2.0) if (x <= COST_NOW).any() else None, winners=float((x > COST_NOW).mean()), stop_only_net=float(X.gross_stop_only.mean() - COST_NOW),
                 ladder_net_today={f'{p:g} pt': float((x - p / ADR_NOW).mean()) for p in LADDER_PTS}, risk_adr_median=float(X.risk_adr.median()),
                 eras={n: [int(k.sum()), float(x[k].mean() - COST_NOW) if k.any() else None] for n, a, b in ERAS for k in [((X.trade_date >= pd.Timestamp(a)) & (X.trade_date <= pd.Timestamp(b))).to_numpy()]})
        return r

    def D(Xa, Xb):
        if len(Xa) < 5 or len(Xb) < 5:
            return dict(diff=None, p=1.0, ci90=None, n=[int(len(Xa)), int(len(Xb))])
        p, ci, d = L.diff_boot(Xa.gross.to_numpy(), Xa.trade_date.to_numpy(), Xb.gross.to_numpy(), Xb.trade_date.to_numpy()); return dict(diff=float(d), p=float(p), ci90=ci, n=[int(len(Xa)), int(len(Xb))])

    def Sn(X):
        return S(X) if len(X) >= 5 else dict(n=int(len(X)))
    res, ps = {}, []
    for sit in SITS:
        X = Ev[Ev.sit == sit]; A, J = X[X.arm == 'refused'], X[X.arm == 'joined']; ex = D(A, J)
        t = S(A, dict(excess=ex['diff'] if ex['diff'] is not None else -1.0, excess_p=ex['p'], excess_ci90=ex['ci90'], joined=[int(len(J)), float(J.gross.mean() - COST_NOW) if len(J) else None]))
        t['beside'] = dict(joined=Sn(J), every_failed_poke=Sn(X[X.arm.isin(('refused', 'joined'))]), floor_minus_ceiling=D(A[A.f == 1], A[A.f == -1]), value_with_minus_against=D(X[X.value_with == 1], X[X.value_with == 0]),
                           responsive_minus_initiating=D(X[X.cbot == 'responsive'], X[X.cbot == 'initiating']), responsive=Sn(X[X.cbot == 'responsive']), in_5day_balance_minus_not=D(X[X.bal5 == 1], X[X.bal5 == 0]),
                           quick_minus_slow=D(A[A.quick == 1], A[A.quick == 0]), quick=Sn(A[A.quick == 1]), flow_turn_minus_not=D(A[A.flow_turn == 1], A[A.flow_turn == 0]), flow_turn=Sn(A[A.flow_turn == 1]))
        res[sit] = t; ps.append(t['p_one'])
    order, run = np.argsort(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i])); res[SITS[i]]['holm_p'] = run
    for sit in SITS:
        res[sit]['verdict'] = L.verdict(res[sit], ALPHA)
    for sit in DESCRIBED:
        X = Ev[Ev.sit == sit]; thin = len(X) < DESC_MIN; res[sit] = dict(n=int(len(X)), too_few_to_read=True) if thin else S(X)
        res[sit]['sides'] = dict(diff=None, p=1.0, ci90=None, n=[int((X.f == 1).sum()), int((X.f == -1).sum())]) if thin else D(X[X.f == 1], X[X.f == -1])
    return res


def show(res):
    names = {'S1': 'S1 the opening break that fails', 'S2': "S2 a push out of yesterday's value that bonds ignore", 'S3': 'S3 a first-hour break the Russell does not join', 'B5': 'B5 the edge of a 5-session balance', 'B10': 'B10 the edge of a 10-session balance'}
    line = lambda v: 'n/a' if v is None else (f"n {v['n']}" if 'mean' not in v else f"n {v['n']} after cost {v['mean']:+.4f} (p {v['p_one']:.3f}) | R {v['R_mean']:+.3f} | target {v['target']:.3f} | today {v['usd_today']:+.2f} dollars (win {v['win_usd_today']}, loss {v['loss_usd_today']})")
    for sit in SITS:
        t = res[sit]
        print(f"{names[sit]} (refused): n {t['n']} | before costs {t['gross']:+.4f} | after today's cost {t['mean']:+.4f} (90% {t['ci90'][0]:+.4f} to {t['ci90'][1]:+.4f}), p {t['p_one']:.4f}, Holm {t['holm_p']:.4f} | finds from {t['found_80pct']:.4f} | halves {t['halves']} | winners {t['winners']:.3f} target {t['target']:.3f} stop {t['stop']:.3f} timed {t['timed']:.3f} | R {t['R_mean']:+.3f} | today {t['usd_today']:+.2f} dollars (win {t['win_usd_today']}, loss {t['loss_usd_today']})")
        print(f"     against JOINED {t['excess']:+.4f} (p {t['excess_p']:.4f}); joined {t['joined']} | own-range cost {t['net_at_own_range']:+.4f} | stop only {t['stop_only_net']:+.4f} | ladder {t['ladder_net_today']} | eras {t['eras']}")
        print(f"     VERDICT {sit}: {t['verdict']}")
        for k, v in t['beside'].items():
            print(f"     beside {k}: " + (line(v) if 'diff' not in v else f"diff {v['diff']} p {v['p']:.3f} n {v['n']}"))
    for sit in DESCRIBED:
        print(f"{names[sit]} (described, no test): {line(res[sit])} | floor minus ceiling {res[sit]['sides']['diff']} n {res[sit]['sides']['n']}")


def run():
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first'; rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'refused: this look is spent (result.json exists)'
    lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(lk), 'refused: a look was already logged for this family (look.txt); outcomes are not read twice'
    data = load_all(); Ev, T, Z = build(*data); assert Ev.trade_date.max() <= pd.Timestamp(HI)                       # outcome-blind: entries, stops and signs only
    for sit in SITS:
        X = Ev[Ev.sit == sit]; assert min((X.arm == 'refused').sum(), (X.arm == 'joined').sum()) >= ARM_MIN, f'refused BEFORE the look: {sit} has an arm under {ARM_MIN} events'
    look = L.log_look(dict(family='failed_breaks_20261207', dataWindow=f'{LO}..{HI}', kind='EXPLORE', tests=3, label="row 363: Gemini's situations 1, 2, 3 (failed breaks the other markets do not join); the multi-day value edge described",
                           script='scripts/edge_plan/failed_breaks.py', prereg='docs/FAILED_BREAKS_PREREG_20261207.md', claimSlug='failed_breaks_20261207', ref='register row 363', notes='NQ with ES, RTY, ZN, 6E; 3 counted tests, Holm 0.10'))
    open(lk, 'w').write(str(look)); print('look', look); Ev = score(Z, Ev)
    Ev.to_parquet(os.path.join(OUT, 'events.parquet')); res = stats(Ev); res.update(look=look, counts=counts(Ev)); L.jd(res, rp); show(res)


def audit(n=80):
    """A second method on the raw files (float prices, real long / short logic with no mirrored frame, time-of-day strings instead of minute counts): a sample of each scored
    situation's saved events rebuilt from the poke's first bar: the reclaim bar, entry, stop and result must agree within a fiftieth of a tick."""
    Ev = pd.read_parquet(os.path.join(OUT, 'events.parquet')); bad, tot = {}, {}
    raw = pd.read_parquet(os.path.join(V.STITCHED, 'stitched_1m_NQ.parquet'), columns=['open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))]).sort_index()
    td = pd.to_datetime(raw.trade_date); assert td.min() >= pd.Timestamp(LO) and td.max() <= pd.Timestamp(HI); raw['t'] = raw.index.tz_convert('America/New_York').strftime('%H:%M'); by = dict(tuple(raw.groupby('trade_date')))
    hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
    for sit in SITS + DESCRIBED:
        X = Ev[Ev.sit == sit]; S = X.sample(min(n, len(X)), random_state=5) if len(X) else X; bad[sit], tot[sit] = 0, int(len(S))
        for r in S.itertuples():
            g = by[pd.Timestamp(r.trade_date)]; g = g[(g.t >= '09:30') & (g.t <= '15:59')]; t = list(g.t); o, h, l, c = (g[x].to_numpy() for x in ('open', 'high', 'low', 'close')); k = t.index(hm(r.et_k)); long = r.f == 1; lvl = r.f * r.level * 0.25
            past = (lambda q: (c[q] < lvl if sit == 'S3' else l[q] < lvl)) if long else (lambda q: (c[q] > lvl if sit == 'S3' else h[q] > lvl)); back = (lambda q: c[q] > lvl) if long else (lambda q: c[q] < lvl)
            j = next(q for q in range(k + 1 if sit == 'S3' else k, len(g)) if back(q)); e = o[j + 1]; stop = l[k:j + 1].min() - 0.25 if long else h[k:j + 1].max() + 0.25; risk = abs(e - stop); tg = e + RR * risk if long else e - RR * risk
            ok = past(k) and t[j + 1] == hm(r.et_e) and abs(e / 0.25 - r.f * r.entry) < 0.02 and abs(stop / 0.25 - r.f * r.stop) < 0.02; px = None
            for q in range(j + 1, len(g)):
                if t[q] >= '15:59':
                    px = o[q]; break
                if q > j + 1 and (o[q] <= stop if long else o[q] >= stop):
                    px = o[q]; break
                if (l[q] <= stop) if long else (h[q] >= stop):
                    px = stop; break
                if (h[q] >= tg) if long else (l[q] <= tg):
                    px = tg; break
            px = c[-1] if px is None else px; pnl = (px - e if long else e - px) / 0.25; bad[sit] += 0 if (ok and abs(pnl - r.pnl) < 0.02) else 1
    res = dict(sampled=tot, mismatch=bad); L.jd(res, os.path.join(OUT, 'audit.json')); print(json.dumps(res))


def _day(date, path, wick=2):
    """A made-up session for the self-test: every minute from 18:00 the evening before, flat bars with a small wick. path = {New York start minute: price in ticks} steps."""
    idx = pd.date_range((pd.Timestamp(date) - pd.Timedelta(days=1)).replace(hour=18, minute=0).tz_localize('America/New_York'), periods=1380, freq='min').tz_convert('UTC')
    m = (np.arange(1380) + 1080) % 1440; order = np.arange(1380); px = np.full(1380, 0.0)
    for start, v in path:                                                       # steps in session order: (minute of the day, price), the first one at 18:00 (1080)
        px[order >= ((start - 1080) % 1440)] = v
    return pd.DataFrame({'contract': 'T', 'open': px * 0.25, 'high': (px + wick) * 0.25, 'low': (px - wick) * 0.25, 'close': px * 0.25, 'trade_date': pd.Timestamp(date)}, index=idx)


def selftest():
    ok = []
    def chk(name, cond):
        ok.append(bool(cond)); print(('ok   ' if cond else 'FAIL ') + name)
    et = np.arange(570, 620); base = np.full(50, 100); flo = base - 2
    def P(C, Lo=None, **kw):
        C = np.asarray(C); a = dict(level=90, far=None, t0=570, t1=619, by_close=False); a.update(kw); return pokes(et, C, (C - 2) if Lo is None else np.asarray(Lo), C, **a)
    c1 = base.copy(); l1 = flo.copy(); l1[10] = 85
    chk('a trade under the floor that closes back above it in the same minute is a poke reclaimed in that minute', P(c1, l1) == [(10, 10)])
    c2 = base.copy(); c2[10:14] = 80
    chk('a poke under the floor is reclaimed at the first close back above it', P(c2) == [(10, 14)])
    c3 = base.copy(); c3[5:45] = 80
    chk('a poke not reclaimed within 30 minutes is no event', P(c3) == [])
    c4 = base.copy(); c4[5:40] = 80; c4[42:44] = 80
    chk('after a late return, a new poke from inside counts', P(c4) == [(42, 44)])
    chk('by close: a wick under the floor is not a poke, a close under it is, and the reclaim is a later bar', P(c1, l1, by_close=True) == [] and P(c2, by_close=True) == [(10, 14)])
    chk("'from inside': a poke that starts with the bar before above the far edge is not used", P(c2, far=95) == [] and P(c2, far=100) == [(10, 14)])
    chk('the start window is respected', P(c2, t0=585) == [] and P(c2, t1=575) == [])
    chk('balance: three overlapping value areas give their highest high and lowest low; no shared price gives none; 2 of 3 uses the two that overlap',
        balance([1, 2, 3], [5, 6, 7], 3) == (7.0, 1.0) and balance([1, 6, 20], [5, 9, 30], 3) is None and balance([1, 2, 20], [5, 6, 30], 2) == (6.0, 1.0))
    # S1, a poke over the overnight high that fails: overnight 80000 with a high shelf 80100 and a low shelf 79900; cash 80000; 09:35 80120, 09:36 80130, 09:37 back to 80050; 11:00 to 79800
    night = [(1080, 80000), (1200, 80100), (1260, 79900), (1320, 80000)]; d1 = _day('2021-03-03', night + [(575, 80120), (576, 80130), (577, 80050), (660, 79800)]); d0 = _day('2021-03-02', [(1080, 80000)])
    B = L.frame(pd.concat([d0, d1]), 'NQ'); Vv = pd.DataFrame({'ns': B.ns, 'vol': 100.0}); Z = GS.cash(B, Vv); t0_, t1_ = pd.Timestamp('2021-03-02'), pd.Timestamp('2021-03-03')
    T = pd.DataFrame({'usable': [True, True], 'adr': [np.nan, 1000.0]}, index=[t0_, t1_]); R = refs(B, Z, T); r1 = R[t1_]
    chk('references: overnight range 79898..80102 (the shelves and their wicks), first-hour range from the cash bars, 09:30 stamp, yesterday value around 80000',
        (r1['onl'], r1['onh']) == (79898, 80102) and r1['fhh'] == 80132 and r1['fhl'] == 79998 and r1['ns_open'] == int(Z.ns[Z.trade_date == t1_].iloc[0]) and 79998 <= r1['yva'][1] <= r1['yva'][0] <= 80002)
    E = find(Z, T, R, 'S1'); e = E.iloc[0] if len(E) else None
    chk('S1 on the toy: poke starts 09:35, back inside 09:37, short at the 09:38 open 80050, wrong one tick over the poke high (80133), risk 83 ticks', e is not None and len(E) == 1 and (e.f, e.et_k, e.et_e, -e.entry, -e.stop, e.risk) == (-1, 575, 578, 80050, 80133, 83))
    W = walk(Z, E); chk('the short reaches its target (80050 - 166) when price steps to 79800: +166 ticks', (W.pnl.iloc[0], W.pnl_why.iloc[0]) == (166, 'target'))
    dS = _day('2021-03-03', night + [(575, 80120), (576, 80130), (577, 80050), (660, 80200)]); Bs = L.frame(pd.concat([d0, dS]), 'NQ'); Zs = GS.cash(Bs, Vv)
    chk('price steps to 80200: that bar OPENS through the stop (80133), so the short fills at its open: -150 ticks, not -83 (cv-030)', (walk(Zs, E).pnl.iloc[0], walk(Zs, E).pnl_why.iloc[0]) == (-150, 'stop'))
    Zt = Z.copy(); it_ = int(Zt.index[(Zt.trade_date == t1_) & (Zt.et == 600)][0]); Zt.loc[it_, 'high'] = 80140
    chk('a bar that trades up to the stop without opening through it stops the short AT the stop: -83 ticks', (walk(Zt, E).pnl.iloc[0], walk(Zt, E).pnl_why.iloc[0]) == (-83, 'stop'))
    mir = lambda d: d.assign(open=40000.0 - d.open, close=40000.0 - d.close, high=40000.0 - d.low, low=40000.0 - d.high); Bm = L.frame(pd.concat([mir(d0), mir(d1)]), 'NQ'); Zm = GS.cash(Bm, Vv); Em = find(Zm, T, refs(Bm, Zm, T), 'S1')
    chk('the mirrored session gives the same trade as a long (a poke under the overnight low): same risk, same result', len(Em) == 1 and (Em.f.iloc[0], Em.risk.iloc[0], walk(Zm, Em).pnl.iloc[0]) == (1, 83, 166))
    cut = Z[Z.ns <= int(E.ns_e.iloc[0])]; chk('no lookahead: with every bar after the entry bar removed the event is the same', find(cut, T, refs(B[B.ns <= int(E.ns_e.iloc[0])], cut, T), 'S1')[['ik', 'ij', 'ie', 'entry', 'stop']].equals(E[['ik', 'ij', 'ie', 'entry', 'stop']]))
    chk('the risk floor: with ADR20 at 4,000 ticks the 83-tick risk is under 3% and there is no event', len(find(Z, T.assign(adr=[np.nan, 4000.0]), R, 'S1')) == 0)
    dL = _day('2021-03-03', night + [(605, 80120), (606, 80130), (607, 80050)]); BL = L.frame(pd.concat([d0, dL]), 'NQ'); ZL = GS.cash(BL, Vv)
    chk('S1 uses only the first 30 minutes: the same poke at 10:05 is no S1 event', len(find(ZL, T, refs(BL, ZL, T), 'S1')) == 0)
    # the other market for S1: ES with its own overnight range
    def es(path):
        return L.frame(pd.concat([_day('2021-03-02', [(1080, 16000)]), _day('2021-03-03', [(1080, 16000), (1200, 16040), (1260, 15960), (1320, 16000)] + path)]), 'ES')
    arm = lambda ES: refusals(E, R, ES, {}).arm.iloc[0]
    chk('ES stays inside its overnight range while NQ pokes: refused. ES trades over its own overnight high in those minutes: joined. ES breaks only AFTER the reclaim bar: still refused',
        arm(es([])) == 'refused' and arm(es([(576, 16060), (577, 16000)])) == 'joined' and arm(es([(578, 16060)])) == 'refused')
    chk('no ES overnight session: no reading', refusals(E, R, es([])[lambda d: d.trade_date < t1_], {}).arm.iloc[0] == 'no reading')
    # S3, a close under the first-hour low that fails: first hour 80000 with shelves 80100 / 79900; 10:40 79880, 10:41 79870, 10:43 back to 79950; 12:00 to 80200
    d3 = _day('2021-03-03', [(1080, 80000), (580, 80100), (590, 79900), (600, 80000), (640, 79880), (641, 79870), (643, 79950), (720, 80200)]); B3 = L.frame(pd.concat([d0, d3]), 'NQ'); Z3 = GS.cash(B3, Vv); R3 = refs(B3, Z3, T); E3 = find(Z3, T, R3, 'S3')
    chk('S3 on the toy: first-hour range 79898..80102; the close under it at 10:40, back inside 10:43, long at the 10:44 open 79950, wrong one tick under the poke low (79867), risk 83, target reached (+166)',
        (R3[t1_]['fhl'], R3[t1_]['fhh']) == (79898, 80102) and len(E3) == 1 and (E3.f.iloc[0], E3.et_k.iloc[0], E3.et_e.iloc[0], E3.entry.iloc[0], E3.stop.iloc[0], walk(Z3, E3).pnl.iloc[0]) == (1, 640, 644, 79950, 79867, 166))
    d3w = _day('2021-03-03', [(1080, 80000), (580, 80100), (590, 79900), (600, 80000)]); d3w.loc[d3w.index[(640 - 1080) % 1440], 'low'] = 79870 * 0.25; B3w = L.frame(pd.concat([d0, d3w]), 'NQ'); Z3w = GS.cash(B3w, Vv)
    chk('S3 needs a CLOSE outside: a wick under the first-hour low is no S3 event', len(find(Z3w, T, refs(B3w, Z3w, T), 'S3')) == 0)
    ns0 = R3[t1_]['ns_open']; rn = ns0 + np.arange(390) * MIN
    def rty(lo_at=None, v=2100.0):
        lo = np.full(390, 2200.0); lo[20:30] = 2190.0
        if lo_at is not None:
            lo[lo_at] = v
        return dict(ns=rn, high=lo + 5.0, low=lo)
    a3 = lambda o: refusals(E3, R3, es([]), {'RTY': o}).arm.iloc[0]
    chk('the Russell stays over its own first-hour low: refused. Under it during the poke (10:41): joined. Under it only after the reclaim bar (10:44): refused. Too few first-hour bars: no reading',
        a3(rty()) == 'refused' and a3(rty(71)) == 'joined' and a3(rty(74)) == 'refused' and a3({k: (x[30:] if k != 'first' else x) for k, x in rty().items()}) == 'no reading')
    # S2 with a hand-made value area 79950..80060: 11:00 poke over the value-area high from inside, back inside 11:03
    d2 = _day('2021-03-03', [(1080, 80000), (660, 80090), (661, 80100), (663, 80020), (780, 79700)]); B2 = L.frame(pd.concat([d0, d2]), 'NQ'); Z2 = GS.cash(B2, Vv); R2 = refs(B2, Z2, T); R2[t1_]['yva'] = (80060, 79950); E2 = find(Z2, T, R2, 'S2')
    chk('S2 on the toy: a trade over the value-area high 80060 from inside at 11:00, back inside 11:03, short at 80020, wrong at 80103, risk 83, target reached', len(E2) == 1 and (E2.f.iloc[0], E2.et_k.iloc[0], -E2.entry.iloc[0], -E2.stop.iloc[0], walk(Z2, E2).pnl.iloc[0]) == (-1, 660, 80020, 80103, 166))
    R2b = {k: dict(v) for k, v in R2.items()}; R2b[t1_]['yva'] = (80060, 80010); chk("S2 'from inside': with the bar before under the value area (value 80010..80060, price 80000) the poke is not used", len(find(Z2, T, R2b, 'S2')) == 0)
    k2 = int(E2.ns_k.iloc[0])
    def bond(out_at=None, hi=False):
        n = k2 + (np.arange(-40, 40)) * MIN; h, lo = np.full(80, 110.5), np.full(80, 110.0)
        if out_at is not None:
            (h if hi else lo)[40 + out_at] = 111.0 if hi else 109.5
        return dict(ns=n, high=h, low=lo)
    a2 = lambda zn, eu: refusals(E2, R2, es([]), {'ZN': zn, '6E': eu}).arm.iloc[0]
    chk('the note and the euro both inside their half-hour range: refused. Either one outside it during the poke (high or low): joined. Outside only after the reclaim bar: refused. A missing market: no reading',
        a2(bond(), bond()) == 'refused' and a2(bond(1), bond()) == 'joined' and a2(bond(), bond(2, True)) == 'joined' and a2(bond(4), bond()) == 'refused' and a2(bond(), dict(ns=np.array([], np.int64), high=np.array([]), low=np.array([]))) == 'no reading')
    X2 = context(Z2, E2, R2); X1 = context(Z, E, R)
    chk("context: the 11:00 fade short at 80020 inside yesterday's value 79950..80060 reads 'inside'; with value 79900..80010 it is 'responsive' (selling above value); with value 80030..80200 'initiating' (selling below value)",
        X2.cbot.iloc[0] == 'inside' and context(Z2, E2, {**R2, t1_: {**R2[t1_], 'yva': (80010, 79900)}}).cbot.iloc[0] == 'responsive' and context(Z2, E2, {**R2, t1_: {**R2[t1_], 'yva': (80200, 80030)}}).cbot.iloc[0] == 'initiating')
    chk('context: value migrating has no reading for a poke before 10:30 (S1)', np.isnan(X1.value_with.iloc[0]) and X2.bal5.iloc[0] == 0.0)
    R5 = {k: dict(v) for k, v in R2.items()}; R5[t1_]['b5'] = (80060.0, 79950.0); E5 = find(Z2, T, R5, 'B5')
    chk('B5 uses the balance edges the same way (top 80060): the same short, and it carries no other-market sign', len(E5) == 1 and -E5.entry.iloc[0] == 80020 and refusals(E5, R5, es([]), {}).arm.iloc[0] == 'all')
    m = GS.mde(np.full(200, 0.10)); chk(f"planning power: 200 trades risking 10% of ADR20 find {m['finds_adr']:.4f} of ADR20", abs(m['finds_adr'] - 2.1232 * np.sqrt(2) * 0.10 / np.sqrt(200)) < 1e-9)
    try:
        other('RTY', '2018-01-01', '2025-05-17'); chk('the other-market loader refuses anything after 2025-05-16', False)
    except AssertionError:
        chk('the other-market loader refuses anything after 2025-05-16', True)
    print(f'{sum(ok)} of {len(ok)} passed'); assert all(ok)


def dryrun():
    """The whole power and run path on made-up bars for every market: no market data, no look."""
    import tempfile
    global OUT, load_all, ARM_MIN
    ARM_MIN = 1                                                                 # made-up markets are unrelated, so 'joined' is rare: the floor is for real data
    OUT = tempfile.mkdtemp(prefix='failed_breaks_dry_', dir=os.environ.get('DRY_DIR')); rng = np.random.default_rng(11)
    def fake():
        B, ES = L.synthetic('NQ', n_days=900, seed=31, step=6.0), L.synthetic('ES', n_days=900, seed=32, step=2.0); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)})
        fl = lambda s: (lambda X: dict(ns=X.ns.to_numpy(), high=X.high.to_numpy() * 0.25, low=X.low.to_numpy() * 0.25))(L.synthetic('ES', n_days=900, seed=s, step=2.0))
        return B, Vv, ES, {'RTY': fl(33), 'ZN': fl(34), '6E': fl(35)}
    load_all = fake; L.log_look = lambda lk: 0; Ev, T, _ = build(*fake()); L.jd(dict(counts=counts(Ev)), os.path.join(OUT, 'power.json')); run()
    r = json.load(open(os.path.join(OUT, 'result.json'))); assert all(r[s]['verdict'] in ('PASSES THE RAW SCREEN', 'LEAN', 'NOT SHOWN') for s in SITS)
    print('DRY RUN OK (made-up bars; the numbers above mean nothing):', OUT, '| null z of each refused arm', {s: round(r[s]['mean'] / max(r[s]['se'], 1e-12), 2) for s in SITS})


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run, 'audit': audit, 'dryrun': dryrun}[sys.argv[1]]()
