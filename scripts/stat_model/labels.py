"""Statistical Edge Model, triple-barrier labels on ticks (docs/STAT_MODEL_DESIGN_20261130.md section 11 item 3; AFML ch. 3).
For every event (events.py) and BOTH directions, each barrier shape of the menu: symmetric profit / stop barrier at W x ADR20 from the decision price (the
crossing bar's close), time barrier H minutes after the decision (capped at the session's 17:00 ET close). Simulated on the stat-model tick store with the
ONE fill engine (scripts/msm/fire_sim.simulate_fire, hr-022): market entry (-1e9, 1e9 band, cv-126) after the STRESS delay measured from the bar CLOSE
(plan revision 2 item 6), stops fill at the first print through the trigger, targets need the STRESS trade-through. Slippage is set to zero here and
added back per outcome when R is computed, so the same label gives R at TODAY's cost (primary) and at the historical cost (sensitivity):
    cost_pts = commission (1 pt) + entry slip + exit slip unless the exit was the target limit.
Writes scratch/stat_model/labels_<ROOT>.parquet: event row id, side, W, H, outcome, gross_pts (side x (exit - entry), no costs), t_entry_utc, t_exit_utc
(label end, for purging / sample weights), mfe_pts, mae_pts. BLIND BUILD: prints fill counts only, never an outcome summary (hr-023: the reading
script logs the look). Usage: scratch/.venv/bin/python scripts/stat_model/labels.py --root NQ [--workers 6] [--dates d1 d2 ...]"""
import argparse
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402
import fills  # noqa: E402
from fire_sim import simulate_fire  # noqa: E402

store.TICKS = os.path.join(SM, 'ticks')                     # the stat-model store (tick_store.py --contracts roll); same layout, same loader
WIDTHS = (0.10, 0.20, 0.40)                                 # reports/stat_model_no_outcome_checks_NQ.json: 0.05 too costly at STRESS
HORIZONS_MIN = (30, 60, 120)
BAND = fills.STRESS
GROSS = fills.Band('STRESS_GROSS', BAND.delay_s, 0, 0, BAND.through_ticks)
SYM = 'NQ'
MAX_ENTRY_GAP_S = 300.0                                     # data-availability guard, not a trading rule


def cost_pts(outcome, rth, band=BAND):
    """Round-trip cost in points per label under `band`: commission + entry slip + exit slip unless the exit was the target limit.
    Vectorised (outcome / rth may be arrays); the ONE cost formula of the stat model (Opus review S8)."""
    outcome = np.asarray(outcome)
    slip = np.where(np.asarray(rth), band.slip(True), band.slip(False))
    return fills.COMMISSION_RT / 2.0 + slip + np.where(outcome == 'TARGET_HIT', 0.0, slip)


def label_session(args):
    d, ev = args
    s = store.load_session(d, SYM)
    if s is None or len(s) == 0:
        return d, None
    sec, px = s.sec.to_numpy(float), s.price.to_numpy(float)
    open_us = store.session_open_utc_us(d)
    t_close = (store.session_close_utc_us(d) - open_us) / 1e6
    rows = []
    for r in ev.itertuples():
        t_dec = (r.decision_ts.value // 1000 - open_us) / 1e6
        rth = r.session == 'RTH'
        t_ent = t_dec + BAND.delay_s
        ie = int(np.searchsorted(sec, t_ent, side='left'))
        if ie >= len(sec) or sec[ie] - t_ent > MAX_ENTRY_GAP_S:      # no tick near the entry time (missing evening file, halt, data gap): no label
            continue
        for side in (1, -1):
            for w in WIDTHS:
                dist = round(w * r.adr20 / fills.TICK) * fills.TICK
                stop, tgt = r.close - side * dist, r.close + side * dist
                for h in HORIZONS_MIN:
                    out = simulate_fire(sec, px, t_dec, min(t_close, t_dec + 60.0 * h), side, -1e9, 1e9, stop, tgt, GROSS, rth=rth)
                    if not out['filled']:
                        rows.append((r.eid, side, w, h, 'UNFILLED', np.nan, np.nan, np.nan, np.nan, np.nan))
                        continue
                    rows.append((r.eid, side, w, h, out['outcome'], side * (out['exit'] - out['entry']),
                                 open_us + int(out['t_entry'] * 1e6), open_us + int(out['t_exit'] * 1e6), out['mfe_pts'], out['mae_pts']))
    return d, rows


def build(root, workers, dates=None):
    global SYM
    SYM = root
    ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev))
    ev['d'] = ev.trade_date.dt.strftime('%Y-%m-%d')
    if dates:
        ev = ev[ev.d.isin(dates)]
    jobs = [(d, g) for d, g in ev.groupby('d')]
    out, missing = [], []
    with Pool(workers) as pool:
        for n, (d, rows) in enumerate(pool.imap_unordered(label_session, jobs, chunksize=4), 1):
            if rows is None:
                missing.append(d)
            else:
                out.extend(rows)
            if n % 200 == 0:
                print(n, 'sessions', flush=True)
    cols = ['eid', 'side', 'w_adr', 'h_min', 'outcome', 'gross_pts', 't_entry_us', 't_exit_us', 'mfe_pts', 'mae_pts']
    L = pd.DataFrame(out, columns=cols)
    for c, t in (('eid', 'int32'), ('side', 'int8'), ('w_adr', 'float32'), ('h_min', 'int16'), ('gross_pts', 'float32'), ('mfe_pts', 'float32'), ('mae_pts', 'float32')):
        L[c] = L[c].astype(t)
    name = f'labels_{root}.parquet' if not dates else f'labels_{root}_test.parquet'
    store.atomic_write(os.path.join(SM, name), lambda t: L.to_parquet(t, index=False))
    return L, missing, ev


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--dates', nargs='*')
    a = ap.parse_args()
    L, missing, ev = build(a.root, a.workers, a.dates)
    print('labels', len(L), 'for', L.eid.nunique(), 'of', len(ev), 'events; sessions without ticks', len(missing), missing[:10])
    print('filled share', round(float((L.outcome != 'UNFILLED').mean()), 4))    # fill counts only (blind build)
