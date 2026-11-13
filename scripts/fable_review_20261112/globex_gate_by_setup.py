"""Prereg A54b (descriptive) of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md: Globex liquidity pull fires of 2026-07-15..11-12 broken down by which setup TYPE was open at the fire (same / opposite direction). 0 tests.
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_gate_by_setup.py run"""
import os, sys, json, datetime, subprocess, re
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
from globex_gate_windows import is_rth, NOW
import row34_counted as RC
R34 = os.path.join(ROOT, 'scratch', 'row34_20261112'); D34 = C.OUTD; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')
base = lambda st: re.sub(r'_(LONG|SHORT)(_.*)?$', '', st)

def rows_typed():
    """= globex_gate_relation.all_rows() with the setup type kept (same filters: Globex-fired, ACTIVE / SHADOW, cluster-primary, A1b when prices exist)."""
    out = []; simA = L_.HoldSim(os.path.join(D34, 'a10_minute_bars.tsv')); simF = L_.HoldSim(os.path.join(R34, 'minute_bars_fresh.tsv'))
    def ok(sim, f, p0, stp):
        if p0 is None or stp is None: return True
        j = RC.first_after(sim, sim.ep(f)); return j < len(sim.T) and abs(float(sim.O[j]) - p0) <= abs(p0 - stp)
    lv = {r['id']: r for r in json.load(open(os.path.join(D34, 'row_levels.json')))}
    for r in json.load(open(os.path.join(D34, 'rows.json'))):
        if r['td'] < '2026-06-15' or r['origin_status'] not in ('ACTIVE', 'SHADOW'): continue
        f = datetime.datetime.fromisoformat(r['f'][:19]); L = lv.get(r['id']) or {}
        if is_rth(f) or not ok(simA, f, L.get('p0'), L.get('stp')): continue
        out.append((C.side_of(r['setup_type']), base(r['setup_type']), r['bet_class'] or 'NULL', f, datetime.datetime.fromisoformat(r['rs'][:19])))
    for l in open(os.path.join(R34, 'rows_fresh_allclasses.tsv')):
        i, st, bc, org, td, f, rs, p0, stp = l.rstrip('\n').split('\t'); f = datetime.datetime.fromisoformat(f[:19])
        if is_rth(f) or not ok(simF, f, float(p0) if p0 else None, float(stp) if stp else None): continue
        out.append((C.side_of(st), base(st), bc, f, datetime.datetime.fromisoformat(rs[:19]) if rs else NOW))
    return pd.DataFrame(out, columns=['side', 'st', 'bc', 'f', 'rs'])

def main():
    assert base('GLOBEX_VWAP_FADE_SHORT') == 'GLOBEX_VWAP_FADE' and base('ONH_FADE_LONG_TRAIL') == 'ONH_FADE' and base('PD_LOW_FADE_LONG') == 'PD_LOW_FADE'
    import unified_exit_lock as U, depth_sessions as DS
    A = rows_typed(); rec = []; n_f = 0
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_thirds_20261112', dataWindow: '2026-06-15..2026-11-12', kind: 'EXPLORE', tests: 0, label: 'A54b Globex pull fires by open setup type (descriptive)', script: 'scripts/fable_review_20261112/globex_gate_by_setup.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A54', claimSlug: 'fable_globex_thirds_20261112', ref: 'globex_gate_by_setup_20261112' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert X['date'] >= '2026-06-15'
        if 'skip' in X: continue
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
            if e['pop'] != 'V_GBX': continue
            a, s = e['a'], e['s']; ts = C.wall(e['date'], e['en'][a]); net = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], s, e['sd'], None)[0]; n_f += 1
            op = A[(A.f < ts) & (ts < A.rs)]
            if not len(op): rec.append(dict(fire=n_f, date=e['date'], st='(none open)', rel='-', net=net)); continue
            for (st, sd), _ in op.groupby(['st', 'side']): rec.append(dict(fire=n_f, date=e['date'], st=st, rel='SAME' if sd == s else 'OPPOSITE', net=net))
    R = pd.DataFrame(rec).drop_duplicates(['fire', 'st', 'rel']); R.to_csv(os.path.join(OUT, 'globex_gate_by_setup.csv'), index=False)
    print(f'{n_f} fires; setup rows {len(A)}; types {A.st.nunique()}')
    tab = R.groupby(['st', 'rel']).agg(mean=('net', 'mean'), n=('net', 'size'), nights=('date', 'nunique')).reset_index()
    rows_per_type = A.groupby('st').size()
    print(f"\n{'open setup type':32s}{'same dir: mean (fires, nights)':>34s}{'opposite dir: mean (fires, nights)':>38s}{'rows':>7s}")
    for st in tab.groupby('st').n.sum().sort_values(ascending=False).index:
        g = tab[tab.st == st].set_index('rel'); fmt = lambda k: (f"{g.loc[k, 'mean']:+7.2f} ({int(g.loc[k, 'n'])}, {int(g.loc[k, 'nights'])})" + ('  thin' if g.loc[k, 'n'] < 15 else '')) if k in g.index else '-'
        print(f"{st:32s}{fmt('SAME'):>34s}{fmt('OPPOSITE'):>38s}{int(rows_per_type.get(st, 0)):>7d}" if st != '(none open)' else f"{st:32s}{fmt('-'):>34s}")

if __name__ == '__main__': main()
