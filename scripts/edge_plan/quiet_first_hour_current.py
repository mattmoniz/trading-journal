"""Row 402 (+ loud split, stage `loud`): the quiet-first-hour gate on the CURRENT trades (the user 2026-12-08: 'the affect stands'; lead from row 401 look 1094/1096).
FROZEN before reading: quiet = 09:30-10:29 NQ range < 0.85 x the median of the prior 20 sessions' first-hour range (the same cut as look 1094).
Primary 1: break and run trades whose entry is at or after 10:30 ET (saved book, 4,063 trades, usd_p0): $ a trade on quiet days minus other days.
Primary 2: the vol-control close rule's trades (look 1086 rule, 15:50): quiet minus other days.
Day-blocked bootstrap of the difference (4,000, seed 1), two-sided, Holm over 2 at 0.05; halves must agree. NQ 2016-10..2025-05-16 only.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/quiet_first_hour_current.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_context_table as CT  # noqa: E402
import vol_control_held as H  # noqa: E402
ADV, BRM = CT.ADV, CT.BRM; ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'quiet_first_hour_current'); os.makedirs(OUT, exist_ok=True)
STAGE = sys.argv[1] if len(sys.argv) > 1 else 'quiet'
if STAGE == 'loud':
    assert os.path.exists(os.path.join(OUT, 'result.json')), 'run the quiet stage first'
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='quiet_first_hour_20261208', dataWindow='2016-10..2025-05-16 NQ: break and run book (entries from 10:30), vol-control close rule trades', kind='EXPLORE', tests=2,
                    script='scripts/edge_plan/quiet_first_hour_current.py', prereg='this file docstring (frozen before reading)', ref='quiet first hour current trades 20261208' + ('' if STAGE == 'quiet' else ' loud'),
                    label=('Row 402 LOUD split (user: the opposite angle): first hour >= 1.25 x prior-20 median vs the rest, same trades; ' if STAGE == 'loud' else '') + 'Row 402: quiet first hour (range < 0.85 x prior-20 median) on the current trades: break and run after 10:30, vol-control close; Holm over 2', notes={}))], cwd=ROOT, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS]; st = B.clock - 1
F = B[(st >= 570) & (st <= 629)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'), n=('close', 'size')); F = F[F.n >= 50]; F.index = pd.to_datetime(F.index)
rng_ = F.h - F.l; rel = rng_ / rng_.shift(1).rolling(20, min_periods=15).median(); quiet = ((rel < 0.85) if STAGE == 'quiet' else (rel >= 1.25)).where(rel.notna())
grp3 = pd.cut(rel, [-np.inf, 0.85, 1.25, np.inf], labels=['quiet', 'normal', 'loud'])
print('days with a reading', int(quiet.notna().sum()), 'quiet share', round(float(quiet.mean()), 3))
TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert len(TR) == 4063
et = pd.to_datetime(E.ns.to_numpy(), utc=True).tz_convert('America/New_York'); mins = et.hour * 60 + et.minute + 1   # entry = the open after the break bar
td = pd.to_datetime(E.trade_date).to_numpy(); keep = (mins >= 630) & (mins < 960)
br = pd.DataFrame(dict(d=td[keep], usd=TR.usd_p0.to_numpy()[keep])); br['q'] = br.d.map(quiet)
Ex = H.es_daily(H.S.load('ES', *H.EXP, held=False)); days, side, usd, tr, X, Y, m = H.rule(Ex, B.reset_index(drop=True), *H.EXP)
vc = pd.DataFrame(dict(d=days[tr], usd=usd[tr])); vc['q'] = vc.d.map(quiet)
rng = np.random.default_rng(1); res = dict(look=look)
for nm, Z in (('break_run_after_1030', br), ('vol_control_close', vc)):
    Z = Z[Z.q.notna()]; a, b = Z[Z.q == 1].usd, Z[Z.q == 0].usd; obs = a.mean() - b.mean()
    g = {k: v for k, v in Z.groupby('d')}; ds = np.array(list(g)); bs = []
    for _ in range(4000):
        P = pd.concat([g[k] for k in rng.choice(ds, len(ds))]); bs.append(P[P.q == 1].usd.mean() - P[P.q == 0].usd.mean())
    bs = np.array(bs); p = float(min(1, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
    half = np.sort(ds)[len(ds) // 2]; hv = []
    for mm in (Z.d < half, Z.d >= half):
        Q = Z[mm]; hv.append(round(float(Q[Q.q == 1].usd.mean() - Q[Q.q == 0].usd.mean()), 2))
    res[nm] = dict(n_quiet=int(len(a)), usd_quiet=round(float(a.mean()), 2), n_other=int(len(b)), usd_other=round(float(b.mean()), 2), diff=round(float(obs), 2),
                   ci90=[round(float(v), 2) for v in np.quantile(bs, [.05, .95])], p=round(p, 4), halves=hv, quiet_days=int(Z[Z.q == 1].d.nunique()))
ps = sorted([(k, res[k]['p']) for k in ('break_run_after_1030', 'vol_control_close')], key=lambda t: t[1])
for i, (k, p) in enumerate(ps):
    res[k]['p_holm'] = round(min(1.0, max(ps[j][1] * (2 - j) for j in range(i + 1))), 4)
    res[k]['shown'] = bool(res[k]['p_holm'] < 0.05 and all(np.sign(v) == np.sign(res[k]['diff']) for v in res[k]['halves']))
for nm, Z in (('break_run_after_1030', br), ('vol_control_close', vc)):
    Z = Z.assign(g=Z.d.map(grp3)); Z = Z[Z.g.notna()]
    res[nm]['by_three'] = {str(k): dict(n=int(len(v)), days=int(v.d.nunique()), usd=round(float(v.usd.mean()), 2), ci90=CT.ci(v.d.to_numpy(), v.usd.to_numpy())[1:] if hasattr(CT, 'ci') else None) for k, v in Z.groupby('g', observed=True)}
json.dump(res, open(os.path.join(OUT, 'result.json' if STAGE == 'quiet' else 'result_loud.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1))
