# Descriptive robustness of RIDE_RTH (look logged first): neighbouring settings of the frozen rule. Not a test, not for choosing a setting.
import sys, json, subprocess
R0 = '/home/mmoniz/trading-journal'
sys.path.insert(0, R0 + '/scripts/edge_plan'); sys.path.insert(0, R0 + '/scripts/quant')
import numpy as np, pandas as pd
import quiet_wakeup as Q, ease_asym as EA, cum_before_break as C
js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
    family=C.FAMILY, dataWindow='NQ+ES explore 2016-09-09..2025-05-16', kind='EXPLORE', tests=0,
    label='Descriptive robustness of look 856 RIDE_RTH: neighbouring percentile / lookback / market-state settings (no test, no selection)',
    script='scripts/edge_plan/cum_before_break_sens.py', prereg=C.PREREG, claimSlug=C.FAMILY, ref='cum_before_break_20261204_sens1', notes={'cells': 18})) + "); console.log('look ' + id); process.exit(0); })")
p = subprocess.run(['node', '-e', js], cwd=R0, capture_output=True, text=True)
if p.returncode != 0: raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-300:])
print(p.stdout.strip().split('\n')[-1], flush=True)
NS = C.NS_MIN
for root in ('NQ', 'ES'):
    B = EA.frame(root); R = C.cum_readings(B)
    ql = Q.prior_quantiles(R, 'q', [1 / 3, 1 / 2, 2 / 3]); q = R.q.to_numpy(float); ns, g = R.ns.to_numpy(), R._g.to_numpy()
    rth = (R.part == 'RTH').to_numpy()
    states = {'quiet third': q <= ql[:, 0], 'quiet half': q <= ql[:, 1], 'any state': np.isfinite(q), 'busy third': q >= ql[:, 2]}
    rows = []
    for L in (60, 120, 240):
        cd = R[f'CD{L}'].to_numpy(float)
        for pc in (0.98, 0.99, 0.995):
            qs = Q.prior_quantiles(R, f'CD{L}', [1 - pc, pc])
            with np.errstate(invalid='ignore'):
                s = np.where(cd >= qs[:, 1], 1, np.where(cd <= qs[:, 0], -1, 0))
            for st, m in states.items():
                keep, last = [], {}
                for i in np.flatnonzero((s != 0) & m & rth):
                    if g[i] in last and ns[i] - last[g[i]] < C.REFRACT * NS: continue
                    last[g[i]] = ns[i]; keep.append(i)
                T = R.iloc[keep][['ns', 'trade_date', 'clock', 'part', 'adr']].copy(); T['s'] = s[keep]; T['start_ns'] = T.ns + NS
                T = Q.ride(B, T); T = T[T.ride_a.notna()]
                am = T[T.clock < 720]; pm = T[T.clock >= 720]
                rows.append((L, pc, st, len(T), round(float(T.ride_a.mean()), 3), round(float(T.usd.mean()), 2), len(am), round(float(am.ride_a.mean()), 3) if len(am) else None, len(pm), round(float(pm.ride_a.mean()), 3) if len(pm) else None))
    print('=====', root, 'RTH (lookback, percentile, market state, n, ride, usd, before-noon n, ride, after-noon n, ride)')
    for r in rows: print('  ', r)
    del B, R
