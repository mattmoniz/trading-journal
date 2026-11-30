"""Trade-flow cue explore read (docs/TRADE_FLOW_CUE_PREREG_20261130.md sections 3-5): cue = the tell (research V1 fires) or a
taken LONG liquidity pull; side / filter = the most recent still-defended pullback pause whose trade flow woke up (look 652's
F2 / F3 / F4 / F7). Counted mode logs the ledger look FIRST (hr-023), then reads prices after each cue. --dry draws a random
market move per cue (no price after a cue is read, no look) to check the path and state the resolution. Every arm uses the
SAME market move m per cue (paired): outcome under side s = s x m.
Usage: scratch/.venv/bin/python scripts/trade_flow_cue/read.py [--dry] [--seed 1]"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


PA = _load('pa_read', 'scripts/pause_anatomy/read.py')                  # rolling_pct (look 652's code)
TC = _load('tc_read', 'scripts/depth_held_low/tell_cue_read.py')         # mean_ci / diff_ci (97.5 pct) / unit_at / moves

PREREG = 'docs/TRADE_FLOW_CUE_PREREG_20261130.md'
D0, D1 = '2023-04-04', '2025-05-16'
WAKE = ['F2_delta_pause', 'F3_delta_shift', 'F4_vol_ratio', 'F7_pace']
LOOKBACK, NPLAC, SEED, MIN_SHIFT = 3600, 1000, 642, 200
RTH0, RTH1 = PA.RTH0, PA.RTH1
OUT = os.path.join(ROOT, 'scratch', 'trade_flow_cue')


def wake_flags(E):
    """score = mean of the rolling percentiles of the four wake features (NaN if any missing); flag 1 if the score is at or
    above the median of the same side's scores over the prior 20 sessions (>= 10 sessions), 0 below, NaN otherwise."""
    q = pd.concat([PA.rolling_pct(E, c) for c in WAKE], axis=1)
    E['score'] = q.mean(axis=1, skipna=False)
    out = pd.Series(np.nan, index=E.index)
    for side, g in E.groupby('side'):
        days = sorted(g.date.unique())
        by = {d: g.loc[g.date == d, 'score'].to_numpy(float) for d in days}
        for k, d in enumerate(days):
            if k < 10:
                continue
            ref = np.concatenate([by[x] for x in days[max(0, k - 20):k]])
            ref = ref[np.isfinite(ref)]
            if len(ref) < 20:
                continue
            v = by[d]
            out.loc[g.index[g.date == d]] = np.where(np.isfinite(v), (v >= np.median(ref)).astype(float), np.nan)
    return out


def recent_pause(C, E, bars):
    """index into E of the most recent DEFENDED pause with P <= t_e and t_e - P <= LOOKBACK (-1 if none). Defended: no
    1-minute bar that started at or after P and closed by t_e traded beyond the pullback extreme."""
    idx = np.full(len(C), -1)
    pb = {d: g.sort_values('P') for d, g in E.groupby('date')}
    for i, (d, te) in enumerate(zip(C.date.values, C.t_e.values)):
        g = pb.get(d)
        if g is None or d not in bars:
            continue
        g = g[(g.P <= te) & (te - g.P <= LOOKBACK)]
        s, h, l = bars[d]
        for j in g.index[::-1]:
            P, side, ext = E.at[j, 'P'], E.at[j, 'side'], E.at[j, 'ext']
            a, b = np.searchsorted(s, P), np.searchsorted(s, te - 60, 'right')
            if b <= a or (side == 1 and l[a:b].min() >= ext) or (side == -1 and h[a:b].max() <= ext):
                idx[i] = j
                break
    return idx


def calls_from(idx, side, flag):
    """STRUCT side (0 if no pause), CALL (side if woken, 0 if not, NaN if the flag is NaN)."""
    st = np.where(idx >= 0, side[np.maximum(idx, 0)], 0.0)
    fl = np.where(idx >= 0, flag[np.maximum(idx, 0)], 0.0)
    cl = np.where(np.isnan(fl), np.nan, np.where(fl == 1, st, 0.0))
    return st, cl


def take_from(idx, side, flag):
    st, cl = calls_from(idx, side, flag)
    return (st == 1).astype(float), np.where(np.isnan(cl), np.nan, (cl == 1).astype(float))


def log_look():
    o = dict(family='trade_flow_cue_20261130', dataWindow=f'{D0}..{D1} (explore; research V1 tell fires, live-chain RTH long pulls, look-652 pauses from ticks)',
             kind='EXPLORE', tests=2, label='Cue = tell / long liquidity pull; side or filter = trade-flow wake-up in the last defended pullback pause',
             script='scripts/trade_flow_cue/read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def base60_at(C, mn_rth):
    """same-clock long baseline (grind_up): mean over ALL explore sessions of the 60-minute long move from the close of the
    bar ending at the decision's minute, in U."""
    pv = mn_rth.pivot_table(index='date', columns='sec', values='c').sort_index().ffill(axis=1)
    pu = mn_rth.assign(u=mn_rth.c * mn_rth.sigma * np.sqrt(60)).pivot_table(index='date', columns='sec', values='u').sort_index().ffill(axis=1)
    close = pv.iloc[:, -1]
    sh = pv.shift(-60, axis=1)
    sh.iloc[:, -60:] = np.repeat(close.to_numpy()[:, None], 60, axis=1)
    b = ((sh - pv) / pu).mean(axis=0)
    return ((C.t_e // 60) * 60 - 60).map(b).to_numpy(float)


def halves(v, mask, day):
    ud = np.unique(day[mask])
    if not len(ud):
        return None
    mid = np.sort(ud)[len(ud) // 2]
    return [float(np.nanmean(v[mask & (day < mid)])), float(np.nanmean(v[mask & (day >= mid)]))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    A = ap.parse_args()
    E = pd.read_parquet(os.path.join(ROOT, 'scratch', 'pause_anatomy', 'events_2023-03-07_2025-05-16.parquet'))
    E = E.sort_values(['date', 'P']).reset_index(drop=True)
    E['flag'] = wake_flags(E)
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'o', 'h', 'l', 'c'])
    mn = mn[(mn.date >= '2023-03-07') & (mn.date <= D1)].sort_values(['date', 'sec'])
    bars = {d: (g.sec.to_numpy(), g.h.to_numpy(float), g.l.to_numpy(float)) for d, g in mn.groupby('date')}
    F = pd.read_parquet(os.path.join(OUT, 'tell_cues.parquet'))
    F = F[(F.date >= D0) & (F.date <= D1)].sort_values(['date', 't_e']).reset_index(drop=True)
    P = pd.read_parquet(os.path.join(OUT, 'pull_cues.parquet'))
    P = P[(P.corpus == 'EXPLORE') & P.taken & (P.dir == 1) & (P.t_e >= RTH0 + 1800) & (P.t_e <= RTH0 + 5.5 * 3600) & (P.date >= D0) & (P.date <= D1)]
    P = P.sort_values(['date', 't_e']).reset_index(drop=True)
    side, flag = E.side.to_numpy(float), E.flag.to_numpy(float)
    F['pidx'], P['pidx'] = recent_pause(F, E, bars), recent_pause(P, E, bars)
    F['struct'], F['call'] = calls_from(F.pidx.to_numpy(), side, flag)
    P['struct'], P['tkf'] = take_from(P.pidx.to_numpy(), side, flag)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
    pre = mn[['date', 'sec', 'c']].merge(sg, on=['date', 'sec'], how='left')
    bypre = {d: (g.sec.to_numpy(), g.c.to_numpy(float), g.sigma.to_numpy(float)) for d, g in pre.groupby('date')}
    F['U'], P['U'] = TC.unit_at(F, bypre), TC.unit_at(P, bypre)
    res = dict(mode='DRY' if A.dry else 'COUNTED',
               pauses=dict(n=len(E), woken=int((E.flag == 1).sum()), not_woken=int((E.flag == 0).sum()), flag_nan=int(E.flag.isna().sum())),
               tell=dict(n_fires=len(F), sessions=int(F.date.nunique()), n_struct=int((F.struct != 0).sum()), n_called=int((F.call.fillna(0) != 0).sum()),
                         n_called_long=int((F.call == 1).sum()), n_called_short=int((F.call == -1).sum()), n_flag_nan=int(F.call.isna().sum()),
                         call_agrees_with_tell=int(((F.call.fillna(0) != 0) & (F.call == F.dir)).sum()), U_missing=int(F.U.isna().sum())),
               pull=dict(n_long_pulls=len(P), sessions=int(P.date.nunique()), n_struct_up=int((P.struct == 1).sum()), n_take=int((P.tkf == 1).sum()),
                         n_skip=int((P.tkf == 0).sum()), n_flag_nan=int(P.tkf.isna().sum()), U_missing=int(P.U.isna().sum())))
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    look = None
    if A.dry:
        for Z in (F, P):
            Z['m60'] = rng.normal(0, 1, len(Z))
            Z['m_day'] = rng.normal(0, 1, len(Z)) * np.sqrt((RTH1 - Z.t_e) / 3600.0)
            Z['usd60'] = Z.m60 * Z.U
            Z['up_day'] = rng.random(len(Z)) < 0.5
            Z['base60'] = 0.0
    else:
        look = log_look()
        rth = mn[(mn.sec >= RTH0) & (mn.sec < RTH1)]
        by = {d: (g.sec.to_numpy(), g.c.to_numpy(float)) for d, g in rth.groupby('date')}
        op = rth[rth.sec == RTH0].set_index('date').o
        rs = rth[['date', 'sec', 'c']].merge(sg, on=['date', 'sec'], how='left')
        for Z in (F, P):
            p60, pday = TC.moves(Z, by)
            Z['m60'] = (p60 - Z.entry) / Z.U
            Z['m_day'] = (pday - Z.entry) / Z.U
            Z['usd60'] = p60 - Z.entry
            Z['up_day'] = Z.date.map(lambda d: by[d][1][-1] > op.get(d, np.nan)).to_numpy()
            Z['base60'] = base60_at(Z, rs)
    usd = lambda s, pts: s * pts * 2.0 - 2.0 - 0.5          # noqa: E731  ($2 / pt, $2 round trip, one tick of entry slippage)
    # ---- T1: tell
    day = F.date.to_numpy(object)
    called = (F.call.fillna(0) != 0).to_numpy()
    cs = F.call.fillna(0).to_numpy(float)
    m60 = F.m60.to_numpy(float)
    v = np.where(called, cs * m60, np.nan)
    T1 = dict(PRIMARY_call_m60=TC.mean_ci(v, day, rng), halves=halves(v, called, day))
    T1['long_short_calls'] = {'long': float(np.nanmean(v[cs == 1])) if (cs == 1).any() else None,
                              'short': float(np.nanmean(v[cs == -1])) if (cs == -1).any() else None}
    tell = F.dir.to_numpy(float)
    T1['paired_call_minus_tell_side'] = TC.mean_ci(np.where(called, (cs - tell) * m60, np.nan), day, rng)
    dis = called & (cs != tell)
    T1['disagree'] = dict(n=int(dis.sum()), call=float(np.nanmean((cs * m60)[dis])) if dis.any() else None,
                          tell=float(np.nanmean((tell * m60)[dis])) if dis.any() else None)
    T1['tell_side_all_fires'] = TC.mean_ci(tell * m60, day, rng)
    st = F.struct.to_numpy(float)
    T1['structure_arm'] = TC.mean_ci(np.where(st != 0, st * m60, np.nan), day, rng)
    T1['call_rest_of_day'] = TC.mean_ci(np.where(called, cs * F.m_day.to_numpy(float), np.nan), day, rng)
    upd = F.up_day.to_numpy(bool)
    T1['call_up_down_sessions'] = dict(up=float(np.nanmean(v[called & upd])) if (called & upd).any() else None,
                                       down=float(np.nanmean(v[called & ~upd])) if (called & ~upd).any() else None)
    T1['long_calls_excess_vs_same_clock'] = TC.mean_ci(np.where(cs == 1, m60 - F.base60.to_numpy(float), np.nan), day, rng)
    u60 = F.usd60.to_numpy(float)
    T1['call_usd_per_fire_60m'] = float(np.nanmean(usd(cs[called], u60[called]))) if called.any() else None
    T1['tell_usd_per_fire_60m'] = float(np.nanmean(usd(tell, u60)))
    # ---- T2: long pulls (TAKE vs SKIP)
    pday = P.date.to_numpy(object)
    pm = P.m60.to_numpy(float)
    ok = np.isfinite(pm)
    tk, sk = (P.tkf.to_numpy() == 1) & ok, (P.tkf.to_numpy() == 0) & ok
    T2 = dict(PRIMARY_take_minus_skip_m60=TC.diff_ci(pm[tk], pday[tk], pm[sk], pday[sk], rng), take_m60=TC.mean_ci(np.where(tk, pm, np.nan), pday, rng),
              all_long_pulls_m60=TC.mean_ci(np.where(ok, pm, np.nan), pday, rng))
    pu = np.unique(pday[tk])
    pmid = np.sort(pu)[len(pu) // 2] if len(pu) else None
    T2['halves_take_minus_skip'] = ([float(pm[tk & (pday < pmid)].mean() - pm[sk & (pday < pmid)].mean()),
                                     float(pm[tk & (pday >= pmid)].mean() - pm[sk & (pday >= pmid)].mean())] if pmid else None)
    so = (P.struct.to_numpy() == 1) & ok
    T2['structure_up_minus_rest'] = TC.diff_ci(pm[so], pday[so], pm[ok & ~so], pday[ok & ~so], rng)
    T2['take_excess_vs_same_clock'] = TC.mean_ci(np.where(tk, pm - P.base60.to_numpy(float), np.nan), pday, rng)
    T2['take_rest_of_day'] = float(np.nanmean(P.m_day.to_numpy(float)[tk])) if tk.any() else None
    pu60 = P.usd60.to_numpy(float)
    T2['take_usd_60m'] = float(np.mean(usd(1.0, pu60[tk]))) if tk.any() else None
    T2['skip_usd_60m'] = float(np.mean(usd(1.0, pu60[sk]))) if sk.any() else None
    pud = P.up_day.to_numpy(bool)
    T2['take_minus_skip_up_down'] = dict(up=float(pm[tk & pud].mean() - pm[sk & pud].mean()) if (tk & pud).any() and (sk & pud).any() else None,
                                         down=float(pm[tk & ~pud].mean() - pm[sk & ~pud].mean()) if (tk & ~pud).any() and (sk & ~pud).any() else None)
    # ---- placebo: each side's finite flags circularly shifted along its pause sequence (>= MIN_SHIFT pauses); calls rebuilt
    fi, pi = F.pidx.to_numpy(), P.pidx.to_numpy()
    groups = [np.flatnonzero((side == s_) & np.isfinite(flag)) for s_ in (1, -1)]
    prng = np.random.default_rng(SEED)
    pl1, pl2 = [], []
    for _ in range(NPLAC):
        fp = flag.copy()
        for g in groups:
            fp[g] = np.roll(flag[g], int(prng.integers(MIN_SHIFT, len(g) - MIN_SHIFT)))
        _, cp = calls_from(fi, side, fp)
        o1 = np.nan_to_num(cp) != 0
        pl1.append(float(np.nanmean(cp[o1] * m60[o1])) if o1.any() else np.nan)
        _, tp = take_from(pi, side, fp)
        a_, b_ = (tp == 1) & ok, (tp == 0) & ok
        pl2.append(float(pm[a_].mean() - pm[b_].mean()) if a_.any() and b_.any() else np.nan)
    for T, pl, key in ((T1, np.array(pl1), 'PRIMARY_call_m60'), (T2, np.array(pl2), 'PRIMARY_take_minus_skip_m60')):
        val = T[key].get('mean', T[key].get('diff', np.nan))
        T['placebo'] = dict(p975=float(np.nanpercentile(pl, 97.5)), p95=float(np.nanpercentile(pl, 95)), mean=float(np.nanmean(pl)),
                            sd=float(np.nanstd(pl)), p_ge=float((1 + np.sum(pl >= val)) / (1 + np.isfinite(pl).sum())))
    pc, ls = T1['PRIMARY_call_m60'], T1['long_short_calls']
    T1['lead'] = bool(pc.get('n', 0) and pc['ci975'][0] > 0 and pc['mean'] > T1['placebo']['p975'] and T1['halves'] and min(T1['halves']) > 0
                      and (ls['long'] or 0) > 0 and (ls['short'] or 0) > 0)
    pp = T2['PRIMARY_take_minus_skip_m60']
    T2['lead'] = bool(pp['n_a'] and pp['ci975'][0] > 0 and pp['diff'] > T2['placebo']['p975'] and T2['take_m60'].get('mean', -1) > 0
                      and T2['halves_take_minus_skip'] and min(T2['halves_take_minus_skip']) > 0)
    res.update(look=look, T1_tell=T1, T2_long_pull=T2)
    out = os.path.join(OUT, f"read_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
