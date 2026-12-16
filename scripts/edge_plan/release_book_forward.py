#!/usr/bin/env python3
"""Row 593: FORWARD paper log of the eight report-day trial cells (PAPER ONLY: no order, no setup row, nothing live reads it). Cells, direction, exit and cost are the frozen
ones of scripts/edge_plan/release_grid_book.py (result.json, look 1598). First reaction = price at t0+5 minus price at t0 (price at t = close of the bar that STARTED at t-1 min, at most 5 min old);
side from its sign and the cell's direction; entry = open of the bar starting t0+5; exit = price at the exit clock; the stopped version uses 0.25 x ADR20 from entry, filled at the stop or at a gapping bar's open.
Study functions are reused (release_grid: px_table, Bars, adr20, offsets, SPECS, CLOCK); only the stop walk is copied from release_grid_book.trades (it loads history, so it cannot be called on forward bars; the selftest checks parity).
Every row also records n_at_clock (reports on file sharing the date and clock; 1 = standalone), es_ratio / own_ratio (release-minute volume ratio of ES and of the cell's market, release_grid.vol_tables) and es_screen (es_ratio above
the study's ordinary-day ES q90, clock.json): recorded, never gated on. `read` splits every cell by them and prints CLAIMS/GC standalone vs shared (the backtest's CLAIMS/GC money came from shared 08:30 days).
FORWARD ONLY: event days dated 2026-12-16 or later (asserted). A missing date is NO_DATA, a missing bar source NO_SOURCE; neither is ever guessed. A day is frozen at its first insert and never rewritten.
Stages (from the repo root; `set -a; . ./.env; set +a` first for dates / log; one job at a time):
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_book_forward.py <stage>
  selftest  synthetic only      dates  forward event dates per cell (dates only)      log  nightly: freeze each complete forward event day once, blind counts -> public/forward_shadow_counts.json key reportBookPaper
  read      the ONE forward read: refused before 2027-06-30 unless --force (log the FORWARD research look first; this script does not)"""
import datetime
import fcntl
import hashlib
import json
import os
import sys
import tempfile
import calendar as _cal

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import release_grid as RG  # noqa: E402   the study: px_table, Bars, adr20, offsets, SPECS, CLOCK, to_utc, db_events, mk_bars (hr-022)

ET = RG.ET; MIN = RG.MIN
FORWARD_FROM, READ_BY, KEY = pd.Timestamp('2026-12-16'), pd.Timestamp('2027-06-30'), 'reportBookPaper'
CAL_END = pd.Timestamp('2027-12-31')            # generated CLAIMS dates stop here
STORE_FROM = pd.Timestamp('2026-10-01')         # warm-up for ADR20 only; the explore years and the held-back months are never read here
STOP = 0.25                                     # house stop, share of ADR20 (release_grid_book.STOP)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_book_forward'); ROWS = os.path.join(OUT, 'rows.parquet'); STATUS = os.path.join(OUT, 'status.json')
COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json'); ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
FWD_CSV = os.path.join(ROOT, 'scripts', 'edge_plan', 'data', 'release_dates_forward.csv'); PPI_CSV = os.path.join(ROOT, 'scripts', 'gold_crude', 'data', 'ppi_release_dates.csv')
RESULT_593 = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_grid_book', 'result.json')
CLOCK_JSON = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_grid', 'clock.json')   # the study's ordinary-day q90 of the release-minute volume ratio, per market and clock (frozen with row 592)

# the eight frozen cells: (key, report, market root, direction vs the first 5 minutes, horizon)
CELLS = [('NFP/NQ', 'NFP', 'NQ', 'AGAINST', 'H1'), ('NFP/ES', 'NFP', 'ES', 'AGAINST', 'H2'), ('NFP/RTY', 'NFP', 'RTY', 'AGAINST', 'H1'), ('ADP/ZN', 'ADP', 'ZN', 'WITH', 'H1'),
         ('CLAIMS/GC', 'CLAIMS', 'GC', 'WITH', 'H1'), ('GDP/SI', 'GDP', 'SI', 'WITH', 'H2'), ('RETAIL/SI', 'RETAIL', 'SI', 'AGAINST', 'H2'), ('PPI/6E', 'PPI', '6E', 'AGAINST', 'H1')]
COLS = ['cell', 'report', 'market', 'day', 'status', 'counted', 'side', 'p0', 'p5', 'entry', 'exit_px', 'adr', 'stop_px', 'stop_out_px', 'stopped', 'pts_plain', 'pts_stop',
        'usd_plain', 'usd_stop', 'cost', 'contract', 'rule_sha', 'logged_at', 'n_at_clock', 'es_ratio', 'own_ratio', 'es_screen']


class NoSource(Exception):
    """The bar source for a market cannot be had on this machine."""


def exit_hm(rep, h):
    """(hour, minute) ET of a cell's exit clock = report clock + the horizon offset (release_grid.offsets)."""
    c = RG.CLOCK[rep]; o5, o1, o2 = RG.offsets(c); m = int(c[:2]) * 60 + int(c[3:]) + (o1 if h == 'H1' else o2); return m // 60, m % 60


def rule_sha():
    h = hashlib.sha256()
    for p in ('scripts/edge_plan/release_book_forward.py', 'scripts/edge_plan/release_grid.py', 'scripts/edge_plan/release_grid_book.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def now_et(): return pd.Timestamp.now(tz=ET)


# ----------------------------------------------------------------------------------------------------------------------- calendars (dates only)
def thanksgiving(y):
    return pd.Timestamp(y, 11, [w[3] for w in _cal.monthcalendar(y, 11) if w[3]][3])   # 4th Thursday of November


def cme_closed(d):
    """A Thursday on which CME is closed all day (New Year's Day, July 4, Christmas, Thanksgiving). A holiday-MOVED release (claims on the Wednesday) is a KNOWN GAP, never guessed."""
    d = pd.Timestamp(d); return (d.month, d.day) in ((1, 1), (7, 4), (12, 25)) or d == thanksgiving(d.year)


def claims_dates(lo=FORWARD_FROM, hi=CAL_END):
    """CLAIMS rule: every Thursday that is a CME trading day (not New Year's Day / July 4 / Christmas / Thanksgiving). Initial claims come out Thursdays 08:30 ET; a holiday-moved release is a known gap."""
    return {d for d in pd.date_range(lo, hi, freq='W-THU') if not cme_closed(d)}


def wk(dates, lo=FORWARD_FROM): return {pd.Timestamp(d) for d in dates if pd.Timestamp(d) >= lo and pd.Timestamp(d).dayofweek < 5}


def load_cal(db=None, ppi_csv=PPI_CSV, fwd_csv=FWD_CSV, lo=FORWARD_FROM):
    """rep -> dict(dates, src, err, clock). NFP / CPI / FOMC from the event_calendar table read as release_grid.db_events() does; PPI csv; every report of release_dates_forward.csv (GDP, RETAIL, JOLTS, ... ISM; ADP: none on file ->
    NO_DATA, never guessed); CLAIMS by rule. `clock` = the report's New York release clock (release_grid.CLOCK, else the csv's clock_et): n_at_clock counts the reports on file that share a date AND a clock (the study's with_shared)."""
    out = {}
    try: db = RG.db_events() if db is None else db; err = None
    except SystemExit as e: db, err = None, 'event_calendar could not be read'
    for rep_, et in (('NFP', 'NFP'), ('CPI', 'CPI'), ('FOMC', 'FOMC_DECISION')):
        out[rep_] = dict(dates=wk(db.event_date[db.event_type == et], lo) if db is not None else set(), src=f'event_calendar table (event_type {et}), read as release_grid.db_events()', err=err, clock=RG.CLOCK[rep_])
    p = pd.read_csv(ppi_csv); out['PPI'] = dict(dates=wk(pd.to_datetime(p.release_date), lo), src='scripts/gold_crude/data/ppi_release_dates.csv', err=None, clock=RG.CLOCK['PPI'])
    f = pd.read_csv(fwd_csv) if os.path.exists(fwd_csv) else pd.DataFrame(columns=['date', 'report', 'clock_et'])
    for rep in sorted(set(f.report) | {'GDP', 'RETAIL', 'ADP'}):
        ck = RG.CLOCK.get(rep) or (str(f.clock_et[f.report == rep].iloc[0]) if (f.report == rep).any() else None)
        out[rep] = dict(dates=wk(pd.to_datetime(f.date[f.report == rep]), lo), src='scripts/edge_plan/data/release_dates_forward.csv (' + rep + ' rows)', err=None, clock=ck)
    out['CLAIMS'] = dict(dates=claims_dates(lo), src='RULE: every Thursday that is a CME trading day (Jan 1, Jul 4, Dec 25, Thanksgiving closed); a holiday-moved release is a known gap', err=None, clock=RG.CLOCK['CLAIMS'])
    return out


def n_at_clock(cal, rep, day):
    """How many listed reports on file share this report's date AND clock (1 = standalone; the report itself counts, as release_grid.with_shared does). A report with no dates on file (ADP) cannot be counted: a floor."""
    clk = cal[rep].get('clock') or RG.CLOCK.get(rep); day = pd.Timestamp(day)
    return int(sum(1 for r, c in cal.items() if (c.get('clock') or RG.CLOCK.get(r)) == clk and day in c['dates']))


def cell_status(cal, rep):
    c = cal[rep]
    if c['err']: return 'NO_SOURCE_CALENDAR'
    return 'OK' if c['dates'] else 'NO_DATA'


# ----------------------------------------------------------------------------------------------------------------------- bar sources
def _read_store(path):
    if not os.path.exists(path): raise NoSource(os.path.basename(path))
    import pyarrow.parquet as pq
    cols = ['open', 'high', 'low', 'close', 'trade_date'] + (['volume'] if 'volume' in pq.read_schema(path).names else [])   # volume only feeds the release-minute ratio fields
    d = pd.read_parquet(path, columns=cols, filters=[('trade_date', '>=', STORE_FROM)])
    if not len(d): raise NoSource('no bars from ' + str(STORE_FROM.date()))
    assert pd.Timestamp(d.trade_date.min()) >= STORE_FROM, 'refused: a bar before the warm-up start'
    d.index = d.index.as_unit('ns'); return d


def load_roll(root):
    """NQ ES RTY ZN 6E: the nightly stitched minutes (scripts/lab/refresh_prices.sh -> scratch/quant/roll), the same store the other forward logs read."""
    return _read_store(os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet'))


def _forward_store(mod, build):
    """GC / SI: the forward Sierra-tick stores the gold and silver paper logs rebuild nightly; rebuilt here under the same flock, then read while the lock is held."""
    for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'stat_model')): sys.path.insert(0, p)
    try:
        M = __import__(mod); os.makedirs(os.path.dirname(M.LOCK), exist_ok=True)
        with open(M.LOCK, 'w') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX); build(M); return _read_store(M.STORE)
    except NoSource: raise
    except (ImportError, AssertionError, OSError, ValueError, SystemExit) as e: raise NoSource(f'{mod} store did not build: {type(e).__name__}')


def load_gc(root): return _forward_store('gold_auction_forward', lambda M: M.GMF.build())
def load_si(root): return _forward_store('silver_auction_forward', lambda M: M.build_store())


LOADERS = {'NQ': load_roll, 'ES': load_roll, 'RTY': load_roll, 'ZN': load_roll, '6E': load_roll, 'GC': load_gc, 'SI': load_si}
SOURCES = {'NQ': 'nightly roll store scratch/quant/roll/stitched_1m_NQ.parquet (as watch_list_c2_forward)', 'ES': 'nightly roll store scratch/quant/roll/stitched_1m_ES.parquet',
           'RTY': 'nightly roll store scratch/quant/roll/stitched_1m_RTY.parquet', 'ZN': 'nightly roll store scratch/quant/roll/stitched_1m_ZN.parquet', '6E': 'nightly roll store scratch/quant/roll/stitched_1m_6E.parquet',
           'GC': 'forward gold store scratch/gold_crude/forward (gold_auction_forward / gold_month_forward build, as watch_list_c2_forward)', 'SI': 'forward silver store scratch/gold_crude/silver_auction_forward (silver_auction_forward.build_store)'}


class Ctx:
    """Lazy bar access (a market with nothing due is never loaded, so a gold / silver store is only rebuilt when a day is due); tests inject synthetic bars (a Ctx given bars never loads a real store for the volume fields)."""
    def __init__(self, bars=None): self._b = dict(bars or {}); self._inj = bars is not None; self._vt = {}; self.q90 = None
    def bars(self, root):
        if root not in self._b: self._b[root] = LOADERS[root](root)
        return self._b[root]
    def vt(self, root):
        """(date, clock) -> release-minute volume ratio for one market (release_grid.vol_tables unchanged, hr-022); None when the bars carry no volume or cannot be had."""
        if root not in self._vt:
            try:
                if self._inj and root not in self._b: raise NoSource(root)
                df = self.bars(root); t = RG.vol_tables(df) if 'volume' in df.columns and len(df) else None
                self._vt[root] = None if t is None else t.set_index(['date', 'clock']).ratio
            except (NoSource, KeyError, ValueError, AssertionError, OSError): self._vt[root] = None
        return self._vt[root]
    def es_q90(self):
        if self.q90 is None: self.q90 = load_es_q90()
        return self.q90


def load_es_q90(path=CLOCK_JSON):
    """clock -> the study's ES ordinary-day 90th percentile of the release-minute volume ratio (clock.json q90.ES, frozen with row 592); {} when the file is missing (es_screen is then None, never a guess)."""
    try: return {k: float(v) for k, v in json.load(open(path))['q90']['ES'].items()}
    except (OSError, KeyError, ValueError): return {}


def volume_fields(ctx, rep, root, days, cal):
    """Per day: n_at_clock, es_ratio, own_ratio (release_grid.vol_tables ratio at the report clock: volume of the bar that STARTS at the clock minute over the median of the prior 20 sessions' same minute; knowable only AFTER the
    release minute, so these are recorded, never gated on at entry) and es_screen = es_ratio above the ordinary-day ES q90 (the row 593 screen). Missing = NaN / None, never a guess."""
    clock = RG.CLOCK.get(rep) or cal[rep].get('clock'); es, own, q = ctx.vt('ES'), ctx.vt(root), ctx.es_q90().get(clock, np.nan); out = []
    for day in days:
        d = pd.Timestamp(day); e = float(es.get((d, clock), np.nan)) if es is not None else np.nan; o = float(own.get((d, clock), np.nan)) if own is not None else np.nan
        out.append(dict(n_at_clock=n_at_clock(cal, rep, d), es_ratio=e, own_ratio=o, es_screen=(bool(e > q) if np.isfinite(e) and np.isfinite(q) else None)))
    return out


def with_volume_fields(rows, ctx, rep, root, cal, daycol='day'):
    """Add the four fields to a frame of rows (one per day). No outcome column is read or changed."""
    if not len(rows): return rows
    rows = rows.copy(); vf = pd.DataFrame(volume_fields(ctx, rep, root, list(rows[daycol]), cal), index=rows.index)
    for c in ('n_at_clock', 'es_ratio', 'own_ratio'): rows[c] = vf[c]
    rows['es_screen'] = vf.es_screen; return vol_dtypes(rows)


# ----------------------------------------------------------------------------------------------------------------------- the trade
def vol_dtypes(f):
    """The four volume fields with fixed dtypes (float64 / nullable boolean), so an all-missing column never turns object; both paper logs use it."""
    f = f.copy()
    for c in ('n_at_clock', 'es_ratio', 'own_ratio'): f[c] = pd.to_numeric(f[c], errors='coerce').astype('float64')
    f['es_screen'] = f.es_screen.astype(object).where(f.es_screen.notna(), None).astype('boolean'); return f


def frame(recs):
    f = pd.DataFrame(recs, columns=COLS)
    if len(f): f['day'] = pd.to_datetime(f.day); f['counted'] = f.counted.astype(bool); f['stopped'] = f.stopped.astype(bool)
    return vol_dtypes(f)


def complete_by(df, day, rep, h):
    """True when the store holds the bar that closes at the exit clock (the price known at t is the close of the bar that started at t - 1 min)."""
    ex = RG.to_utc(pd.DatetimeIndex([day]), RG.CLOCK[rep], exit_off(rep, h))[0]; return bool(len(df) and df.index.max() >= ex - pd.Timedelta(minutes=1))


def exit_off(rep, h):
    o5, o1, o2 = RG.offsets(RG.CLOCK[rep]); return o1 if h == 'H1' else o2


def trade_rows(df, cell, days, sha, stamp=''):
    """One row per event day: the plain trade and the stopped trade (stop STOP x ADR20 from entry; fill at the stop, or at the open of a bar that gaps past it, cv-030). A day with no valid price or a zero
    first reaction is a row with counted False and its status, never a zero. The stop walk is release_grid_book.trades' own loop (parity checked in the selftest)."""
    key, rep, root, d, h = cell; c = RG.CLOCK[rep]; o5 = RG.offsets(c)[0]; oe = exit_off(rep, h); days = pd.DatetimeIndex(days)
    A = RG.adr20(df); px = RG.px_table(df, A, c, days); B = RG.Bars(df); t0s = RG.ns(RG.to_utc(days, c)); ex = px.e1 if h == 'H1' else px.e2
    sp, cost, con = RG.SPECS[root]['usd'], RG.SPECS[root]['cost'], RG.SPECS[root]['c']; rows = []
    for i, day in enumerate(days):
        p0, p5, en, x, a = (float(v) for v in (px.p0.iloc[i], px.p5.iloc[i], px.entry.iloc[i], ex.iloc[i], px.adr.iloc[i]))
        base = dict(cell=key, report=rep, market=root, day=day, status='OK', counted=False, side=0, p0=p0, p5=p5, entry=en, exit_px=x, adr=a, stop_px=np.nan, stop_out_px=np.nan, stopped=False,
                    pts_plain=np.nan, pts_stop=np.nan, usd_plain=np.nan, usd_stop=np.nan, cost=cost, contract=con, rule_sha=sha, logged_at=stamp)
        if not all(np.isfinite(v) for v in (p0, p5, en, x, a)): rows.append(dict(base, status='no_price')); continue
        s = float(np.sign(p5 - p0)) * (1.0 if d == 'WITH' else -1.0)
        if s == 0: rows.append(dict(base, status='zero_reaction')); continue
        lo_i = np.searchsorted(B.st, t0s[i] + o5 * MIN); hi_i = np.searchsorted(B.st, t0s[i] + oe * MIN)   # bars from the entry bar to the last bar before the exit
        stop_px = en - s * STOP * a; out_px = x
        for j in range(lo_i, hi_i):
            adverse = (B.low[j] <= stop_px) if s > 0 else (B.high[j] >= stop_px)
            if adverse:
                gap = (B.open[j] <= stop_px) if s > 0 else (B.open[j] >= stop_px)
                out_px = B.open[j] if (gap and j > lo_i) else stop_px; break
        rows.append(dict(base, counted=True, side=int(s), stop_px=stop_px, stop_out_px=float(out_px), stopped=bool(out_px != x), pts_plain=s * (x - en), pts_stop=s * (out_px - en),
                         usd_plain=s * (x - en) * sp - cost, usd_stop=s * (out_px - en) * sp - cost))
    return frame(rows)


# ----------------------------------------------------------------------------------------------------------------------- the nightly log
def run_cell(cell, ctx, have, cal, sha, now, stamp=''):
    """-> (rows, info). Only event days on or after 2026-12-16, not yet stored, on or before today (ET) and complete are frozen; a market with nothing due is not even loaded."""
    key, rep, root, d, h = cell; cs = cell_status(cal, rep); allf = sorted(x for x in cal[rep]['dates'] if x >= FORWARD_FROM)
    info = dict(report=rep, market=root, status=cs, dates_known=len(allf))
    if cs != 'OK': return frame([]), info
    due = [x for x in allf if (key, str(x.date())) not in have and x.date() <= now.date()]
    if not due: return frame([]), dict(info, status='OK', note='nothing due yet')
    try: df = ctx.bars(root)
    except NoSource: return frame([]), dict(info, status='NO_SOURCE')
    thr = str(df.index.max())[:16]; done = [x for x in due if complete_by(df, x, rep, h)]
    if not done: return frame([]), dict(info, status='STALE_SOURCE' if pd.Timestamp(df.index.max()).tz_convert(ET).date() < due[0].date() else 'WAITING_BARS', bars_through=thr, due=len(due))
    return with_volume_fields(trade_rows(df, cell, done, sha, stamp), ctx, rep, root, cal), dict(info, status='OK', bars_through=thr, due=len(due), done=len(done))


def freeze(old, new, floor=FORWARD_FROM):
    """Pure: add rows whose (cell, day) is not stored yet (a stored day is never rewritten); refuses a day before the forward start."""
    have = {(r.cell, str(r.day.date())) for r in old.itertuples()} if len(old) else set()
    add = new[[(r.cell, str(r.day.date())) not in have for r in new.itertuples()]] if len(new) else new
    assert all(pd.Timestamp(x) >= floor for x in add.day), 'refused: an event day before the forward start'
    return (pd.concat([old, add], ignore_index=True) if len(add) and len(old) else (add.reset_index(drop=True) if len(add) else old)), len(add)


def ensure_cols(f, cols=None):
    """A rows file written before the volume fields existed gets them as missing (NaN / None); stored values are never touched."""
    cols = COLS if cols is None else cols
    for c in cols:
        if c not in f.columns: f[c] = np.nan
    return vol_dtypes(f[cols])


def counts_block(rows, infos, now):
    cells = {}
    for key, rep, root, d, h in CELLS:
        r = rows[rows.cell == key] if len(rows) else rows
        cells[key] = dict(report=rep, market=root, status=infos.get(key, {}).get('status', 'UNKNOWN'), events_logged=int(r.counted.sum()) if len(r) else 0, days_frozen=int(len(r)),
                          last_day=str(r.day.max().date()) if len(r) else None)
    return dict(since=str(FORWARD_FROM.date()), read_by=str(READ_BY.date()), cells=cells, events_logged=int(sum(c['events_logged'] for c in cells.values())),
                read_done=False, updated=now.strftime('%Y-%m-%dT%H:%M:%S'))


def write_counts(b, path=COUNTS):
    """Merge only this script's own key into the CURRENT file (cv-130), atomic replace."""
    cur = json.load(open(path)) if os.path.exists(path) else {}; cur[KEY] = b; tmp = f'{path}.rbf.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage(ctx=None, out=OUT, counts=COUNTS, cal=None, now=None):
    ctx = ctx or Ctx(); now = now if now is not None else now_et(); os.makedirs(out, exist_ok=True); cal = cal or load_cal(); sha = rule_sha()
    rp = os.path.join(out, 'rows.parquet'); old = ensure_cols(pd.read_parquet(rp)) if os.path.exists(rp) else frame([]); have = {(r.cell, str(r.day.date())) for r in old.itertuples()} if len(old) else set()
    infos, allrows = {}, old
    for cell in CELLS:
        try: new, info = run_cell(cell, ctx, have, cal, sha, now, now.strftime('%Y-%m-%dT%H:%M:%S'))
        except Exception as e: new, info = frame([]), dict(report=cell[1], market=cell[2], status=f'ERROR:{type(e).__name__}', dates_known=0)   # only the exception TYPE is kept
        allrows, n = freeze(allrows, new, FORWARD_FROM); infos[cell[0]] = info
        print(f"{cell[0]:<10} {info['status']:<20} new rows {n:>2} | dates on file {info['dates_known']:>3} | logged {int(allrows[allrows.cell == cell[0]].counted.sum()) if len(allrows) else 0:>3}"
              + (f" | bars through {info['bars_through']}" if 'bars_through' in info else '') + (f" | {info['note']}" if 'note' in info else ''))
    allrows.to_parquet(rp); json.dump(infos, open(os.path.join(out, 'status.json'), 'w'), indent=1)
    b = counts_block(allrows, infos, now); write_counts(b, counts); print(f"counts: events logged {b['events_logged']} of {len(CELLS)} cells; key {KEY} merged into {os.path.relpath(counts, ROOT) if counts.startswith(ROOT) else 'a test file'}")
    return allrows, infos


# ----------------------------------------------------------------------------------------------------------------------- dates / read
def dates_stage():
    cal = load_cal(); print(f'forward event dates from {FORWARD_FROM.date()} (weekdays; a missing date is NO_DATA, never guessed). CLAIMS rule: {cal["CLAIMS"]["src"]}')
    print(f'{"cell":<10}{"report clock":<14}{"exit":<7}{"dir":<8}{"bar source":<8} dates')
    for key, rep, root, d, h in CELLS:
        c = cal[rep]; ds = sorted(c['dates']); st = cell_status(cal, rep); hh, mm = exit_hm(rep, h); upto = [x for x in ds if x <= READ_BY]
        print(f'{key:<10}{RG.CLOCK[rep]:<14}{hh:02d}:{mm:02d}  {d:<8}{root:<8} {st}; {len(ds)} on file (through {ds[-1].date() if ds else "-"}); {len(upto)} by the read date {READ_BY.date()}; first 6: {[str(x.date()) for x in ds[:6]]}')
        print(f'{"":<10}source: {c["src"]}' + (f' | ERROR {c["err"]}' if c['err'] else ''))
    print('\nbar source per market:'); [print(f'  {r:<4}{SOURCES[r]}') for r in dict.fromkeys(c[2] for c in CELLS)]
    print('nightly roll store reach (trade date of the last bar):')
    for r in ('NQ', 'ES', 'RTY', 'ZN', '6E'):
        try: print(f'  {r:<4}{pd.Timestamp(load_roll(r).trade_date.max()).date()}')
        except NoSource as e: print(f'  {r:<4}NO_SOURCE')


def split_lines(r, usd, med=None):
    """Subgroup lines for one cell's counted rows (a list of text lines, n and mean dollars a trade = sum / N, hr-062; N under 20 is not decisive, hr-008): standalone (n_at_clock 1) vs shared with another report at the same clock;
    ES release-minute volume screen (es_screen, the row 593 backtest used screened days only) yes / no; own-market volume ratio above / at-or-below this cell's own median (`med`, else the median of the rows given)."""
    def one(lbl, m):
        x = r[m]; return f'{lbl} n {len(x)}' + (f' ${x[usd].mean():+.2f}' if len(x) else ' -')
    med = float(r.own_ratio.median()) if med is None and r.own_ratio.notna().any() else med; es = r.es_screen.astype(object).where(r.es_screen.notna(), np.nan)
    parts = [one('standalone', r.n_at_clock == 1), one('shared', r.n_at_clock > 1), one('es_screen yes', es == True), one('es_screen no', es == False)]   # noqa: E712
    parts += [one('own>med', r.own_ratio > med), one('own<=med', r.own_ratio <= med)] if med is not None and np.isfinite(med) else ['own_ratio median n/a']
    return ['    split: ' + ' | '.join(parts)]


def read_stage(argv=()):
    today = now_et().normalize().tz_localize(None)
    if today < READ_BY and '--force' not in argv: sys.exit(f'refused: the forward read is due {READ_BY.date()} (today {today.date()}); --force to look early (log the FORWARD research look first)')
    if not os.path.exists(ROWS): sys.exit('no rows.parquet yet')
    R = ensure_cols(pd.read_parquet(ROWS)); R = R[R.counted.astype(bool)]; print('reminder: log the FORWARD research look (hr-023) before relying on this read; this script does not.')
    print(f'{"cell":<10}{"n":>4}{"mean plain":>12}{"wins":>6}{"mean stop":>11}{"wins":>6}{"stopped":>9}')
    for key, *_ in CELLS:
        r = R[R.cell == key]
        if not len(r): print(f'{key:<10}{0:>4}'); continue
        print(f'{key:<10}{len(r):>4}{r.usd_plain.mean():>12.2f}{int((r.usd_plain > 0).sum()):>6}{r.usd_stop.mean():>11.2f}{int((r.usd_stop > 0).sum()):>6}{int(r.stopped.sum()):>9}')
        print('\n'.join(split_lines(r, 'usd_plain')))
        if key == 'CLAIMS/GC':   # the backtest's CLAIMS/GC money came from shared 08:30 days (claims-only Thursdays: -$2.63 a trade): the forward read shows the same split on both versions
            for u in ('usd_plain', 'usd_stop'):
                a, b = r[r.n_at_clock == 1], r[r.n_at_clock > 1]
                print(f'    CLAIMS/GC {u}: standalone (claims-only Thursday) n {len(a)} ' + (f'${a[u].mean():+.2f}' if len(a) else '-') + f' | shared 08:30 day n {len(b)} ' + (f'${b[u].mean():+.2f}' if len(b) else '-') + '   (backtest: claims-only Thursdays -$2.63 a trade)')
    print('n under 20 per cell: say so (hr-008); dollars are net of the cell cost; the volume fields are recorded after the release minute and never gate a trade.')


# ----------------------------------------------------------------------------------------------------------------------- selftest (synthetic data only)
def mkdf(day, over, base=100.0, hi='11:00', only=None):
    """20 prior sessions (each one bar with range 20 -> ADR20 = 20 exactly) + one synthetic event day of flat bars at `base`, bars stamped at their START (release_grid.mk_bars)."""
    pri = pd.bdate_range(end=pd.Timestamp(day) - pd.offsets.BDay(1), periods=20)
    fr = [RG.mk_bars(p.strftime('%Y-%m-%d'), base=base, over={'09:00': (base, base + 10, base - 10, base)}, only=['09:00']) for p in pri]
    fr.append(RG.mk_bars(day, base=base, over=over, lo='08:00', hi=hi, only=only)); return pd.concat(fr).sort_index()


def mkcal(**k):
    c = {r: dict(dates=set(), src='test', err=None) for r in ('NFP', 'PPI', 'GDP', 'RETAIL', 'ADP', 'CLAIMS')}
    for r, ds in k.items(): c[r]['dates'] = {pd.Timestamp(x) for x in ds}
    return c


class NoBars:
    def bars(self, root): raise AssertionError('a source was loaded although nothing was due')


class Gone:
    def bars(self, root): raise NoSource(root)


def selftest():
    ok = []; tmp = tempfile.mkdtemp()
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    cl = lambda a, b, e=1e-9: abs(a - b) < e   # noqa: E731
    cell = {c[0]: c for c in CELLS}; sha = 'abc123abc123'
    # (1) the eight cells against the row 593 result and the cost table; exit clocks
    r593 = json.load(open(RESULT_593))['cells']
    chk('1 eight cells; dir / horizon / contract / cost equal row 593 result.json and release_grid.SPECS', len(CELLS) == 8 and set(r593) == {c[0] for c in CELLS}
        and all(r593[k]['dir'] == d and r593[k]['horizon'] == h and r593[k]['contract'] == RG.SPECS[root]['c'] and abs(r593[k]['cost'] - RG.SPECS[root]['cost']) < 1e-9 for k, rep, root, d, h in CELLS))
    want = {'NFP/NQ': (9, 30), 'NFP/ES': (10, 30), 'NFP/RTY': (9, 30), 'ADP/ZN': (9, 15), 'CLAIMS/GC': (9, 30), 'GDP/SI': (10, 30), 'RETAIL/SI': (10, 30), 'PPI/6E': (9, 30)}
    chk('1 exit clocks from the code (report clock + horizon): ADP 08:15 -> 09:15, others as the brief table', all(exit_hm(rep, h) == want[k] for k, rep, root, d, h in CELLS) and RG.CLOCK['ADP'] == '08:15')
    chk('1 costs: NQ 4.00, ES 7.00, RTY 4.00, ZN 33.25, GC 3.60, SI 11.60, 6E 4.50', [RG.SPECS[r]['cost'] for r in ('NQ', 'ES', 'RTY', 'ZN', 'GC', 'SI', '6E')] == [4.0, 7.0, 4.0, 33.25, 3.6, 11.6, 4.5])
    # (2) NFP/NQ AGAINST H1: p0 = 100 (08:29 bar close), p5 = 103 (08:34 bar close), side +1 -> AGAINST = short; entry open of 08:35 = 103.5; exit close of 09:29 = 101 (the 09:30 bar 777 is a decoy)
    base_over = {'08:29': (100, 100, 100, 100.0), '08:34': (100, 103, 100, 103.0), '08:35': (103.5, 103.5, 103.5, 103.5), '09:29': (101, 101, 101, 101.0), '09:30': (777, 777, 777, 777.0)}
    T = trade_rows(mkdf('2027-01-08', base_over), cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]
    chk('2 NFP/NQ against: short from 103.5 out 101 = +2.5 pts, net 2.5 x 2 - 4 = 1.00; stop 108.5 not touched; adr 20; 09:30 decoy bar never read', T.side == -1 and cl(T.entry, 103.5) and cl(T.exit_px, 101) and cl(T.pts_plain, 2.5) and cl(T.usd_plain, 1.0)
        and cl(T.adr, 20) and cl(T.stop_px, 108.5) and not T.stopped and cl(T.usd_stop, 1.0) and T.counted and T.contract == 'MNQ')
    # (3) stop path: a bar trades through the stop (high 109 >= 108.5) -> filled at 108.5; plain still 101
    S = trade_rows(mkdf('2027-01-08', dict(base_over, **{'09:00': (103.5, 109, 103.5, 103.5)})), cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]
    chk('3 stop: filled at the stop 108.5 = -5 pts, net -5 x 2 - 4 = -14.00; the plain version is unchanged (+1.00)', S.stopped and cl(S.stop_out_px, 108.5) and cl(S.pts_stop, -5) and cl(S.usd_stop, -14.0) and cl(S.usd_plain, 1.0))
    G_ = trade_rows(mkdf('2027-01-08', dict(base_over, **{'09:00': (111, 112, 111, 111)})), cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]
    chk('3 gap: a bar that OPENS past the stop (111) fills at its open: -7.5 pts, net -19.00 (cv-030)', G_.stopped and cl(G_.stop_out_px, 111) and cl(G_.pts_stop, -7.5) and cl(G_.usd_stop, -19.0))
    # (4) ADP 08:15 clock, ZN WITH, exit 09:15 = close of the 09:14 bar (the 09:15 bar 999 is a decoy), full-size ZN dollars
    zn = {'08:14': (110, 110, 110, 110.0), '08:19': (110, 110.5, 110, 110.5), '08:20': (110.4, 110.4, 110.4, 110.4), '09:14': (111.4, 111.4, 111.4, 111.4), '09:15': (999, 999, 999, 999.0)}
    Z = trade_rows(mkdf('2027-01-06', zn, base=110.0), cell['ADP/ZN'], ['2027-01-06'], sha).iloc[0]
    chk('4 ADP/ZN at 08:15: long WITH (p0 at 08:14 close, p5 at 08:19 close), entry 08:20 open 110.4, exit 09:15 price 111.4: +1.0 pt x $1000 - 33.25 = 966.75', Z.side == 1 and cl(Z.entry, 110.4) and cl(Z.exit_px, 111.4) and cl(Z.usd_plain, 966.75) and Z.counted and Z.market == 'ZN')
    # (5) zero first reaction is skipped, a stale price is NaN
    Q = trade_rows(mkdf('2027-01-08', {'08:34': (100, 100, 100, 100.0), '08:35': (100.5, 100.5, 100.5, 100.5)}), cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]
    chk('5 zero first reaction: status zero_reaction, not counted, NaN dollars (never a zero)', Q.status == 'zero_reaction' and not Q.counted and np.isnan(Q.usd_plain) and Q.side == 0)
    minutes = [f'{h:02d}:{m:02d}' for h in range(8, 11) for m in range(60) if not (h == 9 and 10 <= m <= 29)]
    N = trade_rows(mkdf('2027-01-08', base_over, only=minutes), cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]
    chk('5 stale price: no bar in the 20 minutes before the 09:30 exit -> exit price NaN, status no_price, not counted', N.status == 'no_price' and not N.counted and np.isnan(N.exit_px) and np.isnan(N.usd_plain))
    # (6) parity with the study's own trades() (release_grid_book), the same synthetic bars through its loader
    try:
        import release_grid_book as RGB
        par = []
        for ov in (base_over, dict(base_over, **{'09:00': (103.5, 109, 103.5, 103.5)}), dict(base_over, **{'09:00': (111, 112, 111, 111)})):
            df = mkdf('2027-01-08', ov); real = RG.load_bars; RG.load_bars = lambda root, cols, d=df: d
            try: R = RGB.trades('NQ', 'NFP', 'AGAINST', 'H1', {'reports': {'NFP': {'kept': [{'date': '2027-01-08'}]}}}).iloc[0]
            finally: RG.load_bars = real
            M = trade_rows(df, cell['NFP/NQ'], ['2027-01-08'], sha).iloc[0]; par.append(cl(R.usd, M.usd_plain) and cl(R.usd_stop, M.usd_stop) and bool(R.stopped) == M.stopped)
        chk('6 parity: plain, stopped and gap-stopped trades equal release_grid_book.trades() on the same bars (net dollars and stopped flag)', all(par) and len(par) == 3)
    except Exception as e: chk(f'6 parity with release_grid_book.trades() ({type(e).__name__}: {str(e)[:80]})', False)
    # (7) date filter, completeness, nothing due, NO_SOURCE
    chk('7 wk(): only weekdays on or after 2026-12-16 are kept (a 2026-12-15 date and a Saturday are dropped)', sorted(str(x.date()) for x in wk(['2026-12-15', '2026-12-16', '2026-12-19', '2027-01-08'])) == ['2026-12-16', '2027-01-08'])
    try: freeze(frame([]), trade_rows(mkdf('2026-12-15', base_over), cell['NFP/NQ'], ['2026-12-15'], sha)); bad = False
    except AssertionError: bad = True
    chk('7 freeze refuses an event day dated before 2026-12-16 (assert)', bad)
    d8 = pd.Timestamp('2027-01-08'); now = pd.Timestamp('2027-01-08 16:00', tz=ET); full = mkdf('2027-01-08', base_over)
    R1, i1 = run_cell(cell['NFP/NQ'], Ctx(bars={'NQ': full}), set(), mkcal(NFP=['2027-01-08']), sha, now)
    chk('7 a complete event day is frozen: one counted row, status OK', len(R1) == 1 and R1.counted.all() and i1['status'] == 'OK')
    part = full[full.index < RG.to_utc(pd.DatetimeIndex(['2027-01-08']), '09:00')[0]]; R2, i2 = run_cell(cell['NFP/NQ'], Ctx(bars={'NQ': part}), set(), mkcal(NFP=['2027-01-08']), sha, now)
    chk('7 an event day whose exit bar is not in the store yet is NOT frozen (no row; WAITING_BARS)', len(R2) == 0 and i2['status'] == 'WAITING_BARS')
    old = full[full.index < RG.to_utc(pd.DatetimeIndex(['2027-01-07']), '08:30')[0]]; R3, i3 = run_cell(cell['NFP/NQ'], Ctx(bars={'NQ': old}), set(), mkcal(NFP=['2027-01-08']), sha, now)
    chk('7 a source that stops before the event day is reported STALE_SOURCE (no row)', len(R3) == 0 and i3['status'] == 'STALE_SOURCE')
    R4, i4 = run_cell(cell['NFP/NQ'], NoBars(), set(), mkcal(NFP=['2026-12-17']), sha, pd.Timestamp('2026-12-15 20:00', tz=ET))
    chk('7 on 2026-12-15 (before any forward day) nothing is due and no bar source is touched', len(R4) == 0 and i4['note'] == 'nothing due yet' and i4['dates_known'] == 1)
    R5, i5 = run_cell(cell['NFP/RTY'], Gone(), set(), mkcal(NFP=['2027-01-08']), sha, now)
    chk('7 a market whose bars cannot be had is NO_SOURCE, no row, no guess', len(R5) == 0 and i5['status'] == 'NO_SOURCE')
    R6, i6 = run_cell(cell['ADP/ZN'], NoBars(), set(), mkcal(), sha, now)
    chk('7 ADP with no date on file is NO_DATA, no row, no source loaded', len(R6) == 0 and i6['status'] == 'NO_DATA')
    # (8) calendars
    chk('8 CLAIMS rule: Thursdays only, 2026-12-17 in, Thanksgiving 2027-11-25 out, 2027-11-18 in; Thanksgiving 2026 = Nov 26', all(x.dayofweek == 3 for x in claims_dates()) and pd.Timestamp('2026-12-17') in claims_dates()
        and pd.Timestamp('2027-11-25') not in claims_dates() and pd.Timestamp('2027-11-18') in claims_dates() and thanksgiving(2026) == pd.Timestamp('2026-11-26') and cme_closed('2027-01-01'))
    pc, fc = os.path.join(tmp, 'ppi.csv'), os.path.join(tmp, 'fwd.csv')
    pd.DataFrame(dict(release_date=['2026-12-10', '2026-12-15'], ref_month=['a', 'b'])).to_csv(pc, index=False)
    pd.DataFrame(dict(date=['2026-12-23', '2027-01-28', '2027-01-14'], report=['GDP', 'GDP', 'RETAIL'], clock_et='08:30', source='t')).to_csv(fc, index=False)
    db = pd.DataFrame(dict(event_date=pd.to_datetime(['2026-12-04', '2027-01-08', '2027-02-05']), event_type=['NFP', 'NFP', 'CPI']))
    C = load_cal(db=db, ppi_csv=pc, fwd_csv=fc)
    chk('8 NFP from the table (forward only, CPI rows ignored); PPI csv with no forward row = NO_DATA; GDP / RETAIL from the forward csv; ADP with no row = NO_DATA, nothing guessed',
        sorted(str(x.date()) for x in C['NFP']['dates']) == ['2027-01-08'] and cell_status(C, 'PPI') == 'NO_DATA' and len(C['GDP']['dates']) == 2 and len(C['RETAIL']['dates']) == 1 and cell_status(C, 'ADP') == 'NO_DATA' and cell_status(C, 'NFP') == 'OK')
    real_db = RG.db_events
    def _fail(): raise SystemExit('x')
    RG.db_events = _fail
    try: C2 = load_cal(ppi_csv=pc, fwd_csv=fc)
    finally: RG.db_events = real_db
    chk('8 an unreadable event_calendar is NO_SOURCE_CALENDAR for NFP (never a guessed date)', cell_status(C2, 'NFP') == 'NO_SOURCE_CALENDAR')
    # (9) the nightly log: frozen once, idempotent, blind counts, merge of its own key only
    cp = os.path.join(tmp, 'counts.json'); json.dump({'otherKey': {'n': 3}}, open(cp, 'w')); out = os.path.join(tmp, 'o')
    import io; from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf): A1, _ = log_stage(Ctx(bars={'NQ': full}), out, cp, mkcal(NFP=['2027-01-08']), now)
    L1 = pd.read_parquet(os.path.join(out, 'rows.parquet')); txt = buf.getvalue(); cj = json.load(open(cp))
    chk('9 log: one frozen NFP/NQ row; stdout and counts hold counts / statuses only (no dollars, no points); the other key in the counts file is preserved',
        len(L1) == 1 and L1.counted.all() and cj['otherKey'] == {'n': 3} and cj[KEY]['cells']['NFP/NQ']['events_logged'] == 1 and cj[KEY]['events_logged'] == 1
        and not any(k in json.dumps(cj[KEY]) for k in ('usd', 'pts', 'mean', 'dollar')) and not any(f'{v:.2f}' in txt for v in (L1.usd_plain.iloc[0], L1.entry.iloc[0])))
    chg = mkdf('2027-01-08', dict(base_over, **{'09:29': (90, 90, 90, 90.0)}))
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': chg}), out, cp, mkcal(NFP=['2027-01-08']), now)
    L2 = pd.read_parquet(os.path.join(out, 'rows.parquet'))
    chk('9 log: a second run adds nothing, and the day is frozen at its first insert (changed bars never rewrite it)', len(L2) == 1 and L2.equals(L1))
    with redirect_stdout(io.StringIO()): log_stage(Ctx(bars={'NQ': full}), os.path.join(tmp, 'o2'), cp, mkcal(NFP=['2026-12-17']), pd.Timestamp('2026-12-15 20:00', tz=ET))
    L0 = pd.read_parquet(os.path.join(tmp, 'o2', 'rows.parquet'))
    chk('9 log on 2026-12-15: zero rows written, counts key written with zero events', len(L0) == 0 and json.load(open(cp))[KEY]['events_logged'] == 0)
    # (10) shared-day / volume fields: n_at_clock, es_ratio, own_ratio, es_screen (release_grid.vol_tables, hr-022)
    cc = mkcal(CLAIMS=['2027-01-07', '2027-01-14'], PPI=['2027-01-07'], ADP=['2027-01-07'], NFP=['2027-01-08'])
    chk('10 n_at_clock counts the reports that share the date AND the clock: CLAIMS + PPI on 01-07 = 2 (both ways), CLAIMS alone on 01-14 = 1, the ADP 08:15 report on the same date does not count',
        n_at_clock(cc, 'CLAIMS', '2027-01-07') == 2 and n_at_clock(cc, 'PPI', '2027-01-07') == 2 and n_at_clock(cc, 'CLAIMS', '2027-01-14') == 1 and n_at_clock(cc, 'ADP', '2027-01-07') == 1)
    days = pd.bdate_range(end='2027-01-11', periods=24); es0 = {'2027-01-08': 450.0, '2027-01-11': 150.0}; nq0 = {'2027-01-08': 150.0, '2027-01-11': 50.0}
    def vstore(vols): return pd.concat([RG.mk_bars(d.strftime('%Y-%m-%d'), lo='08:00', hi='09:00', over={'08:30': (100, 100, 100, 100.0, vols.get(d.strftime('%Y-%m-%d'), 100.0))}) for d in days]).sort_index()
    ES0, NQ0 = vstore(es0), vstore(nq0); cx = Ctx(bars={'ES': ES0, 'NQ': NQ0}); cx.q90 = {'08:30': 2.0}
    vf = volume_fields(cx, 'NFP', 'NQ', ['2027-01-08', '2027-01-11'], mkcal(NFP=['2027-01-08', '2027-01-11'], CLAIMS=['2027-01-08']))
    chk('10 volume fields: ES ratio 450 / median 100 = 4.5, own (NQ) 150 / 100 = 1.5, es_screen True (4.5 > q90 2.0), n_at_clock 2 (NFP + CLAIMS share 01-08); next day ES 1.5 / own 0.5 -> es_screen False, n 1',
        cl(vf[0]['es_ratio'], 4.5) and cl(vf[0]['own_ratio'], 1.5) and vf[0]['es_screen'] is True and vf[0]['n_at_clock'] == 2 and cl(vf[1]['es_ratio'], 1.5) and cl(vf[1]['own_ratio'], 0.5) and vf[1]['es_screen'] is False and vf[1]['n_at_clock'] == 1)
    ref = RG.vol_tables(NQ0).set_index(['date', 'clock']).ratio
    chk('10 own_ratio equals release_grid.vol_tables() on the same bars (the study function, not a copy)', cl(vf[0]['own_ratio'], ref[(pd.Timestamp('2027-01-08'), '08:30')]) and cl(vf[1]['own_ratio'], ref[(pd.Timestamp('2027-01-11'), '08:30')]))
    cx2 = Ctx(bars={'ES': vstore(dict(es0, **{'2027-01-08': 9000.0, '2027-01-11': 99999.0})), 'NQ': NQ0}); cx2.q90 = {'08:30': 2.0}
    vf2 = volume_fields(cx2, 'NFP', 'NQ', ['2027-01-08'], cc)
    chk('10 no lookahead: the release-minute volume (9000) and a LATER day (99999) do not change the denominator: ratio 90.0 exactly = 9000 / the prior-20 median 100', cl(vf2[0]['es_ratio'], 90.0))
    cx3 = Ctx(bars={'ES': ES0, 'NQ': NQ0}); cx3.q90 = {}; cx4 = Ctx(bars={'NQ': NQ0}); cx4.q90 = {'08:30': 2.0}
    v3, v4 = volume_fields(cx3, 'NFP', 'NQ', ['2027-01-08'], cc)[0], volume_fields(cx4, 'NFP', 'NQ', ['2027-01-08'], cc)[0]
    chk('10 no q90 on file, or no ES volume: es_screen None and es_ratio NaN, never a guessed False; the own ratio is still recorded', v3['es_screen'] is None and cl(v3['es_ratio'], 4.5) and v4['es_screen'] is None and np.isnan(v4['es_ratio']) and cl(v4['own_ratio'], 1.5))
    q = load_es_q90(); chk('10 clock.json ES q90 loads for all five clocks (08:15 08:30 09:15 10:00 14:00)', set(q) == {'08:15', '08:30', '09:15', '10:00', '14:00'} and all(np.isfinite(v) and v > 1 for v in q.values()))
    # a full frozen day carries the fields end to end (run_cell -> log -> parquet round trip), outcomes unchanged by them
    hh = pd.concat([RG.mk_bars('2027-01-08', over=dict(base_over, **{'08:30': (100, 100, 100, 100.0, 450.0)}), lo='08:00', hi='11:00')] + [RG.mk_bars(d.strftime('%Y-%m-%d'), lo='08:00', hi='08:40', over={'08:30': (100, 100, 100, 100.0, 100.0)}) for d in days[days < '2027-01-08']]).sort_index()
    cxl = Ctx(bars={'NQ': hh, 'ES': hh}); cxl.q90 = {'08:30': 2.0}; out5 = os.path.join(tmp, 'o5')
    with redirect_stdout(io.StringIO()): log_stage(cxl, out5, cp, mkcal(NFP=['2027-01-08'], CLAIMS=['2027-01-08']), now)
    L5 = pd.read_parquet(os.path.join(out5, 'rows.parquet')); r5 = L5[L5.cell == 'NFP/NQ'].iloc[0]
    chk('10 a frozen row carries n_at_clock 2, es_ratio 4.5, own_ratio 4.5, es_screen True through the parquet round trip; side / dollars as before (NFP/NQ and NFP/ES both freeze)', len(L5) == 2 and r5.n_at_clock == 2 and cl(r5.es_ratio, 4.5) and cl(r5.own_ratio, 4.5) and r5.es_screen == True and r5.side == -1 and cl(r5.usd_plain, 1.0))
    old6 = ensure_cols(L1[[c for c in COLS if c not in ('n_at_clock', 'es_ratio', 'own_ratio', 'es_screen')]])
    chk('10 a rows file written before the fields existed reads with them missing (NaN / None), stored values untouched', list(old6.columns) == COLS and old6.n_at_clock.isna().all() and old6.es_screen.isna().all() and cl(old6.usd_plain.iloc[0], L1.usd_plain.iloc[0]))
    fr = pd.DataFrame(dict(n_at_clock=[1] * 4 + [2] * 3, es_ratio=[3.0] * 7, own_ratio=[1, 2, 3, 4, 5, 6, 7.0], es_screen=pd.array([True, True, False, False, True, None, True], dtype='boolean'), usd_plain=[1.0, 2, 3, 4, 5, 6, 7]))
    sl = split_lines(fr, 'usd_plain')[0]
    chk('10 read split: standalone n 4 mean 2.50, shared n 3 mean 6.00, es_screen yes n 4 / no n 2, own above / at-or-below its median 4: n 3 mean 6.00 / n 4 mean 2.50',
        'standalone n 4 $+2.50' in sl and 'shared n 3 $+6.00' in sl and 'es_screen yes n 4 $+3.75' in sl and 'es_screen no n 2 $+3.50' in sl and 'own>med n 3 $+6.00' in sl and 'own<=med n 4 $+2.50' in sl)
    # (11) read: CLAIMS/GC printed split standalone vs shared, for the plain and the stopped version
    global ROWS
    real_rows = ROWS; rd = pd.concat([L5[L5.cell == 'NFP/NQ']] * 4, ignore_index=True)
    rd['cell'] = 'CLAIMS/GC'; rd['report'] = 'CLAIMS'; rd['market'] = 'GC'; rd['n_at_clock'] = [1, 1, 2, 2]; rd['usd_plain'] = [-4.0, -1.0, 6.0, 8.0]; rd['usd_stop'] = [-5.0, -2.0, 1.0, 3.0]
    ROWS = os.path.join(tmp, 'read_rows.parquet'); rd.to_parquet(ROWS); buf = io.StringIO()
    try:
        with redirect_stdout(buf): read_stage(['--force'])
    finally: ROWS = real_rows
    txt = buf.getvalue()
    chk('11 read prints the CLAIMS/GC split: plain standalone n 2 $-2.50 vs shared n 2 $+7.00; stopped standalone $-3.50 vs shared $+2.00; and the per-cell split line',
        'CLAIMS/GC usd_plain: standalone (claims-only Thursday) n 2 $-2.50 | shared 08:30 day n 2 $+7.00' in txt and 'CLAIMS/GC usd_stop: standalone (claims-only Thursday) n 2 $-3.50 | shared 08:30 day n 2 $+2.00' in txt and 'split: standalone n 2 $-2.50 | shared n 2 $+7.00' in txt)
    print(f'\nselftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''; av = sys.argv[2:]
    {'selftest': selftest, 'dates': dates_stage, 'log': log_stage, 'read': lambda: read_stage(av)}.get(st, lambda: sys.exit(__doc__))()
