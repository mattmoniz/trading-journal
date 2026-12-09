"""Register row 422 follow-up: STANDOUT BURSTS ON THE 500-VOLUME TAPE, FORWARD PAPER LOG (no orders). Family tape_burst_20261209 (prereg docs/TAPE_BURST_PREREG_20261209.md, row 422 addendum).
Every CASH standout burst of each new session from FORWARD_FROM, exactly as row 422 defines it (REUSED by import, not copied):
  tape_burst.day_bars / tape_burst.signals            500-volume bars from the per-date tick store, burst flags, direction, context
  tape_burst_standout.collect_events (segment cash)    speed >= 95th pct and |tilt| >= 90th pct of the 5 STRICTLY PRIOR sessions' cash bars, one event per 30 min, 10:00-15:30 ET
  breadth_xray.session_levels                          ADR20 (prior 20 cash sessions' range, shifted one session); the forward bars are read straight from the stitched 1-minute file
                                                       (nq_raw is capped at 2025-05-16), BF.START/END/_CLOSE are widened for the call and restored (BF.cash_rth caps at BF.END)
Per event: date, bar index, sec, ET time, side d (+1 up / -1 down), speed, share, heavy_share, ctx, scheduled, adr, entry = open of bar i+1, exit = close of the last bar at or
before 15:59 ET (collect_events' yclose), and a LEVEL TAG from 1-minute bars stamped <= floor(burst time) - 1 minute only (cv-118; a bar stamped t closes at t+59 s):
  overnight high/low (18:00-09:29 of this session), yesterday's cash high/low (09:30 to the close, prior session, today's contract), first-hour high/low (09:30-10:29, only when the
  last usable minute is >= 10:29), 5-day high/low (the 5 prior sessions' FULL high/low, every hour, today's contract).  band = 0.05 x ADR20.
  AT_LEVEL, up burst:   max(high of bars i-2..i) >= L - band  AND  close(i) <= L + band.   Down burst: min(low of bars i-2..i) <= L + band  AND  close(i) >= L - band.
Paper trades (one MNQ, 2 dollars a point, 4 dollars round trip): A = WITH the burst side, every cash standout.  B = AGAINST the burst side, AT_LEVEL events only.
Both: entry = open of bar i+1, exit = close at 15:59.
  parity  wiring check on 2025-01-02..2025-05-16 against scratch/tape_burst/standout_events.parquet (cash rows): COUNTS only, no outcome printed
  log     rebuild the log from FORWARD_FROM to the latest complete session with a tick file (COUNTS ONLY; dollars hidden until a read)
  read    refuses until a pre-registered read count is reached (TODO: the read itself, with a FORWARD ledger look first)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_forward.py parity|log|read"""
import contextlib
import datetime
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_open_lean_forward as OL  # noqa: E402   close_clock (XNYS calendar) + SEALED_END, the held-back guard date
import breadth_xray as X  # noqa: E402
import tape_burst as T  # noqa: E402
import tape_burst_standout as SO  # noqa: E402

REPO = BF.REPO; OUT = os.path.join(T.OUTD, 'forward'); LOG, READ = os.path.join(OUT, 'tape_burst_log.parquet'), os.path.join(OUT, 'tape_burst_read.json')
FAMILY, PREREG = T.FAMILY, T.PREREG
FORWARD_FROM = '2026-12-10'; SEALED_START = pd.Timestamp('2025-05-17'); SEALED_END = OL.SEALED_END      # held-back window 2025-05-17..2026-06-14 (SEALED_END from the open-lean runner)
PARITY = ('2025-01-02', '2025-05-16'); BAND_ADR = 0.05; USD_PT, COST = 2.0, 4.0; READS = (40, 80, 160); LOOKBACK_D = 75; N_PRIOR_CAND = 12
FH_END_CLOCK = 629        # first hour 09:30-10:29: complete when the last usable minute stamp is >= 10:29
LEVELS = ('ON', 'PD', 'FH', 'D5')


def guard(lo, hi):
    """Refuse any window (lookback included) that touches the held-back year."""
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi)
    assert not (lo <= SEALED_END and hi >= SEALED_START), f'refused: the window {lo.date()}..{hi.date()} touches the held-back year {SEALED_START.date()}..{SEALED_END.date()}'


def tick_days():
    return sorted(f[:-8] for f in os.listdir(T.TICKS) if f.endswith('.parquet') and datetime.date.fromisoformat(f[:-8]).weekday() < 5)


@contextlib.contextmanager
def _bf_window(lo, hi):
    """BF.cash_rth / BF.session_close_clock cap at BF.END (2025-05-16); widen for the call so the REAL X.session_levels runs on forward dates, then restore."""
    old = (BF.START, BF.END, BF._CLOSE)
    BF.START, BF.END, BF._CLOSE = pd.Timestamp(lo), pd.Timestamp(hi) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1), None
    try:
        yield
    finally:
        BF.START, BF.END, BF._CLOSE = old


def minute_frame(lo, hi):
    """Stitched 1-minute NQ bars for trade dates lo..hi (both bounds), the columns X.nq_raw returns: contract, open, high, low, close, trade_date, minute_et, clock."""
    guard(lo, hi)
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(lo)), ('trade_date', '<=', pd.Timestamp(hi))])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st['trade_date'])
    return st.sort_values('minute_et')


def session_frame(M, lo, hi):
    """The real X.session_levels (rth_hi/lo, onh/onl, pdh/pdl, adr20) on the forward minute frame."""
    with _bf_window(lo, hi):
        return X.session_levels(M)


def _bars(d):
    return T.day_bars(d)


def build_panel(first, last, workers=1):
    """Bars + signals for the 5 STRICTLY PRIOR sessions (kept from N_PRIOR_CAND candidates, holidays and thin days drop out like in research) and every complete session first..last."""
    guard(pd.Timestamp(first) - pd.Timedelta(days=LOOKBACK_D + 30), last)
    days = tick_days(); tgt = [d for d in days if first <= d <= last]; pri = [d for d in days if d < first][-N_PRIOR_CAND:]; todo = pri + tgt
    if workers > 1:
        with Pool(workers) as p:
            parts = list(p.imap(_bars, todo, chunksize=4))
    else:
        parts = [_bars(d) for d in todo]
    B = pd.concat([x for x in parts if x is not None], ignore_index=True)
    lo = (pd.Timestamp(todo[0]) - pd.Timedelta(days=LOOKBACK_D)).date().isoformat(); M = minute_frame(lo, last); D = session_frame(M, lo, last)
    S = T.signals(B, D.adr20)
    done = S.groupby('date').sec.max(); complete = set(done[done >= SO.CASH_SEG_HI_S].index)          # the 16:00 close has printed: a partial day would give a wrong 15:59 exit
    sess = sorted(S.date.unique()); tg = [d for d in sess if d in set(tgt) and d in complete]; prs = [d for d in sess if d < first][-SO.REF_SESS:]
    assert len(prs) == SO.REF_SESS, f'only {len(prs)} prior sessions available before {first}'
    S = S[S.date.isin(set(prs) | set(tg))].reset_index(drop=True)
    return S, M, D, dict(sessions=len(tg), incomplete_skipped=[d for d in tgt if d not in complete], prior=prs)


def level_tags(E, S, M, cc, sessions):
    """Add entry, exit, the level tag and both trades to the cash events E. Level inputs are 1-minute bars stamped <= floor(burst time) - 1 minute (cv-118)."""
    g_by = {d: g.reset_index(drop=True) for d, g in S.groupby('date')}; rows = []
    td_all = np.sort(sessions.to_numpy())   # real cash sessions only (D.index from X.session_levels: holidays carry Globex bars at cash hours)
    byd = {d: g for d, g in M.groupby('trade_date')}
    for r in E.itertuples(index=False):
        d = pd.Timestamp(r.date); g = g_by[r.date]; i = int(r.bar_idx); sec, o, h, l, c = (g[k].to_numpy(float) for k in ('sec', 'o', 'h', 'l', 'c'))
        jc = int(np.searchsorted(sec, SO.CASH_CLOSE_S, side='right')) - 1; entry, exit_ = float(o[i + 1]), float(c[jc])
        dur = g.dur.to_numpy(float); n = len(g); ref = float(np.median(dur[max(0, i - 102):i - 2])); fast = dur <= 0.5 * ref           # fast bar: dur <= half the median of bars i-102..i-3 (the reference is fixed at the flagged bar)
        ra = rb = i
        if fast[i]:
            while ra - 1 >= 0 and fast[ra - 1]:
                ra -= 1
            while rb + 1 < n and fast[rb + 1]:
                rb += 1
        run_bars = int(rb - ra + 1) if fast[i] else 0; entry_run_end = float(o[rb + 1]) if rb + 1 < n else np.nan
        t = d - pd.Timedelta(hours=6) + pd.Timedelta(seconds=float(sec[i])); cut = t.floor('min') - pd.Timedelta(minutes=1); cclk = cut.hour * 60 + cut.minute      # 18:00 ET of the previous calendar day + sec
        Dm = byd.get(d); lv = {k: (np.nan, np.nan) for k in LEVELS}
        if Dm is not None:
            rc = Dm[(Dm.clock >= BF.RTH0) & (Dm.clock < BF.RTH1)].contract.iloc[0] if ((Dm.clock >= BF.RTH0) & (Dm.clock < BF.RTH1)).any() else None
            if rc is not None:
                Dm = Dm[(Dm.contract == rc) & (Dm.minute_et <= cut)]; on = Dm[(Dm.clock < BF.RTH0) | (Dm.clock >= 1080)]
                if len(on):
                    lv['ON'] = (float(on.high.max()), float(on.low.min()))
                if cclk >= FH_END_CLOCK:
                    fh = Dm[(Dm.clock >= BF.RTH0) & (Dm.clock <= FH_END_CLOCK)]
                    if len(fh):
                        lv['FH'] = (float(fh.high.max()), float(fh.low.min()))
                k = int(np.searchsorted(td_all, d.to_datetime64()))                   # position of this session; the prior sessions are strictly earlier
                if k >= 1:
                    p = pd.Timestamp(td_all[k - 1]); Pm = byd[p]; Pm = Pm[(Pm.contract == rc) & (Pm.clock >= BF.RTH0) & (Pm.clock < BF.RTH1) & (Pm.clock < cc.get(p, BF.RTH1))]
                    if len(Pm):
                        lv['PD'] = (float(Pm.high.max()), float(Pm.low.min()))
                if k >= SO.REF_SESS:
                    P5 = pd.concat([byd[pd.Timestamp(q)] for q in td_all[k - SO.REF_SESS:k]]); P5 = P5[P5.contract == rc]
                    if len(P5):
                        lv['D5'] = (float(P5.high.max()), float(P5.low.min()))
        band = BAND_ADR * r.adr; hi3, lo3, c0 = float(h[i - 2:i + 1].max()), float(l[i - 2:i + 1].min()), float(c[i]); hits = []
        for name in LEVELS:
            for side, L in zip(('H', 'L'), lv[name]):
                if not np.isfinite(L):
                    continue
                ok = (hi3 >= L - band and c0 <= L + band) if r.d > 0 else (lo3 <= L + band and c0 >= L - band)
                if ok:
                    hits.append((name + side, c0 - L))
        near = min(hits, key=lambda x: abs(x[1])) if hits else (None, np.nan); pts = float(r.d * (exit_ - entry))
        x = r._asdict(); x.update(et_time=t.strftime('%H:%M:%S'), side=int(r.d), entry=entry, exit=exit_, run_a=ra, run_b=rb, run_bars=run_bars, run_secs=float(sec[rb] + dur[rb] - sec[ra]), run_after=int(rb - i), entry_run_end=entry_run_end, median_dur_ref=ref, cutoff_stamp=cut.strftime('%Y-%m-%d %H:%M'), at_level=bool(hits), levels_hit=','.join(n for n, _ in hits), nearest_level=near[0],
                                  nearest_dist_pts=float(near[1]), nearest_dist_adr=float(abs(near[1]) / r.adr) if hits else np.nan, **{f'{n}_{s}': lv[n][j] for n in LEVELS for j, s in enumerate(('hi', 'lo'))},
                                  A_pts=pts, A_usd=pts * USD_PT - COST, A_r_adr=(pts - COST / USD_PT) / r.adr, B_pts=-pts if hits else np.nan, B_usd=(-pts * USD_PT - COST) if hits else np.nan, B_r_adr=(-pts - COST / USD_PT) / r.adr if hits else np.nan)
        rows.append(x)
    return pd.DataFrame(rows)


def detect(first, last, workers=1):
    """The forward code path: panel -> collect_events (cash) -> level tags. Outcomes only for the research window or from FORWARD_FROM (the forward log never reads earlier dates' outcomes)."""
    assert last <= PARITY[1] or first >= FORWARD_FROM, 'refused: outcomes are only read for the research window or from FORWARD_FROM'
    S, M, D, meta = build_panel(first, last, workers); E, _, _, _ = SO.collect_events(S, compute_outcomes=True, compute_paths=False)
    E = E[E.date >= first].reset_index(drop=True); cc = OL.close_clock(M.trade_date.min(), last) if len(E) else pd.Series(dtype=float)
    X_ = level_tags(E, S, M, cc, D.index) if len(E) else E
    if len(X_):
        assert np.abs(X_.A_pts / X_.adr - X_.yclose).max() < 1e-9, 'entry/exit do not reproduce collect_events yclose'
    return X_, D, meta


def parity():
    """COUNTS ONLY. The forward path on the research window vs standout_events.parquet (cash rows), ADR20 vs the research adr20, and the level inputs vs X.session_levels' own onh/onl/pdh/pdl."""
    first, last = PARITY; X_, D, meta = detect(first, last, workers=3); R = pd.read_parquet(SO.EVT_PATH); R = R[(R.segment == 'cash') & (R.date >= first) & (R.date <= last)].reset_index(drop=True)
    kf, kr = set(zip(X_.date, X_.bar_idx)), set(zip(R.date, R.bar_idx)); both = sorted(kf & kr)
    m = X_.merge(R, on=['date', 'bar_idx'], suffixes=('', '_r')); sec_bad = int((np.abs(m.sec - m.sec_r) > 1.0).sum()); attr_bad = int(((m.d != m.d_r) | (m.ctx != m.ctx_r) | (m.scheduled != m.scheduled_r) | (np.abs(m.adr - m.adr_r) > 1e-9)).sum())
    y_bad = int((np.abs(m.A_pts / m.adr - m.yclose_r) > 1e-9).sum())                      # entry/exit rebuilt from the bars vs the research yclose: a count of mismatches, nothing printed
    # sec-matched view (date + sec within 1 s) for events whose bar index differs
    byd = R.groupby('date').sec.apply(lambda s: s.to_numpy()); only_f = [(d, b, s) for d, b, s in zip(X_.date, X_.bar_idx, X_.sec) if (d, b) not in kr]
    sec_rescued = sum(1 for d, b, s in only_f if d in byd.index and (np.abs(byd[d] - s) <= 1.0).any())
    adr_r = T.adr20(); dts = pd.to_datetime(sorted(X_.date.unique() if len(X_) else [])); tdays = D.index[(D.index >= first) & (D.index <= last)]
    ad = float(np.nanmax(np.abs(D.adr20.reindex(tdays).to_numpy() - adr_r.reindex(tdays).to_numpy()))); adr_nan_diff = int((D.adr20.reindex(tdays).isna() != adr_r.reindex(tdays).isna()).sum())
    Dd = D.reindex(tdays); on_bad = pd_bad = on_n = pd_n = 0
    for d in sorted(X_.date.unique()):
        r0 = X_[X_.date == d].iloc[0]; ts = pd.Timestamp(d)
        if ts in Dd.index and np.isfinite(r0.ON_hi) and np.isfinite(Dd.at[ts, 'onh']):                                              # ON levels in the log use bars <= the burst cut-off; all of 18:00-09:29 precedes any cash burst, so they must equal X.session_levels
            on_n += 1; on_bad += int(abs(r0.ON_hi - Dd.at[ts, 'onh']) > 1e-9 or abs(r0.ON_lo - Dd.at[ts, 'onl']) > 1e-9)
        if ts in Dd.index and np.isfinite(r0.PD_hi) and np.isfinite(Dd.at[ts, 'pdh']):
            pd_n += 1; pd_bad += int(abs(r0.PD_hi - Dd.at[ts, 'pdh']) > 1e-9 or abs(r0.PD_lo - Dd.at[ts, 'pdl']) > 1e-9)
    res = dict(window=list(PARITY), sessions_forward_path=meta['sessions'], events_forward=len(X_), events_research_cash=len(R), matched_date_baridx=len(both), only_forward=len(kf - kr), only_research=len(kr - kf),
               only_forward_but_sec_within_1s=sec_rescued, sec_diff_gt_1s=sec_bad, attribute_mismatch=attr_bad, entry_exit_vs_research_yclose_mismatch=y_bad, adr20_max_abs_diff=ad, adr20_nan_pattern_diff_days=adr_nan_diff,
               on_levels_checked=on_n, on_levels_mismatch=on_bad, pd_levels_checked=pd_n, pd_levels_mismatch=pd_bad, median_run_bars=float(X_.run_bars.median()), median_run_secs=float(X_.run_secs.median()), events_with_run_ge1=int((X_.run_bars > 0).sum()), at_level_events=int(X_.at_level.sum()), trades_A=len(X_), trades_B=int(X_.at_level.sum()))
    res['PASS'] = bool(res['events_forward'] == res['events_research_cash'] == res['matched_date_baridx'] and sec_bad == 0 and attr_bad == 0 and y_bad == 0 and ad < 1e-6 and adr_nan_diff == 0 and on_bad == 0)
    print(json.dumps(res))


def _done():
    return max([r['n'] for r in json.load(open(READ))] if os.path.exists(READ) else [0])


def log():
    """Rebuild the forward log from FORWARD_FROM to the latest session with a tick file. COUNTS ONLY: no points, dollars or prices are printed."""
    os.makedirs(OUT, exist_ok=True); days = [d for d in tick_days() if d >= FORWARD_FROM]; nxt = next((r for r in READS if r > _done()), None)
    if not days:
        pd.DataFrame().to_parquet(LOG, index=False)
        print(json.dumps(dict(since=FORWARD_FROM, last_session=None, sessions=0, events=0, A_trades=0, B_trades=0, next_read_at=nxt, ready_for_read=False, note='no forward tick days yet; counts only'))); return
    X_, D, meta = detect(FORWARD_FROM, days[-1]); X_.to_parquet(LOG, index=False); nb = int(X_.at_level.sum()) if len(X_) else 0
    print(json.dumps(dict(since=FORWARD_FROM, last_session=days[-1], sessions=meta['sessions'], incomplete_sessions_skipped=meta['incomplete_skipped'], events=len(X_), A_trades=len(X_), B_trades=nb, at_level_events=nb,
                          next_read_at=nxt, ready_for_read=bool(nxt is not None and len(X_) >= nxt), note='counts only; dollars hidden until a read')))


def read():
    Z = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(); n = len(Z); due = [r for r in READS if r > _done() and n >= r]
    if not due:
        sys.exit(f'refused: {n} trade-A events logged, next read at {next((r for r in READS if r > _done()), None)}')
    # TODO (do not implement before a read is due): log a FORWARD look first (scripts/msm/log_look.mjs via T.log_look pattern, family FAMILY), then print the
    # per-arm mean ADR move, t, halves and top-5-removed total for A (all events) and B (AT_LEVEL events). Nothing outcome-related is printed by parity or log.
    sys.exit('read: not implemented yet (TODO); a read count has been reached, ask for the read to be written first')


if __name__ == '__main__':
    {'parity': parity, 'log': log, 'read': read}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: print('commands: parity | log | read'))()
