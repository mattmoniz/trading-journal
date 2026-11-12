"""Prereg amendment A32 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): the user's idea of 2026-11-12. While a liquidity pull trade is open, if the Ratio drops below
its lower band on a slow (RVOL < 1) day, ride the move with a wave trail (retrace at most half of the current wave, two thirds when it is smaller than the earlier waves,
never loosening) instead of the 30-bar exit. Explore, trade-count Ratio proxy. 2 counted tests, Holm 0.10.
Stages: test | count (switch counts only, no outcome) | run (one look, family fable_review_ratio_drop_wave_trail_20261112).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/ratio_drop_wave_trail.py <stage>"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); SEED = 20261112; DRAWS = 10000; OPEN = 55800.0; TICK = 0.25; COST = 2.0


def wave_trade(o, h, l, c, ei, last, flat, s, stop_dist, unit, switch=None):
    """The live rule (as sim_vac, gate None) from entry bar ei; if `switch` is a bar index in [ei, last], from bar switch + 1 on: no 30-bar exit (out at c[flat]) and a wave trail.
    Waves in the trade direction: a wave ends when price pulls back `unit` from its extreme; the next one starts at that pullback's low once price passes the old extreme.
    Trail = extreme - f x (extreme - start), f = 0.5 when the current wave is at least the median of the earlier completed waves (or none), else 2/3; the stop never loosens.
    Returns (net points, reason, exit bar)."""
    entry = float(o[ei]); stop = entry - s * stop_dist; end = last
    w_start = float(l[ei]) if s == 1 else float(h[ei]); w_ext = None; done = []; pull = False; p_ext = None; trail_on = False
    t = ei
    while t <= len(c) - 1:
        if (s == 1 and l[t] <= stop) or (s == -1 and h[t] >= stop):
            px = (stop if t == ei else (min(stop, float(o[t])) if s == 1 else max(stop, float(o[t])))) - s * TICK
            return s * (px - entry) - COST, 'TRAIL' if trail_on else 'STOP', t
        best = float(h[t]) if s == 1 else float(l[t]); worst = float(l[t]) if s == 1 else float(h[t])
        if w_ext is None or s * (best - w_ext) > 0:
            if pull:                                                    # a new wave: starts at the pullback's extreme
                done.append(s * (w_ext - w_start)); w_start = p_ext; pull = False
            w_ext = best if (w_ext is None or s * (best - w_ext) > 0) else w_ext
        if not pull and s * (w_ext - worst) >= unit: pull = True; p_ext = worst
        elif pull: p_ext = worst if s * (p_ext - worst) > 0 else p_ext
        if trail_on:
            size = s * (w_ext - w_start); f = 0.5 if (not done or size >= np.median(done)) else 2.0 / 3.0; tr = w_ext - s * f * size
            stop = max(stop, tr) if s == 1 else min(stop, tr)
        if switch is not None and t == switch and t <= last:
            trail_on = True; end = flat
            size = s * (w_ext - w_start); f = 0.5 if (not done or size >= np.median(done)) else 2.0 / 3.0; tr = w_ext - s * f * size
            stop = max(stop, tr) if s == 1 else min(stop, tr)
        if t == end: return s * (float(c[end]) - entry) - COST, 'FLAT' if trail_on else 'CLOCK', t
        t += 1
    return s * (float(c[-1]) - entry) - COST, 'EOS', len(c) - 1

def run_tests():
    import unified_exit_lock as U
    rs = np.random.default_rng(5); bad = 0
    for _ in range(300):
        n = 80; c = 100 + np.cumsum(rs.normal(0, 1, n)); o = np.r_[c[0], c[:-1]]; h = np.maximum(o, c) + rs.uniform(0, 1, n); l = np.minimum(o, c) - rs.uniform(0, 1, n)
        ei = int(rs.integers(1, 20)); last = int(rs.integers(ei, 60)); sg = int(rs.choice([-1, 1])); sd = float(rs.uniform(1, 8))
        a = U.sim_vac(o, h, l, c, ei, last, sg, sd, None)[0]; b = wave_trade(o, h, l, c, ei, last, 70, sg, sd, 1.0)[0]; bad += int(abs(a - b) > 1e-9)
    assert bad == 0, f'no switch must equal sim_vac: {bad} of 300 differ'
    # a clean up-trend with pullbacks: waves 100->110 (pull to 106), 106->120 (pull 114); the trail locks in and exits on a deeper pullback
    # wave 1 102.8->110.2 (size 7.4), pullback to 106.6 (49 percent, holds above the 106.5 half-stop); wave 2 starts 106.6: first a SMALLER wave (113.2, f = 2/3),
    # then 120.2 (size 13.6, f = 0.5, stop 113.4); 114 holds, the bar to 110 breaks it: exit at 113.4 - 1 tick = +11.15 points net
    c = np.array([100, 103, 106, 110, 106.8, 109, 113, 117, 120, 116, 114, 110.0]); o = np.r_[100, c[:-1]]; h = c + 0.2; l = c - 0.2
    r = wave_trade(o, h, l, c, 1, 3, 11, 1, 50.0, 3.0, switch=2)
    assert r[1] == 'TRAIL' and r[2] == 11 and abs(r[0] - 11.15) < 1e-9, r
    r2 = wave_trade(o, h, l, c, 1, 3, 11, 1, 50.0, 3.0, switch=None); assert r2[1] == 'CLOCK' and r2[2] == 3, r2   # without the switch: the 30-bar clock (here bar 3)
    print('unit tests: all pass (no-switch path = sim_vac on 300 random paths; trail locks in and exits on a deep pullback)')


def collect(with_outcome):
    import unified_exit_lock as U, features as Fm
    rows = []; hist = []
    for X in U.explore_sessions():
        d, P, n0, F, close = X['date'], X['P'], X['n0'], X['F'], X['close']; en = P['en']; n = len(en); idx = np.arange(n)
        cur_rth = (idx >= n0) & (en >= OPEN); rth_en = np.asarray(en[cur_rth], float)
        rvol = np.full(n, np.nan)
        if len(hist) >= 20:
            for t in np.where(cur_rth)[0]:
                k = np.searchsorted(rth_en, en[t], side='right'); ref = np.median([np.searchsorted(hh, en[t], side='right') for hh in hist[-20:]])
                rvol[t] = k / ref if ref > 0 else np.nan
        zr = F['zr']; etr = Fm.ema(F['tr'])
        for e in U.session_onsets(d, P, n0, F, close):
            if e['pop'] != 'V_RTH': continue
            a, ei, last, flat, s = e['a'], e['ei'], e['last'], e['flat'], e['s']
            cond = [t for t in range(ei, last + 1) if np.isfinite(zr[t]) and zr[t] < -Fm.Z_RATIO and np.isfinite(rvol[t]) and rvol[t] < 1]
            r = dict(date=d, a=a, s=s, ei=ei, last=last, flat=flat, sw=cond[0] if cond else None)
            if with_outcome:
                o, h, l, c = e['o'], e['h'], e['l'], e['c']
                live = wave_trade(o, h, l, c, ei, last, flat, s, e['sd'], float(etr[a]), None); r['live'] = live[0]
                assert abs(live[0] - U.sim_vac(o, h, l, c, ei, last, s, e['sd'], None)[0]) < 1e-9
                r['_arr'] = (o, h, l, c, ei, last, flat, s, e['sd'], float(etr[a]))
                if r['sw'] is not None:
                    tr = wave_trade(o, h, l, c, ei, last, flat, s, e['sd'], float(etr[a]), r['sw']); r.update(trail=tr[0], why=tr[1], hold=tr[2] - ei)
            rows.append(r)
        hist.append(rth_en)
    return rows

def boot(df, v):
    ud = np.array(sorted(df.date.unique())); k = np.searchsorted(ud, df.date.values); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def report(rows):
    S = pd.DataFrame([{k: v for k, v in r.items() if k != '_arr'} for r in rows if r['sw'] is not None]); N = [r for r in rows if r['sw'] is None]
    off = int(np.median(S.sw - S.ei)); pl = []
    for r in N:
        o, h, l, c, ei, last, flat, s, sd, unit = r['_arr']; sw = ei + off
        if sw > last: continue
        tr = wave_trade(o, h, l, c, ei, last, flat, s, sd, unit, sw); pl.append(dict(date=r['date'], d=tr[0] - r['live']))
    P_ = pd.DataFrame(pl); dS = (S.trail - S.live).values; ud = sorted(S.date.unique()); h1 = S.date.values < ud[len(ud) // 2]
    print(f'switching fires {len(S)} on {S.date.nunique()} days (of {len(rows)} RTH fires); median switch offset {off} bars after entry; matched placebo fires {len(P_)}')
    m = boot(S, dS); best = pd.Series(dS).groupby(S.date.values).sum().sort_values(ascending=False).index[:5]; nb = dS[~S.date.isin(best).values].mean(); pa = float(np.mean(m <= 0))
    print('\nCOUNTED (points per trade):')
    print(f'  T23a wave trail minus live 30-bar, switching fires: {dS.mean():+.2f} [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {pa:.4f} | halves {dS[h1].mean():+.2f} / {dS[~h1].mean():+.2f} | without the 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f}')
    # T23b: difference of the two means, day-block over the union of days
    ud2 = np.array(sorted(set(S.date) | set(P_.date))); kS = np.searchsorted(ud2, S.date.values); kP = np.searchsorted(ud2, P_.date.values)
    sS = np.bincount(kS, weights=dS, minlength=len(ud2)); nS = np.bincount(kS, minlength=len(ud2)).astype(float); sP = np.bincount(kP, weights=P_.d.values, minlength=len(ud2)); nP = np.bincount(kP, minlength=len(ud2)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud2), (DRAWS, len(ud2))); mb = sS[pick].sum(1) / nS[pick].sum(1) - sP[pick].sum(1) / nP[pick].sum(1); diff = dS.mean() - P_.d.mean(); pb = float(np.mean(mb <= 0))
    hP = P_.date.values < ud[len(ud) // 2]
    print(f'  T23b condition matters (switching minus matched placebo): {diff:+.2f} [{np.percentile(mb, 5):+.2f}, {np.percentile(mb, 95):+.2f}] p {pb:.4f} | placebo trail minus live {P_.d.mean():+.2f} (N {len(P_)}) | halves {dS[h1].mean() - P_.d[hP].mean():+.2f} / {dS[~h1].mean() - P_.d[~hP].mean():+.2f}')
    ps = np.array([pa, pb]); o = np.argsort(ps); adj = np.empty(2); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (2 - r_))); adj[i] = mx
    print(f'  Holm p {adj.round(4).tolist()}; LEAD T23a: {bool(adj[0] < 0.10 and dS[h1].mean() > 0 and dS[~h1].mean() > 0 and nb > 0)} | LEAD T23b: {bool(adj[1] < 0.10 and diff > 0)}')
    print('\nDESCRIPTIVE')
    print(f'  switching fires: live {S.live.mean():+.2f} -> trail {S.trail.mean():+.2f} points; win share {np.mean(S.live > 0):.2f} -> {np.mean(S.trail > 0):.2f}; median hold {S.hold.median():.0f} bars (live <= 30); exits {S.why.value_counts().to_dict()}')
    print(f'  all RTH fires live {np.mean([r["live"] for r in rows]):+.2f}; best / worst trail trades {S.trail.max():+.1f} / {S.trail.min():+.1f}')

def count(rows):
    sw = [r for r in rows if r['sw'] is not None]
    print(f'RTH fires {len(rows)} on {len({r["date"] for r in rows})} days; fires whose conditions hold during the trade (switch) {len(sw)} on {len({r["date"] for r in sw})} days; median switch offset {int(np.median([r["sw"] - r["ei"] for r in sw])) if sw else None} bars')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count(collect(False))
    elif st == 'run':
        run_tests(); rows = collect(True); pd.DataFrame([{k: v for k, v in r.items() if k != '_arr'} for r in rows]).to_csv(os.path.join(OUT, 'ratio_drop_wave_trail_events.csv'), index=False); count(rows); report(rows)
    else: raise SystemExit('stage: test | count | run')
