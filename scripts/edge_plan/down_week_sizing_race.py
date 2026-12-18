#!/usr/bin/env python3
"""Register row 653 (explore, 2 counted tests; prereg docs/DOWN_WEEK_SIZING_RACE_PREREG_20261217.md, look 1737): size the with-the-move seats (nb, so, oob, vcc)
by the week in the 50K race. Book = row 651's Q1 (five seats + down-week break and run, one position, stacking off), built with row 651's own functions.
S2 = the four at 2 MNQ after a down week; S0 = the four skipped after an up week; DBL = the four at 2 always (control); placebo = week flags circularly shifted
along the ISO-week sequence (200). Reading = FRESH-TIMED haircut (each seat keeps its FRESH share of its mean separately in down / up sessions).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_sizing_race.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'down_week_sizing_race')
WITH = ('nb', 'so', 'oob', 'vcc'); N_PLACEBO = 200; HALF = '2021-01-01'


def timed_cut(x, k, flag):
    """x - (1 - k) x (its mean in this session's week group); sessions with no week reading use the overall mean."""
    x = np.asarray(x, float); g = np.full(len(x), x.mean())
    for v in (0.0, 1.0):
        m = flag == v
        if m.any(): g[m] = x[m].mean()
    return x - (1.0 - k) * g


def sized(ser, mult):
    return {k: (v * mult if k in WITH else v.copy()) for k, v in ser.items()}


def race_of(ser, flag, CB, TB, FRESH):
    timed = sum(timed_cut(v, FRESH[k], flag) for k, v in ser.items()); plain = sum(TB.cut(v, FRESH[k]) for k, v in ser.items())
    return dict(timed=[float(z) for z in CB.run_race(timed)], plain=[float(z) for z in CB.run_race(plain)], mean=float(sum(ser.values()).mean()), timed_mean=float(timed.mean()))


def mult_of(flag_s, arm):
    if arm == 'S2': return np.where(flag_s == 1, 2.0, 1.0)
    if arm == 'S0': return np.where(flag_s == 0, 0.0, 1.0)
    if arm == 'DBL': return np.full(len(flag_s), 2.0)
    return np.ones(len(flag_s))


def q1_series(keep=None):
    """keep: None = every seat (row 651 Q1); a set of seat names = only those seats enter the one-position walk (edge machine replay L1, row 687)."""
    import prop_book_brk_stack_winners as PB
    OP, SB, NB = PB.OP, PB.SB, PB.NB
    import opening_half_hour_vault as V
    from break_down_week_vault import week_flag
    days, sess, gap, now = OP.build(); n = len(days)
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; O, Hh, Ll = g['open'], g['high'], g['low']; C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy()
    brk, _, _ = PB.brk_trades(days, adr_s, now)
    seats = PB.TB.SEATS + ('brk',); ser = {s: np.zeros(n) for s in seats}
    for i, S in enumerate(sess):
        c = OP.cands_of(S, gap.get(days[i])) + [('brk', s, e, x, u) for s, e, x, u, dn in brk[i] if dn == 1]
        if keep is not None: c = [cc for cc in c if cc[0] in keep]
        d = dmap.get(days[i])
        px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and 0 <= b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and 0 < b <= O.shape[1] else np.nan))
        lo = Ll[d] if d is not None else np.full(390, np.nan); hi = Hh[d] if d is not None else np.full(390, np.nan)
        kf, us, _ = PB.walk(c, 'one', px, adr_s[i], None, None, lo, hi, lambda pts, _i=i: float(SB.usd_of(pts, adr_s[_i], now)))
        for cc, f, u in zip(c, kf, us):
            if f: ser[cc[0]][i] += u
    D = week_flag(V.frame('NQ', 'calib')); D.index = pd.to_datetime(D.index)
    flag = pd.Series(days).map(D.down).to_numpy(float); week = pd.Series(days).map(D.week).to_numpy(object)
    return days, ser, flag, week, PB


def placebo_flags(flag, week, n, seed=653):
    import validate as QV
    W = pd.DataFrame({'w': week, 'f': flag}).dropna(subset=['w']).drop_duplicates('w'); fw = W.f.fillna(-1).to_numpy(float); pos = {w: i for i, w in enumerate(W.w)}
    idx = np.array([pos.get(w, -1) for w in week])
    out = []
    for p in QV.circular_shift_placebo(fw, n, seed):
        f = np.where(idx >= 0, p[np.maximum(idx, 0)], np.nan); out.append(np.where(f < 0, np.nan, f))
    return out


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    flag = np.array([1.0, 0.0] * 50); x = np.where(flag == 1, 10.0, 2.0)
    t = timed_cut(x, 0.25, flag); chk('timed cut keeps 25% of each group mean', abs(t[flag == 1].mean() - 2.5) < 1e-9 and abs(t[flag == 0].mean() - 0.5) < 1e-9)
    s = sized({'nb': x, 'gap': x}, mult_of(flag, 'S2')); chk('S2 doubles nb after down weeks only, gap untouched', s['nb'][0] == 20 and s['nb'][1] == 2 and s['gap'][0] == 10)
    chk('S0 skips after up weeks', mult_of(np.array([1.0, 0.0, np.nan]), 'S0').tolist() == [1.0, 0.0, 1.0])
    wk = np.array([f'w{i // 5}' for i in range(100)]); fl = np.array([float((i // 5) % 2) for i in range(100)])
    P = placebo_flags(fl, wk, 20); chk('placebo keeps the down share and whole weeks', all(abs(np.nanmean(p) - 0.5) < 1e-9 for p in P) and all(len(set(p[wk == 'w3'])) == 1 for p in P))
    return all(ok)


def run():
    os.makedirs(OUT, exist_ok=True)
    days, ser, flag, week, PB = q1_series(); CB, TB, FRESH = PB.CB, PB.TB, PB.FRESH
    print(f'sessions {len(days)} {days.min().date()}..{days.max().date()}; down-week share {np.nanmean(flag):.3f}; no reading {int(np.isnan(flag).sum())}')
    R = {arm: race_of(sized(ser, mult_of(flag, arm)), flag, CB, TB, FRESH) for arm in ('BASE', 'S2', 'S0', 'DBL')}
    b = R['BASE']; assert abs(b['plain'][0] - 0.307) < 0.006 and abs(b['plain'][1] - 0.688) < 0.006, f"GATE: BASE (plain FRESH) must reproduce row 651 Q1 30.7 / 68.8, got {b['plain']}"
    print('GATE: BASE reproduces row 651 Q1 PASS')
    P = placebo_flags(flag, week, N_PLACEBO); pl = {}
    for arm in ('S2', 'S0'):
        pp = np.array([race_of(sized(ser, mult_of(f, arm)), flag, CB, TB, FRESH)['timed'][0] for f in P]); pl[arm] = pp
        R[arm]['placebo_beat'] = float((R[arm]['timed'][0] > pp).mean()); R[arm]['placebo_p'] = float((1 + (pp >= R[arm]['timed'][0]).sum()) / (len(pp) + 1))
        R[arm]['placebo_q'] = [float(np.quantile(pp, q)) for q in (0.1, 0.5, 0.9)]
    ps = sorted([(R[a]['placebo_p'], a) for a in ('S2', 'S0')]); holm = {}
    for j, (p, a) in enumerate(ps): holm[a] = min(1.0, max([ps[i][0] * (2 - i) for i in range(j + 1)]))
    for arm in ('BASE', 'S2', 'S0', 'DBL'):
        r = R[arm]; d = (r['timed'][0] - b['timed'][0], r['timed'][1] - b['timed'][1])
        helps = arm in ('S2', 'S0') and d[0] >= 0.02 and r['timed'][1] <= b['timed'][1] and r['placebo_beat'] >= 0.90 and holm[arm] <= 0.10
        r['helps'] = bool(helps); r['delta_timed'] = d
        extra = f" | placebo beat {r['placebo_beat']:.0%} (p {r['placebo_p']:.3f}, Holm {holm[arm]:.3f}; placebo pass 10/50/90% {r['placebo_q'][0]:.1%}/{r['placebo_q'][1]:.1%}/{r['placebo_q'][2]:.1%})" if arm in ('S2', 'S0') else ''
        print(f"{arm:4s} $/sess {r['mean']:+7.2f} (timed-haircut {r['timed_mean']:+6.2f}) | FRESH-TIMED {r['timed'][0]:.1%} pass / {r['timed'][1]:.1%} fail (vs BASE {d[0]:+.1%} / {d[1]:+.1%}) | plain FRESH {r['plain'][0]:.1%} / {r['plain'][1]:.1%}{extra}"
              + (f" -> {'HELPS' if helps else 'NOT SHOWN'}" if arm in ('S2', 'S0') else ''))
    h = days < pd.Timestamp(HALF)
    for arm in ('BASE', 'S2', 'S0'):
        tot = sum(sized(ser, mult_of(flag, arm)).values()); print(f"  {arm} $/session halves {tot[h].mean():+.2f} / {tot[~h].mean():+.2f}; worst session {tot.min():+.0f}")
    json.dump(dict(R=R, holm=holm, sessions=int(len(days))), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps({a: R[a]['helps'] for a in ('S2', 'S0')}))


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    elif sys.argv[1:] == ['run']: run()
    else: print(__doc__)
