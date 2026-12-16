"""Row 597: the report-day rolling matrix (descriptive panel + system drift alarms, not a test). Prereg docs/RELEASE_MATRIX_PREREG_20261215.md.
History = every row 595 / 596 / 601 cell (scratch/edge_plan/release_windows_all/result.json 1,062 + release_ism/result.json 144 + release_overnight/result.json 153 + release_more/result.json 162, `none` cells skipped) in its FROZEN direction, recomputed with
release_windows.collect / window_values / weekday_pool and release_grid.SPECS exactly as run_all does (hr-022; no window math here). Data to 2025-05-16 only (looks 1600 / 1602 read it already);
2025-05-17..2026-12-15 is held back and stays unread until the user says. Forward = the two report paper logs, VERDICTS AND COUNTS ONLY (forward dollars blind until 2027-06-30).
  selftest  synthetic only
  history   once: the panel (logs one EXPLORE look first; needs RELEASE_MATRIX_LOOK_ID)
  nightly   forward verdicts per cell (no new look: the forward rows are already logged and blind) -> public/release_matrix.json (no page shows it: the session owner dropped the phone card 2026-12-15)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_matrix.py <stage>"""
import datetime, json, os, subprocess, sys, tempfile
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'mining')): sys.path.insert(0, _p)
import release_grid as RG  # noqa: E402   AX, SPECS, MARKETS, CLOCK, REPORTS, listed_by_clock, single_mask, clean (hr-022)
import release_windows as RW  # noqa: E402   collect, weekday_pool, WINDOWS_ALL
import release_ism as RI  # noqa: E402   calendar() (also registers the ISM clocks in RG.CLOCK)
import release_more as RM  # noqa: E402   row 602 calendar() (FOMC_MIN / PHILLY clocks)
import evidence as EV  # noqa: E402   betting_eprocess, cusum_vs_zero

OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_matrix'); HIST_JSON = os.path.join(OUT_DIR, 'history.json'); FLAGGED = os.path.join(OUT_DIR, 'flagged.json')
PUBLIC = os.path.join(ROOT, 'public', 'release_matrix.json')
RESULTS = [('release_windows_all', None, 1600), ('release_ism', 'ism', 1602), ('release_overnight', 'overnight', 1607), ('release_more', 'more', 1609)]
FWD_WINDOWS = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_windows_forward', 'rows.parquet'); FWD_BOOK = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_book_forward', 'rows.parquet')
FORWARD_FROM, HISTORY_WINDOW = '2026-12-16', ['2016-08-26', '2025-05-16']
GAP_NOTE = "2025-05-17..2026-12-15 held back, unread (user's call)"
HELD_JSON = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_held_back', 'result.json')   # look 1603: the held-back window (2025-05-17..2026-12-14) read for EXACTLY these four cells
HELD_KEYS = ('CPI/NQ/PRE_2H', 'RETAIL/NQ/DAY_BEFORE', 'RETAIL/ES/DAY_BEFORE', 'RETAIL/RTY/DAY_BEFORE')
YEARS = list(range(2016, 2026)); LAST_N = 24
BAR = 1 / 0.10; CUSUM_H = 16; MIN_FWD = 3     # e-process bar 1/q (q 0.10); CUSUM h 16 (evidence.cusum_arl: ARL0 ~729 trades at a steady edge); a verdict needs >= 3 forward events
# Row 593 book (release_book_forward.CELLS): report, root, direction, horizon. H1 / H2 = the grid's AFTER_1H / AFTER_2H windows (same entry at +5 min, same exits).
BOOK = [('NFP', 'NQ', 'AGAINST', 'H1'), ('NFP', 'ES', 'AGAINST', 'H2'), ('NFP', 'RTY', 'AGAINST', 'H1'), ('ADP', 'ZN', 'WITH', 'H1'), ('CLAIMS', 'GC', 'WITH', 'H1'),
        ('GDP', 'SI', 'WITH', 'H2'), ('RETAIL', 'SI', 'AGAINST', 'H2'), ('PPI', '6E', 'AGAINST', 'H1')]
BOOK_KEYS = {f"{r}/{m}/{'AFTER_1H' if h == 'H1' else 'AFTER_2H'}": f'{r}/{m}' for r, m, d, h in BOOK}
SEAT_KEYS = {k for k in BOOK_KEYS if k.split('/')[0] == 'NFP'}    # the Sim1 payrolls-morning trial seats (NQ / MES / M2K, docs/EXPIRY_TRADES... blindRegistry PAYROLLS_AM_*)
SEAT_KEYS |= {'RETAIL/NQ/DAY_BEFORE', 'RETAIL/ES/DAY_BEFORE'}   # 2026-12-15 (row 598): the Sim1 retail-sales eve trial seats (RETAIL_EVE_NQ_LONG / RETAIL_EVE_MES_LONG, retailEveOrders.js); a fading seat cell is flagged like a book cell
LABEL = {'ISM_M': 'ISM manufacturing', 'ISM_S': 'ISM services', 'NFP': 'Payrolls', 'CPI': 'CPI', 'PPI': 'PPI', 'RETAIL': 'Retail sales', 'GDP': 'GDP', 'PCE': 'PCE', 'CLAIMS': 'Jobless claims',
         'HOUSING': 'Housing starts', 'ADP': 'ADP', 'INDPRO': 'Industrial production', 'JOLTS': 'JOLTS', 'UMICH': 'Michigan sentiment', 'NEWHOME': 'New home sales', 'FACTORY': 'Factory orders', 'FOMC': 'Fed decision'}


def dsign(d): return -1.0 if d in ('SHORT', 'AGAINST') else 1.0


def r2(v, k=2): return None if v is None or not np.isfinite(v) else round(float(v), k)


def hist_cell(x, pts, d, root, rmask, pool, ax, pick_end=None):
    """History numbers of ONE cell. x, pts: the cell's per-date values on ax (release_windows.collect); d: LONG/WITH +1, SHORT/AGAINST -1; rmask: report dates (kept, > 0); pool: weekday-matched ordinary days.
    Same population as release_grid.real_detail (finite x and pts, report day): usd = d * pts * $ a point - cost, one micro (SPECS). check_usd = the CHECK window alone (after PICK_END)."""
    pick_end = RG.PICK_END if pick_end is None else pick_end; sp = RG.SPECS[root]
    ok = np.isfinite(x) & np.isfinite(pts); rep = (rmask > 0) & ok; usd = np.where(ok, dsign(d) * np.where(ok, pts, 0.0) * sp['usd'] - sp['cost'], np.nan)
    u = usd[rep]; dates = ax[rep]; yrs = dates.year.to_numpy()
    per_year = [r2(u[yrs == y].mean()) if (yrs == y).any() else None for y in YEARS]; yr_n = [int((yrs == y).sum()) for y in YEARS]
    last = u[-LAST_N:]; chk = rep & (ax > pick_end); size_rep = np.abs(pts[rep]); size_ord = np.abs(pts[pool & ok])
    return dict(n=int(rep.sum()), usd=r2(u.mean()) if len(u) else None, sd=r2(u.std(ddof=1)) if len(u) > 1 else None, win=r2((u > 0).mean(), 3) if len(u) else None, per_year=per_year, yr_n=yr_n,
                last24=r2(last.mean()) if len(last) else None, last24_n=int(len(last)), check_usd=r2(usd[chk].mean()) if chk.any() else None,
                size_ratio=r2(size_rep.mean() / size_ord.mean(), 3) if len(size_rep) and len(size_ord) and size_ord.mean() > 0 else None)


def history():
    look = os.environ.get('RELEASE_MATRIX_LOOK_ID') or sys.exit('refused: RELEASE_MATRIX_LOOK_ID not set (log the EXPLORE look first, see docs/RELEASE_MATRIX_PREREG_20261215.md)')
    AX = RG.AX; per = np.where(AX <= RG.PICK_END, 0, 1); base = RG.with_shared(pd.read_csv(os.path.join(RG.OUT, 'calendar.csv'), parse_dates=['date']))
    # row 601 (look 1607): the OVERNIGHT window over every report incl. ISM, on the ISM-extended calendar exactly as release_windows.run_overnight ran it
    groups = [(base, list(RG.REPORTS), 'release_windows_all', RW.WINDOWS_ALL), (RI.calendar(), ['ISM_M', 'ISM_S'], 'release_ism', RW.WINDOWS_ALL),
              (RI.calendar(), list(RG.REPORTS) + ['ISM_M', 'ISM_S'], 'release_overnight', ['OVERNIGHT']),
              (RM.calendar(), ['FOMC_MIN', 'PHILLY'], 'release_more', RW.WINDOWS_ALL + ['OVERNIGHT'])]   # row 602 (look 1609), its own calendar (CLAIMS out, rule dates in)
    cells = sorted({(r, m) for _, reps, _, _ in groups for r in reps for m in RG.MARKETS}); print('collecting', len(cells), 'report x market pairs'); X = RW.collect(cells, None); out = {}; looks = {}
    for cal, reps, name, wins in groups:
        res = json.load(open(os.path.join(ROOT, 'scratch', 'edge_plan', name, 'result.json'))); looks[name] = res['look_id']
        listed = RG.listed_by_clock(cal); O = {c: ~AX.isin(listed[c]) for c in RG.CLOCKS}
        for r in reps:
            c = RG.CLOCK[r]; cr = cal[(cal.report == r) & cal.date.isin(AX)]; kept = [dict(date=str(dd.date()), n_at_clock=int(n)) for dd, n in zip(cr.date, cr.n_at_clock)]
            a, _ = RG.single_mask(kept); pool = RW.weekday_pool([k['date'] for k in kept], O[c])
            for m in RG.MARKETS:
                for w in wins:
                    key = f'{r}/{m}/{w}'; cell = res['cells'].get(key)
                    if cell is None or cell.get('none'): continue
                    x, pts = X[(r, m, w)]
                    out[key] = dict(report=r, root=m, window=w, dir=cell['dir'], pass_=bool(cell.get('pass')), trial=bool(cell.get('trial')), check_t=r2(cell['check_t'], 3), n_check=cell.get('n_check'),
                                    src_usd_check=r2(cell.get('usd_trade')), hist=hist_cell(x, pts, cell['dir'], m, a, pool, AX))
    os.makedirs(OUT_DIR, exist_ok=True); json.dump(dict(look_id=look, source_looks=looks, cells=out), open(HIST_JSON, 'w'), separators=(',', ':'))
    print('history cells', len(out), 'look', look); payload = assemble(out, {}, look, pd.Timestamp.now(tz=RG.ET).strftime('%Y-%m-%dT%H:%M:%S'), load_held_back()); publish(payload)


# ----------------------------------------------------------------------------------------------------------------------- forward (verdicts and counts only)
def load_forward(windows_path=FWD_WINDOWS, book_path=FWD_BOOK):
    """grid cell key -> chronological array of forward net dollars (status OK, one row per report date). The windows log is the primary source; a row 593 book cell with no windows rows falls back to the book log
    (same entry, same exits; usd_plain). Dollars stay inside this process: only n and the two verdicts ever leave it."""
    out = {}
    if os.path.exists(windows_path):
        w = pd.read_parquet(windows_path)
        if len(w):
            w = w[(w.status == 'OK') & w.usd.notna()].sort_values('date').drop_duplicates(['key', 'date'])
            for k, g in w.groupby('key'): out[k] = g.usd.to_numpy(float)
    if os.path.exists(book_path):
        b = pd.read_parquet(book_path)
        if len(b):
            b = b[(b.status == 'OK') & b.usd_plain.notna()].sort_values('day').drop_duplicates(['cell', 'day'])
            for k, g in b.groupby('cell'):
                gk = next((gk for gk, bk in BOOK_KEYS.items() if bk == k), None)
                if gk and gk not in out: out[gk] = g.usd_plain.to_numpy(float)
    return out


def load_held_back(path=HELD_JSON):
    """key -> dict(n, usd_trade, win, verdict) for the four cells look 1603 read (dollars visible: that read is done, not blind). Any other key in the file is ignored; every other cell stays 'held back, unread'."""
    try: res = json.load(open(path))
    except (OSError, ValueError): return {}
    return {k: {f: res['cells'][k].get(f) for f in ('n', 'usd_trade', 'win', 'verdict')} for k in HELD_KEYS if k in res.get('cells', {})}


def verdicts(usd, hist_mean, hist_sd):
    """-> dict(n, holding, fading). HOLDING: betting e-process on forward $ against 0 reaches 1/0.10 (anytime: the max of the path). FADING: Page CUSUM (evidence.cusum_vs_zero) with the cell's own history mean as
    the alive reference (it stops when the forward run sits near or below half of it), h = 16; only for a cell whose history mean is > 0. The SD is the cell's HISTORY SD (fixed before the forward data: predictable).
    None = not enough events (< 3) or no usable history; False = evaluated, no signal."""
    usd = np.asarray(usd, float); usd = usd[np.isfinite(usd)]; n = int(len(usd)); res = dict(n=n, holding=None, fading=None)
    if n < MIN_FWD or hist_sd is None or not np.isfinite(hist_sd) or hist_sd <= 0: return res
    e = EV.betting_eprocess(usd, sd=np.full(n, float(hist_sd))); res['holding'] = bool(np.nanmax(e) >= BAR)
    if hist_mean is not None and np.isfinite(hist_mean) and hist_mean > 0:
        _, stop = EV.cusum_vs_zero(usd[None, :], float(hist_mean), CUSUM_H, sd=float(hist_sd)); res['fading'] = bool(int(stop[0]) >= 0)   # 2-D in: evidence returns the stop index array (1-D input trips a numpy scalar cast)
    return res


def flag_fading(key, n, run=subprocess.run, state_path=FLAGGED, today=None):
    """ONE flag_decision --add per cell, the first night its verdict is FADING (HIGH); flagged.json keeps it from repeating. True when written now. n only, never forward dollars."""
    try: fl = json.load(open(state_path))
    except (OSError, ValueError): fl = {}
    if key in fl: return False
    slug = 'release_matrix_fading_' + key.replace('/', '_')
    payload = dict(slug=slug, priority='HIGH', sourceFile='docs/RELEASE_MATRIX_PREREG_20261215.md',
                   decisionText=f'Report-day matrix: {key} (a Sim1 trial seat or row 593 book cell) shows a FADING verdict on its forward paper log after {n} events (CUSUM against the cell\'s own history mean, h {CUSUM_H}). '
                                'Paper only; forward dollars stay blind until 2027-06-30. Review whether the edge changed; any change to the seat is the user\'s call.')
    r = run(['node', 'scripts/flag_decision.mjs', '--add', json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: return False
    fl[key] = str(today or datetime.date.today()); os.makedirs(os.path.dirname(state_path), exist_ok=True); json.dump(fl, open(state_path, 'w'), indent=1); return True


# ----------------------------------------------------------------------------------------------------------------------- assemble / publish
def assemble(hist_cells, fwd, look, built_at, held=None):
    """The public payload. fwd: key -> dict(n, holding, fading)."""
    cells, by_rep = {}, {}
    for key, c in hist_cells.items():
        f = fwd.get(key) or dict(n=0, holding=None, fading=None)
        cells[key] = dict(report=c['report'], root=c['root'], window=c['window'], dir=c['dir'], check_t=c['check_t'], src_usd_check=c.get('src_usd_check'), **{'pass': c['pass_']}, trial=c['trial'],
                          book=key in BOOK_KEYS, seat=key in SEAT_KEYS, hist=c['hist'], fwd=dict(n=int(f['n']), holding=f['holding'], fading=f['fading']))
        if held and key in held and key in HELD_KEYS: cells[key]['held_back'] = held[key]
    reports = [r for r in list(RG.REPORTS) + ['ISM_M', 'ISM_S'] if any(c['report'] == r for c in cells.values())]
    for r in reports:
        cs = {k: c for k, c in cells.items() if c['report'] == r}; best = {}
        for m in RG.MARKETS:
            g = [(k, c) for k, c in cs.items() if c['root'] == m]
            if g: k, c = max(g, key=lambda kc: (kc[1]['check_t'] if kc[1]['check_t'] is not None else -9, kc[1]['hist']['usd'] or -1e9)); best[m] = dict(key=k, window=c['window'], usd=c['hist']['usd'], check_t=c['check_t'])
        by_rep[r] = dict(label=LABEL.get(r, r), clock=RG.CLOCK[r], n_cells=len(cs), n_pass=sum(c['pass'] for c in cs.values()), n_trial=sum(c['trial'] for c in cs.values()), best=best,
                         fwd=dict(cells=sum(c['fwd']['n'] > 0 for c in cs.values()), max_n=max([c['fwd']['n'] for c in cs.values()] + [0]), holding=sum(c['fwd']['holding'] is True for c in cs.values()),
                                  fading=sum(c['fwd']['fading'] is True for c in cs.values())))
    payload = dict(built_at=built_at, look_id=look, history_window=HISTORY_WINDOW, gap_note=GAP_NOTE, forward_from=FORWARD_FROM, years=YEARS, cells=cells, by_report=by_rep)
    return payload


def atomic_json(obj, path, **kw):
    tmp = f'{path}.{os.getpid()}.tmp'; json.dump(RG.clean(obj), open(tmp, 'w'), **kw); os.replace(tmp, path)


def publish(payload, public=PUBLIC):
    atomic_json(payload, public, separators=(',', ':')); print(f'wrote {os.path.relpath(public, ROOT) if public.startswith(ROOT) else public} ({os.path.getsize(public)} bytes)')


def nightly(hist_path=HIST_JSON, windows_path=FWD_WINDOWS, book_path=FWD_BOOK, public=PUBLIC, flagger=flag_fading, state_path=FLAGGED, held_path=HELD_JSON):
    if not os.path.exists(hist_path): sys.exit('no history.json yet: run the history stage first')
    h = json.load(open(hist_path)); F = load_forward(windows_path, book_path); fwd, newly = {}, []
    for key, c in h['cells'].items():
        s = F.get(key)
        fwd[key] = verdicts(s, c['hist']['usd'], c['hist']['sd']) if s is not None else dict(n=0, holding=None, fading=None)
        if fwd[key]['fading'] is True and (key in BOOK_KEYS or key in SEAT_KEYS) and flagger(key, fwd[key]['n'], state_path=state_path): newly.append(key)
    payload = assemble(h['cells'], fwd, h['look_id'], pd.Timestamp.now(tz=RG.ET).strftime('%Y-%m-%dT%H:%M:%S'), load_held_back(held_path)); publish(payload, public)
    nf = sum(v['n'] > 0 for v in fwd.values()); print(f"forward: {nf} cells with events, HOLDING {sum(v['holding'] is True for v in fwd.values())}, FADING {sum(v['fading'] is True for v in fwd.values())}; newly flagged {newly}")


# ----------------------------------------------------------------------------------------------------------------------- selftest
def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    ax = RG.AX; N = len(ax); fri = np.asarray(ax.dayofweek == 4); yrs = ax.year.to_numpy()
    def dates_in(year, k): return np.flatnonzero((yrs == year) & fri)[:k]
    def one(pts, rep_idx, d='LONG', root='NQ', pool=None):
        r = np.zeros(N); r[rep_idx] = 1.0; return hist_cell(np.where(np.isfinite(pts), pts / 100.0, np.nan), pts, d, root, r, fri.copy() if pool is None else pool, ax)
    p = np.full(N, np.nan); ri = dates_in(2018, 5); p[ri] = 10.0
    chk('1 cost / $ a point: NQ LONG +10 pts = 10 x 2 - 4 = +16.00 on every event (SPECS)', RG.SPECS['NQ']['cost'] == 4.0 and one(p, ri)['usd'] == 16.0)
    chk('2 direction sign applied: SHORT on +10 pts = -10 x 2 - 4 = -24.00; AGAINST the same (points arrive already signed by the window)', one(p, ri, 'SHORT')['usd'] == -24.0 and one(p, ri, 'AGAINST')['usd'] == -24.0 and one(p, ri, 'WITH')['usd'] == 16.0)
    ES = one(p, ri, 'LONG', 'ES'); chk('3 another market uses its own $ a point and cost (ES 10 x 5 - 7 = 43.00)', ES['usd'] == 10 * RG.SPECS['ES']['usd'] - RG.SPECS['ES']['cost'])
    q = np.full(N, 5.0); q[~fri] = 1000.0; q[ri] = 10.0; pl = fri.copy(); pl[ri] = False; H = one(q, ri, pool=pl)
    chk('4 ordinary-day pool: size ratio = report |pts| 10 / ordinary-Friday |pts| 5 = 2.0 (the 1000-pt non-pool days never enter)', H['size_ratio'] == 2.0)
    a, b = dates_in(2016, 2), dates_in(2018, 2); p2 = np.full(N, np.nan); p2[a] = 10.0; p2[b] = 20.0; H2 = one(p2, np.r_[a, b])
    chk('5 per-year split: 2016 = 16.00, 2018 = 36.00, an empty year is None, counts per year', H2['per_year'][0] == 16.0 and H2['per_year'][2] == 36.0 and H2['per_year'][1] is None and H2['yr_n'][0] == 2 and H2['n'] == 4)
    idx = np.flatnonzero(fri)[:40]; p3 = np.full(N, np.nan); p3[idx] = np.arange(40, dtype=float); H3 = one(p3, idx)
    chk('6 last-24 window = the final 24 events in date order (pts 16..39 -> mean 27.5 x 2 - 4 = 51.00); n 40 in all', H3['last24_n'] == 24 and H3['last24'] == 51.0 and H3['n'] == 40)
    chk('7 win share = events with net $ > 0 (pts 0,1,2 lose after the $4 cost: 3 of 40 lose -> 37/40 = 0.925)', abs(H3['win'] - 0.925) < 1e-9 and abs(H3['usd'] - (19.5 * 2 - 4)) < 1e-9)
    p4 = p3.copy(); p4[idx[0]] = np.nan; H4 = one(p4, idx); chk('8 a missing price day is never an event (n 39), never a zero', H4['n'] == 39)
    pe = RG.PICK_END; c1 = np.flatnonzero((ax <= pe) & fri)[:3]; c2 = np.flatnonzero((ax > pe) & fri)[:3]; p5 = np.full(N, np.nan); p5[c1] = 0.0; p5[c2] = 10.0; H5 = one(p5, np.r_[c1, c2])
    chk('9 CHECK-window figure uses dates after 2021-12-31 only (10 x 2 - 4 = 16.00; all-history mean is 6.00)', H5['check_usd'] == 16.0 and H5['usd'] == 6.0)
    rng = np.random.default_rng(3); hold = verdicts(rng.normal(40, 50, 60), 40.0, 50.0); fade = verdicts(rng.normal(-5, 50, 60), 40.0, 50.0)
    chk('10 verdict logic: a forward path that keeps the edge is HOLDING and not FADING', hold['holding'] is True and hold['fading'] is False and hold['n'] == 60)
    chk('11 verdict logic: a path that falls to zero is FADING and not HOLDING', fade['fading'] is True and fade['holding'] is False)
    chk('12 fewer than 3 events -> no verdict (None); a history mean <= 0 -> HOLDING evaluated, FADING None; no history SD -> None',
        verdicts([50, 60], 40, 50)['holding'] is None and verdicts(rng.normal(0, 50, 30), -3.0, 50.0)['fading'] is None and verdicts(rng.normal(0, 50, 30), -3.0, 50.0)['holding'] is not None and verdicts([1, 2, 3, 4], 5, None)['holding'] is None)
    calls = []
    class R:
        def __init__(s, rc=0): s.returncode = rc
    def fake(cmd, **kw): calls.append(cmd); return R(0)
    with tempfile.TemporaryDirectory() as td:
        sp = os.path.join(td, 'flagged.json'); w1 = flag_fading('NFP/NQ/AFTER_1H', 12, run=fake, state_path=sp, today='2027-01-08'); w2 = flag_fading('NFP/NQ/AFTER_1H', 13, run=fake, state_path=sp)
        pay = json.loads(calls[0][3]) if calls else {}
        chk('13 FADING flag written once: first call writes, the second is skipped (flagged.json), slug release_matrix_fading_<cell>, HIGH, no dollars in the text',
            w1 is True and w2 is False and len(calls) == 1 and pay.get('slug') == 'release_matrix_fading_NFP_NQ_AFTER_1H' and pay.get('priority') == 'HIGH' and '$' not in pay['decisionText'] and json.load(open(sp)) == {'NFP/NQ/AFTER_1H': '2027-01-08'})
        sp2 = os.path.join(td, 'f2.json'); bad = flag_fading('X/Y/Z', 5, run=lambda c, **k: R(1), state_path=sp2); chk('14 a failed flag_decision call is not recorded as flagged (retried the next night)', bad is False and not os.path.exists(sp2))
        # end-to-end nightly on synthetic history + logs
        def hc(rep, root, win, usd, sd, tr=False, ps=False): return dict(report=rep, root=root, window=win, dir='LONG', pass_=ps, trial=tr, check_t=2.5, n_check=40, src_usd_check=usd,
                                                                                hist=dict(n=300, usd=usd, sd=sd, win=0.55, per_year=[usd] * 10, yr_n=[30] * 10, last24=usd, last24_n=24, check_usd=usd, size_ratio=1.1))
        hist = dict(look_id='1', source_looks={}, cells={'NFP/NQ/AFTER_1H': hc('NFP', 'NQ', 'AFTER_1H', 40.0, 20.0), 'CPI/NQ/PRE_2H': hc('CPI', 'NQ', 'PRE_2H', 30.0, 50.0, True), 'PPI/ES/DURING': hc('PPI', 'ES', 'DURING', 10.0, 50.0),
                                              'NFP/ES/AFTER_2H': hc('NFP', 'ES', 'AFTER_2H', 25.0, 40.0)})
        hp = os.path.join(td, 'history.json'); json.dump(hist, open(hp, 'w'))
        SENT = 123.456; d0 = pd.bdate_range('2026-12-16', periods=30)
        wrows = pd.DataFrame([dict(key='CPI/NQ/PRE_2H', date=d, usd=SENT + i, status='OK') for i, d in enumerate(d0)] + [dict(key='CPI/NQ/PRE_2H', date=d0[0], usd=99999.0, status='OK'),
                              dict(key='CPI/NQ/PRE_2H', date=d0[5], usd=77777.0, status='NO_DATA'), dict(key='PPI/ES/DURING', date=d0[0], usd=5.0, status='PENDING')])
        brows = pd.DataFrame([dict(cell='NFP/NQ', day=d, usd_plain=-4.0 - 0.001 * i, status='OK', counted=True) for i, d in enumerate(d0)] + [dict(cell='NFP/ES', day=d0[0], usd_plain=1.0, status='zero_reaction', counted=False)])
        wp, bp = os.path.join(td, 'w.parquet'), os.path.join(td, 'b.parquet'); wrows.to_parquet(wp); brows.to_parquet(bp)
        F = load_forward(wp, bp)
        chk('15 forward loader: status OK only, one row per date (the duplicate 99999 and the NO_DATA / PENDING rows never count); the 8-cell book log feeds a book cell with no windows rows (NFP/NQ -> AFTER_1H)',
            len(F['CPI/NQ/PRE_2H']) == 30 and 99999.0 not in F['CPI/NQ/PRE_2H'] and 77777.0 not in F['CPI/NQ/PRE_2H'] and 'PPI/ES/DURING' not in F and len(F['NFP/NQ/AFTER_1H']) == 30 and 'NFP/ES/AFTER_2H' not in F)
        fl = []; fk = lambda key, n, **kw: (fl.append((key, n)) or True)
        pu = os.path.join(td, 'rm.json'); mon = os.path.join(td, 'lm.json'); json.dump(dict(other=1), open(mon, 'w'))
        nightly(hp, wp, bp, pu, flagger=fk, state_path=sp, held_path=os.path.join(td, 'none.json'))
        P = json.load(open(pu))
        chk('16 nightly: the book cell that fades (forward $ -4 against history +40) is sent to the flagger once; the held CPI cell is HOLDING; a cell with only PENDING rows has n 0 and no verdict',
            fl == [('NFP/NQ/AFTER_1H', 30)] and P['cells']['NFP/NQ/AFTER_1H']['fwd']['fading'] is True and P['cells']['CPI/NQ/PRE_2H']['fwd']['holding'] is True and P['cells']['CPI/NQ/PRE_2H']['fwd']['fading'] is False
            and P['cells']['PPI/ES/DURING']['fwd'] == dict(n=0, holding=None, fading=None))
        chk('17 json schema: top keys, every cell has report / root / window / dir / pass / trial / check_t / book / seat / hist / fwd; by_report carries best per instrument and fwd counts; gap note and forward_from as briefed',
            {'built_at', 'history_window', 'gap_note', 'forward_from', 'cells', 'by_report'} <= set(P) and P['forward_from'] == '2026-12-16' and P['gap_note'] == GAP_NOTE
            and all({'report', 'root', 'window', 'dir', 'pass', 'trial', 'check_t', 'book', 'seat', 'hist', 'fwd'} <= set(c) and set(c['fwd']) == {'n', 'holding', 'fading'} for c in P['cells'].values())
            and P['by_report']['CPI']['best']['NQ']['key'] == 'CPI/NQ/PRE_2H' and P['cells']['NFP/NQ/AFTER_1H']['book'] and P['cells']['NFP/NQ/AFTER_1H']['seat'] and not P['cells']['CPI/NQ/PRE_2H']['book'])
        raw = open(pu).read()
        chk('18 blind: no forward dollar (123.456 + i, -4.00x, 99999) appears anywhere in the public json; forward carries n and two booleans only',
            '123.4' not in raw and '99999' not in raw and '-4.0' not in raw and all(set(c['fwd']) == {'n', 'holding', 'fading'} for c in P['cells'].values()))
        chk('19 no page side effects: the nightly writes only the matrix json (no card file, the other monitor file is untouched)', sorted(os.listdir(td)) == sorted(['b.parquet', 'flagged.json', 'history.json', 'lm.json', 'rm.json', 'w.parquet']) and json.load(open(mon)) == dict(other=1))
        nightly(hp, wp, bp, pu, flagger=lambda key, n, **kw: flag_fading(key, n, run=fake, **kw), state_path=sp, held_path=os.path.join(td, 'none.json'))
        chk('20 a second night does not repeat the flag (the key is already in flagged.json for this cell)', len(calls) == 1)
    with tempfile.TemporaryDirectory() as td:
        hp2 = os.path.join(td, 'held.json'); json.dump(dict(look_id='1603', cells={'CPI/NQ/PRE_2H': dict(n=18, usd_trade=-13.36, win=0.611, verdict='NOT_CONFIRMED', per_trade=[1]), 'GDP/SI/DURING': dict(n=5, usd_trade=9.0, win=1.0, verdict='X')}), open(hp2, 'w'))
        HB = load_held_back(hp2); hh = dict(look_id='1', source_looks={}, cells={'CPI/NQ/PRE_2H': hc('CPI', 'NQ', 'PRE_2H', 30.0, 50.0), 'GDP/SI/DURING': hc('GDP', 'SI', 'DURING', 5.0, 50.0)}); Pq = assemble(hh['cells'], {}, '1', 'now', HB)
        chk('21 held-back four: only the four named cells carry held_back {n, usd_trade, win, verdict} (a fifth key in the file is ignored, no per-trade list leaks); every other cell has no held_back field',
            HB == {'CPI/NQ/PRE_2H': dict(n=18, usd_trade=-13.36, win=0.611, verdict='NOT_CONFIRMED')} and Pq['cells']['CPI/NQ/PRE_2H']['held_back']['usd_trade'] == -13.36 and 'held_back' not in Pq['cells']['GDP/SI/DURING'] and load_held_back(os.path.join(td, 'none.json')) == {})
    big = {f'{r}/{m}/{w}': dict(report=r, root=m, window=w, dir='LONG', pass_=False, trial=False, check_t=1.234, n_check=40, src_usd_check=1.0, hist=dict(n=300, usd=12.34, sd=50.0, win=0.5, per_year=[1.23] * 10, yr_n=[30] * 10, last24=1.0, last24_n=24, check_usd=1.0, size_ratio=1.1))
           for r in list(RG.REPORTS) + ['ISM_M', 'ISM_S'] for m in RG.MARKETS for w in RW.WINDOWS_ALL}
    P2 = assemble(big, {k: dict(n=3, holding=False, fading=None) for k in big}, '1', 'now'); sz = len(json.dumps(RG.clean(P2), separators=(',', ':')))
    chk(f'22 size: all {len(big)} cells (17 reports x 9 x 8) = {sz:,} bytes < 1.5 MB', sz < 1_500_000 and len(big) == 1224)
    os.environ.pop('RELEASE_MATRIX_LOOK_ID', None)
    try: history(); refused = False
    except SystemExit as e: refused = 'RELEASE_MATRIX_LOOK_ID' in str(e)
    chk('23 history refuses to run without RELEASE_MATRIX_LOOK_ID', refused)
    print(f'\nselftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'history': history, 'nightly': nightly}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
