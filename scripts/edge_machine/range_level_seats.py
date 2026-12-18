#!/usr/bin/env python3
"""Register row 686 (FROZEN prereg docs/RANGE_LEVEL_SEATS_PREREG_20261218.md, family range_level_seats_20261218): check C of the 1 to 3 month outlook.
Per seat of row 651's Q1 book: mean $ per traded session WIDE minus QUIET range level; shared circular-shift null, Holm across seats + a max-statistic scan check.
Stages: selftest | counts (outcome-blind: trades per seat per third) | run (needs the look marker)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/range_level_seats.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import range_level_race as R  # noqa: E402  (book, thirds: hr-022)
OUT = os.path.join(R.REPO, 'scratch', 'edge_machine', 'range_level_seats'); os.makedirs(OUT, exist_ok=True)
N_SHIFT = 1000


def stat(x, traded, lab):
    """(WIDE - QUIET mean over traded sessions, t-like = diff / pooled SE)."""
    w, q = x[traded & (lab == 2)], x[traded & (lab == 0)]
    if len(w) < 5 or len(q) < 5: return np.nan, np.nan
    d = w.mean() - q.mean(); se = np.sqrt(w.var(ddof=1) / len(w) + q.var(ddof=1) / len(q)); return float(d), float(d / se) if se > 0 else np.nan


def scan(ser, lab, n=N_SHIFT, seed=686):
    seats = list(ser); real = {k: stat(ser[k], ser[k] != 0, lab) for k in seats}
    rng = np.random.default_rng(seed); L = len(lab); D = {k: [] for k in seats}; mx = []
    for _ in range(n):
        s = int(rng.integers(R.MIN_SHIFT, L - R.MIN_SHIFT)); lb = np.roll(lab, s); ts = []
        for k in seats:
            d, t = stat(ser[k], ser[k] != 0, lb); D[k].append(d); ts.append(abs(t) if np.isfinite(t) else 0.0)
        mx.append(max(ts))
    p = {k: float((1 + np.sum(np.abs(np.array(D[k])) >= abs(real[k][0]))) / (n + 1)) if np.isfinite(real[k][0]) else np.nan for k in seats}
    rmax = max(abs(real[k][1]) for k in seats if np.isfinite(real[k][1])); pscan = float((1 + np.sum(np.array(mx) >= rmax)) / (n + 1))
    return real, p, pscan


def selftest():
    ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    rng = np.random.default_rng(3); L = 2000; lab = np.repeat(rng.integers(0, 3, 40), 50).astype(float)
    mk = lambda eff: np.where(rng.random(L) < 0.2, rng.normal(0, 300, L) + np.where(lab == 2, eff, 0.0), 0.0)
    ser = {'a': mk(0.0), 'b': mk(0.0), 'c': mk(0.0)}; _, p, ps = scan(ser, lab, 300)
    ok &= chk(ps > 0.05 and min(p.values()) > 0.01, f'noise only: scan p {ps:.2f}, smallest seat p {min(p.values()):.3f}')
    ser['c'] = mk(250.0); _, p, ps = scan(ser, lab, 300)
    ok &= chk(ps < 0.05 and p['c'] < 0.05, f'planted +$250 on seat c in WIDE: scan p {ps:.3f}, seat c p {p["c"]:.3f}')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


def counts():
    days, ser, adr, PB = R.book(); lab = R.thirds(adr)
    for k, v in ser.items():
        t = v != 0; print(f"  {k}: trades {int(t.sum())}; QUIET {int((t & (lab == 0)).sum())} NORMAL {int((t & (lab == 1)).sum())} WIDE {int((t & (lab == 2)).sum())}")


def run():
    mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk): sys.exit('no look marker: log the look first, then write its id to ' + mk)
    import validate as QV
    look = int(open(mk).read().strip()); days, ser, adr, PB = R.book(); lab = R.thirds(adr); h = days < R.HALF
    real, p, pscan = scan(ser, lab); seats = list(ser); hp = dict(zip(seats, QV.holm([p[k] if np.isfinite(p[k]) else 1.0 for k in seats])))
    res = dict(look=look, scan_p=pscan, seats={})
    print(f'look {look}; scan check (largest |t| across {len(seats)} seats vs shifted labels): p {pscan:.3f}')
    for k in seats:
        x, t = ser[k], ser[k] != 0
        halves = [stat(x[h], t[h], lab[h])[0], stat(x[~h], t[~h], lab[~h])[0]]; d = real[k][0]
        same = all(np.isfinite(v) and np.sign(v) == np.sign(d) for v in halves)
        v = 'DIFFERS' if (hp[k] <= 0.05 and pscan <= 0.05 and same) else ('LEAN' if (p[k] <= 0.05 and same) else 'NOT SHOWN')
        thirds = {nm: (float(x[t & (lab == c)].mean()) if (t & (lab == c)).any() else None, int((t & (lab == c)).sum())) for nm, c in (('QUIET', 0), ('NORMAL', 1), ('WIDE', 2))}
        res['seats'][k] = dict(diff=d, t=real[k][1], p=p[k], holm=hp[k], halves=halves, verdict=v, thirds=thirds)
        print(f"  {k:4s} WIDE-QUIET {d:+7.1f} $/trade (t {real[k][1]:+.2f}) p {p[k]:.3f} Holm {hp[k]:.3f} halves {halves[0]:+.0f}/{halves[1]:+.0f} | "
              + ' '.join(f"{nm} {m:+.0f} (n {n})" for nm, (m, n) in thirds.items() if m is not None) + f' -> {v}')
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    {'counts': counts, 'run': run}[st]()
