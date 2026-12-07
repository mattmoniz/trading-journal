#!/usr/bin/env python3
"""Register row 362: THE SHAKEOUT IN A QUIET GRIND UP (situation 4 of docs/FIELD_GUIDE_DECISION_POINTS_20261207.md; the user's pick, 2026-12-07).
Plan: docs/GRIND_SHAKEOUT_PREREG_20261207.md. Stages: selftest | power | run | audit | dryrun.

The situation, in order (every sign is known at the close of the bar that completes it; one-minute bars are stamped at their START, cv-118):
  STATE    the grind-up rule's own state is on: the latest confirmed swing low today is a 2nd+ strict higher low in a quiet tape
           (scripts/grind_up, events_10y.parquet, outcome-blind; reused, not rewritten: hr-022).
  FLUSH    10:00-15:00 New York, a one-minute bar CLOSES below the cash session's VWAP after a close at or above it.
  REFUSAL  from the flush start through the reclaim bar: ES does not undercut its lowest low of the hour before, AND the front VIX future
           does not exceed its highest high of the half hour before.
  RECLAIM  within 30 minutes of the flush start a bar closes back above VWAP.
  TRADE    long at the next bar's open (by 15:30); wrong one tick under the flush low; target twice the risk; else out at the 15:59 open.
The user's added sign, 2026-12-07: VALUE MIGRATING. The cash session's developing value area (the port of the live computeProfile) at the
flush start against the one 60 minutes earlier (or at 10:00): its middle higher = value migrating up.
Arms: REFUSED (the situation), JOINED (same flush and reclaim in a grind, ES or the VIX future did not refuse), and the same on bars with the state OFF.
Nothing after 2025-05-16 is read. The power stage reads entries and stops only (known at entry), no outcome."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402

V = L.V
for _p in ('msm', 'ml_meta_labeling'):
    sys.path.insert(0, os.path.join(V.ROOT, 'scripts', _p))
from audit_value_area import compute_profile  # noqa: E402  (port of server/services/developingValueService.js computeProfile)

OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'grind_shakeout')
LO, HI, HALF, ALPHA = '2016-09-09', '2025-05-16', '2021-01-01', 0.10
ADR_NOW, COST_PTS, LADDER_PTS = 910.4, 1.5, (1.0, 1.5, 2.5)
COST_NOW = COST_PTS / ADR_NOW
C0, C1, F0, F1 = 570, 959, 600, 900                        # cash minutes 09:30..15:59; a flush may start 10:00..15:00
RECLAIM, LAST_ENTRY, EXIT_ET, MIN_RISK, RR = 30, 930, 959, 0.03, 2.0
ES_BACK, VX_BACK, VAL_BACK, VX_TICK = 60, 30, 60, 0.05
ERAS = (('2016-19', '2016-01-01', '2019-12-31'), ('2020-22', '2020-01-01', '2022-12-31'), ('2023-25', '2023-01-01', '2025-12-31'))
EVENTS_10Y = os.path.join(V.ROOT, 'scratch', 'grind_up', 'events_10y.parquet')
BARS_1M = os.path.join(V.ROOT, 'scratch', 'stat_model', 'bars_1m')
DAILY_VX = os.path.join(V.ROOT, 'scratch', 'quant', 'panel', 'daily_VX.parquet')
CUT_NS = pd.Timestamp('2025-05-17', tz='UTC').value        # no VIX-future bar at or after this instant is kept


def _ns(idx):
    ts = pd.DatetimeIndex(idx); return (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).as_unit('ns').asi8


def volumes(root, lo, hi):
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); assert b <= pd.Timestamp(L.HI)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['volume', 'bid_volume', 'ask_volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert td.min() >= a and td.max() <= b
    return pd.DataFrame({'ns': _ns(d.index), 'vol': d.volume.to_numpy(float), 'bid': d.bid_volume.to_numpy(float), 'ask': d.ask_volume.to_numpy(float)})


def cash(B, Vv):
    """Pure: the cash-hours bars with volume and the session VWAP as known at each bar's CLOSE (typical price x volume, cumulated from 09:30), in ticks."""
    Z = B[(B.et >= C0) & (B.et <= C1)].merge(Vv, on='ns', how='left').sort_values('ns', kind='stable').reset_index(drop=True); Z['vol'] = Z.vol.fillna(0.0)
    pv = ((Z.high + Z.low + Z.close) / 3.0 * Z.vol).groupby(Z.trade_date).cumsum(); cw = Z.vol.groupby(Z.trade_date).cumsum()
    Z['vwap'] = np.where(cw > 0, pv / cw.where(cw > 0, 1.0), np.nan)
    for x in ('bid', 'ask'):
        if x not in Z.columns:
            Z[x] = np.nan
    return Z


def state_from(G):
    """Pure: the grind-up rule's LOW confirmations -> {trade date: (the New York minute at which each is known, is it a grind entry: k >= 2 and quiet, the low's wick in ticks)}.
    T counts seconds from the 18:00 session open to the END of the confirming bar (cv-119), so (T / 60 + 1080) mod 1440 is the start minute of the next bar."""
    G = G[G.side == 1]; w = G.swing_wick if 'swing_wick' in G.columns else pd.Series(np.nan, index=G.index)
    G = G.assign(td=pd.to_datetime(G.date.astype(str)), m=((G['T'] // 60 + 1080) % 1440).astype(int), on=((G.k >= 2) & (G.quiet == True)), wick=np.rint(w.astype(float) / L.TICK['NQ'])).sort_values(['td', 'm'], kind='stable')  # noqa: E712
    return {td: (g.m.to_numpy(), g.on.to_numpy(bool), g.wick.to_numpy(float)) for td, g in G.groupby('td')}


def grind_state(lo, hi):
    G = pd.read_parquet(EVENTS_10Y, columns=['date', 'T', 'side', 'k', 'quiet', 'swing_wick']); d = pd.to_datetime(G.date.astype(str)); G = G[(d >= pd.Timestamp(lo)) & (d <= pd.Timestamp(hi))]
    assert len(G) and pd.to_datetime(G.date.astype(str)).max() <= pd.Timestamp(L.HI)
    return state_from(G)


def state_at(St, td, et):
    """The state at the CLOSE of each bar (bar start minute et): the latest low confirmation known by minute et + 1."""
    v = St.get(td); et = np.asarray(et)
    if v is None or not len(v[0]):
        return np.zeros(len(et), bool)
    i = np.searchsorted(v[0], et + 1, side='right') - 1
    return np.where(i >= 0, v[1][np.maximum(i, 0)], False)


def last_low(St, td, et_bar):
    """The wick (ticks) of the latest low confirmation known by the close of the bar that starts at minute et_bar; NaN when there is none."""
    v = St.get(td)
    if v is None or not len(v[0]):
        return np.nan
    i = int(np.searchsorted(v[0], et_bar + 1, side='right')) - 1
    return float(v[2][i]) if i >= 0 else np.nan


def find(Z, T, St, grind):
    """One event a session: the first flush (a close under VWAP after a close at or above it, start 10:00..15:00) that begins with the state on (grind=True) or off
    (the control), closes back above VWAP within RECLAIM minutes, is entered on the very next minute by 15:30, and risks at least MIN_RISK of ADR20.
    Reads nothing after the entry bar's open."""
    rows = []
    for td, g in Z.groupby('trade_date', sort=True):
        if td not in T.index or not bool(T.usable[td]) or not np.isfinite(T.adr[td]):
            continue
        et, o, l, c, vw, ns, bid, ask, gi = tuple(g[x].to_numpy() for x in ('et', 'open', 'low', 'close', 'vwap', 'ns', 'bid', 'ask')) + (g.index.to_numpy(),)
        adr, st, n, k = float(T.adr[td]), state_at(St, td, g.et.to_numpy()), len(g), 1
        while k < n - 1:
            if F0 <= et[k] <= F1 and np.isfinite(vw[k]) and np.isfinite(vw[k - 1]) and c[k] < vw[k] and c[k - 1] >= vw[k - 1] and bool(st[k - 1]) == grind:
                j = None
                for q in range(k + 1, n):
                    if et[q] - et[k] > RECLAIM:
                        break
                    if c[q] > vw[q]:
                        j = q; break
                if j is not None and j + 1 < n and et[j + 1] == et[j] + 1 and et[j + 1] <= LAST_ENTRY:
                    e, stop = int(o[j + 1]), int(l[k:j + 1].min()) - 1
                    if e - stop > 0 and (e - stop) / adr >= MIN_RISK:
                        dl = bool(np.isfinite(bid[k:j + 1]).all() and np.isfinite(ask[k:j + 1]).all())
                        rows.append(dict(trade_date=td, ik=int(gi[k]), ij=int(gi[j]), ie=int(gi[j + 1]), ns_k=int(ns[k]), ns_j=int(ns[j]), ns_e=int(ns[j + 1]), et_k=int(et[k]), et_e=int(et[j + 1]),
                                         entry=e, stop=stop, risk=e - stop, adr=adr, mins=int(et[j] - et[k]), flush_low=stop + 1, last_low=last_low(St, td, int(et[k - 1])),
                                         delta_ok=float(bid[k:j].sum() > ask[k:j].sum() and ask[j] > bid[j]) if dl else np.nan))
                        break
                    k = j + 1; continue
            k += 1
    return pd.DataFrame(rows)


def _ext(ns, val, a, b, fn):
    i, j = np.searchsorted(ns, a), np.searchsorted(ns, b)
    return float(fn(val[i:j])) if j > i else np.nan


def refusals(Ev, ES, VX, VXc):
    """Pure. ES holds: its lowest low from the flush start through the reclaim bar is not under its lowest low of the ES_BACK minutes before. The VIX future is calm:
    its highest high in the same window is not above its highest high of the VX_BACK minutes before. Arm = refused (both), joined (a reading says otherwise), no reading."""
    ens, elo = ES.ns.to_numpy(), ES.low.to_numpy(); out = []
    for r in Ev.itertuples():
        a, b = r.ns_k, r.ns_j + L.MIN; v = VX.get(VXc.get(r.trade_date)); vd = vb = np.nan
        if v is not None:
            vd, vb = _ext(v[0], v[1], a, b, np.max), _ext(v[0], v[1], a - VX_BACK * L.MIN, a, np.max)
        out.append((_ext(ens, elo, a, b, np.min), _ext(ens, elo, a - ES_BACK * L.MIN, a, np.min), vd, vb))
    X = pd.DataFrame(out, columns=['es_dur', 'es_bef', 'vx_dur', 'vx_bef'], index=Ev.index); Ev = pd.concat([Ev, X], axis=1)
    eo, vo = X.es_dur.notna() & X.es_bef.notna(), X.vx_dur.notna() & X.vx_bef.notna()
    Ev['es_holds'], Ev['vx_calm'] = np.where(eo, X.es_dur >= X.es_bef, np.nan), np.where(vo, X.vx_dur <= X.vx_bef, np.nan)
    Ev['arm'] = np.where(~(eo & vo), 'no reading', np.where((Ev.es_holds == 1) & (Ev.vx_calm == 1), 'refused', 'joined'))
    return Ev


def vx_front(lo, hi):
    """The front VIX future's one-minute highs (integer ticks) per contract, and the front contract of each trade date. Bars from 2025-05-17 on are dropped at once."""
    D = pd.read_parquet(DAILY_VX, columns=['contract']); D = D[(D.index >= pd.Timestamp(lo)) & (D.index <= pd.Timestamp(hi))]; assert D.index.max() <= pd.Timestamp(L.HI); VX = {}
    for c in sorted(set(D.contract.dropna())):
        p = os.path.join(BARS_1M, f'{c}_FUT_CFE.parquet')
        if os.path.exists(p):
            d = pd.read_parquet(p, columns=['high']); ns = _ns(d.index); keep = ns < CUT_NS; o = np.argsort(ns[keep], kind='stable')
            VX[c] = (ns[keep][o], np.rint(d.high.to_numpy(float)[keep][o] / VX_TICK).astype(np.int64)); assert not len(VX[c][0]) or VX[c][0].max() < CUT_NS
    return VX, {pd.Timestamp(t): c for t, c in zip(D.index, D.contract)}


def _value_up(hp, lp, vol, et, a, k):
    """Developing cash value area from 09:30 (index a) to the bar before k, against the same VAL_BACK minutes earlier (not before 10:00): (is its middle higher, the profile now).
    No reading (NaN) when fewer than 30 minutes separate the two (amendment A1: a flush right after 10:00 compared a profile with itself)."""
    cut = max(et[k] - VAL_BACK, F0); m = a + int(np.searchsorted(et[a:k], cut)); now = compute_profile(hp[a:k], lp[a:k], vol[a:k])
    then = compute_profile(hp[a:m], lp[a:m], vol[a:m]) if (et[k] - cut >= 30 and m - a >= 20) else None
    return (np.nan if now is None or then is None else float((now[1] + now[2]) > (then[1] + then[2]))), now


def _first(Z):
    return Z.groupby('trade_date').apply(lambda g: (int(g.index[0]), int(g.index[-1]) + 1)).to_dict()


def value_sign(Z, Ev, T):
    """The user's sign. Developing cash value area (computeProfile port; each bar's volume spread over its range, hr-021) at the flush start against 60 minutes earlier:
    middle higher = value migrating UP. Beside: is that middle above yesterday's value-area high."""
    hp, lp, vol, et, first = Z.high.to_numpy() * 0.25, Z.low.to_numpy() * 0.25, Z.vol.to_numpy(), Z.et.to_numpy(), _first(Z)
    days = list(T.index[T.usable]); up, above = [], []
    for r in Ev.itertuples():
        a = first[r.trade_date][0]; u, now = _value_up(hp, lp, vol, et, a, r.ik); up.append(u)
        i = days.index(r.trade_date) if r.trade_date in days else 0; y = compute_profile(*(x[first[days[i - 1]][0]:first[days[i - 1]][1]] for x in (hp, lp, vol))) if i > 0 and days[i - 1] in first else None
        above.append(np.nan if now is None or y is None else float((now[1] + now[2]) / 2.0 > y[1]))
    return Ev.assign(value_up=up, above_yday_value=above)


def _exit(o, h, l, c, et, td, i, s, tg):
    """From bar i: (exit price, why, bar). The stop first (a bar that OPENS through it fills at its open, cv-030; a bar that touches stop and target = the stop), the target
    when tg is given, else the open of the 15:59 bar, or the last cash close when the session ends earlier."""
    q = i
    while q < len(o) and td[q] == td[i]:
        if et[q] >= EXIT_ET:
            return int(o[q]), 'time', q
        if q > i and o[q] <= s:
            return int(o[q]), 'stop', q
        if l[q] <= s:
            return s, 'stop', q
        if tg is not None and h[q] >= tg:
            return tg, 'target', q
        q += 1
    return int(c[q - 1]), 'time', q - 1


def _runner(o, l, c, et, td, q, level, alive):
    """The runner after the target bar q, with its stop at `level`: out at the level (or at the open of a bar that opens under it), else the 15:59 open. alive=False: it was
    already taken out at the level inside the target bar."""
    if not alive:
        return level
    p = q + 1
    while p < len(o) and td[p] == td[q]:
        if et[p] >= EXIT_ET or o[p] <= level:
            return int(o[p])
        if l[p] <= level:
            return level
        p += 1
    return int(c[p - 1])


def walk(Z, Ev):
    """Pure, ticks, long. pnl = the trade as registered (stop, target at RR x risk, else the 15:59 open). pnl_stop_only = no target. Amendment A1, the user's runner, for a
    trade that reaches its target (one contract, so a runner = staying in): pnl_room = the stop moves up to entry + 1 x risk and the trade is held to the 15:59 open (it can
    give back half the banked gain); pnl_rebuy = the target IS taken, and if that minute closes above the target the trade is bought back at the next open (by 15:30) with
    its stop at the target, held to the 15:59 open (rebuy_in = 1; it pays a second round trip, charged in stats). A version that keeps the target AND stays in when the
    minute closes higher cannot be traded on one contract (it decides after the fact whether the target order was resting). it = the target bar, -1 if none."""
    o, h, l, c, et, td = (Z[x].to_numpy() for x in ('open', 'high', 'low', 'close', 'et', 'trade_date')); out = []
    for r in Ev.itertuples():
        i, e, s, tg = r.ie, r.entry, r.stop, r.entry + int(RR * r.risk); px, why, q = _exit(o, h, l, c, et, td, i, s, tg); pso, whyso, _ = _exit(o, h, l, c, et, td, i, s, None)
        room = rebuy = px - e; it, rin = -1, 0
        if why == 'target':
            it, lv, n = q, e + r.risk, q + 1
            # the target minute's own path is not known: a minute that opens above +1 x risk and trades under it is counted as stopped there (the cautious reading)
            room = _runner(o, l, c, et, td, q, lv, bool(c[q] >= lv and not (o[q] > lv and l[q] <= lv))) - e
            if c[q] > tg and n < len(o) and td[n] == td[q] and et[n] <= LAST_ENTRY:
                # the buy order is already sent: a next minute that opens at or under the target fills there and is stopped at once (no gain, one more round trip)
                rin = 1; rebuy = (tg - e) + (_exit(o, h, l, c, et, td, n, tg, None)[0] - int(o[n]) if o[n] > tg else 0)
        out.append(dict(pnl=px - e, pnl_why=why, pnl_stop_only=pso - e, pnl_stop_only_why=whyso, it=it, pnl_room=room, pnl_rebuy=rebuy, rebuy_in=rin))
    return pd.concat([Ev.reset_index(drop=True), pd.DataFrame(out)], axis=1)


def extension_signs(Z, Ev, St):
    """'Is an extension likely', read when the target is reached from bars CLOSED before the target bar: value still migrating up (the same rule as value_sign), the grind
    state on, and the target reached before noon. NaN for trades that never reach the target."""
    hp, lp, vol, et, first = Z.high.to_numpy() * 0.25, Z.low.to_numpy() * 0.25, Z.vol.to_numpy(), Z.et.to_numpy(), _first(Z); vu, so, bn = [], [], []
    for r in Ev.itertuples():
        if r.it < 0:
            vu.append(np.nan); so.append(np.nan); bn.append(np.nan); continue
        vu.append(_value_up(hp, lp, vol, et, first[r.trade_date][0], r.it)[0]); so.append(float(state_at(St, r.trade_date, [et[r.it - 1]])[0])); bn.append(float(et[r.it] < 720))
    return Ev.assign(ext_value_up=vu, ext_state_on=so, ext_before_noon=bn)


def build(B, Vv, ES, VX, VXc, St):
    """OUTCOME-BLIND: the events of both states with their readings (entry, stop and signs only; nothing after the entry bar's open)."""
    Z = cash(B, Vv); T = L.sessions(B, mask=(B.et >= C0) & (B.et <= C1), min_bars=300); parts = []
    for grind in (True, False):
        E = find(Z, T, St, grind)
        if len(E):
            parts.append(value_sign(Z, refusals(E, ES, VX, VXc), T).assign(grind=grind))
    Ev = pd.concat(parts, ignore_index=True); Ev['risk_adr'] = Ev.risk / Ev.adr; Ev['held'] = np.where(Ev.last_low.notna(), Ev.flush_low > Ev.last_low, np.nan)
    return Ev, T, Z


def score(Z, Ev, St):
    """The outcomes. Called only after the look is logged."""
    Ev = walk(Z, Ev); Ev['gross'], Ev['gross_stop_only'], Ev['R'] = Ev.pnl / Ev.adr, Ev.pnl_stop_only / Ev.adr, Ev.pnl / Ev.risk
    return extension_signs(Z, Ev, St)


def load_all():
    B = L.load('NQ', LO, HI); VX, VXc = vx_front(LO, HI)
    return B, volumes('NQ', LO, HI), L.load('ES', LO, HI), VX, VXc, grind_state(LO, HI)


def counts(Ev):
    G, C = Ev[Ev.grind], Ev[~Ev.grind]
    return dict(grind_flush_reclaims=int(len(G)), arms=G.arm.value_counts().to_dict(), value_up={str(k): int(v) for k, v in G.value_up.value_counts(dropna=False).items()},
                refused_by_year={str(k): int(v) for k, v in G[G.arm == 'refused'].groupby(G.trade_date.dt.year).size().items()}, no_grind_flush_reclaims=int(len(C)), no_grind_arms=C.arm.value_counts().to_dict(),
                risk_adr_median={a: float(G.risk_adr[G.arm == a].median()) for a in ('refused', 'joined')}, minutes_under_vwap_median=float(G.mins.median()),
                held_above_last_higher_low={str(k): int(v) for k, v in G.held.value_counts(dropna=False).items()}, sellers_then_buyers={str(k): int(v) for k, v in G.delta_ok.value_counts(dropna=False).items()},
                value_reading_refused={str(k): int(v) for k, v in G.value_up[G.arm == 'refused'].value_counts(dropna=False).items()})


def mde(risk_adr):
    """Planning figure, no outcome: with a 2-to-1 target a no-skill trade wins a third of the time, so its result has a spread of sqrt(2) x risk. What the test finds 80% of the
    time at one-sided 0.10 = 2.12 standard errors."""
    x = np.asarray(risk_adr, float); sd = float(np.sqrt(2.0 * np.mean(x ** 2))) if len(x) else np.nan
    return dict(n=int(len(x)), sd_adr=sd, finds_adr=float(2.1232 * sd / np.sqrt(max(len(x), 1))), finds_R=float(2.1232 * np.sqrt(2.0) / np.sqrt(max(len(x), 1))),
                cost_in_R=float(COST_NOW / np.mean(x)) if len(x) else np.nan)


def power():
    os.makedirs(OUT, exist_ok=True); Ev, T, _ = build(*load_all()); assert 'pnl' not in Ev.columns and Ev.trade_date.max() <= pd.Timestamp(HI); G = Ev[Ev.grind]
    res = dict(window=[LO, HI], sessions_usable=int(T.usable.sum()), counts=counts(Ev), T1_refused=mde(G.risk_adr[G.arm == 'refused']), T2_value_up=mde(G.risk_adr[G.value_up == 1]),
               T2_value_not=mde(G.risk_adr[G.value_up == 0]), first_vx_reading=str(G.trade_date[G.vx_calm.notna()].min()), adr_now=ADR_NOW, cost_now=COST_NOW)
    for k in ('T1_refused', 'T2_value_up'):
        res[k]['finds_usd_today'] = res[k]['finds_adr'] * ADR_NOW * 2.0
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1, default=str)[:3500])


def stats(Ev):
    def S(X, extra=None):
        x = X.gross.to_numpy(); r = L.summary(x, np.full(len(X), COST_NOW), X.trade_date.to_numpy(), HALF, (), X.adr.to_numpy(), extra)
        own = COST_PTS / (X.adr.to_numpy() * 0.25); w = X.pnl_why
        r.update(R_mean=float(X.R.mean()), target=float((w == 'target').mean()), stop=float((w == 'stop').mean()), timed=float((w == 'time').mean()), net_at_own_range=float((x - own).mean()),
                 usd_today=float((x.mean() - COST_NOW) * ADR_NOW * 2.0), win_usd_today=float(((x - COST_NOW)[x > COST_NOW]).mean() * ADR_NOW * 2.0) if (x > COST_NOW).any() else None,
                 loss_usd_today=float(((x - COST_NOW)[x <= COST_NOW]).mean() * ADR_NOW * 2.0) if (x <= COST_NOW).any() else None, stop_only_net=float(X.gross_stop_only.mean() - COST_NOW),
                 ladder_net_today={f'{p:g} pt': float((x - p / ADR_NOW).mean()) for p in LADDER_PTS}, risk_adr_median=float(X.risk_adr.median()),
                 eras={n: [int(k.sum()), float(x[k].mean()) if k.any() else None] for n, a, b in ERAS for k in [((X.trade_date >= pd.Timestamp(a)) & (X.trade_date <= pd.Timestamp(b))).to_numpy()]})
        return r

    def D(Xa, Xb):
        if len(Xa) < 5 or len(Xb) < 5:
            return dict(diff=None, p=1.0, ci90=None, n=[int(len(Xa)), int(len(Xb))])
        p, ci, d = L.diff_boot(Xa.gross.to_numpy(), Xa.trade_date.to_numpy(), Xb.gross.to_numpy(), Xb.trade_date.to_numpy()); return dict(diff=float(d), p=float(p), ci90=ci, n=[int(len(Xa)), int(len(Xb))])
    G, C = Ev[Ev.grind], Ev[~Ev.grind]; A, J = G[G.arm == 'refused'], G[G.arm == 'joined']; ex = D(A, J)
    t1 = S(A, dict(excess=ex['diff'] if ex['diff'] is not None else -1.0, excess_p=ex['p'], excess_ci90=ex['ci90'], joined=[int(len(J)), float(J.gross.mean()) if len(J) else None]))
    U, N = G[G.value_up == 1], G[G.value_up == 0]; t2 = D(U, N); t2.update(up=S(U) if len(U) >= 5 else None, not_up=[int(len(N)), float(N.gross.mean()) if len(N) else None])
    ps = [t1['p_one'], t2['p']]; order = np.argsort(ps); holm, run = [0.0, 0.0], 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (2 - rank) * ps[i])); holm[i] = run
    t1['holm_p'], t2['holm_p'] = holm; t1['verdict'] = L.verdict(t1, ALPHA)
    upok = t2['up'] is not None and t2['diff'] is not None and t2['diff'] > 0 and t2['up']['mean'] > 0
    t2['verdict'] = 'PASSES' if upok and t2['holm_p'] <= ALPHA else ('LEAN' if upok and t2['p'] <= ALPHA else 'NOT SHOWN')
    Cr, Cj = C[C.arm == 'refused'], C[C.arm == 'joined']
    beside = dict(all_grind_flush_reclaims=S(G), joined=S(J) if len(J) >= 5 else None, no_grind_refused=S(Cr) if len(Cr) >= 5 else None, no_grind_joined=S(Cj) if len(Cj) >= 5 else None,
                  grind_minus_no_grind_refused=D(A, Cr), es_holds_alone=D(G[G.es_holds == 1], G[G.es_holds == 0]), vx_calm_alone=D(G[G.vx_calm == 1], G[G.vx_calm == 0]),
                  above_yday_value=D(G[G.above_yday_value == 1], G[G.above_yday_value == 0]), refused_and_value_up=S(A[A.value_up == 1]) if (A.value_up == 1).sum() >= 5 else None,
                  refused_held_above_last_higher_low=S(A[A.held == 1]) if (A.held == 1).sum() >= 5 else None, held_minus_broke=D(G[G.held == 1], G[G.held == 0]),
                  sellers_then_buyers=D(G[G.delta_ok == 1], G[G.delta_ok == 0]))

    def RUN(X):
        Tt = X[X.pnl_why == 'target']
        if len(Tt) < 5:
            return None
        out = dict(n_trades=int(len(X)), n_target=int(len(Tt)))
        out['rebuys'] = int(Tt.rebuy_in.sum())
        for nm in ('room', 'rebuy'):
            fee = (lambda Y: Y.rebuy_in * COST_NOW * Y.adr) if nm == 'rebuy' else (lambda Y: 0.0)        # the second round trip, at today's cost
            ex = ((Tt['pnl_' + nm] - Tt.pnl - fee(Tt)) / Tt.risk).to_numpy(float); pv = 1.0 if np.allclose(ex, 0) else float(L.p_one(ex, Tt.trade_date.to_numpy())[0]); allx = float(((X['pnl_' + nm] - X.pnl - fee(X)) / X.adr).mean())
            out[nm] = dict(extra_R_per_target_trade=float(ex.mean()), p=pv, better=float((ex > 0).mean()), worse=float((ex < 0).mean()), extra_adr_per_trade=allx, extra_usd_today_per_trade=allx * ADR_NOW * 2.0)
        for sg in ('ext_value_up', 'ext_state_on', 'ext_before_noon'):
            a, b = Tt[Tt[sg] == 1], Tt[Tt[sg] == 0]; out[sg] = None
            if len(a) >= 5 and len(b) >= 5:
                ea, eb = ((a.pnl_room - a.pnl) / a.risk).to_numpy(float), ((b.pnl_room - b.pnl) / b.risk).to_numpy(float); pv, _, d = L.diff_boot(ea, a.trade_date.to_numpy(), eb, b.trade_date.to_numpy())
                out[sg] = dict(yes=[int(len(a)), float(ea.mean())], no=[int(len(b)), float(eb.mean())], diff=float(d), p=float(pv))
        return out
    return dict(T1=t1, T2=t2, beside=beside, runner=dict(the_situation=RUN(A), all_grind=RUN(G), every_flush_and_reclaim=RUN(Ev)))


def show(res):
    a, t2 = res['T1'], res['T2']; h = ' / '.join('n/a' if x is None else f'{x:+.4f}' for x in a['halves'])
    print(f"T1 the situation (refused): n {a['n']} | before costs {a['gross']:+.4f} of ADR20 | after today's cost {a['mean']:+.4f} (90% {a['ci90'][0]:+.4f} to {a['ci90'][1]:+.4f}), p {a['p_one']:.4f}, Holm {a['holm_p']:.4f}"
          f" | finds from {a['found_80pct']:.4f} | halves {h} | target {a['target']:.3f} stop {a['stop']:.3f} timed {a['timed']:.3f} | R {a['R_mean']:+.3f} | today's dollars {a['usd_today']:+.2f} (win {a['win_usd_today']}, loss {a['loss_usd_today']})")
    print(f"     against JOINED {a['excess']:+.4f} (p {a['excess_p']:.4f}); joined {a['joined']} | own-range cost {a['net_at_own_range']:+.4f} | stop only, held to the close {a['stop_only_net']:+.4f} | ladder {a['ladder_net_today']} | eras {a['eras']}")
    print(f"     VERDICT T1: {a['verdict']}")
    print(f"T2 value migrating up minus not: {t2['diff']} (p {t2['p']:.4f}, Holm {t2['holm_p']:.4f}), n {t2['n']} | up after cost {None if t2['up'] is None else round(t2['up']['mean'], 4)} | not up {t2['not_up']} | VERDICT T2: {t2['verdict']}")
    for k, v in res['beside'].items():
        print(f"     beside {k}: " + ('n/a' if v is None else (f"n {v['n']} after cost {v['mean']:+.4f} (p {v['p_one']:.3f}) R {v['R_mean']:+.3f}" if 'mean' in v else f"diff {v['diff']} p {v['p']:.3f} n {v['n']}")))
    for k, v in res['runner'].items():
        if v is None:
            print(f"     runner {k}: n/a"); continue
        print(f"     runner {k}: {v['n_target']} of {v['n_trades']} reached the target | room runner {v['room']['extra_R_per_target_trade']:+.3f} R a target trade (p {v['room']['p']:.3f}; better {v['room']['better']:.2f}, worse {v['room']['worse']:.2f}; {v['room']['extra_usd_today_per_trade']:+.2f} dollars over ALL trades)"
              f" | take the target and buy back ({v['rebuys']} times) {v['rebuy']['extra_R_per_target_trade']:+.3f} R (p {v['rebuy']['p']:.3f}; better {v['rebuy']['better']:.2f}, worse {v['rebuy']['worse']:.2f}; {v['rebuy']['extra_usd_today_per_trade']:+.2f} dollars over ALL trades)")
        print('        signs for the room runner (yes [n, extra R], no [n, extra R], p): ' + ' | '.join(f"{sg[4:]} {None if v[sg] is None else (v[sg]['yes'], v[sg]['no'], round(v[sg]['p'], 3))}" for sg in ('ext_value_up', 'ext_state_on', 'ext_before_noon')))


def run():
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first'; rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'refused: this look is spent (result.json exists)'
    lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(lk), 'refused: a look was already logged for this family (look.txt); outcomes are not read twice'
    data = load_all(); Ev, T, Z = build(*data); assert Ev.trade_date.max() <= pd.Timestamp(HI); G = Ev[Ev.grind]     # outcome-blind: entries, stops and signs only
    assert min((G.arm == 'refused').sum(), (G.arm == 'joined').sum(), (G.value_up == 1).sum(), (G.value_up == 0).sum()) >= 20, 'refused BEFORE the look: an arm has under 20 events'
    look = L.log_look(dict(family='grind_shakeout_20261207', dataWindow=f'{LO}..{HI}', kind='EXPLORE', tests=2, label='row 362: the shakeout in a quiet grind up (situation 4), and value migrating as a sign',
                           script='scripts/edge_plan/grind_shakeout.py', prereg='docs/GRIND_SHAKEOUT_PREREG_20261207.md', claimSlug='grind_shakeout_20261207', ref='register row 362', notes='NQ + ES + front VIX future, 2 counted tests, Holm 0.10'))
    open(lk, 'w').write(str(look)); print('look', look); Ev = score(Z, Ev, data[-1])
    Ev.to_parquet(os.path.join(OUT, 'events.parquet')); res = stats(Ev); res.update(look=look, counts=counts(Ev)); L.jd(res, rp); show(res)


def audit(n=120):
    """A second method on the raw file (float prices, a pandas loop per session, its own VWAP): a sample of saved grind events rebuilt from the flush start: the reclaim bar,
    entry, stop and result must agree within a fiftieth of a tick."""
    Ev = pd.read_parquet(os.path.join(OUT, 'events.parquet')); S = Ev[Ev.grind].sample(min(n, int(Ev.grind.sum())), random_state=3); bad = 0
    raw = pd.read_parquet(os.path.join(V.STITCHED, 'stitched_1m_NQ.parquet'), columns=['open', 'high', 'low', 'close', 'volume', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))]).sort_index()
    td = pd.to_datetime(raw.trade_date); assert td.min() >= pd.Timestamp(LO) and td.max() <= pd.Timestamp(HI); raw['t'] = raw.index.tz_convert('America/New_York').strftime('%H:%M'); by = dict(tuple(raw.groupby('trade_date')))
    for r in S.itertuples():
        g = by[pd.Timestamp(r.trade_date)]; g = g[(g.t >= '09:30') & (g.t <= '15:59')]; vw = (((g.high + g.low + g.close) / 3) * g.volume).cumsum() / g.volume.cumsum(); t = list(g.t)
        hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'; k = t.index(hm(r.et_k)); j = next(q for q in range(k + 1, len(g)) if g.close.iloc[q] > vw.iloc[q]); e = g.open.iloc[j + 1]; stop = g.low.iloc[k:j + 1].min() - 0.25
        ok = t[j + 1] == hm(r.et_e) and g.close.iloc[k] < vw.iloc[k] and g.close.iloc[k - 1] >= vw.iloc[k - 1] and abs(e / 0.25 - r.entry) < 0.02 and abs(stop / 0.25 - r.stop) < 0.02
        tg, px = e + RR * (e - stop), None
        for q in range(j + 1, len(g)):
            if t[q] >= '15:59':
                px = g.open.iloc[q]; break
            if q > j + 1 and g.open.iloc[q] <= stop:
                px = g.open.iloc[q]; break
            if g.low.iloc[q] <= stop:
                px = stop; break
            if g.high.iloc[q] >= tg:
                px = tg; break
        px = g.close.iloc[-1] if px is None else px; bad += 0 if (ok and abs((px - e) / 0.25 - r.pnl) < 0.02) else 1
    res = dict(sampled=int(len(S)), mismatch=int(bad)); L.jd(res, os.path.join(OUT, 'audit.json')); print(json.dumps(res))


def _toy():
    """A hand-made session for the self-test: every cash minute, price in ticks. 09:30-10:29 flat 80000 with a higher shelf, a flush at 10:30, a reclaim at 10:33."""
    idx = pd.date_range(pd.Timestamp('2021-03-02 18:00', tz='America/New_York'), periods=1380, freq='min').tz_convert('UTC'); px = np.full(1380, 80000.0); m = (np.arange(1380) + 1080) % 1440
    px[m >= 590] = 80040; px[(m >= 630) & (m <= 632)] = 79960; px[m >= 633] = 80060; px[m >= 700] = 80400
    d = pd.DataFrame({'contract': 'T', 'open': px * 0.25, 'high': (px + 2) * 0.25, 'low': (px - 2) * 0.25, 'close': px * 0.25, 'trade_date': pd.Timestamp('2021-03-03')}, index=idx)
    B = L.frame(d, 'NQ'); return B, pd.DataFrame({'ns': B.ns, 'vol': 100.0})


def selftest():
    ok = []
    def chk(name, cond):
        ok.append(bool(cond)); print(('ok   ' if cond else 'FAIL ') + name)
    B, Vv = _toy(); Z = cash(B, Vv); td = pd.Timestamp('2021-03-03'); T = pd.DataFrame({'usable': [True], 'adr': [1000.0]}, index=[td])
    St = state_from(pd.DataFrame({'date': ['2021-03-03'] * 2, 'T': [(600 - 1080 + 1440) * 60, (615 - 1080 + 1440) * 60], 'side': [1, 1], 'k': [1, 2], 'quiet': [True, True]}))
    chk('the state turns on at the minute its low confirmation is known (10:15), not before', not state_at(St, td, [613])[0] and state_at(St, td, [614])[0] and state_at(St, td, [640])[0])
    chk('VWAP at the first cash bar is that bar\'s typical price; it uses no later bar', abs(Z.vwap.iloc[0] - 80000) < 1e-9 and abs(cash(B[B.ns <= Z.ns.iloc[70]], Vv).vwap.iloc[70] - Z.vwap.iloc[70]) < 1e-9)
    E = find(Z, T, St, True); r = E.iloc[0] if len(E) else None
    chk('the toy flush is found: starts 10:30, reclaims 10:33, entered 10:34 at 80060, stop one tick under the flush low (79957), risk 103 ticks', r is not None and (r.et_k, r.et_e, r.entry, r.stop, r.risk) == (630, 634, 80060, 79957, 103))
    chk('with the state off the same flush is the control\'s event, and the grind arm finds none', len(find(Z, T, {}, True)) == 0 and len(find(Z, T, {}, False)) == 1)
    W = walk(Z, E); chk('the target (2 x risk = 80266) is reached when price steps to 80400: +206 ticks, reason target', (W.pnl.iloc[0], W.pnl_why.iloc[0]) == (206, 'target'))
    Z2 = Z.copy(); q = int(E.ie.iloc[0]) + 3; Z2.loc[q, ['high', 'low']] = [80300, 79950]; chk('a bar that touches target and stop counts as the stop', (walk(Z2, E).pnl.iloc[0], walk(Z2, E).pnl_why.iloc[0]) == (-103, 'stop'))
    Z3 = Z.copy(); Z3.loc[q, ['open', 'high', 'low', 'close']] = [79900, 79902, 79898, 79900]; chk('a bar that OPENS through the stop fills at its open, not at the stop', walk(Z3, E).pnl.iloc[0] == 79900 - 80060)
    Z4 = Z.copy(); Z4.loc[Z4.index > int(E.ie.iloc[0]), ['open', 'high', 'low', 'close']] = [80070, 80072, 80068, 80070]; chk('neither reached: out at the open of the 15:59 bar', (walk(Z4, E).pnl.iloc[0], walk(Z4, E).pnl_why.iloc[0]) == (10, 'time'))
    Z5 = Z.copy(); Z5.loc[Z5.index > int(E.ie.iloc[0]), ['open', 'high', 'low', 'close']] = [70000, 70002, 69998, 70000]; E5 = find(Z5, T, St, True)
    chk('no lookahead: bars after the entry bar\'s open do not change the event', len(E5) == 1 and (E5.iloc[0][['ik', 'ij', 'ie', 'entry', 'stop']] == E.iloc[0][['ik', 'ij', 'ie', 'entry', 'stop']]).all())
    T2 = T.copy(); T2['adr'] = 5000.0; chk('a flush that risks under 3% of ADR20 is not an event', len(find(Z, T2, St, True)) == 0)
    ns0 = int(E.ns_k.iloc[0]); mk = lambda lows: pd.DataFrame({'ns': ns0 + L.MIN * np.arange(-60, 5), 'low': lows})
    Eh = refusals(E, mk(np.r_[np.full(60, 100), np.full(5, 100)]), {'c': (ns0 + L.MIN * np.arange(-30, 5), np.r_[np.full(30, 50), np.full(5, 50)])}, {td: 'c'})
    Ej = refusals(E, mk(np.r_[np.full(60, 100), np.full(5, 99)]), {'c': (ns0 + L.MIN * np.arange(-30, 5), np.r_[np.full(30, 50), np.full(5, 50)])}, {td: 'c'})
    Ev2 = refusals(E, mk(np.r_[np.full(60, 100), np.full(5, 100)]), {'c': (ns0 + L.MIN * np.arange(-30, 5), np.r_[np.full(30, 50), np.full(5, 51)])}, {td: 'c'})
    chk('refusal arms: ES holding and the VIX future calm = refused; ES one tick lower = joined; the VIX future one tick higher = joined; no VIX-future bars = no reading',
        (Eh.arm.iloc[0], Ej.arm.iloc[0], Ev2.arm.iloc[0], refusals(E, mk(np.full(65, 100)), {}, {}).arm.iloc[0]) == ('refused', 'joined', 'joined', 'no reading'))
    chk('readings use nothing after the reclaim bar: an ES low one minute later changes nothing', refusals(E, mk(np.r_[np.full(64, 100), [1]]), {'c': (ns0 + L.MIN * np.arange(-30, 5), np.full(35, 50))}, {td: 'c'}).arm.iloc[0] == 'refused')
    Vs = value_sign(Z, E, T); chk('value migrating: the toy session stepped up at 09:50, so the value area at 10:30 sits above the one at 10:00', Vs.value_up.iloc[0] == 1.0)
    it = int(W.it.iloc[0]); chk('the runner on the toy: price holds 80400 to the close, so the room runner ends at +340 against +206 at the target; the buy-back enters and exits at 80400 (+206, one more round trip)', (W.pnl_room.iloc[0], W.pnl_rebuy.iloc[0], W.rebuy_in.iloc[0]) == (340, 206, 1) and Z.et.iloc[it] == 700)
    Z5 = Z.copy(); Z5.loc[Z5.index > it + 1, ['open', 'high', 'low', 'close']] = [80500, 80502, 80498, 80500]; W5 = walk(Z5, E)
    chk('price goes on to 80500: the room runner +440, the buy-back +206 + 100', (W5.pnl_room.iloc[0], W5.pnl_rebuy.iloc[0]) == (440, 306))
    Z6 = Z.copy(); Z6.loc[it + 1, ['open', 'high', 'low', 'close']] = [80400, 80402, 80198, 80200]; Z6.loc[Z6.index > it + 1, ['open', 'high', 'low', 'close']] = [80200, 80202, 80198, 80200]; W6 = walk(Z6, E)
    chk('price falls back through the target but not to +1 x risk: the room runner rides to the close (+140); the buy-back, bought at 80400, is stopped at the target (+206 - 134)', (W6.pnl_room.iloc[0], W6.pnl_rebuy.iloc[0], W6.pnl.iloc[0]) == (140, 72, 206))
    Z7 = Z.copy(); Z7.loc[it + 1, ['open', 'high', 'low', 'close']] = [80400, 80402, 80098, 80100]; Z7.loc[Z7.index > it + 1, ['open', 'high', 'low', 'close']] = [80100, 80102, 80098, 80100]; W7 = walk(Z7, E)
    chk('price falls to +1 x risk: the room runner is out there (+103)', (W7.pnl_room.iloc[0], W7.pnl_rebuy.iloc[0]) == (103, 72))
    Z9 = Z.copy(); Z9.loc[it, ['open', 'high', 'low', 'close']] = [80060, 80300, 80058, 80200]; Z9.loc[Z9.index > it, ['open', 'high', 'low', 'close']] = [80200, 80202, 80198, 80200]; W9 = walk(Z9, E)
    chk('the target minute closes back under the target: the target stays banked and there is NO buy-back', (W9.pnl.iloc[0], W9.pnl_rebuy.iloc[0], W9.rebuy_in.iloc[0], W9.pnl_room.iloc[0]) == (206, 206, 0, 140))
    Z10 = Z.copy(); Z10.loc[it, ['open', 'high', 'low', 'close']] = [80200, 80300, 80100, 80250]; W10 = walk(Z10, E)
    chk('a target minute that opens above +1 x risk and trades under it counts the room runner as stopped there (+103), whatever its close', (W10.pnl.iloc[0], W10.pnl_room.iloc[0]) == (206, 103))
    Z11 = Z.copy(); Z11.loc[Z11.index > it, ['open', 'high', 'low', 'close']] = [80200, 80202, 80198, 80200]; W11 = walk(Z11, E)
    chk('the target minute closes above the target but the next opens under it: the buy-back still fills and is stopped at once (no gain, its round trip charged)', (W11.pnl_rebuy.iloc[0], W11.rebuy_in.iloc[0]) == (206, 1))
    W0 = walk(Z4, E); chk('a trade that never reaches its target has no runner: both versions equal the trade', (W0.pnl_room.iloc[0], W0.pnl_rebuy.iloc[0], W0.rebuy_in.iloc[0], W0.it.iloc[0]) == (10, 10, 0, -1))
    Xs = extension_signs(Z, W, St); chk('extension signs are read from bars closed before the target bar: the state is on, it is before noon', (Xs.ext_state_on.iloc[0], Xs.ext_before_noon.iloc[0]) == (1.0, 1.0) and np.isnan(extension_signs(Z, W.assign(it=-1), St).ext_state_on.iloc[0]))
    E10 = E.copy(); E10['ik'] = int(Z.index[Z.et == 610][0]); chk('value migrating has NO reading for a flush before 10:30 (it would compare a profile with itself)', np.isnan(value_sign(Z, E10, T).value_up.iloc[0]))
    Sw = lambda wick: state_from(pd.DataFrame({'date': ['2021-03-03'], 'T': [(615 - 1080 + 1440) * 60], 'side': [1], 'k': [2], 'quiet': [True], 'swing_wick': [wick]}))
    chk('the last higher low is carried: a flush low of 79958 ticks is under a low at 20000.00 and above one at 19980.00', find(Z, T, Sw(20000.0), True).last_low.iloc[0] == 80000 and find(Z, T, Sw(19980.0), True).last_low.iloc[0] == 79920 and find(Z, T, Sw(20000.0), True).flush_low.iloc[0] == 79958)
    m = mde(np.full(200, 0.10)); chk('planning power: 200 trades risking 10% of ADR20 find 0.0212 of ADR20 (0.212 R)', abs(m['finds_adr'] - 0.02123) < 1e-4 and abs(m['finds_R'] - 0.2123) < 1e-3)
    chk('cost at today\'s range: 1.5 points on 910.4 = 0.00165', abs(COST_NOW - 0.0016476) < 1e-6)
    try:
        L.load('NQ', '2016-09-09', '2025-05-17'); chk('the loader refuses anything after 2025-05-16', False)
    except AssertionError:
        chk('the loader refuses anything after 2025-05-16', True)
    print(f'{sum(ok)} of {len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def dryrun():
    """The whole power and run path on made-up bars, made-up grind confirmations and a made-up VIX future: no market data, no look."""
    import tempfile
    global OUT, load_all
    OUT = tempfile.mkdtemp(prefix='shakeout_dry_', dir=os.environ.get('DRY_DIR')); rng = np.random.default_rng(11)
    def fake():
        B, ES = L.synthetic('NQ', n_days=420, seed=21, step=6.0), L.synthetic('ES', n_days=420, seed=22, step=2.0); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)})
        days = sorted(B.trade_date.unique()); G = pd.DataFrame([dict(date=str(pd.Timestamp(d).date()), T=int((mm - 1080 + 1440) * 60), side=1, k=int(rng.integers(0, 4)), quiet=bool(rng.random() < 0.7)) for d in days for mm in sorted(rng.integers(600, 900, 6))])
        vx = L.synthetic('ES', n_days=420, seed=23, step=1.0); return B, Vv, ES, {'SYN': (vx.ns.to_numpy(), vx.high.to_numpy())}, {pd.Timestamp(d): 'SYN' for d in days}, state_from(G)
    load_all = fake; L.log_look = lambda lk: 0; Ev, T, _ = build(*fake()); L.jd(dict(counts=counts(Ev)), os.path.join(OUT, 'power.json')); run()
    r = json.load(open(os.path.join(OUT, 'result.json'))); assert r['T1']['verdict'] in ('PASSES THE RAW SCREEN', 'LEAN', 'NOT SHOWN') and r['T2']['verdict'] in ('PASSES', 'LEAN', 'NOT SHOWN')
    print('DRY RUN OK (made-up bars; the numbers above mean nothing):', OUT, '| null z of the refused arm', round(r['T1']['mean'] / max(r['T1']['se'], 1e-12), 2))


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run, 'audit': audit, 'dryrun': dryrun}[sys.argv[1]]()
