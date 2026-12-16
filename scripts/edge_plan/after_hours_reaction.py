"""After-hours reaction on NQ (register row 534, prereg docs/AFTER_HOURS_REACTION_PREREG_20261214.md). 1 MNQ, prop window (flat by 16:59).
  Mechanism: mega-cap earnings (and other news) land after the 16:00 cash close; with the stocks' own market thin, dealers and index desks reprice index
  exposure through NQ futures. Does the first quarter hour's reaction keep going, or give back, before the 16:59 flat?
  Event (causal): range of the bars starting 16:00..16:14 ET (>= 10 bars) above the 90th percentile of that range over the previous 250 usable sessions (>= 120).
  move = close of the 16:14 bar minus close of the 15:59 bar. Trade: in at the OPEN of the 16:30 bar, out at the CLOSE of the 16:58 bar. No stop.
  (Before mid-2021 CME halted 16:15-16:30, so 16:30 is the first entry every year has.)
  ONE look, two stages inside it: PICK the side (with / against the move) on 2016-09-12..2021-12-31 = the side whose mean net $ is higher;
  CHECK that side ONCE on 2022-01-01..2025-05-16 (one counted test, one-sided HAC p <= 0.10, mean > 0). Everything else is beside.
Bars stamped at their START (cv-118); ET by tz-aware conversion. Nothing after 2025-05-16 is loaded (check_frame asserts).
Reused (hr-022): zn_auction_concession (at, check_frame, iv_close, prior_flag, window constants), noise_band_momentum.spec (cost), validate (HAC, block CI).
Stages: selftest (synthetic only) | counts (unsigned only) | run (the one look; owner only, refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/after_hours_reaction.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import noise_band_momentum as NB  # noqa: E402
import zn_auction_concession as Z  # noqa: E402

FAMILY = CLAIM = 'after_hours_reaction_20261214'
PREREG, SCRIPT = 'docs/AFTER_HOURS_REACTION_PREREG_20261214.md', 'scripts/edge_plan/after_hours_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'after_hours_reaction')
FIRST, LAST, TZ = Z.FIRST, Z.LAST, Z.TZ
PICK_END, CHECK_START = pd.Timestamp('2021-12-31'), pd.Timestamp('2022-01-01')
SIG0, W0, W1, ENTRY, EXIT = (15, 59), (16, 0), (16, 14), (16, 30), (16, 58)   # bar START times
EXIT_BESIDE = {'x1644': (16, 44)}; ENTRY_BESIDE_1615 = (16, 15)              # 16:15 entry only exists after the halt was removed (beside)
PCTL, LOOK, LOOK_MIN, MIN_BARS = 0.90, 250, 120, 10
N_PLACEBO, SEED, ALPHA, RV_LOOK = 2000, 7, 0.10, 20
at = Z.at


def load(root='NQ'):
    cols = ['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_{root}.parquet', columns=cols, filters=[('trade_date', '>=', FIRST), ('trade_date', '<=', LAST)])
    d.index = d.index.as_unit('ns'); return Z.check_frame(d)


def window_stats(d):
    """Per ET calendar day: high-low range, bar count and volume of the bars starting 16:00..16:14 ET."""
    et = d.index.tz_convert(TZ); m = et.hour * 60 + et.minute; lo, hi = W0[0] * 60 + W0[1], W1[0] * 60 + W1[1]
    w = d[(m >= lo) & (m <= hi)]; k = pd.DatetimeIndex(w.index.tz_convert(TZ).normalize().tz_localize(None))
    g = pd.DataFrame(dict(h=w.high.to_numpy(float), l=w.low.to_numpy(float), v=w.volume.to_numpy(float), k=k)).groupby('k')
    return pd.DataFrame(dict(rng=g.h.max() - g.l.min(), n=g.h.size(), vol=g.v.sum()))


def events(ws):
    """Event days: usable (>= MIN_BARS bars) and range above the PCTL quantile of the previous LOOK usable sessions (>= LOOK_MIN; current excluded)."""
    u = ws[ws.n >= MIN_BARS].copy(); thr = u.rng.rolling(LOOK, min_periods=LOOK_MIN).quantile(PCTL).shift(1)
    u['thr'] = thr; u['event'] = u.rng > u.thr; return u


def leg_table(d, days, usd, cost, entry=ENTRY, exit_hm=EXIT, side_mode='with'):
    """One row per day: the move, entry open, exit close, ok flag, drop reason (missing bar, contract change, zero move)."""
    days = pd.DatetimeIndex(days); t0, t1, te, tx = at(days, SIG0), at(days, W1), at(days, entry), at(days, exit_hm)
    c0, c1 = d['close'].reindex(t0).to_numpy(float), d['close'].reindex(t1).to_numpy(float)
    eo, xc = d['open'].reindex(te).to_numpy(float), d['close'].reindex(tx).to_numpy(float)
    ks = [d['contract'].reindex(t).astype(object).to_numpy() for t in (t0, t1, te, tx)]
    T = pd.DataFrame(dict(day=days, move=c1 - c0, entry=eo, exit=xc)); miss = np.isnan(c0) | np.isnan(c1) | np.isnan(eo) | np.isnan(xc)
    chg = ~miss & ((ks[0] != ks[1]) | (ks[1] != ks[2]) | (ks[2] != ks[3])); zero = ~miss & ~chg & (T.move.to_numpy() == 0)
    T['reason'] = np.where(miss, 'missing_bar', np.where(chg, 'contract_change', np.where(zero, 'zero_move', ''))); T['ok'] = T.reason == ''
    T['side'] = np.sign(T.move) if side_mode == 'with' else -np.sign(T.move)
    T['pts'] = T.exit - T.entry; T['gross'] = T.side * T.pts * usd; T['net'] = T.gross - cost; return T


def season(days):
    """1 if the ET date falls 15 Jan-15 Feb, 15 Apr-15 May, 15 Jul-15 Aug or 15 Oct-15 Nov (the mega-cap reporting weeks), else 0. Described only."""
    days = pd.DatetimeIndex(days); md = days.month * 100 + days.day
    return np.array([float(any(lo <= x <= hi for lo, hi in ((115, 215), (415, 515), (715, 815), (1015, 1115)))) for x in md])


def rel_volume_flag(ws, days):
    """16:00-16:14 volume vs its median over the previous RV_LOOK usable sessions (current excluded); 1 if above."""
    u = ws[ws.n >= MIN_BARS]; med = u.vol.rolling(RV_LOOK, min_periods=RV_LOOK // 2).median().shift(1); r = (u.vol / med).reindex(pd.DatetimeIndex(days)).to_numpy(float)
    return np.where(np.isnan(r), np.nan, (r > 1.0).astype(float))


def context_flags(ws, days):
    vix, v9, vxn = Z.iv_close('VIX'), Z.iv_close('VIX9D'), Z.iv_close('VXN'); days = pd.DatetimeIndex(days)
    return dict(stress=Z.prior_flag((v9 / vix).dropna(), days), iv_level=Z.prior_flag(vxn, days), rel_volume=rel_volume_flag(ws, days))


def spec():
    s = NB.spec('NQ'); return s['usd'], s['cost']


def stat(x):
    x = np.asarray(x, float)
    if len(x) < 3: return dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None)
    h = QV.hac_mean_test(x); return dict(n=int(len(x)), mean=float(x.mean()), median=float(np.median(x)), t=float(h['t']), p_one=float(h['p_one']), ci90=[float(v) for v in QV.block_ci(x)], hit=float((x > 0).mean()))


# ------------------------------------------------------------------ counts (unsigned only)
def counts():
    os.makedirs(OUT, exist_ok=True); usd, cost = spec(); d = load(); ws = window_stats(d); E = events(ws); ev = E[E.event].index
    T = leg_table(d, ev, usd, cost); F = T[T.ok]; pk, ck = F[F.day <= PICK_END], F[F.day >= CHECK_START]
    sd_ck = float((ck.pts * usd).std(ddof=1)) if len(ck) > 1 else float('nan')
    res = dict(window=f'{FIRST.date()}..{LAST.date()}', usable_sessions=int((ws.n >= MIN_BARS).sum()), events=int(len(ev)), tradeable=int(len(F)),
               dropped={k: int(v) for k, v in T[~T.ok].reason.value_counts().items()}, per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()},
               pick_n=int(len(pk)), check_n=int(len(ck)), usd_per_point=usd, cost_usd=round(cost, 4),
               check_sd_usd_unsigned=round(sd_ck, 2), check_finds_80pct_usd=round(2.12 * sd_ck / np.sqrt(len(ck)), 2) if len(ck) > 1 else None,
               median_event_range_pts=float(E[E.event].rng.median()), median_all_range_pts=float(E.rng.median()),
               season_share=float(season(F.day).mean()), weekday={int(k): int(v) for k, v in F.day.dt.dayofweek.value_counts().sort_index().items()},
               context_counts_check={k: dict(high=int((f == 1).sum()), low=int((f == 0).sum()), nan=int(np.isnan(f).sum())) for k, f in context_flags(ws, ck.day).items()})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look)
def measure():
    usd, cost = spec(); d = load(); ws = window_stats(d); E = events(ws); ev = E[E.event].index
    W = leg_table(d, ev, usd, cost, side_mode='with'); W = W[W.ok]; A = leg_table(d, ev, usd, cost, side_mode='against'); A = A[A.ok]
    pw, pa = W[W.day <= PICK_END].net.mean(), A[A.day <= PICK_END].net.mean(); side = 'with' if pw > pa else 'against'
    S = W if side == 'with' else A; ck = S[S.day >= CHECK_START].copy(); pk = S[S.day <= PICK_END]
    rng = np.random.default_rng(SEED); draws = np.array([(rng.choice([-1.0, 1.0], len(ck)) * ck.pts.to_numpy(float) * usd - cost).mean() for _ in range(N_PLACEBO)])
    cf = context_flags(ws, S.day); sea = season(S.day)
    nonev = E[~E.event & E.thr.notna()].index; NW = leg_table(d, nonev, usd, cost, side_mode=side); NW = NW[NW.ok]
    e15 = leg_table(d, ev, usd, cost, entry=ENTRY_BESIDE_1615, side_mode=side); e15 = e15[e15.ok]
    res = dict(picked_side=side, pick=dict(with_net=float(pw), against_net=float(pa), n=int(len(pk)), stat=stat(pk.net)),
               COUNTED_CHECK=stat(ck.net),
               beside=dict(check_gross=stat(ck.gross), placebo_share_at_or_above=float((draws >= ck.net.mean()).mean()),
                           whole_window=stat(S.net), by_year={int(y): dict(n=int(len(g)), mean_net=float(g.net.mean())) for y, g in S.groupby(S.day.dt.year)},
                           exit_1644={k: stat((lambda X: X[X.ok].net)(leg_table(d, ev, usd, cost, exit_hm=hm, side_mode=side))) for k, hm in EXIT_BESIDE.items()},
                           entry_1615_after_halt_removed=stat(e15.net),
                           non_event_days_same_side=stat(NW.net),
                           season={nm: stat(S.net[sea == v]) for nm, v in (('reporting_weeks', 1.0), ('other', 0.0))},
                           context_described_no_verdict={k: {nm: stat(S.net[f == v]) for nm, v in (('high', 1.0), ('low', 0.0))} for k, f in cf.items()},
                           context_check_period={k: {nm: stat(S.net[(f == v) & (S.day >= CHECK_START).to_numpy()]) for nm, v in (('high', 1.0), ('low', 0.0))} for k, f in cf.items()}))
    return res


def judge(res):
    c = res['COUNTED_CHECK']; ok = c.get('p_one') is not None and c['p_one'] <= ALPHA and c['mean'] > 0
    return dict(verdict='PASS' if ok else 'NOT SHOWN', rule='side picked on 2016-09..2021-12 by the higher mean net $; PASS = that side on 2022-01..2025-05-16: mean net $ > 0 and one-sided HAC p <= 0.10')


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{FIRST.date()}..{LAST.date()} NQ 1-minute bars (stitched front contract), 16:00-16:59 ET; nothing later', kind='EXPLORE', tests=1,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='after hours reaction 20261214',
                            label='Row 534: NQ after-hours reaction on big 16:00-16:14 days, 16:30 open -> 16:58 close; side picked on 2016-21, checked once on 2022-25; 1 counted test'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    import hashlib
    res = dict(look=int(open(mk).read().strip()), script_sha=hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16], **measure())
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdict=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def synth(days, rows):
    d = Z.synth(days, rows); d['volume'] = 100.0; return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    a, b = at([pd.Timestamp('2020-01-15')], ENTRY)[0], at([pd.Timestamp('2020-07-15')], ENTRY)[0]
    chk('16:30 ET = 21:30 UTC in January, 20:30 UTC in July', (a.hour, a.minute) == (21, 30) and (b.hour, b.minute) == (20, 30))
    usd, cost = spec(); chk('spec: 1 MNQ = $2 a point, cost > 0', usd == 2.0 and cost > 0)
    day = pd.Timestamp('2020-01-15'); rows = {SIG0: (100.0, 100.0, 'NQH0'), W1: (104.0, 104.0, 'NQH0'), ENTRY: (105.0, 106.0, 'NQH0'), EXIT: (107.0, 108.0, 'NQH0'), (16, 44): (0.0, 103.0, 'NQH0')}
    T = leg_table(synth([day], rows), [day], usd, cost).iloc[0]
    chk('move = close 16:14 - close 15:59 = +4; entry = 16:30 OPEN 105; exit = 16:58 CLOSE 108', T.move == 4.0 and T.entry == 105.0 and T.exit == 108.0 and bool(T.ok))
    chk('with side: long, gross = 3 x 2 = 6, net = 6 - cost', T.side == 1 and abs(T.gross - 6.0) < 1e-9 and abs(T.net - (6.0 - cost)) < 1e-9)
    Ag = leg_table(synth([day], rows), [day], usd, cost, side_mode='against').iloc[0]; chk('against side: short, gross -6', Ag.side == -1 and abs(Ag.gross + 6.0) < 1e-9)
    X = leg_table(synth([day], rows), [day], usd, cost, exit_hm=(16, 44)).iloc[0]; chk('beside exit 16:44 close (103)', X.exit == 103.0)
    for k, nm in ((SIG0, '15:59'), (W1, '16:14'), (ENTRY, 'entry'), (EXIT, 'exit')):
        r2 = {kk: v for kk, v in rows.items() if kk != k}; R = leg_table(synth([day], r2), [day], usd, cost).iloc[0]; chk(f'missing {nm} bar drops', (not R.ok) and R.reason == 'missing_bar')
    r4 = dict(rows); r4[EXIT] = (107.0, 108.0, 'NQM0'); chk('contract change drops', leg_table(synth([day], r4), [day], usd, cost).reason[0] == 'contract_change')
    zr = dict(rows); zr[W1] = (100.0, 100.0, 'NQH0'); chk('zero move drops', leg_table(synth([day], zr), [day], usd, cost).reason[0] == 'zero_move')
    # window_stats + events: 300 days with range 2 (open +-1), then a day with range 10 -> event; the first LOOK_MIN days have no threshold
    days = list(pd.bdate_range('2018-01-02', periods=301)); wrows = {(16, mm): (100.0, 100.0, 'NQH8') for mm in range(0, 15)}
    d = synth(days, wrows); last = at([days[-1]], (16, 7))[0]; d.loc[last, 'high'] = 110.0
    ws = window_stats(d); E = events(ws)
    chk('window_stats: 15 bars 16:00..16:14, range 2 on an ordinary day', int(ws.n.iloc[0]) == 15 and abs(ws.rng.iloc[0] - 2.0) < 1e-9)
    chk('events: no threshold before 120 prior days; the spike day (range 11) is an event, ordinary days are not', E.thr.iloc[:LOOK_MIN].isna().all() and bool(E.event.iloc[-1]) and not E.event.iloc[LOOK_MIN:-1].any())
    d2 = d.copy(); d2.loc[at([days[150]], (16, 7))[0], 'high'] = 150.0; E2 = events(window_stats(d2))
    chk('threshold is causal: a spike on day 150 is itself an event, and it cannot be its own reference (shift 1)', bool(E2.event.iloc[150]))
    dd = d[d.index.tz_convert(TZ).minute != 14]; chk('a day with under 10 bars is not usable', (window_stats(dd[dd.index.tz_convert(TZ).minute < 9]).n < MIN_BARS).all())
    chk('season: 2020-01-28 and 2020-10-27 in reporting weeks; 2020-03-10 and 2020-12-08 not', list(season(['2020-01-28', '2020-10-27', '2020-03-10', '2020-12-08'])) == [1.0, 1.0, 0.0, 0.0])
    rv = rel_volume_flag(ws, [days[5], days[30]]); chk('rel_volume: NaN before 10 prior sessions, then equal volume -> not above (0)', np.isnan(rv[0]) and rv[1] == 0.0)
    ser = pd.Series(np.r_[np.ones(300), 5.0], index=pd.bdate_range('2019-01-01', periods=301)); ed = ser.index[300]; pf = Z.prior_flag(ser, [ed, ed + pd.Timedelta(days=1)])
    chk('context flag uses the close strictly before the day', pf[0] == 0.0 and pf[1] == 1.0)
    try: Z.check_frame(synth([pd.Timestamp('2025-05-19')], rows)); bad = False
    except AssertionError: bad = True
    chk('window assert raises after 2025-05-16', bad)
    j1 = judge(dict(COUNTED_CHECK=dict(p_one=0.05, mean=3.0))); j2 = judge(dict(COUNTED_CHECK=dict(p_one=0.2, mean=3.0))); j3 = judge(dict(COUNTED_CHECK=dict(p_one=0.05, mean=-1.0)))
    chk('judge: p .05 mean>0 PASS; p .2 NOT SHOWN; negative mean NOT SHOWN', j1['verdict'] == 'PASS' and j2['verdict'] == 'NOT SHOWN' and j3['verdict'] == 'NOT SHOWN')
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
