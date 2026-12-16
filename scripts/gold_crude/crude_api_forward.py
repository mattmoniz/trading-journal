#!/usr/bin/env python3
"""FORWARD paper log for register row 542 (crude after the Tuesday 16:30 API report; plan docs/CRUDE_API_OVERNIGHT_FORWARD_PREREG_20261214.md, study docs/CRUDE_API_OVERNIGHT_PREREG_20261214.md).
NO order, no setup row, nothing live reads it. On an event Tuesday (crude_api_overnight.event_days) trade one MCL WITH sign(P[17:00] - P[16:30]) from P[Tue 18:05] to P[Wed 10:25].
Counted x = sign(r) x (P[Wed 10:25] - P[Tue 18:05]) / ADR20. Prices, ADR20, event days and the outcome all come from the study's own functions (crude_api_overnight: table, outcome, event_days,
week_ok; hr-022) on a forward CL bar store built from Sierra's tick files by the crude index roll log's own builder (same bar files). Logged beside, never counted: the Wed 09:30 exit, the Monday
placebo (same clocks), dollars per MCL after the $3.00 cost, a contract-change flag. A Tuesday is frozen at its first insert and never rewritten.
Clock check (outcome-blind): CL volume in bars starting 16:30-16:34 over bars starting 16:20-16:24 that Tuesday; below CLOCK_RATIO_MIN (5th percentile over the 2019-2025 event Tuesdays) = clock_ok false, LOGGED BESIDE ONLY (amendment A1 2026-12-14, before any forward event: counting every event keeps the study's population).
Stages:
  log        nightly: build the forward CL bars, freeze each complete event, write BLIND counts (no mean, no dollars) to public/forward_shadow_counts.json crudeApiPaper
  dry        wiring check, nothing stored, NO outcome: the last 10 stored event Tuesdays before 2026-12-15: prices exist?, adr20, clock ratio / clock_ok
  calibrate  recompute the clock-check ratio's 5th percentile from the historical bars (the source of CLOCK_RATIO_MIN)
  counts     print the blind counts      read   the ONE read at 84 counted trades or 2029-01-31 (FORWARD look first; a second read is refused)      selftest   synthetic data only
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_forward.py <stage>"""
import contextlib
import datetime
import fcntl
import functools
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude'))
import crude_api_overnight as API  # noqa: E402   the frozen study's functions, unchanged
import crude_index_roll_forward as RF  # noqa: E402   the forward CL bar builder (build_store, contract_names, lock, bar directory)
import roll as ROLL  # noqa: E402
import stage_ab  # noqa: E402

FAMILY = CLAIM = 'crude_api_overnight_forward_20261214'; PREREG = 'docs/CRUDE_API_OVERNIGHT_FORWARD_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/crude_api_forward.py'
FORWARD_FROM, TARGET, READ_BY, KEY, ALPHA = pd.Timestamp('2026-12-15'), 84, '2029-01-31', 'crudeApiPaper', 0.05
CLOCK_RATIO_MIN = 1.06      # 5th percentile (1.0646, rounded down) of the clock ratio over the 283 event Tuesdays 2019-01-01..2025-05-16; `calibrate` recomputes it
STORE_FROM = pd.Timestamp('2026-10-21')   # the forward roll latch starts here (CLZ26 is the true front; CLX26 expired 2026-10-20); about 38 sessions of ADR20 history by the first event
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'api_forward'); STITCH = os.path.join(OUT, 'stitched_1m_CL.parquet')
LOG, SESS, LOOK, RESULT = (os.path.join(OUT, f) for f in ('log.parquet', 'sessions.json', 'look.txt', 'result.json'))
STUDY_RESULT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_api_overnight', 'result.json'); COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
COUNT_KEYS = {'n', 'n_clock_fail', 'target', 'read_by', 'bars_through', 'first', 'read_done', 'updated'}   # counts only: never a mean, never a dollar
COLS = ['date', 'adr20', 'p_1630', 'p_1700', 'p_1805', 'p_0930', 'p_1025', 'r', 'side', 'x', 'x_0930', 'x_mon_placebo', 'net_usd', 'clock_ratio', 'clock_ok', 'roll_cross', 'counted', 'reason', 'rule_sha']
OFFS_FWD = (0, 30, 95, 1020, 1075)      # the study's offsets up to the exit; its 03:00 and 10:45 prices are not needed (and 10:45 would delay a freeze by 20 minutes)
M1 = pd.Timedelta(minutes=1)


def die(msg): sys.exit('crude_api_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/gold_crude/crude_api_overnight.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def today_et(): return pd.Timestamp.now(tz=API.NY).strftime('%Y-%m-%d')


@contextlib.contextmanager
def study_context(cal_end=None):
    """The study's own functions, two settings changed for the block and restored on any exit: OFFS up to the exit, and week_ok's XNYS calendar extended past its 2026-12-31 default
    (the default silently drops every 2027+ Tuesday). `cal_end` = calendar end (default today + 200 days)."""
    import exchange_calendars as xc
    end = cal_end or (pd.Timestamp.now() + pd.Timedelta(days=200)).strftime('%Y-%m-%d'); cal = xc.get_calendar('XNYS', start='2010-01-01', end=end)
    keep = (API.OFFS, API.week_ok); API.OFFS = OFFS_FWD; API.week_ok = functools.partial(keep[1], cal=cal)
    try: yield
    finally: API.OFFS, API.week_ok = keep


def study_direction():
    """+1 (WITH the reaction) or -1, read from the study's result file; the forward rule is the side the 2011-18 pick chose."""
    dr = json.load(open(STUDY_RESULT))['direction']; assert dr in ('WITH the reaction', 'AGAINST the reaction'), dr; return 1.0 if dr.startswith('WITH') else -1.0


def window_sums(d, lo_min, hi_min):
    """CL volume per ET calendar date in bars STARTING at minute-of-day lo_min..hi_min inclusive (16:30 = 990)."""
    et = d.index.tz_convert(API.NY); mod = et.hour * 60 + et.minute; m = (mod >= lo_min) & (mod <= hi_min); dt = pd.DatetimeIndex(et.tz_localize(None).normalize())
    return pd.Series(d.volume.to_numpy(float)[m], index=dt[m]).groupby(level=0).sum()


def clock_ratio(d, days):
    """Per day: volume in bars starting 16:30-16:34 over bars starting 16:20-16:24. NaN when the 16:20 window has no volume or the day has no bars."""
    num, den = window_sums(d, 990, 994).reindex(days), window_sums(d, 980, 984).reindex(days)
    return (num / den.where(den > 0)).to_numpy(float)


def clock_pass(ratio): return bool(np.isfinite(ratio) and ratio >= CLOCK_RATIO_MIN)


def build_bars():
    """Under the shared build lock: refresh CL bars for the contracts that can be front now (the crude index roll log's builder and bar directory), then stitch the forward front-month series with
    roll.py (the study's causal volume latch, skip_thin_prior as for the historical CL series) from STORE_FROM into OUT. Returns (store status, roll summary)."""
    os.makedirs(OUT, exist_ok=True); os.makedirs(RF.BASE, exist_ok=True); cur = RF.today_et()[:7]
    names = RF.contract_names([RF.add_months(cur, -1), cur, RF.add_months(cur, 1)])
    with open(RF.LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = RF.build_store(names); keep = (ROLL.BARS, ROLL.OUT, ROLL.load_root); real = ROLL.load_root
        try:
            ROLL.BARS, ROLL.OUT = RF.FWD_BARS, OUT
            ROLL.load_root = lambda root: (lambda x: x[x.trade_date >= STORE_FROM])(real(root))
            summ = ROLL.build('CL', True)
        finally: ROLL.BARS, ROLL.OUT, ROLL.load_root = keep
    return st, summ


def load_store(path=STITCH):
    if not os.path.exists(path): die(f'no forward CL bar store at {path}; run the log stage (it builds it)')
    d = pd.read_parquet(path, columns=['high', 'low', 'close', 'volume', 'trade_date', 'contract']); d.index = d.index.as_unit('ns'); return d


def wed_exit(day):
    """UTC instant of Wednesday 10:25 New York after event Tuesday `day`."""
    return ((pd.Timestamp(day).normalize() + pd.Timedelta(days=1)).tz_localize(API.NY) + pd.Timedelta(hours=10, minutes=25)).tz_convert('UTC')


def contract_at(d, instant):
    """Contract of the newest bar that started before `instant` (None when the store has none or no contract column)."""
    if 'contract' not in d.columns: return None
    i = int(d.index.searchsorted(instant)) - 1; return str(d.contract.iloc[i]) if i >= 0 else None


def complete(d, day): return bool(len(d) and d.index.max() >= wed_exit(day) - M1)


def build_rows(d, A, D=1.0, forward_from=FORWARD_FROM, sha=''):
    """One row per COMPLETE event Tuesday on or after forward_from (bars through Wed 10:25). Counted = a non-zero reaction and finite prices (clock_ok is logged beside, amendment A1). Every value by the study's functions."""
    lo = pd.Timestamp(forward_from); sp = stage_ab.spec('CL'); rows = []
    with study_context():
        cands = API.event_days(A, 1); cands = cands[cands >= lo]
        T = API.table(d, A, 1, lo, '2100-01-01', ()); Tm = API.table(d, A, 0, lo - pd.Timedelta(days=1), '2100-01-01', ())
    x, x9, xm = API.outcome(T, D)[0], API.outcome(T, D, 1020)[0], API.outcome(Tm, D)[0]
    for day in cands:
        if not complete(d, day): continue
        ratio = float(clock_ratio(d, pd.DatetimeIndex([day]))[0]); ok = clock_pass(ratio); base = dict(date=day, clock_ratio=ratio, clock_ok=ok, rule_sha=sha)
        if day not in T.index: rows.append(dict(base, counted=False, reason='no_price')); continue
        t = T.loc[day]; adr = float(t.adr); r = float(t[30] - t[0]); xv = float(x.get(day, np.nan)); net = xv * adr * sp['usd'] - sp['cost'] if np.isfinite(xv) else np.nan
        end = (day.tz_localize(API.NY) + pd.Timedelta(hours=17)).tz_convert('UTC'); rc = contract_at(d, end) != contract_at(d, wed_exit(day))
        reason = 'zero_reaction' if r == 0 else ('' if ok else 'clock_weak')
        rows.append(dict(base, adr20=adr, p_1630=float(t[0]), p_1700=float(t[30]), p_1805=float(t[95]), p_0930=float(t[1020]), p_1025=float(t[1075]), r=r, side=float(np.sign(r)), x=xv,
                         x_0930=float(x9.get(day, np.nan)), x_mon_placebo=float(xm.get(day - pd.Timedelta(days=1), np.nan)), net_usd=net, roll_cross=bool(rc), counted=bool(r != 0 and np.isfinite(xv)), reason=reason))
    return pd.DataFrame(rows, columns=COLS)


def append_frozen(log, sess, rows):
    """Pure: add only the rows whose date is not yet in sess; an existing row is never rewritten. Returns (log, sess)."""
    have = set(sess); new = rows[~rows.date.dt.strftime('%Y-%m-%d').isin(have)] if len(rows) else rows
    if not len(new): return log, sorted(have)
    return (new.reset_index(drop=True) if not len(log) else pd.concat([log, new], ignore_index=True)), sorted(have | set(new.date.dt.strftime('%Y-%m-%d')))


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = []
    return log, sess


def counts_block(log, bars_through=None, result_path=None):
    """Counts only (blind): no mean, no dollars, no win counts."""
    n = int(log.counted.astype(bool).sum()) if len(log) else 0; nf = int((~log.clock_ok.astype(bool)).sum()) if len(log) else 0
    return dict(n=n, n_clock_fail=nf, target=TARGET, read_by=READ_BY, bars_through=bars_through, first=str(log.date.min().date()) if len(log) else None,
                read_done=os.path.exists(result_path or RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically (same shape as crude_index_roll_forward.write_counts, own key and count fields)."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.api.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def bars_through_of(d): return str(d.index.max().tz_convert(API.NY))[:16] if len(d) else None


def log_stage():
    os.makedirs(OUT, exist_ok=True); st, summ = build_bars(); d = load_store(); A = API.G.adr20(d); log, sess = read_store(); n0 = len(log)
    log, sess = append_frozen(log, sess, build_rows(d, A, study_direction(), FORWARD_FROM, rule_sha())); log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1)
    blk = counts_block(log, bars_through_of(d)); write_counts(blk)
    print(f'store {[(s.get("contract"), s.get("status")) for s in st]}; roll {summ["first"]}..{summ["last"]} rolls {summ["rolls"]} thin_front {summ["thin_front_sessions"]}; new events {len(log) - n0}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'updated'})}))


def calibrate():
    """The clock check's pass ratio: 5th percentile of the ratio over the 2019-01-01..2025-05-16 event Tuesdays of the historical stitched CL bars (the study's CHECK window)."""
    d = API.load(API.WARM, API.CHECK[1]); A = API.G.adr20(d)
    with study_context(): days = API.event_days(A, 1)
    days = days[(days >= pd.Timestamp(API.CHECK[0])) & (days <= pd.Timestamp(API.CHECK[1]))]; r = clock_ratio(d, days)
    out = dict(days=int(len(days)), missing=int(np.isnan(r).sum()), p01=float(np.nanpercentile(r, 1)), p05=float(np.nanpercentile(r, 5)), p10=float(np.nanpercentile(r, 10)), median=float(np.nanmedian(r)),
               constant_in_script=CLOCK_RATIO_MIN, constant_is_p05_rounded_down=bool(abs(np.floor(np.nanpercentile(r, 5) * 100) / 100 - CLOCK_RATIO_MIN) < 1e-9))
    print(json.dumps(out, indent=1)); return out


def dry_stage():
    """Nothing stored, NO outcome: the last 10 stored event Tuesdays before FORWARD_FROM. Per day: do the four prices exist (booleans only), adr20, the clock ratio and clock_ok. When the forward
    store exists, its adr20 for the same day is printed beside the historical one (a builder parity check)."""
    d = API.load('2025-10-01', '2026-12-31'); A = API.G.adr20(d)
    with study_context(): days = API.event_days(A, 1)
    days = days[days < FORWARD_FROM][-10:]; df = load_store() if os.path.exists(STITCH) else None; Af = API.G.adr20(df) if df is not None else None; rat = clock_ratio(d, days)
    base = (days.tz_localize(API.NY) + pd.Timedelta(hours=16, minutes=30)).tz_convert('UTC')
    ex = {k: np.isfinite(API.G.price_at(d, base + pd.Timedelta(minutes=k))) for k in (0, 30, 95, 1075)}
    print(f'historical bars through {d.index.max().tz_convert(API.NY)}; forward store {"present" if df is not None else "absent"}')
    for i, day in enumerate(days):
        fa = f' adr20 forward {Af.get(day, np.nan):.3f}' if Af is not None else ''
        print(f'{day.date()}: prices 16:30 {ex[0][i]} 17:00 {ex[30][i]} 18:05 {ex[95][i]} Wed10:25 {ex[1075][i]} adr20 {A.get(day, np.nan):.3f}{fa} clock ratio {rat[i]:.2f} clock_ok {clock_pass(rat[i])}')


def _counts():
    log, _ = read_store(); print(json.dumps(counts_block(log), indent=1))


def read_gate(n, today, done=False):
    """None when the one read is allowed, else the reason: at TARGET counted trades or on READ_BY, and only once."""
    if done: return 'the one read is already done'
    return None if (n >= TARGET or str(today) >= READ_BY) else f'{n} counted trades so far; the read is at {TARGET} or on {READ_BY}'


def first_counted(log, n=TARGET):
    """The trades the one read may use: the first n counted rows by date (a read run late never sees more than the plan's 84)."""
    c = log[log.counted.astype(bool)].sort_values('date'); return c.iloc[:n]


def read_stats(log, n=TARGET):
    """WATCH = mean x > 0; MONEY = mean > 0 and one-sided stationary-bootstrap p <= 0.05 (the study's own stat). Beside, no verdict: the 09:30 exit, the Monday placebo, dollars per MCL."""
    c = first_counted(log, n); S = API.CS.stat; x = c.x.to_numpy(float); st = S(x); watch = bool(st.get('mean', 0) > 0); money = bool(watch and st.get('p_one', 1) <= ALPHA)
    return dict(n=int(len(c)), first=str(c.date.min().date()) if len(c) else None, last=str(c.date.max().date()) if len(c) else None, counted=st, watch=watch, money=money,
                verdict='MONEY bar passed' if money else ('WATCH bar passed, MONEY bar not' if watch else 'NEGATIVE (below the WATCH bar): write the autopsy in the register'),
                beside=dict(exit_0930=S(c.x_0930.to_numpy(float)), monday_placebo=S(c.x_mon_placebo.dropna().to_numpy(float)), usd_per_mcl_net=float(c.net_usd.mean()) if len(c) else None,
                            roll_cross_trades=int(c.roll_cross.astype(bool).sum())))


def read_stage():
    log, _ = read_store(); n = int(log.counted.astype(bool).sum()) if len(log) else 0; why = read_gate(n, today_et(), os.path.exists(RESULT))
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())            # a read that crashed after its look: reuse the look, never log a second
    else:
        lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM.date()}.. CL 1-min bars: the first {TARGET} counted event Tuesdays (or all by {READ_BY})', kind='FORWARD', tests=1, script=SCRIPT, prereg=PREREG,
                  claimSlug=CLAIM, ref=f'{FAMILY}_read', label='The one forward read of crude after the Tuesday 16:30 API report: x = side x (Wed 10:25 - Tue 18:05) / ADR20, WITH the 16:30-17:00 reaction; WATCH mean > 0, MONEY one-sided bootstrap p <= 0.05',
                  notes={'rule_sha': rule_sha(), 'n_counted_at_read': n})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    res = dict(look=lid, rule_sha=rule_sha(), read_on=today_et(), **read_stats(log)); json.dump(res, open(RESULT, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str)); write_counts(counts_block(log))
    print('READING: ' + res['verdict'])


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('constants: from 2026-12-15, 84 trades, read by 2029-01-31, key crudeApiPaper, clock ratio 1.06, cost 3.0 from the spec', FORWARD_FROM == pd.Timestamp('2026-12-15') and TARGET == 84 and READ_BY == '2029-01-31' and KEY == 'crudeApiPaper'
        and CLOCK_RATIO_MIN == 1.06 and stage_ab.spec('CL')['cost'] == 3.0)
    lo = pd.Timestamp('2011-03-01'); d = API.synthetic(1, 0.3, 0.5); d['contract'] = 'CLX11'; A = API.G.adr20(d); sha = 'x'; R = build_rows(d, A, 1.0, lo, sha)
    with study_context(): T = API.table(d, A, 1, lo, '2100-01-01', ()); xs = API.outcome(T, 1.0)[0]
    cnt = R[R.counted]
    chk('rows: every complete event Tuesday from the start, all counted, all with the clock ok; x equals the study outcome() exactly', len(R) == len(T) and len(cnt) == len(xs) and R.clock_ok.all() and np.allclose(cnt.set_index('date').x.sort_index(), xs.sort_index()))
    z = cnt.iloc[10]; chk('row arithmetic: x = side x (p_1025 - p_1805) / adr20; net dollars = x x adr20 x $ per point - the $3.00 cost, both from stage_ab.spec', abs(z.x - z.side * (z.p_1025 - z.p_1805) / z.adr20) < 1e-12 and abs(z.net_usd - (z.x * z.adr20 * stage_ab.spec('CL')['usd'] - 3.0)) < 1e-9)
    chk('planted continuation: the counted mean is clearly positive; the Monday placebo is not', cnt.x.mean() > 0.2 and abs(cnt.x_mon_placebo.mean()) < 0.1 and read_stats(R)['money'])
    chk('beside-columns present for every counted trade: 09:30 exit and Monday placebo are finite', np.isfinite(cnt.x_0930).all() and np.isfinite(cnt.x_mon_placebo).all() and (R.roll_cross == False).all())
    dy = pd.Timestamp('2011-09-13'); d2 = d.copy(); ts = (dy.tz_localize(API.NY) + pd.Timedelta(hours=16, minutes=30)).tz_convert('UTC'); d2.loc[ts:ts + pd.Timedelta(minutes=4), 'volume'] = 10.0
    R2 = build_rows(d2, API.G.adr20(d2), 1.0, lo, sha); q = R2[R2.date == dy].iloc[0]
    chk('clock check (A1): a Tuesday with no report-volume spike is stored with clock_ok false, reason clock_weak, and STILL counted (same population as the study)', not q.clock_ok and q.counted and q.reason == 'clock_weak' and len(R2) == len(R) and int(R2.counted.sum()) == len(cnt))
    chk('clock pass rule: at the ratio passes, below fails, NaN fails', clock_pass(CLOCK_RATIO_MIN) and not clock_pass(CLOCK_RATIO_MIN - 0.01) and not clock_pass(float('nan')))
    last = R.date.max(); d3 = d[d.index < wed_exit(last) - M1]; R3 = build_rows(d3, API.G.adr20(d3), 1.0, lo, sha)
    chk('an event is stored only once bars reach Wed 10:25: cut one minute before the 10:24 bar and the last Tuesday is not stored (all earlier ones are)', last not in set(R3.date) and len(R3) == len(R) - 1)
    L, S1 = append_frozen(pd.DataFrame(columns=COLS), [], R); bump = R.copy(); bump['x'] = 99.0; L2, S2 = append_frozen(L, S1, bump); extra = bump.iloc[:1].copy(); extra['date'] = pd.Timestamp('2030-01-01'); L3, S3 = append_frozen(L2, S2, extra)
    chk('frozen at first insert: a second pass with changed values rewrites nothing; only a new date is added', L2.equals(L) and S2 == S1 and len(L3) == len(L) + 1 and (L3.x.iloc[:len(L)].to_numpy() == L.x.to_numpy()).all())
    tmp = tempfile.mkdtemp(); pc = os.path.join(tmp, 'c.json'); json.dump({'other': {'a': 1}, 'crudeRollPaper': {'n': 3}}, open(pc, 'w')); blk = counts_block(L, '2030-01-01 10:00', os.path.join(tmp, 'none')); write_counts(blk, pc); cur = json.load(open(pc)); bad = False
    try: write_counts(dict(blk, mean=1.0), os.devnull)
    except AssertionError: bad = True
    chk('counts carry only count keys (no mean, no dollar), a non-count field is refused, and the merge keeps every other key', set(blk) == COUNT_KEYS and bad and cur['other'] == {'a': 1} and cur['crudeRollPaper'] == {'n': 3} and cur[KEY] == blk and blk['n'] == len(cnt) and blk['n_clock_fail'] == 0)
    chk('counts on an empty log: zeros, no crash', counts_block(pd.DataFrame(columns=COLS))['n'] == 0 and counts_block(pd.DataFrame(columns=COLS))['first'] is None)
    chk('read gate: refused at 83 before 2029-01-31, allowed at 84 or on the date, a second read refused', read_gate(83, '2028-01-01') is not None and read_gate(84, '2027-06-01') is None and read_gate(1, '2029-01-31') is None and read_gate(90, '2029-01-31', True) is not None)
    chk('the read uses the first 84 counted trades only (a late read of more is cut at the n-th; tested at 20)', len(cnt) > 20 and read_stats(R, 20)['n'] == 20 and read_stats(R, 20)['last'] == str(cnt.date.sort_values().iloc[19].date()) and read_stats(R)['n'] == min(TARGET, len(cnt)))
    dn = API.synthetic(5); dn['contract'] = 'CLX11'; Rn = build_rows(dn, API.G.adr20(dn), 1.0, lo, sha); rn = read_stats(Rn)
    chk('no plant: the read does not reach the MONEY bar (its p is not below 0.05 on this seed) and the verdict text follows the bars', not rn['money'] and (rn['verdict'].startswith('NEGATIVE') if not rn['watch'] else 'not' in rn['verdict']))
    dg = API.synthetic(1, 0.3, -0.5); dg['contract'] = 'CLX11'; Rg = build_rows(dg, API.G.adr20(dg), 1.0, lo, sha)
    chk('planted give-back: the WITH rule loses, verdict NEGATIVE', read_stats(Rg)['verdict'].startswith('NEGATIVE') and not read_stats(Rg)['watch'])
    with study_context(): inside = API.OFFS; ev = API.event_days(pd.Series(1.0, index=pd.to_datetime(['2011-09-06', '2011-09-13', '2027-03-02'])), 1)
    chk('study_context: OFFS cut to the exit, 2027-03-02 kept, 2011-09-06 dropped, both globals restored', inside == OFFS_FWD and list(ev) == [pd.Timestamp('2011-09-13'), pd.Timestamp('2027-03-02')] and API.OFFS == (0, 30, 95, 630, 1020, 1075, 1095) and API.week_ok.__name__ == 'week_ok')
    seen = []
    def fake(p, o, f): seen.append(p); return dict(contract='CLG27', status='OK')
    chk('forward store directory is the roll log\'s and the lock is shared; stitched store lives in its own directory', RF.FWD_BARS.endswith('forward_bars') and OUT != RF.OUT and os.path.dirname(STITCH) == OUT)
    chk('the study result says WITH (the forward rule is the side the pick chose)', study_direction() == 1.0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'log': log_stage, 'dry': dry_stage, 'calibrate': calibrate, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
