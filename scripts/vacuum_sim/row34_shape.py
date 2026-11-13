"""Row 34 amendment A3 (docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md, 2026-11-12; user "Take on that shape more"): when a same-direction liquidity pull fires while a level setup is open, the level trade drops its
fixed target and exits like the pull (its 30-bar hold end, or the flatten), original stop kept (ARM S; S2 also takes the tighter of the two stops), against the row as fired (ARM R).
T45a VALUE_FADE RTH explore, T45b GLOBEX_LEVEL Globex 2026-06-15..11-12. Stages: test | count | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_sim/row34_shape.py <stage>"""
import os, sys, datetime, subprocess, collections
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
import row34_counted as RC
from pace_absolute import holm
OUT = RC.OUT; NEVER = 1e12
MIN = dict(RC.MIN, FRESH=os.path.join(OUT, 'minute_bars_fresh.tsv'))


def corpus_of(td): return 'EXPLORE' if td <= RC.LAST else ('G2026' if td <= '2026-10-09' else 'FRESH')

def run_tests():
    class S: pass
    s = S(); s.T = np.array([0, 60, 120, 180, 240]); s.O = np.array([100., 101, 103, 104, 99]); s.H = s.O + 1; s.Lo = s.O - 1
    assert RC.walk(s, 1, 1, 100.0, 95.0, NEVER, 181) == ('FLAT', 99.0, 4), 'no target: held to the first minute starting after the hold end'
    assert RC.walk(s, 1, 1, 100.0, 95.0, 102.0, 181)[0] == 'T1', 'with the row target it would have exited at t1'
    assert corpus_of('2025-05-16') == 'EXPLORE' and corpus_of('2026-10-09') == 'G2026' and corpus_of('2026-10-10') == 'FRESH'
    print('unit tests: all pass')

def load_all_rows(sims):
    rows = [r for r in RC.load_rows()]
    for l in open(os.path.join(OUT, 'rows_fresh_all.tsv')):
        i, st, bc, td, f, p0, stp, t1 = l.rstrip('\n').split('\t'); side = C.side_of(st); p0, stp, t1 = float(p0), float(stp), float(t1)
        if not (side * (t1 - p0) > 0 and side * (p0 - stp) > 0): continue
        f = datetime.datetime.fromisoformat(f[:19]); trk = 'RTH' if (f.hour * 60 + f.minute >= 570 and f.hour < 16) else 'GBX'
        rows.append(dict(id=int(i), st=st, bc=bc, td=td, f=f, side=side, p0=p0, stp=stp, t1=t1, trk=trk, corpus='FRESH'))
    out, drop = [], collections.Counter()
    for r in rows:
        r['corpus'] = corpus_of(r['td']); sim = sims[r['corpus']]; j = RC.first_after(sim, sim.ep(r['f']))
        if j >= len(sim.T) or abs(float(sim.O[j]) - r['p0']) > abs(r['p0'] - r['stp']): drop['A1b p0 off the market'] += 1; continue
        out.append(r)
    return out, drop

def pulls():
    import unified_exit_lock as U, depth_sessions as DS
    out = []
    def add(e):
        ei = e['ei']; out.append(dict(date=e['date'], side=e['s'], ts=C.wall(e['date'], e['en'][e['a']]), hold_end=C.wall(e['date'], e['en'][e['last']]), vstop=float(e['o'][ei]) - e['s'] * e['sd']))
    for e in U.vacuum_onsets():
        if '2023-11-16' <= e['date'] <= RC.LAST: add(e)
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert not (RC.SEALED[0] <= X['date'] <= RC.SEALED[1])
        if 'skip' not in X:
            for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']): add(e)
    P = pd.DataFrame(out).sort_values('ts').reset_index(drop=True); return P

def simulate(rows, P, sims, skips, wo):
    res = []; drop = collections.Counter(); byside = {s: P[P.side == s] for s in (1, -1)}
    for r in rows:
        sim = sims[r['corpus']]; f, side = r['f'], r['side']; flat = L_.flat_time(f); fe = sim.ep(flat)
        R = sim.c0(f, side, r['p0'], r['stp'], flat, tgt=r['t1'])
        if R is None: drop['bars end'] += 1; continue
        kind, tx, px = R
        if any((f.date() + datetime.timedelta(days=k)).isoformat() in skips[r['corpus']] for k in range(0, (tx.date() - f.date()).days + 2)): drop['roll week / stitching'] += 1; continue
        Q = byside[side]; c = Q[(Q.ts > f) & (Q.ts < tx) & (Q.ts < flat)]
        o = dict(id=r['id'], st=r['st'], bc=r['bc'], trk=r['trk'], corpus=r['corpus'], td=r['td'], rkind=kind, switched=len(c) > 0, R=RC.dollars(side, r['p0'], px) if wo else None, S=None, S2=None, skind=None)
        if len(c) and wo:
            c = c.iloc[0]; i0 = RC.first_after(sim, sim.ep(c.ts)); end = min(fe, sim.ep(c.hold_end) + 1)
            w = RC.walk(sim, i0, side, r['p0'], r['stp'], side * NEVER, end); s2 = max(r['stp'], c.vstop) if side == 1 else min(r['stp'], c.vstop); w2 = RC.walk(sim, i0, side, r['p0'], s2, side * NEVER, end)
            if w is None or w2 is None: drop['bars end (switch)'] += 1; continue
            o.update(S=RC.dollars(side, r['p0'], w[1]), skind=w[0], S2=RC.dollars(side, r['p0'], w2[1]))
        res.append(o)
    return pd.DataFrame(res), drop

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    sims = {k: L_.HoldSim(p) for k, p in MIN.items()}; skips = {k: L_.roll_skip_dates(p) for k, p in MIN.items()}; rows, d0 = load_all_rows(sims); P = pulls(); wo = st == 'run'
    if wo:
        r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'row34_level_shape_20261112', dataWindow: '2023-11-16..2025-05-16 explore + 2026-06-15..11-12', kind: 'EXPLORE', tests: 2, label: 'Row 34 A3: level setup switches to the liquidity pull exit when a pull fires its way (T45a VALUE_FADE RTH, T45b GLOBEX_LEVEL GBX)', script: 'scripts/vacuum_sim/row34_shape.py', prereg: 'docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md#A3', claimSlug: 'row34_level_shape_20261112', ref: 'row34_shape_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
        print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
        if r.returncode != 0: return
    res, drop = simulate(rows, P, sims, skips, wo); drop.update(d0)
    print(f'rows {len(res)} (dropped {dict(drop)}), pulls {len(P)}')
    cells = {'T45a': (res.bc == 'VALUE_FADE') & (res.trk == 'RTH') & (res.corpus == 'EXPLORE'), 'rep RTH 2026': (res.bc == 'VALUE_FADE') & (res.trk == 'RTH') & (res.corpus != 'EXPLORE'),
             'T45b': (res.bc == 'GLOBEX_LEVEL') & (res.trk == 'GBX') & (res.corpus != 'EXPLORE')}
    for k, m in cells.items(): X = res[m]; print(f'  {k}: rows {len(X)}, switched (a pull fired its way while open) {int(X.switched.sum())} on {X[X.switched].td.nunique()} days')
    if not wo: return
    res.to_csv(os.path.join(OUT, 'row34_shape_rows.csv'), index=False); stats = {}
    for k, m in cells.items():
        X = res[m & res.switched]; mid = sorted(X.td.unique())[X.td.nunique() // 2]; stats[k] = (X, RC.stat(X.td.values, (X.S - X.R).values, mid), RC.stat(X.td.values, (X.S2 - X.R).values, mid))
    adj = holm(np.array([stats['T45a'][1]['p'], stats['T45b'][1]['p']]))
    f_ = lambda s: f"{s['est']:+.2f} dollars [90%: {s['lo']:+.2f}, {s['hi']:+.2f}] (N {s['n']}) p {s['p']:.4f} | halves {s['h1']:+.2f} / {s['h2']:+.2f} | without 5 best days {s['nb']:+.2f} | MDE {s['mde']:.2f}"
    a, rep, b = stats['T45a'][1], stats['rep RTH 2026'][1], stats['T45b'][1]
    print(f"\nCOUNTED T45a VALUE_FADE RTH explore, S minus R: {f_(a)} Holm {adj[0]:.4f} | 2026 RTH replication {rep['est']:+.2f} [90%: {rep['lo']:+.2f}, {rep['hi']:+.2f}] (N {rep['n']}) | LEAD {bool(adj[0] < 0.10 and min(a['h1'], a['h2']) > 0 and a['nb'] > 0 and rep['est'] > 0)}")
    print(f"COUNTED T45b GLOBEX_LEVEL Globex 2026-06-15..11-12, S minus R: {f_(b)} Holm {adj[1]:.4f} | LEAD {bool(adj[1] < 0.10 and min(b['h1'], b['h2']) > 0 and b['nb'] > 0)}")
    for k in cells:
        X, s, s2 = stats[k]
        print(f"\nDESCRIPTIVE {k}: R {X.R.mean():+.2f} vs S {X.S.mean():+.2f} (S2 {X.S2.mean():+.2f}, S2 minus R {s2['est']:+.2f} [90%: {s2['lo']:+.2f}, {s2['hi']:+.2f}]) | win R {100 * (X.R > 0).mean():.0f}% S {100 * (X.S > 0).mean():.0f}% | S exits {X.skind.value_counts().to_dict()}")
        print('    S minus R by how R ended: ' + ', '.join(f'{kk} {(g.S - g.R).mean():+.2f} ({len(g)})' for kk, g in X.groupby('rkind')) + ' | by corpus: ' + ', '.join(f'{kk} {(g.S - g.R).mean():+.2f} ({len(g)})' for kk, g in X.groupby('corpus')))

if __name__ == '__main__': main()
