"""One-off backfill (2026-11-11, amendment A17): the CLASS columns of the day-structure log (otf_state, otf_class, side_class, ib_high, ib_low, sess_vwap, ctx_src, ctx_at on vacuum_live_events, migration scripts/migrate_vacuum_structure_20261111.mjs)
for the live rows stored before the writer in shadow.py was running, from each session's SAVED bar file (n0 = 0 because only the current session's arrays are passed, as in backfill_bar6_20261110.py) and the shared scripts/vacuum_live/structure_fill.py.
ctx_src = 'BACKFILL'. NEVER writes or prints an sh_* column (the hang-on outcome is BLIND until the single read of A17). A row whose stored signal close differs from the bar file's close at bar_idx is skipped and reported. Rows of a date with no bar file are left empty.
DRY PRINT by default; --write writes. Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_live/backfill_structure_20261111.py [--write]"""
import os, sys, importlib.util
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for sub in ('scripts/amt_tell_live', 'scripts/tick_microstructure', 'scripts', 'scripts/vacuum_sim'): sys.path.insert(0, os.path.join(ROOT, sub))
spec = importlib.util.spec_from_file_location('structure_fill', os.path.join(HERE, 'structure_fill.py')); SF = importlib.util.module_from_spec(spec); spec.loader.exec_module(SF)
import persist, features as Fm
WRITE = '--write' in sys.argv
conn = persist.connect(); cu = conn.cursor()
cu.execute("SELECT DISTINCT trade_date::text FROM vacuum_live_events WHERE otf_class IS NULL ORDER BY 1"); dates = [r[0] for r in cu.fetchall()]
tot = ok_n = skip = 0; by_otf = {}; by_side = {}
for d in dates:
    f = os.path.join(ROOT, 'scratch', 'argon_vacuum_live', 'priors', f'{d}.bars.tsv'); Sess = Fm.load_full(f) if os.path.exists(f) else None
    if Sess is None: print(d, 'no bar file; rows left empty'); continue
    en, h, l, c = Sess['en'], Sess['h'], Sess['l'], Sess['c']; nb = len(c); X = SF.PS.session_ctx(en, h, l, c, 0)
    cu.execute("SELECT id, track, bar_idx, direction, signal_close, fired_at FROM vacuum_live_events WHERE trade_date=%s AND otf_class IS NULL ORDER BY id", (d,)); rows = cu.fetchall()
    for rid, tr, k, dr, sc, fired in rows:
        tot += 1; a = int(k)
        if a >= nb or round(float(c[a]), 2) != round(float(sc), 2): skip += 1; print(f'  {d} id {rid}: signal close {sc} does not match the bar file at bar {a}; skipped'); continue
        x = SF.class_columns(en, h, l, c, 0, a, int(dr), tr == 'RTH', X); ok_n += 1
        by_otf[x['otf_class']] = by_otf.get(x['otf_class'], 0) + 1; by_side[x['side_class']] = by_side.get(x['side_class'], 0) + 1
        print(f"  {d} id {rid:>3} {tr:3} {fired:%H:%M} {'LONG ' if dr == 1 else 'SHORT'} close {float(sc):9.2f}  otf {x['otf_class']:7} state {x['otf_state']:+d}  side {str(x['side_class']):7}  ib_high {x['ib_high']}  ib_low {x['ib_low']}  vwap {x['sess_vwap']}")
        if WRITE: cu.execute("UPDATE vacuum_live_events SET otf_state=%s, otf_class=%s, side_class=%s, ib_high=%s, ib_low=%s, sess_vwap=%s, ctx_src='BACKFILL', ctx_at=now() WHERE id=%s AND otf_class IS NULL", (x['otf_state'], x['otf_class'], x['side_class'], x['ib_high'], x['ib_low'], x['sess_vwap'], rid))
    print(f'{d}: {len(rows)} rows')
if WRITE: conn.commit()
print(f'{tot} candidate rows, {ok_n} computed, {skip} skipped; otf_class {by_otf}; side_class {by_side}; ' + ('WRITTEN' if WRITE else 'dry print, nothing written (pass --write)'))
