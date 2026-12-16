#!/usr/bin/env python3
"""Row 581 (docs/POC_JOIN_DAY_CONTEXT_PREREG_20261215.md): when does the POC rotation join work? Six causal day-context readings at the fire,
top vs bottom causal tercile of the live-exit outcome, day-blocked bootstrap, Holm 0.10 over 6. Stages: selftest | run.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_day_context.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import good_list as G  # noqa: E402
import good_list_r2b as R2B  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402
import validate as QV  # noqa: E402
V, Q, R2 = R2B.V, R2B.Q, R2B.R2
LOOK = 1553; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_day_context')
VARS = ['V1_IMPLIED', 'V2_TERM', 'V3_USED', 'V4_SPEED', 'V5_RELVOL', 'V6_TREND']
REF_WIN, WARM, NBOOT, SEED, HALF = 3000, 1000, 2000, 581_001, pd.Timestamp('2021-01-01')


def causal_pct(x, win=REF_WIN):
    """Each value's rank among the previous `win` values (strictly earlier rows; NaN-aware). NaN for the first row or a NaN value."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    for i in range(1, len(x)):
        if not np.isfinite(x[i]): continue
        ref = x[max(0, i - win):i]; ref = ref[np.isfinite(ref)]
        if len(ref): out[i] = float((ref < x[i]).mean() + 0.5 * (ref == x[i]).mean())
    return out


def day_boot_diff(y, top, bot, day, nboot=NBOOT, seed=SEED):
    """D = mean y(top) - mean y(bot); whole trade dates resampled. Returns (D, two-sided p, 90% CI)."""
    days, inv = np.unique(day, return_inverse=True); nd = len(days)
    st = np.bincount(inv, weights=np.where(top, y, 0.0), minlength=nd); nt = np.bincount(inv, weights=top.astype(float), minlength=nd)
    sb = np.bincount(inv, weights=np.where(bot, y, 0.0), minlength=nd); nb = np.bincount(inv, weights=bot.astype(float), minlength=nd)
    D = st.sum() / nt.sum() - sb.sum() / nb.sum(); rng = np.random.default_rng(seed); bs = np.empty(nboot)
    for k in range(nboot):
        ix = rng.integers(0, nd, nd); bs[k] = st[ix].sum() / nt[ix].sum() - sb[ix].sum() / nb[ix].sum()
    p = min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())); p = max(p, 1.0 / nboot)
    return float(D), float(p), [float(np.quantile(bs, 0.05)), float(np.quantile(bs, 0.95))]


def features(B, Z):
    """The six readings per fire, using only bars up to and including the fire bar and closes strictly before the trade date."""
    sm, Ss = G.sessions(B); ns = B.ns.to_numpy(); o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume'))
    j0 = np.searchsorted(ns, Z.ns.to_numpy()); assert (ns[j0] == Z.ns.to_numpy()).all(), 'fire bar not found'
    starts = np.array([s['a'] for s in Ss]); si = np.searchsorted(starts, j0, 'right') - 1
    smin = ((sm - G.GLX0) % 1440).astype(int)   # minutes since 18:00
    cum = np.full((len(Ss), 1440), np.nan); usable = np.array([s['ok'] and not s['thin'] for s in Ss])
    for k, s in enumerate(Ss):
        a, b = s['a'], s['b']; row = np.zeros(1440); np.add.at(row, smin[a:b], v[a:b]); cum[k] = np.cumsum(row)
    A = Z.adr.to_numpy(float); f = {n: np.full(len(Z), np.nan) for n in VARS}
    for r, (j, k) in enumerate(zip(j0, si)):
        a = Ss[k]['a']; hi, lo = h[a:j + 1].max(), l[a:j + 1].min(); rng_so_far = hi - lo
        f['V3_USED'][r] = rng_so_far / A[r]
        w0 = max(a, j - 29); f['V4_SPEED'][r] = (h[w0:j + 1].max() - l[w0:j + 1].min()) / A[r]
        f['V6_TREND'][r] = abs(c[j] - o[a]) / rng_so_far if rng_so_far > 0 else np.nan
        prev = [q for q in range(k - 1, -1, -1) if usable[q]][:20]
        if len(prev) == 20:
            ref = cum[prev, smin[j]].mean(); f['V5_RELVOL'][r] = cum[k, smin[j]] / ref if ref > 0 else np.nan
    td = pd.DatetimeIndex(Z.trade_date)
    def prior(series):
        i = series.index.searchsorted(td, 'left') - 1; return np.where(i >= 0, series.to_numpy()[np.clip(i, 0, None)], np.nan)
    vxn = prior(ZN.iv_close('VXN')); f['V1_IMPLIED'] = vxn / 100.0 / np.sqrt(252.0) * Z.entry.to_numpy(float) / A
    f['V2_TERM'] = prior(ZN.iv_close('VIX9D')) / prior(ZN.iv_close('VIX'))
    return pd.DataFrame(f)


def run():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    B = V.frame('NQ', 'calib')
    E = pd.read_parquet(os.path.join(R2B.OUT, 'events_B2a.parquet')); E = E[E.cell == 'POC_JOIN'].reset_index(drop=True)
    n, usd = R2B.live_exit(B, E); ok = n == 12261 and abs(usd - 0.50) < 0.006   # row 318's own log (screenB2a.log): n 12261, $+0.50 per MNQ at ADR 637.9
    print(f'GATE live exit == row 318 screenB2a.log (n 12261, $+0.50 at ADR 637.9): n {n}, ${usd:+.2f}', 'PASS' if ok else 'FAIL'); assert ok
    Z = pd.read_parquet(os.path.join(R2B.OUT, 'rides_POC_JOIN.parquet')).sort_values('ns').reset_index(drop=True)
    Z['y'] = R2B.live_exit_each(B, Z); F = features(B, Z); Z = pd.concat([Z, F], axis=1)
    for vname in VARS: Z[vname + '_pct'] = causal_pct(Z[vname].to_numpy())
    Z = Z.iloc[WARM:].reset_index(drop=True); Z = Z[np.isfinite(Z.y)].reset_index(drop=True); Z.to_parquet(os.path.join(OUT, 'fires.parquet'))
    usd_of = lambda y: float(2 * (y * R2.ADRS[0] - Q.COST))  # noqa: E731
    pooled = float(Z.y.mean()); day = Z.trade_date.to_numpy(); h1 = (pd.DatetimeIndex(Z.trade_date) < HALF)
    print(f"fires {len(Z)} on {Z.trade_date.nunique()} days, pooled y {pooled:+.4f} ADR20 (${usd_of(pooled):+.2f} at ADR 637.9); halves {Z.y[h1].mean():+.4f} / {Z.y[~h1].mean():+.4f}")
    res = {}
    for vname in VARS:
        p_ = Z[vname + '_pct'].to_numpy(); ok = np.isfinite(p_); top, bot, mid = ok & (p_ > 2 / 3), ok & (p_ < 1 / 3), ok & (p_ >= 1 / 3) & (p_ <= 2 / 3)
        D, p, ci = day_boot_diff(Z.y.to_numpy(), top, bot, day); good = top if D > 0 else bot; y = Z.y.to_numpy()
        halves = [float(y[top & m].mean() - y[bot & m].mean()) for m in (h1, ~h1)]; gh = [float(y[good & m].mean()) for m in (h1, ~h1)]
        gd = pd.Series(y[good]).groupby(day[good]).sum(); top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
        split = {}
        for lab, m in (('cash', Z.mag.to_numpy() == 1), ('overnight', Z.mag.to_numpy() == 0)):
            split[lab] = dict(n_top=int((top & m).sum()), n_bot=int((bot & m).sum()), D=float(y[top & m].mean() - y[bot & m].mean()), good=float(y[good & m].mean()))
        res[vname] = dict(D=D, p=p, ci90=ci, n_top=int(top.sum()), n_bot=int(bot.sum()), y_top=float(y[top].mean()), y_mid=float(y[mid].mean()), y_bot=float(y[bot].mean()),
                          good='top' if D > 0 else 'bottom', good_usd=usd_of(float(y[good].mean())), halves_D=halves, good_halves=gh, top5_share=top5, ride_D=float(Z.ride[top].mean() - Z.ride[bot].mean()), split=split,
                          cut_top=float(np.nanquantile(Z[vname], 2 / 3)), cut_bot=float(np.nanquantile(Z[vname], 1 / 3)))
    adj = QV.holm([res[v]['p'] for v in VARS])
    for vname, q in zip(VARS, adj):
        r = res[vname]; r['holm'] = float(q); gy = r['y_top'] if r['good'] == 'top' else r['y_bot']
        r['passes'] = bool(q < 0.10 and r['halves_D'][0] * r['halves_D'][1] > 0 and min(r['good_halves']) > 0 and gy >= 3 * pooled)
        print(f"{vname:11s} D {r['D']:+.4f} (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p']:.4f} holm {q:.4f} | top/mid/bot {r['y_top']:+.4f}/{r['y_mid']:+.4f}/{r['y_bot']:+.4f} good={r['good']} ${r['good_usd']:+.2f}"
              f" | halves D {r['halves_D'][0]:+.4f}/{r['halves_D'][1]:+.4f} good {r['good_halves'][0]:+.4f}/{r['good_halves'][1]:+.4f} | top5 {r['top5_share']:.0%} | ride D {r['ride_D']:+.3f} | {'PASSES' if r['passes'] else 'no'}")
        print(f"            cash: D {r['split']['cash']['D']:+.4f} good {r['split']['cash']['good']:+.4f} | overnight: D {r['split']['overnight']['D']:+.4f} good {r['split']['overnight']['good']:+.4f} | terciles cut at {r['cut_bot']:.3f} / {r['cut_top']:.3f}")
    json.dump(dict(look=LOOK, fires=len(Z), pooled=pooled, pooled_usd=usd_of(pooled), vars=res, passed=[v for v in VARS if res[v]['passes']]), open(rp, 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, cnd): ok.append(bool(cnd)); print(('PASS ' if cnd else 'FAIL ') + nm)
    x = np.array([5.0, 1.0, 9.0, 3.0, np.nan, 7.0]); p = causal_pct(x, win=3)
    chk('causal pct: first row NaN, uses only earlier rows', np.isnan(p[0]) and p[1] == 0.0 and p[2] == 1.0 and np.isnan(p[4]))
    chk('causal pct: window of 3 earlier rows, NaN dropped (ref [9, 3]: 7 beats one of two)', abs(p[5] - 0.5) < 1e-12)
    rng = np.random.default_rng(1); nd = 400; day = np.repeat(np.arange(nd), 5); y = rng.normal(0, 1, nd * 5); top = rng.random(nd * 5) < 0.33; bot = ~top & (rng.random(nd * 5) < 0.5)
    D, pv, ci = day_boot_diff(y, top, bot, day, nboot=400); chk('no effect -> p not tiny', pv > 0.05)
    D2, pv2, _ = day_boot_diff(y + 0.5 * top, top, bot, day, nboot=400); chk('a +0.5 effect is found with the right sign', D2 > 0.3 and pv2 < 0.01)
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
