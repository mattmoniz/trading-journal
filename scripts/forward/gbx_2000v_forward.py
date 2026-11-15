"""FORWARD log B (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md): one frozen GBX 2000V liquidity-pull stream = Gemini's scratch/gemini_gbx_dynamic_study.py run UNCHANGED
(load_full_data_with_rolling_stats + run_dynamic_gates_velocity_exits); this file only captures the 'Dyn4: ADR20 <= Rolling 250d Median (50%)' H20 / Lock 30 list that function already
builds and reports trade dates from 2026-11-16. No orders. Usage: ulimit -v 6000000; ./venv/bin/python3 scripts/forward/gbx_2000v_forward.py [count|read]"""
import os, sys, io, json, contextlib, subprocess, datetime
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scratch')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
import gemini_gbx_dynamic_study as G
FORWARD_FROM, READ_AT, GATE = '2026-11-16', 60, 'Dyn4:   ADR20 <= Rolling 250d Median (50%)'
COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

def forward_events():
    captured = {}
    G.summarize_sub = lambda name, sub, *a, **k: captured.setdefault(name, list(sub))
    with contextlib.redirect_stdout(io.StringIO()):
        sessions, roll, reg = G.load_full_data_with_rolling_stats(); G.run_dynamic_gates_velocity_exits(sessions, roll, reg)
    assert GATE in captured, sorted(captured)
    return [e for e in captured[GATE] if e['date'] >= FORWARD_FROM], len(captured[GATE]), sessions[-1]['date']

def write_count(n, last):
    try: o = json.load(open(COUNTS))
    except Exception: o = {}
    o['gbx2000v'] = dict(n=n, target=READ_AT, since=FORWARD_FROM, last_session=last, updated=datetime.datetime.now(datetime.timezone.utc).isoformat()); json.dump(o, open(COUNTS, 'w'), indent=1)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'
    ev, n_all, last = forward_events(); write_count(len(ev), last)
    print(f'FORWARD GBX 2000V log since {FORWARD_FROM}: {len(ev)} / {READ_AT} trades (gate list over all history {n_all}; last session file {last}) [counts only]')
    if st != 'read': return
    if len(ev) < READ_AT: print(f'not due: {len(ev)} of {READ_AT}'); return
    js = "import('./scripts/lib/look_ledger.mjs').then(async (m) => { console.log('look logged: ' + await m.logLook({ family: 'gemini_gbx_2000v_20261113', dataWindow: 'forward from 2026-11-16', kind: 'FORWARD', tests: 1, label: 'Forward read B: GBX 2000V ADR20<=250d median H20 Lock30', script: 'scripts/forward/gbx_2000v_forward.py', prereg: 'docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md#B', ref: 'gbx_2000v_forward_read1' })); process.exit(0); })"
    r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True); print(r.stdout.strip().split('\n')[-1])
    if r.returncode != 0: return
    d = np.array([e['date'] for e in ev]); v = np.array([e['r_net'] for e in ev]); cf = np.array([e['cf_excess'] for e in ev]); days = np.unique(d)
    rng = np.random.default_rng(20261115); m = []
    for _ in range(10000):
        pick = rng.choice(days, len(days)); idx = np.concatenate([np.where(d == x)[0] for x in pick]); m.append(v[idx].mean())
    lo, hi = np.percentile(m, [5, 95]); print(f'mean {v.mean():+.2f} points [90%: {lo:+.2f}, {hi:+.2f}] N {len(v)} on {len(days)} nights | cf_excess {cf.mean():+.2f} | PASS {bool(lo > 0 and cf.mean() > 0)}')

if __name__ == '__main__': main()
