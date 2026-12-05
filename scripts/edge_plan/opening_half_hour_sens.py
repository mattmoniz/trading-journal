"""Descriptive audit and robustness of look 860 OPEN_RTH (row 295): placebo direction, entry delay, neighbouring settings of the frozen
rule, ES by period. Logs its own look first (tests 0). Not a test and not for choosing a setting.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_sens.py"""
import gc
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import ease_asym as EA  # noqa: E402
import slow_buildup as SB  # noqa: E402
import opening_half_hour as OH  # noqa: E402

NS = DA.NS_MIN


def log_look():
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=OH.FAMILY, dataWindow=f'NQ+ES explore {OH.EXPLORE[0]}..{OH.EXPLORE[1]}', kind='EXPLORE', tests=0,
        label='Descriptive audit / robustness of look 860 OPEN_RTH: placebo direction, entry delay, neighbouring thresholds / reference windows / barriers / horizons, ES by period (no test, no selection)',
        script='scripts/edge_plan/opening_half_hour_sens.py', prereg=OH.PREREG, claimSlug=OH.FAMILY, ref='opening_half_hour_20261204_sens1', notes={'cells': 26})) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-300:])
    return p.stdout.strip().split('\n')[-1]


def ride_var(B, T, horizon=120, k=0.25, delay=0):
    """Row 284's ride with a different horizon / barrier / entry delay (minutes after the frozen entry bar). Same costs."""
    start = T.start_ns.to_numpy() + delay * NS
    o = dict(zip(B.ns.to_numpy(), B.open.to_numpy(float))); entry = np.array([o.get(x, np.nan) for x in start]); ok0 = np.isfinite(entry)
    a, pnl_s, _ = DA.first_passage(B, start, np.where(ok0, entry, 0.0), np.where(ok0, T.adr.to_numpy(float), np.nan), horizon=horizon, k=k)
    ok = ok0 & np.isfinite(pnl_s); s = T.s.to_numpy()
    return np.where(ok, -s * a, np.nan), np.where(ok, 2 * np.where(s == -1, pnl_s, -pnl_s - 2 * Q.COST), np.nan)


def cell(B, T, **kw):
    r, u = ride_var(B, T, **kw); m = np.isfinite(r)
    return '%d / %+.3f / $%+.2f' % (int(m.sum()), np.nanmean(r), np.nanmean(u))


def main():
    print(log_look(), flush=True)
    for root in ('NQ', 'ES'):
        B = EA.frame(root); E = OH.build(B); X = E[(E.part == 'RTH')]; T = X[X.fifth & ~X.seen].reset_index(drop=True)
        print(f'===== {root} RTH test events {len(T)} [n / ride / $]', flush=True)
        r0, u0 = ride_var(B, T); assert np.isfinite(r0).sum() > 700
        print('frozen rule recomputed:', cell(B, T), '| eras', json.dumps({k: round(v, 3) for k, v in SB.era_means(T.trade_date, r0).items()}),
              '| long', '%+.3f' % np.nanmean(r0[T.s.to_numpy() == 1]), 'short', '%+.3f' % np.nanmean(r0[T.s.to_numpy() == -1]))
        rng = np.random.default_rng(295_777); pl = []
        for _ in range(300):                                                    # placebo: the same events with a coin-flip direction
            r, u = ride_var(B, T.assign(s=rng.choice([-1, 1], len(T)))); pl.append((np.nanmean(r), np.nanmean(u)))
        pl = np.array(pl)
        print('placebo (coin-flip direction, 300 draws): ride %+.4f (sd %.4f), $ %+.2f; share of draws at or above the real ride %.4f' % (pl[:, 0].mean(), pl[:, 0].std(), pl[:, 1].mean(), (pl[:, 0] >= np.nanmean(r0)).mean()))
        A = X[~X.seen]
        print('every unseen session, always long:', cell(B, A.assign(s=1)), '| always short:', cell(B, A.assign(s=-1)), '| on the ratio side of its median:', cell(B, A))
        print('entry delay (minutes after 10:00):', ' | '.join(f'{d}: {cell(B, T, delay=d)}' for d in (0, 1, 2, 5, 10)))
        print('barrier x horizon:', ' | '.join(f'{k} ADR, {h} min: {cell(B, T, k=k, horizon=h)}' for k in (0.15, 0.25, 0.35) for h in (60, 120, 180)))
        for refn in (40, 60, 90):
            OH.REF_N = refn; E2 = OH.build(B); X2 = E2[E2.part == 'RTH']; out = []
            for f in (0.10, 0.20, 0.30):
                p = X2.p_er.to_numpy(float); T2 = X2[((p >= 1 - f) | (p <= f)) & ~X2.seen.to_numpy()]
                out.append(f'top / bottom {int(f * 100)}%: {cell(B, T2)}')
            print(f'reference = prior {refn} openings:', ' | '.join(out), flush=True)
        OH.REF_N = 60
        yr = T.trade_date.dt.year.to_numpy()
        print('by year [n / ride / $]:', ' '.join('%d:%d/%+.2f/$%+.0f' % (y, (yr == y).sum(), np.nanmean(r0[yr == y]), np.nanmean(u0[yr == y])) for y in sorted(set(yr))))
        ck = {'Mon': 0, 'Tue': 1, 'Wed': 2, 'Thu': 3, 'Fri': 4}; dow = T.trade_date.dt.dayofweek.to_numpy()
        print('by weekday:', ' '.join('%s:%d/%+.2f' % (n, (dow == v).sum(), np.nanmean(r0[dow == v])) for n, v in ck.items()))
        del B; gc.collect()


if __name__ == '__main__':
    main()
