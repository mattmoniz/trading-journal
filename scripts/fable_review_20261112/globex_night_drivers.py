"""Prereg A54 (descriptive) of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "what was the difference on the successful nights?"): the liquidity pull's Globex fires split by time window,
busy session, alignment with the previous day session, day type, alignment with tonight's move, the gap, open level setups (2026) and weekday; explore and 2026 side by side. 0 counted tests.
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_night_drivers.py <test|count|run>"""
import os, sys, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_phase1 as C
from globex_thirds import window_of, state_of
from globex_gate_relation import relation, all_rows, LEVEL
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); LAST = '2025-05-16'; RTH0, RTH1 = 15.5 * 3600, 22 * 3600


def prev_rth(P, n0):
    """previous session's RTH bars (indices < n0, bar end 09:30-16:00 ET on that session's own clock): (open, close, high, low) or None."""
    en = np.asarray(P['en'][:n0], float); k = np.where((en > RTH0) & (en <= RTH1))[0]
    if len(k) < 20: return None
    return float(P['o'][k[0]]), float(P['c'][k[-1]]), float(np.max(P['h'][k])), float(np.min(P['l'][k]))

def features(P, n0, a, s, F):
    r = dict(win=window_of(float(P['en'][a])), busy=state_of(F['pace'], a)); pr = prev_rth(P, n0); o0 = float(P['o'][n0]); ca = float(P['c'][a])
    if pr:
        po, pc, ph, pl = pr; mv = pc - po; rng = ph - pl
        r['day_align'] = 'WITH' if np.sign(mv) == s else 'AGAINST'; r['day_type'] = 'TREND' if rng > 0 and abs(mv) / rng >= 0.5 else 'BALANCED'
        r['gap'] = 'WITH' if s * (o0 - pc) > 0 else 'AGAINST'
    r['night_align'] = 'WITH' if s * (ca - o0) > 0 else 'AGAINST'; return r

def run_tests():
    P = dict(en=np.r_[np.arange(30) * 600.0 + RTH0 + 60, [100.0, 200.0]], o=np.r_[np.full(30, 100.0), [110.0, 111.0]], c=np.r_[np.linspace(100, 120, 30), [111.0, 115.0]], h=np.r_[np.full(30, 121.0), [112, 116.0]], l=np.r_[np.full(30, 99.0), [109, 110.0]])
    assert prev_rth(P, 30) == (100.0, 120.0, 121.0, 99.0)
    f = features(P, 30, 31, 1, dict(pace=np.full(32, 0.2))); assert f['day_align'] == 'WITH' and f['day_type'] == 'TREND' and f['gap'] == 'AGAINST' and f['night_align'] == 'WITH' and f['busy'] == 'FAST', f
    print('unit tests: all pass')

def collect(wo):
    import unified_exit_lock as U, depth_sessions as DS
    A = all_rows(); rows = []
    def add(X, corpus):
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
            if e['pop'] != 'V_GBX': continue
            a, s = e['a'], e['s']; r = dict(corpus=corpus, date=e['date'], wd=datetime.date.fromisoformat(e['date']).strftime('%a'), **features(X['P'], X['n0'], a, s, X['F']))
            if corpus == 'G2026':
                ts = C.wall(e['date'], e['en'][a]); op = A[(A.f < ts) & (ts < A.rs) & A.bc.isin(LEVEL)]; r['level'] = relation((op.side == s).any(), (op.side == -s).any())
            if wo: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], s, e['sd'], None)[0]
            rows.append(r)
    for X in U.explore_sessions():
        if X['date'] <= LAST: add(X, 'EXPLORE')
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert not ('2025-05-17' <= X['date'] <= '2026-06-14')
        if 'skip' not in X: add(X, 'G2026')
    return pd.DataFrame(rows)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run')
    for c, g in D.groupby('corpus'): print(f'{c}: {len(g)} fires on {g.date.nunique()} nights; day features missing on {int(g.day_align.isna().sum())}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_thirds_20261112', dataWindow: '2023-04..2025-05-16 explore + 2026-07-15..11-12', kind: 'EXPLORE', tests: 0, label: 'A54 what separates good Globex nights for the liquidity pull (descriptive map)', script: 'scripts/fable_review_20261112/globex_night_drivers.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A54', claimSlug: 'fable_globex_thirds_20261112', ref: 'globex_night_drivers_20261112' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'globex_night_drivers_events.csv'), index=False); E, G = D[D.corpus == 'EXPLORE'], D[D.corpus == 'G2026']
    def line(col, keys):
        return ' | '.join(f"{k}: {E[E[col] == k].net.mean():+.2f} ({int((E[col] == k).sum())}) / {G[G[col] == k].net.mean():+.2f} ({int((G[col] == k).sum())})" for k in keys)
    print('\nmean net per fire, explore (N) / 2026 (N):')
    for col, keys in (('win', ('ASIA', 'LONDON', 'PRE')), ('busy', ('FAST', 'SLOW')), ('day_align', ('WITH', 'AGAINST')), ('day_type', ('TREND', 'BALANCED')), ('night_align', ('WITH', 'AGAINST')), ('gap', ('WITH', 'AGAINST')), ('wd', ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sun'))):
        print(f'  {col:11s} {line(col, keys)}')
    print('  level (2026 only): ' + ' | '.join(f"{k}: {G[G.level == k].net.mean():+.2f} ({int((G.level == k).sum())})" for k in ('AGREE', 'BOTH', 'DISAGREE', 'NONE')))
    print('\ncombinations, explore / 2026:')
    for a_, b_ in (('day_align', 'night_align'), ('day_type', 'day_align'), ('busy', 'night_align')):
        for ka in sorted(D[a_].dropna().unique()):
            print(f'  {a_}={ka}: ' + ' | '.join(f"{b_}={kb} {E[(E[a_] == ka) & (E[b_] == kb)].net.mean():+.2f} ({int(((E[a_] == ka) & (E[b_] == kb)).sum())}) / {G[(G[a_] == ka) & (G[b_] == kb)].net.mean():+.2f} ({int(((G[a_] == ka) & (G[b_] == kb)).sum())})" for kb in sorted(D[b_].dropna().unique())))
    for lab, X in (('explore', E), ('2026', G)):
        nights = X.groupby('date').net.sum().sort_values(ascending=False); tot = nights.sum()
        print(f'\n{lab}: total {tot:+.0f} points over {len(nights)} nights; 10 best nights {nights.iloc[:10].sum():+.0f}, 10 worst {nights.iloc[-10:].sum():+.0f}; winning nights {int((nights > 0).sum())} of {len(nights)}')
        W, L = X[X.date.isin(nights[nights > 0].index)], X[X.date.isin(nights[nights <= 0].index)]
        for col in ('busy', 'day_align', 'day_type', 'night_align', 'gap', 'win'):
            print(f'   share by {col}, winning nights vs losing nights: ' + ', '.join(f"{k} {100 * (W[col] == k).mean():.0f}% vs {100 * (L[col] == k).mean():.0f}%" for k in sorted(X[col].dropna().unique())))

if __name__ == '__main__': main()
