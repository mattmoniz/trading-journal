"""Prereg A53b (descriptive) of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md: the row 108 level gate crossed with A53's Globex windows and session speed state, 2026-06-15..11-12 only (the gate does not exist
on explore). 0 counted tests. Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_gate_windows.py <test|count|run>"""
import os, sys, json, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
from globex_thirds import window_of, state_of
from zlookback import boot_diff
import row34_counted as RC
R34 = os.path.join(ROOT, 'scratch', 'row34_20261112'); D34 = C.OUTD; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); NOW = datetime.datetime(2026, 11, 13, 12, 0)


def is_rth(f): return f.hour * 60 + f.minute >= 570 and f.hour < 16

def level_rows():
    """Globex-fired GLOBEX_LEVEL / VALUE_FADE rows, ACTIVE / SHADOW, cluster-primary, A1b-eligible, with their open interval (fired, resolved)."""
    out = []; simA = L_.HoldSim(os.path.join(D34, 'a10_minute_bars.tsv')); simF = L_.HoldSim(os.path.join(R34, 'minute_bars_fresh.tsv'))
    def ok(sim, f, p0, stp): j = RC.first_after(sim, sim.ep(f)); return j < len(sim.T) and abs(float(sim.O[j]) - p0) <= abs(p0 - stp)
    lv = {r['id']: r for r in json.load(open(os.path.join(D34, 'row_levels.json')))}
    for r in json.load(open(os.path.join(D34, 'rows.json'))):
        if r['td'] < '2026-06-15' or r['bet_class'] not in ('GLOBEX_LEVEL', 'VALUE_FADE') or r['origin_status'] not in ('ACTIVE', 'SHADOW'): continue
        f = datetime.datetime.fromisoformat(r['f'][:19]); L = lv.get(r['id'])
        if is_rth(f) or not L or None in (L['p0'], L['stp']) or not ok(simA, f, L['p0'], L['stp']): continue
        out.append((C.side_of(r['setup_type']), f, datetime.datetime.fromisoformat(r['rs'][:19])))
    for l in open(os.path.join(R34, 'rows_fresh.tsv')):
        i, st, bc, org, td, f, rs, p0, stp = l.rstrip('\n').split('\t')
        if not p0 or not stp: continue
        f = datetime.datetime.fromisoformat(f[:19])
        if is_rth(f) or not ok(simF, f, float(p0), float(stp)): continue
        out.append((C.side_of(st), f, datetime.datetime.fromisoformat(rs[:19]) if rs else NOW))
    return pd.DataFrame(out, columns=['side', 'f', 'rs'])

def run_tests():
    assert is_rth(datetime.datetime(2026, 1, 2, 9, 30)) and not is_rth(datetime.datetime(2026, 1, 2, 9, 29)) and not is_rth(datetime.datetime(2026, 1, 2, 16, 0))
    print('unit tests: all pass')

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    import unified_exit_lock as U, depth_sessions as DS
    LR = level_rows(); rows = []
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert X['date'] >= '2026-06-15'
        if 'skip' in X: continue
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
            if e['pop'] != 'V_GBX': continue
            a = e['a']; ts = C.wall(e['date'], e['en'][a]); g = LR[LR.side == e['s']]
            r = dict(date=e['date'], win=window_of(float(e['en'][a])), state=state_of(X['F']['pace'], a), inn=bool(((g.f < ts) & (ts < g.rs)).any()))
            if st == 'run': r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
            rows.append(r)
    D = pd.DataFrame(rows); print(f'level rows {len(LR)} | Globex fires {len(D)} on {D.date.nunique()} nights, IN {int(D.inn.sum())} | IN by window ' + ', '.join(f"{w} {int((D.inn & (D.win == w)).sum())}" for w in ('ASIA', 'LONDON', 'PRE')))
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_thirds_20261112', dataWindow: '2026-06-15..2026-11-12', kind: 'EXPLORE', tests: 0, label: 'A53b row 108 level gate x Globex window x session speed (descriptive)', script: 'scripts/fable_review_20261112/globex_gate_windows.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A53', claimSlug: 'fable_globex_thirds_20261112', ref: 'globex_gate_windows_20261112' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'globex_gate_windows_events.csv'), index=False)
    def cell(X):
        if len(X) < 2: return f'n/a ({len(X)})'
        m = boot_diff(X.date.values, X.net.values, X.date.values, 0 * X.net.values, draws=4000); return f'{X.net.mean():+.2f} [{np.percentile(m, 5):+.1f}, {np.percentile(m, 95):+.1f}] (N {len(X)}, {X.date.nunique()} nights)'
    print(f'ALL: IN {cell(D[D.inn])} | OTHER {D[~D.inn].net.mean():+.2f} (N {int((~D.inn).sum())})')
    for w in ('ASIA', 'LONDON', 'PRE'):
        W = D[D.win == w]; print(f'{w}: IN {cell(W[W.inn])} | OTHER {W[~W.inn].net.mean():+.2f} (N {int((~W.inn).sum())})')
        for s in ('FAST', 'SLOW'): S = W[W.state == s]; print(f'   {s}: IN {cell(S[S.inn])} | OTHER {S[~S.inn].net.mean():+.2f} (N {int((~S.inn).sum())})')
    for s in ('FAST', 'SLOW'): S = D[D.state == s]; print(f'ALL windows {s}: IN {cell(S[S.inn])} | OTHER {S[~S.inn].net.mean():+.2f} (N {int((~S.inn).sum())})')

if __name__ == '__main__': main()
