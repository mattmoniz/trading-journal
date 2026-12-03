"""Row 260: does our day-size information beat the VIX1D-implied next-day move? (prereg docs/FORECAST_VS_IMPLIED_PREREG_20261203.md,
FROZEN before any outcome). Paper check only. Logs its ledger look BEFORE reading outcomes (hr-023). The sealed year
2025-05-17..2026-06-14 is never fitted or scored, and no scored day's lagged inputs touch it.
Usage: python3 scripts/edge_plan/forecast_vs_implied.py [--selftest]
Output: scratch/edge_plan/forecast_vs_implied.json"""
import argparse, json, math, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'forecast_vs_implied.json')
ET = 'America/New_York'; SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
PRERREG = 'docs/FORECAST_VS_IMPLIED_PREREG_20261203.md'; FAMILY = 'forecast_vs_implied_20261203'
MIN_TRAIN, RANK_REF, RANK_MIN, NW_LAG, FULL_BUCKETS = 250, 120, 60, 5, 273
K = math.sqrt(2 / math.pi)


def env():
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def load_iv():
    import psycopg2
    e = env()
    c = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    q = pd.read_sql("select trade_date, symbol, close from iv_daily_history where symbol in ('VIX1D','VIX') and trade_date >= '2022-05-13'", c)
    c.close()
    w = q.pivot(index='trade_date', columns='symbol', values='close').dropna()
    w.index = pd.to_datetime(w.index); return w.sort_index().astype(float)


def bucket_prices():
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_ES.parquet'), columns=['close', 'contract'])
    d = d[d.index >= pd.Timestamp('2022-05-01', tz='UTC')]
    # Sealed-year guard (added 2026-12-03 after look 812, DeepSeek day review): the bars of 2025-05-17 00:00 .. 2026-06-15 00:00 ET are never
    # kept in memory. Look 812 loaded them and computed sealed-window realized variance before the `sealed` / `touch` flags excluded those rows
    # (nothing sealed was fitted, scored or written). Eligible rows cannot change: every window touching those bars was already excluded.
    sealed_lo = SEALED[0].tz_localize(ET).tz_convert('UTC'); sealed_hi = (SEALED[1] + pd.Timedelta(days=1)).tz_localize(ET).tz_convert('UTC')
    d = d[(d.index < sealed_lo) | (d.index >= sealed_hi)]
    end = d.index.floor('5min') + pd.Timedelta(minutes=5)
    g = d.groupby(end).last(); g.index = g.index.tz_convert(ET); return g        # bucket-END time (ET) -> last close, contract


def windows(iv, b):
    days = list(iv.index); rows = []
    t_end = b.index.as_unit('ns').asi8      # UTC ns (cv-135)
    for i in range(len(days) - 1):
        t, n = days[i], days[i + 1]
        s = pd.Timestamp(t.date()).tz_localize(ET) + pd.Timedelta(hours=16, minutes=15)
        e = pd.Timestamp(n.date()).tz_localize(ET) + pd.Timedelta(hours=16)
        lo, hi = np.searchsorted(t_end, s.as_unit('ns').value, 'left'), np.searchsorted(t_end, e.as_unit('ns').value, 'right')
        w = b.iloc[lo:hi]
        ok = len(w) >= 0.8 * FULL_BUCKETS and w['contract'].nunique() == 1 and len(w) and w.index[0] == s and w.index[-1] == e
        rv = float(np.sum(np.diff(np.log(w['close'].to_numpy())) ** 2)) if ok else np.nan
        mv = float(abs(math.log(w['close'].iloc[-1] / w['close'].iloc[0]))) if ok else np.nan
        rows.append(dict(t=t, next=n, rv=rv, absr=mv, buckets=len(w), weekend=int((n - t).days > 1)))
    W = pd.DataFrame(rows).set_index('t')
    W['iv2'] = (iv['VIX1D'].reindex(W.index) / 100) ** 2 / 252
    W['x4'] = np.log(W['iv2']); W['x5'] = np.log(iv['VIX1D'] / iv['VIX']).reindex(W.index)
    lrv = W['rv'].shift(1)
    W['x1'] = np.log(lrv)
    W['x2'] = np.log(lrv.rolling(5, min_periods=4).mean()); W['x3'] = np.log(lrv.rolling(22, min_periods=18).mean())
    W['y'] = np.log(W['rv']) - W['x4']; W['s'] = W['absr'] / np.sqrt(W['iv2'])
    in_sealed = (W.index >= SEALED[0]) & (W.index <= SEALED[1])
    # a lagged input touches the sealed year if any of the 22 prior windows does
    touch = pd.Series(in_sealed.astype(float), index=W.index).shift(1).rolling(22, min_periods=1).max().fillna(0).astype(bool)
    W['sealed'] = in_sealed | ((W['next'] >= SEALED[0]) & (W['next'] <= SEALED[1] + pd.Timedelta(days=1)))
    W['eligible'] = W[['y', 'x1', 'x2', 'x3', 'x4', 'x5']].notna().all(axis=1) & ~W['sealed'] & ~touch.to_numpy()
    return W


def ols_fit(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None); return b


def walk(W, cols):
    E = W[W['eligible']]; months = sorted(set(E.index.to_period('M')))
    pred_m, pred_b = pd.Series(np.nan, index=E.index), pd.Series(np.nan, index=E.index); coefs = None
    for mo in months:
        tr = E[E.index < mo.start_time]; te = E[E.index.to_period('M') == mo]
        if len(tr) < MIN_TRAIN: continue
        Xm = np.column_stack([np.ones(len(tr))] + [tr[c] for c in cols] + [tr['weekend']]); bm = ols_fit(Xm, tr['y'].to_numpy())
        Xb = np.column_stack([np.ones(len(tr)), tr['weekend']]); bb = ols_fit(Xb, tr['y'].to_numpy())
        pred_m[te.index] = np.column_stack([np.ones(len(te))] + [te[c] for c in cols] + [te['weekend']]) @ bm
        pred_b[te.index] = np.column_stack([np.ones(len(te)), te['weekend']]) @ bb; coefs = bm
    ok = pred_m.notna()
    return E[ok], pred_m[ok], pred_b[ok], coefs


def nw_se(d, lag=NW_LAG):
    d = np.asarray(d, float) - np.mean(d); n = len(d); g0 = np.dot(d, d) / n; s = g0
    for k in range(1, lag + 1): s += 2 * (1 - k / (lag + 1)) * np.dot(d[k:], d[:-k]) / n
    return math.sqrt(max(s, 1e-300) / n)


def dm(y, pm, pb):
    em, eb = y - pm, y - pb; d = eb ** 2 - em ** 2; t = float(np.mean(d) / nw_se(d))
    return dict(oos_r2=round(float(1 - np.sum(em ** 2) / np.sum(eb ** 2)), 4), dm_t=round(t, 3),
                p_one=round(float(0.5 * math.erfc(t / math.sqrt(2))), 5), n=int(len(y)))


def mb_boot(x, block=10, n=5000, seed=260):
    x = np.asarray(x, float); k = len(x); rng = np.random.default_rng(seed); nb = int(np.ceil(k / block))
    st = rng.integers(0, k - block + 1, size=(n, nb)); return x[(st[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :k]].mean(axis=1)


def causal_rank(p):
    v = p.to_numpy(); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        ref = v[max(0, i - RANK_REF):i]
        if len(ref) >= RANK_MIN: out[i] = float(np.sum(ref < v[i]) / len(ref))
    return pd.Series(out, index=p.index)


def straddle(E, mask, side=1):
    prem = K; pnl = side * (E['s'][mask] - prem) / prem
    return dict(n=int(mask.sum()), mean_pct_premium=round(float(100 * pnl.mean()), 2) if mask.sum() else None)


def evaluate(W):
    out = {}
    E, pm, pb, coefs = walk(W, ['x1', 'x2', 'x3', 'x4', 'x5'])
    y = E['y'].to_numpy(); out['P1'] = dm(y, pm.to_numpy(), pb.to_numpy())
    d = (y - pb.to_numpy()) ** 2 - (y - pm.to_numpy()) ** 2; eb2 = (y - pb.to_numpy()) ** 2
    bd, be = mb_boot(d), mb_boot(eb2)
    out['P1']['oos_r2_ci90'] = [round(float(np.percentile(1 - (be - bd) / be, q)), 4) for q in (5, 95)]
    out['coefs_last_fit'] = dict(zip(['const', 'x1_rv_prev', 'x2_rv_5d', 'x3_rv_22d', 'x4_log_iv2', 'x5_vix1d_over_vix', 'weekend'],
                                     [round(float(c), 4) for c in coefs]))
    rk = causal_rank(pm); top, bot = rk >= 2 / 3, rk < 1 / 3
    s = E['s']; sp = float(s[top].mean() - s[bot].mean())
    bs = mb_boot(np.where(top, s, np.nan)[top.to_numpy()]) if top.sum() > 20 else None
    # spread CI: block bootstrap over the day sequence of (top indicator, bottom indicator, s)
    rng = np.random.default_rng(2601); k = len(s); block = 10; nb = int(np.ceil(k / block)); sv = s.to_numpy(); tv = top.to_numpy(); bv = bot.to_numpy()
    st = rng.integers(0, k - block + 1, size=(4000, nb)); idx = (st[:, :, None] + np.arange(block)[None, None, :]).reshape(4000, -1)[:, :k]
    spreads = np.array([sv[i][tv[i]].mean() - sv[i][bv[i]].mean() for i in idx])
    out['P2'] = dict(spread_s=round(sp, 4), ci90=[round(float(np.percentile(spreads, q)), 4) for q in (5, 95)],
                     p_one=round(float(np.mean(spreads - sp >= sp)), 4), n_top=int(top.sum()), n_bottom=int(bot.sum()),
                     mean_s_top=round(float(s[top].mean()), 4), mean_s_bottom=round(float(s[bot].mean()), 4), mean_s_all=round(float(s.mean()), 4),
                     rv_over_iv2_top=round(float(np.exp(E['y'][top]).mean()), 3), rv_over_iv2_bottom=round(float(np.exp(E['y'][bot]).mean()), 3),
                     rv_over_iv2_all=round(float(np.exp(E['y']).mean()), 3))
    out['straddle_proxy_pct_of_premium'] = dict(always_buy=straddle(E, pd.Series(True, index=E.index)), top_buy=straddle(E, top),
                                                bottom_sell=straddle(E, bot, -1), middle_buy=straddle(E, ~top & ~bot & rk.notna()))
    tb = pd.concat([((s[top] - K) / K), (-(s[bot] - K) / K)]).sort_index()
    out['straddle_proxy_pct_of_premium']['top_buy_plus_bottom_sell'] = dict(n=int(len(tb)), mean_pct_premium=round(float(100 * tb.mean()), 2),
                                                                             ci90_pct=[round(float(100 * np.percentile(mb_boot(tb.to_numpy()), q)), 2) for q in (5, 95)])
    out['by_year'] = {}
    for yr in sorted(set(E.index.year)):
        m = E.index.year == yr
        if m.sum() > 30:
            r = dm(y[m], pm.to_numpy()[m], pb.to_numpy()[m]); r['spread_s'] = round(float(s[m & top.to_numpy()].mean() - s[m & bot.to_numpy()].mean()), 4)
            out['by_year'][str(yr)] = r
    for name, cols in (('M_without_x5', ['x1', 'x2', 'x3', 'x4']), ('x5_only', ['x5']), ('har_only', ['x1', 'x2', 'x3'])):
        E2, pm2, pb2, _ = walk(W, cols); out[f'variant_{name}'] = dm(E2['y'].to_numpy(), pm2.to_numpy(), pb2.to_numpy())
    out['scored_window'] = [str(E.index.min().date()), str(E.index.max().date())]
    out['mean_y_vrp'] = round(float(E['y'].mean()), 4)
    return out


def main():
    lk = dict(family=FAMILY, dataWindow='2022-05-13..2026-12-01 minus sealed 2025-05-17..2026-06-14 (ES 5-min RV vs VIX1D)', kind='EXPLORE', tests=1,
              label='Row 260: walk-forward HAR + VIX1D/VIX model vs constant-premium baseline for log(RV/IV2) next day; OOS R2 DM test + tercile straddle spread',
              script='scripts/edge_plan/forecast_vs_implied.py', prereg=PRERREG)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    iv = load_iv(); W = windows(iv, bucket_prices())
    res = dict(look_id=look, days_total=int(len(W)), days_eligible=int(W['eligible'].sum()), days_sealed_or_touching=int((~W['eligible'] & W['y'].notna()).sum()))
    res.update(evaluate(W))
    res['PASS'] = bool(res['P1']['p_one'] < 0.05 and res['P1']['oos_r2'] > 0 and res['P2']['spread_s'] > 0)
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str)[:4000])


def selftest():
    rng = np.random.default_rng(5); n = 900
    idx = pd.bdate_range('2022-06-01', periods=n)
    lat = np.cumsum(rng.normal(0, 0.05, n)); x = lat + rng.normal(0, 0.2, n)
    for plant, expect in ((0.0, False), (0.6, True)):
        W = pd.DataFrame(index=idx); W['x1'] = x; W['x2'] = x; W['x3'] = x; W['x4'] = -9 + 0.1 * rng.normal(size=n); W['x5'] = rng.normal(size=n)
        W['weekend'] = (idx.dayofweek == 4).astype(int); W['y'] = plant * (x - x.mean()) + rng.normal(0, 1, n); W['eligible'] = True
        E, pm, pb, _ = walk(W, ['x1', 'x2', 'x3', 'x4', 'x5']); r = dm(E['y'].to_numpy(), pm.to_numpy(), pb.to_numpy())
        assert (r['p_one'] < 0.05) == expect, (plant, r)
    rk = causal_rank(pd.Series(np.arange(200.0))); assert np.isnan(rk.iloc[59]) and rk.iloc[150] == 1.0
    print(json.dumps(dict(selftest='OK')))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    selftest() if a.selftest else main()
