"""Picture examples for the field guide (situation 4, register row 362). Run only AFTER the look: it draws cases from the look's saved events
(scratch/edge_plan/grind_shakeout/events.parquet). It computes no new statistic. Cases are drawn by a fixed random seed in the TRUE proportion of
target / stop / timed exits among the situation's trades; none is picked by eye. One 'joined' case is added for contrast (ES or the VIX future went with the dip).

Usage: grind_shakeout_examples.py [n_cases=9]
Output: scratch/edge_plan/grind_shakeout/examples/case_XX_<date>_<exit>.png and cases.json."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import grind_shakeout as GS  # noqa: E402
from situation_chart import render  # noqa: E402

L = GS.L
OUT = os.path.join(GS.OUT, 'examples')
SEED = 362


def shares(n, why):
    """How many of n pictures each exit kind gets: its true share, largest remainders first, in a fixed order."""
    kinds = ['target', 'stop', 'time']; raw = np.array([(why == k).mean() * n for k in kinds]); base = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - base), kind='stable')[:n - base.sum()]:
        base[i] += 1
    return dict(zip(kinds, (int(x) for x in base)))


def pick(Ev, n):
    A = Ev[Ev.grind & (Ev.arm == 'refused')].sort_values('trade_date'); rng = np.random.default_rng(SEED); want = shares(n, A.pnl_why.to_numpy()); out = []
    for k, m in want.items():
        g = A[A.pnl_why == k]; out += list(g.index[np.sort(rng.choice(len(g), size=min(m, len(g)), replace=False))])
    J = Ev[Ev.grind & (Ev.arm == 'joined')].sort_values('trade_date')
    return out, ([int(J.index[rng.integers(len(J))])] if len(J) else []), want


def vx_bars(contract, lo_ns, hi_ns):
    p = os.path.join(GS.BARS_1M, f'{contract}_FUT_CFE.parquet')
    if contract is None or not os.path.exists(p):
        return None
    d = pd.read_parquet(p, columns=['high', 'low', 'close']); ns = GS._ns(d.index); keep = (ns >= lo_ns) & (ns <= hi_ns) & (ns < GS.CUT_NS)
    if not keep.any():
        return None
    q = lambda x: np.rint(d[x].to_numpy(float)[keep] / GS.VX_TICK).astype(np.int64)
    return pd.DataFrame({'ns': ns[keep], 'high': q('high'), 'low': q('low'), 'close': q('close')}).sort_values('ns')


def main(n=9):
    ep = os.path.join(GS.OUT, 'events.parquet'); assert os.path.exists(ep) and os.path.exists(os.path.join(GS.OUT, 'result.json')), 'the look has not been run: nothing to draw'
    Ev = pd.read_parquet(ep); assert Ev.trade_date.max() <= pd.Timestamp(GS.HI); os.makedirs(OUT, exist_ok=True)
    main_ix, joined_ix, want = pick(Ev, n); B, Vv, ES, VX, VXc, St = GS.load_all(); Z = GS.cash(B, Vv)
    o, h, l, c, et, td = (Z[x].to_numpy() for x in ('open', 'high', 'low', 'close', 'et', 'trade_date')); cases = []
    for num, ix in enumerate(main_ix + joined_ix, 1):
        r = Ev.loc[ix]; z = Z[Z.trade_date == r.trade_date]; a, b = int(z.ns.min()), int(z.ns.max())
        px, why, q = GS._exit(o, h, l, c, et, td, int(r.ie), int(r.stop), int(r.entry) + int(GS.RR * r.risk)); assert why == r.pnl_why and px - int(r.entry) == int(r.pnl), (ix, why, r.pnl_why)
        es = ES[(ES.ns >= a) & (ES.ns <= b)][['ns', 'et', 'high', 'low', 'close']]; vx = vx_bars(VXc.get(r.trade_date), a, b)
        ev = dict(ns_k=int(r.ns_k), ns_j=int(r.ns_j), ns_e=int(r.ns_e), ns_x=int(Z.ns.iloc[q]), entry=int(r.entry), stop=int(r.stop), risk=int(r.risk), pnl=int(r.pnl), pnl_why=str(r.pnl_why), arm=str(r.arm),
                  value_up=float(r.value_up), trade_date=pd.Timestamp(r.trade_date), cost_ticks=int(round(GS.COST_PTS / 0.25)))
        name = f"case_{num:02d}_{pd.Timestamp(r.trade_date).date()}_{r.pnl_why}{'_joined' if r.arm == 'joined' else ''}.png"
        render(z[['ns', 'et', 'open', 'high', 'low', 'close', 'vwap']], es if len(es) else None, vx, ev, os.path.join(OUT, name))
        cases.append(dict(file=name, date=str(pd.Timestamp(r.trade_date).date()), arm=str(r.arm), exit=str(r.pnl_why), pnl_ticks=int(r.pnl), usd_one_mnq_after_costs=(float(r.pnl) - GS.COST_PTS / 0.25) * 0.5, risk_ticks=int(r.risk),
                          value_up=None if np.isnan(r.value_up) else int(r.value_up)))
        print(name, cases[-1]['usd_one_mnq_after_costs'], flush=True)
    json.dump(dict(seed=SEED, wanted=want, cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 9)
