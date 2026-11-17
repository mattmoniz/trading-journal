"""Tests for features_h2 (Head 2 inputs): (1) KDE value and slope vs a brute-force numeric evaluation over ALL prices; (2) signed Hawkes vs a hand loop; (3) PREFIX INVARIANCE:
features at each event computed from the full session equal those from a session truncated at the event time (store.LIVE injection, the live sidecar's path); (4) mirror: flipping aggressor sides negates h_lr.
Usage: scratch/.venv/bin/python scripts/msm/test_features_h2.py [date]"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, features_h2 as F

D = sys.argv[1] if len(sys.argv) > 1 else '2024-06-12'
ev = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet')); g = ev[ev.date == D]
assert len(g) >= 5, 'pick an explore date with events'
evs = list(zip(g.dec_sec.astype(float), g.close.astype(float), g.sigma.astype(float)))
s = store.load_session(D); sec, side, size, px = s.sec.values, s.side.values, s['size'].values, s.price.values
fails = 0

# (1) KDE vs brute force over every print (no windowing, no tick aggregation)
t, p, _ = evs[len(evs) // 2]; m = sec < t
for h in F.HS:
    k, v = F.vap(s[m]); f, fp = F.kde_at(k, v, float(v.sum()), p, h)
    x = px[m]; w = size[m].astype(float); z = (p - x) / h; phi = np.exp(-0.5 * z * z) / np.sqrt(2 * np.pi)
    fb = (w * phi).sum() / (h * w.sum()); eps = 1e-3
    fpb = (((w * np.exp(-0.5 * ((p + eps - x) / h) ** 2)).sum() - (w * np.exp(-0.5 * ((p - eps - x) / h) ** 2)).sum()) / (2 * eps)) / (np.sqrt(2 * np.pi) * h * w.sum())
    ok = np.isclose(f, fb, rtol=1e-9) and np.isclose(fp, fpb, rtol=1e-4, atol=1e-12); fails += not ok
    print(f'KDE h={h}: f {f:.6g} vs {fb:.6g}, slope {fp:.6g} vs {fpb:.6g}', 'OK' if ok else 'FAIL')

# (2) signed Hawkes vs a plain loop
for tau in F.TAUS:
    a, b = F.signed_hawkes(sec, side, size, t, tau)
    mm = (sec < t) & (sec >= t - 10 * tau); w = np.exp(-(t - sec[mm]) / tau)
    a2 = np.log((w[side[mm] > 0].sum() + 1) / (w[side[mm] < 0].sum() + 1)); b2 = np.log(((w * size[mm])[side[mm] > 0].sum() + 1) / ((w * size[mm])[side[mm] < 0].sum() + 1))
    ok = np.isclose(a, a2) and np.isclose(b, b2); fails += not ok; print(f'Hawkes tau={tau}: {a:.6f}/{b:.6f}', 'OK' if ok else 'FAIL')

# (3) prefix invariance through the live injection path
dates, codes = F.session_calendar()
prior = F.prior_same_contract(dates, dates.index(D), codes[D], codes)
full = pd.DataFrame(F.session_rows((D, evs, prior))).set_index('dec_sec')
bad = 0
for e in evs:
    tr = s[s.sec < e[0]].copy(); tr.attrs.update(s.attrs); store.LIVE[(D, 'NQ')] = tr
    r = pd.DataFrame(F.session_rows((D, [e], prior))).set_index('dec_sec'); store.LIVE.clear()
    a, b = full.loc[e[0], F.ALL].values.astype(float), r.loc[e[0], F.ALL].values.astype(float)
    if not np.allclose(a, b, equal_nan=True, rtol=0, atol=0): bad += 1
fails += bad > 0; print(f'prefix invariance: {len(evs) - bad}/{len(evs)} events identical', 'OK' if bad == 0 else 'FAIL')

# (4) mirror: flip aggressor sides -> h_lr and hv_lr negate exactly
for tau in F.TAUS:
    a, b = F.signed_hawkes(sec, side, size, t, tau); a2, b2 = F.signed_hawkes(sec, -side, size, t, tau)
    ok = np.isclose(a, -a2) and np.isclose(b, -b2); fails += not ok
print('mirror', 'OK' if fails == 0 else 'see above')
print('prior same-contract sessions:', len(prior), prior[:2], '...', prior[-2:]); print('missing share at this date:', round(float(full[F.ALL].isna().mean().mean()), 3))
print('ALL TESTS PASSED' if fails == 0 else f'{fails} FAILURES'); sys.exit(1 if fails else 0)
