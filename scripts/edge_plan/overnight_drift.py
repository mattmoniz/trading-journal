#!/usr/bin/env python3
"""Row 506 (docs/OVERNIGHT_DRIFT_PREREG_20261213.md): the overnight drift on NQ (Boyarchenko, Larsen and Whelan, NY Fed Staff Report 917), the raw move first, no stop or target.
  OD   long 02:00 -> 03:00 New York every night.
  BtD  long 01:30 -> 03:30 New York only when the previous trading day's closing hour was SOLD: relative signed volume = sum(ask_volume - bid_volume) / sum(volume) over the
       1-minute bars that START 15:15..16:14 New York on the previous trading day (Friday for a Monday night) is below zero; no volume in that hour = no trade.
Entry / exit = the open of the first bar that starts within 4 minutes after the clock; a night with either bar missing is skipped. A night = the trade date of its 02:00 bar.
Counted: 2 tests (OD, BtD), NQ after costs, one-sided, Holm 0.10, verdict by screen_lib.verdict. Cost = 1.5 points on one MNQ (ES 1.2 on one MES) as a share of the stat book's
ADR20 for the next session (adr20_next.json, read, never typed). Beside, counted 0: ES, before costs, cost ladder, clock baseline (the same hold started at every other hourly
overnight clock 18:00..07:00 that does not overlap the tested window), 01:30-03:30 every night, both windows after a BOUGHT close, hour map, years, halves, dollars, worst night,
correlation with the same date's 09:30-16:00 move. Stages: selftest | power (no signed outcome read) | run. Explore years only: vault_before..2025-05-16."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import euro_london_fix as EF  # noqa: E402  (row 360: the halves date and alpha; hr-022)
import screen_lib as L  # noqa: E402

V = L.V
FAMILY = CLAIM = 'overnight_drift_20261213'; PREREG = 'docs/OVERNIGHT_DRIFT_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/overnight_drift.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'overnight_drift')
ADR_FILE = os.path.join(V.ROOT, 'scratch', 'calendar_vault', 'forward', 'adr20_next.json')
HI, HALF, ALPHA, TICK, NY = L.HI, EF.HALF, EF.ALPHA, L.TICK, 'America/New_York'
GRACE, SIG = 4, (915, 974)                                  # a clock's bar = the first bar starting within 4 minutes after it; signal bars start 15:15..16:14 New York
HOURS = [h * 60 for h in (18, 19, 20, 21, 22, 23)] + [h * 60 for h in range(0, 8)]       # hourly overnight clocks 18:00 .. 07:00 New York (14)
MINS = sorted(set(HOURS + [90, 210, 570, 960]))             # every clock read: the hours, 01:30, 03:30 and the day session's 09:30 / 16:00
COST_PTS, LADDER = {'NQ': 1.5, 'ES': 1.2}, (0.0, 1.0, 1.5, 2.5, 4.0)    # round trip in index points (prereg section 3); the ladder is NQ's, used for both
USD = {'NQ': (2.0, 3.00), 'ES': (5.0, 6.00)}                # dollars a point on the micro, round-trip dollars (= COST_PTS x dollars a point)
LEGS = {'OD': (120, 60, None), 'BtD': (90, 120, 'sold')}    # trade: (entry minute New York, hold minutes, condition)


def guard(root, lo, hi):
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); vb = pd.Timestamp(json.load(open(L.MANIFEST))['vault_before'][root])
    assert b <= pd.Timestamp(HI) and b < pd.Timestamp(V.SEALED[0]) and a >= vb, f'refused: {root} {lo}..{hi} (nothing after {HI}, nothing inside the vault)'


def read_flow(root, lo, hi):
    """bid / ask / total volume of the signal bars (start 15:15..16:14 New York) of trade dates lo..hi, straight from the same stitched store the kit loads (same date guard)."""
    guard(root, lo, hi); a, b = pd.Timestamp(lo), pd.Timestamp(hi)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['volume', 'bid_volume', 'ask_volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    assert len(d) and pd.to_datetime(d.trade_date).max() <= b
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).as_unit('ns'); et = ts.tz_convert(NY); m = np.asarray(et.hour * 60 + et.minute)
    k = (m >= SIG[0]) & (m <= SIG[1])
    return pd.DataFrame({'ns': ts.asi8[k], 'vol': d.volume.to_numpy(float)[k], 'askv': d.ask_volume.to_numpy(float)[k], 'bidv': d.bid_volume.to_numpy(float)[k]})


def calendar(root):
    """Every trade date of the market's roll calendar up to the explore end (only the dates, to name 'the previous trading day'; no bar of the vault is read)."""
    c = pd.to_datetime(pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date']).trade_date)
    return np.sort(c[c <= pd.Timestamp(HI)].unique())


def adr_today(root):
    return float(json.load(open(ADR_FILE))['markets'][root]['adr20'])


def cost_share(root, adr_pts):
    return COST_PTS[root] / adr_pts


def rsv_table(B, cal):
    """Per trade date D: the relative signed volume of the PREVIOUS trading day's signal hour (previous = the date before D in the calendar), its last bar's start time, the number of
    bars used and its contract. NaN when that day has no signal bars, no volume, or is not in B (thin-front days are dropped by the kit)."""
    Z = B[(B.et >= SIG[0]) & (B.et <= SIG[1])]; g = Z.groupby('trade_date', sort=True)
    S = pd.DataFrame({'num': (Z.askv - Z.bidv).groupby(Z.trade_date).sum(), 'vol': g.vol.sum(), 'n': g.size(), 'last': g.ns.max(), 'ctr': g.contract.last()})
    S['rsv'] = (S.num / S.vol).where(S.vol > 0); S['last'] = pd.to_datetime(S['last'], unit='ns')
    idx = pd.DatetimeIndex(np.sort(B.trade_date.unique())); pv = pd.Series(cal[:-1], index=pd.DatetimeIndex(cal[1:])); prev = pv.reindex(idx).to_numpy()
    return pd.DataFrame({'rsv': S.rsv.reindex(prev).to_numpy(), 'sig_last': S['last'].reindex(prev).to_numpy(), 'sig_n': S.n.reindex(prev).to_numpy(), 'sig_ctr': S.ctr.reindex(prev).to_numpy(),
                         'prev': prev, 'ctr': B.groupby('trade_date').contract.first().reindex(idx).to_numpy()}, index=idx)


def sold(R):
    return (R.rsv < 0) & (R.sig_ctr == R.ctr)


def bought(R):
    return (R.rsv > 0) & (R.sig_ctr == R.ctr)


def opens(B):
    """Per trade date, for each clock in MINS: the open (ticks) and start time of the first bar that starts within GRACE minutes after it (NaN / NaT when none)."""
    Z = B[(B.et % 30) <= GRACE]; Z = Z.assign(m=(Z.et // 30) * 30, t=pd.to_datetime(Z.ns, unit='ns')); g = Z[Z.m.isin(MINS)].groupby(['trade_date', 'm'], sort=True); idx = pd.DatetimeIndex(np.sort(B.trade_date.unique()))
    return g.open.first().unstack('m').astype(float).reindex(index=idx, columns=MINS), g.t.first().unstack('m').reindex(index=idx, columns=MINS)


def base_starts(start, hold):
    """The clock baseline's start hours: hourly clocks 18:00..07:00 whose hold ends by 07:00 and does not overlap the tested window [start, start + hold)."""
    t0 = (start - 1080) % 1440
    return [m for m in HOURS if (m - 1080) % 1440 + hold <= 780 and not ((m - 1080) % 1440 < t0 + hold and t0 < (m - 1080) % 1440 + hold)]


def leg(O, N, T, R, start, hold, cond=None):
    """One trade list: every usable night with a known ADR20, both bars present and the condition true. gross = (exit open - entry open) / ADR20 of the night's session (the kit's
    unit); base = the mean of the same-hold move over the baseline starts, as a share of the same ADR20. A condition built from the previous day's bars must end before the entry bar."""
    adr = T.adr.reindex(O.index); x = (start + hold) % 1440
    ok = T.usable.reindex(O.index).fillna(False).to_numpy(bool) & adr.notna().to_numpy() & O[start].notna().to_numpy() & O[x].notna().to_numpy()
    if cond is not None:
        ok &= cond.reindex(O.index).fillna(False).to_numpy(bool)
    W = pd.DataFrame({m: O[(m + hold) % 1440] - O[m] for m in base_starts(start, hold)}, index=O.index)
    G = pd.DataFrame({'gross': (O[x] - O[start]) / adr, 'base': W.mean(axis=1) / adr, 'n_base': W.notna().sum(axis=1), 'adr': adr, 'e_t': N[start], 'x_t': N[x], 'e_px': O[start], 'x_px': O[x]})[ok]
    if R is not None:
        G['rsv'] = R.rsv.reindex(G.index); G['sig_last'] = R.sig_last.reindex(G.index)
        if cond is not None:
            assert bool((G.sig_last.notna() & (G.sig_last < G.e_t)).all()), 'lookahead: the signal hour does not end before the entry bar'
    assert bool((G.x_t > G.e_t).all())
    return G


def table(G, root):
    """The trade list as saved: day, entry / exit time (New York) and price (points), the move in points, the night's ADR20 in points, the signal (rsv), and the share-of-ADR20 columns."""
    ny = lambda s: pd.DatetimeIndex(s).tz_localize('UTC').tz_convert(NY)
    return pd.DataFrame({'day': G.index, 'entry_ts': ny(G.e_t), 'entry': G.e_px.to_numpy() * TICK[root], 'exit_ts': ny(G.x_t), 'exit': G.x_px.to_numpy() * TICK[root], 'move_pts': (G.x_px - G.e_px).to_numpy() * TICK[root],
                         'adr20': G.adr.to_numpy() * TICK[root], 'rsv': G.rsv.to_numpy() if 'rsv' in G else np.nan, 'gross': G.gross.to_numpy(), 'base': G.base.to_numpy()})


def stats(G, cs, adr_pts, usd=None, day=None, n_avail=None):
    """One list: the move after costs (mean, 90% band, one-sided p, finds, halves), before costs, the cost ladder (points over the stat book's ADR20), by year, the clock baseline and the
    excess over it, dollars on one micro (usd = (last close in points, dollars a point, round-trip dollars)), worst night, share of nights traded and the correlation with the day's move."""
    n = len(G); d = G.index.to_numpy(); m = G.base.notna().to_numpy(); ex = (G.gross - G.base).to_numpy()[m]; pe, cie, _ = L.p_one(ex, pd.to_datetime(pd.Series(d[m])).to_numpy())
    net = G.gross.to_numpy() - cs; x = dict(excess=float(ex.mean()), excess_p=float(pe), excess_ci90=cie, baseline=float(G.base[m].mean()), baseline_starts_mean=float(G.n_base.mean()),
                                            worst_net=float(net.min()), worst_day=str(G.index[int(net.argmin())].date()), cost_share=float(cs), adr20_today_pts=float(adr_pts))
    if usd is not None:
        px = G.e_px.to_numpy() * TICK['NQ']; ret = (G.x_px - G.e_px).to_numpy() * TICK['NQ'] / px          # NQ and ES share the 0.25 tick
        x.update(usd_gross_per_trade=float((ret * usd[0] * usd[1]).mean()), usd_net_per_trade=float((ret * usd[0] * usd[1]).mean() - usd[2]))
    if n_avail is not None:
        x['share_of_nights_traded'] = float(n / n_avail)
    if day is not None:
        j = pd.concat([pd.Series(net, index=G.index), day.reindex(G.index)], axis=1).dropna(); x['corr_day_move'] = float(j.corr().iloc[0, 1]) if len(j) > 30 else None
    return L.summary(G.gross.to_numpy(), np.full(n, cs), d, HALF, LADDER, np.full(n, adr_pts), x)


def hour_map(O, T):
    """Described: each overnight clock hour's mean move (open to the next hour's open) as a share of ADR20 with a plain t."""
    adr = T.adr.reindex(O.index); ok = T.usable.reindex(O.index).fillna(False) & adr.notna(); out = {}
    for a, b in zip(HOURS[:-1], HOURS[1:]):
        v = ((O[b] - O[a]) / adr)[ok].dropna().to_numpy(); out[f'{a // 60:02d}:00'] = [int(len(v)), float(v.mean()), float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v))))]
    return out


def build(root):
    """Everything per market: bars with the signal-hour volumes joined on the bar start time, the sessions, the previous-day signal, the clock opens, the trade lists."""
    B = L.load(root, LO(root), HI); B = B.merge(read_flow(root, LO(root), HI), on='ns', how='left'); T = L.sessions(B); R = rsv_table(B, calendar(root)); O, N = opens(B)
    G = {'OD': leg(O, N, T, R, 120, 60), 'BtD': leg(O, N, T, R, 90, 120, sold(R))}
    return B, T, R, O, N, G


def LO(root):
    return json.load(open(L.MANIFEST))['vault_before'][root]


def one_root(root):
    B, T, R, O, N, G = build(root); ap = adr_today(root); cs = cost_share(root, ap); last = float(B.close.iloc[-1]) * TICK[root]; adr = T.adr.reindex(O.index); day = ((O[960] - O[570]) / adr).dropna()
    usd = (last, USD[root][0], USD[root][1]); na = len(G['OD']); res = {k: stats(g, cs, ap, usd, day, na) for k, g in G.items()}
    res['LT_every_night_0130_0330'] = stats(leg(O, N, T, R, 90, 120), cs, ap, usd, day)
    res['OD_after_bought_close'] = stats(leg(O, N, T, R, 120, 60, bought(R)), cs, ap, usd, day); res['LT_after_bought_close'] = stats(leg(O, N, T, R, 90, 120, bought(R)), cs, ap, usd, day)
    res['hour_map'] = hour_map(O, T); res['counts'] = dict(sessions=int(len(T)), nights_OD=int(na), nights_BtD=int(len(G['BtD'])), last_close_pts=last, rsv_known_nights=int(R.rsv.notna().sum()), rsv_sold=int(sold(R).sum()), rsv_bought=int(bought(R).sum()))
    return res, G


def show(res):
    for root, r in res.items():
        if root not in ('NQ', 'ES'):
            continue
        for k, name in (('OD', 'OD long 02:00 -> 03:00'), ('BtD', 'BtD long 01:30 -> 03:30 after a sold close')):
            s = r[k]
            print(f"{root} {name}: n {s['n']} (traded {s['share_of_nights_traded']:.3f} of nights) | BEFORE costs {s['gross']:+.4f} of ADR20 (p {s['gross_p']:.4f}) | cost {s['cost']:.4f} | AFTER {s['mean']:+.4f} "
                  f"(90% {s['ci90'][0]:+.4f} to {s['ci90'][1]:+.4f}) p {s['p_one']:.4f}" + (f" Holm {s['holm_p']:.4f}" if 'holm_p' in s else '') + f" | finds from {s['found_80pct']:.4f} | halves {' / '.join('n/a' if h is None else f'{h:+.4f}' for h in s['halves'])} | above zero {s['above_zero']:.3f}")
            print(f"     clock baseline {s['baseline']:+.4f} | excess {s['excess']:+.4f} (p {s['excess_p']:.4f}) | dollars on one micro before / after {s['usd_gross_per_trade']:+.2f} / {s['usd_net_per_trade']:+.2f} | worst night {s['worst_net']:+.3f} ({s['worst_day']}) | corr with 09:30-16:00 move {s['corr_day_move']}")
            print(f"     cost ladder after costs, index points {({k.replace(' ticks', ' pts'): round(v, 5) for k, v in s['ladder_net'].items()})} | by year (n, before costs) {s['by_year']}" + (f" | VERDICT: {s['verdict']}" if 'verdict' in s else ''))
        for k in ('LT_every_night_0130_0330', 'OD_after_bought_close', 'LT_after_bought_close'):
            s = r[k]; print(f"{root} {k} (counted 0): n {s['n']} | before costs {s['gross']:+.4f} (p {s['gross_p']:.4f}) | after {s['mean']:+.4f} | halves {s['halves']}")
        print(f"{root} hour map (n, mean share of ADR20, t): " + ' | '.join(f'{h} {v[1]:+.4f} ({v[2]:+.1f})' for h, v in r['hour_map'].items())); print(f"{root} counts: {r['counts']}")


def power():
    """No signed outcome: nights, nights traded, the share of sold closes, the spread (sd) of each hold, and the smallest average the test finds 80% of the time (share of ADR20 and points)."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        B, T, R, O, N, G = build(root); ap = adr_today(root); ok = T.usable & T.adr.notna(); known = int(R.rsv.reindex(G['OD'].index).notna().sum())
        res[root] = dict(sessions=int(len(T)), nights_available=int(ok.sum()), on_grid=L.on_grid(root, LO(root), HI), adr20_today_pts=ap, cost_pts=COST_PTS[root], cost_share=cost_share(root, ap), adr_ticks_median=float(T.adr[ok].median()),
                         share_of_nights_with_sold_close=float(sold(R).reindex(G['OD'].index).sum() / known), nights_with_known_close=known, nights_without_signal_volume=int(len(G['OD']) - known),
                         trades={k: dict(n=int(len(g)), first=str(g.index.min().date()), last=str(g.index.max().date()), baseline_starts=float(g.n_base.mean()), sd_share=float(g.gross.std(ddof=1)),
                                         sd_points_today=float(g.gross.std(ddof=1) * ap), found_80pct_share=float(2.80 * g.gross.std(ddof=1) / np.sqrt(len(g))), found_80pct_points_today=float(2.80 * g.gross.std(ddof=1) / np.sqrt(len(g)) * ap),
                                         found_80pct_holm_first_share=float((1.645 + 0.8416) * g.gross.std(ddof=1) / np.sqrt(len(g)))) for k, g in G.items()})
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1)); return res


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: the look of row 506 was spent (' + rp + ')')
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first (prereg section 5)'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(L.log_look(dict(family=FAMILY, dataWindow='NQ + ES 2016-09-09..2025-05-16, 1-minute bars with bid / ask volume (explore; the overnight drift)', kind='EXPLORE', tests=2,
                                                label='row 506: the overnight drift, long 02:00-03:00 New York and long 01:30-03:30 after a sold close, NQ raw move after costs', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                                                notes='2 counted tests (NQ after costs), Holm 0.10; ES, before costs, ladder, baseline, bought-close split, hour map described, counted 0'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); res, tabs = {}, {}
    for root in ('NQ', 'ES'):
        res[root], tabs[root] = one_root(root)
    adj = L.OM.VAL.holm([res['NQ']['OD']['p_one'], res['NQ']['BtD']['p_one']])
    for k, a in zip(('OD', 'BtD'), adj):
        res['NQ'][k]['holm_p'] = float(a); res['NQ'][k]['verdict'] = L.verdict(res['NQ'][k], ALPHA)
    res['look'] = open(mk).read().strip()
    for root, t in tabs.items():
        for k, g in t.items():
            table(g, root).to_parquet(os.path.join(OUT, f'trades_{root}_{k}.parquet'))
    L.jd(res, rp); show(res)


# ---------------------------------------------------------------- self-test (synthetic bars only; the one place outcomes are computed)
def syn(n_days=60, start='2020-06-01', seed=5):
    B = L.synthetic('NQ', n_days=n_days, start=start, seed=seed); a = np.random.default_rng(1).integers(30, 71, len(B)).astype(float)
    return B.assign(vol=100.0, askv=a, bidv=100.0 - a)


def ramp(B, k=60):
    """Plant a rise of exactly k ticks in 02:00-03:00 on every night (one tick a bar from the 02:00 open)."""
    B = B.copy(); P = B[B.et == 120].set_index('trade_date').open; m = (B.et >= 120) & (B.et <= 120 + k); o = B.trade_date[m].map(P) + (B.et - 120)[m]
    B.loc[m, 'open'], B.loc[m, 'close'], B.loc[m, 'high'], B.loc[m, 'low'] = o, o + 1, o + 1, o; return B


def signs(B, sg):
    """The signal hour (start 15:15..16:14) of each date sells / buys by 60-40 (rsv = -/+0.2); the decoy bars around it (14:00-15:14, 16:15-16:59) carry the OPPOSITE sign."""
    s = B.trade_date.map(sg).fillna(0).to_numpy(); ins = ((B.et >= 915) & (B.et <= 974)).to_numpy(); dec = ((B.et >= 840) & (B.et <= 1019)).to_numpy() & ~ins
    a = np.where(ins, 50 + 10 * s, np.where(dec, 50 - 10 * s, B.askv)); return B.assign(askv=a, bidv=100.0 - a)


def drop(B, d, lo, hi):
    return B[~((B.trade_date == d) & (B.et >= lo) & (B.et <= hi))].reset_index(drop=True)


def pipe(B):
    T = L.sessions(B); R = rsv_table(B, np.sort(B.trade_date.unique())); O, N = opens(B); return T, R, O, N


def raises(f, *a):
    try:
        f(*a)
    except AssertionError:
        return True
    return False


def selftest():
    res = []

    def check(name, ok, info=None):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info is not None else ''), flush=True)
    B = ramp(syn()); dts = list(pd.DatetimeIndex(np.sort(B.trade_date.unique()))); sg = {d: (-1 if i % 3 == 0 else 1) for i, d in enumerate(dts)}; B = signs(B, sg); T, R, O, N = pipe(B)
    G = leg(O, N, T, R, 120, 60); valid = list(T.index[T.usable & T.adr.notna()]); tb = table(G, 'NQ'); Gb = leg(O, N, T, R, 90, 120, sold(R))
    check('(a) planted +60 ticks in 02:00-03:00 recovered to the tick by OD on every night (15.00 points, entry 02:00, exit 03:00 New York)', len(G) == len(valid) and np.allclose(G.gross * G.adr, 60.0) and np.allclose(tb.move_pts, 15.0)
          and bool((tb.entry_ts.dt.strftime('%H:%M') == '02:00').all()) and bool((tb.exit_ts.dt.strftime('%H:%M') == '03:00').all()), len(G))
    B2 = drop(drop(drop(B, valid[5], 120, 124), valid[6], 180, 184), valid[7], 120, 120); T2, R2, O2, N2 = pipe(B2); G2 = leg(O2, N2, T2, R2, 120, 60)
    check('(b) a night with no 02:00 bar (120-124 gone) or no 03:00 bar is skipped; a missing 02:00 minute alone uses the 02:01 bar (inside the 4-minute grace)', valid[5] not in G2.index and valid[6] not in G2.index and len(G2) == len(G) - 2
          and valid[7] in G2.index and G2.e_t[valid[7]].minute == 1 and abs(G2.x_px[valid[7]] - G2.e_px[valid[7]] - 59.0) < 1e-9, len(G2))
    dbt = Gb.index[3]; B3 = drop(B, dbt, 90, 94); T3, R3, O3, N3 = pipe(B3); check('(b2) BtD: a sold night with the 01:30 bar missing is skipped, the others stay', dbt not in leg(O3, N3, T3, R3, 90, 120, sold(R3)).index and len(leg(O3, N3, T3, R3, 90, 120, sold(R3))) == len(Gb) - 1)
    exp = {dts[i] for i in range(1, len(dts)) if sg[dts[i - 1]] < 0} & set(valid)
    check('(c) BtD trades exactly the nights after a SOLD previous close, never on its own date\'s sign (dates[16]: own bought, previous sold -> traded; dates[18]: own sold, previous bought -> not)', set(Gb.index) == exp and dts[16] in exp and dts[18] not in set(Gb.index), len(Gb))
    ok_last = all(R.sig_last[dts[i]] == pd.to_datetime(B[(B.trade_date == dts[i - 1]) & (B.et == 974)].ns.iloc[0], unit='ns') for i in range(1, len(dts))) and bool((R.sig_n.iloc[1:] == 60).all()) and np.allclose(Gb.rsv, -0.2)
    check('(c2) the imbalance is built from exactly the 60 bars 15:15..16:14 of the PREVIOUS trading day (last bar = 16:14 start; decoy bars outside the hour would break +/-0.2); the signal ends before the entry bar', ok_last and bool((Gb.sig_last < Gb.e_t).all()))
    B4 = B.copy(); z = (B4.trade_date == dts[27]) & (B4.et >= 915) & (B4.et <= 974); B4.loc[z, ['vol', 'askv', 'bidv']] = 0.0; T4, R4, O4, N4 = pipe(B4)
    check('(c3) a previous hour with no volume = no trade (rsv NaN)', dts[28] in Gb.index and np.isnan(R4.rsv[dts[28]]) and dts[28] not in leg(O4, N4, T4, R4, 90, 120, sold(R4)).index)
    i = next(k for k in range(3, len(dts)) if dts[k].dayofweek == 0)
    check('(d) a Monday night uses Friday\'s close (previous trading day of Monday = Friday; rsv = Friday\'s)', R.prev[dts[i]] == dts[i - 1] and dts[i - 1].dayofweek == 4 and abs(R.rsv[dts[i]] - 0.2 * sg[dts[i - 1]]) < 1e-9, str(dts[i - 1].date()))
    ix = pd.bdate_range('2020-01-01', periods=60); g = 0.04 + 0.002 * np.cos(np.arange(60)); ep = np.full(60, 80000.0); G0 = pd.DataFrame({'gross': g, 'base': 0.0, 'n_base': 5, 'adr': 1000.0, 'e_px': ep, 'x_px': ep + g * 1000.0}, index=ix)
    cs = cost_share('NQ', 889.6); r = stats(G0, cs, 889.6, usd=(20000.0, 2.0, 3.0), n_avail=120); mv = g * 1000.0 * 0.25
    check('(e) cost in points -> ADR20 share: 1.5 / 889.6 on every night; net = gross - cost; the 1.5-point ladder rung equals it; 0 rung = gross; dollars = points x 2 - 3.00 (1.5 pt = 3.00 dollars; ES 1.2 pt = 6.00)',
          abs(cs - 1.5 / 889.6) < 1e-15 and abs(r['mean'] - (g.mean() - cs)) < 1e-12 and abs(r['cost'] - cs) < 1e-15 and abs(r['ladder_net']['1.5 ticks'] - r['mean']) < 1e-12 and abs(r['ladder_net']['0 ticks'] - g.mean()) < 1e-12
          and abs(r['usd_net_per_trade'] - (mv.mean() * 2 - 3.0)) < 1e-9 and abs(r['share_of_nights_traded'] - 0.5) < 1e-12 and abs(COST_PTS['NQ'] * USD['NQ'][0] - USD['NQ'][1]) < 1e-9 and abs(COST_PTS['ES'] * USD['ES'][0] - USD['ES'][1]) < 1e-9
          and abs(adr_today('NQ') - json.load(open(ADR_FILE))['markets']['NQ']['adr20']) == 0, cs)
    Tt = pd.DataFrame({'usable': True, 'adr': 100.0}, index=ix); Nt = pd.DataFrame({m: ix + pd.Timedelta(minutes=(m - 1080) % 1440) for m in MINS}, index=ix); Ob = pd.DataFrame({m: 0.0 for m in MINS}, index=ix)
    for k, m in enumerate(HOURS):
        Ob[m] = float(k)
    Od = Ob.copy()
    for m in HOURS[9:]:
        Od[m] += 99.0                                          # 02:00 -> 03:00 moves 100, every other hour 1
    Gt = leg(Od, Nt, Tt, None, 120, 60)
    Oh = Ob.copy()
    for k, m in enumerate(HOURS):
        Oh[m] += (1000.0 if k >= 8 else 0.0) + (1000.0 if k >= 10 else 0.0)      # the 01:00-02:00 and 03:00-04:00 hours move 1001: every 2-hour hold touching the tested window carries one
    Oh[90] = Oh[60] + 0.5; Oh[210] = Oh[180] + 0.5; Gh = leg(Oh, Nt, Tt, None, 90, 120)
    check('(f) clock baseline excludes the tested window: OD base = the 12 other hours (=1, not pulled toward the planted 100); BtD base = the 8 starts that do not overlap 01:30-03:30 (=2, hours 00:00-03:00 excluded)',
          120 not in base_starts(120, 60) and len(base_starts(120, 60)) == 12 and np.allclose(Gt.gross * Gt.adr, 100.0) and np.allclose(Gt.base * Gt.adr, 1.0) and bool((Gt.n_base == 12).all())
          and base_starts(90, 120) == HOURS[:6] + [240, 300] and np.allclose(Gh.base * Gh.adr, 2.0) and bool((Gh.n_base == 8).all()) and np.allclose(Gh.gross * Gh.adr, (Oh[210] - Oh[90]).to_numpy()), None)
    dst, hrs = True, {}
    for nm, st in (('spring', '2020-02-10'), ('fall', '2020-09-28')):
        Bd = ramp(syn(45, st, 9)); Td, Rd, Od_, Nd = pipe(Bd); Gd = leg(Od_, Nd, Td, Rd, 120, 60); ny = pd.DatetimeIndex(Gd.e_t).tz_localize('UTC'); hrs[nm] = sorted(set(ny.hour))
        dst &= bool((ny.tz_convert(NY).strftime('%H:%M') == '02:00').all()) and bool((pd.DatetimeIndex(Gd.x_t).tz_localize('UTC').tz_convert(NY).strftime('%H:%M') == '03:00').all()) and np.allclose(Gd.gross * Gd.adr, 60.0) and len(Gd) > 0
        dst &= len(set(ny.hour)) == 2                                         # both the winter and the summer UTC hour occur
    check('(g) daylight saving: the 02:00 / 03:00 bars are New York wall-clock in winter and summer (UTC hours seen: %s)' % hrs, dst)
    check('(h) nothing after 2025-05-16 or inside the vault can be loaded: load, read_flow and guard all raise', raises(L.load, 'NQ', '2025-05-17', '2025-06-30') and raises(read_flow, 'NQ', '2025-05-17', '2025-06-30') and raises(guard, 'ES', '2025-05-10', '2025-05-17')
          and raises(guard, 'NQ', '2012-01-01', '2013-01-01') and calendar('NQ').max() <= np.datetime64(HI))
    check('(i) the lookahead assertion fires if a signal hour ends after the entry bar', raises(leg, O, N, T, R.assign(sig_last=pd.Timestamp('2030-01-01')), 90, 120, sold(R)))
    print(f'{sum(res)}/{len(res)} checks passed'); return all(res)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif stage == 'power':
        power()
    elif stage == 'run':
        run()
    else:
        sys.exit('usage: overnight_drift.py selftest | power | run')
