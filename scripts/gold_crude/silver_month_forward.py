#!/usr/bin/env python3
"""FORWARD paper log (register row 560): gold's frozen fresh-monthly-level rule on silver (one micro SIL), from 2026-12-15. NO order, no setup row, nothing live reads it.
Study: scripts/gold_crude/stage_m_si.py (look 1488; PASS, +$31.16 a micro net a trade, p 0.015, 219 trades 2011-07..2025-05-16). Rule, unchanged: per calendar month the seven levels come
from the front contract's prior-month bars (stage H calc_seven / period_hlc); event = a level's FIRST pit-hours (08:25-13:25 ET) touch of the month; counted only if FRESH (the level had not traded
at any hour earlier that month); trade WITH the move, entry = the touch minute's close, exit = the 13:24 minute's close (the last pit minute); bars snapped to the 0.005 tick.
Everything is computed by the study's own functions (hr-022): stage_m_si imports stage_m unchanged and adds only silver's constants (SI_SPEC, SI_CFG, imported here, not retyped);
this script calls stage_m.first_touches() with only the bar-store directory swapped (stage_m.SC), and wraps stage_h.scan_touches / stage_c.build_grid just to READ the level price and the price grid.
Forward bar store: the one silver_auction_forward.py (row 557) already rebuilds nightly from Sierra's SIU26 / SIZ26 / SIH27 tick files (every hour of every session, roll.py stitch). The log stage
reuses it when it is under 6 hours old and otherwise rebuilds it through that script's own build_store() under that script's own lock.
Sessions of December before FORWARD_FROM (2026-12-15) are read ONLY to mark which levels are already used: kept as dates, no price, no dollars, never counted.
Described beside every row (never counted, never a filter): gold_same_day / gold_side = whether gold's own forward log (scratch/gold_crude/forward/log.parquet, row 395) has a FRESH-level trade
that day (true / false; 'unknown' when gold's log does not reach that day) and its side (+1 long, -1 short, 0 the two sides on one day). The study: silver pays on days gold breaks a fresh level the
same way (about +$115) and not alone (about 0).
Stages:  selftest   build (the SI store)   log (build if stale, rebuild the log, write BLIND counts)   show   counts   read (the ONE read)   parity <YYYY-MM> (study-store month vs trades_SI.parquet)
Counts are BLIND: counted trades only (no mean, no sign, no dollars) under public/forward_shadow_counts.json key silverMonthPaper.
THE ONE READ (fixed here, before any forward day): at 40 counted trades or on 2028-12-15, whichever first, FORWARD look logged first, a second read is refused. Bar: mean net per counted trade > 0
AND one-sided centred stationary-bootstrap p <= 0.10 on the per-day net sums (the study's own test is on day sums). Under the bar = NEGATIVE, autopsy in the register.
POWER of that read, stated now: the study's sd is $237 a trade and its effect +$31.16. At 40 trades the standard error is 237/sqrt(40) = $37.5, so z = 0.83 and the pass chance at one-sided 0.10
(critical 1.28) is about 33 in 100 even if the study's effect is exactly right; the study's rate (219 trades in 13.9 years = 15.8 a year) reaches 40 trades in about 2.5 years, so the 2028-12-15 deadline
will most likely read about 31 trades (power about 29 in 100). It is a WATCH, never a second test: a pass is a lean, a miss is weak evidence either way.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_month_forward.py <stage>"""
import datetime
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan'), os.path.join(ROOT, 'scripts', 'stat_model')): sys.path.insert(0, p)
import stage_m_si as SI  # noqa: E402   imports stage_m unchanged and patches only the SI spec / session
import stage_m as M  # noqa: E402
import stage_c  # noqa: E402
import stage_h  # noqa: E402
import silver_auction_forward as SAF  # noqa: E402   the existing forward SI bar store (row 557)
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'silver_month_level_forward_20261214'; PREREG = 'docs/GOLD_RULE_SILVER_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/silver_month_forward.py'
FORWARD_FROM, MONTH_FROM, READ_AT, READ_BY, KEY = pd.Timestamp('2026-12-15'), pd.Timestamp('2026-12-01'), 40, '2028-12-15', 'silverMonthPaper'
SIROOT, STORE_MAX_AGE_S = 'SI', 6 * 3600
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'silver_month_forward')
LOG, SESS, LOOK, RESULT, LEVELS = (os.path.join(OUT, f) for f in ('log.parquet', 'sessions.json', 'look.txt', 'result.json', 'levels.json'))
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
GOLD_LOG, GOLD_LEVELS = (os.path.join(ROOT, 'scratch', 'gold_crude', 'forward', f) for f in ('log.parquet', 'levels.json'))
STUDY_TRADES = os.path.join(ROOT, 'scratch', 'gold_crude', 'stage_m_si', 'trades_SI.parquet')
COUNT_KEYS = {'n', 'target', 'read_by', 'bars_through', 'first', 'read_done', 'updated'}   # counts only
COLS = ['date', 'contract', 'level', 'level_px', 'side', 'touch_et', 'entry', 'exit', 'pts', 'gross_usd', 'net_usd', 'fresh', 'forward', 'counted', 'gold_same_day', 'gold_side', 'rule_sha']
CODE = [SCRIPT, 'scripts/gold_crude/stage_m_si.py', 'scripts/gold_crude/stage_m.py', 'scripts/gold_crude/stage_h.py', 'scripts/gold_crude/stage_e.py', 'scripts/gold_crude/stage_c.py',
        'scripts/gold_crude/stage_ab.py', 'scripts/gold_crude/silver_auction_forward.py']


def die(msg):
    sys.exit('silver_month_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def store_fresh(path=None):
    path = path or SAF.STORE
    return os.path.exists(path) and time.time() - os.path.getmtime(path) < STORE_MAX_AGE_S


def build():
    """The SI forward store: reuse row 557's when under 6 hours old, else rebuild it with that script's own build_store() under its own lock."""
    os.makedirs(SAF.OUT, exist_ok=True)
    with open(SAF.LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        if store_fresh(): return dict(rebuilt=False)
        try: SAF.build_store()
        except (AssertionError, OSError, ValueError) as e: die(f'the bar store did not build: {e}')
    return dict(rebuilt=True)


def pit1():
    return M.pit_and_settle(SIROOT)[1]


def last_complete_session(sc=None):
    """Latest trade date whose bars reach the end of pit hours (a bar at or after 13:25 ET)."""
    sc = sc or SAF.OUT
    d = pd.read_parquet(f'{sc}/stitched_1m_{SIROOT}.parquet', columns=['trade_date'], filters=[('trade_date', '>=', MONTH_FROM - pd.Timedelta(days=10))])
    _, of = M.clock(d.index); mx = pd.Series(of, index=d.trade_date.to_numpy()).groupby(level=0).max(); done = mx[mx >= pit1()]
    if not len(done): die('no complete pit session in the forward SI store')
    return pd.Timestamp(done.index.max())


def study_touches(sc, d0, rep, d1, ts_lo=None, ts_hi=None):
    """stage_m.first_touches on the bar store in `sc` (only M.SC swapped). Returns stage H's rows, the dates, the contract of each date, the price grid, the level price
    of every (u, level) first touch, the spec and counts. The two wrappers only READ what the study's functions already compute."""
    cap = dict(px={}); real_scan, real_grid = M.scan_touches, M.build_grid

    def scan(u_list, px, g, pit0, pit1_, nd, contracts, lname):
        f, rt = real_scan(u_list, px, g, pit0, pit1_, nd, contracts, lname)
        if f is not None: cap['px'][(int(f['u']), lname)] = float(px)
        return f, rt

    def grid(*a, **k):
        cap['g'] = real_grid(*a, **k); return cap['g']
    saved = (M.SC, M.scan_touches, M.build_grid)
    try:
        M.SC, M.scan_touches, M.build_grid = sc, scan, grid
        rows, dates, adr20, sp, counts = M.first_touches(SIROOT, d0, rep, d1, ts_lo, ts_hi or pd.Timestamp('2100-01-01', tz='UTC'), True)
    finally: M.SC, M.scan_touches, M.build_grid = saved
    rmap = pd.read_parquet(f'{sc}/roll_{SIROOT}.parquet', columns=['trade_date', 'contract']).set_index('trade_date')['contract']
    return rows, dates, [rmap[dt] for dt in dates], cap['g'], cap['px'], sp, counts


def gold_forward(path=GOLD_LOG, levels_path=GOLD_LEVELS):
    """Gold's own forward log: ({date: set of sides of its FRESH-level trades}, last session gold's log reaches or None)."""
    try:
        G = pd.read_parquet(path); through = pd.Timestamp(json.load(open(levels_path))['through'])
    except (OSError, ValueError, KeyError): return {}, None
    G = G[G.fresh.astype(bool)]
    return {pd.Timestamp(d): set(int(s) for s in g.side) for d, g in G.groupby('date')}, through


def gold_join(date, silver_side, gsides, gthrough):
    """(gold_same_day, gold_side): 'true' = gold has a fresh-level trade that day with silver's side; 'false' = none or only the other side; 'unknown' = gold's log does not reach the day."""
    if gthrough is None or pd.Timestamp(date) > gthrough: return 'unknown', np.nan
    s = gsides.get(pd.Timestamp(date), set())
    return ('true' if silver_side in s else 'false'), (float((1 if 1 in s else 0) + (-1 if -1 in s else 0)) if s else np.nan)


def rows_to_log(rows, dates, contracts, P, px, sp, pit1_, gsides, gthrough, forward_from=FORWARD_FROM, sha=''):
    """stage H's first-touch rows -> log rows (with the move: long when met from below). Sessions before forward_from keep date, level and fresh flag only (no price, no dollars)."""
    out = []
    for z in (rows.itertuples(index=False) if len(rows) else []):
        u, k, s = int(z.u), int(z.k), int(z.s); dt = dates[u]; e, x = float(P[u, k]), float(P[u, pit1_ - 1]); pts = s * (x - e)
        assert abs(pts + float(z.rej_close)) < 1e-6, "the with-the-move points do not equal stage H's own outcome"
        fwd, fresh = bool(dt >= forward_from), not bool(z.tbp); hh, mm = divmod((18 * 60 + k) % 1440, 60); gs, gsd = gold_join(dt, s, gsides, gthrough)
        row = dict(date=dt, contract=contracts[u], level=z.level, level_px=px[(u, z.level)], side=s, touch_et=f'{hh:02d}:{mm:02d}', fresh=fresh, forward=fwd, counted=fwd and fresh,
                   gold_same_day=gs, gold_side=gsd, rule_sha=sha)
        row.update(dict(entry=e, exit=x, pts=pts, gross_usd=pts * sp['usd'], net_usd=pts * sp['usd'] - sp['cost']) if fwd else dict(entry=np.nan, exit=np.nan, pts=np.nan, gross_usd=np.nan, net_usd=np.nan))
        out.append(row)
    return pd.DataFrame(out, columns=COLS).sort_values(['date', 'touch_et', 'level']).reset_index(drop=True) if out else pd.DataFrame(columns=COLS)


def merge_frozen(old, new):
    """Rows already stored (key date, contract, level) are never rewritten except the gold_same_day / gold_side annotation, which may move from 'unknown' once gold's log reaches the day."""
    if not len(old): return new.reset_index(drop=True)
    key = lambda t: list(zip(pd.to_datetime(t.date), t.contract, t.level))  # noqa: E731
    have = set(key(old)); add = new[[k not in have for k in key(new)]]; old = old.copy(); nk = dict(zip(key(new), zip(new.gold_same_day, new.gold_side)))
    for i, k in enumerate(key(old)):
        if old.gold_same_day.iloc[i] == 'unknown' and k in nk: old.iloc[i, old.columns.get_loc('gold_same_day')], old.iloc[i, old.columns.get_loc('gold_side')] = nk[k]
    return (pd.concat([old, add], ignore_index=True) if len(add) else old).sort_values(['date', 'touch_et', 'level']).reset_index(drop=True)


def counts_block(log, bars_through=None):
    """Counts only (blind): counted trades, no mean, no sign, no dollars."""
    C = log[log.counted.astype(bool)] if len(log) else log
    return dict(n=int(len(C)), target=READ_AT, read_by=READ_BY, bars_through=bars_through, first=str(pd.Timestamp(C.date.min()).date()) if len(C) else None,
                read_done=os.path.exists(RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.silvermonth.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def read_log():
    return pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)


def log_stage():
    os.makedirs(OUT, exist_ok=True); b = build(); d1 = last_complete_session()
    rows, dates, contracts, g, px, sp, counts = study_touches(SAF.OUT, pd.Timestamp('2026-09-01'), MONTH_FROM, d1)
    assert sp['usd'] == 1000.0 and sp['cost'] == 11.60, f'dollars a point / cost are not the frozen ones: {sp}'
    gs, gt = gold_forward(); sha = rule_sha()
    new = rows_to_log(rows, dates, contracts, g['P'], px, sp, pit1(), gs, gt, FORWARD_FROM, sha)
    old = read_log(); T = merge_frozen(old, new); T.to_parquet(LOG)
    json.dump(dict(rule_sha=sha, through=str(d1.date()), forward_from=str(FORWARD_FROM.date()), store=b, groups=counts, gold_through=str(gt.date()) if gt is not None else None),
              open(LEVELS, 'w'), indent=1)
    json.dump(sorted(set(pd.to_datetime(T.date).dt.strftime('%Y-%m-%d'))), open(SESS, 'w'))
    blk = counts_block(T, str(d1.date())); write_counts(blk)
    print(f"through {d1.date()} | touches before the start {int((~T.forward.astype(bool)).sum())} | forward touches {int(T.forward.astype(bool).sum())} | monthly groups {counts}\ncounts: "
          + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'updated'})}))


def show():
    T = read_log(); J = json.load(open(LEVELS)) if os.path.exists(LEVELS) else {}
    print(f"silver monthly levels, paper watch log | through {J.get('through')} | counted from {J.get('forward_from')} | not a test")
    for z in T[T.forward.astype(bool)].itertuples(index=False):
        print(f"  {pd.Timestamp(z.date).date()} {z.level:4s} {'long ' if z.side == 1 else 'short'} at {z.touch_et} in {z.entry:.3f} out {z.exit:.3f} {z.net_usd:+.0f} dollars on one SIL | gold same day: {z.gold_same_day}"
              + ('' if z.fresh else '  [level already traded: described only]'))
    C = T[T.counted.astype(bool)]; print(f"counted (fresh level): {len(C)} trades" + (f", {C.net_usd.sum():+.0f} dollars" if len(C) else '') + f" | history: +31.16 a trade on 219 (2011-07..2025-05-16)")


def read_gate(n, today, done=False):
    if done: return 'the one read is already done'
    return None if (n >= READ_AT or str(today) >= READ_BY) else f'{n} counted trades so far; the read is at {READ_AT} or on {READ_BY}'


def read_stats(C):
    d = C.sort_values(['date', 'touch_et']); x = d.groupby('date').net_usd.sum().to_numpy(float); p = QV.stationary_boot_p(x); m = float(d.net_usd.mean())
    return dict(n=int(len(d)), days=int(len(x)), mean_net_trade=m, p_one_boot_day_sums=p, with_gold_same_day=float(d[d.gold_same_day == 'true'].net_usd.mean()) if (d.gold_same_day == 'true').any() else None,
                n_with_gold=int((d.gold_same_day == 'true').sum()), alone=float(d[d.gold_same_day == 'false'].net_usd.mean()) if (d.gold_same_day == 'false').any() else None,
                n_alone=int((d.gold_same_day == 'false').sum()), verdict='PASS' if m > 0 and p <= 0.10 else 'NEGATIVE')


def read_stage():
    T = read_log(); C = T[T.counted.astype(bool)].sort_values(['date', 'touch_et', 'level']).head(READ_AT)
    why = read_gate(len(C), datetime.date.today().isoformat(), os.path.exists(RESULT))
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())
    else:
        lid = log_look(dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM.date()}.. SI 1-min bars, the first {READ_AT} counted fresh-level trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=SCRIPT,
                            prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read', label="The one forward read of gold's fresh monthly level rule on silver: mean net per trade above zero, one-sided bootstrap p <= 0.10",
                            notes={'rule_sha': rule_sha(), 'n_at_read': len(C)}))
        assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    res = dict(look=lid, rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), **read_stats(C)); json.dump(res, open(RESULT, 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))
    write_counts(counts_block(T))


def parity(month):
    """Study-store month through THIS log's computation vs trades_SI.parquet (a month inside the counted study window only; never the held-back one)."""
    m0 = pd.Timestamp(month + '-01'); m1 = m0 + pd.offsets.MonthEnd(0)
    assert pd.Timestamp('2011-07-01') <= m0 and m1 <= M.MAIN_END, 'parity only on months inside the study window (the held-back months are never read)'
    rows, dates, contracts, g, px, sp, _ = study_touches(M.SC, m0 - pd.Timedelta(days=100), m0, m1, None, M.MAIN_TS_HI)
    T = rows_to_log(rows, dates, contracts, g['P'], px, sp, pit1(), {}, None, forward_from=m0)
    S = pd.read_parquet(STUDY_TRADES); S = S[(S.date >= m0) & (S.date <= m1)].sort_values(['date', 'k', 'level']).reset_index(drop=True)
    T = T.assign(k=[(int(a[:2]) * 60 + int(a[3:]) - 18 * 60) % 1440 for a in T.touch_et]).sort_values(['date', 'k', 'level']).reset_index(drop=True)
    same = (len(S) == len(T) and (T.date.to_numpy() == S.date.to_numpy()).all() and (T.level.to_numpy() == S.level.to_numpy()).all() and (T.side.to_numpy() == S.side.to_numpy()).all()
            and (T.fresh.to_numpy() == S.fresh.to_numpy()).all() and (T.k.to_numpy() == S.k.to_numpy()).all() and np.allclose(T.pts, S.pts, atol=1e-9) and np.allclose(T.gross_usd, S.gross, atol=1e-6)
            and np.allclose(T.net_usd, S.net, atol=1e-6))
    print(f'parity {month}: log {len(T)} rows, study {len(S)} rows, row for row equal: {same}'); print(T[['date', 'level', 'level_px', 'side', 'touch_et', 'entry', 'exit', 'pts', 'net_usd', 'fresh']].to_string())
    sys.exit(0 if same else 1)


def selftest():
    ok = []

    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sp = dict(usd=1000.0, cost=11.60, tick=0.005); dates = pd.DatetimeIndex(['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17']); con = ['SIH27'] * 4
    P = np.full((4, 1380), 30.0); p1 = 1165; k = 900; P[1, k], P[1, p1 - 1] = 30.5, 31.0; P[2, k], P[2, p1 - 1] = 31.0, 30.2; P[3, k], P[3, p1 - 1] = 30.0, 30.3
    px = {(0, 'MP'): 30.0, (1, 'MR1'): 30.5, (2, 'MS1'): 31.0, (3, 'PMH'): 30.0}
    rows = pd.DataFrame([dict(u=0, level='MP', k=k, s=1, tbp=False, rej_close=-(P[0, p1 - 1] - P[0, k])), dict(u=1, level='MR1', k=k, s=1, tbp=False, rej_close=-(31.0 - 30.5)),
                         dict(u=2, level='MS1', k=k, s=-1, tbp=False, rej_close=-(-1) * (30.2 - 31.0)), dict(u=3, level='PMH', k=k, s=1, tbp=True, rej_close=-(30.3 - 30.0))])
    gs = {pd.Timestamp('2026-12-15'): {1}, pd.Timestamp('2026-12-16'): {1}}; gt = pd.Timestamp('2026-12-16')
    T = rows_to_log(rows, dates, con, P, px, sp, p1, gs, gt, forward_from=pd.Timestamp('2026-12-15'), sha='sha'); a, b, c, d = (T.iloc[i] for i in range(4))
    chk('nothing is counted before FORWARD_FROM: no price, no dollars, not counted', bool(np.isnan(a.entry) and np.isnan(a.net_usd) and not a.forward and not a.counted))
    chk('long from below: entry 30.5, exit 31.0 = +0.5 pt = +500 gross, +488.40 net (cost 11.60), counted', bool(abs(b.pts - 0.5) < 1e-9 and abs(b.gross_usd - 500) < 1e-9 and abs(b.net_usd - 488.4) < 1e-9 and b.counted and b.side == 1 and b.entry == 30.5 and b.exit == 31.0))
    chk('short from above: +0.8 pt = +800 gross, +788.40 net', bool(abs(c.pts - 0.8) < 1e-9 and abs(c.net_usd - 788.4) < 1e-9 and c.side == -1))
    chk('a level already traded this month is logged but not counted (fresh False)', bool(d.forward and not d.fresh and not d.counted))
    chk('the touch clock is 18:00 + the minute index (minute 900 = 09:00)', b.touch_et == '09:00')
    chk('gold_same_day: gold long on a silver long = true (gold_side +1); gold long on a silver short = false; gold log not reaching the day = unknown',
        b.gold_same_day == 'true' and b.gold_side == 1 and c.gold_same_day == 'false' and d.gold_same_day == 'unknown' and np.isnan(d.gold_side))
    chk('a day gold has no fresh trade is false with no side; both gold sides on one day give gold_side 0', gold_join('2026-12-10', 1, {}, pd.Timestamp('2026-12-16')) [0] == 'false'
        and gold_join('2026-12-15', 1, {pd.Timestamp('2026-12-15'): {1, -1}}, pd.Timestamp('2026-12-16')) == ('true', 0.0))
    chk('no rows gives an empty log with the same columns', list(rows_to_log(pd.DataFrame(), dates, con, P, px, sp, p1, {}, None).columns) == COLS)
    bad = None
    try: rows_to_log(pd.DataFrame([dict(u=1, level='MP', k=k, s=1, tbp=False, rej_close=0.0)]), dates, con, P, {(1, 'MP'): 30.5}, sp, p1, {}, None)
    except AssertionError as e: bad = str(e)
    chk("a wrong outcome sign is refused (the log must equal stage H's own outcome)", bad is not None)
    old = T.copy(); new = T.copy(); new.loc[3, 'gold_same_day'] = 'false'; new.loc[1, 'entry'] = 99.0; new = pd.concat([new, new.iloc[[1]].assign(level='MR2', date=pd.Timestamp('2026-12-17'))], ignore_index=True)
    M2 = merge_frozen(old, new)
    chk("a stored row is never rewritten (entry stays), 'unknown' gold annotation updates, a new key is added", len(M2) == 5 and M2[(M2.level == 'MR1')].entry.iloc[0] == 30.5 and M2[(M2.level == 'PMH')].gold_same_day.iloc[0] == 'false')
    blk = counts_block(T, '2026-12-17'); bd = False
    try: write_counts(dict(blk, mean=1.0), path=os.devnull)
    except AssertionError: bd = True
    chk('blind counts: only count keys, n = counted trades only (2 forward fresh; not the pre-start or the already-traded row)', set(blk) == COUNT_KEYS and blk['n'] == 2 and bd and blk['first'] == '2026-12-15')
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, 'selftest_counts.json'); json.dump({'other': {'a': 1}, KEY: {'n': 1}}, open(tmp, 'w')); write_counts(blk, tmp); cur = json.load(open(tmp)); os.remove(tmp)
    chk('write_counts merges only its own key into the current file (cv-130)', cur['other'] == {'a': 1} and cur[KEY]['n'] == 2)
    chk('the read gate: refused at 39 before the deadline, allowed at 40 or on 2028-12-15, a second read refused', read_gate(39, '2028-12-14') and read_gate(40, '2027-01-01') is None and read_gate(1, '2028-12-15') is None and read_gate(50, '2028-12-15', True))
    chk("silver's frozen constants come from stage_m_si (usd 1000, cost 11.60, tick 0.005, pit 08:25-13:25 -> minute offsets 865..1165)", SI.SI_SPEC['usd'] == 1000.0 and SI.SI_SPEC['cost'] == 11.60 and SI.SI_SPEC['tick'] == 0.005 and M.pit_and_settle('SI') == (865, 1165, 1165))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'build': lambda: print(json.dumps(build())), 'log': log_stage, 'show': show, 'read': read_stage,
     'counts': lambda: print(json.dumps(counts_block(read_log()), indent=1)), 'parity': lambda: parity(sys.argv[2])}.get(st, lambda: sys.exit(__doc__))()
