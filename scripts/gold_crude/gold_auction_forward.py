#!/usr/bin/env python3
"""FORWARD paper log (register row 514): SHORT one micro gold at 10:25 London, buy back at 10:30 London (the five minutes before the London morning auction), every gold session from 2026-12-14.
Frozen plan docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md (sections 2 and 4). No order, no setup row, nothing live reads it. Prices by row 497's own functions (gold_clock_times.table / adr20, hr-022).
Counted value x = (price 10:25 - price 10:30) / ADR20 (positive = gold slipped); logged beside it, never counted: the 10-minute version (10:20 -> 10:30) and the day's measured spread (median over trade
records 10:25-10:30 London in the front contract's .scid). A session is frozen at its first insert and never rewritten.
Stages:
  log       refresh the forward gold bar store (gold_month_forward.build), freeze each complete session from FORWARD_FROM, write BLIND counts (no mean, no dollars) under public/forward_shadow_counts.json goldAuctionPaper
  dry       wiring check, nothing stored, NO outcome: the last 10 stored sessions before 2026-12-14 with only: the three prices exist?, adr20, spread_ticks
  counts    print the blind counts          read   the ONE read at 250 trades or 2027-12-17 (FORWARD look first; a second read is refused)          selftest   synthetic data only
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_forward.py <stage>"""
import datetime
import fcntl
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model'))
import gold_clock_times as G  # noqa: E402   row 497's functions, unchanged
import gold_month_forward as GMF  # noqa: E402   the forward bar store builder
import ingest_scid as ISCID  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_auction_last5_forward_20261214'; PREREG = 'docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/gold_auction_forward.py'
FORWARD_FROM, READ_AT, READ_BY, KEY = pd.Timestamp('2026-12-14'), 250, '2027-12-17', 'goldAuctionPaper'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'auction_forward'); LOG, SESS, LOOK, RESULT = (os.path.join(OUT, f) for f in ('log.parquet', 'sessions.json', 'look.txt', 'result.json'))
STORE, LOCK, COUNTS_PATH = f'{GMF.FWD}/stitched_1m_GC.parquet', f'{GMF.FWD}/.build.lock', os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
COUNT_KEYS = {'n', 'target', 'read_by', 'bars_through', 'first', 'with_spread', 'read_done', 'updated'}   # counts only
COLS = ['date', 'contract', 'adr20', 'p_m10', 'p_m5', 'p_0', 'last5_pts', 'last10_pts', 'x', 'x10', 'gross_usd', 'net_house', 'spread_ticks', 'net_measured', 'rule_sha']
TZ, HH, MM, TICK, MIN_REC, MAX_TICKS = 'Europe/London', 10, 30, 0.1, 20, 50


def die(msg):
    sys.exit('gold_auction_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/gold_crude/gold_clock_times.py', 'scripts/gold_crude/stage_ab.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def load_store():
    if not os.path.exists(STORE): die(f'no forward gold bar store at {STORE}; run the log stage (it builds it)')
    return pd.read_parquet(STORE, columns=['high', 'low', 'close', 'trade_date', 'contract'])


def london_utc(day, minute_of_day):
    """UTC instant of a London clock time on a calendar day (DST handled by the zone)."""
    return (pd.Timestamp(day).normalize().tz_localize(TZ) + pd.Timedelta(minutes=minute_of_day)).tz_convert('UTC')


def table_from(d, A, forward_from=FORWARD_FROM):
    """Row 497's table() for the 10:30 London clock, first day = forward_from (the module global G.D_REP is set for the call and restored)."""
    keep = G.D_REP; G.D_REP = pd.Timestamp(forward_from)
    try: return G.table(d, A, TZ, HH, MM)
    finally: G.D_REP = keep


def spread_ticks(dt, o, h, l, scale, lo_us, hi_us):
    """Median bid-ask spread in ticks over the trade records (o == 0) with lo_us <= Unix us < hi_us; spreads < 0 or >= MAX_TICKS dropped; None under MIN_REC usable records."""
    t = np.asarray(dt, np.int64) - ISCID.EPOCH_SHIFT_US; s = (np.asarray(h, float) - np.asarray(l, float)) / scale / TICK
    s = np.round(s[(np.asarray(o) == 0.0) & (t >= lo_us) & (t < hi_us)]); s = s[(s >= 0) & (s < MAX_TICKS)]
    return float(np.median(s)) if len(s) >= MIN_REC else None


def day_spread(contract, day):
    """The day's spread from the front contract's tick file; the records of the window are found by binary search on the (sorted) time field."""
    path = os.path.join(GMF.SIERRA, f'{contract}.scid')
    if not os.path.exists(path): die(f'no tick file {path}')
    recs, _ = ISCID.open_records(path)
    if recs is None: die(f'tick file {path} is empty')
    lo, hi = (int(london_utc(day, m).value // 1000) for m in (10 * 60 + 25, 10 * 60 + 30))
    def first(t):
        a, b = 0, len(recs)
        while a < b:
            m = (a + b) // 2
            if int(recs[m]['dt']) - ISCID.EPOCH_SHIFT_US < t: a = m + 1
            else: b = m
        return a
    r = np.asarray(recs[first(lo):first(hi)])
    return spread_ticks(r['dt'], r['o'], r['h'], r['l'], ISCID.detect_scale(recs, 'GC'), lo, hi)


def contract_at(d, day):
    """Contract of the newest bar of that trade date that STARTED before 10:25 London (None if the day has none): the 10:24 bar itself may be missing in a thin minute."""
    c = d.contract[(d.trade_date == pd.Timestamp(day)).to_numpy() & (d.index < london_utc(day, HH * 60 + MM - 5))]
    return str(c.iloc[-1]) if len(c) else None


def build_rows(d, A, forward_from=FORWARD_FROM, sha='', sp=None):
    """One row per complete session on or after forward_from (spread columns left empty: filled at the first insert only)."""
    sp = sp or stage_ab.spec('GC'); T = table_from(d, A, forward_from); T = T[T.index >= pd.Timestamp(forward_from)]; rows = []
    for day, r in T.iterrows():
        con = contract_at(d, day); l5, l10 = float(r[-5] - r[0]), float(r[-10] - r[0]); gross = l5 * sp['usd']
        rows.append(dict(date=day, contract=con, adr20=float(r.adr), p_m10=float(r[-10]), p_m5=float(r[-5]), p_0=float(r[0]), last5_pts=l5, last10_pts=l10, x=l5 / float(r.adr),
                         x10=l10 / float(r.adr), gross_usd=gross, net_house=gross - sp['cost'], spread_ticks=np.nan, net_measured=np.nan, rule_sha=sha))
    return pd.DataFrame(rows, columns=COLS)


def append(log, sess, rows, spread_fn=None, sp=None):
    """Pure: add the sessions not yet in sess (never rewritten); spread_fn(contract, date) fills the day's measured spread and cost (b) at the first insert."""
    sp = sp or stage_ab.spec('GC'); have = set(sess)
    if not len(rows): return log, sorted(have)                      # no complete forward session yet (the first nights): an empty frame has no datetime column to format
    new = rows[~rows.date.dt.strftime('%Y-%m-%d').isin(have)].copy()
    if len(new) and spread_fn is not None:
        new['spread_ticks'] = [np.nan if (r.contract is None or (s := spread_fn(r.contract, r.date)) is None) else s for r in new.itertuples()]
        new['net_measured'] = new.gross_usd - (new.spread_ticks * sp['tick_usd'] + sp['tick_usd'] + 2 * sp['fee_side'])
    return (log if not len(new) else new.reset_index(drop=True) if not len(log) else pd.concat([log, new], ignore_index=True)), sorted(have | set(new.date.dt.strftime('%Y-%m-%d')))


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = []
    return log, sess


def counts_block(log, bars_through=None):
    """Counts only (blind): no mean, no dollars, no win counts."""
    return dict(n=int(len(log)), target=READ_AT, read_by=READ_BY, bars_through=bars_through, first=str(log.date.min().date()) if len(log) else None, with_spread=int(log.spread_ticks.notna().sum()),
                read_done=os.path.exists(RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.gap.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True)
    with open(LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)                                  # the other gold paper logs write the same store
        try: GMF.build()
        except (AssertionError, OSError, ValueError) as e: die(f'the bar store did not build: {e}')
        d = load_store()                                               # read while the lock is held: another gold log may rebuild the same file
    log, sess = read_store(); rows = build_rows(d, G.adr20(d), FORWARD_FROM, rule_sha()); n0 = len(log); log, sess = append(log, sess, rows, day_spread)
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, str(pd.Timestamp(d.trade_date.max()).date())); write_counts(blk)
    print(f'new sessions {len(log) - n0}; counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {"updated"})}))


def dry_stage():
    """Nothing stored, no price difference, no sign: only whether the three prices exist, the ADR20 and the measured spread."""
    d = load_store(); A = G.adr20(d); days = sorted(d.trade_date[d.trade_date < FORWARD_FROM].unique())[-10:]
    for day in days:
        day = pd.Timestamp(day); ts = pd.DatetimeIndex([london_utc(day, HH * 60 + MM + k) for k in (-10, -5, 0)]); have = bool(np.isfinite(G.price_at(d, ts)).all()); con = contract_at(d, day)
        sp = None if con is None else day_spread(con, day); print(f'{day.date()} three prices {"exist" if have else "MISSING"}; adr20 {A.get(day, np.nan):.2f}; spread_ticks {sp}')


def read_gate(n, today, done=False):
    """None when the one read is allowed, else the reason: at READ_AT trades or on READ_BY, and only once."""
    if done: return 'the one read is already done'
    return None if (n >= READ_AT or str(today) >= READ_BY) else f'{n} paper trades so far; the read is at {READ_AT} or on {READ_BY}'


def first_n(log, n=READ_AT):
    """The sessions the one read may use: the first n by date (a read run late never sees more than the plan's 250)."""
    return log.sort_values('date').head(n).reset_index(drop=True)


def read_stats(log):
    x = log.sort_values('date').x.to_numpy(float); k = len(x) // 2; p = QV.stationary_boot_p(x); h = QV.hac_mean_test(x); m = log.net_measured.dropna()
    return dict(n=int(len(x)), mean_x=float(x.mean()), p_one_boot=p, nw_t=round(h['t'], 2), half_first=float(x[:k].mean()), half_second=float(x[k:].mean()), mean_x10=float(log.x10.mean()), mean_net_house=float(log.net_house.mean()),
                mean_net_measured=float(m.mean()) if len(m) else None, n_measured=int(len(m)), verdict='PASS' if x.mean() > 0 and p <= 0.10 else 'NEGATIVE')


def read_stage():
    log, _ = read_store(); why = read_gate(len(log), datetime.date.today().isoformat(), os.path.exists(RESULT)); log = first_n(log)
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())            # a read that crashed after its look: reuse the look, never log a second
    else:
        lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM.date()}.. GC 1-min bars, short 10:25 -> 10:30 London: the first {READ_AT} paper sessions (or all by {READ_BY})', kind='FORWARD', tests=1, script=SCRIPT, prereg=PREREG,
                  claimSlug=CLAIM, ref=f'{FAMILY}_read', label='The one forward read of gold slipping in the last five minutes before the 10:30 London auction: mean of x above zero, one-sided bootstrap p <= 0.10', notes={'rule_sha': rule_sha(), 'n_at_read': len(log)})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    res = dict(look=lid, rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), **read_stats(log)); json.dump(res, open(RESULT, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log))


def planted(n=60, slip=0.0, seed=0):
    """Synthetic gold: random walk, a planted fall (points per minute) over the five minutes before 10:30 London. n business days from 2020-01-01."""
    rng = np.random.default_rng(seed); rows = []; px = 1500.0
    for dy in pd.bdate_range('2020-01-01', periods=n):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC'); step = rng.normal(0, 0.25, 1380)
        a = int((london_utc(dy, HH * 60 + MM) - idx[0]).total_seconds() // 60); step[a - 5:a] -= slip; c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.1, 'low': c - 0.1, 'close': c, 'trade_date': dy.tz_localize(None), 'contract': 'X'}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ms'); d.index.name = 'ts_utc'; d['trade_date'] = d.trade_date.astype('datetime64[us]'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sp = stage_ab.spec('GC'); d = planted(60, slip=0.3, seed=1); A = G.adr20(d); fwd = pd.Timestamp(sorted(d.trade_date.unique())[30]); R = build_rows(d, A, fwd, 'sha')
    chk('a planted fall in the last 5 minutes gives positive x on those days (mean > 0, 90% of days)', len(R) > 20 and R.x.mean() > 0 and (R.x > 0).mean() > 0.9)
    r = R.iloc[3]; day = pd.Timestamp(r.date); c = d.close; hand = (c[london_utc(day, 10 * 60 + 24)] - c[london_utc(day, 10 * 60 + 29)]) / (d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:day].iloc[-21:-1].mean()
    chk('x = (p_m5 - p_0) / adr20 exactly, on a hand-checked day', abs(r.x - hand) < 1e-12 and abs(r.x - (r.p_m5 - r.p_0) / r.adr20) < 1e-12)
    chk('the price at 10:25 London = close of the bar that STARTS at 10:24 (p_m10 = bar 10:19, p_0 = bar 10:29)', r.p_m5 == c[london_utc(day, 10 * 60 + 24)] and r.p_m10 == c[london_utc(day, 10 * 60 + 19)] and r.p_0 == c[london_utc(day, 10 * 60 + 29)])
    chk('sessions before FORWARD_FROM are never stored or counted', (R.date >= fwd).all() and len(build_rows(d, A, pd.Timestamp(d.trade_date.min()), 'sha')) > len(R) and not (set(R.date) & set(pd.DatetimeIndex(d.trade_date.unique())[pd.DatetimeIndex(d.trade_date.unique()) < fwd])))
    log, sess = append(pd.DataFrame(columns=COLS), [], R, lambda con, dt: 3.0); l2, s2 = append(log, sess, R.assign(x=99.0), lambda con, dt: 9.0)
    chk('a second append of the same sessions adds nothing and rewrites nothing', len(l2) == len(log) == len(R) and s2 == sess and l2.x.tolist() == log.x.tolist() and set(l2.spread_ticks) == {3.0})
    z = log.iloc[3]; chk('dollars: net_house = pts x 10 - 3.60; net_measured = pts x 10 - (spread + 1 + 1.60)', sp['usd'] == 10 and abs(sp['cost'] - 3.6) < 1e-9 and abs(z.net_house - (z.last5_pts * 10 - 3.6)) < 1e-9 and abs(z.net_measured - (z.last5_pts * 10 - (3.0 + 1.0 + 1.6))) < 1e-9)
    lo, hi = int(london_utc('2026-12-01', 625).value // 1000), int(london_utc('2026-12-01', 630).value // 1000); n = 30; t = lo + np.arange(n) * 1_000_000 + ISCID.EPOCH_SHIFT_US; o = np.zeros(n, 'f4'); bid = np.full(n, 4000.0, 'f4'); ask = bid + 0.1 * np.array([2, 3, 3, 4] * 7 + [3, 3], 'f4')
    chk('spread function: median in ticks over trade records; null under 20 usable records; bad / non-trade / out-of-window records ignored', spread_ticks(t, o, ask, bid, 1.0, lo, hi) == 3.0 and spread_ticks(t[:19], o[:19], ask[:19], bid[:19], 1.0, lo, hi) is None
        and spread_ticks(np.r_[t, t[:5]], np.r_[o, np.ones(5, 'f4')], np.r_[ask, bid[:5] + 9.0], np.r_[bid, bid[:5]], 1.0, lo, hi) == 3.0 and spread_ticks(t, o, ask, bid, 1.0, hi, hi + 10**9) is None)
    chk('London summer 2026-07-01 10:30 = 09:30 UTC; winter 2026-12-01 10:30 = 10:30 UTC', london_utc('2026-07-01', 630).strftime('%H:%M') == '09:30' and london_utc('2026-12-01', 630).strftime('%H:%M') == '10:30')
    b = counts_block(log, '2026-12-11'); bad = False
    try: write_counts(dict(b, mean_x=1.0), path=os.devnull)
    except AssertionError: bad = True
    chk('blind counts carry only count keys (no mean / dollar field); a non-count field is refused', set(b) == COUNT_KEYS and b['n'] == len(R) and b['with_spread'] == len(R) and bad)
    chk('the read gate refuses before 250 trades and before 2027-12-17, allows at either, refuses a second', read_gate(249, '2027-12-16') and read_gate(250, '2027-01-01') is None and read_gate(1, '2027-12-17') is None and read_gate(300, '2027-12-17', True))
    g0 = G.D_REP; table_from(d, A, fwd); chk('G.D_REP is restored after the table call', G.D_REP == g0)
    e_log, e_sess = append(pd.DataFrame(columns=COLS), [], build_rows(d, A, pd.Timestamp('2030-01-01'), 'sha'), lambda con, dt: 3.0)
    chk('no complete forward session yet: nothing is added and nothing raises (the first nights of the log)', len(e_log) == 0 and e_sess == [] and counts_block(e_log, '2026-12-11')['n'] == 0)
    nc, _ = append(pd.DataFrame(columns=COLS), [], R.head(3).assign(contract=None), lambda con, dt: (_ for _ in ()).throw(RuntimeError('the spread reader must not be called without a contract')))
    chk('a session with no contract is logged with an empty spread and an empty measured cost (the log does not stop)', len(nc) == 3 and nc.spread_ticks.isna().all() and nc.net_measured.isna().all() and nc.x.notna().all())
    d2 = d.drop(d.index[d.index == london_utc(pd.Timestamp(r.date), 10 * 60 + 24)]); chk('the contract is found when the 10:24 bar itself is missing', contract_at(d2, r.date) == 'X' and contract_at(d, pd.Timestamp('2030-01-01')) is None)
    big = pd.concat([log.assign(date=log.date + pd.Timedelta(days=400 * k)) for k in range(12)], ignore_index=True); f = first_n(big)
    chk('the one read uses the first 250 sessions by date, never more', len(big) > READ_AT and len(f) == READ_AT and f.date.is_monotonic_increasing and f.date.max() <= big.sort_values('date').date.iloc[READ_AT - 1])
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, _ = read_store(); print(json.dumps(counts_block(log), indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
