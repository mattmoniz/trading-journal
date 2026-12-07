#!/usr/bin/env python3
"""Row 360 (docs/EURO_LONDON_NY_FIX_PREREG_20261207.md): two mechanisms on the euro future (6E), the raw move first, before any stop or target.
  T1  NEW YORK BREAKS LONDON'S MORNING RANGE. Range = the bars that start 03:00-07:59 New York. Event = the first bar of 08:00-10:59 whose prior close is inside the
      range and which trades at least one tick beyond an edge (a bar that does both at once: no event that day). Entry = the open of the next bar, WITH the break.
  T2  THE FADE AFTER THE 4PM LONDON FIX. Reading = price at 16:00 London minus price at 15:30 London (bars that start before each). Event = |reading| / ADR20 in the top
      third of the prior 60 sessions. Entry = the open of the bar that starts 16:05 London, AGAINST the reading.
Counted: the 120-minute move after costs, 2 tests, Holm 0.10. Beside: 30 / 60 minutes, the same-clock baseline, target-before-stop for T1, the fix rule at seven other
London hours and at month ends for T2. Stages: selftest | power (no signal outcome read) | run | audit. Explore years only: 2016-09-16..2025-05-16."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402

V = L.V
FAMILY = CLAIM = 'euro_london_ny_fix_20261207'; PREREG = 'docs/EURO_LONDON_NY_FIX_PREREG_20261207.md'; SCRIPT = 'scripts/edge_plan/euro_london_fix.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'euro_london_fix')
ROOT, LO, HI, HALF, ALPHA = '6E', '2016-09-16', '2025-05-16', '2021-01-01', 0.10
FEE_TICKS = 4.80 / 6.25                                   # Lucid 2.40 dollars a side on the full contract; one tick = 6.25 dollars
COST, LADDER = 2.0 + FEE_TICKS, (1.0 + FEE_TICKS, 2.0 + FEE_TICKS, 3.0 + FEE_TICKS)   # round trip in ticks: one tick a side + the fee (primary); half a tick and a tick and a half a side beside
HOR, PRIMARY = (30, 60, 120), 120
R0, R1, W0, W1 = 180, 479, 480, 659                       # T1, New York start minutes: range 03:00-07:59, break window 08:00-10:59
FIX, PLACEBO = 16, (9, 10, 11, 12, 13, 14, 15)            # T2, London hours: the fix, and the same rule at seven earlier hours (a control, counted 0)
SETTLE_ET = 900                                           # 15:00 New York: every horizon must end before the settlement


def t1_events(B, T):
    """One event at most a session; no bar after the break bar is read. Returns the events and a tally of why sessions gave none."""
    rows, tally = [], dict(usable=0, short_morning=0, no_cross=0, two_at_once=0, events=0); ok = T.index[T.usable & T.adr.notna()]
    for td, g in B[B.trade_date.isin(ok)].groupby('trade_date', sort=True):
        tally['usable'] += 1; et = g.et.to_numpy(); rg = (et >= R0) & (et <= R1); w = np.flatnonzero((et >= W0) & (et <= W1))
        if rg.sum() < 240 or len(w) < 150 or w[0] == 0:
            tally['short_morning'] += 1; continue
        h, l, c, ns = (g[x].to_numpy() for x in ('high', 'low', 'close', 'ns')); H, Lo = h[rg].max(), l[rg].min(); hit = False
        for j in w:
            ins = Lo <= c[j - 1] <= H; up, dn = bool(ins and h[j] >= H + 1), bool(ins and l[j] <= Lo - 1)
            if up or dn:
                hit = True
                if up and dn:
                    tally['two_at_once'] += 1
                else:
                    tally['events'] += 1; rows.append(dict(trade_date=td, ns=int(ns[j]), start_ns=int(ns[j]) + L.MIN, side=1.0 if up else -1.0, width=float(H - Lo), clock=int(et[j]) + 1))
                break
        tally['no_cross'] += 0 if hit else 1
    E = pd.DataFrame(rows, columns=['trade_date', 'ns', 'start_ns', 'side', 'width', 'clock']); E['adr'] = T.adr.reindex(E.trade_date).to_numpy()
    return E, tally


def clock_base(B, T, clocks):
    """The same-clock baseline of T1: the 120-minute move from each entry clock minute on every usable session, side +1."""
    ok = T.index[T.usable & T.adr.notna()]; Z = B[B.trade_date.isin(ok) & B.et.isin(sorted(set(int(c) for c in clocks)))]
    M = L.moves(B, Z.ns.to_numpy(), np.ones(len(Z)), T.adr.reindex(Z.trade_date).to_numpy(), horizons=(PRIMARY,))
    return pd.DataFrame({'trade_date': Z.trade_date.to_numpy(), 'clock': Z.et.to_numpy(), 'x': M[f'h{PRIMARY}'].to_numpy()}).dropna()


def with_base(E, C):
    """Pure: each event's baseline = its side x the mean same-clock move of the OTHER sessions."""
    g = C.groupby('clock').x.agg(['sum', 'count']); own = C.set_index(['trade_date', 'clock']).x
    k = pd.MultiIndex.from_arrays([E.trade_date, E.clock]); o = own.reindex(k).to_numpy(); s, n = g['sum'].reindex(E.clock).to_numpy(), g['count'].reindex(E.clock).to_numpy()
    has = np.isfinite(o); return E.side.to_numpy() * (s - np.where(has, o, 0.0)) / np.maximum(n - has.astype(int), 1)


def fix_table(B, T, hour):
    """Per session: the reading at `hour` London (price at hour:00 minus price at half past the hour before, each from bars that start before it), and the bar that starts hour:05."""
    m = hour * 60; F = pd.DataFrame({'pa': L.at_clock(B, 'ldn', m - 35, m - 31, 'close', 'last'), 'pb': L.at_clock(B, 'ldn', m - 5, m - 1, 'close', 'last'),
                                     'start_ns': L.at_clock(B, 'ldn', m + 5, m + 5, 'ns', 'first'), 'et0': L.at_clock(B, 'ldn', m + 5, m + 5, 'et', 'first')}).reindex(T.index)
    F['adr'] = T.adr; ok = T.usable & F.adr.notna() & F.start_ns.notna() & F.pa.notna() & F.pb.notna()
    F['reading'] = (F.pb - F.pa).where(ok); F['v'] = F.reading.abs() / F.adr
    return F


def fix_events(F):
    """Pure: rank of |reading| / ADR20 against the prior 60 sessions with a reading; event = top third; side = AGAINST the reading (zero reading: no side)."""
    F = F.copy(); F['rank'] = L.prior_rank(F.v.to_numpy()); F['side'] = -np.sign(F.reading); F['ranked'] = F['rank'].notna() & (F.reading != 0); F['event'] = F.ranked & (F['rank'] >= L.TOP)
    return F


def fix_moves(B, T, hour):
    F = fix_events(fix_table(B, T, hour)); R = F[F.ranked].reset_index().rename(columns={'index': 'trade_date'})
    M = L.moves(B, R.start_ns.to_numpy().astype(np.int64), R.side.to_numpy(), R.adr.to_numpy(), HOR)
    return pd.concat([R, M], axis=1).dropna(subset=[f'h{PRIMARY}']).reset_index(drop=True)


def ends_before_settlement(et_start):
    return bool((np.asarray(et_start) + PRIMARY <= SETTLE_ET).all())


def measure():
    B = L.load(ROOT, LO, HI); T = L.sessions(B); E, tally = t1_events(B, T)
    E = pd.concat([E, L.moves(B, E.start_ns.to_numpy(), E.side.to_numpy(), E.adr.to_numpy(), HOR)], axis=1); n0 = len(E); E = E.dropna(subset=[f'h{PRIMARY}']).reset_index(drop=True); tally['dropped_no_bar'] = n0 - len(E)
    assert ends_before_settlement(E.clock), 'T1: a horizon reaches the 15:00 settlement'
    E['base'] = with_base(E, clock_base(B, T, E.clock)); E['fp'], E['fp_res'] = L.first_passage(B, E.start_ns.to_numpy(), E.side.to_numpy(), E.adr.to_numpy(), PRIMARY)
    R = fix_moves(B, T, FIX); assert ends_before_settlement(R.et0), 'T2: a horizon reaches the 15:00 settlement'
    P = {h: fix_moves(B, T, h) for h in PLACEBO}
    return B, T, E, tally, R, P


def stats(E, R, P):
    x = E[f'h{PRIMARY}'].to_numpy(); ex = x - E.base.to_numpy(); d1 = E.trade_date.to_numpy(); pe, cie, _ = L.p_one(ex, pd.to_datetime(pd.Series(d1)).to_numpy())
    r1 = L.summary(x, COST / E.adr.to_numpy(), d1, HALF, LADDER, E.adr.to_numpy(), dict(
        horizons_gross={f'{h}m': float(E[f'h{h}'].mean()) for h in HOR}, best=float(E.best.mean()), worst=float(E.worst.mean()), excess=float(ex.mean()), excess_p=float(pe), excess_ci90=cie,
        up_breaks=[int((E.side > 0).sum()), float(x[(E.side > 0).to_numpy()].mean())], down_breaks=[int((E.side < 0).sum()), float(x[(E.side < 0).to_numpy()].mean())],
        target_first=float((E.fp > 0).mean()), stop_first=float((E.fp < 0).mean()), capped_net=float((E.fp_res - COST / E.adr).mean()), before_0930=[int((E.clock < 570).sum()), float(x[(E.clock < 570).to_numpy()].mean())]))
    ev, non = R[R.event], R[~R.event]; y = ev[f'h{PRIMARY}'].to_numpy(); d2 = ev.trade_date.to_numpy(); pd2, ci2, df2 = L.diff_boot(y, d2, non[f'h{PRIMARY}'].to_numpy(), non.trade_date.to_numpy())
    last = pd.Series(pd.to_datetime(R.trade_date)).groupby(pd.to_datetime(R.trade_date).dt.to_period('M').to_numpy()).transform('max').to_numpy() == pd.to_datetime(R.trade_date).to_numpy(); me = R[last & R.event.to_numpy()]
    plc = {f'{h}:00': [int(P[h].event.sum()), float(P[h][P[h].event][f'h{PRIMARY}'].mean())] for h in PLACEBO}; pm = float(np.mean([v[1] for v in plc.values()]))
    r2 = L.summary(y, COST / ev.adr.to_numpy(), d2, HALF, LADDER, ev.adr.to_numpy(), dict(
        horizons_gross={f'{h}m': float(ev[f'h{h}'].mean()) for h in HOR}, best=float(ev.best.mean()), worst=float(ev.worst.mean()), excess=float(df2), excess_p=float(pd2), excess_ci90=ci2,
        other_days=[int(len(non)), float(non[f'h{PRIMARY}'].mean())], fade_of_up=[int((ev.side < 0).sum()), float(y[(ev.side < 0).to_numpy()].mean())], fade_of_down=[int((ev.side > 0).sum()), float(y[(ev.side > 0).to_numpy()].mean())],
        month_end=[int(len(me)), float(me[f'h{PRIMARY}'].mean()) if len(me) else None], other_hours=plc, other_hours_mean=pm, fix_minus_other_hours=float(y.mean() - pm)))
    return {'T1': r1, 'T2': r2}


def show(res):
    for k, name in (('T1', "New York breaks London's morning range, with the break"), ('T2', 'the fade after the 4pm London fix')):
        r = res[k]
        print(f"{k} {name}: n {r['n']} | 120 min BEFORE costs {r['gross']:+.4f} of ADR20 (p {r['gross_p']:.4f}) | cost {r['cost']:.4f} | AFTER costs {r['mean']:+.4f} (90% {r['ci90'][0]:+.4f} to {r['ci90'][1]:+.4f}), p {r['p_one']:.4f}"
              + (f" Holm {r['holm_p']:.4f}" if 'holm_p' in r else '') + f" | finds from {r['found_80pct']:.4f} | halves {' / '.join('n/a' if h is None else f'{h:+.4f}' for h in r['halves'])} | above zero {r['above_zero']:.3f}")
        print(f"     excess over the baseline {r['excess']:+.4f} (p {r['excess_p']:.4f}) | by horizon before costs {r['horizons_gross']} | cost ladder after costs {r['ladder_net']} | best / worst inside 120 min {r['best']:+.3f} / {r['worst']:+.3f}")
        print('     ' + ' | '.join(f'{a} {b}' for a, b in r.items() if a in ('up_breaks', 'down_breaks', 'target_first', 'stop_first', 'capped_net', 'before_0930', 'other_days', 'fade_of_up', 'fade_of_down', 'month_end', 'other_hours', 'fix_minus_other_hours')))
        print(f"     by year (n, before costs): {r['by_year']}" + (f" | VERDICT: {r['verdict']}" if 'verdict' in r else ''))


def power():
    os.makedirs(OUT, exist_ok=True); B = L.load(ROOT, LO, HI); T = L.sessions(B); E, tally = t1_events(B, T); F = fix_events(fix_table(B, T, FIX)); ok = T.index[T.usable & T.adr.notna()]
    Z = B[B.trade_date.isin(ok) & (B.et == 540)]; s1 = float(np.nanstd(L.moves(B, Z.ns.to_numpy(), np.ones(len(Z)), T.adr.reindex(Z.trade_date).to_numpy(), (PRIMARY,))[f'h{PRIMARY}']))
    G = F[F.reading.notna()]; s2 = float(np.nanstd(L.moves(B, G.start_ns.to_numpy().astype(np.int64), np.ones(len(G)), G.adr.to_numpy(), (PRIMARY,))[f'h{PRIMARY}']))
    adr = T.adr[ok]; n1, n2 = len(E), int(F.event.sum())
    res = dict(sessions=int(len(T)), usable=int(len(ok)), on_grid=L.on_grid(ROOT, LO, HI), adr_ticks_median=float(adr.median()), adr_ticks_last250=float(adr.tail(250).median()), cost_ticks=COST,
               cost_share_median=float((COST / adr).median()), ladder_share={f'{t:.2f}': float((t / adr).median()) for t in LADDER}, t1=dict(tally=tally, events=n1, up=int((E.side > 0).sum()), sd_120m_all_sessions_0900=s1, found_80pct=2.80 * s1 / np.sqrt(n1)),
               t2=dict(ranked=int(F.ranked.sum()), events=n2, sd_120m_all_sessions_after_fix=s2, found_80pct=2.80 * s2 / np.sqrt(n2)))
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1)); return res


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: the look of row 360 was spent (' + rp + ')')
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first (prereg section 3)'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(L.log_look(dict(family=FAMILY, dataWindow='6E 2016-09-16..2025-05-16, 1-minute bars (explore; the first intraday read of the euro)', kind='EXPLORE', tests=2,
                                                label="row 360: the euro, New York's break of London's morning range and the fade after the 4pm London fix, raw 120-minute move after costs", script=SCRIPT, prereg=PREREG,
                                                claimSlug=CLAIM, ref=FAMILY, notes='2 counted tests, Holm 0.10; the same-clock baseline, seven other London hours and month ends are described, counted 0'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B, T, E, tally, R, P = measure(); res = stats(E, R, P)
    adj = L.OM.VAL.holm([res['T1']['p_one'], res['T2']['p_one']])
    for k, a in zip(('T1', 'T2'), adj):
        res[k]['holm_p'] = float(a); res[k]['verdict'] = L.verdict(res[k], ALPHA)
    E.to_parquet(os.path.join(OUT, 'moves_T1.parquet')); R.to_parquet(os.path.join(OUT, 'moves_T2.parquet')); res['tally_T1'] = tally; res['look'] = open(mk).read().strip(); L.jd(res, rp); show(res)


AUDIT_TOL = 0.02                                           # ticks. The audit reads FLOAT prices, the run integer ticks; the file's prices carry storage noise of about 0.002 tick (measured 2026-12-07, max 0.0024), a real disagreement is a tick or more


def audit(n=10 ** 9):
    """Another method on the raw file (float prices, pandas time index): T1 every event rebuilt from scratch (n caps a sample); T2 the WHOLE event set and every event's move. Moves and ADR20 agree within AUDIT_TOL ticks."""
    E, R = pd.read_parquet(os.path.join(OUT, 'moves_T1.parquet')), pd.read_parquet(os.path.join(OUT, 'moves_T2.parquet')); tk = L.TICK[ROOT]
    raw = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{ROOT}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))])
    assert pd.to_datetime(raw.trade_date).max() <= pd.Timestamp(HI) and pd.to_datetime(raw.trade_date).min() >= pd.Timestamp(LO); raw = raw.sort_index(); ny, ld = raw.index.tz_convert('America/New_York'), raw.index.tz_convert('Europe/London')
    raw['t_ny'], raw['t_ld'] = ny.strftime('%H:%M'), ld.strftime('%H:%M'); by = dict(tuple(raw.groupby('trade_date'))); bad1 = 0
    def exit_move(g, i_entry, side, adr):
        t0 = g.index[i_entry]; z = g[(g.index >= t0) & (g.index < t0 + pd.Timedelta(minutes=PRIMARY))]; return side * (z.close.iloc[-1] - g.open.iloc[i_entry]) / tk / adr
    S1 = E.sample(min(n, len(E)), random_state=7)
    for r in S1.itertuples():
        g = by[pd.Timestamp(r.trade_date)]; rg = g[(g.t_ny >= '03:00') & (g.t_ny <= '07:59')]; H, Lo = rg.high.max(), rg.low.min(); pos = np.flatnonzero(((g.t_ny >= '08:00') & (g.t_ny <= '10:59')).to_numpy()); got = None
        for j in pos:
            pc = g.close.iloc[j - 1]; ins = Lo - tk / 4 <= pc <= H + tk / 4; up, dn = ins and g.high.iloc[j] >= H + 0.75 * tk, ins and g.low.iloc[j] <= Lo - 0.75 * tk
            if up or dn:
                got = (j, 1.0 if up else -1.0, up and dn); break
        okk = got is not None and not got[2] and got[1] == r.side and int(g.index[got[0]].value) == int(r.ns) and abs(exit_move(g, got[0] + 1, got[1], r.adr) - r.h120) * r.adr < AUDIT_TOL; bad1 += 0 if okk else 1
    rows = []
    for td, g in by.items():
        a, b, e = g[(g.t_ld >= '15:25') & (g.t_ld <= '15:29')], g[(g.t_ld >= '15:55') & (g.t_ld <= '15:59')], np.flatnonzero((g.t_ld == '16:05').to_numpy())
        rows.append(dict(trade_date=td, bars=len(g), one=g.contract.nunique() == 1, rng=(g.high.max() - g.low.min()) / tk, reading=(b.close.iloc[-1] - a.close.iloc[-1]) / tk if len(a) and len(b) and len(e) else np.nan, ie=e[0] if len(e) else -1))
    A = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True); thin = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{ROOT}.parquet'), columns=['trade_date', 'thin_front'])
    A = A[~A.trade_date.isin(set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date)))].reset_index(drop=True); us = (A.bars >= 900) & A.one
    A['adr'] = A.rng.where(us).shift(1).rolling(20, min_periods=15).mean(); v = (A.reading.abs() / A.adr).where(us & A.adr.notna()); A['v'] = v; fin = A[A.v.notna()].copy()
    fin['rank'] = [np.nan if i < L.MIN_REF else float((fin.v.iloc[max(0, i - L.REF):i] < fin.v.iloc[i]).mean()) for i in range(len(fin))]
    mine = fin[(fin['rank'] >= L.TOP) & (fin.reading != 0)]; saved = R[R.event]; same_set = set(pd.to_datetime(saved.trade_date)) <= set(mine.trade_date); extra = len(set(mine.trade_date) - set(pd.to_datetime(saved.trade_date)))
    M2 = saved.merge(mine[['trade_date', 'reading', 'adr', 'ie']], on='trade_date', suffixes=('', '_a')); bad2 = 0
    for r in M2.itertuples():
        g = by[pd.Timestamp(r.trade_date)]; okk = abs(exit_move(g, int(r.ie), -np.sign(r.reading_a), r.adr_a) - r.h120) * r.adr < AUDIT_TOL and abs(r.adr_a - r.adr) < AUDIT_TOL and -np.sign(r.reading_a) == r.side; bad2 += 0 if okk else 1
    res = dict(t1_sampled=int(len(S1)), t1_mismatch=int(bad1), t2_events_saved=int(len(saved)), t2_events_rebuilt=int(len(mine)), t2_saved_all_in_rebuilt=bool(same_set), t2_rebuilt_not_saved=int(extra), t2_move_mismatch=int(bad2))
    L.jd(res, os.path.join(OUT, 'audit.json')); print(json.dumps(res)); return res


def selftest():
    ok = []; t = L.TICK[ROOT]
    def chk(name, cond):
        ok.append(bool(cond)); print(('ok   ' if cond else 'FAIL ') + name)
    def day(date, bars):                                   # bars: list of (HH:MM New York, open, high, low, close) in ticks -> a lib frame for one trade date
        idx = pd.DatetimeIndex([pd.Timestamp(f'{date} {hm}', tz='America/New_York') for hm, *_ in bars]).tz_convert('UTC')
        return L.frame(pd.DataFrame({'contract': 'X', 'open': [b[1] * t for b in bars], 'high': [b[2] * t for b in bars], 'low': [b[3] * t for b in bars], 'close': [b[4] * t for b in bars], 'trade_date': pd.Timestamp(date)}, index=idx), ROOT)
    def flat(a, b, px):                                    # every minute a..b (New York minutes), flat at px
        return [(f'{m // 60:02d}:{m % 60:02d}', px, px, px, px) for m in range(a, b + 1)]
    k = np.arange(20000, 25000); chk('tick arithmetic: every 6E price on the half-pip grid maps to its own integer, and a one-tick break is never missed', (L.to_ticks(np.round(k * t, 10), t) == k).all() and (L.to_ticks(np.round((k + 1) * t, 10), t) >= L.to_ticks(np.round(k * t, 10), t) + 1).all())
    T1 = pd.DataFrame({'usable': [True], 'adr': [400.0]}, index=[pd.Timestamp('2024-06-20')])
    base = flat(180, 479, 21000); base[10] = ('03:10', 21000, 21010, 20960, 21000)                                                       # the range: high 21010, low 20960
    b1 = base + flat(480, 489, 21005) + [('08:10', 21005, 21011, 21004, 21011), ('08:11', 21012, 21013, 21011, 21012)] + flat(492, 610, 21012) + [('10:11', 21012, 21060, 21012, 21052)] + flat(612, 800, 21052)
    B1 = day('2024-06-20', b1); E, tl = t1_events(B1, T1); M = L.moves(B1, E.start_ns.to_numpy(), E.side.to_numpy(), E.adr.to_numpy(), HOR)
    chk('T1 hand-worked: range 20960-21010, first trade a tick above at 08:10, entry 08:11 open 21012, 120 minutes later the 10:10 close 21012 -> 0 (the 10:11 bar starts at the horizon and is not read)', len(E) == 1 and E.side[0] == 1 and E.clock[0] == 491 and abs(M.h120[0]) < 1e-12)
    b2 = base + flat(480, 489, 21005) + [('08:10', 21005, 21011, 21004, 21011), ('08:11', 21012, 21013, 21011, 21012)] + flat(492, 609, 21012) + [('10:10', 21012, 21060, 21012, 21052)] + flat(611, 800, 21052)
    B2 = day('2024-06-20', b2); E2, _ = t1_events(B2, T1); M2 = L.moves(B2, E2.start_ns.to_numpy(), E2.side.to_numpy(), E2.adr.to_numpy(), HOR); fp, fr = L.first_passage(B2, E2.start_ns.to_numpy(), E2.side.to_numpy(), E2.adr.to_numpy(), PRIMARY)
    chk('T1 hand-worked: the 10:10 bar closes 21052 -> +40 ticks = +0.10 of a 400-tick ADR20; best excursion +48 ticks; +0.25 ADR (100 ticks) not reached -> no target, no stop', abs(M2.h120[0] - 0.10) < 1e-12 and abs(M2.best[0] - 0.12) < 1e-12 and fp[0] == 0 and abs(fr[0] - 0.10) < 1e-12)
    b3 = base + flat(480, 489, 21005) + [('08:10', 21005, 21011, 20959, 21000)] + flat(491, 800, 21000); chk('T1: a bar that trades beyond both edges at once gives no event that day', len(t1_events(day('2024-06-20', b3), T1)[0]) == 0)
    b4 = base + [('08:00', 21000, 21020, 21000, 21015)] + flat(481, 489, 21015) + [('08:10', 21015, 21030, 21015, 21030)] + flat(491, 800, 21030); E4, _ = t1_events(day('2024-06-20', b4), T1)
    chk('T1: only the FIRST break counts (08:00, entry 08:01); a later bar that starts outside the range is not a second event', len(E4) == 1 and E4.clock[0] == 481)
    b5 = base + flat(480, 489, 21005) + [('08:10', 21005, 21005, 20959, 20959), ('08:11', 20958, 20958, 20850, 20855)] + flat(492, 800, 20855); B5 = day('2024-06-20', b5); E5, _ = t1_events(B5, T1); fp5, fr5 = L.first_passage(B5, E5.start_ns.to_numpy(), E5.side.to_numpy(), E5.adr.to_numpy(), PRIMARY)
    chk('T1 down break: side -1; target (100 ticks) reached in the entry bar -> target first, +0.25', E5.side[0] == -1 and fp5[0] == 1 and fr5[0] == 0.25)
    T2 = pd.DataFrame({'usable': [True, True], 'adr': [400.0, 400.0]}, index=[pd.Timestamp('2024-06-20'), pd.Timestamp('2024-03-20')])
    def fixday(date, hm_a, hm_b, hm_e):                    # price 21000 until hm_a (15:29 London), 21030 from the next minute to hm_b (15:59 London), entry bar open 21031, then 21011
        a, b_, e = (int(x[:2]) * 60 + int(x[3:]) for x in (hm_a, hm_b, hm_e)); return day(date, flat(a - 60, a, 21000) + flat(a + 1, b_, 21030) + flat(b_ + 1, e - 1, 21030) + [(hm_e, 21031, 21031, 21031, 21031)] + flat(e + 1, e + 200, 21011))
    Bs = pd.concat([fixday('2024-06-20', '10:29', '10:59', '11:05'), fixday('2024-03-20', '11:29', '11:59', '12:05')]).sort_values('ns').reset_index(drop=True); F = fix_table(Bs, T2, FIX)
    chk('T2 clocks: the fix is read in London time: 11:00 New York in June, 12:00 New York on 2024-03-20 (clocks an hour closer); reading +30 ticks on both', bool((F.reading == 30).all()) and int(F.et0.loc[pd.Timestamp('2024-06-20')]) == 665 and int(F.et0.loc[pd.Timestamp('2024-03-20')]) == 725)
    Fm = F.copy(); Fm['side'] = -np.sign(Fm.reading); Mv = L.moves(Bs, Fm.start_ns.to_numpy().astype(np.int64), Fm.side.to_numpy(), Fm.adr.to_numpy(), HOR)
    chk('T2 hand-worked: reading up 30 -> fade (short) from 21031; 120 minutes later 21011 -> +20 ticks = +0.05 of ADR20', np.allclose(Mv.h120.to_numpy(), 0.05))
    v = np.r_[np.linspace(0.01, 0.05, 45), 0.2, 0.001]; G = fix_events(pd.DataFrame({'reading': np.r_[np.ones(45), 80.0, -1.0], 'v': v}))
    chk('T2 rule: needs 40 prior sessions; the largest reading in 60 is an event and is faded; a small one is ranked and not an event', G['rank'][:40].isna().all() and bool(G.event[45]) and G.side[45] == -1 and bool(G.ranked[46]) and not bool(G.event[46]) and G.side[46] == 1)
    v2 = v.copy(); v2[46] = 9.0; chk('the rank is causal: changing a later session leaves every earlier rank as it was', np.array_equal(L.prior_rank(v)[:46], L.prior_rank(v2)[:46], equal_nan=True))
    chk('cost: one tick a side plus the fee = 2.768 ticks = 17.30 dollars; on a 150-tick ADR20 that is 1.85% of the range', abs(COST * 6.25 - 17.30) < 1e-9 and abs(COST / 150 - 0.01845) < 1e-4)
    r = dict(mean=0.01, holm_p=0.05, p_one=0.04, excess=0.01, excess_p=0.05, halves=[0.01, 0.02])
    chk('verdict order: PASS needs Holm, the baseline and both halves; a negative excess over the baseline is NOT SHOWN, not a lean', L.verdict(r) == 'PASSES THE RAW SCREEN' and L.verdict({**r, 'holm_p': 0.2}) == 'LEAN' and L.verdict({**r, 'holm_p': 0.2, 'excess': -0.001}) == 'NOT SHOWN' and L.verdict({**r, 'halves': [0.01, -0.01]}) == 'NOT SHOWN')
    rng = np.random.default_rng(1); da = pd.date_range('2020-01-01', periods=600, freq='B'); xa = rng.normal(0, 1, 300); ev, od = np.arange(600) % 2 == 0, np.arange(600) % 2 == 1
    p0 = L.diff_boot(xa, da[ev], xa, da[od])[0]; p1 = L.diff_boot(xa + 0.5, da[ev], xa, da[od])[0]            # the same 300 numbers on alternate days: a true difference of exactly zero
    chk('difference bootstrap: the same numbers on alternate days are not told apart (p near one half); the same numbers shifted by half a unit are', 0.3 < p0 < 0.7 and p1 < 0.01)
    chk('settlement guard: an entry at 13:01 New York with 120 minutes is refused, 11:00 is fine', not ends_before_settlement([781]) and ends_before_settlement([660]))
    Cb = pd.DataFrame({'trade_date': pd.to_datetime(['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-02']), 'clock': np.array([500, 500, 500, 501], np.int32), 'x': [1.0, 2.0, 3.0, 9.0]})
    Eb = pd.DataFrame({'trade_date': pd.to_datetime(['2024-01-03', '2024-01-05']), 'clock': [500, 500], 'side': [-1.0, 1.0]})
    chk('same-clock baseline: an event\'s own day is left out (-(1 + 3) / 2 = -2), another minute is not mixed in, a day with no bar at that minute uses all three (+2)', np.allclose(with_base(Eb, Cb), [-2.0, 2.0]))
    b6 = base + flat(480, 489, 21005) + [('08:10', 21005, 21011, 21004, 21011), ('08:11', 21012, 21112, 20912, 21012)] + flat(492, 800, 21012); B6 = day('2024-06-20', b6); E6, _ = t1_events(B6, T1)
    chk('target-before-stop: a bar that reaches both the target and the stop counts as the STOP (review J222)', L.first_passage(B6, E6.start_ns.to_numpy(), E6.side.to_numpy(), E6.adr.to_numpy(), PRIMARY)[0][0] == -1)
    Sx = L.synthetic(ROOT, n_days=24, seed=3); Ts = L.sessions(Sx); r = Ts.rng.to_numpy()
    chk('ADR20 is causal: a session\'s figure is the mean range of the 20 sessions BEFORE it, its own range is not in it', abs(Ts.adr.iloc[21] - r[1:21].mean()) < 1e-9 and abs(Ts.adr.iloc[23] - r[3:23].mean()) < 1e-9 and np.isnan(Ts.adr.iloc[10]))
    chk('the loader refuses the euro\'s older years and anything past 2025-05-16', _refuses(lambda: L.load(ROOT, '2010-03-11', '2016-09-15')) and _refuses(lambda: L.load(ROOT, '2016-09-16', '2025-06-30')) and _refuses(lambda: L.load(ROOT, '2016-09-01', '2025-05-16')))
    print(f'{sum(ok)} of {len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def _refuses(f):
    try:
        f(); return False
    except AssertionError:
        return True


def dryrun():
    """The whole run path (measure, stats, Holm, verdicts, files, printing) on made-up random-walk bars: no market data and no look. A crash here costs nothing."""
    import tempfile
    global OUT
    OUT = tempfile.mkdtemp(prefix='euro_dry_', dir=os.environ.get('DRY_DIR')); L.load = lambda root, lo, hi, vault=False: L.synthetic(root); L.log_look = lambda lk: 0; open(os.path.join(OUT, 'power.json'), 'w').write('{}'); run()
    r = json.load(open(os.path.join(OUT, 'result.json'))); assert set(r) >= {'T1', 'T2', 'tally_T1', 'look'} and all(k in r[x] for x in ('T1', 'T2') for k in ('verdict', 'holm_p', 'excess_p', 'ladder_net', 'by_year'))
    assert pd.read_parquet(os.path.join(OUT, 'moves_T1.parquet')).base.notna().all(); print('DRY RUN OK (made-up bars; the numbers above mean nothing):', OUT)


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run, 'audit': audit, 'dryrun': dryrun}[sys.argv[1]]()
