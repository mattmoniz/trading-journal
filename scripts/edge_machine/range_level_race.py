#!/usr/bin/env python3
"""Register row 685 (FROZEN prereg docs/RANGE_LEVEL_RACE_PREREG_20261218.md, family range_level_race_20261218): check B of the 1 to 3 month outlook.
Part 1 (1 counted test): the book's $/session (today's dollars = per unit of range) in WIDE vs QUIET range-level sessions, circular-shift placebo.
Part 2 (described): the FRESH 50K race inside each third, and the whole book's race with every dollar scaled by s (range s x today's, fixed floor).
Stages: selftest | counts (outcome-blind) | run (needs the look marker, logged first in its own call)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/range_level_race.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)
OUT = os.path.join(REPO, 'scratch', 'edge_machine', 'range_level_race'); os.makedirs(OUT, exist_ok=True)
LOOK, MINP, HALF, N_PLACEBO, MIN_SHIFT = 252, 126, pd.Timestamp('2021-01-01'), 500, 126
SCALES = (0.7, 0.85, 1.0, 1.15, 1.3, 1.5)


def thirds(adr):
    """0 QUIET / 1 NORMAL / 2 WIDE from the session's ADR20 percentile among the LOOK sessions before it (NaN under MINP earlier readings)."""
    a = np.asarray(adr, float); out = np.full(len(a), np.nan)
    for i in range(len(a)):
        prev = a[max(0, i - LOOK):i]; prev = prev[np.isfinite(prev)]
        if len(prev) < MINP or not np.isfinite(a[i]): continue
        pct = float((prev < a[i]).mean()); out[i] = 0.0 if pct < 1 / 3 else (2.0 if pct > 2 / 3 else 1.0)
    return out


def diff(x, lab):
    return float(x[lab == 2].mean() - x[lab == 0].mean())


def placebo(x, lab, n=N_PLACEBO, seed=685):
    """Circularly shifted labels (NaN positions move with them); two-sided p for |diff|."""
    rng = np.random.default_rng(seed); L = len(lab); real = abs(diff(x, lab)); ds = []
    for _ in range(n):
        k = int(rng.integers(MIN_SHIFT, L - MIN_SHIFT)); ds.append(diff(x, np.roll(lab, k)))
    ds = np.array(ds); return float((1 + (np.abs(ds) >= real).sum()) / (n + 1)), ds


def book():
    import down_week_sizing_race as DW
    days, ser, flag, week, PB = DW.q1_series()
    df = pd.read_parquet(os.path.join(PB.SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True)
    assert len(df) == len(days), 'session table and book differ in length'
    return pd.DatetimeIndex(days), ser, df.adr.to_numpy(float), PB


def selftest():
    ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    a = np.r_[np.full(200, 10.0), np.linspace(5, 20, 300)]; t = thirds(a)
    ok &= chk(np.isnan(t[:MINP]).all() and np.isfinite(t[MINP:]).all(), 'no reading before 126 earlier sessions')
    ok &= chk(t[-1] == 2.0 and t[205] == 0.0, 'rising ADR ends WIDE; a dip under the flat past reads QUIET')
    rng = np.random.default_rng(1); lab = rng.integers(0, 3, 2000).astype(float); x = rng.normal(0, 500, 2000)
    p0, _ = placebo(x, lab, 300); ok &= chk(p0 > 0.05, f'pure noise: placebo p {p0:.2f} not small')
    blocks = np.repeat(rng.integers(0, 3, 40), 50).astype(float); x2 = rng.normal(0, 500, 2000) + np.where(blocks == 2, 150.0, 0.0)
    p1, _ = placebo(x2, blocks, 300); ok &= chk(p1 < 0.05, f'planted +$150 in WIDE stretches: placebo p {p1:.3f} small')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


def counts():
    days, ser, adr, PB = book(); lab = thirds(adr)
    print(f'sessions {len(days)} {days.min().date()}..{days.max().date()}; reading on {int(np.isfinite(lab).sum())}; '
          f'QUIET {int((lab == 0).sum())} NORMAL {int((lab == 1).sum())} WIDE {int((lab == 2).sum())}; halves split at {HALF.date()}: '
          f'WIDE {int(((lab == 2) & (days < HALF)).sum())}/{int(((lab == 2) & (days >= HALF)).sum())}, QUIET {int(((lab == 0) & (days < HALF)).sum())}/{int(((lab == 0) & (days >= HALF)).sum())}')


def run():
    mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk): sys.exit('no look marker: log the look first, then write its id to ' + mk)
    import validate as QV
    look = int(open(mk).read().strip()); days, ser, adr, PB = book(); CB, TB, FRESH = PB.CB, PB.TB, PB.FRESH
    raw = sum(ser.values()); fresh = sum(TB.cut(v, FRESH[k]) for k, v in ser.items()); lab = thirds(adr)
    base = CB.run_race(fresh); assert abs(base[0] - 0.307) < 0.006 and abs(base[1] - 0.688) < 0.006, f'GATE: whole book must reproduce row 651 Q1 30.7 / 68.8, got {base}'
    print(f'look {look}; GATE PASS: whole book FRESH race {base[0]:.1%} pass / {base[1]:.1%} fail')
    ok = np.isfinite(lab); d = diff(raw[ok], lab[ok]); p, ds = placebo(raw[ok], lab[ok])
    h = (days < HALF)[ok]; dh = [diff(raw[ok][h], lab[ok][h]), diff(raw[ok][~h], lab[ok][~h])]
    same = all(np.sign(x) == np.sign(d) for x in dh)
    verdict = 'DIFFERS' if (p <= 0.05 and same) else ('LEAN' if (p <= 0.10 and same) else 'NOT SHOWN')
    per = {nm: dict(n=int((lab == v).sum()), usd=float(raw[lab == v].mean()), ci90=QV.block_ci(raw[lab == v]), race=[float(z) for z in CB.run_race(fresh[lab == v])])
           for nm, v in (('QUIET', 0.0), ('NORMAL', 1.0), ('WIDE', 2.0))}
    scale = {str(s): [float(z) for z in CB.run_race(fresh * s)] for s in SCALES}
    res = dict(look=look, gate=base, diff_wide_minus_quiet=d, placebo_p=p, placebo_q=[float(np.quantile(ds, q)) for q in (0.05, 0.5, 0.95)], halves=dh, verdict=verdict, thirds=per, scale_curve=scale,
               sessions=int(len(days)), with_reading=int(ok.sum()))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1)
    print(f"PART 1: WIDE minus QUIET {d:+.1f} $/session (today's dollars), placebo p {p:.3f} (placebo 5/50/95% {res['placebo_q'][0]:+.0f}/{res['placebo_q'][1]:+.0f}/{res['placebo_q'][2]:+.0f}), "
          f"halves {dh[0]:+.1f} / {dh[1]:+.1f} -> {verdict}")
    for nm, r in per.items():
        print(f"  {nm:6s} n {r['n']}: ${r['usd']:+.1f}/session (90% {r['ci90'][0]:+.0f}..{r['ci90'][1]:+.0f}); FRESH race inside it {r['race'][0]:.1%} pass / {r['race'][1]:.1%} fail")
    print('PART 2 (described): whole book FRESH race with every dollar x s (range s x today, $2,000 floor fixed):')
    for s, r in scale.items(): print(f'  s {s}: {r[0]:.1%} pass / {r[1]:.1%} fail / {r[2]:.1%} undecided')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    {'counts': counts, 'run': run}[st]()
