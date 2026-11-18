"""Step 2 feature library (docs/MARKET_STATE_MODEL_PLAN_20261116.md section 5, groups C1-C6; methods docs/MSM_METHODS_REFERENCE_20261116.md). ONE implementation for research and (later) live.
Every input uses only data strictly before the decision time t: minute bars whose minute CLOSED by t (start + 60 <= t), ticks with sec < t, prior sessions, and calendar facts known in advance. Reads no outcome.
Distances are in 'sigma-60 units': points / (price x sigma_t x sqrt(60)) with sigma_t the EWMA (span from scratch/msm/events/params.json) of 1-minute log returns at t.
Not included (stated): dayState.js / rotation legs (JavaScript; re-implementing them here would break hr-022), depth (C7, forward-only add-on).
Usage: scratch/.venv/bin/python scripts/msm/features2.py [--workers 8] -> scratch/msm/features/step2_rth.parquet"""
import os, sys, json, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
ROOT = store.ROOT; RA, RB = store.RTH_OPEN_S, store.RTH_CLOSE_S; TICK = 0.25
GROUPS = {
    'C1_price': ['p_r5', 'p_r30', 'p_r120', 'p_pos1', 'p_pos5', 'p_pos20', 'p_eff30', 'p_eff120'],
    'C2_vol': ['v_sigfast_ratio', 'v_garch', 'v_pace30'],
    'C3_flow': ['f_imb1', 'f_imb5', 'f_imb30', 'f_vpin', 'f_kyle30', 'f_kyle120', 'f_absorb30', 'f_hawkes10', 'f_hawkes60'],
    'C4_struct': ['s_pdh', 's_pdl', 's_pdc', 's_pvah', 's_pval', 's_ppoc', 's_onh', 's_onl', 's_or5h', 's_or5l', 's_ibh', 's_ibl', 's_vwap', 's_pwh', 's_pwl', 's_touched', 's_on_pos', 's_on_imb', 's_open_vs_va'],
    'C5_clock': ['n_to_next', 'n_since_last', 'n_fomc_day'],
    'C6_es': ['e_r5', 'e_r30', 'e_div5', 'e_div30', 'e_div30s', 'e_imb30'],
}
ALL = [c for g in GROUPS.values() for c in g]
SF_COLS = ['f_kyle30_sf', 'f_kyle120_sf']


def daily_table(mn):
    """Per trade date: RTH high / low / close / volume / open, Globex (pre-09:30) high / low / buy / sell / volume, VWAP not needed here. From the minute layer."""
    rows = []
    for d, g in mn.groupby('date', sort=True):
        r = g[(g.sec >= RA) & (g.sec < RB)]; o = g[g.sec < RA]
        rows.append(dict(date=d, rth_h=r.h.max() if len(r) else np.nan, rth_l=r.l.min() if len(r) else np.nan, rth_c=r.c.iloc[-1] if len(r) else np.nan, rth_v=r.v.sum(), code=g.code.iloc[0],
                         on_h=o.h.max() if len(o) else np.nan, on_l=o.l.min() if len(o) else np.nan, on_buy=o.buy.sum(), on_sell=o.sell.sum(), on_v=o.v.sum()))
    return pd.DataFrame(rows).set_index('date')


def hawkes(ts, t, tau):
    """Exponentially decayed count of trades strictly before t (ts sorted ascending; prints older than 10 tau contribute < 5e-5 each and are ignored)."""
    i1 = np.searchsorted(ts, t, side='left'); i0 = np.searchsorted(ts, t - 10 * tau, side='left'); w = ts[i0:i1]; return float(np.exp(-(t - w) / tau).sum())


def vpin(sec, size, side, t, bucket_v, n=50):
    """VPIN with exact aggressor signs (methods section 7): equal-volume buckets of bucket_v contracts walking BACK from t; mean |buy - sell| / bucket_v over the last n complete buckets."""
    m = sec < t; sz = size[m][::-1].astype(float); sd = side[m][::-1]
    cum = np.cumsum(sz); need = bucket_v * n
    if len(cum) == 0 or cum[-1] < need: return np.nan
    k = np.searchsorted(cum, need) + 1; sz, sd, cum = sz[:k], sd[:k], cum[:k]
    b = np.minimum((cum - 1e-9) // bucket_v, n - 1).astype(int)        # bucket index of each trade (a trade straddling a boundary is assigned to the bucket of its last contract; documented approximation)
    imb = np.zeros(n); np.add.at(imb, b, sd * sz)
    return float(np.mean(np.abs(imb)) / bucket_v)


def kyle(mb, t, minutes):
    w = mb[(mb.sec + 60 <= t) & (mb.sec >= t - 60 * minutes)]
    if len(w) < 10: return np.nan
    x = (w.buy - w.sell).values.astype(float); y = (w.c - w.o).values.astype(float)
    if np.var(x) <= 0: return np.nan
    return float(np.cov(x, y, bias=True)[0, 1] / np.var(x) * 100)      # points per 100 signed contracts


def session_rows(args):
    """All step-2 inputs for one trade date's events. args = (d, events [(t, price, sigma)], ctx) with ctx the prior-session facts for d (built in main, causal)."""
    d, evs, ctx = args
    s = store.load_session(d); es = store.load_session(d, 'ES')
    if s is None or len(s) == 0: return []
    mb = store.minute_bars(s).reset_index(); emb = store.minute_bars(es).reset_index() if es is not None and len(es) else None
    sec, px, sz, sd = s.sec.values, s.price.values, s['size'].values, s.side.values
    # VPIN rolls ACROSS sessions (50 buckets = about one session of volume, Easley et al. 2012): prepend the previous trade date's session when it is the same contract
    ps = store.load_session(ctx['prev_date']) if ctx.get('prev_date') else None
    if ps is not None and len(ps) and ps.attrs.get('code') == s.attrs.get('code'):
        vsec = np.r_[ps.sec.values - 86400.0 * ctx['prev_gap_days'], sec]; vsz = np.r_[ps['size'].values, sz]; vsd = np.r_[ps.side.values, sd]
    else: vsec, vsz, vsd = sec, sz, sd
    ends = ctx['bars']                                              # 500V bar (end, duration) of this session from the research bar files (same rule as barbuilder, parity 643/646 dates); only ends < t are used
    sfast = ctx['sfast']; esig = ctx['esig']                       # continuous cross-session EWMA (NQ span 5, ES span = the frozen span) on the full minute grid, built in main (Hydrogen: no in-session seed, no gaps)
    rth = mb[(mb.sec >= RA) & (mb.sec < RB)]; ovn = mb[mb.sec < RA]
    on_h, on_l = (ovn.h.max(), ovn.l.min()) if len(ovn) else (np.nan, np.nan)
    on_v = ovn.v.sum(); on_imb = float((ovn.buy.sum() - ovn.sell.sum()) / on_v) if on_v > 0 else 0.0
    out = []
    for t, price, sigma in evs:
        U = price * sigma * np.sqrt(60); dist = lambda L: float((L - price) / U) if L is not None and np.isfinite(L) else np.nan
        us = mb[mb.sec + 60 <= t]; ur = us[us.sec >= RA]; open930 = ur.o.iloc[0] if len(ur) else np.nan
        def ret(n):
            c0 = us[us.sec <= t - 60 * n - 60].c
            return float(np.log(price / c0.iloc[-1]) / (sigma * np.sqrt(n))) if len(c0) and sigma > 0 else np.nan
        def eff(n):
            w = us[us.sec >= t - 60 * n]
            if len(w) < 2: return np.nan
            path = np.abs(np.diff(np.r_[w.o.iloc[0], w.c.values])).sum(); return float(abs(w.c.iloc[-1] - w.o.iloc[0]) / path) if path > 0 else 0.0
        def imb(n):
            w = us[us.sec >= t - 60 * n]; v = w.v.sum(); return float((w.buy.sum() - w.sell.sum()) / v) if v > 0 else 0.0
        hi_today, lo_today = (ur.h.max(), ur.l.min()) if len(ur) else (price, price)
        pos = lambda H, L: float((price - L) / (H - L)) if H > L else np.nan
        w30 = us[us.sec >= t - 1800]; rng30 = max(w30.h.max() - w30.l.min(), TICK) if len(w30) else TICK
        absorb = float(np.log(w30.v.sum() / rng30 + 1) - ctx['absorb_ref'].get(int(t), np.nan))
        pace_now = ends[(ends[:, 0] < t) & (ends[:, 0] >= t - 1800), 1] if len(ends) else np.array([])
        pace = float(np.log(max(np.median(pace_now), 1e-3) / max(ctx['pace_ref'][int(t)], 1e-3))) if len(pace_now) and ctx['pace_ref'].get(int(t)) else np.nan
        h10, h60, h300 = (hawkes(sec, t, tau) for tau in (10, 60, 300))
        or5 = ur[ur.sec < RA + 300]; ib = ur[ur.sec < RA + 3600]
        touched = sum(1 for L in (ctx['pdh'], ctx['pdl'], on_h, on_l, ctx['pvah'], ctx['pval']) if L is not None and np.isfinite(L) and lo_today <= L <= hi_today)
        tmin = t / 60; nxt = [m - tmin for m in ctx['news_min'] if m >= tmin]; prv = [tmin - m for m in ctx['news_min'] if m < tmin]
        k30 = kyle(mb, t, 30); k120 = kyle(mb, t, 120)
        dv20 = ctx.get('dv20', np.nan)
        sf_mult = (dv20 / 390.0) / 100.0 / U if (np.isfinite(dv20) and U > 0) else np.nan
        row = dict(date=d, dec_sec=t,
                   p_r5=ret(5), p_r30=ret(30), p_r120=ret(120), p_pos1=pos(max(ctx['h1'], hi_today), min(ctx['l1'], lo_today)), p_pos5=pos(max(ctx['h5'], hi_today), min(ctx['l5'], lo_today)),
                   p_pos20=pos(max(ctx['h20'], hi_today), min(ctx['l20'], lo_today)), p_eff30=eff(30), p_eff120=eff(120),
                   v_sigfast_ratio=float(np.log(sfast[int(t - 60)] / sigma)) if int(t - 60) in sfast and sigma > 0 else np.nan, v_garch=ctx['garch'], v_pace30=pace,
                   f_imb1=imb(1), f_imb5=imb(5), f_imb30=imb(30), f_vpin=vpin(vsec, vsz, vsd, t, ctx['bucket_v']), f_kyle30=k30, f_kyle120=k120,
                   f_kyle30_sf=k30 * sf_mult, f_kyle120_sf=k120 * sf_mult, f_absorb30=absorb,
                   f_hawkes10=float(np.log((h10 + 1) / (h300 / 30 + 1))), f_hawkes60=float(np.log((h60 + 1) / (h300 / 5 + 1))),
                   s_pdh=dist(ctx['pdh']), s_pdl=dist(ctx['pdl']), s_pdc=dist(ctx['pdc']), s_pvah=dist(ctx['pvah']), s_pval=dist(ctx['pval']), s_ppoc=dist(ctx['ppoc']), s_onh=dist(on_h), s_onl=dist(on_l),
                   s_or5h=dist(or5.h.max()) if t >= RA + 300 and len(or5) else np.nan, s_or5l=dist(or5.l.min()) if t >= RA + 300 and len(or5) else np.nan,
                   s_ibh=dist(ib.h.max()) if t >= RA + 3600 and len(ib) else np.nan, s_ibl=dist(ib.l.min()) if t >= RA + 3600 and len(ib) else np.nan,
                   s_vwap=dist(float((ur.c * ur.v).sum() / ur.v.sum())) if len(ur) and ur.v.sum() > 0 else np.nan, s_pwh=dist(ctx['pwh']), s_pwl=dist(ctx['pwl']), s_touched=touched,
                   s_on_pos=float((open930 - (on_h + on_l) / 2) / (on_h - on_l)) if np.isfinite(open930) and on_h > on_l else np.nan, s_on_imb=on_imb,
                   s_open_vs_va=(1 if open930 > ctx['pvah'] else -1 if open930 < ctx['pval'] else 0) if np.isfinite(open930) and ctx['pvah'] is not None and np.isfinite(ctx['pvah']) else np.nan,
                   n_to_next=min(nxt) if nxt else 600.0, n_since_last=min(prv) if prv else 600.0, n_fomc_day=ctx['fomc'])
        if emb is not None and int(t - 60) in esig and len(emb[emb.sec + 60 <= t]):
            eus = emb[emb.sec + 60 <= t]; ep = eus.c.iloc[-1]; es_sig = esig[int(t - 60)]
            def eret(n):
                c0 = eus[eus.sec <= t - 60 * n - 60].c
                return float(np.log(ep / c0.iloc[-1]) / (es_sig * np.sqrt(n))) if len(c0) and es_sig > 0 else np.nan
            ew = eus[eus.sec >= t - 1800]; ev = ew.v.sum()
            et, epx = es.sec.values, es.price.values
            def r30s(tt, pp, sg):
                a = pp[(tt < t)]; b = pp[(tt < t - 30)]
                return float(np.log(a[-1] / b[-1]) / (sg * np.sqrt(0.5))) if len(a) and len(b) and sg > 0 else np.nan
            row.update(e_r5=eret(5), e_r30=eret(30), e_imb30=float((ew.buy.sum() - ew.sell.sum()) / ev) if ev > 0 else 0.0)
            row.update(e_div5=row['p_r5'] - row['e_r5'], e_div30=row['p_r30'] - row['e_r30'], e_div30s=r30s(sec, px, sigma) - r30s(et, epx, es_sig))
        out.append(row)
    return out


VB_DIR = os.path.join(ROOT, 'scratch', 'volbars500_full_20261028')


def bar_ends(d):
    """(end, duration) of the session's COMPLETE 500V bars: from the research files (explore) or, where no file exists (sealed / forward), built from the msm tick store with the ONE bar rule
    (scripts/amt_tell_live/barbuilder.py SessionBars, overflow split; parity with the files 643/646 dates)."""
    f = os.path.join(VB_DIR, d + '.bars.tsv')
    if not os.path.exists(f):
        live = (d, 'NQ') in store.LIVE                                   # today's growing live session: never cached
        key = None
        if not live:                                                     # a completed session's bars never change: cache them, keyed by the tick files they come from (a repaired day rebuilds)
            prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
            fs_ = [os.path.join(store.TICKS, 'NQ', x + '.parquet') for x in (prev, d)]
            key = '_'.join(f'{os.path.getsize(x)}-{int(os.path.getmtime(x))}' if os.path.exists(x) else 'none' for x in fs_)
            cf = os.path.join(ROOT, 'scratch', 'msm', 'bars500_cache', f'{d}_{key}.npy')
            if os.path.exists(cf): return np.load(cf)
        sys.path.insert(0, os.path.join(HERE, '..', 'amt_tell_live')); from barbuilder import SessionBars
        s = store.load_session(d)
        if s is None or not len(s): return np.zeros((0, 2))
        sb = SessionBars('split'); SIDE = {1: 'BUY', -1: 'SELL', 0: 'UNKNOWN'}
        for a, p_, z, q in zip(s.sec.values, s.price.values, s['size'].values, s.side.values): sb.feed(float(a), float(p_), int(z), SIDE[int(q)])
        out = np.array([(b['end'], b['end'] - b['start']) for b in sb.done]) if sb.done else np.zeros((0, 2))
        if not live:
            os.makedirs(os.path.dirname(cf), exist_ok=True); store.atomic_write(cf, lambda t: np.save(open(t, 'wb'), out))
        return out
    b = pd.read_csv(f, sep='\t', header=None); b = b[b[11] == 1]
    return np.c_[b[2].values, (b[2] - b[1]).values]


_REFS_FN = None


def _refs_worker(d):
    return _REFS_FN(d)


def build_step2(ev=None, workers=2, era_to=None, mn_extra=None, es_extra=None, mn_df=None, esm_df=None):
    """The step-2 library for the events `ev` (date, dec_sec, kind, sigma, close; default: the tagged events file). Callable by research and by fire-time / live scoring (one implementation)."""
    TAG = os.environ.get('MSM_TAG', ''); ERA_TO = era_to or os.environ.get('MSM_ERA_TO', '2025-05-16')
    sys.path.insert(0, os.path.join(ROOT, 'scripts')); from ml_meta_labeling.db import get_connection
    params = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
    mn = mn_df if mn_df is not None else pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date <= ERA_TO]      # mn_df / esm_df: the live sidecar passes a recent window
    if mn_extra is not None: mn = pd.concat([mn[~mn.date.isin(set(mn_extra.date))], mn_extra], ignore_index=True)      # live: today's minute bars from the sidecar
    if ev is None: ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{TAG}.parquet'))
    dt = daily_table(mn); dates = list(dt.index)
    c = get_connection(); cur = c.cursor()
    cur.execute("SELECT trade_date::text, vah, val, poc FROM developing_value_log ORDER BY trade_date"); va = [(r[0], float(r[1]), float(r[2]), float(r[3])) for r in cur.fetchall() if r[1] is not None]
    cur.execute("SELECT signal_name, (notes::jsonb->>'scale')::float FROM performance_audit WHERE signal_type = 'GARCH_VOL_SCALE' AND signal_name ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' ORDER BY signal_name"); garch = cur.fetchall()   # date-named rows only (not 'LATEST'); row d uses returns strictly before d
    cur.execute("SELECT event_date::text, event_type, event_time_et FROM event_calendar WHERE event_time_et IS NOT NULL AND event_type IN ('CPI','NFP','FOMC_DECISION')"); news = cur.fetchall(); c.close()
    grid = np.arange(RA + 60, RB + 60, 60)                                       # decision times = minute closes in RTH
    import events as EV
    def sig_after(df_, span):
        lam = 1 - 2 / (span + 1); out = {}
        for d_, g_, c_, r_, s_ in EV.sigma_series(EV.build_all(df_), span): out[d_] = {int(k): float(np.sqrt(lam * a * a + (1 - lam) * b * b)) for k, a, b in zip(g_, s_, r_)}
        return out
    SF = sig_after(mn, 5); esm = esm_df if esm_df is not None else pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'ES_minutes.parquet')); esm = esm[esm.date <= ERA_TO]; esm = esm if es_extra is None else pd.concat([esm[~esm.date.isin(set(es_extra.date))], es_extra], ignore_index=True); ES_SIG = sig_after(esm, params['span'])
    def refs(d):
        g = mn[mn.date == d].set_index('sec'); a = {}; p = {}; be = bar_ends(d)
        for t in grid:
            w = g[(g.index >= t - 1800) & (g.index + 60 <= t)]
            if len(w): a[int(t)] = float(np.log(w.v.sum() / max(w.h.max() - w.l.min(), TICK) + 1))
            q = be[(be[:, 0] < t) & (be[:, 0] >= t - 1800), 1] if len(be) else []
            if len(q): p[int(t)] = float(np.median(q))
        return d, a, p, be
    global _REFS_FN; _REFS_FN = refs                                # module-level trampoline: a nested function cannot be pickled for the pool (workers fork and inherit it)
    evdates = set(ev.date); need = set()
    for i, d in enumerate(dates):                                   # only the sessions an event date needs (its prior 20 + itself): identical results, and fast for one live date
        if d in evdates: need.update(dates[max(0, i - 20):i + 1])
    need = [d for d in dates if d in need]
    if workers > 1:
        with Pool(workers) as pool: R = {d: (a, p, be) for d, a, p, be in pool.imap(_refs_worker, need)}
    else: R = {d: (a, p, be) for d, a, p, be in map(refs, need)}
    jobs = []; evd = {d: g for d, g in ev.groupby('date')}
    for i, d in enumerate(dates):
        if d not in evd or i < 22: continue
        prev = dates[max(0, i - 20):i]; P = dt.loc[dates[:i]]; code = dt.code.iloc[i]
        same = lambda xs: bool(len(xs) and (dt.loc[list(xs)].code == code).all())      # multi-session LEVELS are only valid inside one contract (no back-adjustment): NaN across a roll
        wk = pd.Timestamp(d).to_period('W-SUN'); pw = P[[pd.Timestamp(x).to_period('W-SUN') == wk - 1 for x in P.index]]
        vprev = [x for x in va if x[0] < d]; gprev = [x for x in garch if x[0] <= d]
        absorb_ref = {t: np.mean([R[x][0][t] for x in prev if t in R[x][0]]) for t in grid if any(t in R[x][0] for x in prev)}
        pace_ref = {t: np.mean([R[x][1][t] for x in prev if t in R[x][1]]) for t in grid if any(t in R[x][1] for x in prev)}
        nm = [((int(h[:2]) * 60 + int(h[3:])) + 360) for (ed, et_, h) in news if ed == d]
        tot_v = [mn[mn.date == x].v.sum() for x in prev]
        h5, l5 = (P.rth_h.iloc[-5:].max(), P.rth_l.iloc[-5:].min()) if same(P.index[-5:]) else (np.nan, np.nan); h20, l20 = (P.rth_h.iloc[-20:].max(), P.rth_l.iloc[-20:].min()) if same(P.index[-20:]) else (np.nan, np.nan)
        if not same(pw.index): pw = pw.iloc[0:0]
        ctx = dict(span=params['span'], sfast=SF.get(d, {}), esig=ES_SIG.get(d, {}), h1=P.rth_h.iloc[-1], l1=P.rth_l.iloc[-1], h5=h5, l5=l5, h20=h20, l20=l20,
                   pdh=P.rth_h.iloc[-1], pdl=P.rth_l.iloc[-1], pdc=P.rth_c.iloc[-1], pvah=vprev[-1][1] if vprev else None, pval=vprev[-1][2] if vprev else None, ppoc=vprev[-1][3] if vprev else None,
                   pwh=pw.rth_h.max() if len(pw) else np.nan, pwl=pw.rth_l.min() if len(pw) else np.nan, garch=float(np.log(gprev[-1][1])) if gprev and gprev[-1][1] else np.nan,
                   bucket_v=float(np.mean(tot_v)) / 50.0, dv20=float(P.rth_v.iloc[-20:].mean()), prev_date=dates[i - 1], prev_gap_days=(pd.Timestamp(d) - pd.Timestamp(dates[i - 1])).days, absorb_ref=absorb_ref, pace_ref=pace_ref, bars=R[d][2], news_min=nm, fomc=int(any(ed == d and et_ == 'FOMC_DECISION' for ed, et_, h in news)))
        g = evd[d]; jobs.append((d, list(zip(g.dec_sec.astype(float), g.close.astype(float), g.sigma.astype(float))), ctx))
    if workers > 1:
        with Pool(workers) as pool: rows = [r for rr in pool.imap(session_rows, jobs) for r in rr]
    else: rows = [r for rr in map(session_rows, jobs) for r in rr]
    return pd.DataFrame(rows).drop_duplicates(['date', 'dec_sec'])



def build_kyle_sf_sidecar(tag='', era_to=None):
    """Build scale-free kyle sidecar parquet (date, dec_sec, f_kyle30_sf, f_kyle120_sf) from existing step2_rth{tag}, events_rth{tag}, and NQ_minutes without modifying step2_rth{tag}."""
    s2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_rth{tag}.parquet'), columns=['date', 'dec_sec', 'f_kyle30', 'f_kyle120'])
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{tag}.parquet'), columns=['date', 'dec_sec', 'close', 'sigma']).drop_duplicates(['date', 'dec_sec'])
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    if era_to: mn = mn[mn.date <= era_to]
    dt = daily_table(mn)
    dv20 = dt['rth_v'].shift(1).rolling(20, min_periods=20).mean()
    m = s2.merge(ev, on=['date', 'dec_sec'], how='left')
    m['dv20'] = m['date'].map(dv20)
    U = m['close'].astype(float) * m['sigma'].astype(float) * np.sqrt(60)
    mult = (m['dv20'].astype(float) / 390.0) / 100.0 / U.where(U > 0)
    out = pd.DataFrame({
        'date': m['date'].values,
        'dec_sec': m['dec_sec'].values,
        'f_kyle30_sf': (m['f_kyle30'].astype(float) * mult).values,
        'f_kyle120_sf': (m['f_kyle120'].astype(float) * mult).values,
    }).drop_duplicates(['date', 'dec_sec'])
    fn = os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_sf_rth{tag}.parquet')
    store.atomic_write(fn, lambda t: out.to_parquet(t))
    return out, fn


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--workers', type=int, default=8); ap.add_argument('--sf-sidecar', action='store_true'); ap.add_argument('--tag', default=None); ap.add_argument('--era-to', default=None); A = ap.parse_args()
    TAG = A.tag if A.tag is not None else os.environ.get('MSM_TAG', '')
    if A.sf_sidecar:
        out, fn = build_kyle_sf_sidecar(tag=TAG, era_to=A.era_to or os.environ.get('MSM_ERA_TO'))
        print('rows', len(out), 'dates', out.date.nunique(), '->', fn); print('missing share:'); print(out[SF_COLS].isna().mean().round(3).to_string())
    else:
        out = build_step2(workers=A.workers); os.makedirs(os.path.join(ROOT, 'scratch', 'msm', 'features'), exist_ok=True)
        store.atomic_write(os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_rth{TAG}.parquet'), lambda t: out.to_parquet(t))
        print('rows', len(out), 'dates', out.date.nunique()); print('missing share by input:'); print(out[ALL].isna().mean().round(3).to_string())
