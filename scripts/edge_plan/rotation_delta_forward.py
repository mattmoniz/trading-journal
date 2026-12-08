"""Register row 389 (family rotation_delta_watch_20261208; plan docs/ROTATION_DELTA_WATCH_PREREG_20261208.md). The user 2026-12-08: "wire it in where successful".
A paper WATCH log, no orders: every break and run break from FORWARD_FROM is tagged with row 388's delta readings (rotation_delta_breaks.flows, imported unchanged) and the two
cuts that looked best there: SHORT breaks of the overnight range by the rotation's delta, LONG breaks by the trade date's delta. Thirds are taken against the REF same-kind
breaks before each one (row 388's 2016-2025 cut-offs mis-tag today's tape: delta shares are smaller now; hr-003).
Rebuilt from bars on every run. The tags are shown on request; break and run's dollars by tag stay hidden until its own read. Not evidence, decides nothing.
  log   after a close: rebuild the log file (prints counts only)
  dry   wiring check on the last sessions BEFORE FORWARD_FROM: counts only
  show  the tags (dollars by tag only after break and run's read)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/rotation_delta_forward.py log|dry|show"""
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import break_run_forward as BRF  # noqa: E402
import rotation_delta_breaks as RD  # noqa: E402   (flows: the frozen reading)

FORWARD_FROM, CHECK_BY = '2026-12-08', '2027-01-19'
FAMILY = CLAIM = 'rotation_delta_watch_20261208'; PREREG = 'docs/ROTATION_DELTA_WATCH_PREREG_20261208.md'
OUT = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'rotation_delta_forward'); LOG, MARK = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'look.txt')
CUTS = {'ON_SHORT': ('ON_BO', -1.0, 0), 'LONG': (None, 1.0, 2)}   # (cell or None, side, column of flows)
REF, REF_MIN = 40, 20                                              # thirds against the last REF same-kind breaks before this one; fewer than REF_MIN = no tag


def kind(cell, side):
    for name, (c, s, col) in CUTS.items():
        if side == s and (c is None or cell == c):
            return name, col
    return 'none', -1


def tags(cells, side, F):
    """Causal: each break is ranked against the REF same-kind breaks BEFORE it (rows are in time order)."""
    cut, flow, tg, seen = [], [], [], {k: [] for k in CUTS}
    for c, s, f in zip(cells, side, F):
        name, col = kind(c, s); v = float(f[col]) if col >= 0 else float('nan'); ref = seen.get(name, [])[-REF:]
        if name == 'none':
            t = 'not tagged'
        elif not np.isfinite(v) or len(ref) < REF_MIN:
            t = 'unread'
        else:
            lo, hi = np.quantile(ref, [1 / 3, 2 / 3]); t = 'WITH' if v >= hi else 'WITHOUT' if v <= lo else 'middle'
        if name != 'none' and np.isfinite(v):
            seen[name].append(v)
        cut.append(name); flow.append(v); tg.append(t)
    return cut, flow, tg


def build(first_day, last_day=None):
    B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp(datetime.date.today())); assert B is not None, 'no bars'
    through = pd.Timestamp(B.trade_date.max()).date().isoformat(); _, Z, _, _, _ = BRF.OYC.book(B); td = pd.to_datetime(Z.trade_date)
    Z = Z[td.isin(BRF.completed(B)).to_numpy() & np.isfinite(Z.gross.to_numpy(float))].sort_values('ns').reset_index(drop=True)   # every break since HIST_FROM: the earlier ones are the reference only
    ns = B.ns.to_numpy(); grp = pd.factorize(pd.to_datetime(B.trade_date).astype(str) + '|' + B.contract.astype(str))[0]; ib = np.searchsorted(ns, Z.ns.to_numpy()); assert (ns[ib] == Z.ns.to_numpy()).all()
    side = Z.side.to_numpy(float); F, length = RD.flows(ns, B.high.to_numpy(float), B.low.to_numpy(float), np.nan_to_num(B.askv.to_numpy(float)), np.nan_to_num(B.bidv.to_numpy(float)), grp, ib, side)
    cut, flow, tg = tags(Z.cell, side, F); Z = Z.assign(cut=cut, flow=flow, tag=tg, rot_bars=length); td = pd.to_datetime(Z.trade_date); keep = td >= pd.Timestamp(first_day)
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    return Z[keep.to_numpy()].reset_index(drop=True), through


def counts(Z):
    return {f'{c}:{t}': int(n) for (c, t), n in Z.groupby(['cut', 'tag']).size().items()} if len(Z) else {}


def log():
    os.makedirs(OUT, exist_ok=True); Z, through = build(FORWARD_FROM)
    Z[['trade_date', 'cell', 'ns', 'side', 'entry', 'gross', 'cut', 'flow', 'tag', 'rot_bars']].to_parquet(LOG)
    print(json.dumps(dict(bars_through=through, since=FORWARD_FROM, breaks=int(len(Z)), tags=counts(Z), check_by=CHECK_BY)))


def dry(last_n=8):
    Z, through = build('2026-11-01', (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).date().isoformat()); d = sorted(pd.to_datetime(Z.trade_date).unique())[-last_n:]; Z = Z[pd.to_datetime(Z.trade_date).isin(d)]
    fl = Z.flow[Z.cut != 'none'].to_numpy(float)
    print(json.dumps(dict(bars_through=through, sessions_checked=len(d), breaks=int(len(Z)), tags=counts(Z), flow_between_minus1_and_1=bool((np.abs(fl[np.isfinite(fl)]) <= 1).all()), unread=int((Z.tag == 'unread').sum()))))


def show():
    assert os.path.exists(LOG), 'no log yet: run the log stage after a close'
    if not os.path.exists(MARK):
        lk = RD.L.log_look(dict(family=FAMILY, dataWindow=f'{FORWARD_FROM}.. NQ forward, paper watch log (no orders)', kind='EXPLORE', tests=0, script='scripts/edge_plan/rotation_delta_forward.py', prereg=PREREG, claimSlug=CLAIM,
                                ref='register row 389', label="row 389: row 388's delta tags on break and run's breaks, an open paper watch log (the user asked to wire it in); not evidence, decides nothing", notes={'reads': 'the watch log, on request'}))
        assert lk is not None, 'the look was not logged: nothing is shown'; open(MARK, 'w').write(str(lk))
    Z = pd.read_parquet(LOG); opened = os.path.exists(BRF.READ_PATH) or datetime.date.today().isoformat() > BRF.READ_BY; words = {'WITH': 'flow WITH the break', 'WITHOUT': 'flow NOT with it', 'middle': 'in between', 'unread': 'no reading', 'not tagged': 'not a tagged kind'}
    print(f'breaks {len(Z)} since {FORWARD_FROM} | a watch log: not evidence')
    for z in Z.itertuples(index=False):
        print(f"  {pd.Timestamp(z.trade_date).date()} {z.cell:6s} {'long ' if z.side == 1 else 'short'} {words[z.tag]}" + (f' ({z.flow:+.1%} of volume)' if np.isfinite(z.flow) else ''))
    for (c, t), G in Z[Z.cut != 'none'].groupby(['cut', 'tag']):
        print(f'{c} {t}: {len(G)} breaks' + (f', {(BRF.USD_PT * (G.gross - BRF.COST_PTS)).mean():+.1f} dollars a trade' if opened else ''))
    if not opened:
        print(f"dollars by tag hidden until break and run's own read ({BRF.READ_BY})")


if __name__ == '__main__':
    {'log': log, 'dry': dry, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
