"""Register row 409: the closing-auction minute, FORWARD PAPER WATCH LOG (no orders). Prereg docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md (Forward log section).
The frozen rule (confirmed on 2021-01..2025-05, not yet on the held-back months, not live): NQ's own return in the 15:50 ET bar / ADR20, as a robust z
against the same minute of the prior 20 full sessions. z >= +1 -> LONG, z <= -1 -> SHORT, else no trade. Entry = open of the 15:51 bar, exit = close of
the 15:59 bar. One MNQ, 4 dollars a round trip (2 commission + 2 ticks each way).
  parity  wiring check on the research window against the row 409 runner's own panel (reading, side and points; prints counts of mismatches only)
  log     after a close: rebuild the log from FORWARD_FROM (prints COUNTS ONLY; dollars hidden until a read)
  read    a pre-registered read (40 = tracking, 80 / 160 = verdict); logs a FORWARD look first
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/close_auction_forward.py parity|log|read"""
import datetime
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_open_lean_forward as OL  # noqa: E402   close_clock (XNYS calendar) + the held-back guard date

REPO = BF.REPO; OUT = os.path.join(BF.BD, 'forward'); LOG, READ = os.path.join(OUT, 'close_auction_log.parquet'), os.path.join(OUT, 'close_auction_read.json')
FAMILY, PREREG = 'breadth_close_auction_20261209', 'docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md'
FORWARD_FROM = '2026-12-09'; EVENT, ENTRY, EXIT_BAR = 950, 951, 959; USD_PT, COST = 2.0, 4.0; READS = (40, 80, 160)


def build(first, last, research=False, held=False):
    """held=True: ONLY breadth_close_auction_held.py spend may pass it (the one look at the held-back months, user go 2026-12-09)."""
    lo = pd.Timestamp(first) - pd.Timedelta(days=75); last = pd.Timestamp(last); assert research or held or lo > OL.SEALED_END, 'refused: the window touches the held-back year'
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', lo), ('trade_date', '<=', last)])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st.trade_date)
    cc = OL.close_clock(lo, last); st['cc'] = st.trade_date.map(cc); st = st[(st.clock >= BF.RTH0) & (st.clock < BF.RTH1) & (st.clock < st.cc)].sort_values('minute_et')
    st = st[st.contract == st.groupby('trade_date')['contract'].transform('first')]; g = st.groupby('trade_date')
    adr = (g['high'].max() - g['low'].min()).rolling(20, min_periods=10).mean().shift(1)        # all cash sessions, as X.session_levels
    full = st[st.cc == 960]; O, C = full.pivot(index='trade_date', columns='clock', values='open'), full.pivot(index='trade_date', columns='clock', values='close')
    Z = pd.DataFrame({'trade_date': O.index, 'clock': EVENT, 'own': ((C[EVENT] - O[EVENT]) / adr.reindex(O.index)).to_numpy()}); Z['z'] = BF.same_clock_z(Z, 'own')   # the real function
    Z['adr20'] = adr.reindex(O.index).to_numpy(); Z['entry'] = O[ENTRY].to_numpy(); Z['exit'] = C[EXIT_BAR].to_numpy()
    Z['pre'] = ((O[EVENT] - O[EVENT - 5]) / adr.reindex(O.index)).to_numpy(); Z['day'] = ((O[EVENT - 5] - O[BF.RTH0]) / adr.reindex(O.index)).to_numpy()   # the runner's two controls (row 409 held-back look)
    Z['side'] = np.where(Z.z >= 1, 1, np.where(Z.z <= -1, -1, 0)); Z.loc[Z.z.isna(), 'side'] = 0
    Z['pts'] = Z.side * (Z.exit - Z.entry); Z['usd'] = Z.pts * USD_PT - COST; Z['r_adr'] = (Z.pts - COST / USD_PT) / Z.adr20
    Z['status'] = np.select([Z.z.isna(), Z.entry.isna() | Z.exit.isna(), Z.side == 0], ['NO_READING', 'NO_BARS', 'FLAT'], 'TRADE')
    return Z[Z.trade_date >= pd.Timestamp(first)].drop(columns='clock').reset_index(drop=True)


def parity():
    import breadth_close_auction as CA
    Z = build('2025-03-10', '2025-05-16', research=True).set_index('trade_date'); D = CA.scale_own(CA.panel(*CA.CONF), CA.CONF[0]); D = D[D.index >= '2025-03-10']
    both = Z.index.intersection(D.index); zr = D.loc[both, 'ownz_950_NQ'].to_numpy(); zf = Z.loc[both, 'z'].to_numpy(); ok = np.isfinite(zr) & np.isfinite(zf)
    sr = np.where(zr >= 1, 1, np.where(zr <= -1, -1, 0)); pr = D.loc[both, 'pts_950_NQ'].to_numpy(); pf = (Z.loc[both, 'exit'] - Z.loc[both, 'entry']).to_numpy()
    res = dict(sessions_forward=len(Z), sessions_runner=len(D), common=len(both), reading_max_abs_diff=float(np.nanmax(np.abs(zr - zf))), side_mismatch=int((sr[ok] != Z.loc[both, 'side'].to_numpy()[ok]).sum()),
               points_mismatch=int((np.abs(pr - pf) > 1e-9).sum()), trades=int((Z.side != 0).sum()))
    res['PASS'] = bool(res['common'] == len(Z) == len(D) and res['reading_max_abs_diff'] < 1e-6 and res['side_mismatch'] == 0 and res['points_mismatch'] == 0); print(json.dumps(res))


def _done():
    return max([r['n'] for r in json.load(open(READ))] if os.path.exists(READ) else [0])


def log():
    os.makedirs(OUT, exist_ok=True); Z = build(FORWARD_FROM, datetime.date.today()); Z = Z[Z.status != 'NO_BARS'].reset_index(drop=True); Z.to_parquet(LOG, index=False); T = Z[Z.status == 'TRADE']
    nxt = next((r for r in READS if r > _done()), None)
    print(json.dumps(dict(since=FORWARD_FROM, last_session=str(Z.trade_date.max().date()) if len(Z) else None, sessions=len(Z), trades=len(T), long=int((T.side == 1).sum()), short=int((T.side == -1).sum()),
                          no_reading=int((Z.status == 'NO_READING').sum()), next_read_at=nxt, ready_for_read=bool(nxt is not None and len(T) >= nxt), note='counts only; dollars hidden until a read')))


def read():
    from scipy.stats import norm
    Z = pd.read_parquet(LOG); T = Z[Z.status == 'TRADE'].reset_index(drop=True); due = [r for r in READS if r > _done() and len(T) >= r]
    if not due:
        sys.exit(f'refused: {len(T)} trades logged, next read at {next((r for r in READS if r > _done()), None)}')
    n = due[0]; T = T.iloc[:n]; kind = 'tracking' if n == READS[0] else 'verdict'
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, first {n} trades', kind='FORWARD', tests=1, label=f'Row 409 forward read at {n} trades ({kind}): the closing-auction minute',
              script='scripts/edge_plan/close_auction_forward.py', prereg=PREREG, commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip())
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    m, sd = float(T.r_adr.mean()), float(T.r_adr.std(ddof=1)); t = m / (sd / np.sqrt(n)); h = n // 2
    res = dict(n=n, kind=kind, look=json.loads(r.stdout.strip().splitlines()[-1])['id'], first=str(T.trade_date.min().date()), last=str(T.trade_date.max().date()), mean_adr=m, t=float(t),
               p_one_sided=float(norm.sf(t)), usd_per_trade=float(T.usd.mean()), usd_median=float(T.usd.median()), total_usd=float(T.usd.sum()), winners=float((T.usd > 0).mean()),
               halves_adr=[float(T.r_adr.iloc[:h].mean()), float(T.r_adr.iloc[h:].mean())], total_without_top5=float(T.usd.sum() - T.usd.sort_values(ascending=False).head(5).sum()))
    res['branch'] = 'TRACKING' if kind == 'tracking' else ('CONFIRM' if m > 0 and res['p_one_sided'] <= 0.10 and min(res['halves_adr']) > 0 else ('CONTINUE' if m > 0 else 'FAIL'))
    allr = (json.load(open(READ)) if os.path.exists(READ) else []) + [res]; json.dump(allr, open(READ, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'parity': parity, 'log': log, 'read': read}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: print('commands: parity | log | read'))()
