#!/usr/bin/env python3
"""WATCH LIST COHORT 2 forward paper logs (register row 578 phase B; prereg docs/WATCH_LIST_COHORT2_PREREG_20261215.md). Seven cheap PAPER trackers for the same-sign / LEAN results of
12-14 / 12-15: nq_after_hours_against (546), vwap15_nq (571 / 503), gold_ppi_0930 (573), gold_cpi_against (573), nq_news_reject (575), nq_news_out0925_against (576), nq_news_on_range_against (look 1522).
NO order, no setup row, nothing live reads it. Every rule is the STUDY's own function (hr-022); this script only picks the event days, freezes each completed session once, and stores one row per event.
AGAINST arms whose study function only trades WITH the move (gold CPI, NQ out-at-09:25) run that same function on the path REFLECTED about the entry price (reflect()): its with-trade on the
reflected path IS the against trade, with its stop on the correct side (see the prereg, judgment calls). FORWARD ONLY: sessions dated 2026-12-16 or later (asserted). Bars: the nightly NQ store (scratch/quant/roll) from 2026-10-01 for warm-up
only, and the forward gold store (gold_month_forward.build, under the shared flock) for the gold members. A missing event date is NO_DATA, never a guess; a missing bar source is NO_SOURCE.
Stages (scratch/.venv/bin/python -I -W ignore scripts/edge_plan/watch_list_c2_forward.py <stage> [--member KEY], under scripts/msm/guard.sh 2000):
  selftest  synthetic only        dates  event dates known per type and the first forward ones        dry  wiring check on the last event days BEFORE 2026-12-16: has a row?, side only (no outcome)
  log       nightly: freeze each completed forward event session once (idempotent), print counts and statuses only"""
import datetime
import fcntl
import hashlib
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, _p)
import after_hours_reaction as AH  # noqa: E402   row 534's event days / spec
import authors_other_rules as AO  # noqa: E402   row 503's vwap_trend (VWAP15)
import gold_auction_forward as GAF  # noqa: E402  the forward gold store + its lock
import gold_clock_times as G  # noqa: E402       price_at / adr20, unchanged
import gold_ppi_reaction as PR  # noqa: E402     row 573: trades(), events(), USD_PT, COST
import noise_band_forward as NF  # noqa: E402    row 501's grid loader for the stitched NQ store
import noise_band_momentum as NB  # noqa: E402
import nq_after_hours_overnight as NAO  # noqa: E402   row 546: table(side_mode='against')
import nq_auction_forward as NAF  # noqa: E402   the nightly NQ bar directory
import nq_news_on_range_audit as ON  # noqa: E402     look 1522: trades() (already AGAINST)
import nq_release_acceptance as NA  # noqa: E402     row 575: trades() (REJECT arm is already AGAINST), inst, USD_PT, COST
import nq_release_pro_acceptance as PA  # noqa: E402  row 576: trades() (OUT0925 is WITH), calendars()

FORWARD_FROM, WARM_FROM = pd.Timestamp('2026-12-16'), '2026-10-01'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'watch_list_c2'); M1 = pd.Timedelta(minutes=1); TZ = AH.TZ
COLS = ['day', 'side', 'entry', 'exit', 'pts', 'gross_usd', 'cost', 'net_usd', 'counted', 'status', 'rule_sha']
SHARED = ('scripts/edge_plan/watch_list_c2_forward.py',)


class NoSource(Exception):
    """The bar source for a member cannot be had on this machine (never downloaded here)."""


def sha_of(files):
    h = hashlib.sha256()
    for p in SHARED + tuple(files): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def now_et(): return pd.Timestamp.now(tz=TZ)


def inst(day, h, m): return NA.inst(day, h, m)


def complete_by(d, day, h, m):
    """True when the store holds the bar that closes at h:m ET on `day` (the price known at h:m is the close of the bar that started a minute earlier, cv-118)."""
    return bool(len(d) and d.index.max() >= inst(day, h, m) - M1)


def reflect(d, days, entry_hm):
    """AGAINST via the study's own WITH function: on each event day, every bar from the entry bar (h:m ET) to 16:00 is reflected about that day's entry price pe (p -> 2 pe - p, high <-> low).
    Everything the study reads BEFORE the entry (reaction, range, classification, pe itself = the close of the bar before the entry bar) is untouched, so its side is the real WITH side s; its with-trade
    s x (exit - pe) on the reflected path equals the AGAINST trade -s x (exit - pe) on the real one, and its stop pe - s x 0.25 ADR20 lands at pe + s x 0.25 ADR20 on the real path (the right side).
    ADR20 is passed from the real bars. Proven in the selftest against a hand-walked against trade (stop and no stop)."""
    m = d.copy(); idx = d.index; cols = ['open', 'high', 'low', 'close'] if 'open' in d else ['high', 'low', 'close']
    for day in days:
        t0 = inst(day, *entry_hm); pe = G.price_at(d, pd.DatetimeIndex([t0]))[0]
        if not np.isfinite(pe): continue
        sel = (idx >= t0) & (idx < inst(day, 16, 0))
        if 'open' in d: m.loc[sel, 'open'] = 2 * pe - d.loc[sel, 'open']
        m.loc[sel, 'high'], m.loc[sel, 'low'], m.loc[sel, 'close'] = 2 * pe - d.loc[sel, 'low'], 2 * pe - d.loc[sel, 'high'], 2 * pe - d.loc[sel, 'close']
    return m


def out_row(day, side, entry, pts, usd_pt, cost, sha, status='OK'):
    """One uniform row. pts = signed outcome points of the trade AS TAKEN (positive = profit); exit = entry + side x pts; net = pts x $/pt - cost (cohort 1's convention)."""
    ok = status == 'OK' and np.isfinite(pts) and side != 0
    if not ok: return dict(day=pd.Timestamp(day), side=0, entry=np.nan, exit=np.nan, pts=np.nan, gross_usd=np.nan, cost=cost, net_usd=np.nan, counted=False, status=status if status != 'OK' else 'no_exit_price', rule_sha=sha)
    return dict(day=pd.Timestamp(day), side=int(side), entry=float(entry), exit=float(entry + side * pts), pts=float(pts), gross_usd=float(pts * usd_pt), cost=float(cost), net_usd=float(pts * usd_pt - cost), counted=True, status='OK', rule_sha=sha)


def frame(recs):
    f = pd.DataFrame(recs, columns=COLS)
    if len(f): f['counted'] = f.counted.astype(bool); f['day'] = pd.to_datetime(f.day)
    return f


def fwd(dates, lo, hi):
    return sorted(x for x in dates if lo <= pd.Timestamp(x) <= hi and pd.Timestamp(x).dayofweek < 5)


# ----------------------------------------------------------------------------------------------------------------------- bar sources and calendars
def load_nq():
    """The nightly stitched NQ minutes from WARM_FROM (refuses anything earlier: the explore years and the held-back months are never read here)."""
    assert pd.Timestamp(WARM_FROM) >= pd.Timestamp('2026-10-01'), 'refused: the forward log reads no bar before 2026-10-01'
    p = os.path.join(NAF.BARS, 'stitched_1m_NQ.parquet')
    if not os.path.exists(p): raise NoSource(p)
    d = pd.read_parquet(p, columns=['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract'], filters=[('trade_date', '>=', pd.Timestamp(WARM_FROM))])
    if not len(d): raise NoSource('no NQ bars from ' + WARM_FROM)
    d.index = d.index.as_unit('ns'); return d


def load_gold():
    """The forward gold store, rebuilt under the shared flock exactly as gold_auction_forward does (the other gold logs write the same file)."""
    os.makedirs(os.path.dirname(GAF.LOCK), exist_ok=True)
    with open(GAF.LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try: GAF.GMF.build()
        except (AssertionError, OSError, ValueError) as e: raise NoSource(f'gold store did not build: {type(e).__name__}')
        d = GAF.load_store()
    d.index = d.index.as_unit('ns'); return d


def load_g_nq():
    return NF.load_window('NQ', NF.HIST_FROM, pd.Timestamp(datetime.date.today()))


def load_calendars():
    """CPI / NFP / PPI release dates: the study's own calendars (DB event_calendar for 2023+, PPI from the BLS csv). Raises when the DB read failed (never a guessed date)."""
    rel, _, kind, ok1 = PA.calendars(); ppi, cpi, _, ok2 = PR.events()
    if not (ok1 and ok2): raise RuntimeError('event_calendar read failed')
    return dict(rel=set(rel), kind=kind, ppi=set(ppi), cpi=set(cpi))


class Ctx:
    """Lazy data access, so a member that needs no gold never builds the gold store; tests inject synthetic data."""
    def __init__(self, **kw): self._v = kw; self.now = kw.get('now') or now_et()
    def _g(self, k, f):
        if self._v.get(k) is None: self._v[k] = f()
        return self._v[k]
    def nq(self): return self._g('nq', load_nq)
    def gold(self): return self._g('gold', load_gold)
    def g_nq(self): return self._g('g_nq', load_g_nq)
    def cal(self): return self._g('cal', load_calendars)
    def A(self, key, d): return self._g('A_' + key, lambda: G.adr20(d))


# ----------------------------------------------------------------------------------------------------------------------- the seven members (each: (ctx, have, lo, hi) -> rows, days done, info)
def todo(days, have, lo, hi):
    return sorted(pd.Timestamp(x) for x in days if lo <= pd.Timestamp(x) <= hi and str(pd.Timestamp(x).date()) not in have)


def clock_rows(d, A, days, trade_fn, against, usd_pt, cost, sha, xcol='x1030', status_of=lambda r: 'OK', entry_of=None):
    """Run the study's own trades() on `days` and turn each day into one uniform row; against = (entry h, m) runs it on the reflected path (see reflect()) and flips the side. A day the study
    function does not trade is a 'no_trade' row, never a zero."""
    if not days: return frame([])
    T = trade_fn(reflect(d, days, against) if against else d, A, days); rows = []
    for day in days:
        r = T[T.day == day] if len(T) else T
        if not len(r): rows.append(out_row(day, 0, np.nan, np.nan, usd_pt, cost, sha, 'no_trade')); continue
        r = r.iloc[0]; st = status_of(r)
        if st != 'OK': rows.append(out_row(day, 0, np.nan, np.nan, usd_pt, cost, sha, st)); continue
        s = -int(r.side) if against else int(r.side); e = entry_of(day) if entry_of else float(r.entry)
        rows.append(out_row(day, s, e, float(r[xcol]) * float(r.adr), usd_pt, cost, sha, 'OK'))
    return frame(rows)


def dates_info(dates, lo):
    n = len([x for x in dates if pd.Timestamp(x) >= max(lo, FORWARD_FROM) and pd.Timestamp(x).dayofweek < 5])
    return dict(dates_known=n, data='OK' if n else 'NO_DATA (no forward event date on file)')


def m_gold(ctx, have, lo, hi, key):
    c, cfg = ctx.cal(), GOLD[key]; dates = c[cfg['set']]; d = ctx.gold(); h, m = cfg['exit']
    days = [x for x in todo(dates, have, lo, hi) if complete_by(d, x, h, m)]; sha = sha_of(cfg['files'])
    R = clock_rows(d, ctx.A('gold', d), days, PR.trades, cfg['against'], PR.USD_PT, PR.COST, sha, cfg['xcol'])
    return R, days, dict(dates_info(dates, lo), bars_through=str(d.index.max())[:16])


GOLD = {'gold_ppi_0930': dict(set='ppi', against=None, exit=(9, 30), xcol='x0930', files=('scripts/gold_crude/gold_ppi_reaction.py', 'scripts/gold_crude/gold_clock_times.py')),
        'gold_cpi_against': dict(set='cpi', against=(8, 36), exit=(10, 30), xcol='x1030', files=('scripts/gold_crude/gold_ppi_reaction.py', 'scripts/gold_crude/gold_clock_times.py'))}
NEWS_FILES = ('scripts/edge_plan/nq_release_acceptance.py', 'scripts/edge_plan/nq_release_pro_acceptance.py', 'scripts/gold_crude/gold_clock_times.py')


def m_news(ctx, have, lo, hi, key):
    """The three NQ report-day members: CPI / NFP / PPI days, bars complete to 10:30, one study function each."""
    c = ctx.cal(); d = ctx.nq(); days = [x for x in todo(c['rel'], have, lo, hi) if complete_by(d, x, 10, 30)]; A = ctx.A('nq', d); u, k = NA.USD_PT, NA.COST
    if key == 'nq_news_reject':
        R = clock_rows(d, A, days, NA.trades, None, u, k, sha_of(NEWS_FILES[:1] + NEWS_FILES[2:]), status_of=lambda r: 'OK' if r.arm == 'REJECT' else 'other_arm')
    elif key == 'nq_news_out0925_against':
        R = clock_rows(d, A, days, PA.trades, (9, 26), u, k, sha_of(NEWS_FILES[1:2] + NEWS_FILES[2:]), status_of=lambda r: 'OK' if bool(r.OUT0925) else 'other_arm')
    else:   # nq_news_on_range_against: look 1522's own trades() (already AGAINST); non-gap days only; its entry is the 09:35 price it used (ON.P)
        R = clock_rows(d, A, days, ON.trades, None, u, k, sha_of(('scripts/edge_plan/nq_news_on_range_audit.py',) + NEWS_FILES[2:]), status_of=lambda r: 'OK' if float(r.gap) < 0.02 else 'excluded_gap',
                       entry_of=lambda day: float(ON.P(d, inst(day, 9, 35))))
    info = dates_info(c['rel'], lo); info['ppi_dates_forward'] = len(fwd(c['ppi'], max(lo, FORWARD_FROM), pd.Timestamp('2100-01-01'))); info['bars_through'] = str(d.index.max())[:16]
    return R, days, info


def ah_complete(d, day):
    """An event day D is complete once the store holds the 09:24 bar of the session the 18:05 bar belongs to; with no 18:05 bar (Friday) once the store is 3 days past D's midnight."""
    te, mx = AH.at([day], NAO.ENTRY)[0], d.index.max()
    if te in d.index: return bool(mx >= AH.at([pd.Timestamp(d.trade_date.loc[te])], NAO.EXIT)[0])
    return bool(mx >= AH.at([day], (23, 59))[0] + pd.Timedelta(days=3))


def m_after_hours(ctx, have, lo, hi):
    d = ctx.nq(); ws = AH.window_stats(d); sha = sha_of(('scripts/edge_plan/nq_after_hours_overnight.py', 'scripts/edge_plan/after_hours_reaction.py'))
    E = AH.events(ws) if len(ws) else pd.DataFrame(columns=['event', 'thr']); ev = E.index[E.event.astype(bool)] if len(E) else []
    days = [x for x in todo(ev, have, lo, hi) if ah_complete(d, x)]; usd, cost = AH.spec(); n_thr = int(E.thr.notna().sum()) if len(E) else 0; usable = int((ws.n >= AH.MIN_BARS).sum()) if len(ws) else 0
    info = dict(data='OK' if n_thr else f'WARMING (threshold needs {AH.LOOK_MIN} usable sessions of bars from {WARM_FROM}; {usable} so far)', usable_sessions=usable, bars_through=str(d.index.max())[:16])
    if not days: return frame([]), days, info
    T = NAO.table(d, days, usd, cost, side_mode='against')
    return frame([out_row(r.day, r.side, r.entry, r.side * r.pts, usd, cost, sha, 'OK' if r.ok else r.reason) for r in T.itertuples()]), days, info


def m_vwap15(ctx, have, lo, hi):
    """Row 503's VWAP trend on 15-minute marks, every full NQ session; one row per trade (a reversal is a trade). A session counts only once it is over."""
    g, last = ctx.g_nq(); F = NB.features(g); days = g['days']; sp = NB.spec('NQ'); sha = sha_of(('scripts/edge_plan/authors_other_rules.py', 'scripts/edge_plan/noise_band_momentum.py', 'scripts/edge_plan/noise_band_forward.py'))
    nowd = ctx.now.tz_localize(None) if ctx.now.tzinfo else ctx.now; over = lambda x: pd.Timestamp(x) < nowd.normalize() or nowd >= pd.Timestamp(x) + pd.Timedelta(hours=16, minutes=5)   # noqa: E731
    keep = [x for x in todo(days[F['ok']], have, lo, hi) if over(x)]; idx = np.flatnonzero(np.isin(np.asarray(days, dtype='datetime64[ns]'), np.array(keep, dtype='datetime64[ns]'))) if keep else np.array([], int)
    T = AO.vwap_trend(g, idx, 15) if len(idx) else pd.DataFrame(columns=AO.COLS)
    return frame([out_row(r.day, r.side, r.entry, r.pts, sp['usd'], sp['cost'], sha) for r in T.itertuples()]), keep, dict(data='OK', bars_through=str(pd.Timestamp(last).date()))


MEMBERS = {
    'nq_after_hours_against': dict(row=546, name='NQ against the big after-hours reaction, in 18:05 out 09:24', fn=m_after_hours),
    'vwap15_nq': dict(row=571, name='Authors 15-minute VWAP trend, NQ on one MNQ', fn=m_vwap15),
    'gold_ppi_0930': dict(row=573, name='Gold with its 08:30 PPI reaction, out 09:30', fn=lambda c, h, lo, hi: m_gold(c, h, lo, hi, 'gold_ppi_0930')),
    'gold_cpi_against': dict(row=573, name='Gold against its 08:30 CPI reaction, out 10:30', fn=lambda c, h, lo, hi: m_gold(c, h, lo, hi, 'gold_cpi_against')),
    'nq_news_reject': dict(row=575, name='NQ against a rejected report spike (REJECT arm), out 10:30', fn=lambda c, h, lo, hi: m_news(c, h, lo, hi, 'nq_news_reject')),
    'nq_news_out0925_against': dict(row=576, name='NQ against the report move still outside the range at 09:25, out 10:30', fn=lambda c, h, lo, hi: m_news(c, h, lo, hi, 'nq_news_out0925_against')),
    'nq_news_on_range_against': dict(row=1522, name='NQ against a report move still beyond the overnight range at 09:34, out 10:30', fn=lambda c, h, lo, hi: m_news(c, h, lo, hi, 'nq_news_on_range_against'))}


# ----------------------------------------------------------------------------------------------------------------------- freezing and the stages
def read_store(path):
    lp, sp = os.path.join(path, 'log.parquet'), os.path.join(path, 'sessions.json')
    log = pd.read_parquet(lp) if os.path.exists(lp) else frame([])
    try: sess = json.load(open(sp))
    except (OSError, ValueError): sess = []
    return log, sess


def freeze(log, sess, rows, done, floor=FORWARD_FROM):
    """Pure: add only the sessions in `done` not yet in sess (a stored session is never rewritten); asserts nothing before the forward start is stored."""
    have = set(sess); new = sorted({str(pd.Timestamp(x).date()) for x in done} - have)
    assert all(pd.Timestamp(x) >= floor for x in new), 'refused: a session before the forward start'
    Rn = rows[rows.day.dt.strftime('%Y-%m-%d').isin(new)] if len(rows) else rows
    out = pd.concat([log, Rn], ignore_index=True) if len(Rn) and len(log) else (Rn.reset_index(drop=True) if len(Rn) else log)
    return out, sorted(have | set(new)), len(new), len(Rn)


def run_member(key, ctx, out=OUT, lo=FORWARD_FROM, hi=pd.Timestamp('2100-01-01'), floor=FORWARD_FROM, write=True):
    path = os.path.join(out, key); log, sess = read_store(path); rows, done, info = MEMBERS[key]['fn'](ctx, set(sess), lo, hi)
    log, sess, nd, nr = freeze(log, sess, rows, done, floor)
    if write: os.makedirs(path, exist_ok=True); log.to_parquet(os.path.join(path, 'log.parquet')); json.dump(sess, open(os.path.join(path, 'sessions.json'), 'w'), indent=1)
    return dict(new_days=nd, new_rows=nr, days=len(sess), counted=int(log.counted.sum()) if len(log) else 0, **info), rows


def pick(keys, argv):
    if '--member' in argv:
        k = argv[argv.index('--member') + 1]
        if k not in MEMBERS: sys.exit(f'unknown member {k}')
        return [k]
    return list(keys)


def status_of_exc(e):
    return 'NO_SOURCE' if isinstance(e, NoSource) else f'ERROR:{type(e).__name__}'   # only the exception TYPE is kept (a message could carry a value)


def log_stage(argv=(), ctx=None, out=OUT, lo=FORWARD_FROM):
    ctx = ctx or Ctx(); os.makedirs(out, exist_ok=True)
    for key in pick(MEMBERS, argv):
        try: r, _ = run_member(key, ctx, out, lo, floor=lo); print(f"{key:<26} row {MEMBERS[key]['row']:<5} new sessions {r['new_days']:>3} rows {r['new_rows']:>3} | sessions {r['days']:>4} counted {r['counted']:>4} | {r['data']}" + (f" | dates_known {r['dates_known']}" if 'dates_known' in r else ''))
        except Exception as e: print(f"{key:<26} row {MEMBERS[key]['row']:<5} {status_of_exc(e)}")


def dates_stage(argv=()):
    c = load_calendars(); end = pd.Timestamp('2100-01-01')
    for nm, S in (('CPI', c['cpi']), ('NFP', {k for k, v in c['kind'].items() if v == 'NFP'}), ('PPI', c['ppi'])):
        f = fwd(S, FORWARD_FROM, end); print(f"{nm}: {len(f)} forward dates on file; first {[str(x.date()) for x in f[:3]]}; last on file {max(S).date()}")
    print('PPI: no date after the last csv row is guessed; a missing date is NO_DATA (the csv is read fresh each run: add the BLS dates and they are picked up)')


def dry_stage(argv=(), last_n=4):
    """Wiring check on the last event days BEFORE the forward start (nothing stored): has the study function a row?, its side, its status. No price and no outcome is printed."""
    ctx = Ctx(); lo = FORWARD_FROM - pd.Timedelta(days=45); hi = FORWARD_FROM - pd.Timedelta(days=1)
    for key in pick(MEMBERS, argv):
        try:
            r, rows = run_member(key, ctx, lo=lo, hi=hi, floor=pd.Timestamp(WARM_FROM), write=False)
            print(f"{key}: {r['data']}; event days in the last 45 days {r['new_days']}")
            for x in rows.sort_values('day').tail(last_n).itertuples(): print(f"   {x.day.date()}: {'row' if x.counted else 'no row'} {'long' if x.side > 0 else 'short' if x.side < 0 else '-'} {x.status}")
        except Exception as e: print(f"{key}: {status_of_exc(e)}")



# ----------------------------------------------------------------------------------------------------------------------- selftest (synthetic only)
def _utc(day, a, b, n=None):
    """UTC minute index from ET clock a to b (hh, mm) on an ET calendar day (b exclusive)."""
    return pd.date_range(inst(pd.Timestamp(day), *a), inst(pd.Timestamp(day), *b), freq='1min', inclusive='left').as_unit('ns')


def gold_day(day, px_of):
    """One synthetic gold session 08:00-14:00 ET: close path px_of(minute of the ET day) -> price (the PR selftest's construction)."""
    idx = _utc(day, (8, 0), (14, 0)); et = idx.tz_convert(TZ); mm = (et.hour * 60 + et.minute).to_numpy(); px = np.array([px_of(x) for x in mm], float)
    return pd.DataFrame({'high': px + 0.1, 'low': px - 0.1, 'close': px, 'trade_date': pd.Timestamp(day), 'contract': 'X'}, index=idx)


def news_day(day, px_of, vol=10.0):
    """One synthetic NQ session 08:00-18:00 ET (PA / NA selftest construction): high = px + 0.5, low = px - 0.5."""
    idx = _utc(day, (8, 0), (18, 0)); et = idx.tz_convert(TZ); mm = (et.hour * 60 + et.minute).to_numpy(); px = np.array([px_of(x) for x in mm], float)
    return pd.DataFrame({'high': px + 0.5, 'low': px - 0.5, 'close': px, 'volume': vol, 'trade_date': pd.Timestamp(day), 'contract': 'X'}, index=idx)


def ah_bars(n_days=140, start='2026-10-01', big=130, seed=3):
    """NQ-like bars only where the rule reads them: 15:50-16:20 ET on each weekday, the 18:00-18:10 ET evening bars and 09:20-09:30 ET of the next weekday. Day `big` has a huge 16:00-16:14 range (and an up reaction). 15:50-17:00 is kept for the 15:59 / 16:58 reaction bars."""
    rng = np.random.default_rng(seed); days = pd.bdate_range(start, periods=n_days + 1); fr, px = [], 20000.0
    for i, day in enumerate(days[:-1]):
        nxt = days[i + 1]; pieces = [(day, _utc(day, (15, 50), (17, 0)), day), (day, _utc(day, (18, 0), (18, 11)), nxt), (nxt, _utc(nxt, (9, 20), (9, 31)), nxt)]
        for _, ix, td in pieces:
            c = px + np.cumsum(rng.normal(0, 0.4, len(ix))); amp = 40.0 if (i == big and ix[0] == pieces[0][1][0]) else 0.0
            if amp: c = c + np.clip((np.arange(len(ix)) - 9) * 3.0, 0.0, amp)   # a 40-point ramp across 16:00-16:14, kept afterwards (an up reaction)
            fr.append(pd.DataFrame({'open': c, 'high': c + 0.3, 'low': c - 0.3, 'close': c, 'volume': 10.0, 'trade_date': pd.Timestamp(td), 'contract': 'NQH7'}, index=ix)); px = float(c[-1])
    d = pd.concat(fr); d = d[~d.index.duplicated()].sort_index(); return d, days[big]


def _st_clock(chk):
    chk('constants: forward from 2026-12-16, warm-up not before 2026-10-01, seven members with unique keys and study rows', FORWARD_FROM == pd.Timestamp('2026-12-16') and pd.Timestamp(WARM_FROM) >= pd.Timestamp('2026-10-01')
        and len(MEMBERS) == 7 and all(m['row'] > 0 and callable(m['fn']) for m in MEMBERS.values()))
    r = out_row('2027-01-13', -1, 100.0, 4.0, 2.0, 2.0, 'abc'); n = out_row('2027-01-13', 0, np.nan, np.nan, 2.0, 2.0, 'abc', 'no_trade')
    chk('row arithmetic: exit = entry + side x pts, net = pts x $/pt - cost (4 pts at $2, cost 2 = 6); a non-trade is counted False with NaNs and its status', r['exit'] == 96.0 and r['net_usd'] == 6.0 and r['gross_usd'] == 8.0 and r['counted']
        and (not n['counted']) and np.isnan(n['net_usd']) and n['status'] == 'no_trade')
    # --- AGAINST by reflection == a hand-walked against trade (gold CPI), stop and no stop; WITH untouched
    day = pd.Timestamp('2027-01-13'); A = pd.Series([20.0], index=[day]); up = lambda late: (lambda m: 100.0 if m < 511 else (101.0 if m < 540 else late))   # noqa: E731   08:31 +1, 09:00 -> late
    for late, want_pts, nm in ((103.0, -2.0, 'drift on, no stop'), (108.0, -5.0, 'runs through the 0.25 ADR20 stop (stop at entry + 5)'), (95.0, 6.0, 'gives it back')):
        R = clock_rows(gold_day(day, up(late)), A, [day], PR.trades, (8, 36), PR.USD_PT, PR.COST, 'x'); x = R.iloc[0]
        chk(f'gold CPI AGAINST on the reflected path, price {late:g}: {nm}: short from 101, {want_pts:+g} pts, net = pts x 10 - 3.60', x.side == -1 and x.entry == 101.0 and abs(x.pts - want_pts) < 1e-9 and abs(x.net_usd - (want_pts * 10 - 3.6)) < 1e-9 and x.counted)
    W = clock_rows(gold_day(day, up(103.0)), A, [day], PR.trades, None, PR.USD_PT, PR.COST, 'x', 'x0930').iloc[0]
    chk('gold PPI WITH (no reflection): long from 101, +2 pts at the 09:30 exit (the study\'s own x0930)', W.side == 1 and abs(W.pts - 2.0) < 1e-9 and W.entry == 101.0)
    dd = gold_day(day, up(103.0)); keep = dd.copy(); reflect(dd, [day], (8, 36)); chk('reflect() returns a copy and never changes the real bars', dd.equals(keep))
    # --- NQ report-day members
    mm_up = lambda late: (lambda m: 100.0 if m < 510 else (104.0 if m < 600 else late))   # noqa: E731   08:30 jumps to 104, 10:00 -> late
    d = news_day(day, mm_up(108.0)); A40 = pd.Series([40.0], index=[day]); sh = lambda k: sha_of(('scripts/edge_plan/nq_release_pro_acceptance.py',)) if k else ''   # noqa: E731
    O = clock_rows(d, A40, [day], PA.trades, (9, 26), NA.USD_PT, NA.COST, 'x', status_of=lambda r: 'OK' if bool(r.OUT0925) else 'other_arm').iloc[0]
    chk('OUT0925 AGAINST: price outside the range at 09:25 (up) -> short at 104, out 10:30 at 108 = -4 pts (no stop), net = -4 x 2 - 2', O.side == -1 and O.entry == 104.0 and abs(O.pts + 4.0) < 1e-9 and abs(O.net_usd + 10.0) < 1e-9)
    O2 = clock_rows(news_day(day, mm_up(115.0)), A40, [day], PA.trades, (9, 26), NA.USD_PT, NA.COST, 'x').iloc[0]
    chk('OUT0925 AGAINST: price runs to 115 -> stopped at entry + 0.25 x 40 = 114 = -10 pts', O2.side == -1 and abs(O2.pts + 10.0) < 1e-9)
    px2 = lambda m: 104.0 if 510 <= m < 515 else (96.0 if m >= 600 else 100.0)   # noqa: E731   a 5-minute probe up, back inside, then down
    Rj = clock_rows(news_day(day, px2), A40, [day], NA.trades, None, NA.USD_PT, NA.COST, 'x', status_of=lambda r: 'OK' if r.arm == 'REJECT' else 'other_arm').iloc[0]
    chk('REJECT: a probe up that is back inside by 08:45 -> short from 100 (the study\'s own side), out 10:30 at 96 = +4 pts', Rj.side == -1 and Rj.entry == 100.0 and abs(Rj.pts - 4.0) < 1e-9 and Rj.counted)
    Ra = clock_rows(news_day(day, mm_up(108.0)), A40, [day], NA.trades, None, NA.USD_PT, NA.COST, 'x', status_of=lambda r: 'OK' if r.arm == 'REJECT' else 'other_arm').iloc[0]
    chk('REJECT member on an ACCEPT-arm day: status other_arm, not counted', (not Ra.counted) and Ra.status == 'other_arm')
    Rn = clock_rows(news_day(day, lambda m: 100.0), A40, [day], NA.trades, None, NA.USD_PT, NA.COST, 'x').iloc[0]
    chk('a day the study function does not trade (flat, inside the range) is a no_trade row, never a zero', (not Rn.counted) and Rn.status == 'no_trade')
    # --- ON-range (look 1522): needs the prior evening and the prior 16:00
    prev, dayo = pd.Timestamp('2027-01-12'), pd.Timestamp('2027-01-13'); base = 10000.0
    def on_day(pre_close, late):
        a = news_day(prev, lambda m: pre_close); a = a[(a.index >= inst(prev, 9, 30)) & (a.index < inst(prev, 16, 5))]
        ev = _utc(dayo, (0, 0), (12, 0)); ev = pd.DatetimeIndex([t for t in _utc(prev, (18, 0), (23, 59)).append(ev) if True]); et = ev.tz_convert(TZ); mm = (et.hour * 60 + et.minute).to_numpy()
        px = np.where((mm >= 510) & (mm < 600), base + 4, base) if True else None; px = np.where(mm >= 600, late, px)
        b = pd.DataFrame({'high': px + 0.5, 'low': px - 0.5, 'close': px, 'volume': 10.0, 'trade_date': dayo, 'contract': 'X'}, index=ev)
        a = a.assign(trade_date=prev); return pd.concat([a[['high', 'low', 'close', 'volume', 'trade_date', 'contract']], b]).sort_index()
    Aon = pd.Series([40.0, 40.0], index=[prev, dayo]); sg = lambda r: 'OK' if float(r.gap) < 0.02 else 'excluded_gap'   # noqa: E731
    dn = on_day(base, base); Ro = clock_rows(dn, Aon, [dayo], ON.trades, None, NA.USD_PT, NA.COST, 'x', status_of=sg, entry_of=lambda x: float(ON.P(dn, inst(x, 9, 35)))).iloc[0]
    chk('ON-range AGAINST: moved up through the overnight high, still beyond it at 09:35 -> short from 10004 (the 09:35 price), back to 10000 by 10:30 = +4 pts', Ro.side == -1 and Ro.entry == base + 4 and abs(Ro.pts - 4.0) < 1e-9 and Ro.counted)
    dg = on_day(9000.0, base); Rg = clock_rows(dg, Aon, [dayo], ON.trades, None, NA.USD_PT, NA.COST, 'x', status_of=sg).iloc[0]
    chk('ON-range on a gap day (|09:30 vs prior 16:00| >= 2%): status excluded_gap, not counted (non-gap days only)', (not Rg.counted) and Rg.status == 'excluded_gap')


def _st_members(chk, tmp):
    """Freezing, idempotence, forward-only, event days, warm-up, blindness, NO_SOURCE (all synthetic)."""
    day = pd.Timestamp('2027-01-13'); A = pd.Series([20.0], index=[day]); gd = gold_day(day, lambda m: 100.0 if m < 511 else (101.0 if m < 540 else 103.0))
    ctx = Ctx(gold=gd, cal=dict(rel={day}, kind={day: 'CPI'}, ppi=set(), cpi={day}), now=pd.Timestamp('2027-02-01', tz=TZ), A_gold=A); out = os.path.join(tmp, 'o')
    buf = io.StringIO()
    with redirect_stdout(buf): log_stage(['--member', 'gold_cpi_against'], ctx, out, FORWARD_FROM)
    P = os.path.join(out, 'gold_cpi_against'); L1 = pd.read_parquet(os.path.join(P, 'log.parquet')); txt = buf.getvalue()
    chk('log: one frozen row for the CPI day; stdout holds counts and a status only (no points, no dollars)', len(L1) == 1 and L1.counted.all() and 'counted    1' in txt and not any(f'{v:.2f}' in txt or f'{v:g}' in txt.replace('2027', '') for v in (L1.pts[0], L1.net_usd[0], L1.entry[0])))
    with redirect_stdout(io.StringIO()): log_stage(['--member', 'gold_cpi_against'], ctx, out, FORWARD_FROM)
    L2 = pd.read_parquet(os.path.join(P, 'log.parquet')); chk('idempotent: a second log run on the same data adds nothing and rewrites nothing', L2.equals(L1) and json.load(open(os.path.join(P, 'sessions.json'))) == ['2027-01-13'])
    ctx2 = Ctx(gold=gold_day(day, lambda m: 100.0 if m < 511 else (101.0 if m < 540 else 90.0)), cal=ctx.cal(), now=ctx.now, A_gold=A)
    with redirect_stdout(io.StringIO()): log_stage(['--member', 'gold_cpi_against'], ctx2, out, FORWARD_FROM)
    chk('frozen at first insert: the same session on changed bars is never rewritten', pd.read_parquet(os.path.join(P, 'log.parquet')).equals(L1))
    bad = False
    try: freeze(frame([]), [], out_row_frame(pd.Timestamp('2026-12-15')), [pd.Timestamp('2026-12-15')])
    except AssertionError: bad = True
    chk('forward only: a session dated before 2026-12-16 is refused (assert)', bad)
    r_nodates, _ = run_member('gold_ppi_0930', ctx, os.path.join(tmp, 'o2'), FORWARD_FROM)
    chk('PPI with no forward date on file: NO_DATA, zero rows, nothing guessed', r_nodates['data'].startswith('NO_DATA') and r_nodates['new_rows'] == 0 and r_nodates['dates_known'] == 0)
    late = Ctx(gold=gd.iloc[:60], cal=ctx.cal(), now=ctx.now, A_gold=A); r_late, _ = run_member('gold_cpi_against', late, os.path.join(tmp, 'o3'), FORWARD_FROM)
    chk('an event day whose exit bar is not in the store yet is NOT frozen (no row, no session)', r_late['new_days'] == 0 and r_late['days'] == 0)
    # after-hours member: warm-up, an event day, completeness, against side
    d, bigday = ah_bars(); cx = Ctx(nq=d, now=pd.Timestamp('2027-06-01', tz=TZ)); R, done, info = m_after_hours(cx, set(), FORWARD_FROM, pd.Timestamp('2100-01-01'))
    rb = R[R.day == bigday]
    chk('after hours: the big 16:00-16:14 day is an event day (the study\'s own events()), its row is counted, side AGAINST the reaction (up reaction -> short), data OK', bigday in done and len(rb) == 1 and bool(rb.counted.iloc[0]) and rb.side.iloc[0] == -1 and info['data'] == 'OK')
    dth = d[d.index < AH.at([pd.Timestamp('2027-01-20')], (0, 0))[0]]; R2, done2, info2 = m_after_hours(Ctx(nq=dth), set(), FORWARD_FROM, pd.Timestamp('2100-01-01'))
    chk('after hours: before 120 usable sessions the threshold is missing -> WARMING, no event', info2['data'].startswith('WARMING') and done2 == [] and len(R2) == 0)
    nxt = d[d.index < AH.at([bigday + pd.offsets.BDay(1)], (9, 24))[0]]; R3, done3, _ = m_after_hours(Ctx(nq=nxt), set(), FORWARD_FROM, pd.Timestamp('2100-01-01'))
    chk('after hours: the event is not frozen until the 09:24 bar of the next session is in the store (earlier events still are)', bigday not in done3 and bigday in done and len(R3[R3.day == bigday]) == 0)
    T = NAO.table(d, [bigday], 2.0, 2.0, side_mode='against').iloc[0]; x = rb.iloc[0]
    chk('after hours: points and dollars are the study table() against: pts = side x (exit - entry), net = the study\'s own net', abs(x.pts - T.side * T.pts) < 1e-9 and abs(x.net_usd - T.net) < 1e-9 and x.entry == T.entry)
    # VWAP15: the study's vwap_trend on 15-minute marks, one row per trade
    up = 10000 + np.r_[np.linspace(1, 10, 5), np.linspace(10.5, 400, NB.NB - 5)]; g = AO.one_day(up); dlast = len(g['days']) - 1; F = NB.features(g); sp = NB.spec('NQ'); lo0 = pd.Timestamp('2000-01-01')
    gx = Ctx(g_nq=(g, g['days'][-1]), now=pd.Timestamp('2027-01-01', tz=TZ)); R, done, _ = m_vwap15(gx, set(), lo0, pd.Timestamp('2100-01-01')); ref = AO.vwap_trend(g, np.flatnonzero(F['ok']), 15)
    chk('VWAP15: rows = the study function\'s own trades on every full session (same count, same points); net = pts x 2 - 2.00 per trade', len(R) == len(ref) and len(R) > 0 and np.allclose(R.pts, ref.pts) and np.allclose(R.net_usd, ref.pts * sp['usd'] - sp['cost']) and R.counted.all())
    early = Ctx(g_nq=(g, g['days'][-1]), now=pd.Timestamp(g['days'][-1]).tz_localize(TZ) + pd.Timedelta(hours=12)); R4, done4, _ = m_vwap15(early, set(), lo0, pd.Timestamp('2100-01-01'))
    chk('VWAP15: a session still in progress (12:00 ET) is not frozen; sessions before it are', pd.Timestamp(g['days'][-1]) not in set(done4) and len(done4) == len(done) - 1)
    shas = {k: sha_of(f) for k, f in (('a', GOLD['gold_ppi_0930']['files']), ('b', NEWS_FILES[:1]))}
    chk('rule_sha: 12 hex characters, stored on every row, differs between a gold and an NQ member', all(len(v) == 12 for v in shas.values()) and shas['a'] != shas['b'] and (L1.rule_sha.str.len() == 12).all())
    import builtins; real = globals()['load_gold']; globals()['load_gold'] = lambda: (_ for _ in ()).throw(NoSource('x'))
    try:
        b2 = io.StringIO()
        with redirect_stdout(b2): log_stage(['--member', 'gold_cpi_against'], Ctx(cal=ctx.cal()), os.path.join(tmp, 'o4'), FORWARD_FROM)
    finally: globals()['load_gold'] = real
    chk('a gold store that cannot be had is NO_SOURCE (printed), never a download and never a crash', 'NO_SOURCE' in b2.getvalue())
    ev = {pd.Timestamp('2027-01-13'), pd.Timestamp('2026-12-10'), pd.Timestamp('2027-01-16')}
    chk('event dates: only weekdays on or after the forward start are taken (todo / fwd)', [str(x.date()) for x in todo(ev, set(), FORWARD_FROM, pd.Timestamp('2100-01-01'))] == ['2027-01-13', '2027-01-16'] and [str(x.date()) for x in fwd(ev, FORWARD_FROM, pd.Timestamp('2100-01-01'))] == ['2027-01-13'])


def out_row_frame(day): return frame([out_row(day, 1, 100.0, 1.0, 2.0, 2.0, 'x')])


def selftest():
    ok = []; tmp = tempfile.mkdtemp()
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    _st_clock(chk); _st_members(chk, tmp)
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''; av = sys.argv[2:]
    {'selftest': selftest, 'log': lambda: log_stage(av), 'dry': lambda: dry_stage(av), 'dates': lambda: dates_stage(av)}.get(st, lambda: sys.exit(__doc__))()
