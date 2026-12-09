"""Register row 408: the OPEN-WINDOW BREADTH LEAN, a FORWARD PAPER WATCH LOG (no orders). Prereg docs/BREADTH_OPEN_LEAN_FORWARD_PREREG_20261209.md.
The rule is frozen cell #1 of row 407 (docs/BREADTH_DEEP_SCAN_PREREG_20261209.md; a LEAN, never called an edge): at 09:50 ET read Nasdaq TICK's
cumulative minute average since 09:30 as a same-clock robust z against the prior 20 sessions, divided by the frozen discovery scale.
x <= -1 -> LONG, x >= +1 -> SHORT, else no trade. Entry = open of the 09:50 bar, exit = close of the 10:19 bar. One MNQ, 4 dollars a round trip.
  parity  outcome-blind wiring check on the research window: this file's reading and ADR20 against the frozen feature file / the row 407 code
  log     after a close: rebuild the log from FORWARD_FROM (prints COUNTS ONLY; dollars stay hidden until a read)
  read    a pre-registered read (30 = tracking, 60 / 120 = verdict); logs a FORWARD look first
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_open_lean_forward.py parity|log|read"""
import datetime
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_minutes as BM  # noqa: E402

REPO = BF.REPO; OUT = os.path.join(BF.BD, 'forward'); LOG, READ = os.path.join(OUT, 'open_lean_log.parquet'), os.path.join(OUT, 'open_lean_read.json')
FAMILY, PREREG = 'breadth_open_lean_forward_20261209', 'docs/BREADTH_OPEN_LEAN_FORWARD_PREREG_20261209.md'
SYM = 'TICK-NQ'; FORWARD_FROM = '2026-12-09'; SEALED_END = pd.Timestamp('2026-06-14')
SCALE = 1.2727532037118272         # frozen: candidates.json scales['t_cum_zc'] of row 407 cell #1 (discovery half 2016-10..2020-12)
DECIDE, EXIT_BAR = 590, 619        # 09:50 bar open in, 10:19 bar close out (the frozen 30-minute horizon)
USD_PT, COST = 2.0, 4.0            # MNQ (server/config/instruments.js); 2 dollars commission + 2 ticks each way
READS = (30, 60, 120)


def _us(ts):
    return int((pd.Timestamp(ts, tz='America/New_York').tz_convert('UTC') - BM.EPOCH) / pd.Timedelta(microseconds=1))


def _idx(mm, us):
    """First record with t >= us (bisect by single-record reads; never the whole column in memory, hr-028)."""
    lo, hi = 0, len(mm)
    while lo < hi:
        mid = (lo + hi) // 2
        if int(mm[mid]['t']) < us:
            lo = mid + 1
        else:
            hi = mid
    return lo


def close_clock(first, last):
    """XNYS cash sessions in [first, last] -> ET close minute (960, or 780 on a half day). Same calendar as BF.session_close_clock."""
    import exchange_calendars as xc
    cal = xc.get_calendar('XNYS'); assert pd.Timestamp(last) <= cal.last_session.tz_localize(None), 'calendar does not reach this date'
    s = cal.schedule.loc[str(pd.Timestamp(first).date()):str(pd.Timestamp(last).date())]; cl = s['close'].dt.tz_convert('America/New_York')
    return pd.Series((cl.dt.hour * 60 + cl.dt.minute).to_numpy(), index=pd.to_datetime(s.index.date))


def tick_open(first, last, stop_us=None):
    """TICK-NQ minute averages 09:30..09:49 per cash session -> minute_et, avail_et, trade_date, clock, t_cum, t_cum_zc.
    Same arithmetic as breadth_minutes.build (mean of the 1-second closes per minute) + BF.day_tick (cumsum) + the REAL BF.same_clock_z."""
    p, n, mm = BM._open(SYM); a = _idx(mm, _us(first)); b = _idx(mm, _us(pd.Timestamp(last) + pd.Timedelta(days=1)))
    if stop_us is not None:
        b = min(b, _idx(mm, stop_us + 1))
    d = BM._frame(mm, a, b, SYM); ok = close_clock(first, last).index
    d = d[(d.clk >= BF.RTH0) & (d.clk < DECIDE) & d.td.isin(ok)]
    G = d.groupby(['td', 'clk']).c.mean().rename('mean').reset_index().rename(columns={'td': 'trade_date', 'clk': 'clock'}).sort_values(['trade_date', 'clock'])
    G['t_cum'] = G.groupby('trade_date')['mean'].cumsum(); G['t_cum_zc'] = BF.same_clock_z(G, 't_cum')
    G['minute_et'] = G.trade_date + pd.to_timedelta(G.clock, unit='m'); G['avail_et'] = G.minute_et + pd.Timedelta(minutes=1)
    return G.reset_index(drop=True)


def nq_side(first, last):
    """Per cash session: ADR20 (prior 20 sessions' RTH range, min 10, shifted one session: X.session_levels' definition), the 09:50 bar open and
    the 10:19 bar close on the contract of the RTH open."""
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                         filters=[('trade_date', '>=', pd.Timestamp(first)), ('trade_date', '<=', pd.Timestamp(last))])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st.trade_date)
    cc = close_clock(first, last); st = st[(st.clock >= BF.RTH0) & (st.clock < BF.RTH1) & (st.clock < st.trade_date.map(cc))].sort_values('minute_et')
    st = st[st.contract == st.groupby('trade_date')['contract'].transform('first')]; g = st.groupby('trade_date')
    N = pd.DataFrame({'rng': g['high'].max() - g['low'].min()}); N['adr20'] = N.rng.rolling(20, min_periods=10).mean().shift(1)
    N['entry'] = st[st.clock == DECIDE].set_index('trade_date').open; N['exit'] = st[st.clock == EXIT_BAR].set_index('trade_date').close
    return N


def build(first, last, stop_us=None):
    lo = pd.Timestamp(first) - pd.Timedelta(days=75); last = pd.Timestamp(last); assert stop_us is not None or lo > SEALED_END, 'refused: the window touches the held-back year'
    G = tick_open(lo, last, stop_us); N = nq_side(lo, last); days = close_clock(first, last).index
    j = BF.asof_join(pd.Series(days + pd.Timedelta(minutes=DECIDE)), G)      # the real as-of join: row of minute m known at m+1, 3-minute staleness cap
    Z = pd.DataFrame({'trade_date': days, 'read_clock': j.clock.to_numpy(), 'x': j.t_cum_zc.to_numpy() / SCALE})
    Z['side'] = np.where(Z.x <= -1, 1, np.where(Z.x >= 1, -1, 0)); Z.loc[Z.x.isna(), 'side'] = 0
    for c in ('adr20', 'entry', 'exit'):
        Z[c] = Z.trade_date.map(N[c]).to_numpy()
    Z['pts'] = Z.side * (Z.exit - Z.entry); Z['usd'] = Z.pts * USD_PT - COST; Z['r_adr'] = (Z.pts - COST / USD_PT) / Z.adr20
    Z['status'] = np.select([Z.x.isna(), Z.entry.isna() | Z.exit.isna(), Z.side == 0], ['NO_READING', 'NO_BARS', 'FLAT'], 'TRADE')
    return Z


def parity():
    """Outcome-blind: the reading and ADR20 from THIS file against the frozen feature file and the row 407 code on 2025-03-10..2025-05-16."""
    import breadth_xray as X
    Z = build('2025-03-10', '2025-05-16', stop_us=BM.end_us())
    F = pd.read_parquet(BF.OUT, columns=['minute_et', 'avail_et', 'trade_date', 'clock', 't_cum_zc']); F = F[F.trade_date >= '2025-03-10']
    ref = BF.asof_join(pd.Series(Z.trade_date + pd.Timedelta(minutes=DECIDE)), F).t_cum_zc.to_numpy() / SCALE
    dx = np.abs(Z.x.to_numpy() - ref); both = np.isfinite(Z.x.to_numpy()) & np.isfinite(ref)
    L = X.session_levels(X.nq_raw()).adr20.reindex(Z.trade_date).to_numpy(); da = np.abs(Z.adr20.to_numpy() - L)
    res = dict(sessions=len(Z), reading_both=int(both.sum()), reading_only_one=int((np.isfinite(Z.x.to_numpy()) != np.isfinite(ref)).sum()), reading_max_abs_diff=float(np.nanmax(dx)),
               side_mismatch=int((np.where(ref <= -1, 1, np.where(ref >= 1, -1, 0))[both] != Z.side.to_numpy()[both]).sum()), adr20_max_abs_diff=float(np.nanmax(da)),
               sides=Z.side.value_counts().to_dict())
    res['PASS'] = bool(res['reading_only_one'] == 0 and res['reading_max_abs_diff'] < 1e-6 and res['side_mismatch'] == 0 and res['adr20_max_abs_diff'] < 1e-6)
    print(json.dumps(res, default=int))


def log():
    os.makedirs(OUT, exist_ok=True); Z = build(FORWARD_FROM, datetime.date.today()); Z = Z[Z.status != 'NO_BARS'].reset_index(drop=True)   # a day without its NQ bars yet is not logged
    Z.to_parquet(LOG, index=False); T = Z[Z.status == 'TRADE']
    nxt = next((r for r in READS if len(T) < r), None); last = Z.trade_date.max().date() if len(Z) else None
    print(json.dumps(dict(since=FORWARD_FROM, last_session=str(last), sessions=len(Z), trades=len(T), long=int((T.side == 1).sum()), short=int((T.side == -1).sum()),
                          no_reading=int((Z.status == 'NO_READING').sum()), next_read_at=nxt, ready_for_read=bool(nxt is None or len(T) >= min(r for r in READS if r > _done())),
                          note='counts only; dollars hidden until a read')))


def _done():
    return max([r['n'] for r in json.load(open(READ))] if os.path.exists(READ) else [0])


def read():
    Z = pd.read_parquet(LOG); T = Z[Z.status == 'TRADE'].reset_index(drop=True); due = [r for r in READS if r > _done() and len(T) >= r]
    if not due:
        sys.exit(f'refused: {len(T)} trades logged, next read at {next((r for r in READS if r > _done()), None)}')
    n = due[0]; T = T.iloc[:n]; kind = 'tracking' if n == READS[0] else 'verdict'
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars + TICK-NQ, first {n} trades', kind='FORWARD', tests=1, label=f'Row 408 forward read at {n} trades ({kind}): open-window breadth lean',
              script='scripts/edge_plan/breadth_open_lean_forward.py', prereg=PREREG, commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip())
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    from scipy.stats import norm
    m, sd = float(T.r_adr.mean()), float(T.r_adr.std(ddof=1)); t = m / (sd / np.sqrt(n)); h = n // 2
    res = dict(n=n, kind=kind, look=json.loads(r.stdout.strip().splitlines()[-1])['id'], first=str(T.trade_date.min().date()), last=str(T.trade_date.max().date()),
               mean_adr=m, t=float(t), p_one_sided=float(norm.sf(t)), usd_per_trade=float(T.usd.mean()), usd_median=float(T.usd.median()), total_usd=float(T.usd.sum()),
               winners=float((T.usd > 0).mean()), halves_adr=[float(T.r_adr.iloc[:h].mean()), float(T.r_adr.iloc[h:].mean())],
               total_without_top5=float(T.usd.sum() - T.usd.sort_values(ascending=False).head(5).sum()))
    res['branch'] = 'TRACKING' if kind == 'tracking' else ('CONFIRM' if m > 0 and res['p_one_sided'] <= 0.10 and min(res['halves_adr']) > 0 else ('CONTINUE' if m > 0 else 'FAIL'))
    allr = (json.load(open(READ)) if os.path.exists(READ) else []) + [res]; json.dump(allr, open(READ, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'parity': parity, 'log': log, 'read': read}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: print('commands: parity | log | read'))()
