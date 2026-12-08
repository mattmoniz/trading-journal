"""Register row 389 (family rotation_delta_watch_20261208; plan docs/ROTATION_DELTA_WATCH_PREREG_20261208.md). The user 2026-12-08: "wire it in where successful".
A paper WATCH log, no orders: every break and run break from FORWARD_FROM, BOTH sides, tagged with the factors rows 388 / 390 described: session delta with the trade, the broken
edge against yesterday's close, the prior day's direction, range width, and (overnight-range shorts) the rotation's delta. Thirds are taken against the REF same-side breaks before
each one (hr-003; the 2016-2025 cut-offs mis-tag today's tape). The SHORT side's mirror of row 390's factors is untested.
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
REF, REF_MIN = 40, 20   # thirds against the last REF same-side breaks before this one; fewer than REF_MIN = no tag
# AMENDED 2026-12-08 (before any forward break was logged; the user: "Wire them in both direction"): row 390's long-side factors, mirrored for shorts.
FACTORS = ('flow', 'place', 'width', 'rot')   # session delta with the trade; the broken edge beyond yesterday's close, with the trade; range width / ADR; rotation delta (overnight-range shorts only)


def rolling_thirds(side, v, use=None):
    """Causal: each value ranked against the REF same-side values BEFORE it (rows in time order). high / mid / low / unread; rows outside `use` are 'not tagged' and never enter the reference."""
    out, seen = [], {1.0: [], -1.0: []}
    for k, (s, x) in enumerate(zip(side, v)):
        if use is not None and not use[k]:
            out.append('not tagged'); continue
        ref = seen[s][-REF:]
        if not np.isfinite(x) or len(ref) < REF_MIN:
            out.append('unread')
        else:
            lo, hi = np.quantile(ref, [1 / 3, 2 / 3]); out.append('high' if x >= hi else 'low' if x <= lo else 'mid')
        if np.isfinite(x):
            seen[s].append(float(x))
    return out


def build(first_day, last_day=None):
    B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp(datetime.date.today())); assert B is not None, 'no bars'
    through = pd.Timestamp(B.trade_date.max()).date().isoformat(); _, Z, _, _, _ = BRF.OYC.book(B); td = pd.to_datetime(Z.trade_date)
    Z = Z[td.isin(BRF.completed(B)).to_numpy() & np.isfinite(Z.gross.to_numpy(float))].sort_values('ns').reset_index(drop=True)   # every break since HIST_FROM: the earlier ones are the reference only
    ns = B.ns.to_numpy(); grp = pd.factorize(pd.to_datetime(B.trade_date).astype(str) + '|' + B.contract.astype(str))[0]; ib = np.searchsorted(ns, Z.ns.to_numpy()); assert (ns[ib] == Z.ns.to_numpy()).all()
    side = Z.side.to_numpy(float); F, length = RD.flows(ns, B.high.to_numpy(float), B.low.to_numpy(float), np.nan_to_num(B.askv.to_numpy(float)), np.nan_to_num(B.bidv.to_numpy(float)), grp, ib, side)
    dc = B.groupby('trade_date').close.last(); dc.index = pd.to_datetime(dc.index); pos = dc.index.searchsorted(pd.to_datetime(Z.trade_date).values); c = dc.to_numpy()
    prev = np.where(pos >= 1, c[np.clip(pos - 1, 0, None)], np.nan); prev2 = np.where(pos >= 2, c[np.clip(pos - 2, 0, None)], np.nan); adr = Z.adr.to_numpy(float)
    edge = np.where(side == 1, Z.H.to_numpy(float), Z.L.to_numpy(float)); place = side * (edge - prev) / adr; width = (Z.H.to_numpy(float) - Z.L.to_numpy(float)) / adr; on_short = ((Z.cell == 'ON_BO').to_numpy()) & (side == -1)
    Z = Z.assign(flow=F[:, 2], flow_tag=rolling_thirds(side, F[:, 2]), place=place, place_tag=rolling_thirds(side, place), width=width, width_tag=rolling_thirds(side, width), rot=F[:, 0], rot_tag=rolling_thirds(side, F[:, 0], on_short),
                 prior_day_with=np.where(np.isfinite(prev2), side * (prev - prev2) > 0, False), rot_bars=length)
    Z['against'] = (Z.flow_tag == 'low').astype(int) + (Z.place_tag == 'low').astype(int) + (Z.width_tag == 'low').astype(int) + (~Z.prior_day_with).astype(int)
    td = pd.to_datetime(Z.trade_date); keep = td >= pd.Timestamp(first_day)
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    return Z[keep.to_numpy()].reset_index(drop=True), through


def counts(Z):
    return {} if not len(Z) else dict(long=int((Z.side == 1).sum()), short=int((Z.side == -1).sum()), against={str(k): int(n) for k, n in Z.against.value_counts().sort_index().items()},
                                      **{f'{f}_{t}': int(((Z[f + '_tag'] == t)).sum()) for f in FACTORS for t in ('high', 'mid', 'low', 'unread')})


COLS = ['trade_date', 'cell', 'ns', 'side', 'entry', 'gross', 'flow', 'flow_tag', 'place', 'place_tag', 'width', 'width_tag', 'rot', 'rot_tag', 'prior_day_with', 'against', 'rot_bars']


def log():
    os.makedirs(OUT, exist_ok=True); Z, through = build(FORWARD_FROM); Z[COLS].to_parquet(LOG)
    print(json.dumps(dict(bars_through=through, since=FORWARD_FROM, breaks=int(len(Z)), tags=counts(Z), check_by=CHECK_BY)))


def dry(last_n=8):
    Z, through = build('2026-10-01', (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).date().isoformat()); d = sorted(pd.to_datetime(Z.trade_date).unique())[-last_n:]; W = Z[pd.to_datetime(Z.trade_date).isin(d)]
    print(json.dumps(dict(bars_through=through, since_october=counts(Z), last_sessions=len(d), last_breaks=int(len(W)), flow_between_minus1_and_1=bool((Z.flow.abs().dropna() <= 1).all()), width_positive=bool((Z.width > 0).all()))))


def show():
    assert os.path.exists(LOG), 'no log yet: run the log stage after a close'
    if not os.path.exists(MARK):
        lk = RD.L.log_look(dict(family=FAMILY, dataWindow=f'{FORWARD_FROM}.. NQ forward, paper watch log (no orders)', kind='EXPLORE', tests=0, script='scripts/edge_plan/rotation_delta_forward.py', prereg=PREREG, claimSlug=CLAIM,
                                ref='register row 389', label="row 389: rows 388 / 390 factor tags on break and run's breaks, an open paper watch log (the user asked to wire it in); not evidence, decides nothing", notes={'reads': 'the watch log, on request'}))
        assert lk is not None, 'the look was not logged: nothing is shown'; open(MARK, 'w').write(str(lk))
    Z = pd.read_parquet(LOG); opened = os.path.exists(BRF.READ_PATH) or datetime.date.today().isoformat() > BRF.READ_BY; w = {'high': '+', 'mid': '=', 'low': '-', 'unread': '?', 'not tagged': ' '}
    print(f'breaks {len(Z)} since {FORWARD_FROM} | a watch log: not evidence | + with the trade, = middle, - against, ? no reading')
    for z in Z.itertuples(index=False):
        print(f"  {pd.Timestamp(z.trade_date).date()} {z.cell:6s} {'long ' if z.side == 1 else 'short'} flow {w[z.flow_tag]}  vs yesterday's close {w[z.place_tag]}  prior day {'+' if z.prior_day_with else '-'}  range {w[z.width_tag]}"
              + (f'  rotation flow {w[z.rot_tag]}' if z.rot_tag != 'not tagged' else '') + f'  | against: {z.against} of 4')
    for (sd, a), G in Z.groupby(['side', 'against']):
        print(f"{'long' if sd == 1 else 'short'}, {a} of 4 against: {len(G)} breaks" + (f', {(BRF.USD_PT * (G.gross - BRF.COST_PTS)).mean():+.1f} dollars a trade' if opened else ''))
    if not opened:
        print(f"dollars by tag hidden until break and run's own read ({BRF.READ_BY})")


if __name__ == '__main__':
    {'log': log, 'dry': dry, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
