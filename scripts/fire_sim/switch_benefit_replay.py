"""Which setups would have benefited from a quicker on/off switch? Prereg: docs/SWITCH_BENEFIT_REPLAY_PREREG_20261125.md.
Usage: scratch/.venv/bin/python -W ignore scripts/fire_sim/switch_benefit_replay.py"""
import os, sys, json, heapq, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import leaderboard as LB
H1_END, H2_START = '2026-10-10', '2026-10-13'; Z80 = 1.2816; rng = np.random.default_rng(20261125)

def load():
    d = LB.load_clean_sim_data(os.path.join(ROOT, 'scratch/fire_sim/fire_sim_outcomes.parquet'), fires_path=os.path.join(ROOT, 'scratch/fire_sim/fires.parquet'))['simulable_df'].copy()
    d = d[(d.session_date.astype(str) >= '2026-07-09') & (d.session_date.astype(str) <= '2026-11-23')].copy()
    d['t'] = pd.to_datetime(d.fired_at, format='mixed'); d['sd'] = pd.to_datetime(d.session_date.astype(str))
    d['y'] = d.dollars_LIVE.astype(float).fillna(0.0)
    d['exit_abs'] = d.sd - pd.Timedelta(hours=6) + pd.to_timedelta(d.t_exit_LIVE.fillna(0), unit='s')
    filled = d.filled_LIVE.fillna(False).astype(bool)
    d.loc[~filled, 'exit_abs'] = d.loc[~filled, 't']            # unfilled: $0, known at once, not counted in windows
    d['counts'] = filled
    d['sess'] = np.where(d.session.astype(str) == 'RTH', 'RTH', 'GLX')
    return d.sort_values(['t', 'id']).reset_index(drop=True)

def windows(u):
    """For each fire: the list of CLOSED (filled) results, in exit order, known before its decision time."""
    pend = []; closed = []; out = []
    for t, ex, y, c in zip(u.t.values, u.exit_abs.values, u.y.values, u.counts.values):
        while pend and pend[0][0] < t: closed.append(heapq.heappop(pend)[1])
        out.append(list(closed[-30:]) if len(closed) else [])
        out[-1] = (out[-1], len(closed))
        if c: heapq.heappush(pend, (ex, y))
    return out

def rule_q(wins, W):
    return np.array([True if n < W else (np.mean(w[-W:]) > 0) for w, n in wins])

def rule_hys(wins, days):
    on = True; bench_day = None; out = []; udays = sorted(set(days)); di = {d: i for i, d in enumerate(udays)}
    for (w, n), d in zip(wins, days):
        if on and n >= 20:
            x = np.array(w[-20:]); ub = x.mean() + Z80 * x.std(ddof=1) / np.sqrt(20)
            if ub < 0: on = False; bench_day = di[d]
        elif not on and n >= 30 and di[d] - bench_day >= 10:
            x = np.array(w[-30:]); lb = x.mean() - Z80 * x.std(ddof=1) / np.sqrt(30)
            if x.mean() > 0 and lb > 0: on = True
        out.append(on)
    return np.array(out)

def placebo_pct(y, on, n=1000):
    share = on.mean(); delta = (y * on).sum() - y.sum()
    if share in (0.0, 1.0): return None
    runs = np.diff(np.flatnonzero(np.diff(np.r_[-1, on.astype(int), -1]) != 0)); mrun = max(runs.mean(), 1.0)
    p_switch = 1.0 / mrun; res = []
    for _ in range(n):
        s = rng.random() < share; seq = np.empty(len(y), bool)
        for i in range(len(y)):
            seq[i] = s
            if rng.random() < p_switch: s = rng.random() < share
        res.append((y * seq).sum() - y.sum())
    return round(float((np.array(res) < delta).mean() * 100), 1)

def main():
    d = load(); rows = []
    units = [('family', k, g) for k, g in d.groupby(['strategy_family', 'bet_class', 'sess'])] + \
            [('setup', k, g) for k, g in d.groupby(['setup_type', 'sess']) if len(g) >= 60]
    for kind, key, g in units:
        g = g.reset_index(drop=True)
        if len(g) < 60: rows.append(dict(kind=kind, unit=' / '.join(map(str, key)), n=len(g), bucket="CAN'T TELL YET (< 60 fires)")); continue
        wins = windows(g); y = g.y.values; days = g.sd.dt.date.values; h1 = (g.sd <= H1_END).values; h2 = (g.sd >= H2_START).values
        r = dict(kind=kind, unit=' / '.join(map(str, key)), n=len(g), always_on=round(float(y.sum()), 0), per_fire=round(float(y.mean()), 2))
        best = None
        for name, on in (('Q10', rule_q(wins, 10)), ('Q20', rule_q(wins, 20)), ('HYS', rule_hys(wins, days))):
            delta = float((y * on).sum() - y.sum()); dh1 = float((y[h1] * on[h1]).sum() - y[h1].sum()); dh2 = float((y[h2] * on[h2]).sum() - y[h2].sum())
            pct = placebo_pct(y, on)
            r[name] = dict(delta=round(delta, 0), on_share=round(float(on.mean()), 2), halves=[round(dh1, 0), round(dh2, 0)], placebo_pct=pct)
            ok = delta > 0 and dh1 > 0 and dh2 > 0 and pct is not None and pct >= 90 and h1.sum() >= 20 and h2.sum() >= 20
            if ok and (best is None or delta > r[best]['delta']): best = name
        m10 = np.array([np.mean(w[-10:]) if n >= 10 else np.nan for w, n in wins]); ok = np.isfinite(m10)
        r['streak_rho'] = round(float(pd.Series(m10[ok]).corr(pd.Series(y[ok]), method='spearman')), 3) if ok.sum() > 30 else None
        dp = g.groupby('sd').y.sum(); r['daily_ac1'] = round(float(dp.autocorr(1)), 3) if len(dp) > 20 else None
        if h1.sum() < 20 or h2.sum() < 20: r['bucket'] = "CAN'T TELL YET (a half has < 20 fires)"
        elif best: r['bucket'] = f'WOULD HAVE BENEFITED ({best})'
        else: r['bucket'] = 'DID NOT MATTER'
        rows.append(r)
    R = pd.DataFrame(rows)
    out = os.path.join(ROOT, 'reports', 'switch_benefit_replay_explore_2026-11-25.json'); R.to_json(out, orient='records', indent=1)
    print(R.bucket.value_counts().to_string())
    ben = R[R.bucket.str.startswith('WOULD')]
    for r in ben.itertuples():
        b = r.bucket.split('(')[1].rstrip(')'); v = getattr(r, b)
        print(f"BENEFIT {r.kind:6s} {r.unit:55s} n={r.n:5d} always_on={r.always_on:8.0f} {b} delta={v['delta']:7.0f} halves={v['halves']} placebo_pct={v['placebo_pct']} on={v['on_share']} rho={r.streak_rho} ac1={r.daily_ac1}")
    fam = R[(R.kind == 'family') & R.bucket.isin(['DID NOT MATTER']) | (R.kind == 'family') & R.bucket.str.startswith('WOULD')]
    print('families:'); print(fam[['unit', 'n', 'always_on', 'per_fire', 'streak_rho', 'daily_ac1', 'bucket']].to_string(index=False))

if __name__ == '__main__':
    main()
