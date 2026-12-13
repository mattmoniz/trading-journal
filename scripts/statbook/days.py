"""Stat book day table (register row 475, docs/STATBOOK_PREREG_20261212.md sections 1-2).
OUTCOME-BLIND building block: turns scratch/statbook/min_<ROOT>.parquet into per-day matrices and levels. Reads no label by itself;
the outcome rules live in stats.py, which logs the ledger look before scoring anything.

load(root) -> D with
  D.dates (front trade dates, full sessions only, sealed window dropped), D.full_all (every front date incl. sealed, for ADR history)
  D.H / D.L / D.C  RTH minute matrices [day, minute] (forward-filled; missing minute = previous close)
  D.OH / D.OL / D.OC overnight matrices 18:00 -> RTH start
  D.s: DataFrame of per-day scalars (today's levels and the SAME-contract prior day's levels, ADR20, VIX percentile)
"""
import os, sys, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
SB = os.path.join(REPO, 'scratch', 'statbook')
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))   # scripts/lib/vxHistRegime.mjs (read by panel.sealed_window); asserted below

SPEC = {   # ET minutes. rth = [start, end) ; ib_len minutes ; asia / london windows on the overnight clock
    'NQ':  dict(tick=0.25, rth=(570, 960), ib=60, lon=(120, 510)),
    'ES':  dict(tick=0.25, rth=(570, 960), ib=60, lon=(120, 510)),
    'RTY': dict(tick=0.10, rth=(570, 960), ib=60, lon=(120, 510)),
    'ZN':  dict(tick=1 / 64, rth=(500, 900), ib=60, lon=(120, 500)),
}
ERAS = [('E1', '2010-01-01', '2016-12-31'), ('E2', '2017-01-01', '2022-12-31'), ('E3', '2023-01-01', '2099-12-31')]


def era_of(dates):
    d = pd.to_datetime(pd.Series(dates))
    out = np.full(len(d), 'E3', dtype=object)
    out[(d <= '2016-12-31').to_numpy()] = 'E1'
    out[((d >= '2017-01-01') & (d <= '2022-12-31')).to_numpy()] = 'E2'
    return out


def on_clock(et_min, rth_start):
    """Overnight clock: 18:00 = 0 ... RTH start - 1 = 360 + rth_start - 1."""
    return np.where(et_min >= 1080, et_min - 1080, et_min + 360)


def profile(h, l, v, tick):
    """Vectorised port of scripts/msm/audit_value_area.py compute_profile on the root's tick grid (hr-021): each minute's volume spread
    evenly over its high-low ticks; POC = first max in ascending price; 70 % value area grown by the larger neighbour (ties go up).
    Returns (poc, vah, val) or None."""
    ok = (h >= l) & np.isfinite(h) & np.isfinite(l)
    h, l, v = h[ok], l[ok], v[ok].astype(float)
    if len(h) == 0: return None
    lo = np.rint(l / tick).astype(np.int64); hi = np.rint(h / tick).astype(np.int64)
    n = np.maximum(1, np.rint((h - l) / tick).astype(np.int64) + 1)
    base = lo.min(); size = int(hi.max() - base + 1)
    if size < 3: return None
    # difference array: add v/n on [lo, hi]
    diff = np.zeros(size + 1)
    np.add.at(diff, lo - base, v / n); np.add.at(diff, hi - base + 1, -v / n)
    vs = np.cumsum(diff)[:size]
    ks = np.arange(size) + base
    present = np.zeros(size + 1); np.add.at(present, lo - base, 1); np.add.at(present, hi - base + 1, -1)
    pres = np.cumsum(present)[:size] > 0
    ks, vs = ks[pres], vs[pres]                     # the JS/py version only holds touched levels
    if len(ks) < 3: return None
    tot = vs.sum(); poc = int(np.argmax(vs)); va = vs[poc]; up, dn = poc + 1, poc - 1
    while va < tot * 0.70 and (up < len(ks) or dn >= 0):
        ua = vs[up] if up < len(ks) else 0.0
        da = vs[dn] if dn >= 0 else 0.0
        if ua >= da and up < len(ks): va += ua; up += 1
        elif dn >= 0: va += da; dn -= 1
        else: va += ua; up += 1
    return ks[poc] * tick, ks[up - 1] * tick, ks[dn + 1] * tick


def tpo_features(h, l, tick, n_per=30):
    """30-min periods of one RTH: poor high / low (extreme printed by 2+ periods within 1 tick) and the tallest interior single-print
    zone (price ticks covered by exactly one period, not touching the day's extremes). Returns dict."""
    T = len(h); per = [(i, min(T, i + n_per)) for i in range(0, T, n_per)]
    ph = np.array([np.nanmax(h[a:b]) for a, b in per]); pl = np.array([np.nanmin(l[a:b]) for a, b in per])
    H, L = np.nanmax(ph), np.nanmin(pl)
    poor_h = int((ph >= H - tick * 1.0001).sum() >= 2); poor_l = int((pl <= L + tick * 1.0001).sum() >= 2)
    lo = np.rint(pl / tick).astype(np.int64); hi = np.rint(ph / tick).astype(np.int64); base = lo.min(); size = hi.max() - base + 1
    cnt = np.zeros(size + 1, dtype=np.int64); np.add.at(cnt, lo - base, 1); np.add.at(cnt, hi - base + 1, -1); cnt = np.cumsum(cnt)[:size]
    single = cnt == 1
    best = (0, None, None)
    i = 0
    while i < size:
        if single[i]:
            j = i
            while j + 1 < size and single[j + 1]: j += 1
            if i > 0 and j < size - 1 and (j - i + 1) > best[0]:
                best = (j - i + 1, (base + i) * tick, (base + j) * tick)
            i = j + 1
        else:
            i += 1
    return dict(poor_h=poor_h, poor_l=poor_l, sp_ticks=best[0], sp_lo=best[1], sp_hi=best[2])


def ffill_rows(M):
    """Forward fill NaN along each row (numpy); leading NaN stay."""
    idx = np.where(np.isnan(M), 0, np.arange(M.shape[1])[None, :])
    np.maximum.accumulate(idx, axis=1, out=idx)
    return M[np.arange(M.shape[0])[:, None], idx]


def trailing_pct(x, win=252, minp=60):
    """Causal percentile of each value within the PRIOR `win` values (hr-003): share of prior values strictly below."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    for i in range(len(x)):
        a = x[max(0, i - win):i]; a = a[np.isfinite(a)]
        if len(a) >= minp and np.isfinite(x[i]): out[i] = (a < x[i]).mean()
    return out


def vix_prior(dates, sym='VIX'):
    v = pd.read_csv(os.path.join(REPO, 'scratch', 'iv', f'iv_daily_{sym}.csv'), parse_dates=['trade_date'])[['trade_date', 'close']].dropna()
    v = v.sort_values('trade_date').reset_index(drop=True)
    v['pct'] = trailing_pct(v.close.to_numpy())
    v['chg'] = v.close.pct_change()
    v['chg_pct'] = trailing_pct(v.chg.to_numpy())
    q = pd.DataFrame({'trade_date': pd.to_datetime(dates)}).sort_values('trade_date')
    r = pd.merge_asof(q, v.rename(columns={'trade_date': 'vd'}), left_on='trade_date', right_on='vd', allow_exact_matches=False)
    return r.set_index('trade_date')


class Days:
    pass


def load(root):
    """The nightly book: the front-month cache (build_minutes.py) + the panel's causal roll calendar."""
    m = pd.read_parquet(os.path.join(SB, f'min_{root}.parquet'))
    cal = pd.read_parquet(os.path.join(REPO, 'scratch', 'quant', 'roll', f'roll_{root}.parquet'))[['trade_date', 'contract']]
    return build(root, m, cal)


def build(root, m, cal):
    """m: minute rows (trade_date, et_min, contract, o, h, l, c, v); cal: (trade_date, contract) = the contract that is 'the market' that day.
    The live reader (today.py) passes the app's own NQ minute view with its own contract per day, so prior-day levels and today's bars come
    from ONE source."""
    sp = SPEC[root]; r0, r1 = sp['rth']; T = r1 - r0; NO = 360 + r0
    m = m.copy(); m['trade_date'] = pd.to_datetime(m.trade_date)
    keys = m[['contract', 'trade_date']].drop_duplicates().sort_values(['contract', 'trade_date']).reset_index(drop=True)
    keys['k'] = np.arange(len(keys))
    m = m.merge(keys, on=['contract', 'trade_date'])
    et = m.et_min.to_numpy()
    rth = (et >= r0) & (et < r1)
    on = (et >= 1080) | (et < r0)
    nk = len(keys)
    # ---- RTH matrices for every (contract, date)
    H = np.full((nk, T), np.nan); L = H.copy(); C = H.copy(); V = np.zeros((nk, T))
    mr = m[rth]; ki = mr.k.to_numpy(); ti = mr.et_min.to_numpy() - r0
    H[ki, ti] = mr.h.to_numpy(); L[ki, ti] = mr.l.to_numpy(); C[ki, ti] = mr.c.to_numpy(); V[ki, ti] = mr.v.to_numpy()
    nbar = np.isfinite(C).sum(axis=1)
    O0 = np.full(nk, np.nan); first = mr.sort_values(['k', 'et_min']).groupby('k').first()
    O0[first.index.to_numpy()] = first.o.to_numpy()
    Cf = ffill_rows(C)
    miss = np.isnan(H)
    H = np.where(miss, Cf, H); L = np.where(miss, Cf, L); C = Cf
    # ---- overnight matrices
    OH = np.full((nk, NO), np.nan); OL = OH.copy(); OC = OH.copy()
    mo = m[on]; ko = mo.k.to_numpy(); to = on_clock(mo.et_min.to_numpy(), r0)
    OH[ko, to] = mo.h.to_numpy(); OL[ko, to] = mo.l.to_numpy(); OC[ko, to] = mo.c.to_numpy()
    OCf = ffill_rows(OC); omiss = np.isnan(OH)
    OH = np.where(omiss, OCf, OH); OL = np.where(omiss, OCf, OL); OC = OCf
    # ---- per (contract, date) scalars
    s = keys.copy()
    with np.errstate(all='ignore'):
        s['nbar'] = nbar; s['o'] = O0; s['h'] = np.nanmax(H, axis=1); s['l'] = np.nanmin(L, axis=1); s['c'] = C[:, -1]
        s['ib_h'] = np.nanmax(H[:, :sp['ib']], axis=1); s['ib_l'] = np.nanmin(L[:, :sp['ib']], axis=1)
        s['on_h'] = np.nanmax(OH, axis=1); s['on_l'] = np.nanmin(OL, axis=1)
        asia_end = 120 + 360 - 0   # 02:00 ET on the overnight clock = 480
        s['as_h'] = np.nanmax(OH[:, :480], axis=1); s['as_l'] = np.nanmin(OL[:, :480], axis=1)
        s['lo_h'] = np.nanmax(OH[:, 480:sp['lon'][1] + 360], axis=1); s['lo_l'] = np.nanmin(OL[:, 480:sp['lon'][1] + 360], axis=1)
        s['a1_h'] = np.nanmax(OH[:, :60], axis=1); s['a1_l'] = np.nanmin(OL[:, :60], axis=1)
        s['on_n'] = np.isfinite(OC).sum(axis=1)
    full = m.groupby('k').agg(fh=('h', 'max'), fl=('l', 'min'))
    s['frange'] = (full.fh - full.fl).reindex(s.k).to_numpy()
    prof = [profile(H[i], L[i], V[i], sp['tick']) if nbar[i] >= 0.9 * T else None for i in range(nk)]
    s['poc'] = [p[0] if p else np.nan for p in prof]; s['vah'] = [p[1] if p else np.nan for p in prof]; s['val'] = [p[2] if p else np.nan for p in prof]
    tp = [tpo_features(H[i], L[i], sp['tick']) if nbar[i] >= 0.9 * T else {} for i in range(nk)]
    for f in ('poor_h', 'poor_l', 'sp_ticks', 'sp_lo', 'sp_hi'):
        s[f] = [t.get(f, np.nan) if t.get(f) is not None else np.nan for t in tp]
    # ---- same-contract prior day and next days
    g = s.groupby('contract')
    for f in ('h', 'l', 'c', 'ib_h', 'ib_l', 'poc', 'vah', 'val', 'poor_h', 'poor_l', 'sp_ticks', 'sp_lo', 'sp_hi', 'nbar'):
        s['pd_' + f] = g[f].shift(1)
    s['pd_inside'] = ((s.pd_h <= g['h'].shift(2)) & (s.pd_l >= g['l'].shift(2))).astype(float)
    s['pd_date'] = g['trade_date'].shift(1)
    for n in (1, 2):   # next sessions' full-session extremes, same contract (outcome columns, used only by S17)
        fh = full.fh.reindex(s.k).to_numpy(); fl = full.fl.reindex(s.k).to_numpy()
        s['_fh'] = fh; s['_fl'] = fl
        s[f'n{n}_h'] = g['_fh'].transform(lambda x: x[::-1].rolling(n, min_periods=n).max()[::-1].shift(-1))
        s[f'n{n}_l'] = g['_fl'].transform(lambda x: x[::-1].rolling(n, min_periods=n).min()[::-1].shift(-1))
    # ---- front series
    cal = cal.copy(); cal['trade_date'] = pd.to_datetime(cal.trade_date)
    f = cal.merge(s, on=['trade_date', 'contract'], how='inner').sort_values('trade_date').reset_index(drop=True)
    f['adr20'] = f.frange.rolling(20, min_periods=20).mean().shift(1)
    f['rr'] = f.h - f.l
    f['rr_m20'] = f.rr.rolling(20, min_periods=20).mean().shift(1); f['rr_s20'] = f.rr.rolling(20, min_periods=20).std().shift(1)
    f['ibw'] = f.ib_h - f.ib_l
    f['ibw_m20'] = f.ibw.rolling(20, min_periods=20).mean().shift(1); f['ibw_s20'] = f.ibw.rolling(20, min_periods=20).std().shift(1)
    f['ibw_pct'] = trailing_pct((f.ibw / f.adr20).to_numpy())
    f['onr_pct'] = trailing_pct(((f.on_h - f.on_l) / f.adr20).to_numpy())
    f['full'] = (f.nbar >= 0.9 * T) & (f.on_n >= 0.8 * NO) & (f.pd_nbar >= 0.9 * T) & f.adr20.notna() & f.pd_h.notna()
    f['sealed'] = (f.trade_date >= SEALED[0]) & (f.trade_date <= SEALED[1])
    vx = vix_prior(f.trade_date)
    f['vix_pct'] = vx.pct.reindex(f.trade_date).to_numpy(); f['vix'] = vx.close.reindex(f.trade_date).to_numpy()
    f['vix_chg_pct'] = vx.chg_pct.reindex(f.trade_date).to_numpy()
    f['vix_t'] = np.select([f.vix_pct < 1 / 3, f.vix_pct < 2 / 3, f.vix_pct >= 2 / 3], ['lowVIX', 'midVIX', 'highVIX'], 'na')
    f['era'] = era_of(f.trade_date)
    use = f[f.full & ~f.sealed].reset_index(drop=True)
    D = Days(); D.root = root; D.spec = sp; D.T = T; D.NO = NO; D.f_all = f; D.s = use
    k = use.k.to_numpy()
    D.H, D.L, D.C = H[k], L[k], C[k]; D.OH, D.OL, D.OC = OH[k], OL[k], OC[k]
    D.dates = use.trade_date.to_numpy()
    D.Hk, D.Lk, D.Ck, D.OHk, D.OLk, D.OCk = H, L, C, OH, OL, OC   # every (contract, date) row incl. today's partial session (index = f_all.k)
    D.nbar_k = nbar
    return D


if __name__ == '__main__':
    import time
    from panel import sealed_window
    assert sealed_window() == SEALED, 'sealed window drifted from scripts/lib/vxHistRegime.mjs'
    for r in sys.argv[1:] or ['NQ']:
        t = time.time(); D = load(r)
        s = D.s
        print(r, 'days', len(s), s.trade_date.min().date(), '->', s.trade_date.max().date(), 'eras', dict(pd.Series(s.era).value_counts()),
              'sec', round(time.time() - t, 1), flush=True)
        print('  sample', s[['trade_date', 'contract', 'o', 'h', 'l', 'ib_h', 'ib_l', 'on_h', 'on_l', 'pd_h', 'pd_poc', 'pd_vah', 'pd_val', 'adr20', 'vix_t']].tail(2).to_string())
