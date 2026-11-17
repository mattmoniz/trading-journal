"""POST HOC anatomy (user 2026-11-16: 'what was unique about when it did stop price? half the previous bar or gradual? time of day? anything else').
Population: RTH, bars at or under 15 s, run just reached k=3 (type EV, T=15, k=3) in scratch/bar_rate_turn/abs_events.csv (explore 500V bars only).
SUCCESS = the TURN side (against the burst) reached 1R before its stop (turnSecs present). HINDSIGHT descriptors (known only after entry): nextRetrace, nextDt, turnSecs, turnBars.
CAUSAL descriptors (known at entry): clock, dt1-3, dtPrev, rngLast/A, absNet3V, atLevel, lvlDir, b. Exploratory, nothing promoted. Usage: python3 scripts/bar_rate_turn_anatomy.py [kind=RTH] [T=15] [k=3]"""
import os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
kind = sys.argv[1] if len(sys.argv) > 1 else 'RTH'; T = int(sys.argv[2]) if len(sys.argv) > 2 else 15; K = int(sys.argv[3]) if len(sys.argv) > 3 else 3
e = pd.read_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'abs_events.csv'))
x = e[(e.kind == kind) & (e.type == 'EV') & (e['T'] == T) & (e.k == K)].copy()
if os.environ.get('NOLAST'): x = x[(18 * 3600 + x.en) % 86400 < 15.5 * 3600].copy()
x['ok'] = x.turnSecs.notna(); x['cont_ok'] = x.R_cont >= 1
secs = (18 * 3600 + x.en) % 86400; x['clock'] = secs / 3600; x['hhmm'] = [f'{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d}' for s in secs]
x['bin'] = ((secs - 9.5 * 3600) // 1800).astype(int) if kind == 'RTH' else (secs // 3600).astype(int)
x['acc'] = x.dt3.clip(lower=1) / x.dt1.clip(lower=1); x['rngA'] = x.rngLast / x.A; x['AV'] = x.A / x.V
print(f'{kind} <= {T}s, k={K}: events {len(x)} on {x.date.nunique()} dates; TURN reached 1R first {x.ok.mean():.3f}, CONTINUE reached 1R (MFE) {x.cont_ok.mean():.3f}')
print(f'both sides reached 1R {(x.ok & x.cont_ok).mean():.3f}; turn worked and continue did not {(x.ok & ~x.cont_ok).mean():.3f}\n')
rs = np.random.default_rng(5)
w = x[x.ok & (x.pnl1_cont < 0)]; pick = w.groupby('date').sample(1, random_state=5); pick = pick.sample(10, random_state=5).sort_values('date')
print('=== 10 random cases where the TURN worked and CONTINUE lost (one per date; ET time = end of the 3rd fast bar = entry) ===')
for _, r in pick.iterrows():
    print(f"{r.date} {r.hhmm} ET  burst {'UP' if r.b > 0 else 'DOWN'} bars {r.dt1:.0f}/{r.dt2:.0f}/{r.dt3:.0f}s (bar before {r.dtPrev:.0f}s) entry {r.e:.2f} stop {r.A:.1f} pts; next bar retraced {r.nextRetrace*100:+.0f}% of the burst's last bar; turn hit 1R after {r.turnSecs:.0f}s / {int(r.turnBars)} bars; turn ${r.pnl1_turn:+.0f}, continue ${r.pnl1_cont:+.0f}")
print('\n=== HINDSIGHT: first bar AFTER the burst, successes vs failures ===')
x['nr'] = pd.cut(x.nextRetrace, [-99, -0.01, 0.25, 0.5, 0.75, 1.0, 99], labels=['continued', '0-25%', '25-50%', '50-75%', '75-100%', '>100% (full reversal)'])
print(x.groupby('nr', observed=True).agg(N=('ok', 'size'), turn_hit=('ok', 'mean'), turn_dollars=('pnl1_turn', 'mean'), cont_dollars=('pnl1_cont', 'mean')).round(3).to_string())
print(f"\nmedian next-bar duration (s): successes {x[x.ok].nextDt.median():.0f}, failures {x[~x.ok].nextDt.median():.0f}; median retrace successes {x[x.ok].nextRetrace.median():+.2f}, failures {x[~x.ok].nextRetrace.median():+.2f}")
s = x[x.ok]; print(f"successes: time to 1R median {s.turnSecs.median():.0f}s (25-75%: {s.turnSecs.quantile(.25):.0f}-{s.turnSecs.quantile(.75):.0f}s), bars median {s.turnBars.median():.0f} (25-75%: {s.turnBars.quantile(.25):.0f}-{s.turnBars.quantile(.75):.0f}); within 1 bar {np.mean(s.turnBars == 1):.2f}, within 3 bars {np.mean(s.turnBars <= 3):.2f}, over 10 bars {np.mean(s.turnBars > 10):.2f}")
print('\n=== CAUSAL: time of day (30-min bins from the open for RTH) ===')
print(x.groupby('bin').agg(N=('ok', 'size'), turn_hit=('ok', 'mean'), cont_hit=('cont_ok', 'mean'), turn_dollars=('pnl1_turn', 'mean'), cont_dollars=('pnl1_cont', 'mean')).round(3).to_string())
print('\n=== CAUSAL: other entry features, by tercile / category ===')
for c in ['acc', 'dtPrev', 'rngA', 'absNet3V', 'AV']:
    q = pd.qcut(x[c], 3, labels=['low', 'mid', 'high'], duplicates='drop'); print(f'-- {c}'); print(x.groupby(q, observed=True).agg(N=('ok', 'size'), turn_hit=('ok', 'mean'), turn_dollars=('pnl1_turn', 'mean'), cont_dollars=('pnl1_cont', 'mean')).round(3).to_string())
for c in ['b', 'atLevel', 'lvlDir']:
    print(f'-- {c}'); print(x.groupby(c).agg(N=('ok', 'size'), turn_hit=('ok', 'mean'), turn_dollars=('pnl1_turn', 'mean'), cont_dollars=('pnl1_cont', 'mean')).round(3).to_string())
# out-of-sample: fit on half 1 dates, score half 2 (causal features only), AUC + day-blocked CI of AUC difference from 0.5
feat = ['clock', 'dt1', 'dt2', 'dt3', 'dtPrev', 'acc', 'rngA', 'absNet3V', 'AV', 'atLevel', 'lvlDir', 'b']
def auc(y, s):
    r = pd.Series(s).rank().values; n1 = y.sum(); n0 = len(y) - n1; return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
try:
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    tr, te = x[x.half == 1], x[x.half == 2]
    print(f'\n=== OUT-OF-SAMPLE (train half 1: {len(tr)} events, test half 2: {len(te)}), causal features only, target = turn hit 1R ===')
    for nm, m in (('logistic', make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))), ('boosted trees', GradientBoostingClassifier(n_estimators=100, max_depth=2, random_state=1))):
        m.fit(tr[feat], tr.ok.astype(int)); sc = m.predict_proba(te[feat])[:, 1]; y = te.ok.astype(int).values
        dates = te.date.values; ud = np.unique(dates); idx = {d: np.where(dates == d)[0] for d in ud}; bs = []
        for _ in range(500):
            ii = np.concatenate([idx[d] for d in rs.choice(ud, len(ud))]);
            if 0 < y[ii].sum() < len(ii): bs.append(auc(y[ii], sc[ii]))
        print(f'{nm}: AUC {auc(y, sc):.3f} (95% day-blocked [{np.percentile(bs, 2.5):.3f}, {np.percentile(bs, 97.5):.3f}]; 0.5 = no information)')
except ImportError:
    print('\nsklearn not available: out-of-sample fit skipped')
