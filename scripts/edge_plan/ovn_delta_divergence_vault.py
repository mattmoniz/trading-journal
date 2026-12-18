"""Register row 646: the ONE look at 2011-2016 for the evening tug-of-war rule (prereg docs/OVN_DELTA_DIVERGENCE_VAULT_PREREG_20261217.md, frozen 11:20).
Stages: check (2016-09..2025-05 parity vs row 645's 500V picks + explore result on minute bars + vault COUNT and power, no vault outcome) | vault --user-go "<words>"
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_delta_divergence_vault.py <stage>"""
import os, sys, json, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_delta_divergence_vault'); os.makedirs(OUT, exist_ok=True)
FAMILY = CLAIM = 'ovn_delta_divergence_vault_20261217'; PREREG = 'docs/OVN_DELTA_DIVERGENCE_VAULT_PREREG_20261217.md'; SCRIPT = 'scripts/edge_plan/ovn_delta_divergence_vault.py'
USD, K, ALPHA, VAULT_LO, HALF_V = 872.1 * 2, 4, 0.05, '2011-01-01', '2014-01-01'

def code_hash(): return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()

def nights(B):
    B = B[~B.thin].copy(); B['start'] = (B.clock - 1) % 1440
    sess = B.groupby('trade_date').agg(hi=('high', 'max'), lo=('low', 'min')); sess['adr'] = (sess.hi - sess.lo).shift(1).rolling(20, min_periods=15).mean()
    rows = []
    for d, g in B.groupby('trade_date', sort=True):
        ev = g[g.start >= 1080]; day = g[g.start < 1080]
        if len(ev) < 30: continue
        div = n = 0
        for k in range(6):
            w = ev[(ev.start >= 1080 + 60 * k) & (ev.start < 1140 + 60 * k)]
            if len(w) < 5: continue
            n += 1; dl = float((w.askv - w.bidv).sum()); pc = float(w.close.iloc[-1] - w.open.iloc[0])
            div += int(dl * pc < 0)
        mid = day[day.start < 870]
        if mid.empty: continue
        rows.append(dict(d=d, hours=n, hours_div=div, side=float(np.sign(ev.close.iloc[-1] - ev.open.iloc[0])), entry=float(mid.open.iloc[0]), exitp=float(mid.close.iloc[-1]),
                         adr=float(sess.adr.get(d, np.nan))))
    T = pd.DataFrame(rows).dropna(subset=['adr']); T['usd'] = T.side * (T.exitp - T.entry) / T.adr * USD - 2
    return T

def ci(v, seed=646):
    v = np.asarray(v, float); bs = np.random.default_rng(seed).choice(v, (8000, len(v))).mean(1)
    return dict(n=int(len(v)), mean=float(v.mean()), ci90=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))], p_one=float((bs <= 0).mean()), median=float(np.median(v)), win=float((v > 0).mean()), sd=float(v.std()))

def check():
    mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ minutes (already read) + vault COUNT only', kind='EXPLORE', tests=0,
            label='Row 646 check (cv-111): minute-bar rule vs row 645 500V picks, explore result, vault firing-night count + power', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_check'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    T = nights(V.frame('NQ', 'calib')); T = T[T.d <= '2025-05-16']
    R = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y', 'delta_div.parquet')); ref = set(R[(R.hours_div >= K) & (R.d <= '2025-05-16')].d)
    mine = set(T[T.hours_div >= K].d); cover = len(ref & mine) / len(ref)
    e = ci(T[T.hours_div >= K].usd); dose = {k: ci(T[T.hours_div == k].usd)['mean'] if (T.hours_div == k).sum() > 2 else None for k in (2, 3, 4, 5, 6)}
    print(f'500V picks {len(ref)}, minute picks {len(mine)}, both {len(ref & mine)}; coverage {cover:.2f}', flush=True)
    print('explore minute rule:', json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in e.items()}), 'dose by exact hours', {k: (round(v) if v else v) for k, v in dose.items()}, flush=True)
    Bv = V.frame('NQ', 'vault'); Bv = Bv[Bv.trade_date >= VAULT_LO]; Tv = nights(Bv); nv = int((Tv.hours_div >= K).sum())
    se = e['sd'] / np.sqrt(max(nv, 1)); from statistics import NormalDist; z = NormalDist()
    pw = {f: float(1 - z.cdf(1.645 - f * e['mean'] / se)) for f in (1.0, 0.5)}
    print(f'vault COUNT (no outcome): {len(Tv)} nights, {nv} firing; power at the explore mean {pw[1.0]:.2f}, at half {pw[0.5]:.2f}', flush=True)
    ok = cover >= 0.70
    json.dump(dict(hash=code_hash() if ok else None, coverage=cover, explore=e, dose=dose, vault_nights=len(Tv), vault_firing=nv, power=pw), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=float)
    print('check', 'PASSED' if ok else 'FAILED', flush=True)

def vault(user_go):
    res = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); mk = os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(res): sys.exit('already opened: ' + res)
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash(): sys.exit('refused: run `check` on this exact script first (cv-111)')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='VAULT 2011-01-01..2016-09-08 NQ minutes: evening tug-of-war nights', kind='EXPLORE', tests=1,
            label='Row 646, the ONE look at 2011-2016: 4+ of 6 evening hours delta vs price diverging -> with the evening price 00:00-14:30', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_vault', notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Bv = V.frame('NQ', 'vault'); Bv = Bv[Bv.trade_date >= VAULT_LO]; Tv = nights(Bv); F = Tv[Tv.hours_div >= K]
    r = ci(F.usd); h = F.d < pd.Timestamp(HALF_V)
    r['halves'] = [float(F[h].usd.mean()) if h.any() else None, float(F[~h].usd.mean()) if (~h).any() else None]
    r['dose'] = {k: [int((Tv.hours_div == k).sum()), float(Tv[Tv.hours_div == k].usd.mean()) if (Tv.hours_div == k).any() else None] for k in (2, 3, 4, 5, 6)}
    r['all_nights_with_price'] = float(Tv.usd.mean())
    r['verdict'] = 'CONFIRMED' if (r['mean'] > 0 and r['p_one'] < ALPHA) else ('NOT CONFIRMED' if r['mean'] > 0 else 'NOT SUPPORTED')
    r['nights'] = [[str(x.d.date()), int(x.hours_div), int(x.side), round(float(x.usd), 1)] for x in F.itertuples()]
    r['user_go'] = user_go; r['look'] = open(mk).read().strip(); json.dump(r, open(res, 'w'), indent=1, default=float)
    print(json.dumps(r, indent=1, default=lambda v: round(v, 2) if isinstance(v, float) else v), flush=True)

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'check': check()
    elif st == 'vault': vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
    else: sys.exit('stages: check | vault --user-go "<words>"')
