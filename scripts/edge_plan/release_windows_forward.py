#!/usr/bin/env python3
"""Rows 594 / 595: FORWARD paper log of every report-window trial cell (PAPER ONLY: no order, no setup row, nothing live reads it). The 107 cells (92 of row 595 look 1600 + 15 ISM_M / ISM_S of row 596 look 1602), their direction and their CHECK figures are the
frozen lists scripts/edge_plan/data/release_windows_trial_cells_20261215.json and release_ism_trial_cells_20261215.json; this script reads only those files, never result.json.
Window arithmetic is release_windows.window_values() unchanged (signal, entry open, exit close, ADR20; hr-022); costs release_grid.SPECS (one micro, ZN a full contract); date, bar-source and merge helpers are
release_book_forward's. Side: LONG / SHORT take +1 / -1; WITH / AGAINST take the sign of the signal (the window's own first move) or its opposite; a zero signal is no trade (status NO_TRADE).
FORWARD ONLY: report dates 2026-12-16 or later (asserted). Row status: OK | NO_TRADE (zero signal) | NO_DATA (a needed price is missing on a finished window) are FROZEN at first insert and never rewritten;
PENDING (the exit clock, plus a grace, is not yet reached; NEXT_DAY waits for the next session) and STALE_SOURCE (the exit clock passed but the bar store stops short of it) are provisional and re-evaluated each run.
A cell whose report has no forward date on file is NO_DATA at cell level (no row; dates are never guessed); a market whose bars cannot be had is NO_SOURCE (no row).
Every row also records four fields for the read (recorded, never gated on; release_book_forward.volume_fields): n_at_clock (reports on file sharing the date and clock; 1 = standalone), es_ratio and own_ratio (release-minute volume
ratio of ES and of the cell's own market, release_grid.vol_tables) and es_screen (es_ratio above the study's ordinary-day ES q90, clock.json). `read` splits every cell by them.
Stages (from the repo root; `set -a; . ./.env; set +a` first for dates / log; one job at a time):
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_windows_forward.py <stage>
  selftest  synthetic only    dates  forward report dates per cell (dates only)    log  nightly: blind counts -> public/forward_shadow_counts.json key reportWindowsPaper
  read      the ONE forward read: refused before 2027-06-30 unless --force (log the FORWARD research look first; this script does not)"""
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'stat_model')): sys.path.insert(0, _p)
import release_grid as RG  # noqa: E402   SPECS, CLOCK, offsets, adr20, Bars, to_utc, mk_bars, db_events (hr-022)
import release_windows as RW  # noqa: E402   window_values(), neighbours(), WINDOWS_ALL
import release_book_forward as RBF  # noqa: E402   load_cal / wk / _read_store / loaders / NoSource / write_counts pattern / the volume fields (n_at_clock, es_ratio, own_ratio, es_screen)
import release_ism  # noqa: E402,F401   importing it registers ISM_M / ISM_S (10:00) in release_grid.CLOCK (rows 596 cells)
import release_more  # noqa: E402,F401   registers FOMC_MIN (14:00) / PHILLY (08:30) / CONFBOARD in release_grid.CLOCK (row 602 cells)

ET = RG.ET; MIN = RG.MIN; NoSource = RBF.NoSource
FORWARD_FROM, READ_BY, KEY = RBF.FORWARD_FROM, RBF.READ_BY, 'reportWindowsPaper'
GRACE = pd.Timedelta(minutes=30)               # an exit clock is PENDING until this long after it; later and the store still short of it = STALE_SOURCE
MAX_GAP_DAYS = 4                               # a prior / next session more than 4 calendar days away is a hole in the store, not a session (NO_DATA)
CELLS_JSON = os.path.join(HERE, 'data', 'release_windows_trial_cells_20261215.json'); ISM_CELLS_JSON = os.path.join(HERE, 'data', 'release_ism_trial_cells_20261215.json')   # row 595 (92 cells) + row 596 ISM (15 cells)
OVN_CELLS_JSON = os.path.join(HERE, 'data', 'release_overnight_trial_cells_20261215.json')   # row 601 OVERNIGHT (22 cells; window_values' OVERNIGHT key)
MORE_CELLS_JSON = os.path.join(HERE, 'data', 'release_more_trial_cells_20261215.json')   # row 602 FOMC minutes / Philly Fed (17 cells; dates by rule in release_dates_forward.csv)
CELL_FILES = (CELLS_JSON, ISM_CELLS_JSON, OVN_CELLS_JSON, MORE_CELLS_JSON)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_windows_forward'); ROWS = os.path.join(OUT, 'rows.parquet')
COUNTS = RBF.COUNTS
TERMINAL = ('OK', 'NO_TRADE', 'NO_DATA'); PROVISIONAL = ('PENDING', 'STALE_SOURCE')
COLS = ['key', 'report', 'root', 'window', 'date', 'dir', 'signal', 'side', 'entry', 'exit_px', 'adr', 'points', 'usd', 'cost', 'contract', 'status', 'exit_at', 'rule_sha', 'logged_at', 'n_at_clock', 'es_ratio', 'own_ratio', 'es_screen']
JY_DIR = os.path.join(OUT, 'jy_forward'); JY_BARS = os.path.join(JY_DIR, 'bars_1m'); JY_STORE = os.path.join(JY_DIR, 'stitched_1m_6J.parquet'); JY_LOCK = os.path.join(JY_DIR, '.build.lock')
JY_FIRST, JY_FROM = (2026, 9), pd.Timestamp('2026-09-01')   # 6JU26 and later, the latch from 2026-09-01 (as the silver / gold forward builds)


def load_cells(paths=CELL_FILES):
    """The frozen cells of every file in `paths` (row 595 and row 596), in file order; never result.json."""
    return [dict(c) for p in ([paths] if isinstance(paths, str) else paths) for c in json.load(open(p))['cells']]


def rule_sha():
    h = hashlib.sha256()
    for p in ('scripts/edge_plan/release_windows_forward.py', 'scripts/edge_plan/release_windows.py', 'scripts/edge_plan/release_grid.py', 'scripts/edge_plan/release_book_forward.py', *CELL_FILES):
        h.update(open(p if os.path.isabs(p) else os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def now_et(): return pd.Timestamp.now(tz=ET)


def side_of(direction, sig):
    """+1 long / -1 short / 0 no trade. LONG and WITH follow the signal's sign (unconditional windows have signal +1); SHORT and AGAINST take the opposite; a zero or missing signal is no trade."""
    if not np.isfinite(sig) or sig == 0: return 0
    s = int(np.sign(sig)); return s if direction in ('LONG', 'WITH') else -s


# ----------------------------------------------------------------------------------------------------------------------- calendars
def load_cal(db=None):
    """report -> dict(dates, src, err, clock). release_book_forward.load_cal: NFP / PPI / CLAIMS, every report of release_dates_forward.csv (GDP, RETAIL, JOLTS, UMICH, HOUSING, NEWHOME, FACTORY, INDPRO, PCE from the official schedules,
    ISM_M / ISM_S by ISM's rule; ADP: none on file), plus CPI and FOMC (event_calendar FOMC_DECISION) from the same table read. A report absent here or with no dates = NO_DATA, never guessed."""
    err = None
    if db is None:
        try: db = RG.db_events()
        except SystemExit: db, err = pd.DataFrame(dict(event_date=pd.to_datetime([]), event_type=[])), 'event_calendar could not be read'
    cal = RBF.load_cal(db=db)
    for rep, et in (('CPI', 'CPI'), ('FOMC', 'FOMC_DECISION')):
        cal[rep] = dict(dates=RBF.wk(db.event_date[db.event_type == et]), src=f'event_calendar table (event_type {et})', err=err, clock=RG.CLOCK[rep])
    if err: cal['NFP']['err'] = err
    return cal


def cell_cal_status(cal, rep):
    c = cal.get(rep)
    if c is None: return 'NO_DATA'
    if c['err']: return 'NO_SOURCE_CALENDAR'
    return 'OK' if c['dates'] else 'NO_DATA'


# ----------------------------------------------------------------------------------------------------------------------- bar sources (release_book_forward's, plus 6J and CL)
def load_jy(root):
    """6J: the forward Sierra-tick store built here (contracts from 6JU26, stitched with roll.py like the silver / gold forward builds), under its own lock. NoSource when it cannot be built."""
    try:
        import fcntl, glob  # noqa: E401
        import ingest_scid as ISCID, roll as ROLL  # noqa: E401
        sierra = os.environ.get('GOLD_SCID_DIR', '/mnt/c/SierraChart-DTC/Data'); os.makedirs(JY_BARS, exist_ok=True); files = []
        for p in glob.glob(f'{sierra}/6J*.scid'):
            m = re.fullmatch(r'6J([FGHJKMNQUVXZ])(\d\d)\.scid', os.path.basename(p))
            if m and (2000 + int(m.group(2)), ROLL.MONTH_CODE[m.group(1)]) >= JY_FIRST: files.append(p)
        if not files: raise NoSource('no 6J contract file')
        files.sort(key=lambda p: ROLL.expiry_key(os.path.basename(p)[:-5], '6J'))
        with open(JY_LOCK, 'w') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX); saved = (ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root); real = ROLL.load_root
            try:
                ISCID.MIN_FILE_AGE_S = 0; st = [ISCID.ingest(p, JY_BARS, True) for p in files]
                if [s for s in st if s.get('status') != 'OK']: raise NoSource('a 6J contract file did not convert')
                ROLL.BARS, ROLL.OUT = JY_BARS, JY_DIR; ROLL.load_root = lambda r: (lambda x: x[x.trade_date >= JY_FROM])(real(r)); ROLL.build('6J', True)
            finally: ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root = saved
        return RBF._read_store(JY_STORE)
    except NoSource: raise
    except (ImportError, AssertionError, OSError, ValueError, KeyError, SystemExit) as e: raise NoSource(f'6J store did not build: {type(e).__name__}')


def load_cl(root):
    """CL: the forward crude store crude_api_forward.build_bars() builds (its own lock and Sierra reader), then read."""
    try:
        import crude_api_forward as CAF
        CAF.build_bars(); return RBF._read_store(CAF.STITCH)
    except NoSource: raise
    except (ImportError, AssertionError, OSError, ValueError, KeyError, SystemExit) as e: raise NoSource(f'CL store did not build: {type(e).__name__}')


LOADERS = dict(RBF.LOADERS, **{'6J': load_jy, 'CL': load_cl})


class Ctx(RBF.Ctx):
    """Lazy bar access (a market with nothing due is never loaded); prep() = (bars, ADR20 series, Bars view, weekday sessions, last bar start); vt() / es_q90() (release-minute volume ratios) are release_book_forward's. Tests inject synthetic bars."""
    def __init__(self, bars=None): super().__init__(bars); self._p = {}
    def bars(self, root):
        if root not in self._b: self._b[root] = LOADERS[root](root)
        return self._b[root]
    def prep(self, root):
        if root not in self._p:
            df = self.bars(root)
            if not len(df): raise NoSource(root)
            sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]
            self._p[root] = (df, RG.adr20(df), RG.Bars(df), sess, pd.Timestamp(df.index.max()))
        return self._p[root]


# ----------------------------------------------------------------------------------------------------------------------- one cell, one day
def wall(day, minutes):
    """UTC instant of New York wall minute `minutes` after midnight on `day` (NaT-safe)."""
    return pd.NaT if pd.isna(day) else RG.to_utc(pd.DatetimeIndex([day]), '00:00', minutes)[0]


def exit_instant(window, day, clock, prev, nxt):
    """The instant (UTC) the window's exit price is known: window_values' exit minute (price_at(t) = close of the bar that started at t - 1 min)."""
    c = RW.mins(clock); o5, o1, o2 = RG.offsets(clock)
    return {'DAY_BEFORE': lambda: wall(prev, 955), 'PRE_2H': lambda: wall(day, c - 5), 'DURING': lambda: wall(day, c + 5), 'UNWIND': lambda: wall(day, c + 60),
            'REST_OF_DAY': lambda: wall(day, 955), 'NEXT_DAY': lambda: wall(nxt, 955), 'AFTER_1H': lambda: wall(day, c + o1), 'AFTER_2H': lambda: wall(day, c + o2)}[window]()


def eval_cell_days(cell, prep, days, now, sha, stamp):
    """One row per report date in `days` (DatetimeIndex, all >= FORWARD_FROM)."""
    df, A, B, sess, last = prep; rep, root, w, d = cell['report'], cell['root'], cell['window'], cell['dir']; clock = RG.CLOCK[rep]
    sp, cost, con = RG.SPECS[root]['usd'], RG.SPECS[root]['cost'], RG.SPECS[root]['c']
    sig, en, ex, adr = (np.asarray(v, float) for v in RW.window_values(B, A, sess, clock, days)[w]); prev, nxt = RW.neighbours(sess, days); rows = []
    for i, day in enumerate(days):
        e = exit_instant(w, day, clock, prev[i], nxt[i]); base = dict(key=cell['key'], report=rep, root=root, window=w, date=day, dir=d, signal=np.nan, side=0, entry=np.nan, exit_px=np.nan, adr=np.nan,
                                                                   points=np.nan, usd=np.nan, cost=cost, contract=con, status='', exit_at=None, rule_sha=sha, logged_at=stamp)
        if w == 'NEXT_DAY' and pd.isna(nxt[i]):   # no next session in the store yet: nominal exit = 15:55 of the next weekday (a holiday resolves on a later run)
            nom = wall(day + pd.offsets.BDay(1), 955); rows.append(dict(base, status='PENDING' if now < nom + GRACE else 'STALE_SOURCE', exit_at=str(nom))); continue
        if pd.isna(e): rows.append(dict(base, status='NO_DATA')); continue                     # no prior session in the store
        base['exit_at'] = str(e)
        if (w == 'DAY_BEFORE' and (day - prev[i]).days > MAX_GAP_DAYS) or (w == 'NEXT_DAY' and (nxt[i] - day).days > MAX_GAP_DAYS): rows.append(dict(base, status='NO_DATA')); continue
        if now < e + GRACE: rows.append(dict(base, status='PENDING')); continue
        if last < e - pd.Timedelta(minutes=1): rows.append(dict(base, status='STALE_SOURCE')); continue
        vals = (sig[i], en[i], ex[i], adr[i])
        if not all(np.isfinite(v) for v in vals): rows.append(dict(base, status='NO_DATA')); continue
        s = side_of(d, sig[i]); base.update(signal=float(sig[i]), entry=float(en[i]), exit_px=float(ex[i]), adr=float(adr[i]))
        if s == 0: rows.append(dict(base, status='NO_TRADE')); continue
        pts = s * (ex[i] - en[i]); rows.append(dict(base, status='OK', side=s, points=float(pts), usd=float(pts * sp - cost)))
    return rows


def frame(recs):
    f = pd.DataFrame(recs, columns=COLS)
    if len(f): f['date'] = pd.to_datetime(f.date)
    return RBF.vol_dtypes(f)


def run_cell(cell, ctx, have, cal, sha, now, stamp=''):
    """-> (rows df, info). Due = report dates from 2026-12-16 up to today (ET) that are not already frozen; a market with nothing due is not loaded."""
    rep = cell['report']; cs = cell_cal_status(cal, rep); allf = sorted(x for x in cal.get(rep, {}).get('dates', ()) if x >= FORWARD_FROM)
    info = dict(report=rep, root=cell['root'], window=cell['window'], status=cs, dates_known=len(allf))
    if cs != 'OK': return frame([]), info
    due = [x for x in allf if (cell['key'], str(x.date())) not in have and x.date() <= now.date()]
    if not due: return frame([]), dict(info, note='nothing due yet')
    try: prep = ctx.prep(cell['root'])
    except NoSource: return frame([]), dict(info, status='NO_SOURCE')
    rows = RBF.with_volume_fields(frame(eval_cell_days(cell, prep, pd.DatetimeIndex(due), now, sha, stamp)), ctx, rep, cell['root'], cal, daycol='date')   # recorded, never gated on
    return rows, dict(info, bars_through=str(prep[4])[:16], due=len(due))


def merge(old, new, floor=FORWARD_FROM):
    """Pure: a stored TERMINAL (cell, date) is never rewritten; a provisional one is replaced when its status changed, else kept. Refuses a report date before the forward start. -> (rows, n added/changed)."""
    assert all(pd.Timestamp(x) >= floor for x in new.date), 'refused: a report date before the forward start'
    if not len(new): return old, 0
    cur = {(r.key, str(r.date.date())): r.status for r in old.itertuples()} if len(old) else {}
    keep = [(r.key, str(r.date.date())) for r in new.itertuples() if cur.get((r.key, str(r.date.date()))) not in TERMINAL and cur.get((r.key, str(r.date.date()))) != r.status]
    add = new[[(r.key, str(r.date.date())) in set(keep) for r in new.itertuples()]]
    if not len(add): return old, 0
    drop = set(keep); old2 = old[[(r.key, str(r.date.date())) not in drop for r in old.itertuples()]] if len(old) else old
    return pd.concat([old2, add], ignore_index=True).sort_values(['key', 'date']).reset_index(drop=True), len(add)


def counts_block(cells, rows, infos, now):
    out = {}
    for c in cells:
        r = rows[rows.key == c['key']] if len(rows) else rows; st = r.status.value_counts().to_dict() if len(r) else {}
        out[c['key']] = dict(report=c['report'], root=c['root'], window=c['window'], status=infos.get(c['key'], {}).get('status', 'UNKNOWN'), ok=int(st.get('OK', 0)),
                             pending=int(st.get('PENDING', 0)), stale=int(st.get('STALE_SOURCE', 0)), no_data=int(st.get('NO_DATA', 0)), no_trade=int(st.get('NO_TRADE', 0)),
                             last_date=str(r.date.max().date()) if len(r) else None)
    return dict(since=str(FORWARD_FROM.date()), read_by=str(READ_BY.date()), cells=out, n_cells=len(cells), cells_with_dates=sum(1 for v in infos.values() if v.get('dates_known')),
                ok_rows=int(sum(v['ok'] for v in out.values())), read_done=False, updated=now.strftime('%Y-%m-%dT%H:%M:%S'))


def write_counts(b, path=COUNTS):
    """Merge only this script's own key into the CURRENT file (cv-130), atomic replace."""
    cur = json.load(open(path)) if os.path.exists(path) else {}; cur[KEY] = b; tmp = f'{path}.rwf.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=2); os.replace(tmp, path)


def log_stage(ctx=None, out=OUT, counts=COUNTS, cal=None, now=None, cells=None, quiet=False):
    ctx = ctx or Ctx(); now = now if now is not None else now_et(); os.makedirs(out, exist_ok=True); cal = cal or load_cal(); sha = rule_sha(); cells = cells or load_cells()
    rp = os.path.join(out, 'rows.parquet'); allrows = RBF.ensure_cols(pd.read_parquet(rp), COLS) if os.path.exists(rp) else frame([]); stamp = now.strftime('%Y-%m-%dT%H:%M:%S'); infos, tally = {}, {}
    for cell in cells:
        have = {(r.key, str(r.date.date())) for r in allrows.itertuples() if r.status in TERMINAL} if len(allrows) else set()
        try: new, info = run_cell(cell, ctx, have, cal, sha, now, stamp)
        except Exception as e: new, info = frame([]), dict(report=cell['report'], root=cell['root'], window=cell['window'], status=f'ERROR:{type(e).__name__}', dates_known=0)   # only the exception TYPE is kept
        allrows, n = merge(allrows, new); infos[cell['key']] = info
        t = tally.setdefault((info['status'], cell['root']), [0, 0]); t[0] += 1; t[1] += n
    allrows.to_parquet(rp); json.dump(infos, open(os.path.join(out, 'status.json'), 'w'), indent=1)
    b = counts_block(cells, allrows, infos, now); write_counts(b, counts)
    if not quiet:
        by = {}
        for c in cells: by.setdefault(infos[c['key']]['status'], []).append(c['key'])
        print(f"cells {len(cells)}: " + '; '.join(f'{k} {len(v)}' for k, v in sorted(by.items())))
        st = allrows.status.value_counts().to_dict() if len(allrows) else {}
        print(f"rows on file {len(allrows)} " + str(st) + f" | OK rows {b['ok_rows']} | cells with dates {b['cells_with_dates']}; key {KEY} merged into {os.path.relpath(counts, ROOT) if counts.startswith(ROOT) else 'a test file'}")
        for k, v in sorted(by.items()):
            if k not in ('OK',): print(f'  {k}: ' + ', '.join(v[:6]) + (' ...' if len(v) > 6 else ''))
        for r, s in sorted({(i['root'], i['status']) for i in infos.values() if i['status'] in ('NO_SOURCE',)}): print(f'  no bar source for {r}')
    return allrows, infos


# ----------------------------------------------------------------------------------------------------------------------- dates / read
def dates_stage():
    cal = load_cal(); cells = load_cells(); print(f'forward report dates from {FORWARD_FROM.date()} (weekdays; a report with no date on file is NO_DATA, never guessed); {len(cells)} cells')
    reps = sorted({c['report'] for c in cells}, key=lambda r: (RG.REPORTS + ['ISM_M', 'ISM_S']).index(r))
    print(f'{"report":<8}{"clock":<7}{"cells":>6}  dates on file / by {READ_BY.date()}  first 4   source')
    tot_by = 0; tot_cells_dated = 0
    for r in reps:
        nc = sum(1 for c in cells if c['report'] == r); c = cal.get(r); ds = sorted(c['dates']) if c else []; upto = [x for x in ds if x <= READ_BY]
        st = cell_cal_status(cal, r); tot_by += nc * len(upto); tot_cells_dated += nc if st == 'OK' else 0
        print(f'{r:<8}{RG.CLOCK[r]:<7}{nc:>6}  {st:<10} {len(ds):>3} / {len(upto):>3}   {[str(x.date()) for x in ds[:4]]}   {c["src"] if c else "no forward date source on file"}')
    print(f'cells with a forward calendar: {tot_cells_dated} of {len(cells)}; cell x date rows through {READ_BY.date()}: {tot_by}')
    print('bar source per market (trade date of the last bar on file):')
    for root in sorted({c['root'] for c in cells}):
        p = {'NQ': 'scratch/quant/roll', 'ES': 'scratch/quant/roll', 'RTY': 'scratch/quant/roll', 'ZN': 'scratch/quant/roll', '6E': 'scratch/quant/roll', 'GC': 'scratch/gold_crude/forward/stitched_1m_GC.parquet',
             'SI': 'scratch/gold_crude/silver_auction_forward/stitched_1m_SI.parquet', 'CL': 'scratch/gold_crude/api_forward/stitched_1m_CL.parquet', '6J': 'built at log time from Sierra 6J*.scid (jy_forward)'}[root]
        f = os.path.join(ROOT, p, f'stitched_1m_{root}.parquet') if p.endswith('roll') else os.path.join(ROOT, p)
        last = str(pd.read_parquet(f, columns=['trade_date']).trade_date.max().date()) if os.path.exists(f) else 'not built yet'
        print(f'  {root:<4}{last:<14}{p}')


def read_stage(argv=()):
    today = now_et().normalize().tz_localize(None)
    if today < READ_BY and '--force' not in argv: sys.exit(f'refused: the forward read is due {READ_BY.date()} (today {today.date()}); --force to look early (log the FORWARD research look first)')
    if not os.path.exists(ROWS): sys.exit('no rows.parquet yet')
    R = RBF.ensure_cols(pd.read_parquet(ROWS), COLS); R = R[R.status == 'OK']; cells = load_cells(); print('reminder: log the FORWARD research look (hr-023) before relying on this read; this script does not.')
    print(f'{"cell":<24}{"dir":<8}{"n":>4}{"$/trade":>10}{"share +":>9}{"sum $":>10}   CHECK: t / $ / n')
    pooled = 0.0; npool = 0
    for c in cells:
        r = R[R.key == c['key']]; chk = f"{c['check_t']:.2f} / {c['usd_trade']:+.2f} / {c['n_check']}"
        if not len(r): print(f"{c['key']:<24}{c['dir']:<8}{0:>4}{'-':>10}{'-':>9}{'-':>10}   {chk}"); continue
        pooled += float(r.usd.sum()); npool += len(r)
        print(f"{c['key']:<24}{c['dir']:<8}{len(r):>4}{r.usd.mean():>10.2f}{(r.usd > 0).mean():>9.2f}{r.usd.sum():>10.2f}   {chk}")
        print('\n'.join(RBF.split_lines(r, 'usd')))
    print(f'pooled: {npool} trades, sum ${pooled:.2f}' + (f', ${pooled / npool:.2f} a trade' if npool else '') + f'. n under 20 per cell: say so (hr-008); dollars net of the cell cost; {len(cells)} cells = a multiple-looks list, not one test; the volume fields are recorded after the release minute and never gate a trade.')


# ----------------------------------------------------------------------------------------------------------------------- selftest (synthetic data only)
def mkstore(full, base=100.0):
    """25 weekday sessions ending at the last key of `full`; every session has a 09:00 bar of range 20 (ADR20 = 20 exactly); the days in `full` {day: over} also get flat bars 06:00-16:30 (bars stamped at their START)."""
    last = max(pd.Timestamp(k) for k in full); parts = []
    for p in pd.bdate_range(end=last, periods=25):
        k = p.strftime('%Y-%m-%d'); ov = {'09:00': (base, base + 10, base - 10, base)}
        if k in full: ov.update(full[k][0] if isinstance(full[k], tuple) else full[k]); parts.append(RG.mk_bars(k, base=base, over=ov, lo='06:00', hi=(full[k][1] if isinstance(full[k], tuple) else '16:30')))
        else: parts.append(RG.mk_bars(k, base=base, over=ov, only=['09:00']))
    return pd.concat(parts).sort_index()


class NoBars:
    def prep(self, root): raise AssertionError('a source was loaded although nothing was due')


class Gone:
    def prep(self, root): raise NoSource(root)


def selftest():
    ok = []; tmp = tempfile.mkdtemp(); sha = 'abc123abc123'; NOW = pd.Timestamp('2027-02-01 20:00', tz=ET)
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    cl = lambda a, b, e=1e-9: abs(a - b) < e   # noqa: E731
    C = lambda w, d, rep='CPI', root='NQ': dict(key=f'{rep}/{root}/{w}', report=rep, root=root, window=w, dir=d)   # noqa: E731
    def one(cell, store, day, now=NOW):
        r = eval_cell_days(cell, Ctx(bars={cell['root']: store}).prep(cell['root']), pd.DatetimeIndex([day]), now, sha, '')[0]; return pd.Series(r)
    # (1) the frozen cell file
    cells = load_cells(); keys = [c['key'] for c in cells]
    chk('1 cell files: 92 (row 595) + 15 ISM (row 596) + 22 OVERNIGHT (row 601) + 17 row 602 = 146 unique cells; keys = report/root/window; every window, report, root known; direction fits the window family (LONG/SHORT for DAY_BEFORE and PRE_2H, WITH/AGAINST else)',
        len(cells) == 146 and len(set(keys)) == 146 and len(load_cells(MORE_CELLS_JSON)) == 17 and len(load_cells(CELLS_JSON)) == 92 and len(load_cells(OVN_CELLS_JSON)) == 22 and sum(c['report'] in ('ISM_M', 'ISM_S') for c in load_cells(ISM_CELLS_JSON)) == 15 and RG.CLOCK['ISM_M'] == RG.CLOCK['ISM_S'] == '10:00' and all(c['key'] == f"{c['report']}/{c['root']}/{c['window']}" and c['window'] in RW.WINDOWS_ALL + ['OVERNIGHT'] and c['report'] in RG.CLOCK and c['root'] in RG.SPECS and c['root'] in LOADERS
        and c['dir'] in (('LONG', 'SHORT') if c['window'] in RW.UNCOND else ('WITH', 'AGAINST')) for c in cells))
    chk('1 cell file: every cell has CHECK figures (t, $ a trade, n) and a positive $ a trade (the trial rule)', all(np.isfinite([c['check_t'], c['usd_trade'], c['n_check']]).all() and c['usd_trade'] > 0 for c in cells))
    # (2) side from the signal sign
    chk('2 side_of: LONG +1, SHORT -1; WITH follows the signal sign, AGAINST opposes it; zero / NaN = 0',
        [side_of('LONG', 1.0), side_of('SHORT', 1.0), side_of('WITH', 3.0), side_of('WITH', -3.0), side_of('AGAINST', 3.0), side_of('AGAINST', -3.0), side_of('WITH', 0.0), side_of('AGAINST', float('nan'))] == [1, -1, 1, -1, -1, 1, 0, 0])
    # (3) DAY_BEFORE = the PRIOR session, 09:30 open to 15:55 price; decoys on the report day
    st = mkstore({'2027-01-11': {'09:30': (100.5,) * 4, '15:54': (101.5,) * 4}, '2027-01-12': {'09:30': (999.0,) * 4, '15:54': (888.0,) * 4}})
    L = one(C('DAY_BEFORE', 'LONG'), st, '2027-01-12'); S = one(C('DAY_BEFORE', 'SHORT'), st, '2027-01-12')
    chk('3 DAY_BEFORE LONG on Tue 01-12 trades Mon 01-11: entry 100.5, exit 101.5, +1.0 pt, net 1 x 2 - 4 = -2.00; the report-day decoys (999 / 888) never read', L.status == 'OK' and cl(L.entry, 100.5) and cl(L.exit_px, 101.5)
        and L.side == 1 and cl(L.points, 1.0) and cl(L.usd, -2.0) and cl(L.adr, 20.0) and L.exit_at.startswith('2027-01-11 20:55'))
    chk('3 DAY_BEFORE SHORT: side -1, -1.0 pt, net -1 x 2 - 4 = -6.00', S.status == 'OK' and S.side == -1 and cl(S.points, -1.0) and cl(S.usd, -6.0))
    G = one(C('DAY_BEFORE', 'LONG'), mkstore({'2027-01-12': {}}), '2027-01-12')
    chk('3 DAY_BEFORE with no prior full session in the store: no entry bar -> NO_DATA (terminal), never a guessed price', G.status == 'NO_DATA' and np.isnan(G.usd))
    # (4) PRE_2H: open 06:30, price at 08:25 (close of the 08:24 bar), 08:25 decoy
    P = one(C('PRE_2H', 'LONG'), mkstore({'2027-01-12': {'06:30': (100.0,) * 4, '08:24': (103.0,) * 4, '08:25': (555.0,) * 4}}), '2027-01-12')
    chk('4 PRE_2H LONG (clock 08:30): entry open 06:30 = 100, exit close of the 08:24 bar = 103, +3 pts, net 3 x 2 - 4 = 2.00; the 08:25 decoy never read', P.status == 'OK' and cl(P.entry, 100.0) and cl(P.exit_px, 103.0) and cl(P.usd, 2.0))
    # (5) DURING: WITH / AGAINST from the sign of the window's own signal (close 08:30 bar minus close 08:29 bar)
    up = {'08:29': (100.0,) * 4, '08:30': (100, 104, 100, 104.0), '08:31': (104.5,) * 4, '08:34': (106.0,) * 4}; dn = {'08:29': (100.0,) * 4, '08:30': (100, 100, 96, 96.0), '08:31': (96.5,) * 4, '08:34': (95.0,) * 4}
    Wu, Au = one(C('DURING', 'WITH'), mkstore({'2027-01-12': up}), '2027-01-12'), one(C('DURING', 'AGAINST'), mkstore({'2027-01-12': up}), '2027-01-12')
    Wd, Ad = one(C('DURING', 'WITH'), mkstore({'2027-01-12': dn}), '2027-01-12'), one(C('DURING', 'AGAINST'), mkstore({'2027-01-12': dn}), '2027-01-12')
    chk('5 DURING after an UP first move (signal +4): WITH long, +1.5 pt, net -1.00; AGAINST short, -1.5 pt, net -7.00', Wu.side == 1 and cl(Wu.signal, 4) and cl(Wu.points, 1.5) and cl(Wu.usd, -1.0) and Au.side == -1 and cl(Au.points, -1.5) and cl(Au.usd, -7.0))
    chk('5 DURING after a DOWN first move (signal -4): WITH short, +1.5 pt, net -1.00; AGAINST long, -1.5 pt, net -7.00', Wd.side == -1 and cl(Wd.signal, -4) and cl(Wd.points, 1.5) and cl(Wd.usd, -1.0) and Ad.side == 1 and cl(Ad.points, -1.5) and cl(Ad.usd, -7.0))
    Z = one(C('DURING', 'WITH'), mkstore({'2027-01-12': dict(up, **{'08:30': (100.0,) * 4})}), '2027-01-12')
    chk('5 zero signal = no trade: status NO_TRADE, side 0, NaN points and dollars (not an OK row)', Z.status == 'NO_TRADE' and Z.side == 0 and np.isnan(Z.usd) and np.isnan(Z.points))
    # (6) AFTER_1H exit = report clock + 60 (close of the 09:29 bar); FOMC 14:00 AFTER_2H exit 15:55
    A1 = one(C('AFTER_1H', 'WITH'), mkstore({'2027-01-12': {'08:29': (100.0,) * 4, '08:34': (103.0,) * 4, '08:35': (102.0,) * 4, '09:29': (101.0,) * 4, '09:30': (777.0,) * 4}}), '2027-01-12')
    chk('6 AFTER_1H: signal = close 08:34 (103) - close 08:29 (100) = +3 -> long; entry open 08:35 = 102; exit close 09:29 = 101: -1 pt, net -6.00; the 09:30 decoy never read', A1.status == 'OK' and A1.side == 1 and cl(A1.entry, 102) and cl(A1.exit_px, 101) and cl(A1.usd, -6.0))
    chk('6 exit instants: FOMC 14:00 AFTER_2H = 15:55 ET (115 min offset), CPI AFTER_2H = 10:30, NEXT_DAY = the next session 15:55', exit_instant('AFTER_2H', pd.Timestamp('2027-01-12'), '14:00', pd.NaT, pd.NaT) == wall(pd.Timestamp('2027-01-12'), 955)
        and exit_instant('AFTER_2H', pd.Timestamp('2027-01-12'), '08:30', pd.NaT, pd.NaT) == wall(pd.Timestamp('2027-01-12'), 630) and exit_instant('NEXT_DAY', pd.Timestamp('2027-01-08'), '08:30', pd.NaT, pd.Timestamp('2027-01-11')) == wall(pd.Timestamp('2027-01-11'), 955))
    # (7) NEXT_DAY: PENDING until the NEXT session closes; then the next session's open to its 15:55 price
    nd = {'2027-01-07': {'15:59': (100.0,) * 4}, '2027-01-08': {'15:59': (102.0,) * 4}}; cN = C('NEXT_DAY', 'AGAINST', 'RETAIL', 'ES')
    R1 = one(cN, mkstore(nd), '2027-01-08', pd.Timestamp('2027-01-08 17:00', tz=ET))
    chk('7 NEXT_DAY on a Friday report, store ends Friday, now Fri 17:00: PENDING (no row value)', R1.status == 'PENDING' and np.isnan(R1.usd))
    part = mkstore(dict(nd, **{'2027-01-11': ({'09:30': (103.0,) * 4}, '12:00')}))
    R2 = one(cN, part, '2027-01-08', pd.Timestamp('2027-01-11 12:00', tz=ET))
    chk('7 NEXT_DAY with the next session only half done (store to Mon 12:00, now Mon 12:00): still PENDING', R2.status == 'PENDING' and np.isnan(R2.usd))
    done = mkstore(dict(nd, **{'2027-01-11': {'09:30': (103.0,) * 4, '15:54': (104.0,) * 4}}))
    R3 = one(cN, done, '2027-01-08', pd.Timestamp('2027-01-11 17:00', tz=ET)); R3w = one(C('NEXT_DAY', 'WITH', 'RETAIL', 'ES'), done, '2027-01-08', pd.Timestamp('2027-01-11 17:00', tz=ET))
    chk('7 NEXT_DAY once Monday has closed: signal = Fri 16:00 (102) - Thu 16:00 (100) = +2; entry Mon 09:30 open 103, exit Mon 15:55 price 104; AGAINST short -1 pt, net -1 x 5 - 7 = -12.00; WITH long +1 pt, net -2.00',
        R3.status == 'OK' and cl(R3.signal, 2) and cl(R3.entry, 103) and cl(R3.exit_px, 104) and R3.side == -1 and cl(R3.usd, -12.0) and R3w.side == 1 and cl(R3w.usd, -2.0))
    # (8) pending grace, stale source, then recovery on a later run
    full = mkstore({'2027-01-12': up}); cD = C('DURING', 'WITH'); ex = wall(pd.Timestamp('2027-01-12'), 8 * 60 + 35)
    chk('8 PENDING inside the 30-minute grace after the exit clock, OK after it', one(cD, full, '2027-01-12', ex + pd.Timedelta(minutes=5)).status == 'PENDING' and one(cD, full, '2027-01-12', ex + pd.Timedelta(minutes=40)).status == 'OK')
    cut = full[full.index < wall(pd.Timestamp('2027-01-12'), 8 * 60 + 20)]
    chk('8 a source that stops before the exit clock, hours after it: STALE_SOURCE (no values)', one(cD, cut, '2027-01-12', pd.Timestamp('2027-01-12 20:00', tz=ET)).status == 'STALE_SOURCE')
    chk('8 a prior session more than 4 days away is a hole: DAY_BEFORE = NO_DATA, not a stretched trade', one(C('DAY_BEFORE', 'LONG'), mkstore({'2027-01-05': {}, '2027-01-12': {}}).loc[lambda d: d.trade_date != pd.Timestamp('2027-01-11')]
        .loc[lambda d: (d.trade_date != pd.Timestamp('2027-01-08')) & (d.trade_date != pd.Timestamp('2027-01-07')) & (d.trade_date != pd.Timestamp('2027-01-06'))], '2027-01-12').status == 'NO_DATA')
    # (9) run_cell: NO_DATA calendar, NO_SOURCE, nothing due; merge refuses a pre-forward date
    cal = {r: dict(dates=set(), src='t', err=None) for r in ('CPI', 'NFP', 'INDPRO')}; cal['CPI']['dates'] = {pd.Timestamp('2027-01-12')}; today = pd.Timestamp('2027-01-12 20:00', tz=ET)
    R, i = run_cell(C('DURING', 'WITH', 'INDPRO'), NoBars(), set(), cal, sha, today)
    chk('9 a report with no forward date on file is NO_DATA at cell level: no row, no bar source loaded', len(R) == 0 and i['status'] == 'NO_DATA')
    R, i = run_cell(C('DURING', 'WITH', 'CPI', 'RTY'), Gone(), set(), cal, sha, today); chk('9 a market whose bars cannot be had is NO_SOURCE: no row, no guess', len(R) == 0 and i['status'] == 'NO_SOURCE')
    R, i = run_cell(cD, NoBars(), set(), cal, sha, pd.Timestamp('2026-12-15 20:00', tz=ET)); chk('9 on 2026-12-15 nothing is due (no report date from 2026-12-16 yet): nothing loaded, no row', len(R) == 0 and i['note'] == 'nothing due yet')
    try: merge(frame([]), pd.DataFrame(eval_cell_days(cD, Ctx(bars={'NQ': mkstore({'2026-12-15': up})}).prep('NQ'), pd.DatetimeIndex(['2026-12-15']), NOW, sha, ''), columns=COLS)); bad = False
    except AssertionError: bad = True
    chk('9 merge refuses a report date before 2026-12-16 (assert)', bad)
    # (10) the log: frozen terminal rows, provisional replaced, idempotent, blind counts, own key only
    import io; from contextlib import redirect_stdout
    cp, out = os.path.join(tmp, 'counts.json'), os.path.join(tmp, 'o'); json.dump({'otherKey': {'n': 3}}, open(cp, 'w')); cal2 = {'CPI': dict(dates={pd.Timestamp('2027-01-12')}, src='t', err=None)}; two = [cD, C('DAY_BEFORE', 'LONG')]
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': cut}), out, cp, cal2, today, two)
    L1 = pd.read_parquet(os.path.join(out, 'rows.parquet')); s1 = dict(zip(L1.key, L1.status))
    chk('10 log with a short source: DURING = STALE_SOURCE (provisional) and DAY_BEFORE = NO_DATA (the cut store has no full prior session)', len(L1) == 2 and s1['CPI/NQ/DURING'] == 'STALE_SOURCE' and s1['CPI/NQ/DAY_BEFORE'] == 'NO_DATA')
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': full}), out, cp, cal2, today, two)
    L2 = pd.read_parquet(os.path.join(out, 'rows.parquet')); s2 = dict(zip(L2.key, L2.status))
    chk('10 a later run with complete bars replaces the STALE_SOURCE row by OK (one row per cell x date, no duplicate)', len(L2) == 2 and s2['CPI/NQ/DURING'] == 'OK' and cl(L2[L2.key == 'CPI/NQ/DURING'].usd.iloc[0], -1.0))
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': full}), out, cp, cal2, today, two)
    L3 = pd.read_parquet(os.path.join(out, 'rows.parquet'))
    chk('10 re-run adds no duplicates and changes nothing (idempotent)', len(L3) == 2 and L3.equals(L2) and not L3.duplicated(['key', 'date']).any())
    chg = mkstore({'2027-01-12': dict(up, **{'08:34': (50.0,) * 4})})
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': chg}), out, cp, cal2, today, two)
    L4 = pd.read_parquet(os.path.join(out, 'rows.parquet')); cj = json.load(open(cp))
    chk('10 an OK row is frozen: changed bars never rewrite it; counts hold statuses and counts only (no dollars / points), the other key in the counts file is preserved',
        L4.equals(L2) and cj['otherKey'] == {'n': 3} and cj[KEY]['ok_rows'] == 1 and cj[KEY]['cells']['CPI/NQ/DURING']['ok'] == 1 and not any(k in json.dumps(cj[KEY]) for k in ('usd', 'points', 'mean', 'dollar')))
    # (11) ISM cells (row 596): clock 10:00, a PRE_2H long, dates by rule from release_dates_forward.csv
    cI = C('PRE_2H', 'LONG', 'ISM_M', 'GC'); I1 = one(cI, mkstore({'2027-01-04': {'08:00': (100.0,) * 4, '09:54': (101.5,) * 4, '09:55': (555.0,) * 4}}), '2027-01-04')
    chk('11 ISM_M/GC/PRE_2H long (clock 10:00): entry open 08:00 = 100, exit close of the 09:54 bar = 101.5, +1.5 pt x $10 - 3.60 = 11.40; the 09:55 decoy never read', I1.status == 'OK' and cl(I1.entry, 100.0) and cl(I1.exit_px, 101.5) and cl(I1.usd, 11.4))
    cal_i = load_cal(db=pd.DataFrame(dict(event_date=pd.to_datetime(['2027-01-08']), event_type=['NFP'])))
    im, isv = sorted(cal_i['ISM_M']['dates']), sorted(cal_i['ISM_S']['dates'])
    chk('11 load_cal reads the official / rule dates of release_dates_forward.csv: ISM_M 1st and ISM_S 3rd business day (2027-01-04 / 2027-01-06), 12 each, weekdays only, clock 10:00; JOLTS, UMICH, HOUSING, NEWHOME, FACTORY, INDPRO, PCE all have forward dates',
        len(im) == len(isv) == 12 and im[0] == pd.Timestamp('2027-01-04') and isv[0] == pd.Timestamp('2027-01-06') and all(x.dayofweek < 5 for x in im + isv) and cal_i['ISM_M']['clock'] == '10:00'
        and all(cell_cal_status(cal_i, r) == 'OK' for r in ('JOLTS', 'UMICH', 'HOUSING', 'NEWHOME', 'FACTORY', 'INDPRO', 'PCE', 'ISM_M', 'ISM_S')) and cell_cal_status(cal_i, 'ADP') == 'NO_DATA')
    # (12) volume / shared-day fields on every row
    vd = pd.bdate_range(end='2027-01-12', periods=24)
    def vst(v0, v1): return pd.concat([RG.mk_bars(d.strftime('%Y-%m-%d'), lo='06:00', hi='16:30', over={'08:30': (100, 100, 100, 100.0, {'2027-01-12': v1, '2027-01-11': v0}.get(d.strftime('%Y-%m-%d'), 100.0))}) for d in vd]).sort_index()
    ESv, NQv = vst(150.0, 450.0), vst(50.0, 150.0); cxv = Ctx(bars={'NQ': NQv, 'ES': ESv}); cxv.q90 = {'08:30': 2.0}
    calv = {'CPI': dict(dates={pd.Timestamp('2027-01-12')}, src='t', err=None), 'PPI': dict(dates={pd.Timestamp('2027-01-12')}, src='t', err=None), 'GDP': dict(dates={pd.Timestamp('2027-01-14')}, src='t', err=None)}
    outv = os.path.join(tmp, 'ov'); cpv = os.path.join(tmp, 'cv.json')
    with redirect_stdout(io.StringIO()): log_stage(cxv, outv, cpv, calv, today, [cD, C('DAY_BEFORE', 'LONG')])
    LV = pd.read_parquet(os.path.join(outv, 'rows.parquet')); sv = dict(zip(LV.key, LV.status))
    chk('12 every logged row carries the fields through the parquet round trip: n_at_clock 2 (CPI + PPI share 01-12), ES ratio 450 / 100 = 4.5, own (NQ) 1.5, es_screen True; DURING = NO_TRADE (flat bars), DAY_BEFORE = OK, both with the fields',
        len(LV) == 2 and sv['CPI/NQ/DURING'] == 'NO_TRADE' and sv['CPI/NQ/DAY_BEFORE'] == 'OK' and (LV.n_at_clock == 2).all() and np.allclose(LV.es_ratio, 4.5) and np.allclose(LV.own_ratio, 1.5) and (LV.es_screen == True).all())   # noqa: E712
    chk('12 the fields never change the trade: DAY_BEFORE on flat bars is entry 100, exit 100, 0 pts, net -4.00 (cost only)', cl(LV[LV.key == 'CPI/NQ/DAY_BEFORE'].usd.iloc[0], -4.0))
    old_rows = RBF.ensure_cols(LV[[c for c in COLS if c not in ('n_at_clock', 'es_ratio', 'own_ratio', 'es_screen')]], COLS)
    chk('12 rows written before the fields existed read with them missing, stored values untouched', list(old_rows.columns) == COLS and old_rows.n_at_clock.isna().all() and old_rows.es_screen.isna().all() and old_rows.usd.equals(LV.usd))
    cxn = Ctx(bars={'NQ': NQv}); cxn.q90 = {'08:30': 2.0}; outn = os.path.join(tmp, 'on')
    with redirect_stdout(io.StringIO()): log_stage(cxn, outn, cpv, calv, today, [C('DAY_BEFORE', 'LONG')])
    LN = pd.read_parquet(os.path.join(outn, 'rows.parquet'))
    chk('12 no ES volume on file: es_ratio missing and es_screen missing (never False), own_ratio still recorded', len(LN) == 1 and np.isnan(LN.es_ratio.iloc[0]) and LN.es_screen.isna().all() and np.isclose(LN.own_ratio.iloc[0], 1.5))
    # (13) read: splits by n_at_clock, es_screen, own_ratio; the CLAIMS/GC split lives in the book read
    global ROWS
    real_rows = ROWS; rd = pd.concat([LV[LV.key == 'CPI/NQ/DAY_BEFORE']] * 4, ignore_index=True)
    rd['key'] = load_cells()[0]['key']; rd['n_at_clock'] = [1, 1, 2, 2]; rd['usd'] = [1.0, 3.0, 5.0, 7.0]; rd['own_ratio'] = [1.0, 2.0, 3.0, 4.0]; rd['es_screen'] = pd.array([True, False, True, True], dtype='boolean')
    ROWS = os.path.join(tmp, 'read_rows.parquet'); rd.to_parquet(ROWS); buf = io.StringIO()
    try:
        with redirect_stdout(buf): read_stage(['--force'])
    finally: ROWS = real_rows
    txt = buf.getvalue()
    chk('13 read prints, under the cell line, the split: standalone n 2 $+2.00 | shared n 2 $+6.00 | es_screen yes n 3 $+4.33 / no n 1 $+3.00 | own>med n 2 $+6.00 / own<=med n 2 $+2.00',
        'standalone n 2 $+2.00' in txt and 'shared n 2 $+6.00' in txt and 'es_screen yes n 3 $+4.33' in txt and 'es_screen no n 1 $+3.00' in txt and 'own>med n 2 $+6.00' in txt and 'own<=med n 2 $+2.00' in txt)
    print(f'\nselftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''; av = sys.argv[2:]
    {'selftest': selftest, 'dates': dates_stage, 'log': log_stage, 'read': lambda: read_stage(av)}.get(st, lambda: sys.exit(__doc__))()
