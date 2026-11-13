"""Prereg A53c (descriptive) of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "check even the levels that don't agree. Check all of them"): each Globex liquidity pull fire of 2026-07-15..11-12
labelled AGREE / DISAGREE / BOTH / NONE by the setups open at its signal, for the LEVEL set (GLOBEX_LEVEL / VALUE_FADE) and for ALL non-pull setup types. 0 counted tests.
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_gate_relation.py <test|count|run>"""
import os, sys, json, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
from globex_thirds import window_of, state_of
from globex_gate_windows import is_rth, NOW
from zlookback import boot_diff
import row34_counted as RC
R34 = os.path.join(ROOT, 'scratch', 'row34_20261112'); D34 = C.OUTD; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); LEVEL = ('GLOBEX_LEVEL', 'VALUE_FADE')


def relation(same, opp): return 'BOTH' if same and opp else ('AGREE' if same else ('DISAGREE' if opp else 'NONE'))

def all_rows():
    """every non-pull setup fired outside 09:30-16:00 (ACTIVE / SHADOW, cluster-primary); A1b applied when the row has an entry price and a stop (rows without them are kept: nothing to check)."""
    out = []; simA = L_.HoldSim(os.path.join(D34, 'a10_minute_bars.tsv')); simF = L_.HoldSim(os.path.join(R34, 'minute_bars_fresh.tsv'))
    def ok(sim, f, p0, stp):
        if p0 is None or stp is None: return True
        j = RC.first_after(sim, sim.ep(f)); return j < len(sim.T) and abs(float(sim.O[j]) - p0) <= abs(p0 - stp)
    lv = {r['id']: r for r in json.load(open(os.path.join(D34, 'row_levels.json')))}
    for r in json.load(open(os.path.join(D34, 'rows.json'))):
        if r['td'] < '2026-06-15' or r['origin_status'] not in ('ACTIVE', 'SHADOW'): continue
        f = datetime.datetime.fromisoformat(r['f'][:19]); L = lv.get(r['id']) or {}
        if is_rth(f) or not ok(simA, f, L.get('p0'), L.get('stp')): continue
        out.append((C.side_of(r['setup_type']), r['bet_class'] or 'NULL', f, datetime.datetime.fromisoformat(r['rs'][:19])))
    for l in open(os.path.join(R34, 'rows_fresh_allclasses.tsv')):
        i, st, bc, org, td, f, rs, p0, stp = l.rstrip('\n').split('\t'); f = datetime.datetime.fromisoformat(f[:19])
        if is_rth(f) or not ok(simF, f, float(p0) if p0 else None, float(stp) if stp else None): continue
        out.append((C.side_of(st), bc, f, datetime.datetime.fromisoformat(rs[:19]) if rs else NOW))
    return pd.DataFrame(out, columns=['side', 'bc', 'f', 'rs'])

def run_tests():
    assert relation(True, False) == 'AGREE' and relation(False, True) == 'DISAGREE' and relation(True, True) == 'BOTH' and relation(False, False) == 'NONE'
    print('unit tests: all pass')

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    import unified_exit_lock as U, depth_sessions as DS
    A = all_rows(); rows = []
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert X['date'] >= '2026-06-15'
        if 'skip' in X: continue
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
            if e['pop'] != 'V_GBX': continue
            a = e['a']; ts = C.wall(e['date'], e['en'][a]); op = A[(A.f < ts) & (ts < A.rs)]; s = e['s']
            lv = op[op.bc.isin(LEVEL)]; r = dict(date=e['date'], win=window_of(float(e['en'][a])), state=state_of(X['F']['pace'], a), lvl=relation((lv.side == s).any(), (lv.side == -s).any()), anyrel=relation((op.side == s).any(), (op.side == -s).any()),
                                                 agree_classes='|'.join(sorted(set(op[op.side == s].bc))))
            if st == 'run': r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], s, e['sd'], None)[0]
            rows.append(r)
    D = pd.DataFrame(rows); print(f'setup rows {len(A)} (by class {A.bc.value_counts().to_dict()}) | Globex fires {len(D)} | LEVEL relation {D.lvl.value_counts().to_dict()} | ALL relation {D.anyrel.value_counts().to_dict()}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_thirds_20261112', dataWindow: '2026-06-15..2026-11-12', kind: 'EXPLORE', tests: 0, label: 'A53c Globex pull fires by agree / disagree / both / none with open setups (descriptive)', script: 'scripts/fable_review_20261112/globex_gate_relation.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A53', claimSlug: 'fable_globex_thirds_20261112', ref: 'globex_gate_relation_20261112' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'globex_gate_relation_events.csv'), index=False)
    def cell(X):
        if len(X) < 2: return f'n/a (N {len(X)})'
        m = boot_diff(X.date.values, X.net.values, X.date.values, 0 * X.net.values, draws=4000); return f'{X.net.mean():+.2f} [{np.percentile(m, 5):+.1f}, {np.percentile(m, 95):+.1f}] (N {len(X)}, {X.date.nunique()} nights)'
    for col, lab in (('lvl', 'LEVEL setups'), ('anyrel', 'ALL setups')):
        print(f'\n{lab}:'); [print(f'  {k:9s} {cell(D[D[col] == k])}') for k in ('AGREE', 'BOTH', 'DISAGREE', 'NONE')]
    print('\nLEVEL relation by window (mean, N):')
    for w in ('ASIA', 'LONDON', 'PRE'): W = D[D.win == w]; print(f'  {w}: ' + ' | '.join(f"{k} {W[W.lvl == k].net.mean():+.2f} ({int((W.lvl == k).sum())})" for k in ('AGREE', 'BOTH', 'DISAGREE', 'NONE')))
    print('\nLEVEL relation by busyness (FAST = busier than usual for the hour; mean, N):')
    for sp in ('FAST', 'SLOW'): S = D[D.state == sp]; print(f'  {sp}: ' + ' | '.join(f"{k} {cell(S[S.lvl == k])}" for k in ('AGREE', 'BOTH', 'DISAGREE', 'NONE')))
    print('\nLEVEL relation by window x busyness (mean, N):')
    for w in ('ASIA', 'LONDON', 'PRE'):
        for sp in ('FAST', 'SLOW'): S = D[(D.win == w) & (D.state == sp)]; print(f'  {w:6s} {sp}: ' + ' | '.join(f"{k} {S[S.lvl == k].net.mean():+.2f} ({int((S.lvl == k).sum())})" for k in ('AGREE', 'BOTH', 'DISAGREE', 'NONE')))
    X = D[D.agree_classes != '']; print('\nfires with an agreeing setup, by agreeing classes (mean, N): ' + ', '.join(f'{k} {g.net.mean():+.2f} ({len(g)})' for k, g in X.groupby('agree_classes')))

if __name__ == '__main__': main()
