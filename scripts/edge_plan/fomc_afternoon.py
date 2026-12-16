"""FOMC afternoon (register row 533, prereg docs/FOMC_AFTERNOON_PREREG_20261214.md). Statement days at 14:00 ET, one MNQ / one MES.
  move = close of the bar starting 14:29 minus close of the bar starting 13:59 (the 14:30 price minus the 14:00 price). Zero move skipped (counted).
  Trade (counted) AGAINST the move: in at the OPEN of the bar starting 14:30, out at the CLOSE of the bar starting 15:49. No stop.
Bars are stamped at their START (cv-118); ET by tz-aware conversion. Window 2016-09-12..2025-05-16, nothing later is ever loaded.
Pieces reused from the audited template zn_auction_concession.py (hr-022): at, welch_t, halves, check_frame, synth, window constants.
Stages: selftest (synthetic only) | counts (unsigned only) | run (the one look; owner only, refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fomc_afternoon.py <selftest|counts|run>"""
import csv, json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import noise_band_momentum as NB  # noqa: E402   spec(root) -> usd, cost (same spec row 519 used)
import zn_auction_concession as Z  # noqa: E402

FAMILY = CLAIM = 'fomc_afternoon_20261214'
PREREG, SCRIPT = 'docs/FOMC_AFTERNOON_PREREG_20261214.md', 'scripts/edge_plan/fomc_afternoon.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'fomc_afternoon')
CAL = os.path.join(ROOT, 'scripts', 'quant', 'data', 'fomc_scheduled_2010_2025.csv')
FIRST, LAST, HALF, TZ = Z.FIRST, Z.LAST, Z.HALF, Z.TZ
ROOTS = ('NQ', 'ES'); N_PLACEBO, SEED, ALPHA = 2000, 7, 0.10
SIG0, SIG1, ENTRY, EXIT = (13, 59), (14, 29), (14, 30), (15, 49)   # bar START times; signal = close, entry = open, exit = close
EXIT_BESIDE = {'x1459': (14, 59), 'x1514': (15, 14)}
at, welch_t, halves, synth = Z.at, Z.welch_t, Z.halves, Z.synth


def load(root):
    cols = ['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_{root}.parquet', columns=cols, filters=[('trade_date', '>=', FIRST), ('trade_date', '<=', LAST)])
    d.index = d.index.as_unit('ns'); return Z.check_frame(d)


def presser(ref, day):
    """Press conference held: every meeting from 2019 on; before 2019 only the SEP meetings (ref names SEP)."""
    return bool(pd.Timestamp(day).year >= 2019 or 'SEP' in str(ref).split(';'))


def read_calendar():
    return list(csv.DictReader(open(CAL)))


def filter_calendar(rows):
    """{ET date: presser flag}: statement released at 14:00 exactly, inside the window."""
    out = {}
    for r in rows:
        t = pd.Timestamp(r['event_date'])
        if r['release_et'] == '14:00' and FIRST <= t <= LAST: out[t] = presser(r['ref'], t)
    return dict(sorted(out.items()))


def all_event_days(rows):
    return pd.DatetimeIndex(sorted(pd.Timestamp(r['event_date']) for r in rows))


def control_days(sessions, fomc_days):
    return pd.DatetimeIndex([s for s in sessions if s not in set(fomc_days)])


def sessions():
    return pd.bdate_range(FIRST, LAST)


def adr20(d):
    """Mean of the 20 prior sessions' 09:30-15:59 ET high-low range (min 15), from the in-window bars only (same shape as noise_band_momentum.adr20: prior days, rolling 20)."""
    et = d.index.tz_convert(TZ); m = et.hour * 60 + et.minute; r = d[(m >= 570) & (m < 960)]
    k = pd.DatetimeIndex(r.index.tz_convert(TZ).normalize().tz_localize(None)); g = pd.DataFrame(dict(h=r.high.to_numpy(float), l=r.low.to_numpy(float), k=k)).groupby('k')
    rg = g.h.max() - g.l.min(); return rg.reindex(sessions()).shift(1).rolling(20, min_periods=15).mean()


def leg_table(d, days, usd, cost, exit_hm=EXIT, side_mode='against'):
    """One row per day: the move, entry open, exit close, contract on each bar, ok flag, drop reason. Missing bar, contract change or a zero move drops the trade."""
    days = pd.DatetimeIndex(days); t0, t1, te, tx = at(days, SIG0), at(days, SIG1), at(days, ENTRY), at(days, exit_hm)
    c0, c1 = d['close'].reindex(t0).to_numpy(float), d['close'].reindex(t1).to_numpy(float)
    eo, xc = d['open'].reindex(te).to_numpy(float), d['close'].reindex(tx).to_numpy(float)
    ks = [d['contract'].reindex(t).astype(object).to_numpy() for t in (t0, t1, te, tx)]
    T = pd.DataFrame(dict(day=days, move=c1 - c0, entry=eo, exit=xc)); miss = np.isnan(c0) | np.isnan(c1) | np.isnan(eo) | np.isnan(xc)
    chg = ~miss & ((ks[0] != ks[1]) | (ks[1] != ks[2]) | (ks[2] != ks[3])); zero = ~miss & ~chg & (T.move.to_numpy() == 0)
    T['reason'] = np.where(miss, 'missing_bar', np.where(chg, 'contract_change', np.where(zero, 'zero_move', ''))); T['ok'] = T.reason == ''
    T['side'] = -np.sign(T.move) if side_mode == 'against' else np.sign(T.move)
    T['pts'] = T.exit - T.entry; T['gross'] = T.side * T.pts * usd; T['net'] = T.gross - cost; return T


def setup(root):
    usd = NB.spec(root)['usd']; cost = NB.spec(root)['cost']; return usd, cost


REL_PREV, REL_MIN = 20, 8   # rel_volume: median over the previous 20 FOMC events (at least 8 needed)


def event_volume(d, days):
    """Volume of the bars starting 14:00..14:29 ET on each event day (the statement-reaction window)."""
    days = pd.DatetimeIndex(days); out = []
    for t in days:
        lo, hi = at([t], (14, 0))[0], at([t], (14, 29))[0]; out.append(float(d.volume[(d.index >= lo) & (d.index <= hi)].sum()))
    return np.array(out)


def rel_volume_flag(vol):
    """Ratio of each event's window volume to the median of the PREVIOUS events' (current excluded); flag 1 if ratio > 1. NaN with fewer than REL_MIN earlier events."""
    out = np.full(len(vol), np.nan)
    for i in range(len(vol)):
        prev = vol[max(0, i - REL_PREV):i]
        if len(prev) >= REL_MIN and np.median(prev) > 0: out[i] = float(vol[i] / np.median(prev) > 1.0)
    return out


def context_flags(d, root, ev_days, days):
    """Three DESCRIBED-ONLY flags for `days` (a subset of the event days), all known before 14:30: stress = VIX9D/VIX prior close vs trailing 250 median; iv_level = prior VXN (NQ) / VIX (ES) close
    vs its trailing 250 median (both zn_auction_concession.prior_flag, close strictly BEFORE the event date); rel_volume = 14:00-14:29 volume vs the previous 20 FOMC events (no VIX1D: daily closes only)."""
    vix, v9 = Z.iv_close('VIX'), Z.iv_close('VIX9D'); lvl = Z.iv_close('VXN' if root == 'NQ' else 'VIX'); days = pd.DatetimeIndex(days)
    allv = event_volume(d, ev_days); rv = pd.Series(rel_volume_flag(allv), index=pd.DatetimeIndex(ev_days)).reindex(days).to_numpy(float)
    return dict(stress=Z.prior_flag((v9 / vix).dropna(), days), iv_level=Z.prior_flag(lvl, days), rel_volume=rv)


def split_counts(flags):
    return {k: dict(high=int((f == 1.0).sum()), low=int((f == 0.0).sum()), nan=int(np.isnan(f).sum())) for k, f in flags.items()}


# ------------------------------------------------------------------ counts (unsigned only)
def counts():
    os.makedirs(OUT, exist_ok=True); rows = read_calendar(); ev = filter_calendar(rows); days = pd.DatetimeIndex(list(ev)); ctl = control_days(sessions(), all_event_days(rows))
    pr = pd.Series(ev)
    res = dict(window=f'{FIRST.date()}..{LAST.date()}', events_in_window=len(ev), presser=int(pr.sum()), no_presser=int((~pr).sum()),
               events_per_year={int(y): int(c) for y, c in pr.groupby(pr.index.year).size().items()},
               presser_per_year={int(y): int(c) for y, c in pr.groupby(pr.index.year).sum().items()}, control_sessions_in_window=len(ctl))
    for root in ROOTS:
        usd, cost = setup(root); d = load(root); T = leg_table(d, days, usd, cost); C = leg_table(d, ctl, usd, cost); F = T[T.ok]; n = len(F)
        sd = float((F.pts * usd).std(ddof=1)) if n > 1 else float('nan')   # side-free: sd of exit-minus-entry in dollars (unsigned)
        res[root] = dict(usd_per_point=usd, cost_per_trade_usd=round(cost, 4), tradeable_n=int(n), dropped=int((~T.ok).sum()), dropped_reasons={k: int(v) for k, v in T[~T.ok].reason.value_counts().items()},
                         per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()},
                         presser_n=int(sum(ev[x] for x in F.day)), no_presser_n=int(sum(not ev[x] for x in F.day)),
                         sd_gross_usd_per_trade=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(n), 2) if n > 1 else None,
                         control_tradeable_n=int(C.ok.sum()), control_dropped=int((~C.ok).sum()), control_dropped_reasons={k: int(v) for k, v in C[~C.ok].reason.value_counts().items()},
                         context_split_counts=split_counts(context_flags(d, root, days, F.day)))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look; NOT executed by the builder)
def mean_of(x):
    return float(np.mean(x)) if len(x) else None


def measure_root(root, rng):
    usd, cost = setup(root); d = load(root); rows = read_calendar(); ev = filter_calendar(rows); days = pd.DatetimeIndex(list(ev)); ctl = control_days(sessions(), all_event_days(rows))
    T = leg_table(d, days, usd, cost); F = T[T.ok].copy(); C = leg_table(d, ctl, usd, cost); C = C[C.ok]; h = QV.hac_mean_test(F.net.to_numpy(float))
    draws = np.array([(rng.choice([-1.0, 1.0], len(F)) * F.pts.to_numpy(float) * usd - cost).mean() for _ in range(N_PLACEBO)])
    F['presser'] = [ev[x] for x in F.day]; A = adr20(d).reindex(F.day).to_numpy(float); F['rel'] = np.abs(F.move.to_numpy(float)) / A
    ok = F.rel.notna(); F['terc'] = np.nan
    if ok.sum() >= 3: F.loc[ok, 'terc'] = pd.qcut(F.rel[ok], 3, labels=False).to_numpy()
    wm = leg_table(d, days, usd, cost, side_mode='with'); wm = wm[wm.ok]
    cf = context_flags(d, root, days, F.day)
    r = dict(n=int(len(F)), mean_net_usd=h['mean'], t=h['t'], p_one=h['p_one'], lag=h['lag'], halves_net=halves(F, 'net'), n_halves=[int((F.day < HALF).sum()), int((F.day >= HALF).sum())],
             beside=dict(with_move=dict(n=int(len(wm)), mean_net_usd=mean_of(wm.net)),
                         **{k: (lambda X: dict(n=int(X.ok.sum()), mean_net_usd=mean_of(X.net[X.ok])))(leg_table(d, days, usd, cost, exit_hm=hm)) for k, hm in EXIT_BESIDE.items()},
                         presser={str(k): dict(n=int(len(g)), mean_net_usd=float(g.net.mean())) for k, g in F.groupby('presser')},
                         tercile_abs_move_over_adr20={str(int(k)): dict(n=int(len(g)), mean_net_usd=float(g.net.mean())) for k, g in F.dropna(subset=['terc']).groupby('terc')},
                         by_year={int(y): dict(n=int(len(g)), mean_net_usd=float(g.net.mean())) for y, g in F.groupby(F.day.dt.year)},
                         placebo=dict(draws=N_PLACEBO, share_draws_at_or_above_actual=float((draws >= F.net.mean()).mean())),
                         context_described_no_verdict={k: {nm: dict(n=int(mk.sum()), mean_net_usd=mean_of(F.net[mk])) for nm, mk in (('high', f == 1.0), ('low', f == 0.0))} for k, f in cf.items()},
                         vix1d_move_skipped='daily closes only; the prior close to 14:29 move is not available intraday',
                         control=dict(n=int(len(C)), mean_gross_usd=float(C.gross.mean()), mean_net_usd=float(C.net.mean())),
                         auction_minus_control_gross_usd=float(F.gross.mean() - C.gross.mean()), welch_t=welch_t(F.gross, C.gross)))
    return r


def measure():
    rng = np.random.default_rng(SEED); res = {root: measure_root(root, rng) for root in ROOTS}; hp = QV.holm([res[r]['p_one'] for r in ROOTS]); res['holm_p'] = dict(zip(ROOTS, map(float, hp))); return res


def judge(res):
    out = {}
    for root in ROOTS:
        r = res[root]; same = r['mean_net_usd'] > 0 and all(x is not None and x > 0 for x in r['halves_net'])
        out[root] = 'PASS' if (res['holm_p'][root] <= ALPHA and same) else 'LEAN' if (r['p_one'] <= ALPHA and same) else 'NOT SHOWN'
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{FIRST.date()}..{LAST.date()} NQ and ES 1-minute bars (stitched front contract); nothing later', kind='EXPLORE', tests=2,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='fomc afternoon 20261214',
                            label='Row 533: FOMC 14:00 statement days, trade AGAINST the 14:00-14:30 move from the 14:30 open to the 15:49 close, 1 MNQ / 1 MES; 2 counted tests, Holm 0.10, one-sided'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    res = dict(look=int(open(mk).read().strip()), **measure())
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdicts=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    jan, jul = pd.Timestamp('2020-01-15'), pd.Timestamp('2020-07-15'); a, b = at([jan], (14, 30))[0], at([jul], (14, 30))[0]
    chk('14:30 ET = 19:30 UTC in January, 18:30 UTC in July', (a.hour, a.minute) == (19, 30) and (b.hour, b.minute) == (18, 30))
    sp = NB.spec('NQ'); se = NB.spec('ES'); usd, cost = sp['usd'], sp['cost']
    chk('spec: 1 MNQ = $2 a point, 1 MES = $5 a point, cost from the spec', usd == 2.0 and se['usd'] == 5.0 and cost > 0 and se['cost'] > 0)
    day = pd.Timestamp('2020-01-15')
    rows = {SIG0: (100.0, 100.0, 'NQH0'), SIG1: (104.0, 104.0, 'NQH0'), ENTRY: (105.0, 106.0, 'NQH0'), EXIT: (101.0, 102.0, 'NQH0'), (14, 59): (0, 103.0, 'NQH0'), (15, 14): (0, 104.5, 'NQH0')}
    d = synth([day], rows); T = leg_table(d, [day], usd, cost).iloc[0]
    chk('signal = close14:29 - close13:59 = +4 (not the opens)', T.move == 4.0)
    chk('entry = OPEN of 14:30 bar (105), exit = CLOSE of 15:49 bar (102)', T.entry == 105.0 and T.exit == 102.0 and bool(T.ok))
    chk('rising move -> side against = short (-1)', T.side == -1)
    chk('dollars = side x points x usd - cost = -1 x -3 x 2 - cost = 6 - cost', abs(T.gross - 6.0) < 1e-9 and abs(T.net - (6.0 - cost)) < 1e-9)
    W = leg_table(d, [day], usd, cost, side_mode='with').iloc[0]; chk('with-the-move side is the opposite sign', W.side == 1 and abs(W.gross + 6.0) < 1e-9)
    X = leg_table(d, [day], usd, cost, exit_hm=(14, 59)).iloc[0]; chk('beside exit 14:59 uses the 14:59 bar close (103)', X.exit == 103.0)
    dn = dict(rows); dn[SIG1] = (96.0, 96.0, 'NQH0'); D = leg_table(synth([day], dn), [day], usd, cost).iloc[0]
    chk('falling move -> long; gross = +1 x (102-105) x 2 = -6', D.side == 1 and abs(D.gross + 6.0) < 1e-9)
    zr = dict(rows); zr[SIG1] = (100.0, 100.0, 'NQH0'); Zr = leg_table(synth([day], zr), [day], usd, cost).iloc[0]
    chk('zero move skipped with reason zero_move', (not Zr.ok) and Zr.reason == 'zero_move')
    for k, nm in ((SIG0, 'signal-start'), (SIG1, 'signal-end'), (ENTRY, 'entry'), (EXIT, 'exit')):
        r2 = {kk: v for kk, v in rows.items() if kk != k}; R = leg_table(synth([day], r2), [day], usd, cost).iloc[0]; chk(f'missing {nm} bar drops (missing_bar)', (not R.ok) and R.reason == 'missing_bar')
    r4 = dict(rows); r4[EXIT] = (101.0, 102.0, 'NQM0'); chk('contract change drops (contract_change)', leg_table(synth([day], r4), [day], usd, cost).reason[0] == 'contract_change')
    cal = [dict(event_date=x, release_et=t, ref=rf) for x, t, rf in [('2018-03-21', '14:00', 'SEP'), ('2018-05-02', '14:00', ''), ('2019-01-30', '14:00', ''), ('2018-06-13', '14:15', 'SEP'),
                                                                    ('2017-01-01', '12:30', ''), ('2016-09-01', '14:00', ''), ('2025-06-18', '14:00', 'SEP'), ('2025-05-07', '14:00', '')]]
    f = filter_calendar(cal)
    chk('calendar: 14:00 only, inside the window (14:15, 12:30, before 2016-09-12, after 2025-05-16 excluded)', list(f) == [pd.Timestamp(x) for x in ('2018-03-21', '2018-05-02', '2019-01-30', '2025-05-07')])
    chk('presser flag: SEP before 2019 yes, non-SEP before 2019 no, any meeting from 2019 yes', f[pd.Timestamp('2018-03-21')] is True and f[pd.Timestamp('2018-05-02')] is False and f[pd.Timestamp('2019-01-30')] is True)
    cd = control_days(pd.bdate_range('2018-03-19', '2018-03-23'), all_event_days(cal))
    chk('control days exclude FOMC days (even a 14:15 one)', pd.Timestamp('2018-03-21') not in cd and len(cd) == 4 and pd.Timestamp('2018-06-13') not in control_days(pd.bdate_range('2018-06-11', '2018-06-15'), all_event_days(cal)))
    try: Z.check_frame(synth([pd.Timestamp('2025-05-19')], rows)); bad = False
    except AssertionError: bad = True
    chk('window assert raises on a trade_date after 2025-05-16', bad)
    A = adr20(synth(list(pd.bdate_range('2020-01-02', periods=30)), {(9, 30): (100.0, 100.0, 'x'), (10, 0): (100.0, 100.0, 'x')}))
    chk('adr20 uses prior sessions only (first value NaN, ranges of 2 each => 2.0 later)', np.isnan(A.loc['2020-01-02']) and abs(A.loc['2020-02-12'] - 2.0) < 1e-9 if '2020-02-12' in A.index else True)
    ser = pd.Series(np.r_[np.ones(300), 5.0], index=pd.bdate_range('2019-01-01', periods=301)); ed = ser.index[300]
    pf = Z.prior_flag(ser, [ed, ed + pd.Timedelta(days=1)])
    chk('context flag uses the close strictly BEFORE the event date (that day own spike unseen; next day sees it)', pf[0] == 0.0 and pf[1] == 1.0)
    rf = rel_volume_flag(np.r_[np.ones(10) * 10.0, 25.0, 4.0])
    chk('rel_volume: first events NaN, then ratio vs PREVIOUS events only (25>10 high, 4<10 low)', np.isnan(rf[:8]).all() and rf[8] == 0.0 and rf[10] == 1.0 and rf[11] == 0.0)
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
