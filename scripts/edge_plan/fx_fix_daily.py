"""Daily London 4pm FX fix on 6E (register row 530, prereg docs/FX_FIX_DAILY_PREREG_20261214.md). Template: scripts/gold_crude/sge_auction_gold.py (row 527).
Rule, nothing tuned: every London weekday, pre-move = price(15:57 London) - price(15:42 London); trade AGAINST it from the OPEN of the bar starting 16:03 London (after the 15:57:30-16:02:30 fix window)
to the CLOSE of the bar starting 16:32 London, 1 full 6E (the prop-approved contract), no stop; only |pre-move| strictly above the 75th percentile of the previous 250 events (needs >= 120).
Prices = close of the bar that starts 1 minute before the instant, at most 5 minutes old (gold_clock_times.price_at; cv-118). Window 2016-09-16..2025-05-16, one EXPLORE look, ONE counted test (HAC one-sided, all fires).
Stages: selftest (synthetic only) | counts (unsigned) | run (the one look; owner only, refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fx_fix_daily.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('gold_crude', 'quant', 'edge_plan'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import gold_clock_times as G  # noqa: E402   price_at
import stage_ab  # noqa: E402   SC = stitched bar folder
import validate as QV  # noqa: E402
import evaluate as EV  # noqa: E402   instrument('6E', 'PROP')
import f2_pre_fomc as F2  # noqa: E402   SLIP_TICKS
from sge_auction_gold import causal_fire  # noqa: E402   hr-022: the audited causal cut, not a copy

FAMILY = CLAIM = 'fx_fix_daily_20261214'
PREREG, SCRIPT = 'docs/FX_FIX_DAILY_PREREG_20261214.md', 'scripts/edge_plan/fx_fix_daily.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'fx_fix_daily')
TZ, NY = 'Europe/London', 'America/New_York'
FIRST, LAST, HALF = pd.Timestamp('2016-09-16'), pd.Timestamp('2025-05-16'), pd.Timestamp('2021-01-01')
T_PRE0, T_PRE1, T_ENTRY = (15, 42), (15, 57), (16, 3)          # London clock
EXIT_OFF = {'exit': (16, 32), 'x15': (16, 17), 'x60': (17, 2)}  # bars starting here; close = counted / control exits
N_PLACEBO, SEED, ALPHA = 2000, 7, 0.10


def load():
    cols = ['open', 'high', 'low', 'close', 'trade_date', 'contract']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_6E.parquet', columns=cols, filters=[('trade_date', '<=', LAST)])
    d.index = d.index.as_unit('ns'); assert d.index.is_monotonic_increasing and d.trade_date.max() <= LAST
    return d


def at(days, hh, mm):
    """UTC instants of London clock hh:mm on each London calendar day (tz-aware conversion, never a fixed offset)."""
    return (pd.DatetimeIndex(days).tz_localize(TZ) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC').as_unit('ns')


def london_days():
    return pd.bdate_range(FIRST, LAST)


def is_month_end(days):
    """True on the last London weekday of its calendar month."""
    days = pd.DatetimeIndex(days); return np.asarray((days + pd.offsets.BDay(1)).month != days.month)


def events(d, days=None):
    """One row per London weekday with a usable pre-move. Entry / exits NaN when the exact bar is missing, or when the contract changes between entry and exit bar (event kept for the threshold history)."""
    days = london_days() if days is None else pd.DatetimeIndex(days)
    t0, t1, te = at(days, *T_PRE0), at(days, *T_PRE1), at(days, *T_ENTRY)
    pm = G.price_at(d, t1) - G.price_at(d, t0)
    def bar(col, tt): return d[col].reindex(tt).to_numpy()
    E = pd.DataFrame(dict(t=te, day=days, pm=pm, entry=bar('open', te), month_end=is_month_end(days)))
    ce = d['contract'].reindex(te).to_numpy(dtype=object)
    for k, (hh, mm) in EXIT_OFF.items():
        tx = at(days, hh, mm); E[k] = bar('close', tx); cx = d['contract'].reindex(tx).to_numpy(dtype=object)
        E.loc[pd.isna(ce) | pd.isna(cx) | (ce != cx), k] = np.nan
    E['et_clock'] = E.t.dt.tz_convert(NY).dt.strftime('%H:%M')
    return E[E.pm.notna() & (E.pm != 0)].reset_index(drop=True)


def spec():
    usd, tick, fee = EV.instrument('6E', 'PROP'); return float(usd), float(tick), float(fee), float(fee + 2.0 * F2.SLIP_TICKS * tick * usd)


def trades(E, cost, mult):
    """Adds side (against the pre-move), fire flag and per-trade dollars for the counted exit and the control exits."""
    E = E.copy(); fire, thr = causal_fire(np.abs(E.pm.to_numpy())); E['fire'] = fire; E['thr'] = thr; E['eligible'] = ~np.isnan(thr)
    E['side'] = -np.sign(E.pm)
    for k in EXIT_OFF: E['pts_' + k] = E.side * (E[k] - E.entry); E['usd_' + k] = E['pts_' + k] * mult - cost
    E['usd_with'] = -E.usd_exit - 2 * cost     # the same trade WITH the pre-move: gross flips, cost does not
    E['tradeable'] = E.entry.notna() & E.exit.notna()
    return E


def counts():
    os.makedirs(OUT, exist_ok=True); mult, tick, fee, cost = spec(); T = trades(events(load()), cost, mult); F = T[T.fire & T.tradeable]; n = len(F)
    sd = float(((F.exit - F.entry) * mult).std(ddof=1)) if n > 1 else float('nan')
    res = dict(usd_per_point=mult, tick=tick, round_trip_fee_usd=fee, cost_per_trade_usd=round(cost, 4), window=f'{FIRST.date()}..{LAST.date()}',
               events_with_premove=int(len(T)), eligible_events=int(T.eligible.sum()), fires_before_bar_check=int(T.fire.sum()), fires_tradeable=int(n),
               fires_per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()}, month_end_fires=int(F.month_end.sum()),
               median_abs_premove_usd_per_6e=round(float(np.median(np.abs(T.pm)) * mult), 2), sd_exit_minus_entry_usd=round(sd, 2),
               finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(n), 2) if n > 1 else None, fires_by_et_entry_clock={k: int(v) for k, v in F.groupby('et_clock').size().items()})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look; NOT executed by the builder)
def half_means(x, days):
    return [float(x[days < HALF].mean()) if (days < HALF).any() else None, float(x[days >= HALF].mean()) if (days >= HALF).any() else None]


def _m(s):
    s = pd.Series(s).dropna(); return dict(n=int(len(s)), mean_usd=float(s.mean()) if len(s) else None)


def measure(d, cost, mult):
    rng = np.random.default_rng(SEED)
    T = trades(events(d), cost, mult); F = T[T.fire & T.tradeable]; x = F.usd_exit.to_numpy(float); day = pd.DatetimeIndex(F.day)
    h = QV.hac_mean_test(x); small = T[T.eligible & ~T.fire & T.tradeable]
    draws = np.array([(rng.choice([-1.0, 1.0], len(F)) * (F.exit - F.entry).to_numpy() * mult - cost).mean() for _ in range(N_PLACEBO)])
    return dict(n=int(len(x)), mean_usd=h['mean'], t=h['t'], p_one=h['p_one'], lag=h['lag'], halves=half_means(x, day), n_halves=[int((day < HALF).sum()), int((day >= HALF).sum())],
                with_premove_mean_usd=float(F.usd_with.mean()), exit_15_mean_usd=float(F.usd_x15.dropna().mean()), exit_60_mean_usd=float(F.usd_x60.dropna().mean()),
                excluding_month_end=_m(F.usd_exit[~F.month_end]), month_end_only=_m(F.usd_exit[F.month_end]), small_premove=_m(small.usd_exit),
                placebo=dict(draws=N_PLACEBO, mean_of_draws=float(draws.mean()), share_draws_at_or_above_actual=float((draws >= x.mean()).mean())),
                by_year={int(y): _m(g.usd_exit) for y, g in F.groupby(F.day.dt.year)}, by_et_clock={k: _m(g.usd_exit) for k, g in F.groupby('et_clock')})


def judge(res):
    ok = res['mean_usd'] > 0 and all(h is not None and h > 0 for h in res['halves'])
    return 'PASS' if (res['p_one'] <= ALPHA and ok) else 'NOT SHOWN'   # one test: no LEAN rung


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    mult, tick, fee, cost = spec()
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{FIRST.date()}..{LAST.date()} 6E 1-minute bars (stitched front contract); nothing later', kind='EXPLORE', tests=1,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='fx fix daily 20261214',
                            label='Row 530: 6E against the 15-minute pre-move into the daily London 4pm fix, biggest quarter of pre-moves, 16:03 to 16:32 London hold; 1 counted test, one-sided HAC'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    res = dict(look=int(open(mk).read().strip()), cost=cost, **measure(load(), cost, mult))
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdict=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest
def synth(days, contract=None):
    """Minute bars from 30 min before to 100 min after the 16:03 London entry: open = 1000 + minute index, close = open + 0.5. `contract(ts)` names the contract (default one)."""
    te = at(days, *T_ENTRY); idx = pd.DatetimeIndex(sorted({a + pd.Timedelta(minutes=k) for a in te for k in range(-30, 101)}))
    o = 1000.0 + np.arange(len(idx)) * 1.0
    c = [contract(t) if contract else '6EH9' for t in idx]
    return pd.DataFrame(dict(open=o, high=o + 1, low=o - 1, close=o + 0.5, trade_date=idx.tz_convert(NY).normalize().tz_localize(None), contract=c), index=idx)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    et = lambda day: at([pd.Timestamp(day)], *T_ENTRY)[0].tz_convert(NY).strftime('%H:%M')
    chk('16:03 London = 11:03 ET in January and 11:03 ET in July', et('2020-01-15') == '11:03' and et('2020-07-15') == '11:03')
    chk('late-March weeks (US summer time, UK not): 16:03 London = 12:03 ET (2019-03-20); after both change: 11:03 (2019-04-10)', et('2019-03-20') == '12:03' and et('2019-04-10') == '11:03')
    chk('16:03 London = 16:03 UTC in winter, 15:03 UTC in summer', at([pd.Timestamp('2020-01-15')], 16, 3)[0].hour == 16 and at([pd.Timestamp('2020-07-15')], 16, 3)[0].hour == 15)
    w = pd.Timestamp('2020-01-15'); d = synth([w]); E = events(d, [w]); r = E.iloc[0]; te = at([w], *T_ENTRY)[0]; i0 = d.index.get_loc(te)
    chk('pre-move = close of bar starting 15:56 minus close of bar starting 15:41 (15.0 here)', abs(r.pm - (d.close.iloc[i0 - 7] - d.close.iloc[i0 - 22])) < 1e-9 and abs(r.pm - 15.0) < 1e-9)
    chk('entry = open of the bar starting 16:03', abs(r.entry - d.open.iloc[i0]) < 1e-9)
    chk('exit = close of the bar starting 16:32; controls = closes of bars starting 16:17 and 17:02', abs(r.exit - d.close.iloc[i0 + 29]) < 1e-9 and abs(r.x15 - d.close.iloc[i0 + 14]) < 1e-9 and abs(r.x60 - d.close.iloc[i0 + 59]) < 1e-9)
    T = trades(E, 17.3, 125000.0).iloc[0]
    chk('side AGAINST the pre-move (rising -> short), dollars = side x points x $/pt - cost', T.side == -1 and abs(T.usd_exit - (-1 * (r.exit - r.entry) * 125000.0 - 17.3)) < 1e-6)
    chk('the same trade WITH the pre-move flips gross, keeps one cost', abs(T.usd_with - ((r.exit - r.entry) * 125000.0 - 17.3)) < 1e-6)
    dn = d.copy(); dn[['open', 'high', 'low', 'close']] = 3000.0 - dn[['open', 'high', 'low', 'close']]; Tn = trades(events(dn, [w]), 17.3, 125000.0).iloc[0]
    chk('falling pre-move -> long', Tn.side == 1 and Tn.pm < 0)
    Em = events(d.drop(te + pd.Timedelta(minutes=29)), [w])
    chk('missing exit bar: event kept, exit NaN, not tradeable', len(Em) == 1 and np.isnan(Em.exit.iloc[0]) and not trades(Em, 17.3, 125000.0).tradeable.iloc[0])
    Ee = events(d.drop(te), [w]); chk('missing entry bar: event kept, entry NaN, not tradeable', len(Ee) == 1 and np.isnan(Ee.entry.iloc[0]) and not trades(Ee, 17.3, 125000.0).tradeable.iloc[0])
    dc = synth([w], lambda t: '6EH9' if t < te + pd.Timedelta(minutes=10) else '6EM9'); Ec = events(dc, [w])
    chk('contract change between entry and exit bar: trade dropped, event kept', len(Ec) == 1 and np.isnan(Ec.exit.iloc[0]) and not np.isnan(Ec.entry.iloc[0]) and not trades(Ec, 17.3, 125000.0).tradeable.iloc[0])
    chk('no bar within 5 minutes before 15:42 -> event dropped', len(events(d[(d.index < te - pd.Timedelta(minutes=26)) | (d.index >= te - pd.Timedelta(minutes=6))], [w])) == 0)
    a = np.arange(1, 401, dtype=float); f, thr = causal_fire(a)
    chk('causal cut: first 120 events never fire (no threshold)', not f[:120].any() and np.isnan(thr[:120]).all() and not np.isnan(thr[120]))
    chk('threshold for event i uses only events before i', abs(thr[120] - np.percentile(a[:120], 75)) < 1e-9 and f[120])
    chk('lookback is the previous 250 events', abs(thr[399] - np.percentile(a[149:399], 75)) < 1e-9)
    b = a.copy(); b[300] = 1e9; f2, thr2 = causal_fire(b); chk('a later outlier changes no earlier threshold', np.allclose(thr2[:300], thr[:300], equal_nan=True))
    f3, _ = causal_fire(np.ones(300)); chk('strictly above: a flat series never fires', not f3.any())
    chk('month-end flag: last London weekday (2020-01-31 Fri, 2020-02-28 Fri, 2020-05-29 Fri, 2020-08-31 Mon); not 2020-01-30 / 2020-05-28',
        is_month_end(['2020-01-31', '2020-02-28', '2020-05-29', '2020-08-31']).all() and not is_month_end(['2020-01-30', '2020-05-28']).any())
    mult, tick, fee, cost = spec(); u2, t2, f2_ = EV.instrument('6E', 'PROP')
    chk('cost = evaluate.instrument fee + 2 x SLIP_TICKS x tick x $/pt', (mult, tick, fee) == (u2, t2, f2_) and abs(cost - (f2_ + 2 * F2.SLIP_TICKS * t2 * u2)) < 1e-9)
    chk('window: first London day 2016-09-16, last 2025-05-16, weekdays only', london_days()[0] == FIRST and london_days()[-1] == LAST and (london_days().dayofweek < 5).all())
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'counts': counts, 'run': run}.get(st, lambda: sys.exit('usage: selftest|counts|run'))()
