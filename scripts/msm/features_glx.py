"""Globex C1-C6 inputs for D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md sections 3 and 5). OUTCOME-BLIND.
features2.session_rows is RTH-shaped and NOT causal for a Globex decision (its overnight high / low and imbalance span
the whole night), so this module builds the Globex versions with every in-session quantity computed only from minute
bars that CLOSED by the decision (bar.sec + 60 <= t, cv-118) and ticks strictly before t. The flow helpers are the
features2 functions themselves (hawkes, vpin, kyle; hr-022); prior-session facts (prior RTH H / L / C, prior value area,
prior week, 5 / 20-day ranges, GARCH row, news minutes) follow build_step2's conventions and are all known before the
18:00 open. Not built for Globex (stated): absorption and 500V pace (they need per-time-of-day references), OR5 / IB.
Usage: scratch/.venv/bin/python scripts/msm/features_glx.py [--tag ''] [--workers 4]
       -> scratch/msm/features/dir_glx{tag}.parquet"""
import argparse
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import events as EV  # noqa: E402
import features2 as F2  # noqa: E402
import store  # noqa: E402

ROOT = store.ROOT
ERA_TO = {'': '2025-05-16', '_sealed': '2026-06-14', '_fwd': '2026-11-16'}
LONDON_S = 8 * 3600   # 02:00 ET = 8 h after the 18:00 open


def sig_after(df_, span):
    """Per session {minute start sec: EWMA sigma including that minute's return} (build_step2's sig_after)."""
    lam = 1 - 2 / (span + 1)
    out = {}
    for d_, g_, c_, r_, s_ in EV.sigma_series(EV.build_all(df_), span):
        out[d_] = {int(k): float(np.sqrt(lam * a * a + (1 - lam) * b * b)) for k, a, b in zip(g_, s_, r_)}
    return out


def rows_for(args):
    d, evs, ctx = args
    s = store.load_session(d)
    if s is None or len(s) == 0 or s.attrs.get('evening_missing'):
        return []
    es = store.load_session(d, 'ES')
    mb = store.minute_bars(s).reset_index()
    emb = store.minute_bars(es).reset_index() if es is not None and len(es) else None
    sec, sz, sd = s.sec.values, s['size'].values, s.side.values
    ps = store.load_session(ctx['prev_date']) if ctx.get('prev_date') else None
    if ps is not None and len(ps) and ps.attrs.get('code') == s.attrs.get('code'):
        vsec = np.r_[ps.sec.values - 86400.0 * ctx['prev_gap_days'], sec]
        vsz, vsd = np.r_[ps['size'].values, sz], np.r_[ps.side.values, sd]
    else:
        vsec, vsz, vsd = sec, sz, sd
    sfast, esig = ctx['sfast'], ctx['esig']
    out = []
    for t, price, sigma in evs:
        U = price * sigma * np.sqrt(60)
        dist = lambda L: float((L - price) / U) if L is not None and np.isfinite(L) and U > 0 else np.nan
        us = mb[mb.sec + 60 <= t]
        if not len(us):
            continue
        oh, ol = float(us.h.max()), float(us.l.min())

        def ret(n):
            c0 = us[us.sec <= t - 60 * n - 60].c
            return float(np.log(price / c0.iloc[-1]) / (sigma * np.sqrt(n))) if len(c0) and sigma > 0 else np.nan

        def eff(n):
            w = us[us.sec >= t - 60 * n]
            if len(w) < 2:
                return np.nan
            path = np.abs(np.diff(np.r_[w.o.iloc[0], w.c.values])).sum()
            return float(abs(w.c.iloc[-1] - w.o.iloc[0]) / path) if path > 0 else 0.0

        def imb(n):
            w = us[us.sec >= t - 60 * n]
            v = w.v.sum()
            return float((w.buy.sum() - w.sell.sum()) / v) if v > 0 else 0.0

        pos = lambda H, L: float((price - L) / (H - L)) if np.isfinite(H) and np.isfinite(L) and H > L else np.nan
        h10, h60, h300 = (F2.hawkes(sec, t, tau) for tau in (10, 60, 300))
        k30, k120 = F2.kyle(mb, t, 30), F2.kyle(mb, t, 120)
        dv20 = ctx.get('dv20', np.nan)
        sf_mult = (dv20 / 390.0) / 100.0 / U if (np.isfinite(dv20) and U > 0) else np.nan
        vw = float((us.c * us.v).sum() / us.v.sum()) if us.v.sum() > 0 else np.nan
        lv = [ctx['pdh'], ctx['pdl'], ctx['pdc'], ctx['pvah'], ctx['pval'], ctx['ppoc']]
        touched = sum(1 for L in lv if L is not None and np.isfinite(L) and ol <= L <= oh)
        tmin = t / 60
        nxt = [m - tmin for m in ctx['news_min'] if m >= tmin]
        prv = [tmin - m for m in ctx['news_min'] if m < tmin]
        adr = ctx.get('adr20', np.nan)
        row = dict(date=d, dec_sec=t,
                   p_r5=ret(5), p_r30=ret(30), p_r120=ret(120),
                   p_pos1=pos(max(ctx['h1'], oh), min(ctx['l1'], ol)), p_pos5=pos(max(ctx['h5'], oh), min(ctx['l5'], ol)),
                   p_pos20=pos(max(ctx['h20'], oh), min(ctx['l20'], ol)), p_poson=pos(oh, ol), p_eff30=eff(30), p_eff120=eff(120),
                   v_sigfast_ratio=float(np.log(sfast[int(t - 60)] / sigma)) if int(t - 60) in sfast and sigma > 0 else np.nan,
                   v_garch=ctx['garch'], v_onrng_adr=float((oh - ol) / adr) if np.isfinite(adr) and adr > 0 else np.nan,
                   f_imb1=imb(1), f_imb5=imb(5), f_imb30=imb(30), f_vpin=F2.vpin(vsec, vsz, vsd, t, ctx['bucket_v']),
                   f_kyle30_sf=k30 * sf_mult if k30 == k30 else np.nan, f_kyle120_sf=k120 * sf_mult if k120 == k120 else np.nan,
                   f_hawkes10=float(np.log((h10 + 1) / (h300 / 30 + 1))), f_hawkes60=float(np.log((h60 + 1) / (h300 / 5 + 1))),
                   s_pdh=dist(ctx['pdh']), s_pdl=dist(ctx['pdl']), s_pdc=dist(ctx['pdc']), s_pvah=dist(ctx['pvah']), s_pval=dist(ctx['pval']),
                   s_ppoc=dist(ctx['ppoc']), s_onh=dist(oh), s_onl=dist(ol), s_onvwap=dist(vw), s_pwh=dist(ctx['pwh']), s_pwl=dist(ctx['pwl']),
                   s_touched=touched, g_london=1 if t >= LONDON_S else 0, g_min=float(tmin),
                   n_to_next=min(nxt) if nxt else 900.0, n_since_last=min(prv) if prv else 900.0, n_fomc_day=ctx['fomc'])
        if emb is not None and int(t - 60) in esig:
            eus = emb[emb.sec + 60 <= t]
            if len(eus):
                ep, es_sig = eus.c.iloc[-1], esig[int(t - 60)]

                def eret(n):
                    c0 = eus[eus.sec <= t - 60 * n - 60].c
                    return float(np.log(ep / c0.iloc[-1]) / (es_sig * np.sqrt(n))) if len(c0) and es_sig > 0 else np.nan

                ew = eus[eus.sec >= t - 1800]
                evv = ew.v.sum()
                row.update(e_r5=eret(5), e_r30=eret(30), e_imb30=float((ew.buy.sum() - ew.sell.sum()) / evv) if evv > 0 else 0.0)
                row.update(e_div5=row['p_r5'] - row['e_r5'], e_div30=row['p_r30'] - row['e_r30'])
        out.append(row)
    return out


def build(tag='', workers=4):
    jobs = build_jobs(tag)
    if workers > 1:
        with Pool(workers) as pool:
            rows = [r for rr in pool.imap(rows_for, jobs) for r in rr]
    else:
        rows = [r for rr in map(rows_for, jobs) for r in rr]
    return pd.DataFrame(rows).drop_duplicates(['date', 'dec_sec'])


def build_jobs(tag=''):
    """[(date, [(t, close, sigma)], ctx)] for every usable Globex session; ctx holds only facts known before 18:00."""
    era_to = ERA_TO[tag]
    from ml_meta_labeling.db import get_connection
    params = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    mn = mn[mn.date <= era_to]
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_glx{tag}.parquet'))
    ev = ev[~ev.evening_missing & ~ev.roll_session]
    dt = F2.daily_table(mn)
    dates = list(dt.index)
    c = get_connection()
    cur = c.cursor()
    cur.execute("SELECT trade_date::text, vah, val, poc FROM developing_value_log ORDER BY trade_date")
    va = [(r[0], float(r[1]), float(r[2]), float(r[3])) for r in cur.fetchall() if r[1] is not None]
    cur.execute("SELECT signal_name, (notes::jsonb->>'scale')::float FROM performance_audit WHERE signal_type = 'GARCH_VOL_SCALE' "
                "AND signal_name ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' ORDER BY signal_name")
    garch = cur.fetchall()
    cur.execute("SELECT event_date::text, event_type, event_time_et FROM event_calendar WHERE event_time_et IS NOT NULL "
                "AND event_type IN ('CPI','NFP','FOMC_DECISION')")
    news = cur.fetchall()
    c.close()
    SF = sig_after(mn, 5)
    esm = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'ES_minutes.parquet'))
    ES_SIG = sig_after(esm[esm.date <= era_to], params['span'])
    evd = {d: g for d, g in ev.groupby('date')}
    jobs = []
    for i, d in enumerate(dates):
        if d not in evd or i < 22:
            continue
        P = dt.loc[dates[:i]]
        code = dt.code.iloc[i]
        same = lambda xs: bool(len(xs) and (dt.loc[list(xs)].code == code).all())
        wk = pd.Timestamp(d).to_period('W-SUN')
        pw = P[[pd.Timestamp(x).to_period('W-SUN') == wk - 1 for x in P.index]]
        if not same(pw.index):
            pw = pw.iloc[0:0]
        vprev = [x for x in va if x[0] < d]
        gprev = [x for x in garch if x[0] < d]    # Globex: row d is written live only at 20:20 ET (cron 20 20 * * 1-5), after part of the night; use the prior row (Opus review SF-1, cv-031)
        prev = dates[max(0, i - 20):i]
        tot_v = [mn[mn.date == x].v.sum() for x in prev]
        h5, l5 = (P.rth_h.iloc[-5:].max(), P.rth_l.iloc[-5:].min()) if same(P.index[-5:]) else (np.nan, np.nan)
        h20, l20 = (P.rth_h.iloc[-20:].max(), P.rth_l.iloc[-20:].min()) if same(P.index[-20:]) else (np.nan, np.nan)
        prior_same = same(P.index[-1:])
        nm = [((int(h[:2]) * 60 + int(h[3:])) + 360) for (ed, et_, h) in news if ed == d]
        ctx = dict(sfast=SF.get(d, {}), esig=ES_SIG.get(d, {}),
                   h1=P.rth_h.iloc[-1] if prior_same else np.nan, l1=P.rth_l.iloc[-1] if prior_same else np.nan, h5=h5, l5=l5, h20=h20, l20=l20,
                   pdh=P.rth_h.iloc[-1] if prior_same else np.nan, pdl=P.rth_l.iloc[-1] if prior_same else np.nan,
                   pdc=P.rth_c.iloc[-1] if prior_same else np.nan,
                   pvah=vprev[-1][1] if vprev and prior_same else None, pval=vprev[-1][2] if vprev and prior_same else None,
                   ppoc=vprev[-1][3] if vprev and prior_same else None,
                   pwh=pw.rth_h.max() if len(pw) else np.nan, pwl=pw.rth_l.min() if len(pw) else np.nan,
                   garch=float(np.log(gprev[-1][1])) if gprev and gprev[-1][1] else np.nan,
                   bucket_v=float(np.mean(tot_v)) / 50.0, dv20=float(P.rth_v.iloc[-20:].mean()),
                   adr20=float((P.rth_h - P.rth_l).iloc[-20:].mean()),
                   prev_date=dates[i - 1], prev_gap_days=(pd.Timestamp(d) - pd.Timestamp(dates[i - 1])).days, news_min=nm,
                   fomc=int(any(ed == d and et_ == 'FOMC_DECISION' for ed, et_, h in news)))
        g = evd[d]
        jobs.append((d, list(zip(g.dec_sec.astype(float), g.close.astype(float), g.sigma.astype(float))), ctx))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default='', choices=list(ERA_TO))
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    out = build(a.tag, a.workers)
    p = os.path.join(ROOT, 'scratch', 'msm', 'features', f'dir_glx{a.tag}.parquet')
    store.atomic_write(p, lambda tmp: out.to_parquet(tmp, index=False))
    print(f'{len(out)} rows, {out.date.nunique()} sessions -> {p}')
    print(out.drop(columns=['date', 'dec_sec']).describe().T[['count', 'mean', 'std', 'min', 'max']].round(3).to_string())


if __name__ == '__main__':
    main()
