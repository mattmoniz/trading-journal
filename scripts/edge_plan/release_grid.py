"""Scheduled reports against nine markets: one grid, one family (register row 592). Prereg docs/RELEASE_GRID_PREREG_20261215.md (frozen).
Stages (run from the repo root, after `set -a; . ./.env; set +a` for `calendar`):
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_grid.py <stage>
  selftest  synthetic data only
  calendar  step A.0: calendar.csv (date, report, clock, source), before any volume filter
  clock     step A: volume only (prices are never loaded); clock.json + vol_<ROOT>.parquet
  size      step B (needs RELEASE_GRID_LOOK_ID)   run  step C, the counted test + 1,000 null repeats (needs RELEASE_GRID_LOOK_ID)
Bars are stamped at their START: a price known at time t is the close of the bar that starts at t - 1 minute (house price_at, tolerance 5 minutes old).
Nothing after 2025-05-16 is ever loaded (asserted in load_bars)."""
import json, os, re, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SC = f'{ROOT}/scratch/stat_model'   # the same directory scripts/gold_crude/stage_ab.py names SC (not imported: it has module-level side effects)
OUT = f'{ROOT}/scratch/edge_plan/release_grid'
ET = 'America/New_York'
CUT = pd.Timestamp('2025-05-16')            # nothing after this date is read
PICK_END = pd.Timestamp('2021-12-31')       # PICK = start..2021-12-31, CHECK = 2022-01-01..CUT
DEFAULT_START = pd.Timestamp('2016-10-01')  # markets with no manifest vault_before
CAL_START = pd.Timestamp('2016-01-01')
MARKETS = ['NQ', 'ES', 'RTY', 'ZN', '6E', '6J', 'GC', 'SI', 'CL']
TOL = 5                                     # a price may be at most 5 minutes old (scripts/gold_crude/gold_clock_times.py TOL)
SEED, K_NULL = 20261215, 1000
MIN_SESS, WIN = 15, 20                      # ADR20 and the volume median need >= 15 of the prior 20 sessions
MIN_PICK, MIN_CHECK = 25, 20                # kept dates a cell needs in PICK / CHECK (prereg step A.2; PICK floor 30 -> 25 by Amendment 1, before any outcome)
FAMILY = CLAIM = 'release_grid_20261215'

# Reports and their New York clocks (prereg Data), in a fixed order. rid = St. Louis Fed archive release id (archive files dates_<rid>.txt).
REPORTS = ['CPI', 'NFP', 'PPI', 'RETAIL', 'GDP', 'PCE', 'CLAIMS', 'HOUSING', 'ADP', 'INDPRO', 'JOLTS', 'UMICH', 'NEWHOME', 'FACTORY', 'FOMC']
CLOCK = {'CPI': '08:30', 'NFP': '08:30', 'PPI': '08:30', 'RETAIL': '08:30', 'GDP': '08:30', 'PCE': '08:30', 'CLAIMS': '08:30', 'HOUSING': '08:30',
         'ADP': '08:15', 'INDPRO': '09:15', 'JOLTS': '10:00', 'UMICH': '10:00', 'NEWHOME': '10:00', 'FACTORY': '10:00', 'FOMC': '14:00'}
CLOCKS = ['08:15', '08:30', '09:15', '10:00', '14:00']
ARCHIVE = {'RETAIL': 9, 'GDP': 53, 'PCE': 54, 'CLAIMS': 180, 'JOLTS': 192, 'ADP': 194, 'UMICH': 91, 'FACTORY': 95, 'HOUSING': 27, 'INDPRO': 13, 'NEWHOME': 97}
ARCHIVE_FALLBACK = {'CPI': 10, 'PPI': 46, 'NFP': 50}   # used ONLY for dates later than the official file / table reach
ARCH_DIR = f'{ROOT}/scratch/downloads/release_dates_20261215'

# Exits: H1 = t0 + 60 min, H2 = t0 + 120 min; the Fed decision (14:00) exits at 15:00 and 15:55 = t0 + 60 and t0 + 115 (prereg step C).
def offsets(clock): return (5, 60, 115) if clock == '14:00' else (5, 60, 120)

# Contract used for the dollars: one MICRO where one exists. usd = dollars a point, tick_usd = dollars a tick, comm = round-trip commission.
# cost (round trip) = comm + two ticks (brief rule; one spread tick + one slippage tick). Every number is cross-checked against the json in selftest.
SPECS = {
    'NQ':  dict(c='MNQ', usd=2.0,       tick_usd=0.5,   comm=2.0, src='scripts/quant/contract_specs.json roots.NQ.micro (server/config/instruments.js, commission USER_CONFIRMED 2026-08-11)'),
    'ES':  dict(c='MES', usd=5.0,       tick_usd=1.25,  comm=2.0, src='contract_specs.json roots.ES.micro (commission PROVISIONAL $2)'),
    'RTY': dict(c='M2K', usd=5.0,       tick_usd=0.5,   comm=2.0, src='contract_specs.json roots.RTY.micro (tick 0.10; commission PROVISIONAL $2)'),
    'ZN':  dict(c='ZN (full, no micro)', usd=1000.0, tick_usd=15.625, comm=2.0, src='contract_specs.json roots.ZN.full (no micro ZN exists; $2 commission is the PROVISIONAL panel figure, a full contract may cost more)'),
    '6E':  dict(c='M6E', usd=12500.0,   tick_usd=1.25,  comm=2.0, src='contract_specs.json roots.6E.micro (commission PROVISIONAL $2)'),
    '6J':  dict(c='MJY', usd=1250000.0, tick_usd=1.25,  comm=2.0, src='scripts/gold_crude/stage_m_6j.py JY_SPEC (usd 1,250,000, tick_usd 1.25, cost 4.50); not in contract_specs.json'),
    'GC':  dict(c='MGC', usd=10.0,      tick_usd=1.0,   comm=1.6, src='contract_specs.json outside_panel_specs.GC.micro; fee 2 x $0.80 (prop_lucid), cost 3.60 as scripts/gold_crude/stage_m.py'),
    'SI':  dict(c='SIL', usd=1000.0,    tick_usd=5.0,   comm=1.6, src='scripts/gold_crude/stage_m_si.py: SIL $1,000 a dollar, tick 0.005, cost 11.60 (gold fee convention, SIL fee unconfirmed)'),
    'CL':  dict(c='MCL', usd=100.0,     tick_usd=1.0,   comm=1.0, src='contract_specs.json outside_panel_specs.CL.micro; fee 2 x $0.50 (prop_lucid)'),
}
# Owner edit before any outcome (2026-12-15): the three index micros use the house research cost = commission + FOUR ticks (NQ $4, ES $7, RTY $4: register rows 432 / 436), the rest two.
COST_TICKS = {'NQ': 4, 'ES': 4, 'RTY': 4}
for _r, _s in SPECS.items(): _s['cost'] = _s['comm'] + COST_TICKS.get(_r, 2) * _s['tick_usd']


# ------------------------------------------------------------------ small helpers
def to_utc(days, clock, extra_min=0):
    """UTC instants of `clock` (+ extra_min) New York wall time on each date (naive wall time localised: daylight saving handled by the zone)."""
    hh, mm = int(clock[:2]), int(clock[3:])
    return (pd.DatetimeIndex(days) + pd.Timedelta(hours=hh, minutes=mm + extra_min)).tz_localize(ET).tz_convert('UTC')


def ns(idx): return pd.DatetimeIndex(idx).as_unit('ns').asi8
MIN = 60 * 10 ** 9


def assert_cut(df):
    """The held-back rule: no trade date after 2025-05-16 and no bar later than 2025-05-16 17:00 New York."""
    if len(df) == 0: return
    assert pd.Timestamp(df.trade_date.max()) <= CUT, f'bars dated after {CUT.date()} loaded: {df.trade_date.max()}'
    assert df.index.max() <= (CUT + pd.Timedelta(hours=17)).tz_localize(ET).tz_convert('UTC'), 'bar timestamp after the cut'


def market_start(root):
    mf = json.load(open(f'{ROOT}/scratch/quant/panel/manifest.json'))['vault_before']
    return pd.Timestamp(mf[root]) if root in mf else DEFAULT_START


def load_bars(root, cols, d0=None, d1=None):
    """Bars of one market, filtered by trade_date at read time (pyarrow filter). Refuses a date after 2025-05-16 and one before the market's own start."""
    d0 = market_start(root) if d0 is None else pd.Timestamp(d0)
    d1 = CUT if d1 is None else pd.Timestamp(d1)
    if d1 > CUT: raise ValueError(f'refused: end date {d1.date()} is after {CUT.date()}')
    if d0 < market_start(root): raise ValueError(f'refused: start {d0.date()} is before the market start {market_start(root).date()}')
    df = pd.read_parquet(f'{SC}/stitched_1m_{root}.parquet', columns=list(cols) + ['trade_date'],
                         filters=[('trade_date', '>=', d0), ('trade_date', '<=', d1)])
    assert_cut(df)
    assert df.index.is_monotonic_increasing and df.index.tz is not None
    return df


def adr20(df):
    """Mean full-session (trade date) high - low of the PRIOR 20 sessions, at least 15 present; the day itself is shifted out."""
    g = df.groupby('trade_date'); r = g.high.max() - g.low.min()
    r.index = pd.DatetimeIndex(r.index)
    return r.shift(1).rolling(WIN, min_periods=MIN_SESS).mean()


class Bars:
    """Numpy view of one market's minute bars, sorted by start time."""
    def __init__(self, df):
        self.st = ns(df.index)
        for k in ('open', 'high', 'low', 'close', 'volume'):
            if k in df.columns: setattr(self, k, df[k].to_numpy(float))

    def price_at(self, t):
        """Close of the newest bar that STARTED at or before t - 1 min (so it is complete at t), at most TOL min old. NaN if none."""
        t = np.asarray(t, dtype='int64'); i = np.searchsorted(self.st, t - MIN, side='right') - 1
        ok = i >= 0; ic = np.where(ok, i, 0)
        age = t - (self.st[ic] + MIN)
        return np.where(ok & (age <= TOL * MIN), self.close[ic], np.nan)

    def open_at(self, t):
        """Open of the bar that starts exactly at t (NaN if there is none)."""
        t = np.asarray(t, dtype='int64'); i = np.searchsorted(self.st, t); ic = np.minimum(i, len(self.st) - 1)
        return np.where((i < len(self.st)) & (self.st[ic] == t), self.open[ic], np.nan)

    def vol_at(self, t):
        t = np.asarray(t, dtype='int64'); i = np.searchsorted(self.st, t); ic = np.minimum(i, len(self.st) - 1)
        return np.where((i < len(self.st)) & (self.st[ic] == t), self.volume[ic], 0.0)

    def count(self, t_lo, t_hi):
        return np.searchsorted(self.st, np.asarray(t_hi, dtype='int64')) - np.searchsorted(self.st, np.asarray(t_lo, dtype='int64'))

    def hilo(self, t_lo, t_hi):
        """High and low over bars that start in [t_lo, t_hi); NaN where there are none."""
        a = np.searchsorted(self.st, np.asarray(t_lo, dtype='int64')); b = np.searchsorted(self.st, np.asarray(t_hi, dtype='int64'))
        hi = np.full(len(a), np.nan); lo = np.full(len(a), np.nan)
        for j in range(len(a)):
            if b[j] > a[j]: hi[j] = self.high[a[j]:b[j]].max(); lo[j] = self.low[a[j]:b[j]].min()
        return hi, lo


# ------------------------------------------------------------------ calendar (step A.0)
DATE_LINE = re.compile(r'^(\d{4}-\d{2}-\d{2})\s*$')


def read_dates(path):
    """Archive files are untrusted text: only lines that are exactly a date are used."""
    out = set()
    with open(path, 'r', errors='replace') as f:
        for line in f:
            m = DATE_LINE.match(line)
            if m:
                try: out.add(pd.Timestamp(m.group(1)))
                except ValueError: pass
    return out


def db_events():
    """The one read-only SELECT of event_calendar (copied from scripts/gold_crude/gold_ppi_reaction.py events()). Needs the environment from .env."""
    r = subprocess.run(['node', '-e', "import('./server/db.js').then(async m=>{const r=await m.query(\"SELECT event_date::text d, event_type t FROM event_calendar\");console.log(JSON.stringify(r.rows));process.exit(0)})"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ})
    if r.returncode != 0: sys.exit('event_calendar could not be read (run after: set -a; . ./.env; set +a): ' + r.stderr[-300:])
    rows = json.loads([l for l in r.stdout.splitlines() if l.startswith('[')][-1])
    return pd.DataFrame({'event_date': pd.to_datetime([x['d'] for x in rows]), 'event_type': [x['t'] for x in rows]})


def build_calendar(db=None):
    """Rows (date, report, clock, source), dates CAL_START..CUT, no volume filter. Official sources first; the archive only for dates after the official reach (CPI / NFP / PPI)."""
    csv = pd.read_csv(f'{ROOT}/scripts/stat_model/data/event_calendar_2016_2022.csv'); csv['event_date'] = pd.to_datetime(csv.event_date)
    db = db_events() if db is None else db
    ppi = pd.read_csv(f'{ROOT}/scripts/gold_crude/data/ppi_release_dates.csv'); ppi['d'] = pd.to_datetime(ppi.release_date)
    rows = []
    def add(rep, dates, src):
        for d in dates:
            if CAL_START <= d <= CUT: rows.append((d, rep, CLOCK[rep], src))
    for rep, et in (('CPI', 'CPI'), ('NFP', 'NFP'), ('FOMC', 'FOMC_DECISION')):
        c = set(csv.event_date[csv.event_type == et]); add(rep, c, 'event_calendar_2016_2022.csv')
        add(rep, set(db.event_date[db.event_type == et]) - c, 'event_calendar table')
    add('PPI', set(ppi.d), 'ppi_release_dates.csv')
    off = pd.DataFrame(rows, columns=['date', 'report', 'clock', 'source'])
    for rep, rid in ARCHIVE_FALLBACK.items():   # only dates later than the official reach for that report
        reach = off.date[off.report == rep].max()
        add(rep, {d for d in read_dates(f'{ARCH_DIR}/dates_{rid}.txt') if pd.isna(reach) or d > reach}, f'archive dates_{rid}.txt (after official reach)')
    for rep, rid in ARCHIVE.items(): add(rep, read_dates(f'{ARCH_DIR}/dates_{rid}.txt'), f'archive dates_{rid}.txt')
    cal = pd.DataFrame(rows, columns=['date', 'report', 'clock', 'source']).drop_duplicates(['date', 'report']).sort_values(['report', 'date']).reset_index(drop=True)
    return cal[cal.date.dt.dayofweek < 5].reset_index(drop=True)   # a weekend posting is never a release minute on the tape


def with_shared(cal):
    """n_at_clock = how many listed reports share this date AND clock (a day with 2 reports at one clock counts for both and is flagged)."""
    cal = cal.copy(); cal['n_at_clock'] = cal.groupby(['date', 'clock']).report.transform('count'); return cal


# ------------------------------------------------------------------ step A: volume only
AX = pd.bdate_range('2016-08-26', CUT)       # the one date axis (every market starts on or after 2016-08-26)


def vol_tables(df):
    """One row per (trade date, clock): volume of the bar that STARTS at the clock minute (0 if no bar), bars within +-5 min, 'open' = >= 3 of them,
    median of the same minute over the prior 20 sessions (>= 15 present, closed sessions are NaN), ratio = vol0 / median. Uses only volume + trade_date."""
    B = Bars(df); days = pd.DatetimeIndex(sorted(df.trade_date.unique())); days = days[days.dayofweek < 5]; out = []
    for c in CLOCKS:
        t0 = ns(to_utc(days, c)); v = B.vol_at(t0); nb = B.count(t0 - 5 * MIN, t0 + 5 * MIN); op = nb >= 3
        med = pd.Series(np.where(op, v, np.nan), index=days).shift(1).rolling(WIN, min_periods=MIN_SESS).median().to_numpy()
        ratio = np.where(op & (med > 0), v / np.where(med > 0, med, np.nan), np.nan)
        out.append(pd.DataFrame(dict(date=days, clock=c, vol0=v, nb=nb, open=op, med20=med, ratio=ratio)))
    return pd.concat(out, ignore_index=True)


def ordinary_q90(vt, listed):
    """90th percentile of the volume ratio on ordinary days (open, valid ratio, no listed report at that clock), per clock."""
    q = {}
    for c in CLOCKS:
        s = vt[(vt.clock == c) & vt.ratio.notna() & ~vt.date.isin(listed[c])].ratio
        q[c] = float(np.quantile(s, 0.9)) if len(s) >= 50 else float('nan')
    return q


def keep_dates(cal_rep, es_vt, es_q90):
    """Step A.1: keep a listed date only if the ES release-minute volume ratio is above the 90th percentile of ES ordinary days at that clock."""
    clock = cal_rep.clock.iloc[0]; es = es_vt[es_vt.clock == clock].set_index('date').ratio
    kept, dropped = [], []
    for d, n in zip(cal_rep.date, cal_rep.n_at_clock):
        r = es.get(d, np.nan)
        if not np.isfinite(r): dropped.append(dict(date=str(d.date()), es_ratio=None, reason='no ES ratio (outside ES data, ES closed, or under 15 prior sessions)'))
        elif r > es_q90[clock]: kept.append(dict(date=str(d.date()), es_ratio=round(float(r), 3), n_at_clock=int(n)))
        else: dropped.append(dict(date=str(d.date()), es_ratio=round(float(r), 3), reason='ES ratio not above the ordinary-day 90th percentile'))
    return kept, dropped


def keep_cell(vt_m, q_m, clock, kept_dates):
    """Step A.2: a report x market cell is kept if the market's own median ratio on the kept dates is above its ordinary 90th percentile and PICK >= 30, CHECK >= 20."""
    r = vt_m[vt_m.clock == clock].set_index('date').ratio.reindex(pd.DatetimeIndex(kept_dates)).dropna()
    npk, nck = int((r.index <= PICK_END).sum()), int((r.index > PICK_END).sum())
    med = float(r.median()) if len(r) else float('nan')
    if len(r) == 0: why = 'no data'
    elif not med > q_m[clock]: why = 'median ratio not above the ordinary 90th percentile'
    elif npk < MIN_PICK: why = f'fewer than {MIN_PICK} kept dates in PICK'
    elif nck < MIN_CHECK: why = f'fewer than {MIN_CHECK} kept dates in CHECK'
    else: why = None
    return dict(n_pick=npk, n_check=nck, median_ratio=None if not np.isfinite(med) else round(med, 3), q90=round(q_m[clock], 3), kept=why is None, reason=why,
                ratios={str(d.date()): round(float(x), 3) for d, x in r.items()})


def listed_by_clock(cal):
    return {c: set(cal.date[cal.clock == c]) for c in CLOCKS}


def stage_calendar():
    cal = build_calendar(); os.makedirs(OUT, exist_ok=True); cal.to_csv(f'{OUT}/calendar.csv', index=False)
    assert cal.date.max() <= CUT
    cal['year'] = cal.date.dt.year; t = cal.pivot_table(index='report', columns='year', values='date', aggfunc='count', fill_value=0).reindex(REPORTS)
    t['total'] = t.sum(axis=1); t.insert(0, 'clock', [CLOCK[r] for r in t.index])
    print('listed dates a report and a year (2016-01-01..2025-05-16, weekdays; before any volume filter)'); print(t.to_string())
    print('\nsource a report'); print(cal.groupby(['report', 'source']).size().to_string())
    sh = with_shared(cal); print('\ndates with 2+ reports at the same clock (count per report):'); print(sh[sh.n_at_clock > 1].groupby('report').size().reindex(REPORTS).fillna(0).astype(int).to_string())
    print(f'\nwrote {OUT}/calendar.csv ({len(cal)} rows)')


def stage_clock():
    cal = with_shared(pd.read_csv(f'{OUT}/calendar.csv', parse_dates=['date'])); listed = listed_by_clock(cal)
    vts, q90 = {}, {}
    for root in MARKETS:
        df = load_bars(root, ['volume']); vt = vol_tables(df); del df
        vt.to_parquet(f'{OUT}/vol_{root}.parquet', index=False); vts[root] = vt; q90[root] = ordinary_q90(vt, listed)
    res = dict(q90=q90, reports={}, cells={})
    for rep in REPORTS:
        cr = cal[cal.report == rep]; kept, dropped = keep_dates(cr, vts['ES'], q90['ES'])
        res['reports'][rep] = dict(clock=CLOCK[rep], n_listed=int(len(cr)), n_kept=len(kept), kept=kept, dropped=dropped)
        kd = [k['date'] for k in kept]; res['cells'][rep] = {m: keep_cell(vts[m], q90[m], CLOCK[rep], kd) for m in MARKETS}
    json.dump(res, open(f'{OUT}/clock.json', 'w'), indent=1)
    print('ES ordinary-day 90th percentile of the release-minute volume ratio:', {c: round(v, 2) for c, v in q90['ES'].items()})
    print('\nstep A.1  kept dates a report (ES volume ratio filter)'); print(f'{"report":8s}{"clock":6s}{"listed":>7s}{"kept":>6s}{"keptPICK":>9s}{"keptCHECK":>10s}{"kept>1rep":>10s}')
    for rep in REPORTS:
        r = res['reports'][rep]; kd = pd.to_datetime([k['date'] for k in r['kept']])
        print(f'{rep:8s}{r["clock"]:6s}{r["n_listed"]:7d}{r["n_kept"]:6d}{int((kd <= PICK_END).sum()):9d}{int((kd > PICK_END).sum()):10d}{sum(k["n_at_clock"] > 1 for k in r["kept"]):10d}')
    print('\nstep A.2  cells: kept dates PICK/CHECK where the cell is kept; else a code  m = median ratio not above q90, p = <30 PICK, c = <20 CHECK, - = no data')
    print(f'{"report":8s}' + ''.join(f'{m:>9s}' for m in MARKETS)); nk = 0; code = {'median ratio not above the ordinary 90th percentile': 'm', f'fewer than {MIN_PICK} kept dates in PICK': 'p', f'fewer than {MIN_CHECK} kept dates in CHECK': 'c', 'no data': '-'}
    for rep in REPORTS:
        row = ''
        for m in MARKETS:
            c = res['cells'][rep][m]; nk += c['kept']
            row += f'{(str(c["n_pick"]) + "/" + str(c["n_check"])) if c["kept"] else code[c["reason"]] + " " + str(c["n_pick"]) + "/" + str(c["n_check"]):>9s}'
        print(f'{rep:8s}{row}')
    print('\nmedian own ratio on the kept dates / ordinary q90 (m-coded cells show why)')
    print(f'{"report":8s}' + ''.join(f'{m:>11s}' for m in MARKETS))
    for rep in REPORTS: print(f'{rep:8s}' + ''.join(f'{str(res["cells"][rep][m]["median_ratio"]) + "/" + str(res["cells"][rep][m]["q90"]):>11s}' for m in MARKETS))
    print(f'\nkept cells: {nk} of {len(REPORTS) * len(MARKETS)}; wrote {OUT}/clock.json and vol_<ROOT>.parquet')


# ------------------------------------------------------------------ step B / C building blocks (price tables: size and run only)
def px_table(df, A, clock, days):
    """Per date, for one clock: p0 (price at t0), p5, entry (open of the bar starting t0+5), e1, e2 (exits), adr, plus first-5-minute and later windows (size map only)."""
    B = Bars(df); o5, o1, o2 = offsets(clock); t0 = ns(to_utc(days, clock)); m5, m1, m2 = o5 * MIN, o1 * MIN, o2 * MIN
    h5, l5 = B.hilo(t0, t0 + m5); hn, ln = B.hilo(t0 + m5, t0 + m5 + 60 * MIN); h60, l60 = B.hilo(t0 + m5, t0 + m1); h120, l120 = B.hilo(t0 + m5, t0 + m2)
    return pd.DataFrame(dict(p0=B.price_at(t0), p5=B.price_at(t0 + m5), entry=B.open_at(t0 + m5), e1=B.price_at(t0 + m1), e2=B.price_at(t0 + m2),
                             adr=A.reindex(days).to_numpy(), h5=h5, l5=l5, hn=hn, ln=ln, h60=h60, l60=l60, h120=h120, l120=l120), index=days)


def xs_from_px(px):
    """WITH points and x = side x (exit - entry) / ADR20 at H1, H2. side = sign(p5 - p0); a zero first reaction is skipped (NaN)."""
    s = np.sign(px.p5 - px.p0).replace(0, np.nan)
    pts = np.vstack([(s * (px.e1 - px.entry)).to_numpy(), (s * (px.e2 - px.entry)).to_numpy()])
    return pts / px.adr.to_numpy()[None, :], pts


def welch(n1, s1, q1, n2, s2, q2):
    with np.errstate(all='ignore'):
        v1 = (q1 - s1 * s1 / n1) / (n1 - 1); v2 = (q2 - s2 * s2 / n2) / (n2 - 1)
        t = (s1 / n1 - s2 / n2) / np.sqrt(v1 / n1 + v2 / n2)
    return np.where((n1 >= 2) & (n2 >= 2) & np.isfinite(t), t, np.nan)


def scan(X, per, O, M, m_in_o):
    """Pick-then-check for ONE cell and K report-day masks at once.
    X (2,N): WITH x at H1, H2 (NaN invalid); per (N,): 0 = PICK date, 1 = CHECK date, -1 outside; O (N,): ordinary at this clock (no listed report); M (K,N) 0/1 report-day masks.
    m_in_o: the masks are subsets of O (null draws), so their days are taken out of the control. Effect t = Welch t of (report days - ordinary days).
    Candidates 0..3 = WITH-H1, WITH-H2, AGAINST-H1, AGAINST-H2 (AGAINST x = -WITH x, its t = -t). PICK chooses the largest PICK t; CHECK scores that one choice on CHECK dates only."""
    valid = np.isfinite(X); Z = np.where(valid, X, 0.0); out = {}
    for p, name in ((0, 'pick'), (1, 'check')):
        sel = per == p; V = valid[:, sel].astype(float); Zs = Z[:, sel]; Ms = M[:, sel]
        n, S, Q = Ms @ V.T, Ms @ Zs.T, Ms @ (Zs ** 2).T
        Ov = O[sel][None, :] & valid[:, sel]; nO, SO, QO = Ov.sum(1)[None, :].astype(float), (Zs * Ov).sum(1)[None, :], ((Zs ** 2) * Ov).sum(1)[None, :]
        if m_in_o: nO, SO, QO = nO - n, SO - S, QO - Q
        t = welch(n, S, Q, nO, SO, QO); out[name] = np.hstack([t, -t]); out['n_' + name] = n
    ch = np.where(np.isfinite(out['pick']), out['pick'], -np.inf); c = ch.argmax(1); none = ~np.isfinite(ch.max(1))
    ct = out['check'][np.arange(len(c)), c]; out.update(choice=c, pick_t=np.where(none, np.nan, ch.max(1)), check_t=np.where(none, np.nan, ct), none=none)
    return out


def draw_masks(n_by_year, pool, years, K, rng):
    """K random report-day sets: per calendar year, the same number of days as the report has kept, drawn without replacement from the ordinary pool."""
    M = np.zeros((K, len(pool)))
    for y, n in n_by_year.items():
        idx = np.flatnonzero(pool & (years == y)); n = min(int(n), len(idx))
        if n == 0: continue
        sub = np.zeros((K, len(idx))); np.put_along_axis(sub, np.argsort(rng.random((K, len(idx))), axis=1)[:, :n], 1.0, axis=1); M[:, idx] = sub
    return M


def real_detail(sc, X, pts, per, O, mask, root):
    """Numbers for one real cell (K = 1): choice, n, halves (picked sign, effect in each half of the CHECK window) and dollars a trade after cost (report CHECK days only)."""
    c = int(sc['choice'][0]); h, d = c % 2, (1.0 if c < 2 else -1.0)
    xv = d * X[h]; ok = np.isfinite(xv); rep = (mask > 0) & ok & (per == 1); ctrl = O & ok & (per == 1)
    mid = pd.Timestamp('2022-01-01') + (CUT - pd.Timestamp('2022-01-01')) / 2; first = AX <= mid; halves = []
    for hs in (first, ~first):
        a, b = rep & hs, ctrl & hs
        halves.append(float(xv[a].mean() - xv[b].mean()) if a.sum() >= 2 and b.sum() >= 2 else float('nan'))
    usd = d * pts[h][rep] * SPECS[root]['usd'] - SPECS[root]['cost']
    return dict(dir='WITH' if d > 0 else 'AGAINST', horizon='H1' if h == 0 else 'H2', pick_t=float(sc['pick_t'][0]), check_t=float(sc['check_t'][0]),
                n_pick=int(sc['n_pick'][0][h]), n_check=int(sc['n_check'][0][h]), halves=halves, halves_ok=bool(all(np.isfinite(halves)) and all(x > 0 for x in halves)),
                usd_trade=float(usd.mean()) if len(usd) else float('nan'), mean_x_check=float(xv[rep].mean()) if rep.sum() else float('nan'))


# ------------------------------------------------------------------ steps B and C (DO NOT RUN before the owner has logged the research look)
def need_look():
    v = os.environ.get('RELEASE_GRID_LOOK_ID')
    if not v: sys.exit('refused: RELEASE_GRID_LOOK_ID is not set (the owner logs the research look first, then sets it)')
    print('RELEASE_GRID_LOOK_ID =', v); return v


def clean(o):
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


def single_mask(kept):
    """Kept dates (list of dict date / n_at_clock) as masks on AX: all kept, and kept on days where only ONE listed report sits at that clock."""
    a, s = np.zeros(len(AX)), np.zeros(len(AX))
    for k in kept:
        i = AX.get_loc(pd.Timestamp(k['date'])); a[i] = 1.0; s[i] = 1.0 if k['n_at_clock'] == 1 else 0.0
    return a, s


def load_grid():
    cal = with_shared(pd.read_csv(f'{OUT}/calendar.csv', parse_dates=['date'])); clk = json.load(open(f'{OUT}/clock.json')); listed = listed_by_clock(cal)
    O = {c: ~AX.isin(listed[c]) for c in CLOCKS}
    cells = [(r, m) for r in REPORTS for m in MARKETS if clk['cells'][r][m]['kept']]
    return cal, clk, O, cells


def per_market(cells, fn):
    """Load ONE market at a time (price columns only), build its per-clock price tables on the AX axis for every clock that has a kept cell, hand them to fn, free."""
    clocks = sorted({CLOCK[r] for r, _ in cells})
    for root in MARKETS:
        df = load_bars(root, ['open', 'high', 'low', 'close']); A = adr20(df); days = A.index[A.index.dayofweek < 5]
        for c in clocks: fn(root, c, px_table(df, A, c, days).reindex(AX))
        del df


def stage_size():
    need_look(); cal, clk, O, cells = load_grid(); res = {}
    def fn(root, c, px):
        reps = [r for r, m in cells if m == root and CLOCK[r] == c]
        if not reps: return
        side = np.sign(px.p5 - px.p0).replace(0, np.nan); f5 = (px.h5 - px.l5) / px.adr; nx = (px.hn - px.ln) / px.adr
        up = side > 0; st60 = pd.Series(np.where(up, px.h60 <= px.h5, px.l60 >= px.l5), index=px.index).where(side.notna() & px.h60.notna())
        st120 = pd.Series(np.where(up, px.h120 <= px.h5, px.l120 >= px.l5), index=px.index).where(side.notna() & px.h120.notna())
        def summ(msk):
            m = msk & f5.notna().to_numpy() & nx.notna().to_numpy()
            return dict(n=int(m.sum()), first5_median=float(f5[m].median()), first5_mean=float(f5[m].mean()), next60_median=float(nx[m].median()), next60_mean=float(nx[m].mean()),
                        stands60=float(st60[m].mean()), stands120=float(st120[m].mean()))
        for r in reps:
            km = np.zeros(len(AX), bool); km[AX.get_indexer(pd.to_datetime([k['date'] for k in clk['reports'][r]['kept']]))] = True
            res.setdefault(r, {})[root] = dict(report=summ(km), ordinary=summ(O[c]))
    per_market(cells, fn); json.dump(clean(res), open(f'{OUT}/size.json', 'w'), indent=1)
    print('size map (described, not a counted test): report days vs ordinary days at the same clock, in shares of ADR20')
    print(f'{"cell":14s}{"n":>5s}{"f5 med rep/ord":>18s}{"n60 med rep/ord":>18s}{"stand60 rep/ord":>18s}{"stand120 rep/ord":>18s}')
    for r in REPORTS:
        for m, v in res.get(r, {}).items():
            a, b = v['report'], v['ordinary']
            print(f'{r + "/" + m:14s}{a["n"]:5d}{a["first5_median"]:9.3f}/{b["first5_median"]:.3f}{a["next60_median"]:10.3f}/{b["next60_median"]:.3f}{a["stands60"]:10.2f}/{b["stands60"]:.2f}{a["stands120"]:11.2f}/{b["stands120"]:.2f}')
    print('wrote', f'{OUT}/size.json')


def stage_run():
    look = need_look(); cal, clk, O, cells = load_grid(); N = len(AX)
    per = np.where(AX <= PICK_END, 0, 1); years = AX.year.to_numpy(); XS = {}
    def fn(root, c, px): XS[(root, c)] = xs_from_px(px)
    per_market(cells, fn)
    real, single, null_max, null_cnt = {}, {}, np.full(K_NULL, -np.inf), np.zeros(K_NULL)
    for r in REPORTS:
        rc = [m for rr, m in cells if rr == r]
        if not rc: continue
        c = CLOCK[r]; kept = clk['reports'][r]['kept']; a, s = single_mask(kept)
        for m in rc:
            X, pts = XS[(m, c)]
            sc = scan(X, per, O[c], a[None, :], False); sd = scan(X, per, O[c], s[None, :], False)
            real[(r, m)] = dict(real_detail(sc, X, pts, per, O[c], a, m) if not sc['none'][0] else dict(none=True),
                                flags=dict(kept_dates=len(kept), kept_on_shared_clock_days=int(sum(k['n_at_clock'] > 1 for k in kept))),
                                single_report_days_only=(dict(real_detail(sd, X, pts, per, O[c], s, m)) if not sd['none'][0] else dict(none=True)))
        es_ok = np.isfinite(XS[('ES', c)][0]).all(0); pool = O[c] & es_ok
        nby = pd.Series([pd.Timestamp(k['date']).year for k in kept]).value_counts().to_dict()
        M = draw_masks(nby, pool, years, K_NULL, np.random.default_rng([SEED, REPORTS.index(r)]))   # ONE draw a report, shared by all markets
        for m in rc:
            tc = scan(XS[(m, c)][0], per, O[c], M, True)['check_t']
            null_max = np.fmax(null_max, np.where(np.isfinite(tc), tc, -np.inf)); null_cnt += (np.nan_to_num(tc, nan=-9) >= 2)
    q_max, q_cnt = float(np.quantile(null_max[np.isfinite(null_max)], 0.9)), float(np.quantile(null_cnt, 0.9))
    for k, v in real.items():
        v['pass'] = bool(not v.get('none') and v['check_t'] > q_max and v['halves_ok'] and v['usd_trade'] > 0)
    live = {k: v for k, v in real.items() if not v.get('none')}; n_ge2 = int(sum(v['check_t'] >= 2 for v in live.values()))
    passes = [k for k, v in live.items() if v['pass']]
    verdict = 'PASS' if passes else ('LEAN' if n_ge2 > q_cnt else 'NOT SHOWN')
    top = sorted(live, key=lambda k: -live[k]['check_t'])[:5]
    out = dict(look_id=look, family=FAMILY, seed=SEED, k_null=K_NULL, null_q90_max_t=q_max, null_q90_count_t_ge_2=q_cnt, real_max_check_t=max((v['check_t'] for v in live.values()), default=None),
               real_count_t_ge_2=n_ge2, n_cells=len(cells), verdict=verdict, passing_cells=['/'.join(k) for k in passes], lean_top_cells=['/'.join(k) for k in top] if verdict == 'LEAN' else [],
               null_share_max_ge_real=float((null_max >= max((v['check_t'] for v in live.values()), default=np.inf)).mean()),
               context_splits='not computed here: described for a PASS / LEAN cell only (VIX9D / VIX, VXN / VIX, relative volume), by the owner',
               cells={f'{r}/{m}': v for (r, m), v in real.items()})
    json.dump(clean(out), open(f'{OUT}/result.json', 'w'), indent=1)
    print(f'null (K={K_NULL}): 90th percentile of the largest CHECK t = {q_max:.3f}; 90th percentile of the count of cells with t >= 2 = {q_cnt:.1f}')
    print(f'real: cells {len(cells)}, largest CHECK t {out["real_max_check_t"]}, cells with CHECK t >= 2: {n_ge2};  VERDICT: {verdict}')
    print(f'{"cell":14s}{"pick":>12s}{"PICKt":>7s}{"CHECKt":>7s}{"nChk":>5s}{"half1":>7s}{"half2":>7s}{"$/trade":>9s}{"singleT":>8s}')
    for k in sorted(live, key=lambda k: -live[k]['check_t'])[:25]:
        v = live[k]; sg = v['single_report_days_only']
        print(f'{"/".join(k):14s}{v["dir"] + "-" + v["horizon"]:>12s}{v["pick_t"]:7.2f}{v["check_t"]:7.2f}{v["n_check"]:5d}{v["halves"][0]:7.2f}{v["halves"][1]:7.2f}{v["usd_trade"]:9.2f}{(sg["check_t"] if not sg.get("none") else float("nan")):8.2f}')
    print('wrote', f'{OUT}/result.json')


# ------------------------------------------------------------------ selftest (synthetic data only)
def mk_bars(day, base=100.0, over=None, lo='08:00', hi='16:30', vol=100.0, only=None):
    """Synthetic minute bars of one New York day (flat at `base`), bars stamped at their START; over = {'HH:MM': (o, h, l, c[, v])}; only = list of 'HH:MM' to keep."""
    w = pd.date_range(f'{day} {lo}', f'{day} {hi}', freq='1min'); df = pd.DataFrame(dict(open=base, high=base, low=base, close=base, volume=vol), index=w)
    for k, v in (over or {}).items(): df.loc[pd.Timestamp(f'{day} {k}')] = list(v) + [vol] * (5 - len(v))
    if only is not None: df = df.loc[[pd.Timestamp(f'{day} {k}') for k in only]]
    df.index = df.index.tz_localize(ET).tz_convert('UTC'); df['trade_date'] = pd.Timestamp(day); return df


def selftest():
    n = {'ok': 0, 'all': 0}
    def chk(name, cond):
        n['all'] += 1; n['ok'] += bool(cond); print(('PASS ' if cond else 'FAIL ') + name)
    close = lambda a, b, e=1e-9: abs(a - b) < e
    # (0) spec table against the contract json
    cs = json.load(open(f'{ROOT}/scripts/quant/contract_specs.json'))
    ok = True
    for r, s in SPECS.items():
        mi = cs['roots'][r]['full' if r == 'ZN' else 'micro'] if r in cs['roots'] else (cs['outside_panel_specs'][r]['micro'] if r in cs['outside_panel_specs'] else None)
        if mi is None: continue
        tu = mi.get('tick_usd', mi['tick'] * mi['usd_per_point']); ok &= close(mi['usd_per_point'], s['usd']) and close(tu, s['tick_usd'])
    chk('0 cost table agrees with contract_specs.json (usd a point, tick dollars) for NQ ES RTY ZN 6E GC CL', ok)
    chk('0 costs: NQ 4.00, ES 7.00, RTY 4.00 (house research cost)', [SPECS[r]['cost'] for r in ('NQ', 'ES', 'RTY')] == [4.0, 7.0, 4.0])
    chk('0 costs: NQ 4.00, GC 3.60, SI 11.60, 6J 4.50, CL 3.00 (house stage scripts)', [SPECS[r]['cost'] for r in ('NQ', 'GC', 'SI', '6J', 'CL')] == [4.0, 3.6, 11.6, 4.5, 3.0])
    # (1) price-at-time rule
    d = mk_bars('2019-01-15', over={'08:29': (100, 100, 100, 100.5), '08:30': (101, 999, 0, 999), '08:34': (100.5, 100.5, 100.5, 103.0), '08:35': (103.5, 103.5, 103.5, 104)})
    B = Bars(d); t0 = ns(to_utc(pd.DatetimeIndex(['2019-01-15']), '08:30'))
    chk('1 price at t0 = close of the bar that STARTS at t0-1 (100.5), not the release-minute bar (999)', close(B.price_at(t0)[0], 100.5))
    chk('1 price at t0+5 = close of the bar starting 08:34 (103.0); entry = open of the bar starting 08:35 (103.5)', close(B.price_at(t0 + 5 * MIN)[0], 103.0) and close(B.open_at(t0 + 5 * MIN)[0], 103.5))
    dg = mk_bars('2019-01-15', only=[f'08:{m:02d}' for m in range(0, 20)]); chk('1 a price older than 5 minutes is NaN (stale tape never used)', np.isnan(Bars(dg).price_at(t0)[0]))
    w1, w2 = to_utc(pd.DatetimeIndex(['2019-01-15', '2019-07-16']), '08:30'); chk('1 daylight saving: 08:30 ET is 13:30 UTC in January, 12:30 UTC in July', (w1.hour, w2.hour) == (13, 12))
    # (2) r0, side, entry, exits, x on a hand-built day (WITH and AGAINST); days: A up, B down (July), C zero reaction, ADR20 = 20
    dA = mk_bars('2019-01-15', over={'08:29': (100,) * 3 + (100,), '08:34': (100, 103, 100, 103.0), '08:35': (103.5, 103.5, 103.5, 103.5), '09:29': (106,) * 4, '10:29': (101,) * 4})
    dB = mk_bars('2019-07-16', base=200.0, over={'08:34': (200, 200, 197, 197.0), '08:35': (196.5, 196.5, 196.5, 196.5), '09:29': (195,) * 4, '10:29': (199,) * 4})
    dC = mk_bars('2019-07-17', base=300.0, over={'08:35': (300.5, 300.5, 300.5, 300.5), '09:29': (310,) * 4, '10:29': (310,) * 4})
    df = pd.concat([dA, dB, dC]); days = pd.DatetimeIndex(['2019-01-15', '2019-07-16', '2019-07-17']); A = pd.Series(20.0, index=days)
    px = px_table(df, A, '08:30', days); X, P = xs_from_px(px)
    chk('2 r0 sign / entry / exits: day A side +1 entry 103.5 H1 106 H2 101; day B side -1 entry 196.5', [px.p5.iloc[0] - px.p0.iloc[0] > 0, px.entry.iloc[0], px.e1.iloc[0], px.e2.iloc[0], px.p5.iloc[1] - px.p0.iloc[1] < 0, px.entry.iloc[1]] == [True, 103.5, 106.0, 101.0, True, 196.5])
    chk('2 WITH x: day A H1 +0.125, H2 -0.125; day B (short) H1 = -(195-196.5)/20 = +0.075, H2 = -(199-196.5)/20 = -0.125', close(X[0, 0], 0.125) and close(X[1, 0], -0.125) and close(X[0, 1], 0.075) and close(X[1, 1], -0.125))
    chk('2 a zero first reaction (day C) is skipped, not scored', np.isnan(X[:, 2]).all())
    Xa = np.tile(np.nan, (2, len(AX))); Xa[:, :3] = -X; chk('2 AGAINST x is the exact negative of WITH x (candidate 2 = -candidate 0)', close(-Xa[0, 0], X[0, 0]))
    # (3) the Fed: 14:00, exits 15:00 and 15:55
    dF = mk_bars('2019-03-20', base=50.0, over={'13:59': (50,) * 4, '14:04': (50, 52, 50, 52.0), '14:05': (52,) * 4, '14:59': (55,) * 4, '15:00': (777,) * 4, '15:54': (58,) * 4, '15:59': (999,) * 4})
    xf = px_table(dF, pd.Series(10.0, index=pd.DatetimeIndex(['2019-03-20'])), '14:00', pd.DatetimeIndex(['2019-03-20'])); XF, _ = xs_from_px(xf)
    chk('3 Fed exits: H1 = close of the 14:59 bar (55), H2 = close of the 15:54 bar (58); entry 52; x = 0.3 and 0.6', close(xf.e1.iloc[0], 55) and close(xf.e2.iloc[0], 58) and close(XF[0, 0], 0.3) and close(XF[1, 0], 0.6) and offsets('14:00') == (5, 60, 115))
    # ADR20: prior 20 sessions only, >= 15 present, the day itself excluded
    ds = pd.date_range('2019-01-01', periods=30, freq='B'); frames = []
    for i, dd in enumerate(ds): fr = mk_bars(dd.strftime('%Y-%m-%d'), over={'09:00': (100, 100 + i + 1, 100 - 0, 100)}, only=['09:00', '09:01']); frames.append(fr)
    a = adr20(pd.concat(frames)); chk('3 ADR20 = mean of prior 20 session ranges (range i is i+1): day 25 -> mean(5..24)=14.5; the day itself excluded; NaN before 15 sessions', close(a.iloc[24], np.mean(range(5, 25))) and np.isnan(a.iloc[14]) and not np.isnan(a.iloc[15]))
    # (4) control subtraction
    rng = np.random.default_rng(1); N = len(AX); perA = np.where(AX <= PICK_END, 0, 1); Oa = np.ones(N, bool)
    def world(eff_pick, eff_check, habit=0.5, seed=1):
        r = np.random.default_rng(seed); X = r.normal(habit, 1, (2, N)); m = np.zeros(N)
        ip = r.choice(np.flatnonzero(perA == 0), 60, replace=False); ic = r.choice(np.flatnonzero(perA == 1), 60, replace=False); m[ip] = m[ic] = 1
        X[0, ip] += eff_pick; X[0, ic] += eff_check; Oa2 = Oa & (m == 0); return X, m, Oa2
    X, m, O2 = world(0, 0); s0 = scan(X, perA, O2, m[None, :], False)
    X, m, O2 = world(1.0, 1.0); s1 = scan(X, perA, O2, m[None, :], False)
    chk('4 control: a habit of +0.5 on EVERY day gives no effect (|t| < 3.5 with none planted); a planted +1.0 on report days only is found (CHECK t > 4)', abs(s0['check_t'][0]) < 3.5 and s1['check_t'][0] > 4 and abs(real_detail(s1, X, np.vstack([X[0], X[1]]), perA, O2, m, 'NQ')['mean_x_check'] - 1.5) < 0.5)
    # (5) pick-then-check: PICK chooses on PICK dates only, CHECK scores on CHECK dates only
    Xp, m, O2 = world(1.0, 0.0, seed=2); sp = scan(Xp, perA, O2, m[None, :], False)
    chk('5 effect planted in PICK only: PICK picks WITH-H1 (candidate 0) with t > 4', sp['choice'][0] == 0 and sp['pick_t'][0] > 4)
    Xs = Xp.copy(); ic = np.flatnonzero((perA == 1) & (m == 1)); Xs[:, ic] = np.random.default_rng(9).normal(0.5, 1, (2, len(ic))); ss = scan(Xs, perA, O2, m[None, :], False)
    chk('5 re-drawing only the CHECK values leaves the pick and its PICK t exactly unchanged (the pick never sees CHECK)', sp['choice'][0] == ss['choice'][0] and close(sp['pick_t'][0], ss['pick_t'][0]))
    hits = sum(scan(world(1.0, 0.0, seed=100 + i)[0], perA, world(1.0, 0.0, seed=100 + i)[2], world(1.0, 0.0, seed=100 + i)[1][None, :], False)['check_t'][0] >= 2 for i in range(200))
    chk(f'5 PICK-only plant: CHECK sees t >= 2 in {hits}/200 sims (no effect there: expected 2.3% = 4.6, bound <= 16)', hits <= 16)
    Xb, m, O2 = world(1.0, 1.0, seed=3); sb = scan(Xb, perA, O2, m[None, :], False)
    chk('5 effect planted in both PICK and CHECK: picked, CHECK t > 4', sb['choice'][0] == 0 and sb['check_t'][0] > 4)
    Xc = Xp.copy(); Xc[:, perA == 0] = np.random.default_rng(5).normal(0.5, 1, (2, int((perA == 0).sum())))
    sc_ = scan(Xc, perA, O2, m[None, :], False); sc2 = scan(Xp, perA, O2, m[None, :], False)
    chk('5 re-drawing only PICK values changes the pick statistic but CHECK t of a fixed candidate is untouched (same CHECK data)', abs(sc_['pick_t'][0] - sc2['pick_t'][0]) > 1e-6 and np.allclose(sc_['check'][0], sc2['check'][0]))
    # (6) random-date null on synthetic no-effect data: share of trials whose largest CHECK t beats the null 90th percentile
    TR, KK = 300, 300; ys = AX.year.to_numpy(); rr = np.random.default_rng(77); pos = np.arange(N)
    reps = [rr.choice(pos[(AX > '2016-12-31')], 100, replace=False) for _ in range(3)]
    for i in range(3): reps[i] = np.setdiff1d(reps[i], np.concatenate(reps[:i])) if i else reps[i]
    Orep = np.ones(N, bool)
    for q in reps: Orep[q] = False
    ex_max = ex_cnt = 0
    for tr in range(TR):
        g = np.random.default_rng(1000 + tr); com = g.normal(size=(2, N)); Xm = [0.6 * com + 0.8 * g.normal(size=(2, N)) for _ in range(3)]
        real_t, null_mx, null_ct = [], np.full(KK, -np.inf), np.zeros(KK)
        for i, q in enumerate(reps):
            mr = np.zeros(N); mr[q] = 1.0; nby = pd.Series(ys[q]).value_counts().to_dict()
            Mn = draw_masks(nby, Orep, ys, KK, np.random.default_rng([5, tr, i]))
            for Xk in Xm:
                real_t.append(scan(Xk, perA, Orep, mr[None, :], False)['check_t'][0]); tc = scan(Xk, perA, Orep, Mn, True)['check_t']
                null_mx = np.fmax(null_mx, np.nan_to_num(tc, nan=-np.inf)); null_ct += (np.nan_to_num(tc, nan=-9) >= 2)
        ex_max += max(real_t) > np.quantile(null_mx, 0.9); ex_cnt += sum(t >= 2 for t in real_t) > np.quantile(null_ct, 0.9)
    lo_, hi_ = 0.10 - 3 * (0.09 / TR) ** 0.5, 0.10 + 3 * (0.09 / TR) ** 0.5
    chk(f'6 no-effect world, {TR} trials: share with largest t above the null 90th pct = {ex_max / TR:.3f}; bound 0.10 +- 3 binomial sd = [{lo_:.3f}, {hi_:.3f}]', lo_ <= ex_max / TR <= hi_)
    chk(f'6 the count rule (t >= 2 count above the null 90th pct) fires in {ex_cnt / TR:.3f} of trials; discrete counts make it at most ~10%: must be <= {hi_:.3f}', ex_cnt / TR <= hi_)
    # (7) volume-ratio date filter drops a planted fake date
    dd = pd.bdate_range('2018-01-01', '2019-12-31'); g = np.random.default_rng(3); rows = []
    real_d = list(dd[40::15][:30]); fake = dd[300]; spike = set(real_d)
    for day in dd:
        for mn in range(-5, 5):
            ts = (day + pd.Timedelta(hours=8, minutes=30 + mn)).tz_localize(ET).tz_convert('UTC'); v = (5000 if (mn == 0 and day in spike) else (1000 if mn == 0 else 100)) * g.uniform(0.85, 1.15)
            rows.append((ts, v, day))
    vf = pd.DataFrame(rows, columns=['ts', 'volume', 'trade_date']).set_index('ts'); vt = vol_tables(vf); lst = {c: set() for c in CLOCKS}; lst['08:30'] = set(real_d) | {fake}
    q = ordinary_q90(vt, lst); cr = with_shared(pd.DataFrame(dict(date=sorted(set(real_d) | {fake}), report='CPI', clock='08:30'))); kept, dropped = keep_dates(cr, vt, q)
    kd = {k['date'] for k in kept}; chk(f'7 volume filter: all {len(real_d)} real spike dates kept, the fake date (ordinary volume) dropped', kd == {str(x.date()) for x in real_d} and str(fake.date()) in {x['date'] for x in dropped})
    # (8) the loader refuses a date after 2025-05-16
    try: load_bars('NQ', ['close'], d1='2025-05-17'); ref1 = False
    except ValueError: ref1 = True
    try: assert_cut(mk_bars('2025-05-19').iloc[:5]); ref2 = False
    except AssertionError: ref2 = True
    try: load_bars('NQ', ['close'], d0='2010-01-04', d1='2010-02-01'); ref3 = False
    except ValueError: ref3 = True
    chk('8 loader refuses an end date after 2025-05-16, refuses bars dated after it, refuses a start before the market start (vault)', ref1 and ref2 and ref3)
    # (9) two reports at one clock on one date are flagged and counted for both
    cal2 = with_shared(pd.DataFrame(dict(date=pd.to_datetime(['2019-05-02', '2019-05-02', '2019-05-09']), report=['CPI', 'PPI', 'CPI'], clock='08:30')))
    kA = [dict(date='2019-05-02', n_at_clock=2), dict(date='2019-05-09', n_at_clock=1)]; aM, sM = single_mask(kA)
    chk('9 shared-clock day: n_at_clock = 2 for both reports; counted in the all-days mask for both, excluded from the single-report-days mask', list(cal2.n_at_clock) == [2, 2, 1] and aM.sum() == 2 and sM.sum() == 1)
    print(f'\nselftest: {n["ok"]}/{n["all"]} passed'); sys.exit(0 if n['ok'] == n['all'] else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'calendar': stage_calendar, 'clock': stage_clock, 'size': stage_size, 'run': stage_run}.get(st, lambda: sys.exit('stage: selftest | calendar | clock | size | run'))()
