"""Row 604 (prereg docs/STRUCTURE_SIDE_HOLD_PREREG_20261215.md, written 21:43 ET before this script): on EXPLORE history (500V bars to 2025-05-16), does the hang-on exit
(A13 structure hold) beat the live 30-bar exit more when the liquidity pull fires WITH the day's structure side (beyond IB extreme + VWAP) than in the MIDDLE?
Population: live-rule TAKEN RTH onsets (unified_exit_lock session_onsets, apply_lock=True) on one-time-framing WITH (K=2). Classes and SH come from the live log's own
functions (scripts/vacuum_live/structure_fill.py, hr-022); H30 = unified_exit_lock.sim_vac. D = SH - H30 (points, both net of 2.0).
Counted: T1 mean D side WITH minus side MIDDLE > 0; T2 mean D side WITH > 0 (paired). Day-block zlookback.boot_diff, 10,000 draws, seed 20261215, one-sided; Holm 0.10.
Stages: count (class counts only, no outcome) | run (parity first, then logs ONE look, then prints).
Usage: scripts/msm/guard.sh 2000 venv/bin/python3 -W ignore scripts/vacuum_sim/structure_side_hold_20261215.py count|run"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'vacuum_live'), os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import unified_exit_lock as U
import structure_fill as SF
from zlookback import day_arrays
import validate as QV
OUT = os.path.join(ROOT, 'scratch', 'structure_side_hold_20261215'); D11 = os.path.join(ROOT, 'scratch', 'fable_review_20261111')
FAMILY = 'structure_side_hold_20261215'; CLAIM = 'row604_structure_side_hold_history_20261215'; PREREG = 'docs/STRUCTURE_SIDE_HOLD_PREREG_20261215.md'
SEED, DRAWS = 20261215, 10000; RTH_OPEN = 55800.0; RV_LOOK, RV_MINP, CTX_LOOK = 20, 10, 250; IV = os.path.join(ROOT, 'scratch', 'iv')


def boot(dates_a, va, dates_b, vb):
    days = np.array(sorted(set(dates_a) | set(dates_b))); sa, na = day_arrays(dates_a, va, days); sb, nb = day_arrays(dates_b, vb, days)
    pick = np.random.default_rng(SEED).integers(0, len(days), (DRAWS, len(days)))
    return sa[pick].sum(1) / np.maximum(na[pick].sum(1), 1) - sb[pick].sum(1) / np.maximum(nb[pick].sum(1), 1)


def build(with_outcome):
    rows = []; rth_ends = {}
    for S in U.explore_sessions():
        date = S['date']; P = S['P']; n0 = S['n0']; en, o, h, l, c = P['en'], P['o'], P['h'], P['l'], P['c']
        cur = en[n0:]; rth_ends[date] = np.sort(cur[(cur >= RTH_OPEN) & (cur <= S['close'])]); X = None
        for e in U.session_onsets(date, P, n0, S['F'], S['close'], apply_lock=True):
            if X is None: X = SF.PS.session_ctx(en, h, l, c, n0)
            a, s, rth = e['a'], e['s'], e['pop'] == 'V_RTH'
            cc = SF.class_columns(en, h, l, c, n0, a, s, rth, X)
            r = dict(date=date, pop=e['pop'], a=a, s=s, t=float(en[a]), otf=cc['otf_class'], side=cc['side_class'] or 'GBX')
            if with_outcome:
                r['h30'] = float(U.sim_vac(o, h, l, c, e['ei'], e['last'], s, e['sd'], None)[0])
                oc = SF.outcome_columns(o, h, l, c, en, n0, a, s, e['sd'], e['flat'], X); r['sh'] = oc['sh_net']; r['held'] = oc['sh_held_min']
                if rth and cc['otf_class'] == 'WITH' and cc['side_class'] == 'WITH':   # flipped-side placebo, described only
                    r['h30f'] = float(U.sim_vac(o, h, l, c, e['ei'], e['last'], -s, e['sd'], None)[0])
                    r['shf'] = SF.outcome_columns(o, h, l, c, en, n0, a, -s, e['sd'], e['flat'], X)['sh_net']
            rows.append(r)
    T = pd.DataFrame(rows)
    # relative volume (described only): RTH 500V bars completed by the fire time vs the median at the same clock over the previous 20 sessions
    dates = sorted(rth_ends); pos = {d: i for i, d in enumerate(dates)}; rv = []
    for r in T.itertuples():
        i = pos[r.date]; now = np.searchsorted(rth_ends[r.date], r.t, 'right'); prev = [np.searchsorted(rth_ends[d], r.t, 'right') for d in dates[max(0, i - RV_LOOK):i]]
        rv.append(np.nan if len(prev) < RV_MINP or r.pop != 'V_RTH' or np.median(prev) <= 0 else float(now / np.median(prev) > 1))
    T['rel_volume'] = rv
    return T


def iv_close(sym):
    s = pd.read_csv(os.path.join(IV, f'iv_daily_{sym}.csv'), usecols=['trade_date', 'close']); s['trade_date'] = pd.to_datetime(s.trade_date)
    return s.dropna().drop_duplicates('trade_date', keep='last').set_index('trade_date').close.sort_index()


def prior_flag(series, days):
    """Same rule as zn_auction_concession.prior_flag (copied here to avoid that module's heavy imports; causal: last close strictly before the day vs the median of the 250 before it)."""
    med = series.rolling(CTX_LOOK, min_periods=CTX_LOOK // 2).median().shift(1); out = []
    for dd in pd.DatetimeIndex(days):
        i = series.index.searchsorted(dd, 'left') - 1
        out.append(np.nan if i < 0 or np.isnan(med.iloc[i]) else float(series.iloc[i] > med.iloc[i]))
    return np.array(out)


def stat(X):
    d = (X.sh - X.h30).values; tot = (X.sh - X.h30).groupby(X.date).sum(); days = sorted(X.date.unique()); mid = days[len(days) // 2]
    return dict(n=len(X), days=X.date.nunique(), sh=float(X.sh.mean()), h30=float(X.h30.mean()), D=float(d.mean()),
                halves=[float(d[(X.date < mid).values].mean()), float(d[(X.date >= mid).values].mean())], wo5=float(d[~X.date.isin(tot.nlargest(5).index).values].mean()),
                sh_win=float((X.sh > 0).mean()), worst_sh=float(X.sh.min()), by_year={y: round(float(g.mean()), 2) for y, g in pd.Series(d, index=pd.to_datetime(X.date).dt.year.values).groupby(level=0)})


def log_look(window, n):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=2,
          label='Row 604: liquidity pull hang-on minus 30-bar exit, side class WITH vs MIDDLE, one-time-framing WITH RTH fires, explore history', script='scripts/vacuum_sim/structure_side_hold_20261215.py',
          prereg=PREREG, claimSlug=CLAIM, ref='row604_20261215', notes=dict(n=n))) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0: raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'
    if st == 'count':
        T = build(False); R = T[T['pop'] == 'V_RTH']
        print('RTH taken', len(R), '| otf', R.otf.value_counts().to_dict(), '| side (all otf)', R.side.value_counts().to_dict(), '| side on otf WITH', R[R.otf == 'WITH'].side.value_counts().to_dict())
        return
    os.makedirs(OUT, exist_ok=True)
    T = build(True); T.to_csv(os.path.join(OUT, 'events.csv'), index=False); R = T[T['pop'] == 'V_RTH']
    # parity (prereg): A12/A13 file and A14 counts
    t11 = pd.read_csv(os.path.join(D11, 't11_events.csv')); r11 = t11[t11['pop'] == 'V_RTH']
    p1 = len(R) == len(r11) and abs(R.h30.sum() - r11.h30.sum()) < 0.01
    mm = R.merge(r11[['date', 'a', 'st2', 'sh']], on=['date', 'a'], suffixes=('', '_11'))   # row-level (amended ~21:45: structure_fill rounds sh_net to 0.01, so a 1,458-row SUM drifts ~0.04)
    p2 = len(mm) == len(R) and bool(((mm.otf == 'WITH') == (mm.st2 == 1)).all()) and float((mm[mm.st2 == 1].sh - mm[mm.st2 == 1].sh_11).abs().max()) <= 0.005 + 1e-9
    sc = R[R.side != 'PRE_IB'].side.value_counts().to_dict(); p3 = sc == {'MIDDLE': 2539, 'COUNTER': 1504, 'WITH': 1189}
    print(f'PARITY 1 onsets/H30 {p1} ({len(R)} vs {len(r11)}) | 2 SH on otf WITH {p2} | 3 side counts after IB {p3} {sc}')
    if not (p1 and p2 and p3): raise SystemExit('PARITY FAILED: no test printed, no look logged')
    W = R[R.otf == 'WITH']; A, M = W[W.side == 'WITH'], W[W.side == 'MIDDLE']
    print(log_look(f"EXPLORE {R.date.min()}..{R.date.max()} (500V NQ, RTH taken onsets)", len(W)))
    b1 = boot(A.date.values, (A.sh - A.h30).values, M.date.values, (M.sh - M.h30).values); b2 = boot(A.date.values, A.sh.values, A.date.values, A.h30.values)
    o1 = float((A.sh - A.h30).mean() - (M.sh - M.h30).mean()); o2 = float((A.sh - A.h30).mean())
    p = [float((b1 <= 0).mean()), float((b2 <= 0).mean())]; hp = list(map(float, QV.holm(p)))
    sA, sM = stat(A), stat(M); mid = sorted(set(A.date) | set(M.date)); mid = mid[len(mid) // 2]
    h1 = [float((A[A.date < mid].sh - A[A.date < mid].h30).mean() - (M[M.date < mid].sh - M[M.date < mid].h30).mean()), float((A[A.date >= mid].sh - A[A.date >= mid].h30).mean() - (M[M.date >= mid].sh - M[M.date >= mid].h30).mean())]
    res = dict(T1=dict(obs=o1, lo=float(np.percentile(b1, 5)), hi=float(np.percentile(b1, 95)), p=p[0], holm=hp[0], mde=float(2.49 * b1.std()), halves=h1),
               T2=dict(obs=o2, lo=float(np.percentile(b2, 5)), hi=float(np.percentile(b2, 95)), p=p[1], holm=hp[1], mde=float(2.49 * b2.std()), halves=sA['halves']), side_WITH=sA, side_MIDDLE=sM)
    lead = hp[0] <= 0.10 and hp[1] <= 0.10 and all(x > 0 for x in h1) and all(x > 0 for x in sA['halves']) and sA['sh'] > 0
    res['verdict'] = 'LEAD' if lead else 'NOT SHOWN'
    for k in ('T1', 'T2'):
        t = res[k]; print(f"COUNTED {k}: {t['obs']:+.2f} pts [90% day-block {t['lo']:+.2f}, {t['hi']:+.2f}] one-sided p {t['p']:.3f} Holm {t['holm']:.3f} MDE {t['mde']:.1f} halves {t['halves'][0]:+.2f} / {t['halves'][1]:+.2f}")
    print('VERDICT', res['verdict'])
    for nm, X in (('side WITH', A), ('side MIDDLE', M), ('side COUNTER', W[W.side == 'COUNTER']), ('side PRE_IB', W[W.side == 'PRE_IB'])):
        s = stat(X); res.setdefault('described', {})[nm] = s
        print(f"described {nm}: N {s['n']} on {s['days']} days | hang-on {s['sh']:+.2f} vs 30-bar {s['h30']:+.2f} | D {s['D']:+.2f} halves {s['halves'][0]:+.2f}/{s['halves'][1]:+.2f} | w/o 5 best days {s['wo5']:+.2f} | hang-on winners {s['sh_win']:.0%} worst {s['worst_sh']:+.0f} | by year {s['by_year']}")
    print(f"described placebo side WITH, flipped side: hang-on {A.shf.mean():+.2f} vs 30-bar {A.h30f.mean():+.2f} | D {(A.shf - A.h30f).mean():+.2f}")
    for oc in ('NONE', 'AGAINST'):
        Y = R[R.otf == oc]; print(f"described otf {oc}: D side WITH {(Y[Y.side == 'WITH'].sh - Y[Y.side == 'WITH'].h30).mean():+.2f} (N {(Y.side == 'WITH').sum()}) | D side MIDDLE {(Y[Y.side == 'MIDDLE'].sh - Y[Y.side == 'MIDDLE'].h30).mean():+.2f} (N {(Y.side == 'MIDDLE').sum()})")
    G = T[(T['pop'] == 'V_GBX') & (T.otf == 'WITH')]; print(f"described Globex otf WITH (side class n/a overnight): N {len(G)} D {(G.sh - G.h30).mean():+.2f}")
    vr = iv_close('VIX9D') / iv_close('VIX'); W2 = pd.concat([A, M]).copy(); dd = pd.to_datetime(W2.date)
    W2['stress'] = prior_flag(vr.dropna(), dd); W2['iv_level'] = prior_flag(iv_close('VXN'), dd)
    for ctx in ('stress', 'iv_level', 'rel_volume'):
        parts = []
        for v in (1.0, 0.0):
            g = W2[W2[ctx] == v]; ga, gm = g[g.side == 'WITH'], g[g.side == 'MIDDLE']
            parts.append(f"{ctx}={'high' if v else 'low'}: WITH D {(ga.sh - ga.h30).mean():+.2f} (N {len(ga)}) MIDDLE D {(gm.sh - gm.h30).mean():+.2f} (N {len(gm)})")
        print('context (described) ' + ' | '.join(parts))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
