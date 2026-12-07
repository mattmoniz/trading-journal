"""Register row 359 (docs/OTHER_MARKETS_RAW_MOVE_PREREG_20261206.md): the two Sim1 mechanisms on other markets, RAW MOVE FIRST.

The user, 2026-12-06 (agreeing a method reset: mechanism first, the raw forward move against the same-time-of-day baseline before any stop or target,
other markets): "We have zn too, start with A". The mechanisms are NQ's, unchanged, and their events come from the SAME functions the NQ trades use (hr-022):
  M1  the one-sided first half hour: opening_half_hour_vault.table (the frozen rule IN_BEFORE: the ease-of-movement reading of the session's first 29 minutes
      in its top or bottom fifth against the prior 60 sessions); entry at the open of the next minute, on the reading's side.
  M2  the first break of the overnight range or of the first-hour range: range_traverse.events (cells ON_BO / IB_BO); entry at the open of the bar after the
      break bar, with the break.
What is measured is NOT a trade: the plain move from the entry at fixed horizons, as a share of the session's ADR20, less a cost in ticks, against what the
same clock minute does on the other sessions. Stops and targets come only if this clears.

Markets: RTY (cash hours as NQ) and ZN (its volume arrives at 08:20 ET, so its bars are re-clocked by +70 minutes and the unchanged functions read 08:20 as
09:30). Prices are re-expressed so that one unit = 4 ticks in every market (NQ's own point), which keeps the functions' point constants true to the mechanism.
NQ and ES run beside them as a positive control of the method (counted 0 tests: those years were read many times for these two trades).

Stages: selftest | power (no signal outcome read) | run | audit.   Explore years only: nothing after 2025-05-16, nothing before each market's vault date.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_forward as F  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import range_traverse as RT  # noqa: E402
import older_years_checks as OYC  # noqa: E402

VAL, Q, NS = RT.VAL, V.Q, V.NS
assert NS == 60_000_000_000, 'NS is one MINUTE in nanoseconds in this code base'
FAMILY = CLAIM = 'other_markets_raw_move_20261206'; PREREG = 'docs/OTHER_MARKETS_RAW_MOVE_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/other_markets_raw_move.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'other_markets_raw_move'); MANIFEST = os.path.join(V.ROOT, 'scratch', 'quant', 'panel', 'manifest.json')
HI, SPEC, HORIZONS, PRIMARY, STALE, ALPHA = '2025-05-16', V.RULES['IN_BEFORE'], (30, 60, 120), {'M1': 120, 'M2': 120}, 5, 0.10
# unit = price of 4 ticks (NQ's point); cost_ticks = the round trip on the smallest listed contract: fees + one tick of slippage a side (ZN: one tick in all + fees)
MK = {'RTY': dict(lo='2017-06-08', shift=0, unit=0.4, cost_ticks=4.0, ladder=(2.0, 4.0, 6.0), half='2021-06-01', counted=True, name='Russell 2000 (RTY / M2K)'),
      'ZN': dict(lo='2016-08-26', shift=70, unit=0.0625, cost_ticks=1.5, ladder=(1.0, 1.5, 2.5), half='2021-01-01', counted=True, name='10-year note (ZN), 08:20 ET read as the open'),
      'NQ': dict(lo='2016-09-09', shift=0, unit=1.0, cost_ticks=4.0, ladder=(2.0, 4.0, 6.0), half='2021-01-01', counted=False, name='NQ (control: where the trades were found)'),
      'ES': dict(lo='2016-09-09', shift=0, unit=1.0, cost_ticks=3.0, ladder=(2.0, 3.0, 5.0), half='2021-01-01', counted=False, name='ES (control)')}
COUNTED = [(r, m) for r in ('RTY', 'ZN') for m in ('M1', 'M2')]
YARD = {'M1': 0.0276, 'M2': 0.0146}            # NQ's own trades before costs, share of ADR20 a trade (48.30 and 24.66 dollars at ADR20 910.4 plus the 1-point cost): the yardstick for power
DROP0, DROP1 = 16 * 60 + 45, 18 * 60           # re-clocked markets: real bars 16:45-17:59 ET are dropped (re-clocked they would read as the NEXT evening inside the SAME trade date)


def jd(o, p):
    json.dump(o, open(p, 'w'), indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x))


def reclock(d, shift, unit):
    """Pure: stitched rows (ts_utc index) -> the same rows with prices in units of 4 ticks and, when shift > 0, the clock moved forward by `shift` minutes after
    dropping the real bars that start 16:45-17:59 ET."""
    d = d.copy(); ts = pd.DatetimeIndex(d.index); ts = ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')
    if shift:
        et = ts.tz_convert('America/New_York'); m = et.hour * 60 + et.minute; keep = ~((m >= DROP0) & (m < DROP1)); d, ts = d[keep], ts[keep]; ts = ts + pd.Timedelta(minutes=shift)
    d.index = ts
    for c in ('open', 'high', 'low', 'close'):
        d[c] = d[c].to_numpy(float) / unit
    return d


def bars(root):
    """The market's explore minutes as the research frame. Mirrors opening_half_hour_sealed.load (same file, same refusal of the held-back year) with the
    re-clock hook before the frame is built; refuses a window that starts inside the market's vault."""
    m = MK[root]; a, b = pd.Timestamp(m['lo']), pd.Timestamp(HI); man = json.load(open(MANIFEST)); s0 = pd.Timestamp(V.SEALED[0])
    assert b < s0 and b <= pd.Timestamp('2025-05-16'), 'refused: nothing after 2025-05-16 is read here'
    assert a >= pd.Timestamp(man['vault_before'][root]), f'refused: {root} window starts inside its vault'
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=S.BAR_COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    B = V.frame_from(reclock(d, m['shift'], m['unit']), cal[cal.thin_front.astype(bool)].trade_date)
    sm = (B.clock.to_numpy() - 1) % 1440; g = B.groupby('trade_date', sort=False)                 # no evening bar of a trade date may come after its own main session
    eve = B.ns.where(sm >= 1080).groupby(B.trade_date).max(); rth = B.ns.where((sm >= 570) & (sm < 960)).groupby(B.trade_date).min(); ok = ~(eve > rth)
    assert bool(ok.all()), f'{root}: an evening bar follows the main session inside one trade date (lookahead)'; del g
    return B


def moves(B, start_ns, side, adr, horizons=HORIZONS, end_ns=None):
    """Pure. From the OPEN of the bar that starts at start_ns: for each horizon h (minutes) the close of the last bar starting before start + h, signed by side,
    as a share of adr; 'end' = the close of the bar at end_ns. NaN when the entry bar is missing, the exit bar is another contract or trade date, or the last
    bar before the horizon is more than STALE minutes old. best / worst = the largest move with / against the side inside the longest horizon."""
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); kk, td = B.contract.to_numpy(), B.trade_date.to_numpy()
    start_ns = np.asarray(start_ns, np.int64); side = np.asarray(side, float); adr = np.asarray(adr, float); n = len(start_ns)
    i0 = np.searchsorted(ns, start_ns); ok0 = (i0 < len(ns)); ok0[ok0] &= ns[i0[ok0]] == start_ns[ok0]; i0 = np.where(ok0, i0, 0); e = o[i0]; out = {}

    def at(j, fresh_ns):
        ok = ok0 & (j >= i0) & (j < len(ns)); jj = np.where(ok, j, 0); ok &= (kk[jj] == kk[i0]) & (td[jj] == td[i0]) & (ns[jj] >= fresh_ns)
        return np.where(ok, side * (c[jj] - e) / adr, np.nan), jj, ok
    for hz in horizons:
        t = start_ns + hz * NS; out[f'h{hz}'], jj, ok = at(np.searchsorted(ns, t) - 1, t - (STALE + 1) * NS)
    best, worst = np.full(n, np.nan), np.full(n, np.nan)
    for q in np.flatnonzero(ok):                                                                     # the longest horizon's bars
        a, b = i0[q], jj[q] + 1; up, dn = (h[a:b].max() - e[q]) / adr[q], (e[q] - l[a:b].min()) / adr[q]; best[q], worst[q] = (up, dn) if side[q] > 0 else (dn, up)
    out['best'], out['worst'] = best, worst
    if end_ns is not None:
        en = np.asarray(end_ns, np.int64); out['end'], _, _ = at(np.searchsorted(ns, en), en)
    return pd.DataFrame(out)


def m1_events(B):
    """Every session of the frozen rule's table: side of the reading, the fifth flag, the entry bar."""
    E = V.table(B, SPEC['clock'], SPEC['reading']); E['start_ns'] = E.ns.to_numpy() + (1 + SPEC['delay']) * NS; E['side'] = E.s.astype(float); E['event'] = E.fifth.astype(bool)
    return E


def m2_events(B):
    """Row 322's first breaks of the overnight range and of the first-hour range (the two cells of the break trade); entry bar = the bar after the break bar."""
    E, tally = RT.events(B, P={}); E = E[E.cell.isin(OYC.CELLS)].reset_index(drop=True); E['start_ns'] = E.ns.to_numpy() + NS; E['side'] = -E.d.astype(float)
    return E, {k: int(v) for k, v in tally.items() if k.split('|')[0] in ('ON', 'IB')}


def clock_table(B, horizons=HORIZONS):
    """What every clock minute of the main session does on every usable session, long: {horizon: frame(session x start minute)} as a share of ADR20."""
    sm = (B.clock.to_numpy() - 1) % 1440; m = (sm >= 570) & (sm < 960) & ~B.thin.to_numpy(bool); X = B.loc[m, ['ns', 'trade_date']].copy(); X['sm'] = sm[m]
    adr = Q.adr20(B).reindex(X.trade_date).to_numpy(float); ok = np.isfinite(adr) & (adr > 0); X, adr = X[ok], adr[ok]
    R = moves(B, X.ns.to_numpy(), np.ones(len(X)), adr, horizons); return {hz: pd.DataFrame({'td': X.trade_date.to_numpy(), 'sm': X.sm.to_numpy(), 'x': R[f'h{hz}'].to_numpy()}).dropna() for hz in horizons}


def cost_share(root, adr, ticks=None):
    return (MK[root]['cost_ticks'] if ticks is None else ticks) * 0.25 / np.asarray(adr, float)   # one unit = 4 ticks


def one(x, days, half):
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(np.asarray(days))); p, ci, mde = V.p_one(x, d.to_numpy()); hh = (d < pd.Timestamp(half)).to_numpy()
    return dict(n=int(len(x)), days=int(d.nunique()), mean=float(x.mean()), ci90=ci, p_one=float(p), found_80pct=float(mde), se=float(mde / 2.80), halves=[float(x[hh].mean()) if hh.any() else None, float(x[~hh].mean()) if (~hh).any() else None],
                above_zero=float((x > 0).mean()), median=float(np.median(x)))


def verdict(r):
    """Frozen (prereg section 4). r needs p_holm, p_one, mean, halves, excess_p, excess."""
    both = all(v is not None and v > 0 for v in r['halves'])
    if r['mean'] > 0 and r['p_holm'] <= ALPHA and r['excess'] > 0 and r['excess_p'] <= ALPHA and both:
        return 'PASSES THE RAW SCREEN'
    if r['mean'] > 0 and r['p_one'] <= ALPHA and both:
        return 'LEAN'
    return 'NOT SHOWN'


def measure(root):
    """Both mechanisms on one market. Returns {mech: dict(frame of events with moves, baseline moves, tallies)}."""
    B = bars(root); CT = clock_table(B); out = {}
    E = m1_events(B); R = moves(B, E.start_ns.to_numpy(), E.side.to_numpy(), E.adr.to_numpy()); Z = pd.concat([E.reset_index(drop=True), R], axis=1)
    out['M1'] = dict(Z=Z[Z.event & Z[f"h{PRIMARY['M1']}"].notna()].reset_index(drop=True), base=Z[~Z.event & Z[f"h{PRIMARY['M1']}"].notna()].reset_index(drop=True), tally=dict(sessions=int(len(E)), fifth=int(E.event.sum())))
    E2, tally = m2_events(B); R2 = moves(B, E2.start_ns.to_numpy(), E2.side.to_numpy(), E2.adr.to_numpy(), end_ns=E2.end_ns.to_numpy()); Z2 = pd.concat([E2.reset_index(drop=True), R2], axis=1)
    sm = pd.Series((B.clock.to_numpy() - 1) % 1440, index=B.ns.to_numpy()); Z2['sm'] = sm.reindex(Z2.start_ns.to_numpy()).to_numpy()
    for hz in HORIZONS:                                                                              # the same clock minute on every OTHER usable session, signed by this event's side
        T = CT[hz]; tot = T.groupby('sm').x.agg(['sum', 'count']); own = T.set_index(['td', 'sm']).x
        s, c = tot['sum'].reindex(Z2.sm).to_numpy(float), tot['count'].reindex(Z2.sm).to_numpy(float); mine = own.reindex(pd.MultiIndex.from_arrays([Z2.trade_date.to_numpy(), Z2.sm.to_numpy()])).to_numpy(float)
        Z2[f'b{hz}'] = Z2.side.to_numpy() * (s - np.nan_to_num(mine)) / np.maximum(c - np.isfinite(mine), 1)
    out['M2'] = dict(Z=Z2[Z2[f"h{PRIMARY['M2']}"].notna()].reset_index(drop=True), base=None, tally=tally); del B
    return out


def stats(root, M):
    """The numbers of one market (primary horizon counted; the rest described)."""
    res = {}; half = MK[root]['half']
    for mech in ('M1', 'M2'):
        Z = M[mech]['Z']; hp = PRIMARY[mech]; x = Z[f'h{hp}'].to_numpy(float); cs = cost_share(root, Z.adr.to_numpy()); r = one(x - cs, Z.trade_date.to_numpy(), half)
        r['gross'] = float(x.mean()); r['cost_share_median'] = float(np.median(cs)); r['tally'] = M[mech]['tally']
        if mech == 'M1':
            Bz = M[mech]['base']; xb = Bz[f'h{hp}'].to_numpy(float); m1 = Q.boot_mean(x, Z.trade_date.to_numpy(), seed=V.SEED); m0 = Q.boot_mean(xb, Bz.trade_date.to_numpy(), seed=V.SEED + 1)
            r['baseline'] = float(xb.mean()); r['baseline_n'] = int(len(xb)); r['excess'] = float(x.mean() - xb.mean()); r['excess_p'] = float(max((m1 - m0 <= 0).mean(), 1.0 / len(m1)))
        else:
            b = Z[f'b{hp}'].to_numpy(float); ex = one(x - b, Z.trade_date.to_numpy(), half); r['baseline'] = float(b.mean()); r['excess'] = ex['mean']; r['excess_p'] = ex['p_one']
            r['by_cell'] = {c: [int((Z.cell == c).sum()), float((x - cs)[(Z.cell == c).to_numpy()].mean())] for c in OYC.CELLS}
            r['to_the_close_net'] = float(np.nanmean(Z['end'].to_numpy(float) - cs))
        r['horizons_gross'] = {f'{hz}m': float(np.nanmean(Z[f'h{hz}'])) for hz in HORIZONS}; r['best'] = float(np.nanmean(Z.best)); r['worst'] = float(np.nanmean(Z.worst))
        r['ladder_net'] = {f'{t:g} ticks': float((x - cost_share(root, Z.adr.to_numpy(), t)).mean()) for t in MK[root]['ladder']}
        r['yardstick_nq_trade_gross'] = YARD[mech]; r['could_see_nq_sized'] = bool(r['found_80pct'] <= YARD[mech])
        yr = pd.to_datetime(pd.Series(Z.trade_date.to_numpy())).dt.year.to_numpy(); r['by_year'] = {str(y): [int((yr == y).sum()), round(float((x - cs)[yr == y].mean()), 4)] for y in sorted(set(yr))}
        res[mech] = r
    return res


def show(root, res):
    print(f"{root}: {MK[root]['name']}" + ('' if MK[root]['counted'] else '   [control, not counted]'))
    for mech, r in res.items():
        print(f"  {mech} at {PRIMARY[mech]} min: n {r['n']} on {r['days']} days | before costs {r['gross']:+.4f} of ADR20, cost {r['cost_share_median']:.4f}, AFTER COSTS {r['mean']:+.4f} (90% {r['ci90'][0]:+.4f} to {r['ci90'][1]:+.4f}), p {r['p_one']:.4f}"
              + (f", Holm {r['p_holm']:.4f}" if 'p_holm' in r else '') + f" | same clock on other sessions {r['baseline']:+.4f}, excess {r['excess']:+.4f} (p {r['excess_p']:.4f}) | halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}"
              f" | above zero {100 * r['above_zero']:.1f}% | best {r['best']:.3f} worst {r['worst']:.3f} | found 80% of the time from {r['found_80pct']:.4f} (NQ's trade {r['yardstick_nq_trade_gross']:.4f}: {'could' if r['could_see_nq_sized'] else 'could NOT'} see that size)"
              + (f" | {r['verdict']}" if 'verdict' in r else ''), flush=True)
        print(f"     by horizon before costs {r['horizons_gross']} | cost ladder after costs {r['ladder_net']}" + (f" | by range {r['by_cell']} | held to the close, after costs {r['to_the_close_net']:+.4f}" if mech == 'M2' else ''), flush=True)


def power():
    """No signal outcome is read: event counts, cost as a share of the range, and the spread of the SAME-CLOCK move over all sessions (not split by any signal)."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in MK:
        B = bars(root); E = m1_events(B); E2, tally = m2_events(B); sm = pd.Series((B.clock.to_numpy() - 1) % 1440, index=B.ns.to_numpy()); em = sm.reindex(E2.start_ns.to_numpy()).to_numpy(); CT = clock_table(B, (PRIMARY['M1'],))[PRIMARY['M1']]
        sd_m1 = float(CT[CT.sm == int(sm.reindex(E.start_ns.to_numpy()).dropna().mode().iloc[0])].x.std()); sd_by = CT.groupby('sm').x.std(); sd_m2 = float(np.nanmean(sd_by.reindex(em[np.isfinite(em)]).to_numpy(float)))
        n1, n2, d2 = int(E.event.sum()), int(len(E2)), int(E2.trade_date.nunique()); adr = Q.adr20(B); a_all, a_last = float(adr.median()), float(adr[adr.index >= pd.Timestamp('2024-05-16')].median())
        res[root] = dict(sessions=int(B.trade_date.nunique()), m1_sessions=int(len(E)), m1_events=n1, m2_events=n2, m2_days=d2, tally=tally, adr20_units_median=a_all, adr20_units_last_year=a_last, adr20_points_last_year=a_last * MK[root]['unit'],
                         cost_share=float(MK[root]['cost_ticks'] * 0.25 / a_all), cost_share_last_year=float(MK[root]['cost_ticks'] * 0.25 / a_last), sd_m1=sd_m1, sd_m2=sd_m2, mde_m1=float(2.80 * sd_m1 / np.sqrt(n1)), mde_m2=float(2.80 * sd_m2 / np.sqrt(d2)),
                         first=str(B.trade_date.min().date()), last=str(B.trade_date.max().date()), entry_clock_m2_median=float(np.nanmedian(em))); r = res[root]; del B
        print(f"{root}: {r['sessions']} sessions {r['first']}..{r['last']} | ADR20 median {r['adr20_units_median'] * MK[root]['unit']:.3f} points (last year {r['adr20_points_last_year']:.3f}) | cost {MK[root]['cost_ticks']:g} ticks = {r['cost_share']:.4f} of ADR20 (last year {r['cost_share_last_year']:.4f})", flush=True)
        print(f"   M1: {r['m1_events']} events of {r['m1_sessions']} sessions, same-clock 120-min move SD {r['sd_m1']:.4f} -> found 80% of the time from {r['mde_m1']:.4f} before costs (NQ's trade {YARD['M1']:.4f}) | M2: {r['m2_events']} events on {r['m2_days']} days, SD {r['sd_m2']:.4f} -> from {r['mde_m2']:.4f} (NQ's trade {YARD['M2']:.4f}); tally {r['tally']}", flush=True)
    jd(res, os.path.join(OUT, 'power.json'))


def run():
    sys.exit('refused: row 359 was WITHDRAWN on 2026-12-06 before any outcome was read (prereg section 8): the Russell was already read on these years for both mechanisms '
             '(rows 296, 329, 346), re-scaling by 0.4 misses 28% of exact one-tick Russell breaks, and the 120-minute horizon runs past the cash close and the 15:00 settlement')
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: the look of row 359 was spent (' + rp + ')')
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first (prereg section 3)'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='RTY 2017-06-08..2025-05-16 + ZN 2016-08-26..2025-05-16, 1-minute bars (explore); NQ and ES 2016-09-09..2025-05-16 beside as a control', kind='EXPLORE', tests=len(COUNTED),
                                                 label='row 359: the two Sim1 mechanisms on the Russell and the 10-year note, raw forward move against the same clock, before any stop or target', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                 ref=FAMILY, notes='4 counted tests (2 markets x 2 mechanisms, the 120-minute move after costs), Holm 0.10; NQ and ES are a control of the method, counted 0'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); res, keep = {}, {}
    for root in MK:
        M = measure(root); res[root] = stats(root, M)
        for mech in M:
            M[mech]['Z'].to_parquet(os.path.join(OUT, f'moves_{root}_{mech}.parquet'))
    ph = VAL.holm([res[r][m]['p_one'] for r, m in COUNTED])
    for (r, m), p in zip(COUNTED, ph):
        res[r][m]['p_holm'] = float(p); res[r][m]['verdict'] = verdict(res[r][m])
    for root in MK:
        show(root, res[root])
    jd(res, rp)


def audit(n=150):
    """After the run: (a) a plain bar-by-bar walk of a sample of events against the saved moves; (b) every event's entry clock inside the main session, in real ET;
    (c) the counted means again by plain pandas from the saved files."""
    res = json.load(open(os.path.join(OUT, 'result.json'))); bad = 0
    for root in ('RTY', 'ZN'):
        B = bars(root).set_index('ns'); shift = MK[root]['shift']
        for mech in ('M1', 'M2'):
            Z = pd.read_parquet(os.path.join(OUT, f'moves_{root}_{mech}.parquet')); hp = PRIMARY[mech]; pick = Z.sample(min(n, len(Z)), random_state=7); eq = 0
            for z in pick.itertuples():
                w = B.loc[z.start_ns:z.start_ns + hp * NS - 1]; last = w.iloc[-1]; want = z.side * (float(last.close) - float(w.iloc[0].open)) / z.adr
                eq += abs(want - getattr(z, f'h{hp}')) < 1e-9 and w.index[0] == z.start_ns and last.contract == w.iloc[0].contract
            real = pd.to_datetime(Z.start_ns.to_numpy() - shift * NS, utc=True).tz_convert('America/New_York'); rm = real.hour * 60 + real.minute; lo_m = 570 - shift
            cs = cost_share(root, Z.adr.to_numpy()); plain = float((Z[f'h{hp}'] - cs).mean()); same = abs(plain - res[root][mech]['mean']) < 1e-12
            print(f"{root} {mech}: plain walk {eq} of {len(pick)} equal | entry clock (real ET) {int(rm.min()) // 60:02d}:{int(rm.min()) % 60:02d} to {int(rm.max()) // 60:02d}:{int(rm.max()) % 60:02d} (session opens {lo_m // 60:02d}:{lo_m % 60:02d}) | plain mean {plain:+.6f} "
                  f"{'=' if same else '!='} saved | events {len(Z)}, one a session and range: {not Z.duplicated(['trade_date'] + (['cell'] if mech == 'M2' else [])).any()}", flush=True)
            bad += (eq != len(pick)) + (not same) + int(rm.min() < lo_m) + int(Z.trade_date.max() > pd.Timestamp(HI))
    print('AUDIT ' + ('PASSED' if bad == 0 else f'FAILED ({bad})'), flush=True); sys.exit(0 if bad == 0 else 1)


def selftest():
    ok = []; idx = pd.date_range('2024-03-04 14:30', periods=200, freq='min', tz='UTC')            # 09:30 ET onward, one bar a minute, price = minute number
    px = np.arange(200, dtype=float); d = pd.DataFrame(dict(contract='X', open=px, high=px + 0.5, low=px - 0.25, close=px + 0.25, volume=1.0, bid_volume=0.5, ask_volume=0.5, trade_date=pd.Timestamp('2024-03-04')), index=idx)
    B = V.frame_from(d); ns0 = int(B.ns.iloc[10]); R = moves(B, [ns0, ns0, ns0 + 7], [1.0, -1.0, 1.0], [10.0, 10.0, 10.0])
    ok.append(('a rising minute series: +29.25 / +59.25 / +119.25 points from the entry open at 30 / 60 / 120 minutes, as a share of ADR 10; the short is the mirror; a start that is not a bar is dropped',
               np.allclose(R.loc[0, ['h30', 'h60', 'h120']].to_numpy(float), [2.925, 5.925, 11.925]) and np.allclose(R.loc[1, ['h30', 'h60', 'h120']].to_numpy(float), [-2.925, -5.925, -11.925]) and R.loc[2].isna().all()))
    ok.append(('best / worst inside 120 minutes: the long sees +119.5 with and 0.25 against; the short the reverse', np.allclose(R.loc[0, ['best', 'worst']].to_numpy(float), [11.95, 0.025]) and np.allclose(R.loc[1, ['best', 'worst']].to_numpy(float), [0.025, 11.95])))
    d2 = d.copy(); d2.iloc[60:, d2.columns.get_loc('contract')] = 'Y'; B2 = V.frame_from(d2); R2 = moves(B2, [ns0], [1.0], [10.0]); ok.append(('an exit bar of another contract is not a move (60 and 120 dropped, 30 kept)', np.isfinite(R2.h30[0]) and np.isnan(R2.h60[0]) and np.isnan(R2.h120[0])))
    d3 = d.drop(d.index[34:60]); B3 = V.frame_from(d3); R3 = moves(B3, [ns0], [1.0], [10.0]); ok.append(('a horizon with more than 5 missing minutes before it is dropped (30 dropped: the last bar is 6 minutes back; 60 found)', np.isnan(R3.h30[0]) and np.isfinite(R3.h60[0])))
    Rend = moves(B, [ns0], [1.0], [10.0], end_ns=[int(B.ns.iloc[150])]); ok.append(('held to a named last bar: its close', abs(Rend['end'][0] - (150.25 - 10.0) / 10.0) < 1e-12))
    z = pd.DataFrame(dict(contract='Z', open=110.0, high=110.5, low=109.5, close=110.25, volume=1.0, bid_volume=0.5, ask_volume=0.5, trade_date=pd.Timestamp('2024-03-04')),
                     index=pd.DatetimeIndex(['2024-03-04 13:20', '2024-03-04 21:44', '2024-03-04 21:45', '2024-03-04 22:59', '2024-03-04 23:00'], tz='UTC'))   # 08:20, 16:44, 16:45, 17:59, 18:00 ET
    zz = reclock(z, 70, 0.0625); Bz = V.frame_from(zz); cl = sorted(((Bz.clock - 1) % 1440).tolist())
    ok.append(('re-clock by 70 minutes: 08:20 reads as 09:30, 16:44 as 17:54, 18:00 as 19:10; the bars of 16:45 and 17:59 are gone; a price of 110 is 1,760 units of 4 ticks', cl == [570, 1074, 1150] and abs(float(Bz.open.iloc[0]) - 1760.0) < 1e-9))
    ok.append(('cost: 4 ticks at an ADR of 87.5 units (35 Russell points) is 1.14% of the range; 1.5 ticks at 12 units (0.75 note points) is 3.1%', abs(cost_share('RTY', [87.5])[0] - 1 / 87.5) < 1e-12 and abs(cost_share('ZN', [12.0])[0] - 0.375 / 12) < 1e-12))
    v = lambda **k: verdict(dict(dict(mean=0.01, p_holm=0.05, p_one=0.02, excess=0.01, excess_p=0.05, halves=[0.01, 0.01]), **k))  # noqa: E731
    ok.append(('verdict order: all bars met = passes; Holm missed = lean; a negative half or a mean under zero = not shown; no excess over the same clock = lean at most',
               v() == 'PASSES THE RAW SCREEN' and v(p_holm=0.2) == 'LEAN' and v(halves=[0.01, -0.01]) == 'NOT SHOWN' and v(mean=-0.01) == 'NOT SHOWN' and v(excess_p=0.3) == 'LEAN' and v(p_one=0.2, p_holm=0.4) == 'NOT SHOWN'))
    ok.append(('the break trade cells and the frozen rule are the NQ ones', tuple(OYC.CELLS) == ('ON_BO', 'IB_BO') and SPEC == F.SPEC and SPEC['clock'] == 599 and SPEC['reading'] == 'er'))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run, 'audit': audit}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: print('stages: selftest | power | run | audit'))()
