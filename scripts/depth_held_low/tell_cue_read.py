"""Cue explore read, two triggers (prereg docs/DEPTH_HELD_LOW_TELL_CUE_PREREG_20261130.md): the live tell (V1 split) and
the LONG liquidity pull (VACUUM_EXP_LONG taken onsets; user 2026-11-30). Counted mode logs the ledger look FIRST
(hr-023), then reads prices after the tell's entry. --dry draws a random-walk market move per fire (no price after the entry
is read, no look) to check the path and state the resolution. Every arm uses the SAME market move m per fire (paired):
outcome under side s = s x m.
Usage: scratch/.venv/bin/python scripts/depth_held_low/tell_cue_read.py [--dry] [--seed 1] [--parity]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import explore_read as X  # noqa: E402  (rolling reference rule, block bootstrap, book arrays, shifted-book G)

PREREG = 'docs/DEPTH_HELD_LOW_TELL_CUE_PREREG_20261130.md'
D0, D1 = '2026-06-15', '2026-11-17'
LOOKBACK = 3600
NB, NPLAC, SEED = 5000, 1000, 642
Q_LO, Q_HI = 1.25, 98.75          # Bonferroni over the two triggers: 97.5 percent CIs
RTH0, RTH1 = X.RTH0, X.RTH1


def g_flags(H):
    """1 if a hold's G >= the median of the same side's G over the prior 20 sessions (>= 10 sessions), 0 below, NaN warm-up."""
    out = pd.Series(np.nan, index=H.index)
    for side, g in H.groupby('side'):
        days = sorted(g.date.unique())
        by = {d: g.loc[g.date == d, 'G'].to_numpy() for d in days}
        for k, d in enumerate(days):
            if k < X.MIN_REF:
                continue
            ref = np.concatenate([by[x] for x in days[max(0, k - X.N_REF):k]])
            out.loc[g.index[g.date == d]] = (by[d] >= np.median(ref)).astype(float)
    return out


def calls(F, H):
    """Per tell fire: STRUCT = side of the most recent strict hold confirmed within LOOKBACK before the entry (0 if none);
    CALL = STRUCT if that hold's G flag is 1, 0 if the flag is 0, NaN if the hold is in the warm-up."""
    st, cl = np.zeros(len(F)), np.zeros(len(F))
    hb = {d: g.sort_values('T') for d, g in H.groupby('date')}
    for i, (d, te) in enumerate(zip(F.date.values, F.t_e.values)):
        g = hb.get(d)
        if g is None:
            continue
        g = g[(g['T'] <= te) & (te - g['T'] <= LOOKBACK)]
        if not len(g):
            continue
        h = g.iloc[-1]
        st[i] = h.side
        cl[i] = np.nan if h.gflag != h.gflag else (h.side if h.gflag == 1 else 0)
    return st, cl


def mean_ci(v, day, rng, nb=NB):
    ok = np.isfinite(v)
    v, day = v[ok], day[ok]
    if not len(v):
        return dict(n=0)
    days = np.unique(day)
    ix = {d: np.flatnonzero(day == d) for d in days}
    bs = np.array([v[np.concatenate([ix[d] for d in rng.choice(days, len(days))])].mean() for _ in range(nb)])
    return dict(n=int(len(v)), days=int(len(days)), mean=float(v.mean()), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                ci975=[float(np.percentile(bs, Q_LO)), float(np.percentile(bs, Q_HI))],
                se=float(bs.std()), p_le0=float((bs <= 0).mean()))


def log_look():
    o = dict(family='depth_held_low_tell_cue_20261130', dataWindow=f'{D0}..{D1} (RTH per-second depth era; explore; same era as look 647; pulls from 2026-07-29)',
             kind='EXPLORE', tests=2, label='Cue = tell (V1 split replay) / long liquidity pull; side or filter = order book + held low',
             script='scripts/depth_held_low/tell_cue_read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def diff_ci(a, ga, b, gb, rng, nb=NB):
    """mean(a) - mean(b), groups resampled together by day (1-day block bootstrap over the union of days)."""
    days = np.unique(np.concatenate([ga, gb]))
    ia = {d: np.flatnonzero(ga == d) for d in days}
    ib = {d: np.flatnonzero(gb == d) for d in days}
    bs = []
    for _ in range(nb):
        dd = rng.choice(days, len(days))
        xa = np.concatenate([ia[d] for d in dd])
        xb = np.concatenate([ib[d] for d in dd])
        if len(xa) and len(xb):
            bs.append(a[xa].mean() - b[xb].mean())
    bs = np.array(bs)
    return dict(diff=float(a.mean() - b.mean()), n_a=int(len(a)), n_b=int(len(b)), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                ci975=[float(np.percentile(bs, Q_LO)), float(np.percentile(bs, Q_HI))], p_le0=float((bs <= 0).mean()))


def unit_at(F, bypre):
    U = []
    for d, te in zip(F.date, F.t_e):
        s, c, sig = bypre[d]
        j = np.searchsorted(s, (te // 60) * 60 - 60, 'right') - 1
        U.append(c[j] * sig[j] * np.sqrt(60) if j >= 0 else np.nan)
    return np.array(U)


def moves(F, by, rth1=RTH1):
    """price 60 min after the decision (last 1-minute close at or before) and the RTH close; read only in counted mode."""
    p60, pd_ = [], []
    for d, te in zip(F.date, F.t_e):
        s, c = by[d]
        p60.append(c[np.searchsorted(s, min(te + 3600, rth1) - 60, 'right') - 1])
        pd_.append(c[-1])
    return np.array(p60), np.array(pd_)


def long_filter(P, H):
    """Long pulls: TAKE (1) if the most recent strict hold within LOOKBACK before the onset is a held LOW with G flag 1;
    0 otherwise; NaN if that hold is in the warm-up. STRUCT: 1 if the most recent hold is a held low (any G)."""
    st, cl = calls(P, H)
    take = np.where(np.isnan(cl), np.nan, (cl == 1).astype(float))
    return (st == 1).astype(float), take


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    A = ap.parse_args()
    files = X.B.depth_files()
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'depth_held_low', 'events.parquet'))
    H = ev[(ev.r == 0.5) & (ev.outcome == 'HOLD') & ev.strict_hold & ev.G.notna() & (ev.date <= D1)].sort_values(['date', 'T']).reset_index(drop=True)
    H['gflag'] = g_flags(H)
    # trigger 1: tell fires (V1 split, live-code replay); decision = the entry bar start, entry = the tell's entry
    F = pd.read_parquet(os.path.join(ROOT, 'scratch', 'depth_held_low', 'tell_fires_split.parquet'))
    F = F[(F.book == 'V1') & (F.date >= D0) & (F.date <= D1)].copy()
    F['t_e'] = F.entry_start_sec.astype(float)
    F = F[(F.t_e >= RTH0) & (F.t_e < RTH1) & F.date.isin(set(files))].sort_values(['date', 't_e']).reset_index(drop=True)
    F['struct'], F['call'] = calls(F, H)
    # trigger 2: LONG liquidity pulls (taken onsets = the live detector's taken fires, 166 / 166 on 11-09..11-20);
    # decision / entry = the best ask at the first book second at or after the onset. Decision columns only are read.
    P = pd.read_csv(os.path.join(ROOT, 'scratch', 'j53_onsets_dump.csv'), usecols=['date', 's', 'sod_a'])
    P = P[(P.s == 1) & (P.date >= D0) & (P.date <= D1) & P.date.isin(set(files))].copy()
    P['t_e'] = P.sod_a.astype(float) + X.B.SOD_OFFSET
    P['dir'] = 1
    P = P.sort_values(['date', 't_e']).reset_index(drop=True)
    fc = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'code'])
    front = fc[(fc.sec >= RTH0) & (fc.sec < RTH1) & fc.date.isin(set(P.date))].groupby('date').code.agg(lambda x: x.mode().iloc[0]).to_dict()
    P = P[P.date.map(lambda d: X.B.short_code(front.get(d)) in files[d])].reset_index(drop=True)
    ent = []
    for d, g in P.groupby('date', sort=False):
        bk = X.B.load_depth(files[d][X.B.short_code(front[d])])          # the contract the bars trade that day (roll weeks)
        sec = bk.index.to_numpy()
        for te in g.t_e:
            j = np.searchsorted(sec, np.ceil(te))
            ent.append(float(bk.ba.iloc[j]) if j < len(sec) else np.nan)
    P['entry'] = ent
    P['struct'], P['tkf'] = long_filter(P, H)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_live.parquet'), columns=['date', 'sec', 'sigma'])
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'c'])
    mn = mn[(mn.date >= D0) & (mn.date <= D1)]
    pre = mn.merge(sg, on=['date', 'sec'], how='left')
    bypre = {d: (g.sec.to_numpy(), g.c.to_numpy(float), g.sigma.to_numpy(float)) for d, g in pre.groupby('date')}
    F['U'], P['U'] = unit_at(F, bypre), unit_at(P, bypre)
    res = dict(mode='DRY' if A.dry else 'COUNTED',
               tell=dict(n_fires=len(F), sessions=int(F.date.nunique()), n_struct=int((F.struct != 0).sum()),
                         n_called=int((F.call.fillna(0) != 0).sum()), n_warmup=int(F.call.isna().sum())),
               pull=dict(n_long_pulls=len(P), sessions=int(P.date.nunique()), n_take=int((P.tkf == 1).sum()),
                         n_skip=int((P.tkf == 0).sum()), n_warmup=int(P.tkf.isna().sum()), entry_missing=int(P.entry.isna().sum())))
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    look = None
    if A.dry:
        for Z in (F, P):
            Z['m60'] = rng.normal(0, 1, len(Z))
            Z['m_day'] = rng.normal(0, 1, len(Z)) * np.sqrt((RTH1 - Z.t_e) / 3600.0)
            Z['usd60'] = Z.m60 * Z.U
            Z['up_day'] = rng.random(len(Z)) < 0.5
    else:
        look = log_look()
        rth = mn[(mn.sec >= RTH0) & (mn.sec < RTH1)]
        by = {d: (g.sec.to_numpy(), g.c.to_numpy(float)) for d, g in rth.groupby('date')}
        op = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'o'])
        op = op[(op.sec == RTH0) & (op.date >= D0) & (op.date <= D1)].set_index('date').o
        for Z in (F, P):
            p60, pday = moves(Z, by)
            Z['m60'] = (p60 - Z.entry) / Z.U
            Z['m_day'] = (pday - Z.entry) / Z.U
            Z['usd60'] = p60 - Z.entry
            Z['up_day'] = Z.date.map(lambda d: by[d][1][-1] > op.get(d, np.nan)).to_numpy()
    # ---- trigger 1: tell
    day = F.date.to_numpy(object)
    called = (F.call.fillna(0) != 0).to_numpy()
    cs = F.call.fillna(0).to_numpy(float)
    m60 = F.m60.to_numpy(float)
    v = np.where(called, cs * m60, np.nan)
    T1 = dict(PRIMARY_call_m60=mean_ci(v, day, rng))
    ud = np.unique(day[called])
    mid = np.sort(ud)[len(ud) // 2] if len(ud) else None
    T1['halves'] = [float(np.nanmean(v[called & (day < mid)])), float(np.nanmean(v[called & (day >= mid)]))] if mid else None
    T1['long_short_calls'] = {'long': float(np.nanmean(v[cs == 1])) if (cs == 1).any() else None,
                              'short': float(np.nanmean(v[cs == -1])) if (cs == -1).any() else None}
    tell = F.dir.to_numpy(float)
    T1['paired_call_minus_tell_side'] = mean_ci(np.where(called, (cs - tell) * m60, np.nan), day, rng)
    dis = called & (cs != tell)
    T1['disagree'] = dict(n=int(dis.sum()), call=float(np.nanmean((cs * m60)[dis])) if dis.any() else None)
    T1['tell_side_all_fires'] = mean_ci(tell * m60, day, rng)
    st = F.struct.to_numpy(float)
    T1['structure_arm'] = mean_ci(np.where(st != 0, st * m60, np.nan), day, rng)
    T1['call_rest_of_day'] = mean_ci(np.where(called, cs * F.m_day.to_numpy(float), np.nan), day, rng)
    upd = F.up_day.to_numpy(bool)
    T1['call_up_down_sessions'] = dict(up=float(np.nanmean(v[called & upd])) if (called & upd).any() else None,
                                       down=float(np.nanmean(v[called & ~upd])) if (called & ~upd).any() else None)
    T1['call_usd_per_fire_60m'] = float(np.mean(cs[called] * F.usd60.to_numpy(float)[called] * 2.0 - 2.0)) if called.any() else None
    T1['tell_usd_per_fire_60m'] = float(np.mean(tell * F.usd60.to_numpy(float) * 2.0 - 2.0))
    # ---- trigger 2: long pulls (TAKE vs SKIP)
    pday = P.date.to_numpy(object)
    pm = P.m60.to_numpy(float)
    ok = np.isfinite(pm)
    tk, sk = (P.tkf.to_numpy() == 1) & ok, (P.tkf.to_numpy() == 0) & ok
    T2 = dict(PRIMARY_take_minus_skip_m60=diff_ci(pm[tk], pday[tk], pm[sk], pday[sk], rng), take_m60=mean_ci(np.where(tk, pm, np.nan), pday, rng),
              all_long_pulls_m60=mean_ci(np.where(ok, pm, np.nan), pday, rng))
    pu = np.unique(pday[tk])
    pmid = np.sort(pu)[len(pu) // 2] if len(pu) else None
    T2['halves_take_minus_skip'] = ([float(pm[tk & (pday < pmid)].mean() - pm[sk & (pday < pmid)].mean()),
                                     float(pm[tk & (pday >= pmid)].mean() - pm[sk & (pday >= pmid)].mean())] if pmid else None)
    so = (P.struct.to_numpy() == 1) & ok
    T2['structure_only_minus_rest'] = diff_ci(pm[so], pday[so], pm[ok & ~so], pday[ok & ~so], rng)
    T2['take_rest_of_day'] = float(np.nanmean(P.m_day.to_numpy(float)[tk])) if tk.any() else None
    T2['take_usd_60m'] = float(np.mean(P.usd60.to_numpy(float)[tk] * 2.0 - 2.0)) if tk.any() else None
    T2['all_usd_60m'] = float(np.mean(P.usd60.to_numpy(float)[ok] * 2.0 - 2.0))
    pud = P.up_day.to_numpy(bool)
    T2['take_minus_skip_up_down'] = dict(up=float(pm[tk & pud].mean() - pm[sk & pud].mean()) if (tk & pud).any() and (sk & pud).any() else None,
                                         down=float(pm[tk & ~pud].mean() - pm[sk & ~pud].mean()) if (tk & ~pud).any() and (sk & ~pud).any() else None)
    # ---- placebo: the book size series shifted 30-90 min per session; G -> flags -> calls / takes rebuilt; moves fixed
    arr = X.depth_arrays(H)
    pl1, pl2 = [], []
    prng = np.random.default_rng(SEED)
    for _ in range(NPLAC):
        sh = {d: int(prng.integers(1800, 5401) * prng.choice([-1, 1])) for d in arr}
        Hp = H.copy()
        Hp['G'] = [X.g_from(arr[d][s_], RTH1 - RTH0, int(e), int(a) - 60, sh[d]) for d, s_, e, a in zip(Hp.date, Hp.side, Hp.ext_sec, Hp.A)]
        Hp['gflag'] = g_flags(Hp)
        _, cp = calls(F, Hp)
        o1 = np.nan_to_num(cp) != 0
        pl1.append(float(np.mean(cp[o1] * m60[o1])) if o1.any() else np.nan)
        _, tp = long_filter(P, Hp)
        a_, b_ = (tp == 1) & ok, (tp == 0) & ok
        pl2.append(float(pm[a_].mean() - pm[b_].mean()) if a_.any() and b_.any() else np.nan)
    for T, pl, key in ((T1, np.array(pl1), 'PRIMARY_call_m60'), (T2, np.array(pl2), 'PRIMARY_take_minus_skip_m60')):
        val = T[key].get('mean', T[key].get('diff', np.nan))
        T['placebo'] = dict(p975=float(np.nanpercentile(pl, 97.5)), p95=float(np.nanpercentile(pl, 95)), mean=float(np.nanmean(pl)),
                            p_ge=float((1 + np.sum(pl >= val)) / (1 + np.isfinite(pl).sum())))
    pc, ls = T1['PRIMARY_call_m60'], T1['long_short_calls']
    T1['lead'] = bool(pc.get('n', 0) and pc['ci975'][0] > 0 and pc['mean'] > T1['placebo']['p975'] and T1['halves'] and min(T1['halves']) > 0
                      and (ls['long'] or 0) > 0 and (ls['short'] or 0) > 0)
    pp = T2['PRIMARY_take_minus_skip_m60']
    T2['lead'] = bool(pp['n_a'] and pp['ci975'][0] > 0 and pp['diff'] > T2['placebo']['p975'] and T2['take_m60'].get('mean', -1) > 0
                      and T2['halves_take_minus_skip'] and min(T2['halves_take_minus_skip']) > 0)
    res.update(look=look, T1_tell=T1, T2_long_pull=T2)
    out = os.path.join(ROOT, 'scratch', 'depth_held_low', f"cue_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
