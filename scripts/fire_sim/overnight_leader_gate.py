"""Row 628 EXPLORE scan (docs/OVERNIGHT_LEADER_GATE_EXPLORE_20261217.md): can an overnight setup's results that night gate every other setup's longs / shorts for the rest of
the session (W1) or the next 120 min after its latest exit (W2)? Leader state = sign of the $ of its Globex fires already exited; gate score per target fire =
(y - that setup's window mean) x target direction x leader direction x state. Controls in the same pass: a PRICE gate (sign of price vs the 18:00 open at the target fire) on the
same targets, and a day-label shuffle of leader states (family-wise max-t over leaders). Research only (hr-073).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/fire_sim/overnight_leader_gate.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import setup_priority_conflicts as SPC  # noqa: E402

START, END = '2026-07-09', '2026-12-16'; MIN_LEAD = 20; W2_MIN = 120; NSHUF = 500; SEED = 20261217


def load():
    df, meta = SPC.load_all_clean_fires(START, END)
    df = df[(df.is_cluster_primary == True) & df.dir_sign.notna()].copy()   # noqa: E712
    df['d'] = df.eff_session_date.astype(str)
    s0 = pd.to_datetime(df.d) - pd.Timedelta(hours=6)                     # session start 18:00 ET the evening before (naive ET, cv-146)
    df['tf'] = (df.fired_ts - s0).dt.total_seconds(); df['tx'] = (df.exit_abs - s0).dt.total_seconds()
    df['q'] = (df.y - df.groupby('setup_type').y.transform('mean')) * df.dir_sign
    # 18:00 open per session from the NQ stitched bars (price gate)
    b = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['open', 'trade_date'])
    b = b[b.trade_date >= pd.Timestamp('2026-07-01')]
    o18 = b.groupby('trade_date').open.first(); o18.index = o18.index.strftime('%Y-%m-%d')
    df['o18'] = df.d.map(o18); df['ps'] = np.sign(df.entry_ref - df.o18)
    print(f"fires {len(df)} (cluster primaries with a direction), sessions {df.d.nunique()}, {meta['blind_masked_dropped']} blind fires masked upstream")
    return df


def leader_steps(df, L):
    """Per session: (exit seconds sorted, cumulative $) of leader L's Globex fires (fired before 09:30 = 55,800 s after 18:00)."""
    g = df[(df.setup_type == L) & (df.sess == 'GLX') & (df.tf < 55_800)]
    out = {}
    for d, x in g.groupby('d'):
        x = x.sort_values('tx'); out[d] = (x.tx.values, np.cumsum(x.y.values))
    return out


def day_score(steps, T, w2):
    """steps = (exit times, cum $); T = target arrays (tf, q, ps). -> (gate sum, price sum, n) over targets with a state."""
    tx, cs = steps; tf, q, ps = T
    k = np.searchsorted(tx, tf, 'left') - 1; ok = k >= 0
    if w2: ok &= (tf - tx[np.clip(k, 0, None)]) <= W2_MIN * 60
    if not ok.any(): return 0.0, 0.0, 0
    s = np.sign(cs[k[ok]])
    return float((q[ok] * s).sum()), float((q[ok] * ps[ok]).sum()), int(ok.sum())


def main():
    df = load(); days = sorted(df.d.unique())
    glx = df[(df.sess == 'GLX') & (df.tf < 55_800)]
    leaders = [L for L, n in glx.groupby('setup_type').size().items() if n >= MIN_LEAD]
    print(f'leaders (Globex setups with >= {MIN_LEAD} overnight fires): {len(leaders)}')
    TG = {L: {d: (lambda x: (x.tf.values, x.q.values, x.ps.fillna(0).values))(df[(df.d == d) & (df.setup_type != L)].sort_values('tf')) for d in days} for L in leaders}
    LD = {L: float(df[df.setup_type == L].dir_sign.iloc[0]) for L in leaders}
    ST = {L: leader_steps(df, L) for L in leaders}
    half = days[len(days) // 2]
    rows = []
    for w2 in (False, True):
        for L in leaders:
            g, p, n, dd = [], [], 0, []
            for d, stp in ST[L].items():
                a, b_, m = day_score(stp, TG[L][d], w2)
                if m: g.append(LD[L] * a); p.append(b_); n += m; dd.append(d)
            g, p = np.array(g), np.array(p)
            if len(g) < 8: continue
            t = g.mean() / (g.std(ddof=1) / np.sqrt(len(g))) if g.std() > 0 else 0.0
            x = g - p; tp = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if x.std() > 0 else 0.0
            h1 = g[np.array(dd) < half].mean() if (np.array(dd) < half).any() else np.nan; h2 = g[np.array(dd) >= half].mean() if (np.array(dd) >= half).any() else np.nan
            rows.append(dict(w='W2 next 2h' if w2 else 'W1 rest of day', leader=L, days=len(g), targets=n, per_day=g.mean(), per_target=g.sum() / n, t=t,
                             price_per_day=p.mean(), vs_price_t=tp, h1=h1, h2=h2))
    R = pd.DataFrame(rows)
    # family-wise shuffle: leader steps moved onto other days' targets (by clock time since 18:00)
    rng = np.random.default_rng(SEED); mx = {False: [], True: []}
    for w2 in (False, True):
        for _ in range(NSHUF):
            best = 0.0
            for L in leaders:
                ds = list(ST[L]); perm = rng.permutation(days)[:len(ds)]
                g = []
                for d_src, d_tgt in zip(ds, perm):
                    a, _b, m = day_score(ST[L][d_src], TG[L][d_tgt], w2)
                    if m: g.append(LD[L] * a)
                g = np.array(g)
                if len(g) >= 8 and g.std() > 0: best = max(best, g.mean() / (g.std(ddof=1) / np.sqrt(len(g))))
            mx[w2].append(best)
    R['fw_p'] = [float((np.array(mx[w == 'W2 next 2h']) >= t).mean()) for w, t in zip(R.w, R.t)]
    pd.set_option('display.width', 250); pd.set_option('display.max_rows', 200)
    for w, X in R.groupby('w'):
        print(f'\n== {w}: gate $ per day (other setups, sum of gate scores), t over days; price gate on the same targets; family-wise shuffle p (max t of {NSHUF} shuffles)')
        print(X.sort_values('t', ascending=False).drop(columns='w').round(3).to_string(index=False))
        print(f'   shuffle max-t 90th / 95th percentile: {np.quantile(mx[w == "W2 next 2h"], 0.9):.2f} / {np.quantile(mx[w == "W2 next 2h"], 0.95):.2f}')
    R.to_csv(os.path.join(ROOT, 'scratch', 'fire_sim', 'overnight_leader_gate_explore.csv'), index=False)


if __name__ == '__main__':
    main()
