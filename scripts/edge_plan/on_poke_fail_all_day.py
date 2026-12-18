#!/usr/bin/env python3
"""Register row 666 (explore, ONE counted test; prereg docs/ON_POKE_FAIL_ALL_DAY_EXPLORE_20261217.md, look 1749): the user's overnight high / low poke-and-fail
over the whole cash session. Reuses row 363's real code (failed_breaks.py: find / refusals / context / score) with situation S1's poke window widened to 09:30-15:00.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_poke_fail_all_day.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402
OUT = os.path.join(FB.V.ROOT, 'scratch', 'edge_plan', 'on_poke_fail_all_day')


def S(X):
    x = X.gross.to_numpy(); r = FB.L.summary(x, np.full(len(X), FB.COST_NOW), X.trade_date.to_numpy(), FB.HALF, (), X.adr.to_numpy())
    w = X.pnl_why; r.update(target=float((w == 'target').mean()), stop=float((w == 'stop').mean()), timed=float((w == 'time').mean()), R_mean=float(X.R.mean()),
                           usd_at_910=float((x.mean() - FB.COST_NOW) * FB.ADR_NOW * 2.0), risk_adr_median=float(X.risk_adr.median()))
    return r


def run():
    os.makedirs(OUT, exist_ok=True); FB.WIN['S1'] = (570, 900)
    B = FB.L.load('NQ', FB.LO, FB.HI); Vv = FB.GS.volumes('NQ', FB.LO, FB.HI); ES = FB.L.load('ES', FB.LO, FB.HI)
    Z = FB.GS.cash(B, Vv); T = FB.L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); R = FB.refs(B, Z, T); del B
    E = FB.find(Z, T, R, 'S1'); Ev = FB.context(Z, FB.refusals(E, R, ES, {}), R); Ev['risk_adr'] = Ev.risk / Ev.adr; del ES
    Ev = FB.score(Z, Ev); assert Ev.trade_date.max() <= pd.Timestamp(FB.HI)
    import down_week_one_way_vault as DW
    D = DW.days('NQ', 'calib')[['trade_date', 'down']]; D['trade_date'] = pd.to_datetime(D.trade_date); Ev = Ev.merge(D, on='trade_date', how='left')
    Ev.to_parquet(os.path.join(OUT, 'events.parquet'))
    r = S(Ev); passed = r['mean'] > 0 and r['p_one'] <= 0.05 and min(r['halves']) > 0
    print(f"events {len(Ev)} ({Ev.trade_date.min().date()}..{Ev.trade_date.max().date()}); poke start minutes {int(Ev.et_k.min())}..{int(Ev.et_k.max())}")
    print(f"COUNTED all pokes: after cost {r['mean']:+.4f} ADR20 (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p_one']:.3f}; halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}; "
          f"target {r['target']:.3f} / stop {r['stop']:.3f} / time {r['timed']:.3f}; ~${r['usd_at_910']:+.2f} a trade at ADR20 910 -> {'PASS' if passed else 'NOT SHOWN'}")
    pk = Ev['et_k']
    desc = {}
    if pk is not None:
        desc['first_half_hour'] = S(Ev[pk < 600]) if (pk < 600).sum() >= 5 else None; desc['after_10'] = S(Ev[pk >= 600]) if (pk >= 600).sum() >= 5 else None
    for a in ('refused', 'joined'): desc[a] = S(Ev[Ev.arm == a]) if (Ev.arm == a).sum() >= 5 else None
    desc['under_low_long'] = S(Ev[Ev.f == 1]); desc['over_high_short'] = S(Ev[Ev.f == -1])
    desc['after_down_week'] = S(Ev[Ev.down == 1]); desc['after_up_week'] = S(Ev[Ev.down == 0])
    for k, v in desc.items():
        if v: print(f"  {k}: n {v['n']} after cost {v['mean']:+.4f} (p {v['p_one']:.3f}) target {v['target']:.3f} ~${v['usd_at_910']:+.2f}")
    json.dump(dict(main=r, desc=desc, passed=bool(passed), cols=list(Ev.columns)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), mean=r['mean'], p=r['p_one'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
