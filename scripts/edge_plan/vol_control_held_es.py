"""Row 400: the ONE held-back look of the vol-control close rule on ES / MES (prereg docs/VOL_CONTROL_PREREG_20261208.md, 'MES held-back look'; user go 2026-12-08 'Yes on mes').
Stages: check (explore only: reproduces look 1091 ES exactly) | spend (2025-05-17..2026-12-07, once).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_held_es.py check|spend"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_held as H  # noqa: E402
VC, S, QV, MP = H.VC, H.S, H.QV, H.MP
RP, MK = os.path.join(VC.OUT, 'held_es_result.json'), os.path.join(VC.OUT, 'held_es_look.txt')
ADR_NOW, UPT = 152.5, 5.0


def stat(days, usd, mask):
    u = usd[mask]; s = pd.Series(u, index=days[mask]).groupby(level=0).sum(); k = len(s) / len(u)
    lo, hi = QV.block_ci(s.to_numpy(), 0.90); rng = np.random.default_rng(1); b = QV.optimal_block(s.to_numpy())
    bm = np.array([s.to_numpy()[QV._stationary_idx(len(s), b, 1, rng)[0]].mean() for _ in range(4000)]) * k
    eq = np.cumsum(u); dd = eq - np.maximum.accumulate(np.r_[0, eq])[1:]
    return dict(n=int(mask.sum()), usd=round(float(u.mean()), 1), ci90=[round(lo * k, 1), round(hi * k, 1)], p=round(float((bm <= 0).mean()), 4), win=round(float((u > 0).mean()), 3), maxdd=round(float(dd.min())), total=round(float(eq[-1])),
                losers=int((mask & (usd + 3 < 0)).sum()))  # field written as 'short' in the spent result.json: it counts LOSING trades


def run(E, B, lo, hi):
    days, side, _, tr, *_ = H.rule(E, B, lo, hi)
    W = VC.windows(B, MP.adr20_table(B)); W = W[(W.index >= pd.Timestamp(H.EXP[0])) & np.isfinite(W.adr)]; assert (W.index == days).all()
    usd = side * W.last10.to_numpy() * ADR_NOW * UPT - 3.0
    return days, side, usd, tr


def check():
    B = S.load('ES', *H.EXP, held=False); E = H.es_daily(B); days, side, usd, tr = run(E, B, *H.EXP); r = stat(days, usd, tr)
    A = json.load(open(os.path.join(VC.OUT, 'other_markets.json')))['ES']['all']; ok = r['n'] == A['n'] and abs(r['usd'] - A['usd']) < 0.06
    print(r); print('REPRODUCES look 1091' if ok else 'DOES NOT REPRODUCE', A); sys.exit(0 if ok else 1)


def spend():
    assert not os.path.exists(RP), 'already spent'
    if not os.path.exists(MK):
        def log(lk):
            r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=VC.ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']
        base = dict(family=H.FAMILY, script='scripts/edge_plan/vol_control_held_es.py', prereg='docs/VOL_CONTROL_PREREG_20261208.md (MES held-back look)', claimSlug='vol_control_selling_20261208', notes={'user_go': '2026-12-08 Yes on mes'})
        a = log(dict(base, dataWindow='2025-05-17..2026-06-14 ES 1-min + ES closes', kind='SEALED', tests=1, label='Row 400: the vol-control close rule on ES/MES, sealed year (one look, read with the months after)', ref='vol_control_20261208_es_sealed'))
        b = log(dict(base, dataWindow='2026-06-15..2026-12-07 ES 1-min + ES closes', kind='EXPLORE', tests=0, label='Row 400: the same ES look, the months after the sealed year', ref='vol_control_20261208_es_post_sealed'))
        open(MK, 'w').write(f'sealed look {a}, post-sealed look {b}\n')
    B = pd.concat([S.load('ES', *H.EXP, held=False), S.load('ES', *H.HELD, held=True)], ignore_index=True).sort_values('ns').reset_index(drop=True)
    E = H.es_daily(B); days, side, usd, tr = run(E, B, *H.HELD)
    res = dict(looks=open(MK).read().strip(), window=H.HELD, adr_now=ADR_NOW, history=13.7, all=stat(days, usd, tr))
    for nm, a_, b_ in (('sealed_year', H.HELD[0], '2026-06-14'), ('months_after', '2026-06-15', H.HELD[1])):
        m = tr & (days >= pd.Timestamp(a_)) & (days <= pd.Timestamp(b_)); res[nm] = stat(days, usd, m) if m.sum() > 5 else dict(n=int(m.sum()))
    res['short'] = dict(n=int((tr & (side == -1)).sum()), usd=round(float(usd[tr & (side == -1)].mean()), 1)); res['long'] = dict(n=int((tr & (side == 1)).sum()), usd=round(float(usd[tr & (side == 1)].mean()), 1))
    json.dump(res, open(RP, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'check': check, 'spend': spend}[sys.argv[1]]()
