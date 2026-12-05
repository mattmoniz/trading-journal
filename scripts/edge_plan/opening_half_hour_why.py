"""WHY is row 295's opening-half-hour lead front-loaded, and what form of it can be traded? (register row 296, descriptive exploration on
the 2016-2025 history that rows 290-295 already read; family opening_half_hour_20261204.) User 2026-12-04 ~21:20 ET: "Need to polish those
weakspots and findnout why ... This lead is real ... Be open minded... dig in".
Look 861 / 862 found: an entry one minute after 10:00 halves the ride, two minutes late it is near zero; part of the gain lands in the first
second after 10:00:00. This script measures, with ONE look logged first (hr-023; the cells read are charged as tests because they will guide
which form is taken to the 2010-2016 history):
  ticks : every RTH session with an opening reading, from the raw trades (hr-028: one day at a time): a per-second grid 09:40:00-10:35:00 ET
          (price just before each second, first trade in it, trades and contracts in it) and EXACT trade-level rides (row 284's barriers) for
          a ladder of entry times from 20 minutes before to 30 minutes after 10:00:00, both directions. A stop fills at the first trade
          through it (cv-030), a target at its price.
  tick_report : the second-by-second picture (what happens at 10:00:00 vs every other minute boundary), report-like days (a burst of trades in
          the 10:00:00 second, direction-free), the entry-time ladder, stop slippage.
  bars  : from the trade-level minute frame: the read-time curve (the same rule read at 09:40 ... 10:30 since the open), time exits, context
          splits, 2020 by quarter.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_why.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402
import ease_asym as EA  # noqa: E402
import slow_buildup as SB  # noqa: E402
import opening_half_hour as OH  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour')
TICKS = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')
NS, US = DA.NS_MIN, 1_000_000
G0_S, G_N = -20 * 60, 55 * 60                     # the per-second grid: 09:40:00 .. 10:35:00 (seconds relative to 10:00:00)
DELAYS = (-1200, -900, -600, -300, -120, -60, -30, -10, -1, 0, 1, 2, 5, 10, 30, 60, 120, 300, 600, 900, 1800)   # entry time, seconds from 10:00:00
KS = (0.25, 0.10)                                 # barrier in ADR20 (0.25 = row 284's; 0.10 = a tight version for sizing)
HORIZON_MIN = 120
READ_CLOCKS = (580, 585, 590, 595, 599, 600, 601, 602, 605, 610, 615, 630)      # decision times of the read-time curve (600 = 10:00 ET)
EXIT_MIN = (1, 2, 3, 5, 10, 15, 30, 60, 90, 120, 180, 240, 355)
TESTS = len(DELAYS) + len(READ_CLOCKS) + len(EXIT_MIN) + 9                      # cells read with selection in mind (9 context splits)
BIG = 10**12


def log_look():
    mk = os.path.join(OUT, 'look_why.txt')
    if os.path.exists(mk):
        return open(mk).read().strip()                                          # one look for the whole exploration (all stages)
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=OH.FAMILY, dataWindow=f'NQ+ES every trade 09:40-12:30 ET + trade-level minute frame, explore {OH.EXPLORE[0]}..{OH.EXPLORE[1]}', kind='EXPLORE', tests=TESTS,
        label='Row 296 exploration: WHY the opening-half-hour lead is front-loaded and which form can be traded: second-by-second path around 10:00:00, entry-time ladder with trade-level rides, read-time curve, time exits, context splits. Read for selection; the chosen form goes to the 2010-2016 history',
        script='scripts/edge_plan/opening_half_hour_why.py', prereg=OH.PREREG, claimSlug=OH.FAMILY, ref='opening_half_hour_20261204_why1',
        notes={'delays_s': DELAYS, 'read_clocks': READ_CLOCKS, 'exit_min': EXIT_MIN, 'barriers': KS})) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-300:])
    look = p.stdout.strip().split('\n')[-1]; open(mk, 'w').write(look + '\n')
    return look


# ---------------------------------------------------------------- trade-level pieces
def fp_ticks(ts, px, i0, t_entry, adr, k, horizon_us=HORIZON_MIN * 60 * US):
    """Exact first passage from the trade at index i0 (entry = its price): +-k x adr within the horizon. Returns
    (a_long, pts_long, a_short, pts_short, seconds_to_exit, stop_slip_long, stop_slip_short); pts before costs. A target fills at its
    price; a stop at the first trade through it (its own price: the slip is what a jump costs)."""
    e = px[i0]; i1 = int(np.searchsorted(ts, t_entry + horizon_us, 'left')); seg = px[i0:i1]
    if len(seg) < 2 or not np.isfinite(adr) or adr <= 0:
        return (np.nan,) * 7
    up, dn = e + k * adr, e - k * adr; hu, hd = seg >= up, seg <= dn
    iu = int(np.argmax(hu)) if hu.any() else BIG; idn = int(np.argmax(hd)) if hd.any() else BIG
    if iu < idn:
        return 1.0, up - e, -1.0, e - seg[iu], (ts[i0 + iu] - t_entry) / US, 0.0, seg[iu] - up
    if idn < iu:
        return -1.0, seg[idn] - e, 1.0, e - dn, (ts[i0 + idn] - t_entry) / US, dn - seg[idn], 0.0
    return 0.0, seg[-1] - e, 0.0, e - seg[-1], horizon_us / US, 0.0, 0.0


def tick_day(a):
    root, d, t0_ns, con, adr = a
    f = os.path.join(TICKS, root, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return None
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'size']); ts, px, sz = X.ts_us.to_numpy(), X.price.to_numpy(float), X['size'].to_numpy(float)
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sz = ts[o], px[o], sz[o]
    t0 = int(t0_ns) // 1000; secs = t0 + (G0_S + np.arange(G_N + 1)) * US
    idx = np.searchsorted(ts, secs, 'left')
    if idx[0] == 0 or idx[-1] >= len(ts):                                       # no trade before 09:40 or none after 10:35 in the file
        return None
    cs = np.r_[0.0, np.cumsum(sz)]
    cnt = np.diff(idx).astype(np.int32); vol = (cs[idx[1:]] - cs[idx[:-1]]).astype(np.float32)
    before = px[idx - 1].astype(np.float64)                                    # price just before each second boundary
    first = np.where(cnt > 0, px[np.minimum(idx[:-1], len(px) - 1)], np.nan)    # first trade inside each second
    rides = np.full((len(DELAYS), len(KS), 7), np.nan)
    for j, dl in enumerate(DELAYS):
        te = t0 + dl * US; i0 = int(np.searchsorted(ts, te, 'left'))
        if i0 >= len(ts) or ts[i0] - te > 5 * US:                               # no trade within 5 seconds of the entry time: no trade
            continue
        for q, k in enumerate(KS):
            rides[j, q] = fp_ticks(ts, px, i0, te, adr, k)
    sub = ts[(ts >= t0 - 600 * US) & (ts < t0 + 600 * US)] % US
    return dict(date=d, whole_second_share=float((sub == 0).mean()) if len(sub) else np.nan, cnt=cnt, vol=vol, before=before, first=first, rides=rides)


def ticks_stage():
    from multiprocessing import Pool
    print(log_look(), flush=True)
    for root in ('NQ', 'ES'):
        E = pd.read_parquet(os.path.join(OUT, f'sessions_{root}.parquet')); E = E[E.part == 'RTH'].sort_values('ns')
        tasks = [(root, d, int(t), c, float(a)) for d, t, c, a in zip(E.trade_date.dt.strftime('%Y-%m-%d'), E.start_ns, E.contract, E.adr)]
        with Pool(4) as pool:
            res = [r for r in pool.imap(tick_day, tasks, chunksize=16) if r is not None]
        np.savez_compressed(os.path.join(OUT, f'why_ticks_{root}.npz'), date=np.array([r['date'] for r in res]), whole=np.array([r['whole_second_share'] for r in res]),
                            cnt=np.stack([r['cnt'] for r in res]), vol=np.stack([r['vol'] for r in res]), before=np.stack([r['before'] for r in res]),
                            first=np.stack([r['first'] for r in res]), rides=np.stack([r['rides'] for r in res]))
        print(root, 'sessions', len(E), 'with trades', len(res), flush=True)


# ---------------------------------------------------------------- the second-by-second report
def load_ticks(root):
    Z = np.load(os.path.join(OUT, f'why_ticks_{root}.npz'), allow_pickle=False)
    E = pd.read_parquet(os.path.join(OUT, f'sessions_{root}.parquet')); E = E[E.part == 'RTH'].copy(); E['date'] = E.trade_date.dt.strftime('%Y-%m-%d')
    E = E.set_index('date').reindex(Z['date']).reset_index()
    return E, Z


def sec(s):
    """Grid index of the second boundary s seconds from 10:00:00."""
    return s - G0_S


def bursts(Z):
    """Direction-free marker of a scheduled 10:00:00 report: trades in the 10:00:00 second / the median second of the two minutes before."""
    c = Z['cnt'].astype(float); base = np.median(c[:, sec(-120):sec(0)], axis=1)
    return c[:, sec(0)] / np.maximum(base, 1.0)


def era_of(dates):
    d = pd.to_datetime(dates); out = np.full(len(d), '', dtype=object)
    for nm, lo, hi in W.ERAS:
        out[(d >= lo) & (d <= hi)] = nm
    return out


def mean_ci(x, days, seed=296_001):
    x = np.asarray(x, float); m = np.isfinite(x)
    if m.sum() < 5:
        return 'n %d' % m.sum()
    b = Q.boot_mean(x[m], np.asarray(days)[m], n=4000, seed=seed)
    return '%+.4f [%+.4f, %+.4f] n %d' % (x[m].mean(), np.percentile(b, 5), np.percentile(b, 95), m.sum())


def tick_report():
    print(log_look(), flush=True)
    for root in ('NQ', 'ES'):
        E, Z = load_ticks(root); s = E.s.to_numpy(float); ev = E.fifth.to_numpy(bool); adr = E.adr.to_numpy(float); days = E.trade_date.to_numpy()
        before, cnt, era, br = Z['before'], Z['cnt'], era_of(E.trade_date), bursts(Z); yr = pd.to_datetime(E.trade_date).dt.year.to_numpy()
        print(f'===== {root}: {len(E)} RTH sessions with trades, {int(ev.sum())} event days (top / bottom fifth of the opening ratio, seen + unseen)')
        print('   share of trades stamped on a whole second, by year (near 0.1 = one-second stamps with a counter; near 0 = real milliseconds): ' +
              ' '.join('%d:%.3f' % (y, np.nanmean(Z['whole'][yr == y])) for y in sorted(set(yr))))
        mv = lambda a, b: s * (before[:, sec(b)] - before[:, sec(a)]) / adr * 100          # noqa: E731  signed move a -> b, percent of ADR20
        H = (1, 2, 5, 10, 30, 60, 120, 180, 300, 600, 900, 1200, 1800, 2100)
        for nm, m in (('event days', ev), ('non-event days (on the ratio side of its median)', ~ev)):
            print(f'   {nm}: signed move from the price just before 10:00:00, percent of ADR20, by seconds after: ' + ' | '.join('%ds %+.2f' % (h, np.nanmean(mv(0, h)[m])) for h in H))
        for e in ('E1', 'E2', 'E3'):
            m = ev & (era == e)
            print(f'      event days {e} (n {int(m.sum())}): ' + ' | '.join('%ds %+.2f' % (h, np.nanmean(mv(0, h)[m])) for h in H) +
                  ' || in points: ' + ' | '.join('%ds %+.2f' % (h, np.nanmean((mv(0, h) * adr / 100)[m])) for h in (1, 60, 120, 600, 2100)))
        print('   event days, with CI: first second ' + mean_ci(mv(0, 1)[ev], days[ev]) + ' | 1 s -> 120 s ' + mean_ci(mv(1, 120)[ev], days[ev]) + ' | 120 s -> 2100 s ' + mean_ci(mv(120, 2100)[ev], days[ev]))
        print('   event days: the minute BEFORE 10:00 (09:59:00 -> 10:00:00; inside the reading, shown for the size only) ' + mean_ci(mv(-60, 0)[ev], days[ev]))
        m1 = mv(0, 1); print('   event days, first second: with the opening %.3f, against %.3f, flat %.3f | non-event days: with %.3f, against %.3f, flat %.3f' % (
            (m1[ev] > 0).mean(), (m1[ev] < 0).mean(), (m1[ev] == 0).mean(), (m1[~ev] > 0).mean(), (m1[~ev] < 0).mean(), (m1[~ev] == 0).mean()))
        # every minute boundary: the same one-second statistic (10:00:00 against its neighbours; before 10:00 the side is not yet known: size only)
        rows = []
        for b in range(-15 * 60, 31 * 60, 60):
            x = mv(b, b + 1)[ev]; rows.append('%+d:%+.3f/%.2f' % (b // 60, np.nanmean(x), (x > 0).sum() / max(((x > 0) | (x < 0)).sum(), 1)))
        print('   event days, the first second of every minute from 09:45 to 10:30 [minute from 10:00 : mean signed move, pct of ADR20 / share with the opening among non-flat]:\n      ' + ' '.join(rows))
        q = np.nanquantile(br, [0.5, 0.7, 0.8, 0.9, 0.95, 0.99])
        print('   burst = trades in the 10:00:00 second / the median second of 09:58-10:00; quantiles 50/70/80/90/95/99: ' + ' '.join('%.1f' % v for v in q) +
              ' | share of sessions with burst >= 5: %.3f, >= 10: %.3f' % ((br >= 5).mean(), (br >= 10).mean()))
        dow = pd.to_datetime(E.trade_date).dt.dayofweek.to_numpy(); dom = pd.to_datetime(E.trade_date).dt.day.to_numpy()
        print('   share of sessions with burst >= 10 by weekday Mon..Fri: ' + ' '.join('%.2f' % (br[dow == k] >= 10).mean() for k in range(5)) +
              ' | on the first three calendar days of a month: %.2f, other days: %.2f' % ((br[dom <= 3] >= 10).mean(), (br[dom > 3] >= 10).mean()))
        for nm, m in (('burst >= 10 (report-like)', br >= 10), ('burst 3-10', (br >= 3) & (br < 10)), ('burst < 3 (ordinary)', br < 3)):
            me = m & ev; x1 = m1[me]
            print(f'   event days, {nm}: n {int(me.sum())} | first second {np.nanmean(x1):+.3f} pct ADR, with the opening {(x1 > 0).sum() / max(((x1 > 0) | (x1 < 0)).sum(), 1):.3f} of non-flat | '
                  f'0 -> 120 s {np.nanmean(mv(0, 120)[me]):+.3f} | 120 s -> 2100 s {np.nanmean(mv(120, 2100)[me]):+.3f}')
            ma = m & ~ev; xa = m1[ma]
            print(f'      non-event days, same burst band: n {int(ma.sum())} | first second {np.nanmean(xa):+.3f}, with the ratio side {(xa > 0).sum() / max(((xa > 0) | (xa < 0)).sum(), 1):.3f} of non-flat')
        # the entry-time ladder: exact trade-level rides, row 284's barriers, the 10:00 signal (entries before 10:00 are NOT a rule: the signal is not known yet)
        R = Z['rides']; sl = s == 1
        for q_, k in enumerate(KS):
            print(f'   entry-time ladder, +-{k} ADR20, {HORIZON_MIN} min, event days [seconds from 10:00:00: n / targets minus stops / $ per trade net of {Q.COST} pt' + (' (NQ only)' if root == 'ES' else '') + ']:')
            for nm, m in (('all event days', ev), ('report-like (burst >= 10)', ev & (br >= 10)), ('ordinary (burst < 3)', ev & (br < 3)), ('E3 2023-25', ev & (era == 'E3'))):
                out = []
                for j, dl in enumerate(DELAYS):
                    a = np.where(sl, R[:, j, q_, 0], R[:, j, q_, 2])[m]; p = np.where(sl, R[:, j, q_, 1], R[:, j, q_, 3])[m]; f = np.isfinite(a)
                    out.append('%+d: %d / %+.3f / $%+.2f' % (dl, f.sum(), np.nanmean(a), 2 * (np.nanmean(p) - Q.COST)))
                print(f'      {nm}: ' + ' | '.join(out))
            j0 = DELAYS.index(0); a0 = np.where(sl, R[:, j0, q_, 0], R[:, j0, q_, 2]); slip = np.where(sl, R[:, j0, q_, 5], R[:, j0, q_, 6]); st = ev & (a0 == -1)
            print(f'      stops at entry 0 s: n {int(st.sum())}, mean slip beyond the stop {np.nanmean(slip[st]):.2f} pts, 95th pct {np.nanquantile(slip[st], 0.95):.2f}, max {np.nanmax(slip[st]):.2f}; '
                  f'median seconds to exit, targets {np.nanmedian(R[:, j0, q_, 4][ev & (a0 == 1)]):.0f}, stops {np.nanmedian(R[:, j0, q_, 4][st]):.0f}')
            b0 = np.where(E.s.to_numpy() == 1, E.ride_L.to_numpy(float), E.ride_S.to_numpy(float))
            print('      check against the frozen bar-level ride (look 860) on the same event days: bars %+.4f, trades %+.4f, same outcome on %.3f of days' % (
                np.nanmean(b0[ev]), np.nanmean(a0[ev]), np.nanmean((b0 == a0)[ev & np.isfinite(a0)])) if q_ == 0 else '')
        pv = os.path.join(OUT, f'why_reads_{root}.parquet')
        if os.path.exists(pv):                                                  # the 09:59 read (bars 09:30-09:58), entered at 09:59:00: a real rule, exact rides
            V = pd.read_parquet(pv); V = V[V.read == 599].set_index(V[V.read == 599].trade_date.dt.strftime('%Y-%m-%d')).reindex(Z['date'])
            sv = np.where(V.fifth.fillna(False).to_numpy(bool), V.s.to_numpy(float), 0.0); m = sv != 0; j = DELAYS.index(-60)
            for q_, k in enumerate(KS):
                a = np.where(sv == 1, R[:, j, q_, 0], R[:, j, q_, 2]); p = np.where(sv == 1, R[:, j, q_, 1], R[:, j, q_, 3])
                print(f'   RULE read at 09:59:00 (bars 09:30-09:58), entered at the first trade of 09:59:00, +-{k} ADR20, exact rides: n {int(m.sum())} / {np.nanmean(a[m]):+.3f} / ${2 * (np.nanmean(p[m]) - Q.COST):+.2f}'
                      f' | by era ' + ' '.join('%s %+.3f ($%+.2f, n %d)' % (e, np.nanmean(a[m & (era == e)]), 2 * (np.nanmean(p[m & (era == e)]) - Q.COST), (m & (era == e)).sum()) for e in ('E1', 'E2', 'E3')) +
                      f' | report-like {np.nanmean(a[m & (br >= 10)]):+.3f} (n {int((m & (br >= 10)).sum())}), ordinary {np.nanmean(a[m & (br < 3)]):+.3f} (n {int((m & (br < 3)).sum())})')
            x = sv * (before[:, sec(0)] - before[:, sec(-60)]) / adr * 100
            print('      its own 09:59 minute (outside the reading), signed pct of ADR20: ' + mean_ci(x[m], days[m]) + ' | first second after 10:00:00: ' + mean_ci((sv * (before[:, sec(1)] - before[:, sec(0)]) / adr * 100)[m], days[m]))


# ---------------------------------------------------------------- minute-frame pieces: read-time curve, time exits, context
def reads(B):
    """The frozen rule read at other times: the ratio over the bars from 09:30 to the decision time (decision clock c = c - 570 bars), its
    percentile among the prior 60 sessions' readings at the same time, top / bottom fifth, entry at the next bar's open."""
    R = EA.readings(B); g = R._g.to_numpy(); R['adr'] = Q.adr20(R).reindex(R.trade_date).to_numpy(float); out = {}
    for c in READ_CLOCKS:
        S = lambda col: W.roll(R[col].to_numpy(float), c - 570, g)                 # noqa: E731
        with np.errstate(invalid='ignore', divide='ignore'):
            er, mvv = np.log((S('upm') / S('askv')) / (S('dnm') / S('bidv'))), np.log(S('upm') / S('dnm'))
        m = ((R.part == 'RTH') & (R.clock == c)).to_numpy()
        E = R.loc[m, ['ns', 'trade_date', 'contract', 'adr']].copy(); E['er'], E['mv'] = er[m], mvv[m]
        E = E.replace([np.inf, -np.inf], np.nan); E = E[E.er.notna() & (E.adr > 0)].sort_values('ns')
        E['p_er'], E['p_mv'] = OH.prior_pct(E.er.to_numpy(float)), OH.prior_pct(E.mv.to_numpy(float))
        E = E[E.p_er.notna() & (E.p_er != 0.5)].reset_index(drop=True)
        E['s'] = np.where(E.p_er > 0.5, 1, -1); E['fifth'] = (E.p_er >= 1 - OH.FIFTH) | (E.p_er <= OH.FIFTH); E['start_ns'] = E.ns + NS; E['read'] = c
        out[c] = E
    return out


def day_context(B):
    """Per trade date, from bars that closed by 10:00: the gap, the overnight move, yesterday's US-session range, the opening range."""
    c = B.clock.to_numpy(); rth = (c >= 571) & (c <= 960); D = B[rth].groupby('trade_date').agg(hi=('high', 'max'), lo=('low', 'min'), cl=('close', 'last'), op=('open', 'first'))
    O = B[(c >= 571) & (c <= 600)].groupby('trade_date').agg(or_hi=('high', 'max'), or_lo=('low', 'min'), px10=('close', 'last'))
    G = B[c >= 1081].groupby('trade_date').open.first().rename('on_open')        # the 18:00 bar of the trade date's Globex session
    X = D.join(O).join(G); X['p_hi'], X['p_lo'], X['p_cl'] = X.hi.shift(1), X.lo.shift(1), X.cl.shift(1)
    return X


def bars_stage():
    print(log_look(), flush=True)
    for root in ('NQ', 'ES'):
        B = EA.frame(root); RD = reads(B); o = pd.Series(B.open.to_numpy(float), index=B.ns.to_numpy()); cl = pd.Series(B.close.to_numpy(float), index=B.ns.to_numpy())
        con = pd.Series(B.contract.to_numpy(), index=B.ns.to_numpy()); keep = []
        print(f'===== {root} read-time curve: the ratio since 09:30 read at the decision time, top / bottom fifth of the prior 60 sessions at that time, entry at the next bar open, row 284 ride [n / targets minus stops / $]', flush=True)
        for c in READ_CLOCKS:
            X = OH.with_rides(B, RD[c]); Zt = OH.traded(X, np.where(X.fifth, X.s, 0)); Zm = OH.traded(X, np.where((X.p_mv >= 0.8), 1, np.where(X.p_mv <= 0.2, -1, 0)))
            er = SB.era_means(Zt.trade_date, Zt.ride_a)
            print('   %02d:%02d  ratio %d / %+.3f / $%+.2f | eras %s | long %+.3f short %+.3f | travel alone %d / %+.3f / $%+.2f' % (
                c // 60, c % 60, len(Zt), Zt.ride_a.mean(), Zt.usd.mean(), json.dumps({k: round(v, 3) for k, v in er.items()}), Zt[Zt.s == 1].ride_a.mean(), Zt[Zt.s == -1].ride_a.mean(),
                len(Zm), Zm.ride_a.mean(), Zm.usd.mean()), flush=True)
            keep.append(X[['trade_date', 'read', 'p_er', 'p_mv', 's', 'fifth', 'adr', 'start_ns', 'ride_L', 'ride_S', 'usd_L', 'usd_S']])
        pd.concat(keep, ignore_index=True).to_parquet(os.path.join(OUT, f'why_reads_{root}.parquet'))
        ctx = day_context(B)
        for c in (600, 599):
            X = OH.with_rides(B, RD[c]); Zt = OH.traded(X, np.where(X.fifth, X.s, 0)).reset_index(drop=True); s = Zt.s.to_numpy(float); e0 = o.reindex(Zt.start_ns).to_numpy(float)
            print(f'--- {root} decision {c // 60:02d}:{c % 60:02d}, {len(Zt)} events: plain time exits (no stop, no target), signed move from the entry, percent of ADR20 [minutes held: mean / t / $ per trade E3 only, net]')
            e3 = (Zt.trade_date >= '2023-01-01').to_numpy(); row = []
            for h in EXIT_MIN:
                t = Zt.start_ns.to_numpy() + (h - 1) * NS; x = s * (cl.reindex(t).to_numpy(float) - e0); okc = (con.reindex(t).to_numpy() == Zt.contract.to_numpy()) if 'contract' in Zt else np.isfinite(x)
                u = np.where(okc, x / Zt.adr.to_numpy(float) * 100, np.nan); f = np.isfinite(u)
                row.append('%d: %+.2f / %.1f / $%+.1f' % (h, np.nanmean(u), np.nanmean(u) / (np.nanstd(u) / np.sqrt(f.sum())), 2 * (np.nanmean(x[e3 & f]) - Q.COST)))
            print('   ' + ' | '.join(row))
            C = ctx.reindex(Zt.trade_date); px = C.px10.to_numpy(float) if c == 600 else e0
            sp = {'gap with the trade': np.sign(C.op.to_numpy(float) - C.p_cl.to_numpy(float)) == s, 'overnight move with the trade': np.sign(C.op.to_numpy(float) - C.on_open.to_numpy(float)) == s,
                  'price beyond yesterday\'s US range, the trade\'s way': np.where(s == 1, px > C.p_hi.to_numpy(float), px < C.p_lo.to_numpy(float)),
                  'price beyond yesterday\'s close, the trade\'s way': np.where(s == 1, px > C.p_cl.to_numpy(float), px < C.p_cl.to_numpy(float))}
            orr = ((C.or_hi - C.or_lo) / Zt.adr.to_numpy(float)).to_numpy(float); A = pd.Series(Zt.adr.to_numpy(float)); vr = (A / A.rolling(250, min_periods=60).median().shift(1)).to_numpy(float)
            for nm, m in sp.items():
                m = np.asarray(m, bool); print('   %s: yes %s | no %s' % (nm, OH.trio(Zt[m]), OH.trio(Zt[~m])))
            for nm, v in (('opening range / ADR20', orr), ('ADR20 / its median over these events\' prior 250', vr), ('how one-sided (distance of the percentile from 0.5)', (Zt.p_er - 0.5).abs().to_numpy(float))):
                f = np.isfinite(v); qs = np.nanquantile(v, [1 / 3, 2 / 3])
                print(f'   {nm} thirds (cuts {qs[0]:.3f}, {qs[1]:.3f}): low {OH.trio(Zt[f & (v <= qs[0])])} | mid {OH.trio(Zt[f & (v > qs[0]) & (v <= qs[1])])} | high {OH.trio(Zt[f & (v > qs[1])])}')
            dw = Zt.trade_date.dt.dayofweek.to_numpy(); print('   by weekday: ' + ' '.join('%s %s' % (n, OH.trio(Zt[dw == k])) for k, n in enumerate(('Mon', 'Tue', 'Wed', 'Thu', 'Fri'))))
            y = Zt.trade_date.dt.year.to_numpy(); qd = Zt.trade_date.dt.quarter.to_numpy()
            print('   by year: ' + ' '.join('%d %s' % (k, OH.trio(Zt[y == k])) for k in sorted(set(y))))
            print('   2020 by quarter: ' + ' '.join('Q%d %s' % (k, OH.trio(Zt[(y == 2020) & (qd == k)])) for k in (1, 2, 3, 4)) + ' | 2020 long %s short %s' % (OH.trio(Zt[(y == 2020) & (Zt.s == 1)]), OH.trio(Zt[(y == 2020) & (Zt.s == -1)])))
        del B; gc.collect()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['ticks', 'tick_report', 'bars']); a = ap.parse_args()
    {'ticks': ticks_stage, 'tick_report': tick_report, 'bars': bars_stage}[a.stage]()


if __name__ == '__main__':
    main()
