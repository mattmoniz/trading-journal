"""B9 composite design, layer-overlap check (look logged first: family tournament_b9_composite_20261213).
Runs the tournament's own simulate_book (hr-022) on the lab context pickle for B0 and layer combinations. CONTEXT ONLY: the replay is
in-sample for the VIX1D stand-down and the daily lean skip; nothing here judges a book. Design: docs/TOURNAMENT_B9_COMPOSITE_DESIGN_20261213.md
Run: scratch/.venv/bin/python -I -W ignore scripts/fire_sim/b9_composite_overlap.py"""
import os, sys, json, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import numpy as np, pandas as pd
import tournament as T
import daily_lean_skip as DLS
ROOT = os.path.dirname(os.path.dirname(HERE))
c = pickle.load(open(os.path.join(ROOT, 'scratch/lab/b0_context.pkl'), 'rb'))
w, days, us = c['work'], c['all_days'], c['unit_stats']
kw = dict(sig_class_map=c['sig_class_map'], p2_skip_set=c['p2_skip_set'], p2_v2_skip_set=c['p2_v2_skip_set'], blind_mask=c['blind_mask'])
B0 = dict(T.DEFAULT_CHAMPION_SPEC)
VIX = {'env_gate': {'type': 'vix1d_standdown'}}
LEAN = {'signal_skip': {'model': 'daily_lean_against', 'max_age_hours': 5.0}}
CD = {'refire_cooldown': {'min_unit_samples': 10}}
# Clock-corrected lean: fired_ts is naive America/New_York; lean_at_fires reads it as UTC (row 490 finding). Same real function on a corrected copy.
wc = w.copy(); wc['fired_ts'] = pd.to_datetime(wc['fired_ts']).dt.tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT').dt.tz_convert('UTC')
LEAN_FIX = {'signal_skip': {'model': 'explicit_ids', 'ids': sorted(int(i) for i in DLS.skip_ids(wc, {'max_age_hours': 5.0}))}}
TIER = {'day_switch': 'tier_select'}
specs = {'B0': {}, 'S2+CD (B4)': CD, 'S2+VIX (B5)': VIX, 'S2+LEAN (B6)': LEAN, 'S2+LEANfix': LEAN_FIX, 'TIER (B3)': TIER,
         'TIER+VIX': {**TIER, **VIX}, 'TIER+LEAN': {**TIER, **LEAN}, 'TIER+LEANfix': {**TIER, **LEAN_FIX}, 'TIER+CD': {**TIER, **CD},
         'TIER+VIX+LEAN': {**TIER, **VIX, **LEAN}, 'TIER+VIX+LEAN+CD': {**TIER, **VIX, **LEAN, **CD}, 'S2+VIX+LEAN+CD': {**VIX, **LEAN, **CD}}
d = w['eff_session_date'].astype(str).values; rep = d < c['forward_start']; fwd = ~rep
M = {}
for k, s in specs.items():
    M[k] = np.asarray(T.simulate_book(w, days, {**B0, **s}, us, **kw), dtype=bool)
assert (M['B0'] == np.asarray(c['b0_mask'], dtype=bool)).all(), 'B0 parity failed'
y = w['y'].values.astype(float); out = {}
print(f"{'book':<20}{'REPLAY net':>11}{'dd':>8}{'n':>6}{'$/tr':>7}   {'FWD net':>9}{'dd':>8}{'n':>5}   lean-skip ids as-called/fixed")
for k, m in M.items():
    r = T.compute_book_metrics(w[rep], m[rep]); f = T.compute_book_metrics(w[fwd], m[fwd])
    out[k] = {'replay': {x: r[x] for x in ('net', 'max_trailing_dd', 'trades')}, 'forward': {x: f[x] for x in ('net', 'max_trailing_dd', 'trades')}}
    print(f"{k:<20}{r['net']:>11.0f}{r['max_trailing_dd']:>8.0f}{r['trades']:>6}{r['net']/max(r['trades'],1):>7.1f}   {f['net']:>9.0f}{f['max_trailing_dd']:>8.0f}{f['trades']:>5}")
# overlap: of the fires each single layer removes from the TIER book, how many do the others also remove
base = M['TIER (B3)']
rem = {k: base & ~M[k] for k in ('TIER+VIX', 'TIER+LEAN', 'TIER+CD')}
print('\nremoved from the TIER book (replay + forward):')
for k, m in rem.items(): print(f"  {k:<10} n {int(m.sum()):>4}  sum y {y[m].sum():>9.0f}  mean {y[m].sum()/max(int(m.sum()),1):>7.1f}")
ks = list(rem)
for i in range(3):
    for j in range(i + 1, 3): print(f"  both {ks[i]} and {ks[j]}: {int((rem[ks[i]] & rem[ks[j]]).sum())}")
a = set(DLS.skip_ids(w, {'max_age_hours': 5.0})); b = set(LEAN_FIX['signal_skip']['ids'])
print(f"\nlean skip ids: as called {len(a)}, clock-corrected {len(b)}, in both {len(a & b)}")
os.makedirs(os.path.join(ROOT, 'scratch/lab/b9_composite'), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, 'scratch/lab/b9_composite/overlap.json'), 'w'), indent=1)
