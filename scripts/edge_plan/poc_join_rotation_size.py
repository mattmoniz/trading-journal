#!/usr/bin/env python3
"""Row 582 (docs/POC_JOIN_ROTATION_SIZE_PREREG_20261215.md): the live POC rotation join function with rotation R = k x ADR20 (k 0.035 / 0.07 / 0.14 / 0.28),
row 317's recipe (+-0.25 ADR20, 120 min), Holm 0.10 over 4. Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_rotation_size.py"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import good_list_r2b as R2B  # noqa: E402
import validate as QV  # noqa: E402
V, Q, R2 = R2B.V, R2B.Q, R2B.R2
LOOK = 1554; KS = (0.035, 0.07, 0.14, 0.28); OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_rotation_size')


def main():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    B = V.frame('NQ', 'calib')
    # gate: the default path (no k) still reproduces row 318's saved events exactly (written to its own tagged files)
    E0 = R2B.poc_events(B, tag='_parity582'); S0 = pd.read_parquet(os.path.join(R2B.OUT, 'events_B2a.parquet')); S0 = S0[S0.cell == 'POC_JOIN']
    ok = len(E0) == len(S0) and (np.sort(E0.ns.to_numpy()) == np.sort(S0.ns.to_numpy())).all()
    print(f'GATE default poc_events == row 318 events: {len(E0)} vs {len(S0)}', 'PASS' if ok else 'FAIL'); assert ok
    adr_med = float(pd.Series(Q.adr20(B)).dropna().median()); res = {}
    for k in KS:
        E = R2B.poc_events(B, r_of_adr=k, tag=f'_k{k}').sort_values('ns').reset_index(drop=True); E.to_parquet(os.path.join(OUT, f'events_k{k}.parquet'))
        Z = V.rides(B, E, 0, R2.K, R2.HZ); Z.to_parquet(os.path.join(OUT, f'rides_k{k}.parquet')); r = R2.stat(Z)
        le = R2B.live_exit_each(B, E); le = le[np.isfinite(le)]
        sz = {f'{m}m': R2B.live_exit_each(B, E, stop=0.5 * k, minutes=m) for m in (60, 120)}
        usd = lambda y: float(2 * (np.nanmean(y) * R2.ADRS[0] - Q.COST))  # noqa: E731
        mag = Z.mag.to_numpy()
        r.update(k=k, pts_at_median_adr=k * adr_med, pts_at_910=k * 910.4, sessions=int(Z.trade_date.nunique()), per_session=float(len(Z) / max(1, Z.trade_date.nunique())),
                 live_exit_usd=usd(le), sized_exit_usd={m: usd(y) for m, y in sz.items()}, cash=[int((mag == 1).sum()), float(Z.ride[mag == 1].mean())], overnight=[int((mag == 0).sum()), float(Z.ride[mag == 0].mean())])
        d = Z.groupby('trade_date').ride.sum(); r['top5_share'] = float(d.nlargest(5).sum() / d.sum()) if d.sum() > 0 else float('nan')
        th = np.array_split(np.arange(len(Z)), 3); r['thirds'] = [float(Z.ride.to_numpy()[t].mean()) for t in th]
        res[str(k)] = r
    adj = QV.holm([res[str(k)]['p'] for k in KS])
    for k, q in zip(KS, adj):
        r = res[str(k)]; r['holm'] = float(q)
        r['survives'] = bool(q < 0.10 and abs(r['effect']) >= R2.FLOOR and r['halves'][0] * r['halves'][1] > 0 and np.sign(r['halves'][0]) == np.sign(r['effect']) and r['usd']['637.9'] > 0)
        print(f"k {k:5.3f} (~{r['pts_at_910']:.0f} pt at ADR 910; {r['pts_at_median_adr']:.0f} at the 2016-25 median) n {r['n']} ({r['per_session']:.1f}/session) effect {r['effect']:+.4f} p {r['p']:.4f} holm {q:.4f}"
              f" halves {r['halves'][0]:+.4f}/{r['halves'][1]:+.4f} 2023-25 {r['late'][1]:+.4f} ${r['usd']['637.9']:+.2f} | live exit ${r['live_exit_usd']:+.2f} sized exit 60m ${r['sized_exit_usd']['60m']:+.2f} 120m ${r['sized_exit_usd']['120m']:+.2f}"
              f" | cash {r['cash'][1]:+.4f} (n {r['cash'][0]}) overnight {r['overnight'][1]:+.4f} (n {r['overnight'][0]}) | thirds {' / '.join(f'{x:+.3f}' for x in r['thirds'])} top5 {r['top5_share']:.0%} | {'SURVIVES' if r['survives'] else 'no'}")
    json.dump(dict(look=LOOK, adr_median=adr_med, rows=res, survivors=[k for k in KS if res[str(k)]['survives']]), open(rp, 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
