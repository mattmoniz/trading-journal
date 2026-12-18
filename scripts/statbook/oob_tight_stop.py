"""OOB ORB with a stop that fits the $200 cap (register row 684, FROZEN prereg docs/OOB_ORB_TIGHT_STOP_PREREG_20261217.md, family oob_orb_tight_stop_20261217).

The live scanner's fire (lean_test2.oob_day, width filter off) walked with four smaller brackets (context_exits.walk), NQ 2016-10-07..2025-05-16, EXPLORE.
Stages:  selftest  synthetic only.   counts  outcome-blind fire counts.   run  needs the look marker (log the look first, in its own call).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/statbook/oob_tight_stop.py <stage>
"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)

FAMILY = 'oob_orb_tight_stop_20261217'; PREREG = 'docs/OOB_ORB_TIGHT_STOP_PREREG_20261217.md'; SCRIPT = 'scripts/statbook/oob_tight_stop.py'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'oob_tight_stop'); os.makedirs(OUT, exist_ok=True)
LO, HI, HALF = pd.Timestamp('2016-10-07'), pd.Timestamp('2025-05-16'), pd.Timestamp('2023-01-01')
R0, NBAR, LAST = 570, 390, 384            # 09:30 = bar 0; 15:54 = bar 384
USD_PT, SLIP_PT, COMM, CAP_PTS = 2.0, 0.5, 2.0, 100.0
VERSIONS = ('V1', 'V2', 'V3', 'V4'); REF = 'REF'
PLACEBO_N, BOOT_REPS = 2000, 4000


def bracket(v, e, s, orh, orl, a_day):
    """(stop, target or None, stop distance) for version v. Prices rounded to the tick as the live seat."""
    import lean_test2 as LT2
    if v == 'V1':
        stp = LT2.rt((orh + orl) / 2.0); dist = s * (e - stp)
        return stp, (LT2.rt(e + s * 2.0 * dist) if dist > 0 else None), dist
    if v == REF:
        rg = LT2.rt(orh - orl); return LT2.rt(e - s * rg), LT2.rt(e + s * 2.0 * rg), rg
    k = {'V2': 0.14, 'V3': 0.14, 'V4': 0.10}[v]; dist = LT2.rt(k * a_day)   # 0.14 not 0.15: amendment before outcomes (prereg)
    return LT2.rt(e - s * dist), (None if v == 'V3' else LT2.rt(e + s * 2.0 * dist)), dist


def usd_today(pts, a_day, a_now):
    return USD_PT * (np.asarray(pts, float) / np.asarray(a_day, float) * a_now) - USD_PT * SLIP_PT - COMM


def day_arrays(bars):
    A = np.full((4, NBAR), np.nan)
    for t, (o, h, l, c) in bars.items():
        j = t - R0
        if 0 <= j < NBAR: A[:, j] = (o, h, l, c)
    return A[0], A[1], A[2], A[3]


def adr_series(D, front):
    """Cash-hours ADR20 per front day: mean of the 20 earlier sessions' 09:30-16:00 high-low (min 15), the rule's own range formula."""
    rng = []
    for d, k in zip(front.trade_date, front.contract):
        b = D.get((k, pd.Timestamp(d)))
        rng.append(np.nan if not b or len(b) < 300 else max(v[1] for v in b.values()) - min(v[2] for v in b.values()))
    r = pd.Series(rng, index=pd.DatetimeIndex(pd.to_datetime(front.trade_date)))
    return r.shift(1).rolling(20, min_periods=15).mean()


def fires():
    """Outcome-blind: every OOB break day in the window (state OK with the width filter off) + its ADR and the OR window's volume."""
    import lean_test2 as LT2
    D, front, by_k = LT2.rth_days(); front = front.copy(); front['trade_date'] = pd.to_datetime(front.trade_date)
    adr = adr_series(D, front); rows, states = [], {}
    for d, k in zip(front.trade_date, front.contract):
        if not (LO <= d <= HI): continue
        r = LT2.oob_day(D, by_k, k, d, width_cap=False); states[r['state']] = states.get(r['state'], 0) + 1
        if r['state'] != 'OK': continue
        rows.append(dict(day=d, contract=k, side=int(r['dir']), fire_min=int(r['fire_min']), e=float(r['entry']), orh=float(r['orh']), orl=float(r['orl']),
                         or_range=float(r['or_range']), a_day=float(adr.get(d, np.nan))))
    F = pd.DataFrame(rows, columns=['day', 'contract', 'side', 'fire_min', 'e', 'orh', 'orl', 'or_range', 'a_day'])
    m = pd.read_parquet(os.path.join(REPO, 'scratch', 'statbook', 'min_NQ.parquet'), columns=['trade_date', 'et_min', 'contract', 'v'])
    m = m[(m.et_min >= 570) & (m.et_min < 600)]; m['trade_date'] = pd.to_datetime(m.trade_date)
    vol = m.groupby(['contract', 'trade_date']).v.sum()
    fv = pd.Series([float(vol.get((k, d), np.nan)) for d, k in zip(front.trade_date, front.contract)], index=front.trade_date)
    import context_pass as CP
    rvf = pd.Series(CP.rv_flag(fv), index=front.trade_date)
    F['rv_hi'] = [rvf.get(d, np.nan) for d in F.day]
    return F, D, states, len(front[(front.trade_date >= LO) & (front.trade_date <= HI)])


def a_now():
    import noise_band_stop as NS
    return float(NS.rth_adr_next()[0])


def counts():
    F, _, states, n_sess = fires(); now = a_now(); ok = F.a_day.notna()
    print(f"sessions {n_sess}; states {states}; OOB break days {len(F)} (ADR known {int(ok.sum())}); today's cash-hours ADR20 {now:.1f} -> cap = {CAP_PTS / now:.3f} A")
    for v in VERSIONS + (REF,):
        dist = np.array([bracket(v, r.e, r.side, r.orh, r.orl, r.a_day)[2] for r in F[ok].itertuples()])
        fit = dist / F[ok].a_day.to_numpy() * now <= CAP_PTS
        yr = F[ok][fit].day.dt.year.value_counts().sort_index().to_dict()
        print(f"  {v}: fits the $200 cap on {int(fit.sum())} of {int(ok.sum())} (median stop today {np.median(dist / F[ok].a_day.to_numpy() * now):.0f} pts); by year {yr}")
    json.dump(dict(states=states, n_sess=n_sess, n_fires=len(F), a_now=now), open(os.path.join(OUT, 'counts.json'), 'w'), indent=1, default=str)


def walk_all(F, D, v, now, flip=False):
    import context_exits as CE
    out = []
    for r in F.itertuples():
        s = -r.side if flip else r.side
        stp, tgt, dist = bracket(v, r.e, s, r.orh, r.orl, r.a_day)
        fit = dist > 0 and dist / r.a_day * now <= CAP_PTS
        if not fit: out.append((np.nan, np.nan, 'nofit')); continue
        t = dict(a=r.fire_min - R0, e=r.e, side=s, stop=stp, tgt=tgt, z=LAST, tie='stop', tfill='level')
        pts, _, how = CE.walk(t, day_arrays(D[(r.contract, r.day)]))
        out.append((pts, dist, how))
    return out


def summarise(F, pts, dist, how, now, label):
    import validate as QV
    ok = np.isfinite(pts); f = F[ok]; p = pts[ok]; u = usd_today(p, f.a_day.to_numpy(), now); day = f.day.to_numpy()
    h1, h2 = u[day < np.datetime64(HALF)], u[day >= np.datetime64(HALF)]
    cum = np.cumsum(u); dd = float(np.max(np.maximum.accumulate(cum) - cum)) if len(u) else 0.0
    def split(col):
        x = f[col].to_numpy(); return {k: (float(u[x == k].mean()) if (x == k).any() else None, int((x == k).sum())) for k in (0.0, 1.0)}
    hw = pd.Series(np.asarray(how)[ok]).value_counts().to_dict()
    return dict(label=label, n=int(ok.sum()), usd=float(u.mean()), r_before_cost=float(np.mean(p / dist[ok])), p_one=QV.stationary_boot_p(u, reps=BOOT_REPS),
                ci90=QV.block_ci(u), halves=[float(h1.mean()) if len(h1) else None, float(h2.mean()) if len(h2) else None], n_halves=[len(h1), len(h2)],
                per_year=float(ok.sum() / ((HI - LO).days / 365.25)), worst=float(u.min()) if len(u) else None, drop=dd, total=float(u.sum()), exits=hw,
                ctx=dict(stress=split('stress'), vxn_hi=split('vxn_hi'), rv_hi=split('rv_hi'))), u


def selftest():
    import context_exits as CE
    chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    good = True
    good &= chk(abs(usd_today(10.0, 500.0, 500.0) - 17.0) < 1e-9, 'usd: 10 pts at A_day = A_now -> $20 - $1 slip - $2 = $17')
    good &= chk(abs(usd_today(10.0, 250.0, 500.0) - 37.0) < 1e-9, 'usd: scale x2 -> $37')
    s, t, d = bracket('V2', 100.0, 1, 110.0, 90.0, 400.0); good &= chk((s, t, d) == (44.0, 212.0, 56.0), 'V2 long: stop 0.14A below, target 2R above')
    s, t, d = bracket('V3', 100.0, -1, 110.0, 90.0, 400.0); good &= chk((s, t, d) == (156.0, None, 56.0), 'V3 short: no target')
    s, t, d = bracket('V1', 112.0, 1, 110.0, 90.0, 400.0); good &= chk((s, t, d) == (100.0, 136.0, 12.0), 'V1 long: stop at the OR mid, target 2x distance')
    O = np.full(NBAR, 100.0); H, L, C = O + 1, O - 1, O.copy(); H2 = H.copy(); H2[50] = 140
    tt = dict(a=10, e=100.0, side=1, stop=90.0, tgt=130.0, z=LAST, tie='stop', tfill='level')
    good &= chk(CE.walk(tt, (O, H2, L, C))[0] == 30.0, 'walker: target at its level')
    good &= chk(CE.walk(dict(tt, tgt=None), (O, H, L, C))[2] == 'time', 'walker: no target -> out at 15:54')
    rng = np.random.default_rng(1); n = 600; side = rng.choice([-1, 1], n)
    import validate as QV
    noise = rng.normal(0, 1, n); good &= chk(QV.stationary_boot_p(noise, reps=2000) > 0.01, 'boot p on pure noise is not tiny')
    good &= chk(QV.stationary_boot_p(noise + 0.3, reps=2000) < 0.01, 'boot p finds a planted +0.3 SD edge')
    print('SELFTEST', 'PASS' if good else 'FAIL'); sys.exit(0 if good else 1)


def run():
    mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk): sys.exit('no look marker: log the look first (prereg), then write its id to ' + mk)
    look = int(open(mk).read().strip()); print('look', look)
    import validate as QV, context_pass as CP
    F, D, states, n_sess = fires(); F = F[F.a_day.notna()].reset_index(drop=True); now = a_now()
    F['stress'], F['vxn_hi'] = CP.vix_flags(pd.DatetimeIndex(F.day), 'VXN')
    res, ps = {}, []
    for v in VERSIONS + (REF,):
        W = walk_all(F, D, v, now); pts = np.array([w[0] for w in W], float); dist = np.array([w[1] for w in W], float); how = [w[2] for w in W]
        if v == REF:   # the reference is uncapped: walk it with no fit rule
            import context_exits as CE
            W = []
            for r in F.itertuples():
                stp, tgt, dist0 = bracket(REF, r.e, r.side, r.orh, r.orl, r.a_day)
                W.append(CE.walk(dict(a=r.fire_min - R0, e=r.e, side=r.side, stop=stp, tgt=tgt, z=LAST, tie='stop', tfill='level'), day_arrays(D[(r.contract, r.day)])) + (dist0,))
            pts = np.array([w[0] for w in W], float); dist = np.array([w[3] for w in W], float); how = [w[2] for w in W]
        sm, u = summarise(F, pts, dist, how, now, v)
        if v != REF:
            Wf = walk_all(F, D, v, now, flip=True); pf = np.array([w[0] for w in Wf], float); ok = np.isfinite(pts) & np.isfinite(pf)
            uo, uf = usd_today(pts[ok], F.a_day.to_numpy()[ok], now), usd_today(pf[ok], F.a_day.to_numpy()[ok], now)
            if ok.sum() < 30:   # V1: the OR mid is on the wrong side of a flipped entry, so no placebo trade exists
                sm['placebo_mean'], sm['placebo_p'] = float('nan'), float('nan')
            else:
                rng = np.random.default_rng(684); pick = rng.random((PLACEBO_N, ok.sum())) < 0.5
                pm = np.where(pick, uo, uf).mean(axis=1); sm['placebo_mean'] = float(pm.mean()); sm['placebo_p'] = float((1 + np.sum(pm >= uo.mean())) / (PLACEBO_N + 1))
                sm['against_break_usd'] = float(uf.mean())
            ps.append(sm['p_one'])
        sm['per_session'] = float(sm['total'] / n_sess); res[v] = sm
    adj = QV.holm(ps)
    for v, a in zip(VERSIONS, adj):
        r = res[v]; r['p_holm'] = float(a); both = all(h is not None and h > 0 for h in r['halves'])
        r['verdict'] = 'PASS (explore)' if (a < 0.05 and both and np.isfinite(r['placebo_p']) and r['placebo_p'] < 0.05) else ('LEAN' if (r['p_one'] < 0.10 and both) else 'NOT SHOWN')
    out = dict(look=look, a_now=now, n_sess=n_sess, n_fires=len(F), states=states, results=res)
    clean = lambda o: {k: clean(v) for k, v in o.items()} if isinstance(o, dict) else ([clean(v) for v in o] if isinstance(o, list) else (None if isinstance(o, float) and not np.isfinite(o) else o))
    json.dump(clean(out), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)   # NaN -> null: node reads this file (leadsWatch)
    print(f"today's cash-hours ADR20 {now:.1f}; sessions {n_sess}; OOB break days {len(F)}")
    for v in VERSIONS + (REF,):
        r = res[v]
        print(f"{v}: n {r['n']} ({r['per_year']:.0f}/yr) ${r['usd']:+.1f}/trade (R before cost {r['r_before_cost']:+.3f}) 90% {r['ci90'][0]:+.1f}..{r['ci90'][1]:+.1f} p {r['p_one']:.4f}"
              + (f" holm {r['p_holm']:.3f} placebo ${r['placebo_mean']:+.1f} p {r['placebo_p']:.3f}" if v != REF else '')
              + f" | halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f} (n {r['n_halves']}) | $/session {r['per_session']:+.2f} worst {r['worst']:+.0f} drop {r['drop']:.0f} | exits {r['exits']}"
              + (f" -> {r['verdict']}" if v != REF else ' (reference, not tested)'))
        print('     ctx', json.dumps(r['ctx']))


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'counts': counts, 'run': run}[st]()
