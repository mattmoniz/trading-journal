#!/usr/bin/env python3
"""Row 583 (docs/POC_JOIN_VWAP24_LIVE_CHECK_PREREG_20261215.md): the POC join's 24h-VWAP distance rule (IN = >= 0.10 ADR20 past the 24h VWAP in the
trade direction), checked ONCE on the live paper rows. Inputs from poc_join_vwap24_live_export.mjs. Run once:
scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_vwap24_live.py"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import poc_join_day_context as P  # noqa: E402  (day_boot_diff)
D = os.path.join(HERE, '..', '..', 'scratch', 'edge_plan', 'poc_join_vwap24_live'); LOOK = 1558; CUT = 0.10


def session_key(ts):
    """CME session date: bars from 18:00 ET belong to the next day's session."""
    return (ts + pd.Timedelta(hours=6)).dt.normalize()


def main():
    rp = os.path.join(D, 'result.json'); assert not os.path.exists(rp), 'already run (one look)'
    R = pd.DataFrame(json.load(open(os.path.join(D, 'rows.json')))); B = pd.DataFrame(json.load(open(os.path.join(D, 'bars.json'))))
    B['ts'] = pd.to_datetime(B.ts); B = B.sort_values('ts').reset_index(drop=True)
    for c in ('high', 'low', 'close', 'volume'): B[c] = B[c].astype(float)
    B['sess'] = session_key(B.ts); B['tp'] = (B.high + B.low + B.close) / 3.0
    rng = B.groupby('sess').agg(h=('high', 'max'), l=('low', 'min'), n=('ts', 'size')); rng = rng[rng.n >= 600]   # full sessions only for ADR20
    adr = (rng.h - rng.l).rolling(20, min_periods=20).mean().shift(1)
    R['fired'] = pd.to_datetime(R.fired_at.str[:19]); R['s'] = np.where(R.setup_type.str.endswith('LONG'), 1, -1); R['pnl'] = R.actual_pnl.astype(float)
    ts = B.ts.to_numpy(); out = []
    for r in R.itertuples():
        cut = r.fired.floor('min') - pd.Timedelta(minutes=1)          # last COMPLETED bar starts at floor(fired) - 1 min (cv-118)
        j = np.searchsorted(ts, np.datetime64(cut), 'right') - 1
        if j < 0 or (r.fired - B.ts[j]) > pd.Timedelta(minutes=5): out.append((np.nan, np.nan, 'no_bar')); continue
        sk = B.sess[j]; a = np.searchsorted(B.sess.to_numpy(), np.datetime64(sk), 'left'); seg = B.iloc[a:j + 1]
        vw = float((seg.tp * seg.volume).sum() / seg.volume.sum()) if seg.volume.sum() > 0 else np.nan
        A = float(adr.get(sk, np.nan)); x = r.s * (float(B.close[j]) - vw) / A if np.isfinite(A) and A > 0 else np.nan
        out.append((x, A, 'ok' if np.isfinite(x) else 'no_adr'))
    R['x'], R['adr'], R['st'] = zip(*out); ok = R.st == 'ok'
    print(f"rows {len(R)}, usable {int(ok.sum())} ({R.st.value_counts().to_dict()}); median ADR20 {np.nanmedian(R.adr):.0f}")
    Z = R[ok].reset_index(drop=True); IN = (Z.x >= CUT).to_numpy(); y = Z.pnl.to_numpy(); day = Z.fired.dt.normalize().to_numpy()
    Dd, p2, ci = P.day_boot_diff(y, IN, ~IN, day); p1 = p2 / 2 if Dd > 0 else 1 - p2 / 2
    passed = bool(p1 < 0.05 and y[IN].mean() > 0)
    print(f"IN (>= {CUT} ADR20 past 24h VWAP): n {IN.sum()}, ${y[IN].mean():+.2f}/trade (sum ${y[IN].sum():+.0f}) | OUT: n {(~IN).sum()}, ${y[~IN].mean():+.2f}/trade (sum ${y[~IN].sum():+.0f})")
    print(f"gap ${Dd:+.2f} (90% {ci[0]:+.2f}..{ci[1]:+.2f}), one-sided day-blocked p {p1:.3f} -> {'PASS' if passed else 'NOT CONFIRMED'}")
    beside = {}
    pre = (Z.fired < pd.Timestamp('2026-10-12')).to_numpy(); cash = Z.fired.dt.hour.mul(60).add(Z.fired.dt.minute).between(570, 959).to_numpy()
    for lab, m in (('before 10-12', pre), ('from 10-12', ~pre), ('cash', cash), ('overnight', ~cash)):
        beside[lab] = dict(n_in=int((IN & m).sum()), in_usd=float(y[IN & m].mean()) if (IN & m).any() else None, n_out=int((~IN & m).sum()), out_usd=float(y[~IN & m].mean()) if (~IN & m).any() else None)
        print(f"  {lab:12s} IN n {beside[lab]['n_in']:3d} {beside[lab]['in_usd'] if beside[lab]['in_usd'] is not None else float('nan'):+7.2f} | OUT n {beside[lab]['n_out']:3d} {beside[lab]['out_usd'] if beside[lab]['out_usd'] is not None else float('nan'):+7.2f}")
    for c in (0.05, 0.15):
        m = Z.x.to_numpy() >= c; print(f"  cutoff {c:.2f} (described): IN n {m.sum()} ${y[m].mean():+.2f} | OUT n {(~m).sum()} ${y[~m].mean():+.2f}")
    json.dump(dict(look=LOOK, rows=len(R), usable=int(ok.sum()), n_in=int(IN.sum()), in_usd=float(y[IN].mean()), out_usd=float(y[~IN].mean()), gap=Dd, ci90=ci, p_one=p1, passed=passed, beside=beside), open(rp, 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
