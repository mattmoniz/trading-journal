"""Row 34 amendment A2 (docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md, 2026-11-12): liquidity pull Globex fires while a same-direction Globex level row is OPEN (its live status at the signal), on the fresh window
2026-10-10..2026-11-12. T44a IN_GLOBEX_LEVEL, T44b IN_ANY_LEVEL (GLOBEX_LEVEL or VALUE_FADE fired in Globex). 2 counted tests, Holm 0.10. Inputs: scratch/row34_20261112/rows_fresh.tsv (no P&L column) and
minute_bars_fresh.tsv. Stages: test | count (labels only) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_sim/row34_globex_fresh.py <stage>"""
import os, sys, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
from zlookback import boot_diff
from pace_absolute import holm
from row34_counted import first_after
OUT = os.path.join(ROOT, 'scratch', 'row34_20261112'); LO, HI = '2026-10-10', '2026-11-12'; NOW = datetime.datetime(2026, 11, 13, 12, 0)


def load_rows(sim):
    out = []; drop = {}
    for l in open(os.path.join(OUT, 'rows_fresh.tsv')):
        i, st, bc, org, td, f, rs, p0, stp = l.rstrip('\n').split('\t')
        if not p0 or not stp: drop['no price / stop'] = drop.get('no price / stop', 0) + 1; continue
        f = datetime.datetime.fromisoformat(f[:19]); rs = datetime.datetime.fromisoformat(rs[:19]) if rs else NOW; p0, stp = float(p0), float(stp); j = first_after(sim, sim.ep(f))
        if j >= len(sim.T) or abs(float(sim.O[j]) - p0) > abs(p0 - stp): drop['A1b p0 off the market'] = drop.get('A1b p0 off the market', 0) + 1; continue
        out.append(dict(id=int(i), st=st, bc=bc, side=C.side_of(st), f=f, rs=rs))
    return pd.DataFrame(out), drop

def label(ts, side, R, classes):
    g = R[(R.side == side) & R.bc.isin(classes)]; return bool(((g.f < ts) & (ts < g.rs)).any())

def run_tests():
    R = pd.DataFrame([dict(side=1, bc='GLOBEX_LEVEL', f=datetime.datetime(2026, 10, 12, 20, 0), rs=datetime.datetime(2026, 10, 12, 21, 0)), dict(side=-1, bc='VALUE_FADE', f=datetime.datetime(2026, 10, 12, 20, 0), rs=datetime.datetime(2026, 10, 12, 22, 0))])
    t = datetime.datetime(2026, 10, 12, 20, 30)
    assert label(t, 1, R, ['GLOBEX_LEVEL']) and not label(t, -1, R, ['GLOBEX_LEVEL']) and label(t, -1, R, ['GLOBEX_LEVEL', 'VALUE_FADE'])
    assert not label(datetime.datetime(2026, 10, 12, 21, 0), 1, R, ['GLOBEX_LEVEL']), 'a row resolved at the signal time is not open'
    print('unit tests: all pass')

def onsets(with_outcome):
    import depth_sessions as DS, unified_exit_lock as U
    out = []
    for X in DS.bar_sessions(LO, HI, DS.LIVE_SOURCES, first='2026-06-15'):
        assert X['date'] >= '2026-06-15'
        if 'skip' in X: continue
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
            if e['pop'] != 'V_GBX': continue
            r = dict(date=e['date'], side=e['s'], ts=C.wall(e['date'], e['en'][e['a']]))
            if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
            out.append(r)
    return pd.DataFrame(out)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    sim = L_.HoldSim(os.path.join(OUT, 'minute_bars_fresh.tsv')); R, drop = load_rows(sim); V = onsets(st == 'run')
    V['in_gl'] = [label(t, s, R, ['GLOBEX_LEVEL']) for t, s in zip(V.ts, V.side)]; V['in_any'] = [label(t, s, R, ['GLOBEX_LEVEL', 'VALUE_FADE']) for t, s in zip(V.ts, V.side)]
    print(f'rows eligible {len(R)} (dropped {drop}) | Globex onsets {len(V)} on {V.date.nunique()} nights ({V.date.min()}..{V.date.max()}) | IN_GLOBEX_LEVEL {int(V.in_gl.sum())} on {V[V.in_gl].date.nunique()} nights, IN_ANY_LEVEL {int(V.in_any.sum())}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'row34_globex_inrow_fresh_20261112', dataWindow: '2026-10-10..2026-11-12 fresh', kind: 'EXPLORE', tests: 2, label: 'Row 34 A2: Globex liquidity pull fires inside an open same-direction Globex level row (T44a, T44b)', script: 'scripts/vacuum_sim/row34_globex_fresh.py', prereg: 'docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md#A2', claimSlug: 'row34_globex_inrow_fresh_20261112', ref: 'row34_globex_fresh_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    V.assign(ts=V.ts.astype(str)).to_csv(os.path.join(OUT, 'globex_fresh_onsets.csv'), index=False); mid = sorted(V.date.unique())[V.date.nunique() // 2]; res = []
    for col, lab in (('in_gl', 'T44a IN_GLOBEX_LEVEL'), ('in_any', 'T44b IN_ANY_LEVEL')):
        I, O = V[V[col]], V[~V[col]]; m = boot_diff(I.date.values, I.net.values, O.date.values, O.net.values); p = float(np.mean(m <= 0))
        best = I.groupby('date').net.sum().sort_values(ascending=False).index[:5]; h = [I[I.date < mid].net.mean(), I[I.date >= mid].net.mean()]; res.append((lab, I, O, m, p, h, I[~I.date.isin(best)].net.mean()))
    adj = holm(np.array([x[4] for x in res]))
    for (lab, I, O, m, p, h, nb), ad in zip(res, adj):
        print(f'COUNTED {lab}: IN {I.net.mean():+.2f} points (N {len(I)} on {I.date.nunique()} nights) minus OTHER {O.net.mean():+.2f} (N {len(O)}) = {I.net.mean() - O.net.mean():+.2f} [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} Holm {ad:.4f} | IN halves {h[0]:+.2f} / {h[1]:+.2f} | IN without 5 best nights {nb:+.2f} | MDE {2.12 * m.std():.2f} | LEAD {bool(ad < 0.10 and I.net.mean() > 0 and min(h) > 0 and nb > 0)}')
    print('  by fortnight IN_ANY / OTHER: ' + ', '.join(f"{k} {g[g.in_any].net.mean():+.1f} ({int(g.in_any.sum())}) / {g[~g.in_any].net.mean():+.1f}" for k, g in V.groupby(pd.to_datetime(V.date).dt.strftime('%m-') + np.where(pd.to_datetime(V.date).dt.day <= 15, 'a', 'b'))))
    print(f'  all Globex onsets on this window {V.net.mean():+.2f} (N {len(V)}); win share IN_ANY {100 * (V[V.in_any].net > 0).mean():.0f}% vs OTHER {100 * (V[~V.in_any].net > 0).mean():.0f}%')

if __name__ == '__main__': main()
