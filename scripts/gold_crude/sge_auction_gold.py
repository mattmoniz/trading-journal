"""Shanghai Gold Benchmark auctions (SHAU) on COMEX gold (register row 527, prereg docs/SGE_AUCTION_GOLD_PREREG_20261214.md).
Auctions start 10:15 (AM) and 14:15 (PM) Beijing time (UTC+8, no DST), every Beijing weekday. Rule, nothing tuned: pre-move = price(t) - price(t-15min); trade AGAINST it from the bar
starting at t (entry = its open) to the close of the bar starting at t+29min, 1 MGC, no stop; only |pre-move| above the 75th percentile of the previous 250 events of that auction (needs >= 120).
Prices = close of the bar that starts 1 minute before the instant, at most 5 minutes old (gold_clock_times.price_at, hr-022; cv-118). Window 2016-04-19 (benchmark launch)..2025-05-16, one EXPLORE look.
Stages: selftest (synthetic only) | counts (unsigned: events, fires, sizes, cost) | run (the one look; owner only, refuses a second run).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/sge_auction_gold.py <selftest|counts|run>"""
import hashlib, json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('gold_crude', 'quant'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import gold_clock_times as G  # noqa: E402   price_at (row 497's price rule)
import stage_ab  # noqa: E402   spec('GC'): the repo's micro-gold spec (10 dollars a point, cost per round trip)
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'sge_auction_gold_20261214'
PREREG, SCRIPT = 'docs/SGE_AUCTION_GOLD_PREREG_20261214.md', 'scripts/gold_crude/sge_auction_gold.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'sge_auction')
TZ = 'Asia/Shanghai'
AUCTIONS = {'AM': (10, 15), 'PM': (14, 15)}
FIRST, LAST, HALF = pd.Timestamp('2016-04-19'), pd.Timestamp('2025-05-16'), pd.Timestamp('2021-01-01')
LOAD_FROM = pd.Timestamp('2015-12-01')   # trade-date warm-up so the first events have prices 15 min back
PRE_MIN, HOLD_MIN, PCT, LOOKBACK, MIN_PRIOR, ALPHA = 15, 29, 75, 250, 120, 0.10   # exit bar starts HOLD_MIN after the start (close = start + 30 min)
EXTRA_EXITS = {'x15': 14, 'x60': 59}        # control exits: bar start offsets (close at +15 / +60 min)
N_PLACEBO, SEED = 2000, 7


def load():
    cols = ['open', 'high', 'low', 'close', 'trade_date', 'contract']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_GC.parquet', columns=cols, filters=[('trade_date', '>=', LOAD_FROM), ('trade_date', '<=', LAST)])
    d.index = d.index.as_unit('ns'); assert d.index.is_monotonic_increasing and d.trade_date.max() <= LAST
    return d


def starts(days, hh, mm):
    """UTC instants of the auction start on each Beijing calendar day (zone handled by tz-aware conversion, never a fixed offset)."""
    return (pd.DatetimeIndex(days).tz_localize(TZ) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC').as_unit('ns')


def beijing_days():
    return pd.bdate_range(FIRST, LAST)


def events(d, hh, mm, days=None):
    """One row per Beijing weekday with a usable pre-move (prices at t and t-15 min exist, <= 5 minutes old). Entry / exits NaN when the exact bar is missing (event kept for the threshold history; it simply cannot be traded)."""
    days = beijing_days() if days is None else days; t = starts(days, hh, mm)
    pm = G.price_at(d, t) - G.price_at(d, t - pd.Timedelta(minutes=PRE_MIN))
    def bar(col, off):
        return d[col].reindex(t + pd.Timedelta(minutes=off)).to_numpy()
    E = pd.DataFrame(dict(t=t, day=pd.DatetimeIndex(days), pm=pm, entry=bar('open', 0), exit=bar('close', HOLD_MIN), **{k: bar('close', v) for k, v in EXTRA_EXITS.items()}))
    E = E[E.pm.notna() & (E.pm != 0)].reset_index(drop=True)
    return E


def causal_fire(absmove, lookback=LOOKBACK, min_prior=MIN_PRIOR, pct=PCT):
    """Boolean per event: |pre-move| strictly above the pct-th percentile of the previous `lookback` events (current one excluded), needing >= min_prior prior events."""
    a = np.asarray(absmove, float); out = np.zeros(len(a), bool); thr = np.full(len(a), np.nan)
    for i in range(min_prior, len(a)):
        prior = a[max(0, i - lookback):i]; thr[i] = np.percentile(prior, pct); out[i] = a[i] > thr[i]
    return out, thr


def trades(E, cost, mult):
    """Adds side (against the pre-move), fire flag and per-trade dollars for the counted exit and the control exits."""
    E = E.copy(); fire, thr = causal_fire(np.abs(E.pm.to_numpy())); E['fire'] = fire; E['thr'] = thr; E['eligible'] = ~np.isnan(thr)
    E['side'] = -np.sign(E.pm)
    for k in ('exit', *EXTRA_EXITS): E['pts_' + k] = E.side * (E[k] - E.entry)
    for k in ('exit', *EXTRA_EXITS): E['usd_' + k] = E['pts_' + k] * mult - cost
    E['usd_with'] = -E.usd_exit - 2 * cost     # the same trade WITH the pre-move: gross flips, cost does not
    E['tradeable'] = E.entry.notna() & E.exit.notna()
    return E


def spec_micro():
    sp = stage_ab.spec('GC'); assert sp['usd'] == 10, 'not the micro gold spec (10 dollars a point)'; return float(sp['cost']), float(sp['usd'])


def counts():
    os.makedirs(OUT, exist_ok=True); cost, mult = spec_micro(); d = load(); res = dict(cost_round_trip_usd=cost, usd_per_point=mult, window=f'{FIRST.date()}..{LAST.date()}')
    for nm, (hh, mm) in AUCTIONS.items():
        T = trades(events(d, hh, mm), cost, mult); F = T[T.fire & T.tradeable]; n = len(F)
        sd = float(((F.exit - F.entry) * mult).std(ddof=1)) if n > 1 else float('nan')
        res[nm] = dict(events_with_premove=int(len(T)), eligible_events=int(T.eligible.sum()), fires_before_bar_check=int(T.fire.sum()), fires_tradeable=int(n),
                       fires_per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()},
                       median_abs_premove_usd_per_mgc=round(float(np.median(np.abs(T.pm)) * mult), 2), sd_exit_minus_entry_usd=round(sd, 2),
                       finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(n), 2) if n > 1 else None)
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look; NOT executed by the builder)
def half_means(x, days):
    return [float(x[days < HALF].mean()) if (days < HALF).any() else None, float(x[days >= HALF].mean()) if (days >= HALF).any() else None]


def measure(d, cost, mult):
    rng = np.random.default_rng(SEED); res = {}; ps = []
    for nm, (hh, mm) in AUCTIONS.items():
        T = trades(events(d, hh, mm), cost, mult); F = T[T.fire & T.tradeable]; x = F.usd_exit.to_numpy(float); day = pd.DatetimeIndex(F.day)
        h = QV.hac_mean_test(x); ps.append(h['p_one'])
        small = T[T.eligible & ~T.fire & T.tradeable]
        draws = np.array([(rng.choice([-1.0, 1.0], len(F)) * (F.exit - F.entry).to_numpy() * mult - cost).mean() for _ in range(N_PLACEBO)])
        res[nm] = dict(n=int(len(x)), mean_usd=h['mean'], t=h['t'], p_one=h['p_one'], lag=h['lag'], halves=half_means(x, day), n_halves=[int((day < HALF).sum()), int((day >= HALF).sum())],
                       with_premove_mean_usd=float(F.usd_with.mean()),
                       exit_15_mean_usd=float(F.usd_x15.dropna().mean()), exit_60_mean_usd=float(F.usd_x60.dropna().mean()),
                       small_premove=dict(n=int(len(small)), mean_usd=float(small.usd_exit.mean()) if len(small) else None),
                       placebo=dict(draws=N_PLACEBO, mean_of_draws=float(draws.mean()), share_draws_at_or_above_actual=float((draws >= x.mean()).mean())),
                       by_year={int(y): dict(n=int(len(g)), mean_usd=float(g.usd_exit.mean())) for y, g in F.groupby(F.day.dt.year)})
    hp = QV.holm(ps); res['holm_p'] = {'AM': float(hp[0]), 'PM': float(hp[1])}
    return res


def judge(res):
    out = {}
    for nm in AUCTIONS:
        r = res[nm]; halves_ok = all(h is not None and h > 0 for h in r['halves']); same = r['mean_usd'] > 0 and halves_ok
        out[nm] = 'PASS' if (res['holm_p'][nm] <= ALPHA and same) else 'LEAN' if (r['p_one'] <= ALPHA and same) else 'NOT SHOWN'
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    cost, mult = spec_micro()
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{FIRST.date()}..{LAST.date()} GC 1-minute bars (stitched front contract); nothing later', kind='EXPLORE', tests=2,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='sge auction gold 20261214',
                            label='Row 527: COMEX gold against the 15-minute pre-move into the Shanghai Gold Benchmark auctions (10:15 / 14:15 Beijing), biggest quarter of pre-moves, 30-minute hold; 2 counted tests, Holm 0.10, one-sided'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    res = dict(look=int(open(mk).read().strip()), cost=cost, **measure(load(), cost, mult))
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdicts=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest
def synth(days, hh, mm, drift_pre=1.0):
    """Minute bars from 70 min before to 70 min after each auction start: open = 1000 + minute index, close = open + 0.5 (so every price is checkable by hand)."""
    t0 = starts(days, hh, mm); idx = pd.DatetimeIndex(sorted({(a + pd.Timedelta(minutes=k)) for a in t0 for k in range(-70, 71)}))
    o = 1000.0 + np.arange(len(idx)) * 1.0
    return pd.DataFrame(dict(open=o, high=o + 1, low=o - 1, close=o + 0.5, trade_date=idx.tz_convert('America/New_York').normalize().tz_localize(None), contract='GCX'), index=idx)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    w, s = pd.Timestamp('2020-01-15'), pd.Timestamp('2020-07-15')
    tw, ts = starts([w], 10, 15)[0], starts([s], 10, 15)[0]
    chk('AM 10:15 Beijing = 02:15 UTC all year', tw.hour == 2 and tw.minute == 15 and ts.hour == 2 and ts.minute == 15 and starts([w], 14, 15)[0].hour == 6)
    chk('winter AM start = 21:15 New York the evening before (UTC-5)', tw.tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M') == '2020-01-14 21:15')
    chk('summer AM start = 22:15 New York the evening before (UTC-4)', ts.tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M') == '2020-07-14 22:15')
    d = synth([w], 10, 15); E = events(d, 10, 15, [w]); r = E.iloc[0]; i0 = d.index.get_loc(tw)
    chk('price at t = close of bar starting t-1min; price at t-15 = close of bar starting t-16min', abs(r.pm - (d.close.iloc[i0 - 1] - d.close.iloc[i0 - 16])) < 1e-9 and abs(r.pm - 15.0) < 1e-9)
    chk('entry = open of the bar starting at t', abs(r.entry - d.open.iloc[i0]) < 1e-9)
    chk('exit = close of the bar starting 29 minutes after t', abs(r.exit - d.close.iloc[i0 + 29]) < 1e-9)
    chk('control exits: close of bars starting +14 and +59', abs(r.x15 - d.close.iloc[i0 + 14]) < 1e-9 and abs(r.x60 - d.close.iloc[i0 + 59]) < 1e-9)
    T = trades(E, 3.6, 10.0).iloc[0]
    chk('side is AGAINST the pre-move (rising pre-move -> short)', T.side == -1 and abs(T.usd_exit - (-1 * (r.exit - r.entry) * 10 - 3.6)) < 1e-9)
    chk('the same trade WITH the pre-move flips gross and keeps one cost', abs(T.usd_with - ((r.exit - r.entry) * 10 - 3.6)) < 1e-9)
    dn = d.copy(); dn[['open', 'high', 'low', 'close']] = 3000.0 - dn[['open', 'high', 'low', 'close']]; Tn = trades(events(dn, 10, 15, [w]), 3.6, 10.0).iloc[0]
    chk('falling pre-move -> long', Tn.side == 1 and Tn.pm < 0)
    dm = d.drop(tw + pd.Timedelta(minutes=29)); Em = events(dm, 10, 15, [w])
    chk('missing exit bar: event kept for history but exit NaN and not tradeable', len(Em) == 1 and np.isnan(Em.exit.iloc[0]) and not trades(Em, 3.6, 10.0).tradeable.iloc[0])
    dm2 = d.drop(tw - pd.Timedelta(minutes=1)); chk('price from the bar before the missing one still counts if <= 5 min old (pre-move = stale-by-1)', len(events(dm2, 10, 15, [w])) == 1)
    dm3 = d[(d.index < tw - pd.Timedelta(minutes=30)) | (d.index >= tw)]; chk('no bar within 5 minutes before t-15 -> event dropped', len(events(dm3, 10, 15, [w])) == 0)
    a = np.arange(1, 401, dtype=float); f, thr = causal_fire(a)
    chk('causal cut: first 120 events never fire (no threshold)', not f[:120].any() and np.isnan(thr[:120]).all() and not np.isnan(thr[120]))
    chk('threshold for event i uses only events before i (excludes the current one)', abs(thr[120] - np.percentile(a[:120], 75)) < 1e-9 and f[120])
    chk('lookback is the previous 250 events', abs(thr[399] - np.percentile(a[149:399], 75)) < 1e-9)
    b = a.copy(); b[300] = 1e9; f2, thr2 = causal_fire(b)
    chk('a later outlier changes no earlier threshold', np.allclose(thr2[:300], thr[:300], equal_nan=True))
    c = np.ones(300); f3, _ = causal_fire(c); chk('strictly above: a flat series never fires', not f3.any())
    chk('cost and multiplier come from the repo spec (3.60, 10 per point)', spec_micro() == (3.6, 10.0))
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'counts': counts, 'run': run}.get(st, lambda: sys.exit('usage: selftest|counts|run'))()
