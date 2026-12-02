"""Statistical Edge Model v2 labels (docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md section 3): GLOBEX events only, both directions, ONE shape:
symmetric stop / target at W = 0.40 x ADR20 placed from the FILL print (fire_sim.simulate_fire_anchored, Opus review M3), time barrier 120 minutes
after the decision (capped at the 17:00 close). Two bands in the same pass (hr-041): STRESS and REALISTIC, each simulated with its own delay and
trade-through at ZERO slippage (gross); the band's cost is added per outcome by labels.cost_pts at read time (one formula, S8).
BLIND BUILD: prints fill counts only. Usage: scratch/.venv/bin/python scripts/stat_model/labels_v2.py --root ES [--workers 5] [--dates ...]
[--w-adr 0.80 --h-min 240 --tag w080h240] (2026-12-01, T3 of docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md: other shapes to a tagged file)."""
import argparse
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import labels as LB  # noqa: E402  (store path, TICK, MAX_ENTRY_GAP_S, cost_pts)
import halt_calendar as HC  # noqa: E402  (v3 ALL mode: the ONE halt rule, docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md 7 H)
from labels import store, fills  # noqa: E402
from fire_sim import simulate_fire_anchored  # noqa: E402

W_ADR, H_MIN = 0.40, 120
BANDS = {'STRESS': fills.STRESS, 'REALISTIC': fills.REALISTIC}
GROSS = {k: fills.Band(f'{k}_GROSS', b.delay_s, 0, 0, b.through_ticks) for k, b in BANDS.items()}
SYM = 'NQ'


def rth_close_s(d, open_us, sec):
    """T8: the actual RTH close of session d in seconds from its open: 16:00 ET, or the last trade before 17:00 ET + 1 s on an early-close day
    (equity-index early closes stop trading at 13:00 / 13:15 ET; normal days trade on until 17:00)."""
    import zoneinfo
    et = zoneinfo.ZoneInfo('America/New_York')
    dd = pd.Timestamp(d)
    c16 = int(pd.Timestamp(dd.year, dd.month, dd.day, 16, 0, tzinfo=et).timestamp() * 1e6)
    c17 = int(pd.Timestamp(dd.year, dd.month, dd.day, 17, 0, tzinfo=et).timestamp() * 1e6)
    s16, s17 = (c16 - open_us) / 1e6, (c17 - open_us) / 1e6
    after = sec[(sec >= s16) & (sec < s17)]
    if len(after):
        return s16
    before = sec[sec < s16]
    return float(before.max() + 1.0) if len(before) else s16


def label_session(args):
    if len(args) == 2:                                    # the v2 forward shadow's call (forward_shadow.py: LV.SYM = 'NQ'; label_session((d, evd))): v2's shape
        d, ev = args
        shape = {'w': W_ADR, 'h': H_MIN, 'session': 'GLOBEX', 'sym': SYM}
    else:
        d, ev, shape = args                               # shape in the task tuple (Amendment 1 M6: never module globals)
    w_adr, h_min, session = shape['w'], shape['h'], shape['session']
    w_col = shape.get('w_col')
    s = store.load_session(d, shape['sym'])
    if s is None or len(s) == 0:
        return d, None
    sec, px = s.sec.to_numpy(float), s.price.to_numpy(float)
    open_us = store.session_open_utc_us(d)
    t_close = (store.session_close_utc_us(d) - open_us) / 1e6
    rth = session == 'RTH'
    allh = session == 'ALL'
    if rth:
        t_close = rth_close_s(d, open_us, sec)
    if allh:
        caps = HC.halt_caps_s(d, open_us, sec)
        s930, s1600 = HC._et_s(d, 9, 30, open_us), HC._et_s(d, 16, 0, open_us)
    rows = []
    for r in ev.itertuples():
        t_dec = (r.decision_ts.value // 1000 - open_us) / 1e6
        w_i = float(getattr(r, w_col)) if w_col is not None else w_adr
        dist = round(w_i * r.adr20 / fills.TICK) * fills.TICK
        if allh:                                          # v3: cut at the FIRST halt after the decision (16:15 pre-2021-06-28, early close, session end)
            t_close = HC.first_cap_after(caps, t_dec)
            if t_close is None:
                continue
        if t_dec >= t_close:
            continue
        for bname, band in GROSS.items():
            t_ent = t_dec + band.delay_s
            ie = int(np.searchsorted(sec, t_ent, side='left'))
            if ie >= len(sec) or sec[ie] - t_ent > LB.MAX_ENTRY_GAP_S:
                continue
            for side in (1, -1):
                rth_e = (s930 <= t_ent < s1600) if allh else rth          # gross labels: slippage 0, so this only records the band
                # fire_sim's time exit trades at the FIRST tick at/after t_end; at a halt that is the reopen print (a gap fill, 7 H). In ALL mode
                # t_end = the cap - 1 s = the last trade before the halt, so a halt-capped label exits on that trade (fire_sim itself unchanged).
                t_end = min(t_close - 1.0, t_dec + 60.0 * h_min) if allh else min(t_close, t_dec + 60.0 * h_min)
                out = simulate_fire_anchored(sec, px, t_dec, t_end, side, dist, dist, band, rth=rth_e)
                if not out['filled']:
                    continue
                row = (r.eid, side, bname, out['outcome'], side * (out['exit'] - out['entry']),
                       open_us + round(out['t_entry'] * 1e6), open_us + round(out['t_exit'] * 1e6), out['mfe_pts'], out['mae_pts'])
                if allh:                                  # S8: entry slip by the fill's time, exit slip by the exit's time (read time); the cap used (7 H)
                    row += (bool(s930 <= out['t_entry'] < s1600), bool(s930 <= out['t_exit'] < s1600), open_us + round(t_close * 1e6))
                rows.append(row)
    return d, rows


def build(root, workers, dates=None, tag=None, w=W_ADR, h=H_MIN, session='GLOBEX'):
    shape = {'w': w, 'h': h, 'session': session, 'sym': root}
    ev = pd.read_parquet(os.path.join(LB.SM, f'events_{root}.parquet'))
    ev['eid'] = np.arange(len(ev))
    if session != 'ALL':
        ev = ev[ev.session == session]
    ev['d'] = ev.trade_date.dt.strftime('%Y-%m-%d')
    if dates:
        ev = ev[ev.d.isin(dates)]
    out, missing = [], []
    with Pool(workers) as pool:
        for n, (d, rows) in enumerate(pool.imap_unordered(label_session, [(d, g, shape) for d, g in ev.groupby('d')], chunksize=4), 1):
            (missing.append(d) if rows is None else out.extend(rows))
            if n % 300 == 0:
                print(n, 'sessions', flush=True)
    cols = ['eid', 'side', 'band', 'outcome', 'gross_pts', 't_entry_us', 't_exit_us', 'mfe_pts', 'mae_pts']
    L = pd.DataFrame(out, columns=cols + (['rth_entry', 'rth_exit', 'cap_us'] if session == 'ALL' else []))
    for c, t in (('eid', 'int32'), ('side', 'int8'), ('gross_pts', 'float32'), ('mfe_pts', 'float32'), ('mae_pts', 'float32')):
        L[c] = L[c].astype(t)
    if tag:                                                          # tagged files carry their shape; train_v2 asserts it (M6)
        L['w_adr'], L['h_min'], L['session'] = w, h, session
    name = f'labels_v2_{root}' + (f'_{tag}' if tag else '') + ('_test' if dates else '') + '.parquet'
    store.atomic_write(os.path.join(LB.SM, name), lambda t: L.to_parquet(t, index=False))
    return L, missing, ev


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    ap.add_argument('--workers', type=int, default=5)
    ap.add_argument('--dates', nargs='*')
    ap.add_argument('--w-adr', type=float, default=None, help='bracket width in ADR20 (default 0.40 = v2); with --h-min and --tag for other shapes')
    ap.add_argument('--h-min', type=int, default=None, help='time barrier in minutes (default 120 = v2)')
    ap.add_argument('--tag', default=None, help='output labels_v2_<root>_<tag>.parquet (required when the shape differs from v2)')
    ap.add_argument('--session', choices=['GLOBEX', 'RTH', 'ALL'], default='GLOBEX',
                    help='RTH (T8): RTH events, cap at the actual RTH close; ALL (v3): every event, cut at the first halt (halt_calendar.py)')
    a = ap.parse_args()
    if (a.w_adr is not None or a.h_min is not None or a.session != 'GLOBEX') and not a.tag:
        sys.exit('a non-v2 shape needs --tag (never overwrite labels_v2_<root>.parquet)')
    if a.session != 'GLOBEX' and not a.tag:
        sys.exit('a non-Globex build needs --tag')
    w = a.w_adr if a.w_adr is not None else W_ADR
    h = a.h_min if a.h_min is not None else H_MIN
    store.TICKS = LB.store.TICKS
    print('shape W', w, 'H', h, 'session', a.session, 'tag', a.tag, flush=True)
    L, missing, ev = build(a.root, a.workers, a.dates, a.tag, w, h, a.session)
    print('labels', len(L), 'for', L.eid.nunique(), 'of', len(ev), a.session, 'events; sessions without ticks', len(missing), missing[:8])
    print('per band', L.band.value_counts().to_dict())          # fill counts only (blind build)
