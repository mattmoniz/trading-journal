"""Nightly forward labels of liquidity pull rows (prereg amendment A26 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; register rows 73 and 77). For every
vacuum_live_events row without a label: the A24 ES label (did ES move at least half as much as NQ over the ROC10 window, each in its own 60-minute sigma) and the A18b day
state on ETR (is the day running below its usual hourly ETR). Only the functions that produced the leads are used (hr-022). BLIND: prints counts only, joins no outcome.
A row whose session bars or ES/NQ minutes are not loaded yet is left for the next night, unless its session is more than 3 days old (then stored with a note).
Stages: test | run [--dry].   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_live/forward_labels.py run"""
import os, sys, datetime, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112', 'scripts/amt_tell_live'): sys.path.insert(0, os.path.join(ROOT, p))
FORWARD_FROM = '2026-11-12 08:00:00'; GIVE_UP_DAYS = 3; PAD_MIN = 75


def bar_ok(en, c, a, n0, bar_end_sec, signal_close):
    """The stored row and the rebuilt session agree: index inside the session, same bar end time, same close."""
    return n0 <= a < len(en) and abs(float(en[a]) - float(bar_end_sec)) < 1e-6 and (signal_close is None or abs(float(c[a]) - float(signal_close)) < 1e-6)

def es_window_sql(t0, t1):
    """Both bounds (cv-009); minutes from PAD_MIN before the window start (60 changes for sigma) to the end minute."""
    lo = (t0.floor('min') - pd.Timedelta(minutes=PAD_MIN)).strftime('%Y-%m-%d %H:%M:%S'); hi = (t1.floor('min') + pd.Timedelta(minutes=1)).strftime('%Y-%m-%d %H:%M:%S')
    es = ("SELECT b.ts, b.open::float AS open, b.close::float AS close FROM price_bars_es b JOIN es_front_calendar f ON f.trade_date = (CASE WHEN b.ts::time >= '18:00' THEN b.ts::date + 1 ELSE b.ts::date END) "
          "AND f.contract = b.contract AND NOT f.is_roll_day WHERE b.ts >= %s AND b.ts < %s ORDER BY b.ts")
    nq = "SELECT ts, open::float AS open, close::float AS close FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts"
    return (es, (lo, hi)), (nq, (lo, hi))

def run_tests():
    en = np.array([10., 20., 30., 40.]); c = np.array([1., 2., 3., 4.])
    assert bar_ok(en, c, 2, 1, 30.0, 3.0) and not bar_ok(en, c, 0, 1, 10.0, 1.0) and not bar_ok(en, c, 2, 1, 31.0, 3.0) and not bar_ok(en, c, 2, 1, 30.0, 3.25) and not bar_ok(en, c, 9, 1, 30.0, None)
    (es, ep), (nq, npar) = es_window_sql(pd.Timestamp('2026-11-12 10:05:10'), pd.Timestamp('2026-11-12 10:07:59'))
    assert ep == ('2026-11-12 08:50:00', '2026-11-12 10:08:00') and npar == ep and 'b.ts < %s' in es and 'ts < %s' in nq
    for mod in ('scripts/fable_review_20261112/es_shared.py', 'scripts/fable_review_20261111/vacuum_refill.py'):
        r = subprocess.run([sys.executable, os.path.join(ROOT, mod), 'test'], capture_output=True, text=True); assert r.returncode == 0 and 'all pass' in r.stdout, (mod, r.stdout[-300:], r.stderr[-300:])
    print('unit tests: all pass (forward_labels + es_shared + vacuum_refill helpers)')


def run(dry=False):
    import persist, depth_sessions as DS, es_shared as ESM
    from vacuum_refill import level_state, day_low_share, rth_window
    conn = persist.connect(); cu = conn.cursor()
    cu.execute("""SELECT e.id, e.trade_date::text, e.track, e.bar_idx, e.bar_end_sec::float, e.signal_close::float, e.direction, e.fired_at::text
                  FROM vacuum_live_events e WHERE NOT EXISTS (SELECT 1 FROM vacuum_forward_labels l WHERE l.event_id = e.id) ORDER BY e.trade_date, e.id""")
    todo = cu.fetchall()
    if not todo: print('nothing to label'); return
    dates = sorted({r[1] for r in todo}); byd = {d: [r for r in todo if r[1] == d] for d in dates}
    lo = (pd.Timestamp(dates[0]) - pd.Timedelta(days=45)).strftime('%Y-%m-%d'); hi = max(dates)
    prior = []; done = dict(stored=0, deferred=0, badbar=0); today = datetime.date.today()
    for X in DS.bar_sessions(lo, hi, DS.LIVE_SOURCES):
        d = X['date']
        if 'skip' in X:
            if d in byd: print(f'  {d}: session not built ({X["skip"]}); its {len(byd[d])} rows wait')
            continue
        P, n0, F, close = X['P'], X['n0'], X['F'], X['close']; en, c = P['en'], P['c']; etr = F['etr']
        if d in byd:
            rel = level_state(etr, en, n0, close, prior)
            for (eid, td, track, k, bes, sclose, dr, fat) in byd.pop(d):
                a = n0 + int(k); fwd = fat >= FORWARD_FROM; row = dict(event_id=eid, trade_date=td, track=track, fired_at=fat, forward=fwd, bar_check=False, es_z=None, nq_z=None, es_label=None, etr_rel=None, etr_day_share=None, etr_daylow=None, note=None)
                if not bar_ok(en, c, a, n0, bes, sclose): row['note'] = 'bar check failed: the rebuilt session does not match the stored bar'; done['badbar'] += 1
                else:
                    row['bar_check'] = True
                    if track == 'RTH' and rel is not None and np.isfinite(rel[a]):
                        sh = day_low_share(rel, en, n0, close, a); row.update(etr_rel=float(rel[a]), etr_day_share=sh, etr_daylow=bool(sh >= 0.5) if np.isfinite(sh) else None)
                    if a - 10 >= n0:
                        t0, t1 = ESM.ts_of(td, en[a - 10]), ESM.ts_of(td, en[a]); (es_sql, ep), (nq_sql, npar) = es_window_sql(t0, t1)
                        cu.execute(es_sql, ep); E = pd.DataFrame(cu.fetchall(), columns=['ts', 'open', 'close']); cu.execute(nq_sql, npar); N = pd.DataFrame(cu.fetchall(), columns=['ts', 'open', 'close'])
                        ez = ESM.zmove(ESM.frame_of(E), t0, t1, int(dr)) if len(E) else None; nz = ESM.zmove(ESM.frame_of(N), t0, t1, int(dr)) if len(N) else None
                        if ez is None or nz is None:
                            if (today - datetime.date.fromisoformat(td)).days <= GIVE_UP_DAYS: done['deferred'] += 1; continue   # ES not loaded yet: retry next night
                            row['note'] = 'ES or NQ minutes / sigma missing (roll day or gap)'
                        else: row.update(es_z=float(ez), nq_z=float(nz), es_label=ESM.label(ez, nz))
                    else: row['note'] = 'ROC10 window starts before the session'
                if not dry:
                    cu.execute("""INSERT INTO vacuum_forward_labels (event_id, trade_date, track, fired_at, forward, bar_check, es_z, nq_z, es_label, etr_rel, etr_day_share, etr_daylow, note)
                                  VALUES (%(event_id)s, %(trade_date)s, %(track)s, %(fired_at)s, %(forward)s, %(bar_check)s, %(es_z)s, %(nq_z)s, %(es_label)s, %(etr_rel)s, %(etr_day_share)s, %(etr_daylow)s, %(note)s)
                                  ON CONFLICT (event_id) DO NOTHING""", row)
                done['stored'] += 1
        w = rth_window(en, n0, close); prior.append((DS.Fm.hour_et(np.asarray(en, float)[w]), np.asarray(etr, float)[w]))
    if not dry: conn.commit()
    left = sum(len(v) for v in byd.values())
    print(f"labelled {done['stored']} rows ({done['badbar']} failed the bar check); deferred (ES not loaded yet) {done['deferred']}; rows whose session has no bar file yet {left}{' [DRY RUN: nothing written]' if dry else ''}")
    cu.execute("""SELECT count(*) FILTER (WHERE l.es_label = 'NQ_ONLY'), count(*) FILTER (WHERE l.es_label = 'SHARED'), count(*) FILTER (WHERE l.etr_daylow), count(*) FILTER (WHERE l.etr_daylow = FALSE)
                  FROM vacuum_forward_labels l JOIN vacuum_live_events e ON e.id = l.event_id WHERE l.forward AND e.taken AND l.track = 'RTH' AND e.outcome_at IS NOT NULL""")
    n_nq, n_sh, n_dl, n_ndl = cu.fetchone()
    print(f'FORWARD taken RTH rows with a final outcome (counts only, blind): NQ_ONLY {n_nq} / SHARED {n_sh} (read 1 at 60 NQ_ONLY) | DAYLOW {n_dl} / not {n_ndl} (read 2 at 60 on each side)')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'run': run_tests(); run(dry='--dry' in sys.argv)
    else: raise SystemExit('stage: test | run [--dry]')
