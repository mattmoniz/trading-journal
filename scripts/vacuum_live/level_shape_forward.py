"""Forward shadow of row 34 A3 (prereg A3F, docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md, 2026-11-12; register row 109; user "Sure log it"): on LIVE level setups, what the trade would have made if it had dropped its
target and taken the liquidity pull's exit when a same-direction pull fired while it was open (S), against the row as fired (R). No orders, nothing written: recomputed from stored data each time.
Stages: count (blind: counts only) | read (ONCE, when 60 switched VALUE_FADE RTH rows exist; logs one FORWARD look first) | test.   Usage: ./venv/bin/python3 scripts/vacuum_live/level_shape_forward.py <stage>"""
import os, sys, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112', 'scripts/amt_tell_live'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
import row34_counted as RC
FORWARD_FROM = '2026-11-12 20:36:00'; READ_AT = 60; NEVER = 1e12   # FORWARD_FROM frozen in prereg A3F


def minutes(cu, lo, hi):
    """NQ minute bars (stamped at their start, cv-118) with BOTH bounds (cv-009), as a HoldSim."""
    cu.execute("SELECT ts, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts", (lo, hi)); B = cu.fetchall()
    s = L_.HoldSim.__new__(L_.HoldSim)
    s.T = np.array([np.datetime64(b[0]).astype('datetime64[s]').astype(np.int64) for b in B], dtype=np.int64); s.O, s.H, s.Lo, s.C = (np.array([b[k] for b in B], float) for k in (1, 2, 3, 4)); return s

def evaluate(cu):
    cu.execute("""SELECT id, setup_type, bet_class, trade_date::text, fired_at, price_at_detection::float, stop_level::float, t1_level::float FROM active_setups
                  WHERE fired_at >= %s AND setup_type !~ '^VACUUM_EXP' AND setup_type ~ '_(LONG|SHORT)' AND origin_status IN ('ACTIVE', 'SHADOW') AND is_cluster_primary
                  AND bet_class IN ('GLOBEX_LEVEL', 'VALUE_FADE') AND resolved_at IS NOT NULL AND price_at_detection IS NOT NULL AND stop_level IS NOT NULL AND t1_level IS NOT NULL ORDER BY fired_at""", (FORWARD_FROM,))
    rows = cu.fetchall()
    cu.execute("SELECT direction, fired_at, outcome_at, signal_close::float, etr::float FROM vacuum_live_events WHERE taken AND fired_at >= %s AND outcome_at IS NOT NULL ORDER BY fired_at", (FORWARD_FROM,))
    pulls = pd.DataFrame(cu.fetchall(), columns=['side', 'ts', 'hold_end', 'sc', 'etr'])
    if not rows: return pd.DataFrame()
    sim = minutes(cu, min(r[4] for r in rows) - datetime.timedelta(minutes=5), max(r[4] for r in rows) + datetime.timedelta(days=1, hours=2)); out = []
    for i, st, bc, td, f, p0, stp, t1 in rows:
        side = C.side_of(st); f = f.replace(microsecond=0); trk = 'RTH' if (f.hour * 60 + f.minute >= 570 and f.hour < 16) else 'GBX'
        if not (side * (t1 - p0) > 0 and side * (p0 - stp) > 0): continue
        j = RC.first_after(sim, sim.ep(f))
        if j >= len(sim.T) or abs(float(sim.O[j]) - p0) > abs(p0 - stp): continue                    # A1b: p0 off the market
        flat = L_.flat_time(f); fe = sim.ep(flat); R = sim.c0(f, side, p0, stp, flat, tgt=t1)
        if R is None: continue                                                                     # bars not loaded that far yet
        kind, tx, px = R; o = dict(id=i, st=st, bc=bc, trk=trk, td=td, rkind=kind, R=RC.dollars(side, p0, px), switched=False, S=None, S2=None)
        q = pulls[(pulls.side == side) & (pulls.ts > f) & (pulls.ts < tx) & (pulls.ts < flat)] if len(pulls) else pulls
        if len(q):
            c = q.iloc[0]; i0 = RC.first_after(sim, sim.ep(c.ts.to_pydatetime().replace(microsecond=0))); end = min(fe, sim.ep(c.hold_end.to_pydatetime().replace(microsecond=0)) + 1)
            vstop = c.sc - side * 2.5 * c.etr; s2 = max(stp, vstop) if side == 1 else min(stp, vstop)
            w = RC.walk(sim, i0, side, p0, stp, side * NEVER, end); w2 = RC.walk(sim, i0, side, p0, s2, side * NEVER, end)
            if w is None or w2 is None: continue
            o.update(switched=True, S=RC.dollars(side, p0, w[1]), S2=RC.dollars(side, p0, w2[1]))
        out.append(o)
    return pd.DataFrame(out)

def run_tests():
    class S: pass
    s = S(); s.T = np.array([0, 60, 120]); s.O = np.array([100., 102, 104]); s.H = s.O + 1; s.Lo = s.O - 1
    assert RC.walk(s, 1, 1, 100.0, 90.0, NEVER, 120) == ('FLAT', 104.0, 2) and RC.walk(s, 1, 1, 100.0, 90.0, NEVER, 121) is None and FORWARD_FROM >= '2026-11-12 20:36'
    print('unit tests: all pass')

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'; run_tests()
    if st == 'test': return
    import persist
    conn = persist.connect(); cu = conn.cursor(); D = evaluate(cu)
    def n_sw(bc, trk): return int(((D.bc == bc) & (D.trk == trk) & D.switched).sum()) if len(D) else 0
    nr, ng = n_sw('VALUE_FADE', 'RTH'), n_sw('GLOBEX_LEVEL', 'GBX')
    print(f'FORWARD level rows since {FORWARD_FROM}: {len(D)} | switched VALUE_FADE RTH {nr} / {READ_AT} (read), GLOBEX_LEVEL Globex {ng} (descriptive) [counts only]')
    if st != 'read': return
    if nr < READ_AT: print(f'not due: {nr} of {READ_AT}'); return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'row34_level_shape_20261112', dataWindow: 'forward from 2026-11-12 20:36', kind: 'FORWARD', tests: 1, label: 'Row 34 A3F forward read: level setup switches to the pull exit', script: 'scripts/vacuum_live/level_shape_forward.py', prereg: 'docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md#A3F', claimSlug: 'row34_level_shape_20261112', ref: 'row34_shape_forward_read1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    for bc, trk in (('VALUE_FADE', 'RTH'), ('GLOBEX_LEVEL', 'GBX')):
        X = D[(D.bc == bc) & (D.trk == trk) & D.switched]
        if len(X) < 2: print(f'{bc} {trk}: {len(X)} switched rows'); continue
        mid = sorted(X.td.unique())[X.td.nunique() // 2]; s = RC.stat(X.td.values, (X.S - X.R).values, mid)
        print(f"{bc} {trk}: S minus R {s['est']:+.2f} dollars [90%: {s['lo']:+.2f}, {s['hi']:+.2f}] (N {s['n']}) | halves {s['h1']:+.2f} / {s['h2']:+.2f} | without 5 best days {s['nb']:+.2f} | S2 minus R {(X.S2 - X.R).mean():+.2f} | PASS {bool(s['lo'] > 0 and s['nb'] > 0)}")

if __name__ == '__main__': main()
