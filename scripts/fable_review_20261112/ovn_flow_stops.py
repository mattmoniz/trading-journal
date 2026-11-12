"""Prereg amendment A43 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12 "Go ahead and try all this"): the overnight order-flow trade (00:00 entry in the sign of the
18:00-21:00 ask-minus-bid flow, exit 14:30, ovn_sim.sim with its slippage and commission) with stops of k x ADR20 instead of the fixed 400 points. Explore nights only (<= 2025-05-16).
DESCRIPTIVE, 0 counted tests (these nights were seen by the 2026-11-04 A1 study): a development map for the forward arm. Pass / bust probability by passProbability() of
scripts/learning_monitor_build.mjs (one copy of the account rule). Stages: test | run.   Usage: ./venv/bin/python3 scripts/fable_review_20261112/ovn_flow_stops.py <stage>"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tell_context', 'research_20261103'))
from ovn_sim import sim, load_days, SLIP
LAST = '2025-05-16'; EXIT_M = 870; KS = (0.5, 0.75, 1.0); SEED = 20261112; DRAWS = 10000; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def adr_of(rngs, dates, i, need=15):
    prior = [rngs[p] for p in dates[max(0, i - 20):i] if np.isfinite(rngs[p])]; return float(np.median(prior)) if len(prior) >= need else None

def boot(dates, v, draws=DRAWS, seed=SEED):
    ud = np.array(sorted(set(dates))); k = np.searchsorted(ud, dates); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(ud), (draws, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def run_tests():
    r = {'a': 100.0, 'b': np.nan, 'c': 300.0}; assert adr_of(r, ['a', 'b', 'c', 'd'], 3, need=2) == 200.0 and adr_of(r, ['a', 'b', 'c', 'd'], 3, need=3) is None
    x = dict(m=[0, 1, 2, 870], o=[100, 100, 90, 95], h=[101, 101, 91, 96], l=[99, 89, 89, 94], c=[100, 90, 90, 95])
    p, why = sim(x, 1, 100 + SLIP, 10, EXIT_M); assert why == 'STOP' and abs(p - (((100 + SLIP - 10) - SLIP - (100 + SLIP)) * 2 - 2)) < 1e-9, (p, why)   # the shared simulator, checked once
    print('unit tests: all pass')

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    DAY = load_days(); dates = sorted(d for d in DAY if d <= LAST); rngs = {}
    for d in dates:
        x = DAY[d]; m = np.array(x['m']); k = (m >= 570) & (m < 960); rngs[d] = float(np.max(np.array(x['h'])[k]) - np.min(np.array(x['l'])[k])) if k.sum() > 300 else np.nan
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'ovn_flow_stops_20261112', dataWindow: '2023-03..2025-05-16 explore', kind: 'EXPLORE', tests: 0, label: 'A43 overnight order-flow trade with ADR-scaled stops (descriptive development map)', script: 'scripts/fable_review_20261112/ovn_flow_stops.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A43', claimSlug: 'fable_ovn_flow_stops_20261112', ref: 'ovn_flow_stops_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    rows = []
    for i, d in enumerate(dates):
        x = DAY[d]; net = x['ask'] - x['bid']; adr = adr_of(rngs, dates, i)
        if adr is None or x['ask'] + x['bid'] <= 0 or net == 0: continue
        s = 1 if net > 0 else -1; m = np.array(x['m']); j0 = int(np.argmax(m >= 0)); en = x['o'][j0] + s * SLIP; row = dict(date=d, s=s, adr=adr)
        for name, pts in [(f'k{k}', k * adr) for k in KS] + [('fixed400', 400.0)]:
            p, why = sim(x, s, en, pts, EXIT_M); row[name] = p; row[name + '_why'] = why
        rows.append(row)
    D = pd.DataFrame(rows); D.to_csv(os.path.join(OUT, 'ovn_flow_stops_nights.csv'), index=False)
    arms = [f'k{k}' for k in KS] + ['fixed400']
    pj = os.path.join(OUT, 'ovn_flow_stops_pnls.json'); json.dump({a: D[a].round(2).tolist() for a in arms}, open(pj, 'w'))
    pp = subprocess.run(['node', '-e', f"import('./scripts/learning_monitor_build.mjs').then((m) => {{ const d = JSON.parse(require('fs').readFileSync('{pj}', 'utf8')); const o = {{}}; for (const [k, v] of Object.entries(d)) o[k] = m.passProbability(v); console.log(JSON.stringify(o)); process.exit(0); }})"], cwd=ROOT, capture_output=True, text=True)
    P = json.loads(pp.stdout.strip().split('\n')[-1]) if pp.returncode == 0 else {}
    if pp.returncode != 0: print('passProbability failed:', pp.stderr[-300:])
    print(f'{len(D)} explore nights {D.date.min()}..{D.date.max()} with a flow sign and an ADR20 (median ADR {D.adr.median():.0f} points); LONG {int((D.s == 1).sum())} / SHORT {int((D.s == -1).sum())}')
    for a in arms:
        v = D[a].values; b = boot(D.date.values, v); best = D.assign(v=v).sort_values('v', ascending=False).date.values[:5]; nb = v[~D.date.isin(best).values].mean(); h = len(D) // 2
        stopped = (D[a + '_why'].isin(['STOP', 'STOP_GAP'])).mean(); pr = P.get(a, {})
        print(f'  {a:9s}: {v.mean():+7.2f} dollars/trade [90%: {np.percentile(b, 5):+.1f}, {np.percentile(b, 95):+.1f}] | halves {v[:h].mean():+.1f} / {v[h:].mean():+.1f} | without 5 best nights {nb:+.1f} | worst {v.min():+.0f} | stopped {100 * stopped:.0f}% | win {100 * (v > 0).mean():.0f}% | pass {pr.get("pPass", float("nan")):.3f} bust {pr.get("pBust", float("nan")):.3f} undecided {pr.get("pUndecided", float("nan")):.3f} median days {pr.get("medianDaysToFinish")}')
    D['yr'] = D.date.str[:4]; print('  by year (k0.75 / fixed400): ' + ', '.join(f"{y} {g.k0_75.mean() if 'k0_75' in g else g['k0.75'].mean():+.1f} / {g.fixed400.mean():+.1f} ({len(g)})" for y, g in D.groupby('yr')))

if __name__ == '__main__': main()
