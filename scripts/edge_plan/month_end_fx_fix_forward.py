#!/usr/bin/env python3
"""FORWARD paper log of row 498's P2 rule: the euro future (6E) AGAINST the sign of the ES month so far, 16:00 -> 18:00 London on the last weekday of the month
(docs/MONTH_END_FX_FIX_PREREG_20261213.md section 2: "P2: AGAINST the signal, 16:00 to 18:00 London, same day (the give-back)"; signal = "the sign of the ES month-to-date return through the PRIOR session's close").
Row 498's result: P2 a thin LEAN (+8.6 ticks, t 2.36), and the audit says it is "short the euro for two hours after the month-end fix" (71 of 100 months were up months). The user's rule 2026-12-13:
"If you find positive setups, save them regardless." No order, no setup row, nothing live reads it. The SAME functions as row 498 (month_end_fx_fix.mtd_signal / last_weekdays / table; hr-022);
store and freeze logic are row 501's (noise_band_forward.append_frozen). The log's `pts` column is TICKS here (6E, one tick = 0.00005; 6.25 USD on the full-size contract).
Stages:
  log       nightly, after scripts/lab/refresh_prices.sh and the by-hand 6E ingest: each month's last weekday from 2026-12-14 whose full session is in the stitched file and whose ES panel reaches the
            prior session -> sessions.json (frozen at first insert; a month with no side or no usable session is a frozen no-trade month), its trade -> log.parquet, BLIND counts ->
            public/forward_shadow_counts.json key monthEndEuroPaper.
  dry       wiring check, nothing stored: month-end days of Oct-Nov 2026 with their side (no outcome computed), and parity of the same pipeline with row 498's stored months on the explore tail.
  read      the ONE read (frozen bar below): a FORWARD look is logged first; a second read is refused.        counts | selftest
Bars: 2026-10-01 on only (ADR20 needs 15 usable sessions before the day); the outcome (15:00-18:00 moves) is computed only on bars of trade dates >= 2026-12-14.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/month_end_fx_fix_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import month_end_fx_fix as MF  # noqa: E402   row 498's frozen rule
import noise_band_forward as NF  # noqa: E402   row 501's store logic
import screen_lib as L  # noqa: E402
import flow_calendar as FC  # noqa: E402
import panel as P  # noqa: E402

FORWARD_FROM, HIST_FROM, EXPLORE_HI = '2026-12-14', '2026-10-01', MF.HI
# Read rule frozen 2026-12-13 19:11 ET (register row 507; the prereg gave none, so the lead accepted these numbers).
READ_N, READ_BY, NEG_USD = 24, '2028-12-31', -40.0     # frozen: the one read at 24 monthly paper trades (about 2 years) or 2028-12-31; NEGATIVE if the mean is under -40 USD a trade after cost (about one standard error)
FAMILY = CLAIM = 'month_end_fx_fix_forward_20261213'; PREREG = 'docs/MONTH_END_FX_FIX_PREREG_20261213.md'; ROW = 507
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'month_end_fx_fix_forward'); LOG, SESS, READ_PATH = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json'), os.path.join(OUT, 'read.json')
CODE = ('scripts/edge_plan/month_end_fx_fix_forward.py', 'scripts/edge_plan/month_end_fx_fix.py', 'scripts/edge_plan/noise_band_forward.py')
KEY = 'monthEndEuroPaper'
COUNT_KEYS = {'prereg', 'row', 'since', 'months', 'n', 'long', 'short', 'no_trade_months', 'waiting_months', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_month', 'bars_through', 'es_panel_through',
              'rule_sha', 'updated'}   # counts only
C16, C18, SESSION_END_ET = MF.C16, MF.C18, 16 * 60 + 59      # London clocks of the entry and exit; the ET start minute of a session's last bar


def today_et():
    return pd.Timestamp.now(tz='America/New_York').normalize().tz_localize(None)


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def load_bars(a, b, hi=None):
    """Stitched 6E minutes of trade dates a..b as row 498's lib frame (screen_lib.frame, thin-front sessions dropped as screen_lib.load does). Refuses a start before 2026-10-01 (a window that would reach
    the explore years or the held-back months): the explore tail for the dry parity goes through load_explore instead."""
    a, b = pd.Timestamp(a), pd.Timestamp(b); assert a >= pd.Timestamp(HIST_FROM), f'refused: the forward log reads no 6E bar before {HIST_FROM}'
    assert hi is None or b <= pd.Timestamp(hi), f'refused: nothing after {hi} in this call'
    return _read(a, b)


def _read(a, b):
    d = pd.read_parquet(os.path.join(L.V.STITCHED, 'stitched_1m_6E.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)]); assert len(d), 'no bars'
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, 'roll_6E.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date)); B = L.frame(d, '6E')
    return B[~B.trade_date.isin(thin)].reset_index(drop=True)


def load_es():
    es = P.load('ES', 'daily'); return (es.set_index('trade_date') if 'trade_date' in es.columns else es).sort_index()


def month_end_days(a, b):
    """Row 498's last weekday of every calendar month whose last weekday lies in [a, b] (last_weekdays on each whole month, so a month is never 'unfinished')."""
    out = []
    for per in pd.period_range(pd.Timestamp(a), pd.Timestamp(b), freq='M'):
        last, _ = MF.last_weekdays(per.start_time, per.end_time.normalize())
        out += [d for d in last if pd.Timestamp(a) <= d <= pd.Timestamp(b)]
    return pd.DatetimeIndex(out)


def complete(B, day):
    """The day's last bar (16:59 ET) is in the file: the whole session, so both London windows are closed."""
    return bool(((B.trade_date == day) & (B.et == SESSION_END_ET)).any())


def build_F(B, es, forward_from=FORWARD_FROM):
    """Row 498's table() on bars of trade dates >= forward_from ONLY (so no 11:00-18:00 move is computed for an earlier date); ADR20 comes from sessions() over every loaded bar."""
    T = L.sessions(B); S = MF.mtd_signal(es); return MF.table(B[B.trade_date >= pd.Timestamp(forward_from)], T, S), T, S


def eligible(B, es, forward_from=FORWARD_FROM, today=None):
    """Months to freeze tonight. A day is waiting (left for a later night) when its session is incomplete or the ES panel does not reach the session before it."""
    today = today_et() if today is None else pd.Timestamp(today); days = month_end_days(forward_from, today); F, T, S = build_F(B, es, forward_from); frozen, rows, waiting = [], [], []
    nyse = FC.nyse(pd.Timestamp(forward_from), today)
    for d in days:
        prior = nyse[nyse < d].max()
        if not complete(B, d) or es.index.max() < prior: waiting.append(d); continue
        frozen.append(d)
        if d in F.index:
            r = F.loc[d]; side = -int(r.side); rows.append((d, side, C16, float(r.p16), C18, float(r.p18), 'clock', float(r.post)))
    return frozen, pd.DataFrame(rows, columns=NF.LOG_COLS[1:9]), waiting


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=NF.LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess):
    """Counts only (blind): no ticks, no dollars. long = after a month in which ES was DOWN so far, short = after an UP month (the trade is against the signal)."""
    st = sess.get('_status', {}); done = os.path.exists(READ_PATH); due = (len(log) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done; ev = sess.get('6E', [])
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, months=len(ev), n=int(len(log)), long=int((log.side > 0).sum()), short=int((log.side < 0).sum()), no_trade_months=len(ev) - int(len(log)),
                waiting_months=st.get('waiting'), target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done), last_month=(ev or [None])[-1], bars_through=st.get('bars_through'),
                es_panel_through=st.get('es_panel_through'), rule_sha=rule_sha(), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=NF.COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.mef.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); today = today_et(); B = load_bars(HIST_FROM, today); es = load_es()
    days, TR, waiting = eligible(B, es, today=today); log, sess, nm, nt = NF.append_frozen(log, sess, '6E', TR, days, sha)
    sess['_status'] = dict(waiting=len(waiting), bars_through=str(pd.Timestamp(B.trade_date.max()).date()), es_panel_through=str(es.index.max().date()))
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, sess); write_counts(blk)
    print(f'6E: bars through {sess["_status"]["bars_through"]}, ES panel through {sess["_status"]["es_panel_through"]}; new months {nm}, new paper trades {nt}; months waiting for data {[str(d.date()) for d in waiting]}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage():
    """Nothing stored; no price, tick or result printed; the 11:00-18:00 outcome is never computed for these dates."""
    es = load_es(); a = pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1); B = load_bars(HIST_FROM, a); T = L.sessions(B); S = MF.mtd_signal(es); p16 = L.at_clock(B, 'ldn', C16, C16 + 4, 'open', 'first'); p18 = L.at_clock(B, 'ldn', C18, C18 + 4, 'open', 'first')
    print(f'6E bars {HIST_FROM}..{B.trade_date.max().date()}; ES panel through {es.index.max().date()}')
    for d in month_end_days(HIST_FROM, a):
        m = float(S.mtd.get(d, np.nan)); use = bool(T.usable.get(d, False)) and np.isfinite(T.adr.get(d, np.nan)); side = 0 if not np.isfinite(m) else -int(np.sign(m))
        w = 'no bars' if d not in T.index else ('not usable (bars / contracts / ADR20)' if not use else ('no side (signal NaN or zero)' if side == 0 else ('long' if side > 0 else 'short')))
        print(f'   {d.date()}: {w}' + (f' @{C16 // 60:02d}:{C16 % 60:02d} London, out {C18 // 60:02d}:00; entry bar {"present" if d in p16.index else "MISSING"}, exit bar {"present" if d in p18.index else "MISSING"}; session complete {complete(B, d)}' if w in ('long', 'short') else ''))
    Be = L.load('6E', '2024-01-02', EXPLORE_HI); Fe, _, _ = build_F(Be, es[es.index <= pd.Timestamp(EXPLORE_HI)], '2024-01-02'); R = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'month_end_fx_fix', 'months.parquet')).tail(8)
    j = R.join(Fe[['side', 'p16', 'p18']], rsuffix='_new', how='inner'); print(f'parity with row 498 on its last {len(R)} explore months ({R.index[0].date()}..{R.index[-1].date()}): in both {len(j)}, sides equal {int((j.side == j.side_new).sum())}, entry and exit prices equal {int(((j.p16 == j.p16_new) & (j.p18 == j.p18_new)).sum())}')
    for d, r in j.tail(4).iterrows(): print(f"   {d.date()}: {'long' if -r.side_new > 0 else 'short'}")


def read_stats(ticks, cost=MF.COST, usd_tick=MF.USD_TICK):
    x = (np.asarray(ticks, float)[:READ_N] - cost) * usd_tick; n = len(x)
    if not n: return dict(n=0, mean_usd=None, verdict='CONTINUE')
    return dict(n=n, mean_usd=float(x.mean()), total_usd=float(x.sum()), win=float((x > 0).mean()), verdict='NEGATIVE' if x.mean() < NEG_USD else 'CONTINUE')


def read_stage():
    if os.path.exists(READ_PATH): sys.exit(f'refused: the one read is already done ({READ_PATH})')
    log, sess = read_store(); blk = counts_block(log, sess)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n']} paper trades so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. 6E 1-min bars, P2 against the ES month signal 16:00-18:00 London: the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0], prereg=PREREG,
              claimSlug=CLAIM, ref=f'{FAMILY}_read', label=f'The one forward read of the month-end euro P2 rule on paper: dollars a trade on one full-size 6E after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    x = log.sort_values('day'); res = read_stats(x.pts.to_numpy(float)); res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(x)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log, sess))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    def refused(nm, f):
        try: f(); chk(nm, False)
        except AssertionError: chk(nm, True)
    B = L.synthetic('6E', n_days=420, seed=3, start='2020-01-02'); days = pd.DatetimeIndex(sorted(B.trade_date.unique())); rng = np.random.default_rng(5); ret = rng.normal(0.0004, 0.01, len(days))
    zero = (days >= '2020-09-01') & (days <= '2020-09-30'); ret[zero] = 0.0; es = pd.DataFrame({'ret': ret}, index=days); fwd = '2020-06-01'; today = days[-1]
    fr, TR, wait = eligible(B, es, fwd, today); want = [d for d in month_end_days(fwd, today) if d in set(days)]
    chk('events are the last weekdays of the months from the forward date, only complete ones', len(fr) >= 6 and set(fr) <= set(want) and min(fr) >= pd.Timestamp(fwd) and all(complete(B, d) for d in fr))
    S = MF.mtd_signal(es); F, T, _ = build_F(B, es, fwd)
    chk('side = the sign AGAINST the ES month so far, up to the prior close (row 498 mtd_signal)', len(TR) >= 5 and all(int(r.side) == -int(np.sign(S.mtd.loc[r.day])) for r in TR.itertuples()))
    chk('entry / exit = the open of the first bar from 16:00 / 18:00 London; pts = side x (exit - entry) ticks', all(r.pts == r.side * (r.exit - r.entry) and r.entry == F.p16.loc[r.day] and r.exit == F.p18.loc[r.day] for r in TR.itertuples()))
    Zd = B[B.trade_date == TR.day.iloc[1]]; chk('...and they are bars of that day at those clocks', TR.entry.iloc[1] == Zd[(Zd.ldn >= C16) & (Zd.ldn < C16 + 5)].open.iloc[0] and TR.exit.iloc[1] == Zd[(Zd.ldn >= C18) & (Zd.ldn < C18 + 5)].open.iloc[0])
    chk('the outcome is computed only on forward dates (table input starts at the forward date)', F.index.min() >= pd.Timestamp(fwd))
    sep = pd.Timestamp('2020-09-30'); chk('a month with a zero signal is a frozen no-trade month', sep in fr and sep not in set(TR.day))
    f2, _t2, w2 = eligible(B, es[es.index < fr[3] - pd.Timedelta(days=5)], fwd, today); chk('an ES panel that stops before the prior session leaves the month for a later night', fr[3] not in f2 and fr[3] in w2)
    Bt = B[~((B.trade_date == fr[2]) & (B.et >= 1000) & (B.et <= 1019))]; f3, _t3, w3 = eligible(Bt, es, fwd, today); chk('a session missing its last bar is not frozen', fr[2] not in f3 and fr[2] in w3)
    log, sess, nm, nt = NF.append_frozen(pd.DataFrame(columns=NF.LOG_COLS), {}, '6E', TR, fr, 'abc'); chk('every month is counted, trades only where a side was taken', nm == len(fr) and nt == len(TR) and len(log) == len(TR))
    l2, s2, nm2, nt2 = NF.append_frozen(log, sess, '6E', TR.assign(pts=999.0), fr, 'zzz'); chk('a month already logged is never rewritten', nm2 == 0 and nt2 == 0 and l2.pts.tolist() == log.pts.tolist())
    b = counts_block(log, sess); chk('counts carry no outcome field; no-trade months counted', set(b) <= COUNT_KEYS and b['n'] == len(TR) and b['long'] + b['short'] == len(TR) and b['no_trade_months'] == len(fr) - len(TR) and b['months'] == len(fr))
    refused('an outcome field in the counts is refused', lambda: write_counts({'pts': 1}, path=os.devnull))
    refused('a window before 2026-10-01 is refused', lambda: load_bars('2026-06-01', '2026-12-01'))
    refused('a call past its own ceiling is refused', lambda: load_bars('2026-10-05', '2026-12-01', hi='2026-11-01'))
    chk('last weekday of 2026-12 is Thursday the 31st; of 2027-01 Friday the 29th', [str(d.date()) for d in month_end_days('2026-12-14', '2027-01-31')] == ['2026-12-31', '2027-01-29'])
    r = read_stats([10.0] * 24); chk('+10 ticks a trade: (10 - 2.768) x 6.25 dollars, CONTINUE', abs(r['mean_usd'] - (10 - MF.COST) * 6.25) < 1e-9 and r['verdict'] == 'CONTINUE')
    r = read_stats([-8.0] * 24 + [500.0] * 5); chk('only the first READ_N count; under the bar: NEGATIVE', r['n'] == READ_N and r['verdict'] == 'NEGATIVE')
    chk('the log columns are row 501\'s', list(log.columns) == NF.LOG_COLS)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = counts_block(log, sess); write_counts(b); print(json.dumps(b, indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
