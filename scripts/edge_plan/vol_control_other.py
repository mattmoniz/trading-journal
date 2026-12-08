"""Row 400, other markets: the frozen vol-control close rule on ES and RTY, 2016-10..2025-05-16 (prereg docs/VOL_CONTROL_PREREG_20261208.md, 'Other markets').
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_other.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_held as H  # noqa: E402
import opening_half_hour_forward as OHF  # noqa: E402
VC, S, QV, MP = H.VC, H.S, H.QV, H.MP
OUT = os.path.join(VC.OUT, 'other_markets.json')
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='vol_control_20261208', dataWindow='2016-10..2025-05-16 ES / RTY 1-minute bars + ES closes; nothing later', kind='EXPLORE', tests=2,
                    script='scripts/edge_plan/vol_control_other.py', prereg='docs/VOL_CONTROL_PREREG_20261208.md (Other markets)', ref='vol control other markets 20261208',
                    label='Row 400: the frozen vol-control close rule on ES and RTY (Holm over 2)', notes={}))], cwd=VC.ROOT, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
E = H.es_daily(S.load('ES', *H.EXP, held=False)); res = dict(look=look)
for root, upt in (('ES', 5.0), ('RTY', 5.0)):
    B = S.load(root, *H.EXP, held=False)
    days, side, usd_nq, tr, X, Y, m = H.rule(E, B, *H.EXP)
    W = VC.windows(B, MP.adr20_table(B)); W = W[(W.index >= pd.Timestamp(H.EXP[0])) & np.isfinite(W.adr)]; assert (W.index == days).all()
    R = OHF.load_window(root, '2026-10-01', '2026-12-07'); g = R.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); adr_now = float((g.h - g.l).tail(20).mean())
    L10 = W.last10.to_numpy(); usd = side * L10 * adr_now * upt - 3.0
    def stat(mask):
        u = usd[mask]; s = pd.Series(u, index=days[mask]).groupby(level=0).sum(); k = len(s) / len(u)
        lo, hi = QV.block_ci(s.to_numpy(), 0.90); rng = np.random.default_rng(1); b = QV.optimal_block(s.to_numpy())
        bm = np.array([s.to_numpy()[QV._stationary_idx(len(s), b, 1, rng)[0]].mean() for _ in range(4000)]) * k
        eq = np.cumsum(u); ddv = eq - np.maximum.accumulate(np.r_[0, eq])[1:]
        return dict(n=int(mask.sum()), usd=round(float(u.mean()), 1), ci90=[round(lo * k, 1), round(hi * k, 1)], p=round(float((bm <= 0).mean()), 4), win=round(float((u > 0).mean()), 3), maxdd=round(float(ddv.min())), total=round(float(eq[-1])))
    half = days[len(days) // 2]
    res[root] = dict(adr_now=round(adr_now, 1), all=stat(tr), halves=[stat(tr & (days < half)), stat(tr & (days >= half))],
                     by_year={int(y): round(float(usd[tr & (days.year == y)].mean()), 1) for y in sorted(set(days[tr].year))})
ps = sorted([(k, res[k]['all']['p']) for k in ('ES', 'RTY')], key=lambda t: t[1])
for i, (k, p) in enumerate(ps):
    res[k]['p_holm'] = round(min(1.0, max(ps[j][1] * (2 - j) for j in range(i + 1))), 4)
json.dump(res, open(OUT, 'w'), indent=1); print(json.dumps(res, indent=1))
