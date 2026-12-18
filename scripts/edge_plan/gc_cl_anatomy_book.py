#!/usr/bin/env python
"""GC / CL (and NQ beside) descriptive anatomy book, research look 1795 (gc_cl_anatomy_book_20261217).
DESCRIPTION ONLY: no trade rules, no verdicts. Window trade_date 2016-09-09..2025-05-16 (asserted; nothing later is read).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gc_cl_anatomy_book.py [selftest|run]
Conventions: prices held as integer TICKS (float64 holding ints) so every comparison is exact (hr: snap before compare).
Minute bars are stamped at their START. P[j] = price at the START of pit minute j = close of bar j-1 (known by then).
A reading at boundary t may use only P[0..t] (bars that closed by t) and nothing at bar index >= t.
"""
import sys, json, os
import numpy as np, pandas as pd

ROOT = '/home/mmoniz/trading-journal'
OUT = f'{ROOT}/scratch/edge_plan/gc_cl_anatomy_book'
WIN_A, WIN_B = pd.Timestamp('2016-09-09'), pd.Timestamp('2025-05-16')
CUTOFF = pd.Timestamp('2025-05-17')
LOAD_A = pd.Timestamp('2016-03-01')   # warm-up for ADR20 / 60-session thresholds; only window days are reported
NK = 1380                              # session minutes 18:00 ET .. 16:59 ET
MK = {
 'GC': dict(file=f'{ROOT}/scratch/stat_model/stitched_1m_GC.parquet', tick=0.1, pit=('08:20', '13:30'), usd=10.0, cost=0.36),
 'CL': dict(file=f'{ROOT}/scratch/stat_model/stitched_1m_CL.parquet', tick=0.01, pit=('09:00', '14:30'), usd=100.0, cost=0.03),
 'NQ': dict(file=f'{ROOT}/scratch/quant/roll/stitched_1m_NQ.parquet', tick=0.25, pit=('09:30', '16:00'), usd=2.0, cost=1.0),
}

def kof(hhmm):
    h, m = map(int, hhmm.split(':'))
    return (h * 60 + m - 1080) % 1440

def clock(k):
    mm = (1080 + k) % 1440
    return f'{mm // 60:02d}:{mm % 60:02d}'

def to_ticks(x, tick):
    return np.round(np.asarray(x, dtype='float64') / tick)

def load(sym):
    c = MK[sym]
    d = pd.read_parquet(c['file'], columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'],
                        filters=[('trade_date', '>=', LOAD_A), ('trade_date', '<=', WIN_B)])
    assert d.trade_date.max() < CUTOFF and d.index.max() < pd.Timestamp('2025-05-17', tz='UTC'), 'window breach'
    return d

def build_grid(d, tick):
    """-> dict of (ndays, NK) grids keyed by session minute k (ET). Prices in ticks."""
    et = d.index.tz_convert('America/New_York')
    k = np.asarray((et.hour * 60 + et.minute - 1080) % 1440)
    keep = k < NK
    d = d[keep]; k = k[keep]
    td = d.trade_date.values
    days = np.unique(td)
    di = np.searchsorted(days, td)
    nd = len(days)
    g = {}
    for col, nm in (('open', 'O'), ('high', 'H'), ('low', 'L'), ('close', 'C')):
        a = np.full((nd, NK), np.nan); a[di, k] = to_ticks(d[col].values, tick); g[nm] = a
    a = np.zeros((nd, NK)); a[di, k] = d['volume'].values; g['V'] = a
    cod = pd.factorize(d['contract'])[0]
    a = np.full((nd, NK), -1, dtype='int64'); a[di, k] = cod; g['K'] = a
    g['days'] = pd.DatetimeIndex(days)
    return g

def pit_from_grid(g, pit):
    """Pit-slice arrays for every day (validity decided by caller). P has n+1 boundary prices."""
    s, e = kof(pit[0]), kof(pit[1])
    Cf = pd.DataFrame(g['C']).ffill(axis=1).values
    P = Cf[:, s - 1:e]                                   # P[:,j] = close of bar s+j-1 = price at start of pit minute j
    ex = ~np.isnan(g['H'][:, s:e])
    prev = P[:, :-1]
    H = np.where(ex, g['H'][:, s:e], prev); L = np.where(ex, g['L'][:, s:e], prev)
    return dict(s=s, e=e, n=e - s, P=P, H=H, L=L, V=g['V'][:, s:e], ex=ex, Cf=Cf)

def prepare(sym):
    c = MK[sym]; d = load(sym); g = build_grid(d, c['tick']); del d
    p = pit_from_grid(g, c['pit'])
    s, e = p['s'], p['e']
    kk = np.where(g['K'][:, s:e] >= 0, g['K'][:, s:e], 10**6).min(1)
    kx = g['K'][:, s:e].max(1)
    kall_min = np.where(g['K'] >= 0, g['K'], 10**6).min(1); kall_max = g['K'].max(1)
    ok = (p['ex'].mean(1) >= 0.85) & p['ex'][:, :10].any(1) & p['ex'][:, -10:].any(1) & (kk == kx) & np.isfinite(p['P']).all(1)
    ok &= np.asarray(g['days'].dayofweek) < 5
    multi_full = int(((kall_min != kall_max) & ok).sum())
    v = np.where(ok)[0]
    m = dict(sym=sym, tick=c['tick'], usd=c['usd'], cost=c['cost'], s=s, e=e, n=p['n'], dts=g['days'][v], con=kx[v],
             P=p['P'][v], H=p['H'][v], L=p['L'][v], V=p['V'][v], ex=p['ex'][v],
             Cf=p['Cf'][v], Hf=g['H'][v], Lf=g['L'][v], Vf=g['V'][v], n_all_days=len(g['days']), n_valid=len(v), multi_full=multi_full)
    Of = g['O'][v]; m['Of'] = Of
    first = np.argmax(~np.isnan(Of[:, :30]), axis=1)
    m['open'] = np.where(np.isnan(Of[:, :30]).all(1), np.nan, Of[np.arange(len(v)), first])   # session open price (ticks)
    m['close'] = m['Cf'][:, NK - 1]
    Pf = np.full((len(v), NK + 1), np.nan); Pf[:, 1:] = m['Cf']; Pf[:, 0] = m['open']; m['Pf'] = Pf
    m['rng_pit'] = m['H'].max(1) - m['L'].min(1)
    m['rng_full'] = np.nanmax(m['Hf'], 1) - np.nanmin(m['Lf'], 1)
    for nm in ('pit', 'full'):
        m['adr_' + nm] = pd.Series(m['rng_' + nm]).rolling(20).mean().shift(1).values
    m['win'] = np.asarray(m['dts'] >= WIN_A) & np.isfinite(m['adr_pit']) & np.isfinite(m['adr_full'])
    gaps = np.diff(m['dts'].values).astype('timedelta64[D]').astype(int)
    m['gaps_gt5'] = int((gaps > 5).sum())
    return m

def pts(m, t):  return np.asarray(t, dtype='float64') * m['tick']
def usd(m, t):  return pts(m, t) * m['usd']
def q(a, ps=(50, 25, 75)):
    a = np.asarray(a, dtype='float64'); a = a[np.isfinite(a)]
    return [float(np.percentile(a, p)) for p in ps] if len(a) else [np.nan] * len(ps)

def size_row(m, ticks, label, adr=None):
    """median size in points / $ per micro / share of pit ADR20 / cost as % of it."""
    mt = float(np.nanmedian(ticks)); p = mt * m['tick']
    adr = float(np.nanmedian(m['adr_pit'][m['win']])) if adr is None else adr
    return dict(what=label, med_pts=p, med_usd=p * m['usd'], med_adr_share=mt / adr, cost_pct=100 * m['cost'] / p if p > 0 else np.nan)

# ---------------- section 1: clock ----------------
def sec1(m):
    w = m['win']; nw = int(w.sum()); nb = NK // 30
    C = m['Cf'][w]
    d = np.nan_to_num(np.abs(np.diff(C, axis=1, prepend=C[:, :1])))
    tot = d.sum(1)
    mv = d.reshape(nw, nb, 30).sum(2) / tot[:, None]
    V = m['Vf'][w]; vv = V.reshape(nw, nb, 30).sum(2); vv = vv / vv.sum(1)[:, None]
    Hb = np.nanmax(m['Hf'][w].reshape(nw, nb, 30), 2); Lb = np.nanmin(m['Lf'][w].reshape(nw, nb, 30), 2)
    rs = (Hb - Lb) / m['rng_full'][w][:, None]
    s, e = m['s'], m['e']
    pit_mv = d[:, s:e].sum(1) / tot; pit_v = V[:, s:e].sum(1) / V.sum(1)
    rows = [dict(block=clock(30 * b), move_share=float(np.median(mv[:, b])), vol_share=float(np.median(vv[:, b])),
                 range_vs_day=float(np.nanmedian(rs[:, b]))) for b in range(nb)]
    return dict(blocks=rows, pit_move_share=float(np.median(pit_mv)), pit_vol_share=float(np.median(pit_v)), n_days=nw)

# ---------------- section 2: scheduled moments ----------------
def win15(m, k0, h=15):
    mv = np.abs(m['Pf'][:, k0 + h] - m['Pf'][:, k0]); vol = m['Vf'][:, k0:k0 + h].sum(1)
    return mv, vol

def pit15_base(m, h=15):
    n = m['n']; nb = n // h
    P = m['P'][:, :nb * h + 1:h]; mv = np.abs(np.diff(P, axis=1))
    V = m['V'][:, :nb * h].reshape(len(P), nb, h).sum(2)
    w = m['win']
    return mv[w], V[w]

def event_dates():
    a = pd.read_csv(f'{ROOT}/scripts/stat_model/data/event_calendar_2016_2022.csv', usecols=['event_date', 'event_type'])
    a = a[a.event_type.isin(['CPI', 'NFP'])]
    b = pd.read_csv(f'{ROOT}/scratch/edge_plan/port_roster/release_0830_2023plus.csv')
    b = b.rename(columns={b.columns[0]: 'event_date'})[['event_date', 'event_type']]
    x = pd.concat([a, b]); x['event_date'] = pd.to_datetime(x.event_date)
    x = x[(x.event_date >= WIN_A) & (x.event_date <= WIN_B)]
    return pd.DatetimeIndex(sorted(x.event_date.unique())), len(x)

def cmp_row(m, label, mv, vol, sel, ref, ref_label):
    w = m['win']; adr = m['adr_pit']
    a, b = w & sel & np.isfinite(mv), w & ref & np.isfinite(mv)
    f = lambda msk: (float(np.mean(mv[msk])), float(np.mean(mv[msk] / adr[msk])), float(np.mean(vol[msk])))
    ea, ra = f(a), f(b)
    return dict(what=label, ref=ref_label, N=int(a.sum()), mean_pts=ea[0] * m['tick'], mean_usd=ea[0] * m['tick'] * m['usd'],
                mean_adr=ea[1], mean_vol=ea[2], ref_pts=ra[0] * m['tick'], ref_adr=ra[1], ref_vol=ra[2],
                ratio_move=ea[0] / ra[0], ratio_vol=ea[2] / ra[2])

def sec2(m):
    out = []; w = m['win']; dts = m['dts']; sym = m['sym']
    ev, nev = event_dates()
    is_ev = np.asarray(dts.isin(ev))
    k830 = kof('08:30')
    mv, vol = win15(m, k830)
    out.append(cmp_row(m, '08:30 CPI/NFP, 15 min after', mv, vol, is_ev, ~is_ev, 'other days, same clock'))
    bmv, bvol = pit15_base(m)
    def vs_base(label, k0):
        mv, vol = win15(m, k0); a = w & np.isfinite(mv)
        bm = float(bmv.mean()); bv = float(bvol.mean()); badr = float(np.mean(bmv / m['adr_pit'][w][:, None]))
        return dict(what=label, ref='avg pit 15-min window, all days', N=int(a.sum()), mean_pts=float(mv[a].mean()) * m['tick'],
                    mean_usd=float(mv[a].mean()) * m['tick'] * m['usd'], mean_adr=float(np.mean(mv[a] / m['adr_pit'][a])),
                    mean_vol=float(vol[a].mean()), ref_pts=bm * m['tick'], ref_adr=badr, ref_vol=bv,
                    ratio_move=float(mv[a].mean()) / bm, ratio_vol=float(vol[a].mean()) / bv)
    if sym == 'CL':
        wd = np.asarray(dts.dayofweek)
        date_set = set(dts)
        def clean(dt):
            mon, tue = dt - pd.Timedelta(days=2), dt - pd.Timedelta(days=1)
            return mon in date_set and tue in date_set
        wed = (wd == 2); cl = np.array([clean(x) for x in dts])
        k = kof('10:30'); mv, vol = win15(m, k)
        r = cmp_row(m, 'Wed 10:30 EIA, 15 min after (clean weeks)', mv, vol, wed & cl, ~wed, 'Mon/Tue/Thu/Fri 10:30')
        r['skipped_holiday_weeks'] = int((wed & w & ~cl).sum()); out.append(r)
        out.append(vs_base('14:15-14:30 into the pit settle', kof('14:15')))
        out.append(vs_base('14:30-14:45 after the pit settle', kof('14:30')))
    if sym == 'GC':
        out.append(vs_base('10:00-10:15', kof('10:00')))
        out.append(vs_base('11:00-11:15', kof('11:00')))
        out.append(vs_base('13:15-13:30 into the pit settle', kof('13:15')))
        out.append(vs_base('13:30-13:45 after the pit settle', kof('13:30')))
    return dict(rows=out, n_event_dates=nev, n_event_days_used=int((is_ev & w).sum()))

# ---------------- section 3: move size vs cost ----------------
def block_abs(m, h):
    n = m['n']; nb = n // h; idx = np.arange(0, nb * h + 1, h)
    return np.abs(np.diff(m['P'][:, idx], axis=1))[m['win']].ravel()

def sec3(m):
    w = m['win']
    rows = [size_row(m, m['rng_full'][w], 'median daily range, full session (18:00-17:00 ET)'),
            size_row(m, m['rng_pit'][w], 'median daily range, pit hours'),
            size_row(m, block_abs(m, 30), 'median |move| over 30 min (pit)'),
            size_row(m, block_abs(m, 60), 'median |move| over 60 min (pit)')]
    adrf = float(np.nanmedian(m['adr_full'][w])); adrp = float(np.nanmedian(m['adr_pit'][w]))
    return dict(rows=rows, adr20_full_median_pts=adrf * m['tick'], adr20_pit_median_pts=adrp * m['tick'],
                adr20_pit_median_usd=adrp * m['tick'] * m['usd'], adr20_full_median_usd=adrf * m['tick'] * m['usd'],
                cost_pts=m['cost'], cost_usd=m['cost'] * m['usd'], n_days=int(w.sum()))

# ---------------- section 4: trend or snap-back ----------------
def sec4_intraday(m, seed=1795):
    rng = np.random.default_rng(seed)
    w = m['win']; n = m['n']; nd = int(w.sum())
    Pn = m['P'][w] / m['adr_pit'][w][:, None]
    r1 = np.diff(Pn, axis=1); b2 = (r1 ** 2).sum(1)
    res = []
    for h in (5, 15, 30, 60):
        idx = np.arange(0, n + 1, h); Rh = np.diff(Pn[:, idx], axis=1)
        a2 = (Rh ** 2).sum(1); na = np.full(nd, Rh.shape[1], dtype=float)
        sg = np.sign(Rh); pr = sg[:, 1:] * sg[:, :-1]; sp = pr.sum(1); cp = (pr != 0).sum(1).astype(float)
        def stat(ix):
            vr = (a2[ix].sum() / na[ix].sum()) / (h * b2[ix].sum() / (n * len(ix)))
            return vr, sp[ix].sum() / cp[ix].sum()
        pt = stat(np.arange(nd))
        bs = np.array([stat(rng.integers(0, nd, nd)) for _ in range(400)])
        lo, hi = np.percentile(bs, [2.5, 97.5], axis=0)
        res.append(dict(h=f'{h} min', vr=float(pt[0]), vr_lo=float(lo[0]), vr_hi=float(hi[0]), sign_ac=float(pt[1]),
                        sac_lo=float(lo[1]), sac_hi=float(hi[1]), n_blocks=int(na.sum())))
    return res

def sec4_daily(m):
    w = m['win']; Pc = m['P'][:, -1]; con = m['con']; adr = m['adr_pit']
    r = np.zeros(len(Pc)); r[1:] = (Pc[1:] - Pc[:-1]) / adr[1:]
    rolled = np.zeros(len(Pc), bool); rolled[1:] = con[1:] != con[:-1]; r[rolled] = 0
    i0 = int(np.argmax(w)) + 1; r = r[i0:]
    v1 = float(np.var(r)); res = []
    for h in (1, 5, 20):
        vrs, sacs, nbl = [], [], 0
        for off in range(h):
            x = r[off:]; nb = len(x) // h; B = x[:nb * h].reshape(nb, h).sum(1)
            vrs.append(np.var(B) / (h * v1)); s = np.sign(B); pr = s[1:] * s[:-1]
            sacs.append(pr[pr != 0].mean()); nbl = nb
        vr = float(np.mean(vrs)); sa = float(np.mean(sacs))
        res.append(dict(h=f'{h} day', vr=vr, vr_se=float(vr * np.sqrt(2.0 / max(nbl - 1, 1))) if h > 1 else np.nan,
                        sign_ac=sa, sac_se=float(1.0 / np.sqrt(max(nbl - 1, 1))), n_blocks=int(nbl), roll_days_zeroed=int(rolled[i0:].sum())))
    return res

def burst_outcomes(P, H, L, t, n, d):
    """One day. P has n+1 boundaries, H/L n bars. Reading at boundary t uses P[t-5], P[t] only (closed bars).
    d=+1 up move / -1 down. Everything after t is OUTCOME, never used to decide."""
    S, P0 = P[t - 5], P[t]; B = abs(P0 - S)
    E = H[t - 5:t].max() if d > 0 else L[t - 5:t].min()
    o = dict(B=B, S=S, P0=P0, E=E)
    if t + 60 <= n:
        if d > 0:
            o['adv60'] = max(P0 - L[t:t + 60].min(), 0); o['ret60'] = bool(L[t:t + 60].min() <= S)
        else:
            o['adv60'] = max(H[t:t + 60].max() - P0, 0); o['ret60'] = bool(H[t:t + 60].max() >= S)
    else:
        o['adv60'] = np.nan; o['ret60'] = None
    if d > 0:
        o['retclose'] = bool(L[t:n].min() <= S); o['exceeded'] = bool(H[t:n].max() > E)
    else:
        o['retclose'] = bool(H[t:n].max() >= S); o['exceeded'] = bool(L[t:n].min() < E)
    return o

def scan_moves(m):
    w = m['win']; n = m['n']; nv = len(m['dts'])
    Pn = m['P'] / m['adr_pit'][:, None]
    m5 = np.abs(Pn[:, 5:n] - Pn[:, 0:n - 5])            # col c <-> reading boundary t=c+5, needs only P[t], P[t-5]
    mx = m5.max(1)
    thr = np.full((nv, 3), np.nan)
    for i in range(80, nv):
        h = mx[i - 60:i]
        if np.isfinite(h).all(): thr[i] = np.percentile(h, [40, 60, 80])
    rows = []
    Pc, con, dts = m['P'][:, -1], m['con'], m['dts']
    for kind in ('big', 'ordinary'):
        for i in np.where(w & np.isfinite(thr[:, 0]))[0]:
            ok = (m5[i] >= thr[i, 2]) if kind == 'big' else ((m5[i] >= thr[i, 0]) & (m5[i] <= thr[i, 1]))
            if not ok.any(): continue
            t = int(np.argmax(ok)) + 5
            d = 1 if m['P'][i, t] > m['P'][i, t - 5] else -1
            adr = m['adr_pit'][i]; P0 = m['P'][i, t]
            o = burst_outcomes(m['P'][i], m['H'][i], m['L'][i], t, n, d)
            r = dict(kind=kind, date=dts[i], t=t, clock=clock(m['s'] + t), dir=d, adr_ticks=adr, burst_ticks=o['B'],
                     burst_adr=o['B'] / adr, adv60_share=o['adv60'] / o['B'], ret60=o['ret60'], retclose=o['retclose'],
                     exceeded=o['exceeded'], adv60_ticks=o['adv60'])
            r['h15'] = d * (m['P'][i, t + 15] - P0) / adr if t + 15 <= n else np.nan
            r['h60'] = d * (m['P'][i, t + 60] - P0) / adr if t + 60 <= n else np.nan
            r['hclose'] = d * (m['P'][i, n] - P0) / adr
            def far(j, maxgap):
                if j >= nv or con[j] != con[i] or (dts[j] - dts[i]).days > maxgap: return np.nan
                return d * (Pc[j] - P0) / adr
            r['hnext'] = far(i + 1, 5); r['h5d'] = far(i + 5, 10)
            rows.append(r)
    return pd.DataFrame(rows), thr

def sec4_moves(df):
    out = []
    for kind in ('big', 'ordinary'):
        x = df[df.kind == kind]
        for col, lab in (('h15', '+15 min'), ('h60', '+60 min'), ('hclose', 'pit close'), ('hnext', 'next day pit close'), ('h5d', '5 days later')):
            v = x[col].dropna().values; n = len(v)
            p = float((v > 0).mean()) if n else np.nan
            out.append(dict(kind=kind, horizon=lab, N=n, share_further=p, ci95=float(1.96 * np.sqrt(p * (1 - p) / n)) if n else np.nan,
                            median_adr=float(np.median(v)) if n else np.nan, p25_adr=float(np.percentile(v, 25)) if n else np.nan,
                            p75_adr=float(np.percentile(v, 75)) if n else np.nan))
    return out

def sec5(m, df):
    out = []
    for kind in ('big', 'ordinary'):
        x = df[df.kind == kind]; a = x.adv60_share.dropna().values
        r60 = x.ret60.dropna().astype(bool)
        out.append(dict(kind=kind, N=len(x), N60=len(a), burst_med_pts=float(np.median(x.burst_ticks)) * m['tick'],
                        burst_med_adr=float(np.median(x.burst_adr)),
                        pull_med=float(np.median(a)), pull_p25=float(np.percentile(a, 25)), pull_p75=float(np.percentile(a, 75)),
                        pull_med_pts=float(np.median(x.adv60_ticks.dropna())) * m['tick'],
                        ret60=float(r60.mean()), retclose=float(x.retclose.astype(bool).mean()), exceeded=float(x.exceeded.astype(bool).mean())))
    return out

# ---------------- section 6: noise for stops ----------------
def sec6(m):
    w = m['win']; n = m['n']
    H, L, P, ex = m['H'][w], m['L'][w], m['P'][w], m['ex'][w]
    bar = (H - L)[ex]; nb = n // 15
    blk = (H[:, :nb * 15].reshape(-1, nb, 15).max(2) - L[:, :nb * 15].reshape(-1, nb, 15).min(2)).ravel()
    sw = np.lib.stride_tricks.sliding_window_view
    mn = sw(L, 15, axis=1).min(2); mxh = sw(H, 15, axis=1).max(2)     # window j..j+14
    P0 = P[:, :mn.shape[1]]
    long_adv = np.maximum(P0 - mn, 0); short_adv = np.maximum(mxh - P0, 0)
    both = ((long_adv + short_adv) / 2).ravel(); adr = m['adr_pit'][w][:, None]
    def row(lab, t):
        return dict(what=lab, p50_pts=q(t)[0] * m['tick'], p75_pts=q(t)[2] * m['tick'],
                    p50_usd=q(t)[0] * m['tick'] * m['usd'], p75_usd=q(t)[2] * m['tick'] * m['usd'])
    res = dict(wick=[row('1-min bar high-low (real bars)', bar), row('15-min block high-low', blk)])
    adv = {'median': float(np.median(both)) * m['tick'], 'p75': float(np.percentile(both, 75)) * m['tick'], 'p90': float(np.percentile(both, 90)) * m['tick']}
    res['mae15'] = dict(median_pts=adv['median'], p75_pts=adv['p75'], p90_pts=adv['p90'],
                        median_usd=adv['median'] * m['usd'], p75_usd=adv['p75'] * m['usd'], p90_usd=adv['p90'] * m['usd'],
                        median_adr=float(np.median(both / np.broadcast_to(adr, long_adv.shape).ravel())),
                        p90_adr=float(np.percentile(both / np.broadcast_to(adr, long_adv.shape).ravel(), 90)),
                        long_median_pts=float(np.median(long_adv)) * m['tick'], short_median_pts=float(np.median(short_adv)) * m['tick'])
    la, sa = (long_adv / adr).ravel(), (short_adv / adr).ravel()
    res['shake'] = [dict(x_adr=x, x_pts=x * float(np.median(m['adr_pit'][w])) * m['tick'], share=float((((la > x).mean() + (sa > x).mean()) / 2)))
                    for x in (0.05, 0.10, 0.15, 0.25, 0.35)]
    res['n_entries'] = int(long_adv.size)
    return res

# ---------------- section 7: prior-day levels ----------------
def sec7(m):
    w = m['win']; nv = len(m['dts']); dts = m['dts']
    hi, lo, cl = m['H'].max(1), m['L'].min(1), m['P'][:, -1]
    a = dict(up=[0, 0, 0], dn=[0, 0, 0], both=0, N=0)
    for i in np.where(w)[0]:
        if i < 1 or m['con'][i] != m['con'][i - 1] or (dts[i] - dts[i - 1]).days > 5: continue
        a['N'] += 1
        u, dn = hi[i] > hi[i - 1], lo[i] < lo[i - 1]
        a['both'] += int(u and dn)
        if u: a['up'][0] += 1; a['up'][1] += int(cl[i] > hi[i - 1]); a['up'][2] += int(cl[i] <= hi[i - 1])
        if dn: a['dn'][0] += 1; a['dn'][1] += int(cl[i] < lo[i - 1]); a['dn'][2] += int(cl[i] >= lo[i - 1])
    N = a['N']
    return dict(N=N, thru_high=a['up'][0] / N, thru_low=a['dn'][0] / N, both=a['both'] / N,
                high_close_beyond=a['up'][1] / a['up'][0], high_back_inside=a['up'][2] / a['up'][0],
                low_close_beyond=a['dn'][1] / a['dn'][0], low_back_inside=a['dn'][2] / a['dn'][0],
                n_up=a['up'][0], n_dn=a['dn'][0])


# =====================================================================================================
# PART 2: the week and the night (sections 8-13). Descriptive only. Same window / tick / causality rules.
# =====================================================================================================
from math import comb, sqrt

def wilson(k, n, z=1.645):
    """Wilson 90% interval (z=1.645) for k successes of n."""
    if n == 0: return (np.nan, np.nan)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)

def share(k, n):
    lo, hi = wilson(k, n)
    return dict(N=int(n), share=(k / n if n else np.nan), lo90=lo, hi90=hi)

def same_sign_share(a, b):
    """share of positions where sign(a)==sign(b), both nonzero and finite."""
    ok = np.isfinite(a) & np.isfinite(b) & (a != 0) & (b != 0)
    return share(int((np.sign(a[ok]) == np.sign(b[ok])).sum()), int(ok.sum()))

def chance_same_sign(nyears=9, need=7):
    """P(one fixed hour keeps ONE sign (either) in >= need of nyears by fair coin)."""
    tail = sum(comb(nyears, j) for j in range(need, nyears + 1)) / 2 ** nyears
    return 2 * tail

def link(m):
    """prev[i] = True if session i directly follows session i-1 (Mon follows Fri; others the day before), same contract."""
    d = m['dts']; dow = np.asarray(d.dayofweek); nv = len(d)
    ok = np.zeros(nv, bool)
    gap = np.zeros(nv, int); gap[1:] = (d[1:] - d[:-1]).days
    ok[1:] = (m['con'][1:] == m['con'][:-1]) & (((dow[1:] == 0) & (gap[1:] == 3)) | ((dow[1:] > 0) & (gap[1:] == 1)))
    return ok, dow

def rngx(m, i, k0, k1):
    return np.nanmax(m['Hf'][i, k0:k1]) - np.nanmin(m['Lf'][i, k0:k1])

def gap_fill(op, pc, Hf, Lf, ks):
    """gap = op - pc. Fill = a bar trades back to pc within session minutes [0,k) for each k in ks. Flat gap returns None."""
    if op == pc: return None
    if op > pc: return [bool(np.nanmin(Lf[:k]) <= pc) for k in ks]
    return [bool(np.nanmax(Hf[:k]) >= pc) for k in ks]

def gap_dist(m, idx, adr_key='adr_full'):
    g = (m['open'][idx] - m['close'][idx - 1]); a = np.abs(g)
    up, dn, fl = int((g > 0).sum()), int((g < 0).sum()), int((g == 0).sum()); n = len(g)
    r = dict(N=n, up=up / n, down=dn / n, flat=fl / n,
             abs_med_pts=float(np.median(a)) * m['tick'], abs_p75_pts=float(np.percentile(a, 75)) * m['tick'],
             abs_p90_pts=float(np.percentile(a, 90)) * m['tick'], abs_med_usd=float(np.median(a)) * m['tick'] * m['usd'],
             abs_p90_usd=float(np.percentile(a, 90)) * m['tick'] * m['usd'],
             abs_med_adr=float(np.median(a / m[adr_key][idx])), abs_p90_adr=float(np.percentile(a / m[adr_key][idx], 90)),
             cost_share_of_med=float(m['cost'] / (np.median(a) * m['tick'])) if np.median(a) > 0 else np.nan)
    return r

def first_hour(m, idx):
    """first-hour range / volume and whether the first hour's direction continues (to 02:00 ET, to the pit close)."""
    s, e = m['s'], m['e']; k02 = kof('02:00')
    rg = np.array([rngx(m, i, 0, 60) for i in idx]); vol = np.array([m['Vf'][i, :60].sum() for i in idx])
    Pf = m['Pf']; fh = Pf[idx, 60] - Pf[idx, 0]
    a = Pf[idx, k02] - Pf[idx, 60]; b = Pf[idx, e] - Pf[idx, 60]; adr = m['adr_full'][idx]
    return dict(N=len(idx), range_med_pts=float(np.nanmedian(rg)) * m['tick'], range_med_adr=float(np.nanmedian(rg / adr)),
                vol_med=float(np.median(vol)), vol_mean=float(np.mean(vol)),
                cont_0200=same_sign_share(fh, a), cont_pitclose=same_sign_share(fh, b),
                med_signed_0200_adr=float(np.nanmedian(np.sign(fh) * a / adr)), med_signed_pitclose_adr=float(np.nanmedian(np.sign(fh) * b / adr)), mean_signed_0200_adr=float(np.nanmean(np.sign(fh) * a / adr)), mean_signed_pitclose_adr=float(np.nanmean(np.sign(fh) * b / adr)))

def sec8(m):
    w = m['win']; ok, dow = link(m); nv = len(w); e = m['e']
    fin = np.zeros(nv, bool); fin[1:] = np.isfinite(m['open'][1:]) & np.isfinite(m['close'][:-1])
    mon = np.where(w & ok & fin & (dow == 0))[0]
    wk = np.where(w & ok & fin & (dow > 0))[0]            # ordinary weeknights (Tue-Fri sessions)
    out = dict(gap=gap_dist(m, mon), weeknight_gap=gap_dist(m, wk))
    # direction relation: Friday pit move, prior week's move (Friday close to prior Friday close)
    fri_pit = m['P'][mon - 1, -1] - m['P'][mon - 1, 0]
    pwk = np.full(len(mon), np.nan); dix = {d_: i_ for i_, d_ in enumerate(m['dts'])}
    for q_, i in enumerate(mon):
        j = i - 1; k = dix.get(m['dts'][j] - pd.Timedelta(days=7))      # same weekday one week earlier (a Friday)
        if k is not None and m['con'][j] == m['con'][k]: pwk[q_] = m['close'][j] - m['close'][k]
    gp = m['open'][mon] - m['close'][mon - 1]
    out['dir_vs_friday_pit'] = same_sign_share(gp, fri_pit); out['dir_vs_prior_week'] = same_sign_share(gp, pwk)
    # gap fill
    ks = [120, 840, e]; fills = []
    for i in mon:
        f = gap_fill(m['open'][i], m['close'][i - 1], m['Hf'][i], m['Lf'][i], ks)
        if f is not None: fills.append(f)
    fa = np.array(fills)
    out['fill'] = dict(N=len(fa), by_2000=share(int(fa[:, 0].sum()), len(fa)), by_0800=share(int(fa[:, 1].sum()), len(fa)),
                       by_pit_close=share(int(fa[:, 2].sum()), len(fa)))
    big = np.abs(gp) >= np.median(np.abs(gp))
    ff = np.array([gap_fill(m['open'][i], m['close'][i - 1], m['Hf'][i], m['Lf'][i], ks) or [np.nan] * 3 for i in mon], dtype=float)
    out['fill_big_gaps_pit_close'] = share(int(np.nansum(ff[big, 2])), int(np.isfinite(ff[big, 2]).sum()))
    out['fill_small_gaps_pit_close'] = share(int(np.nansum(ff[~big, 2])), int(np.isfinite(ff[~big, 2]).sum()))
    out['first_hour_sunday'] = first_hour(m, mon); out['first_hour_weeknight'] = first_hour(m, wk)
    # weekly open as a level
    res = dict(rev=0, n=0, close_above_given_mon_above=[0, 0], close_below_given_mon_below=[0, 0], close_above_all=[0, 0])
    for i in mon:
        d0 = m['dts'][i]; days = [j for j in range(i, min(i + 6, len(w))) if 0 <= (m['dts'][j] - d0).days <= 4]
        if not days or m['dts'][days[-1]].dayofweek != 4 or any(m['con'][j] != m['con'][i] for j in days): continue
        op = m['open'][i]; p60 = m['Pf'][i, 60]
        if not np.isfinite(op) or p60 == op: continue
        lo = min(np.nanmin(m['Lf'][i, 60:]), *[np.nanmin(m['Lf'][j]) for j in days[1:]]) if len(days) > 1 else np.nanmin(m['Lf'][i, 60:])
        hi = max(np.nanmax(m['Hf'][i, 60:]), *[np.nanmax(m['Hf'][j]) for j in days[1:]]) if len(days) > 1 else np.nanmax(m['Hf'][i, 60:])
        res['n'] += 1; res['rev'] += int(lo <= op) if p60 > op else int(hi >= op)
        fc = m['close'][days[-1]]; mc = m['P'][i, -1]
        res['close_above_all'][1] += 1; res['close_above_all'][0] += int(fc > op)
        if mc > op: res['close_above_given_mon_above'][1] += 1; res['close_above_given_mon_above'][0] += int(fc > op)
        if mc < op: res['close_below_given_mon_below'][1] += 1; res['close_below_given_mon_below'][0] += int(fc < op)
    out['weekly_open'] = dict(N=res['n'], revisited=share(res['rev'], res['n']),
        close_above_given_mon_above=share(*res['close_above_given_mon_above']), close_below_given_mon_below=share(*res['close_below_given_mon_below']),
        close_above_all=share(*res['close_above_all']))
    return out

# ---------------- section 9: every night's open ----------------
def sec9(m):
    w = m['win']; ok, dow = link(m); s, e = m['s'], m['e']
    fin = np.zeros(len(w), bool); fin[1:] = np.isfinite(m['open'][1:]) & np.isfinite(m['close'][:-1])
    wk = np.where(w & ok & fin & (dow > 0))[0]
    k_lon_end = kof('08:00') if m['sym'] == 'CL' else s
    phases = [('Asia 18:00-02:00', 0, kof('02:00')), (f'London 02:00-{clock(k_lon_end)}', kof('02:00'), k_lon_end)]
    if k_lon_end < s: phases.append((f'Pre-pit {clock(k_lon_end)}-{clock(s)}', k_lon_end, s))
    phases += [(f'Pit {clock(s)}-{clock(e)}', s, e), (f'After pit {clock(e)}-17:00', e, NK)]
    out = dict(gap=gap_dist(m, wk), phases=[])
    tot_v = m['Vf'][wk].sum(1); rf = m['rng_full'][wk]
    prior_dir = np.sign(m['P'][wk - 1, -1] - m['P'][wk - 1, 0])
    for nm, k0, k1 in phases:
        rg = np.array([rngx(m, i, k0, k1) for i in wk]) / rf
        vs = m['Vf'][wk][:, k0:k1].sum(1) / tot_v
        dr = np.sign(m['Pf'][wk, k1] - m['Pf'][wk, k0])
        out['phases'].append(dict(phase=nm, range_share=float(np.nanmedian(rg)), vol_share=float(np.nanmedian(vs)),
                                  matches_prior_pit=same_sign_share(dr, prior_dir)))
    # overnight (18:00 open -> pit open) vs the pit session, all window days
    idx = np.where(w & np.isfinite(m['open']))[0]
    ov = m['Pf'][idx, s] - m['open'][idx]; pit = m['P'][idx, -1] - m['P'][idx, 0]; adr = m['adr_pit'][idx]
    out['night_vs_pit'] = dict(match=same_sign_share(ov, pit), med_signed_pit_adr=float(np.median(np.sign(ov) * pit / adr)),
                               mean_signed_pit_adr=float(np.mean(np.sign(ov) * pit / adr)))
    # largest-third nights, threshold from the prior 60 sessions only (causal)
    mag = np.abs(m['Pf'][:, s] - m['open']) / m['adr_pit']; sel = []; w2 = w & np.isfinite(m['open'])
    for i in np.where(w2)[0]:
        h = mag[i - 60:i]
        if i >= 60 and np.isfinite(h).all() and mag[i] >= np.percentile(h, 66.7): sel.append(i)
    sel = np.array(sel)
    ov2 = m['Pf'][sel, s] - m['open'][sel]; pit2 = m['P'][sel, -1] - m['P'][sel, 0]
    out['big_nights_vs_pit'] = dict(match=same_sign_share(ov2, pit2), med_signed_pit_adr=float(np.median(np.sign(ov2) * pit2 / m['adr_pit'][sel])))
    return out

# ---------------- section 10: volume versus the previous nights / days ----------------
def causal_thirds(x, idx):
    """For each i in idx: ratio to the median of the PRIOR 20 values and its rank among them (today excluded)."""
    bucket = np.full(len(x), -1); ratio = np.full(len(x), np.nan)
    for i in idx:
        if i < 20: continue
        prev = x[i - 20:i]
        if not np.isfinite(prev).all() or not np.isfinite(x[i]) or np.median(prev) <= 0: continue
        r = (prev < x[i]).mean() + 0.5 * (prev == x[i]).mean()
        ratio[i] = x[i] / np.median(prev); bucket[i] = 0 if r < 1 / 3 else (1 if r < 2 / 3 else 2)
    return bucket, ratio

def bucket_table(bucket, ratio, rng_adr, cpos):
    rows = []
    for b, nm in ((0, 'lowest third'), (1, 'middle third'), (2, 'highest third')):
        s_ = bucket == b; one = (cpos[s_] >= 0.8) | (cpos[s_] <= 0.2)
        rows.append(dict(bucket=nm, N=int(s_.sum()), med_ratio=float(np.median(ratio[s_])), range_mean_adr=float(np.mean(rng_adr[s_])),
                         range_med_adr=float(np.median(rng_adr[s_])), one_way=share(int(one.sum()), int(s_.sum()))))
    return rows

def sec10(m):
    w = m['win']; idx = np.where(w)[0]; s, n = m['s'], m['n']; adr = m['adr_pit']
    Hp, Lp, Pp = m['H'], m['L'], m['P']
    rng = (Hp.max(1) - Lp.min(1)) / adr
    cpos = (Pp[:, -1] - Lp.min(1)) / np.maximum(Hp.max(1) - Lp.min(1), 1)
    ovv = m['Vf'][:, :s].sum(1).astype(float)
    b, r = causal_thirds(ovv, idx); ok = (b >= 0) & w
    out = dict(overnight=bucket_table(b[ok], r[ok], rng[ok], cpos[ok]))
    v30 = m['V'][:, :30].sum(1).astype(float)
    b2, r2 = causal_thirds(v30, idx); ok2 = (b2 >= 0) & w
    Hr, Lr = Hp[:, 30:].max(1), Lp[:, 30:].min(1)
    rng2 = (Hr - Lr) / adr; cp2 = (Pp[:, -1] - Lr) / np.maximum(Hr - Lr, 1)
    out['first30'] = bucket_table(b2[ok2], r2[ok2], rng2[ok2], cp2[ok2])
    out['all_one_way'] = share(int(((cpos[w] >= 0.8) | (cpos[w] <= 0.2)).sum()), int(w.sum()))
    out['all_range_mean_adr'] = float(np.mean(rng[w]))
    return out

# ---------------- section 11: day-to-day continuation ----------------
def dir_stats(d, contig, win, dow):
    nv = len(d); res = {}
    def collect(sel_fn):
        k = n = 0
        for i in range(3, nv):
            if not win[i]: continue
            c = sel_fn(i)
            if c is None: continue
            n += 1; k += int(c)
        return share(k, n)
    def base(i):
        if d[i] == 0 or d[i - 1] == 0 or not contig[i]: return None
        return d[i] == d[i - 1]
    res['all'] = collect(base)
    res['by_dow'] = {nm: collect(lambda i, q_=q_: base(i) if dow[i] == q_ else None) for q_, nm in enumerate(['Mon', 'Tue', 'Wed', 'Thu', 'Fri'])}
    def after(nr):
        def f(i):
            if d[i] == 0 or not all(contig[i - j] for j in range(nr)) or any(d[i - j] == 0 for j in range(1, nr + 1)): return None
            if len({d[i - j] for j in range(1, nr + 1)}) != 1: return None
            return d[i] == d[i - 1]
        return f
    res['after_2_same'] = collect(after(2)); res['after_3_same'] = collect(after(3))
    return res

def sec11(m):
    w = m['win']; nv = len(w); dts = m['dts']; dow = np.asarray(dts.dayofweek)
    contig = np.zeros(nv, bool); contig[1:] = (dts[1:] - dts[:-1]).days <= 5
    dp = np.sign(m['P'][:, -1] - m['P'][:, 0])
    df = np.zeros(nv); same = np.zeros(nv, bool); same[1:] = m['con'][1:] == m['con'][:-1]
    df[1:] = np.sign(m['close'][1:] - m['close'][:-1]) * same[1:]
    return dict(pit=dir_stats(dp, contig, w, dow), full_close=dir_stats(df, contig & same, w, dow))

# ---------------- section 12: hour-to-hour patterns by year ----------------
def sec12(m):
    w = m['win']; idx = np.where(w)[0]; dts = m['dts'][idx]
    yr = np.clip(((dts - WIN_A).days / 365.25).astype(int), 0, 8)
    adr = m['adr_full'][idx]; Pf = m['Pf'][idx]
    R = np.stack([(Pf[:, 60 * h + 60] - Pf[:, 60 * h]) / adr for h in range(23)], 1)    # (days, 23)
    hours = []
    ym = np.full((9, 23), np.nan)
    for y in range(9):
        sel = yr == y
        if sel.sum() >= 20: ym[y] = np.nanmean(R[sel], 0)
    for h in range(23):
        col = ym[:, h]; nyr = int(np.isfinite(col).sum()); pos = int((col > 0).sum()); neg = int((col < 0).sum())
        t = np.nanmean(R[:, h]) / (np.nanstd(R[:, h]) / sqrt(np.isfinite(R[:, h]).sum()))
        hours.append(dict(hour=clock(60 * h), mean_pct_adr=float(np.nanmean(R[:, h]) * 100), t=float(t), years=nyr, pos=pos,
                          same=max(pos, neg), by_year_pct=[None if not np.isfinite(v) else float(v * 100) for v in col]))
    top = sorted(range(23), key=lambda h: (-hours[h]['same'], -abs(hours[h]['t'])))[:3]
    ends = pd.date_range(WIN_A + pd.Timedelta(days=365), WIN_B, freq='183D').tolist() + [WIN_B]
    roll = []
    for en in ends:
        sel = (dts > en - pd.Timedelta(days=365)) & (dts <= en)
        roll.append(dict(end=str(en.date()), n=int(sel.sum()), vals=[float(np.nanmean(R[sel, h]) * 100) for h in top]))
    return dict(hours=hours, n_ge7=int(sum(1 for x in hours if x['same'] >= 7)), chance_each=chance_same_sign(),
                top_hours=[clock(60 * h) for h in top], rolling=roll)

# ---------------- section 13: leading up to announcements ----------------
def fomc_dates():
    a = pd.read_csv(f'{ROOT}/scripts/stat_model/data/event_calendar_2016_2022.csv', usecols=['event_date', 'event_type'])
    a = a[a.event_type == 'FOMC_DECISION']
    b = pd.read_csv(f'{ROOT}/scratch/edge_plan/port_roster/fomc_2023plus.csv', usecols=['event_date', 'event_type'])
    b = b[b.event_type == 'FOMC_DECISION']
    x = pd.to_datetime(pd.concat([a, b]).event_date)
    return pd.DatetimeIndex(sorted(x[(x >= WIN_A) & (x <= WIN_B)].unique()))

def lead_windows(m, ke):
    """per day: signed move (ticks), abs, volume for the 1h/3h/24h BEFORE session minute ke (24h = same clock on the prior session)."""
    ok, dow = link(m); Pf, V = m['Pf'], m['Vf']; nv = len(Pf); out = {}
    for hh in (1, 3):
        mv = Pf[:, ke] - Pf[:, ke - 60 * hh]; out[f'{hh}h'] = (mv, V[:, ke - 60 * hh:ke].sum(1).astype(float))
    mv = np.full(nv, np.nan); vol = np.full(nv, np.nan)
    good = ok & (dow > 0)
    mv[1:] = np.where(good[1:], Pf[1:, ke] - Pf[:-1, ke], np.nan)
    vol[1:] = np.where(good[1:], V[1:, :ke].sum(1) + V[:-1, ke:].sum(1), np.nan)
    out['24h'] = (mv, vol)
    return out

def lead_rows(m, label, sel, ref, ke):
    adr = m['adr_full']; rows = []
    for nm, (mv, vol) in lead_windows(m, ke).items():
        a, b = m['win'] & sel & np.isfinite(mv), m['win'] & ref & np.isfinite(mv)
        sa, sb = mv[a] / adr[a], mv[b] / adr[b]
        rows.append(dict(event=label, window=nm, N=int(a.sum()), mean_signed_adr=float(sa.mean()), se=float(sa.std(ddof=1) / sqrt(a.sum())),
                         ref_mean_signed_adr=float(sb.mean()), ref_se=float(sb.std(ddof=1) / sqrt(b.sum())),
                         abs_pts=float(np.abs(mv[a]).mean()) * m['tick'], abs_usd=float(np.abs(mv[a]).mean()) * m['tick'] * m['usd'],
                         ref_abs_pts=float(np.abs(mv[b]).mean()) * m['tick'], abs_ratio=float(np.abs(mv[a]).mean() / np.abs(mv[b]).mean()),
                         vol_ratio=float(vol[a].mean() / vol[b].mean())))
    return rows

def pre3(m):
    """3 sessions before day i: close of i-4 to close of i-1 (same contract, no gap > 8 days)."""
    nv = len(m['dts']); dts = m['dts']; sg = np.full(nv, np.nan); vol = np.full(nv, np.nan)
    for i in range(4, nv):
        if (m['con'][i - 4:i] == m['con'][i - 1]).all() and (dts[i - 1] - dts[i - 4]).days <= 8:
            sg[i] = m['close'][i - 1] - m['close'][i - 4]; vol[i] = m['Vf'][i - 3:i].sum()
    return sg, vol

def sec13(m):
    w = m['win']; dts = m['dts']; ev, _ = event_dates(); fo = fomc_dates()
    is_ev = np.asarray(dts.isin(ev)); is_fo = np.asarray(dts.isin(fo))
    rows = lead_rows(m, 'CPI/NFP 08:30', is_ev, ~is_ev & ~is_fo, kof('08:30'))
    rows += lead_rows(m, 'FOMC 14:00', is_fo, ~is_fo & ~is_ev, kof('14:00'))
    if m['sym'] == 'CL':
        date_set = set(dts); wed = np.asarray(dts.dayofweek) == 2
        clean = np.array([(x - pd.Timedelta(days=2)) in date_set and (x - pd.Timedelta(days=1)) in date_set for x in dts])
        rows += lead_rows(m, 'EIA Wed 10:30 (clean weeks)', wed & clean, ~wed, kof('10:30'))
    sg, vol = pre3(m); adr = m['adr_full']
    a, b = w & is_fo & np.isfinite(sg), w & ~is_fo & ~is_ev & np.isfinite(sg)
    sa, sb = sg[a] / adr[a], sg[b] / adr[b]
    p3 = dict(N=int(a.sum()), mean_signed_adr=float(sa.mean()), se=float(sa.std(ddof=1) / sqrt(a.sum())),
              ref_mean_signed_adr=float(sb.mean()), ref_se=float(sb.std(ddof=1) / sqrt(b.sum())),
              abs_pts=float(np.abs(sg[a]).mean()) * m['tick'], abs_usd=float(np.abs(sg[a]).mean()) * m['tick'] * m['usd'],
              ref_abs_pts=float(np.abs(sg[b]).mean()) * m['tick'], abs_ratio=float(np.abs(sg[a]).mean() / np.abs(sg[b]).mean()),
              vol_ratio=float(vol[a].mean() / vol[b].mean()))
    return dict(rows=rows, three_sessions_before_fomc=p3, n_fomc=int((w & is_fo).sum()), n_cpi_nfp=int((w & is_ev).sum()))

# ---------------- selftest ----------------
def selftest():
    ok = []
    def chk(name, cond):
        ok.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name, flush=True)
    # 1. tick snapping: float32-noisy bars land on exact grid values
    chk('snap GC 2072.699951 -> 20727 ticks', to_ticks(2072.699951, 0.1) == 20727)
    chk('snap noisy pair equal', to_ticks(2072.69995, 0.1) == to_ticks(2072.7000122, 0.1))
    chk('snap CL 71.709999 -> 7171', to_ticks(71.709999, 0.01) == 7171)
    chk('snap NQ 17016.25 -> 68065', to_ticks(17016.25, 0.25) == 68065)
    # 2. causality of the 5-min reading, through the real grid pipeline
    idx = pd.date_range('2020-01-01 18:00', '2020-01-02 16:59', freq='1min', tz='America/New_York').tz_convert('UTC')
    base = 20000 + np.arange(len(idx)) * 1.0           # ticks; strictly rising so any leak changes the number
    fr = pd.DataFrame(dict(contract='GCG20', open=base * 0.1, high=(base + 0.5) * 0.1, low=(base - 0.5) * 0.1, close=base * 0.1,
                           volume=1, trade_date=pd.Timestamp('2020-01-02')), index=idx)
    s = kof('08:20'); spike = s + 50
    fr.iloc[spike, fr.columns.get_loc('close')] = 999.0 * 1.0      # huge close on the bar STARTING at pit minute 50
    g = build_grid(fr, 0.1); p = pit_from_grid(g, MK['GC']['pit'])
    P = p['P'][0]
    exp = lambda j: 20000 + (s + j - 1)                              # close of bar s+j-1 as ticks
    chk('P[50] excludes the bar that starts at 50', P[50] == exp(50))
    chk('P[51] includes it', P[51] == 9990)
    chk('5-min reading at t=50 = clean 5-bar move', (P[50] - P[45]) == 5.0)
    chk('5-min reading at t=51 sees the spike', abs(P[51] - P[46]) > 1000)
    chk('pit has n+1 boundaries', len(P) == p['n'] + 1 and p['n'] == 310)
    # 3. pullback measure on a hand-built path (up burst 1000 -> 1010, n=200, t=100)
    def path(sign=1):
        n = 200; Pp = np.full(n + 1, 1000.0)
        Pp[96:101] = [1002, 1004, 1006, 1008, 1010]; Pp[101:] = 1010
        H = np.maximum(Pp[:-1], Pp[1:]); L = np.minimum(Pp[:-1], Pp[1:])
        return n, Pp, H, L
    n, Pp, H, L = path(); L[103] = 1007
    o = burst_outcomes(Pp, H, L, 100, n, 1)
    chk('burst size 10', o['B'] == 10 and o['S'] == 1000)
    chk('pullback 3 ticks = 0.3 of the burst', o['adv60'] == 3 and abs(o['adv60'] / o['B'] - 0.3) < 1e-12)
    chk('not back to start, extreme not exceeded', (not o['ret60']) and (not o['retclose']) and (not o['exceeded']))
    H2 = H.copy(); H2[150] = 1012; L2 = L.copy(); L2[120] = 998
    o = burst_outcomes(Pp, H2, L2, 100, n, 1)
    chk('returned to start and extreme exceeded', o['ret60'] and o['retclose'] and o['exceeded'] and o['adv60'] == 12)
    L3 = L.copy(); L3[170] = 999                                   # back to start only after the 60-min window
    o = burst_outcomes(Pp, H, L3, 100, n, 1)
    chk('return after 60 min counts for close only', (o['ret60'] is False) and o['retclose'])
    o = burst_outcomes(-Pp, -L, -H, 100, n, -1)                    # mirrored down burst
    chk('mirror (down) burst gives the same 0.3', o['adv60'] == 3 and (not o['retclose']))
    o = burst_outcomes(Pp, H, L, 150, n, 1)
    chk('<60 min left -> 60-min stat is missing, not truncated', np.isnan(o['adv60']) and o['ret60'] is None)
    # ---- part 2 checks ----
    lo, hi = wilson(50, 100)
    chk('wilson 90% for 50/100 is ~0.418-0.582', abs(lo - 0.418) < 0.002 and abs(hi - 0.582) < 0.002)
    chk('chance of one fixed hour keeping one sign >=7 of 9 = 0.1797', abs(chance_same_sign() - 92 / 512) < 1e-12)
    Lf_ = np.array([101, 101, 99, 99, 99.0]); Hf_ = np.array([103, 103, 103, 103, 103.0])
    chk('gap-up fill: not filled by minute 2, filled by 3', gap_fill(102, 100, Hf_, Lf_, [2, 3]) == [False, True])
    chk('flat gap has no fill question', gap_fill(100, 100, Hf_, Lf_, [2]) is None)
    chk('gap-down fill mirrored', gap_fill(98, 100, np.array([99, 99, 101, 101.0]), np.array([97, 97, 97, 97.0]), [2, 3]) == [False, True])
    x = np.arange(1, 41, dtype=float); x[25] = 1000.0
    b1, r1 = causal_thirds(x, [25]); x2 = x.copy(); x2[26:] = 9e9; x2[:5] = -1
    b2, r2 = causal_thirds(x2, [25])
    chk('volume ratio at day 25 = x/median(prior 20), ignores today in the median and the future', abs(r1[25] - 1000 / np.median(x[5:25])) < 1e-9 and r1[25] == r2[25] and b1[25] == 2)
    g2 = build_grid(fr, 0.1); Cf2 = pd.DataFrame(g2['C']).ffill(axis=1).values
    Pf2 = np.full((1, NK + 1), np.nan); Pf2[:, 1:] = Cf2; Pf2[:, 0] = g2['O'][0, 0]
    chk('session boundary 0 = the 18:00 open; hour 5 return = 60 ticks on a 1-tick/min ramp', Pf2[0, 0] == 20000 and (Pf2[0, 360] - Pf2[0, 300]) == 60.0)
    chk('hour return strictly uses bar closes inside the hour', Pf2[0, 61] - Pf2[0, 1] == 60.0)
    bad = [n for n, c in ok if not c]
    print('SELFTEST', 'PASSED' if not bad else f'FAILED {bad}', f'({len(ok)} checks)')
    return not bad

# ---------------- cross-checks (second way) ----------------
def crosscheck(sym, m, results):
    c = MK[sym]; d = load(sym)
    et = d.index.tz_convert('America/New_York'); mod = np.asarray(et.hour * 60 + et.minute)
    d = d.assign(h=to_ticks(d.high.values, c['tick']), l=to_ticks(d.low.values, c['tick']), mod=mod)
    dates = set(m['dts'][m['win']])
    full = d[d.trade_date.isin(dates) & ((d['mod'] >= 1080) | (d['mod'] < 1020))].groupby('trade_date').agg(h=('h', 'max'), l=('l', 'min'))
    s, e = [int(x[:2]) * 60 + int(x[3:]) for x in c['pit']]
    pit = d[d.trade_date.isin(dates) & (d['mod'] >= s) & (d['mod'] < e)].groupby('trade_date').agg(h=('h', 'max'), l=('l', 'min'))
    gf = float(np.median(full.h - full.l)) * c['tick']; gp = float(np.median(pit.h - pit.l)) * c['tick']
    a = results['sec3']['rows']
    out = dict(full_groupby=gf, full_pipeline=a[0]['med_pts'], pit_groupby=gp, pit_pipeline=a[1]['med_pts'])
    # independent loop re-derivation of the first big move on 40 random window days
    return out


def crosscheck2(sym, m, r):
    """second-way recomputation of part-2 numbers straight from the raw bars with groupby (no grid)."""
    c = MK[sym]; d = load(sym)
    et = d.index.tz_convert('America/New_York'); mod = np.asarray(et.hour * 60 + et.minute); k = (mod - 1080) % 1440
    d = d.assign(k=k, o=to_ticks(d.open.values, c['tick']), cl=to_ticks(d.close.values, c['tick']))
    d = d[d.k < NK].sort_index()
    g = d.groupby('trade_date')
    first_open, last_close, first_con, last_con = g.o.first(), g.cl.last(), g.contract.first(), g.contract.last()
    dts = m['dts']; w = m['win']
    mons = [x for x, ww in zip(dts, w) if ww and x.dayofweek == 0]
    gaps = []
    for x in mons:
        pf = x - pd.Timedelta(days=3)
        if pf in last_close.index and x in first_open.index and last_con[pf] == first_con[x]:
            gaps.append(first_open[x] - last_close[pf])
    gaps = np.array(gaps, dtype=float)
    out = dict(monday_gap_N=len(gaps), monday_gap_up_share=float((gaps > 0).mean()), monday_gap_abs_med_pts=float(np.median(np.abs(gaps))) * c['tick'],
               pipeline_up=r['sec8']['gap']['up'], pipeline_abs_med_pts=r['sec8']['gap']['abs_med_pts'], pipeline_N=r['sec8']['gap']['N'])
    s_, e_ = kof(c['pit'][0]), kof(c['pit'][1])
    pre = d[d.k == s_ - 1].groupby('trade_date').cl.last(); inn = d[(d.k >= s_) & (d.k < e_)].groupby('trade_date').cl.last()
    dd = pd.concat([pre, inn], axis=1, keys=['a', 'b']).dropna(); mv = np.sign(dd.b - dd.a)
    dset = set(x for x, ww in zip(dts, w) if ww)
    mv = mv[mv.index.isin(dset)]; same = []
    prev = None
    for dt, v in mv.items():
        if prev is not None and v != 0 and prev[1] != 0 and 0 < (dt - prev[0]).days <= 5: same.append(v == prev[1])
        prev = (dt, v)
    out.update(pit_continue_share_raw=float(np.mean(same)), pit_continue_N=len(same), pipeline_pit_continue=r['sec11']['pit']['all']['share'], pipeline_N2=r['sec11']['pit']['all']['N'])
    c1659 = d[d.k == 1379].groupby('trade_date').cl.last(); c1559 = d[d.k == 1319].groupby('trade_date').cl.last()
    adr = pd.Series(m['adr_full'], index=dts)
    x = ((c1659 - c1559) / adr).dropna(); x = x[x.index.isin(dset)]
    out.update(hour_1600_mean_pct_adr_raw=float(x.mean() * 100), pipeline_hour_1600=r['sec12']['hours'][22]['mean_pct_adr'])
    return out

def loop_first_big(m, thr, idxs):
    """Pure-python re-derivation of the first reading >= p80 for days idxs; returns list of t or None."""
    res = []
    n = m['n']
    for i in idxs:
        adr = m['adr_pit'][i]; t_found = None
        for t in range(5, n):
            if abs(m['P'][i, t] - m['P'][i, t - 5]) / adr >= thr[i, 2]:
                t_found = t; break
        res.append(t_found)
    return res

def jsonable(o):
    if isinstance(o, dict): return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, (pd.Timestamp,)): return str(o.date())
    return o

def main():
    if not selftest(): sys.exit('selftest failed')
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest': return
    os.makedirs(OUT, exist_ok=True)
    R = {'window': [str(WIN_A.date()), str(WIN_B.date())], 'look': 1795}
    for sym in ('GC', 'CL', 'NQ'):
        m = prepare(sym)
        print(sym, 'valid days', m['n_valid'], 'of', m['n_all_days'], 'window days', int(m['win'].sum()), 'gaps>5d', m['gaps_gt5'],
              'multi-contract full sessions', m['multi_full'], flush=True)
        r = dict(n_valid=m['n_valid'], n_window=int(m['win'].sum()), gaps_gt5=m['gaps_gt5'], multi_full=m['multi_full'])
        r['sec1'] = sec1(m); r['sec3'] = sec3(m); r['sec6'] = sec6(m)
        if sym != 'NQ':
            r['sec2'] = sec2(m); r['sec4_intraday'] = sec4_intraday(m); r['sec4_daily'] = sec4_daily(m)
            df, thr = scan_moves(m)
            df.to_parquet(f'{OUT}/{sym}_big_moves.parquet')
            r['sec4_moves'] = sec4_moves(df); r['sec5'] = sec5(m, df); r['sec7'] = sec7(m)
            for nm_, fn_ in (('sec8', sec8), ('sec9', sec9), ('sec10', sec10), ('sec11', sec11), ('sec12', sec12), ('sec13', sec13)): r[nm_] = fn_(m)
            r['moves_n'] = {k: int((df.kind == k).sum()) for k in ('big', 'ordinary')}
            rng = np.random.default_rng(7); wi = np.where(m['win'] & np.isfinite(thr[:, 0]))[0]; pick = rng.choice(wi, 60, replace=False)
            lp = loop_first_big(m, thr, pick)
            dfb = df[df.kind == 'big'].set_index('date')
            vec = [int(dfb.t.get(m['dts'][i])) if m['dts'][i] in dfb.index else None for i in pick]
            r['check_first_big_mismatch'] = int(sum(1 for a, b in zip(lp, vec) if a != b))
            r['adr_typ_pts'] = float(np.nanmedian(m['adr_pit'][m['win']])) * m['tick']
        r['crosscheck'] = crosscheck(sym, m, r)
        if sym != 'NQ': r['crosscheck2'] = crosscheck2(sym, m, r)
        pd.DataFrame(dict(date=m['dts'], contract=m['con'], rng_pit=m['rng_pit'] * m['tick'], rng_full=m['rng_full'] * m['tick'],
                          adr_pit=m['adr_pit'] * m['tick'], adr_full=m['adr_full'] * m['tick'], in_window=m['win'])).to_parquet(f'{OUT}/{sym}_daily.parquet')
        R[sym] = r
        del m
    with open(f'{OUT}/anatomy.json', 'w') as f: json.dump(jsonable(R), f, indent=1)
    print('wrote anatomy.json')

if __name__ == '__main__':
    main()
