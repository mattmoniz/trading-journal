"""Register row 644: break and run after a DOWN week vs after an UP week, the ONE look at 2010-2016 (row 345's named next step, the user's go
2026-12-17). Prereg docs/BREAK_DOWN_WEEK_VAULT_PREREG_20261217.md. Book = the house break book (older_years_checks.book, the same 2,987 saved vault
trades rows 350 / 352 used). Flag = row 342 / 345: the prior ISO week (4+ sessions) net move (same-contract close to close) < 0.
Stages: check (2016-2025, years already read: flag parity vs week_down_size_forecast.day_week >= 95%, explore difference, vault counts + power)
        | vault --user-go "<words>" (ONCE)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_down_week_vault.py <stage>"""
import os, sys, json, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402   log_look
import older_years_checks as OYC  # noqa: E402
import globex_break_run as GBR  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_down_week_vault'); os.makedirs(OUT, exist_ok=True)
FAMILY = CLAIM = 'break_down_week_vault_20261217'; PREREG = 'docs/BREAK_DOWN_WEEK_VAULT_PREREG_20261217.md'; SCRIPT = 'scripts/edge_plan/break_down_week_vault.py'
SAVED = os.path.join(OYC.OUT, 'vault_trades_NQ.parquet'); ADR_NOW, ALPHA = 872.1, 0.05
HALF = {'vault': '2013-06-10', 'calib': '2021-01-01'}

def code_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()

def week_flag(B):
    """Per trade date: 1.0 = the prior ISO week (4+ sessions) closed lower, 0.0 = higher; same-contract moves (roll-day gaps left out)."""
    g = B.groupby('trade_date', sort=True)
    D = pd.DataFrame({'o': g.open.first(), 'c': g.close.last(), 'k': g.contract.last(), 'k0': g.contract.first()})
    pc, pk = D.c.shift(1), D.k.shift(1)
    D['cc'] = np.where(D.k0 == pk, D.c - pc, D.c - D.o)          # close to close in one contract; a roll day counts its own session only
    D['week'] = pd.to_datetime(D.index).strftime('%G-%V')
    W = D.groupby('week', sort=True).agg(n=('cc', 'size'), net=('cc', 'sum')); P = W.shift(1); P.loc[P.n < 4] = np.nan
    flag = P.net.map(lambda v: 1.0 if v < 0 else (0.0 if v > 0 else np.nan))
    D['down'] = D.week.map(flag)
    return D

def diff(Z, half):
    """After-down minus after-up, $ a trade (one MNQ at today's NQ ADR20; ES trades in their own ADR units), side (and market) taken out; whole ISO weeks resampled (one-sided p)."""
    if 'root' not in Z: Z = Z.assign(root='NQ')
    u = 2 * ADR_NOW * GBR.net(Z); Z = Z.assign(u=u); Z['ures'] = Z.u - Z.groupby(['root', 'side']).u.transform('mean') + Z.u.mean()
    def gap(z): return z[z.down == 1].ures.mean() - z[z.down == 0].ures.mean()
    obs = gap(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(644); bs = []
    for _ in range(4000):
        s = pd.concat([G[k] for k in rng.choice(wk, len(wk))]); bs.append(gap(s))
    bs = np.array(bs); h = Z.day < pd.Timestamp(half)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), n_up=int((Z.down == 0).sum()), after_down=float(Z[Z.down == 1].u.mean()), after_up=float(Z[Z.down == 0].u.mean()),
                diff=float(obs), ci90=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))], p_one=float((bs <= 0).mean()),
                se=float(bs.std()), halves=[float(gap(Z[h])), float(gap(Z[~h]))], book=float(Z.u.mean()),
                by_year={str(y): [float(g[g.down == 1].u.mean()), float(g[g.down == 0].u.mean())] for y, g in Z.groupby(Z.day.dt.year)})

def attach(Z, D):
    Z = Z.copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z.merge(D[['down', 'week']], left_on='day', right_index=True, how='left')
    return Z[Z.down.notna()].reset_index(drop=True)

def check():
    mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ house break book (years already read) + vault COUNTS only', kind='EXPLORE', tests=0,
            label='Row 644 check (cv-111): week flag parity vs row 345, explore difference on the house book, vault trade counts by flag (no vault outcome)', script=SCRIPT, prereg=PREREG,
            claimSlug=CLAIM, ref=f'{FAMILY}_check'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    import week_down_size_forecast as W
    B = V.frame('NQ', 'calib'); D = week_flag(B)
    ref = W.day_week().set_index(pd.to_datetime(W.day_week().day))['down']
    j = D[['down']].join(ref.rename('ref'), how='inner').dropna(); agree = float((j.down == j.ref).mean())
    print(f'flag parity vs row 345 on {len(j)} sessions: {agree:.4f}', flush=True)
    Z = OYC.book(B)[1]; Z = attach(Z, D); R = diff(Z, HALF['calib']); del B
    print('explore (already read) house book NQ:', json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in R.items() if k != 'by_year'}), flush=True)
    BE = V.frame('ES', 'calib'); ZE = attach(OYC.book(BE)[1], week_flag(BE)).assign(root='ES'); del BE
    RE = diff(ZE, HALF['calib']); ZP = pd.concat([Z.assign(root='NQ'), ZE], ignore_index=True); RP = diff(ZP, HALF['calib'])
    print('explore ES:', json.dumps({k: round(v, 2) for k, v in RE.items() if isinstance(v, float)}), flush=True)
    print('explore POOLED NQ+ES:', json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in RP.items() if k != 'by_year'}), flush=True)
    Zv = pd.read_parquet(SAVED, columns=['trade_date'])
    Bv = V.frame('NQ', 'vault'); Dv = week_flag(Bv); cv = Zv.assign(day=pd.to_datetime(Zv.trade_date)).merge(Dv[['down']], left_on='day', right_index=True, how='left')
    nd, nu = int((cv.down == 1).sum()), int((cv.down == 0).sum()); del Bv
    BEv = V.frame('ES', 'vault'); ZEv = OYC.book(BEv)[1]; ZEv['day'] = pd.to_datetime(ZEv.trade_date); ZEv = ZEv.merge(week_flag(BEv)[['down']], left_on='day', right_index=True, how='left'); del BEv
    ZEv[['trade_date', 'ns', 'gross', 'adr', 'side', 'cell', 'risk', 'dist', 'code', 'entry']].to_parquet(os.path.join(OUT, 'vault_trades_ES_unread.parquet'))   # trades only; no flag x outcome read here
    ed, eu = int((ZEv.down == 1).sum()), int((ZEv.down == 0).sum())
    se_v = RP['se'] * np.sqrt((1 / (nd + ed) + 1 / (nu + eu)) / (1 / RP['n_down'] + 1 / RP['n_up']))
    print(f'ES vault counts (no outcome): {len(ZEv)} trades, after down {ed}, after up {eu}', flush=True); R = RP
    from statistics import NormalDist; nd_ = NormalDist()
    pw = {f'{f:.2f}': float(1 - nd_.cdf(1.645 - f * R['diff'] / se_v)) for f in (1.0, 0.5)}
    print(f'NQ vault counts (no outcome): {len(cv)} trades, after down {nd}, after up {nu}, no flag {int(cv.down.isna().sum())}; POOLED expected se {se_v:.1f}; power at the pooled explore gap {pw["1.00"]:.2f}, at half {pw["0.50"]:.2f}', flush=True)
    ok = agree >= 0.95
    json.dump(dict(hash=code_hash() if ok else None, agree=agree, explore=R, vault_counts=[nd, nu], se_v=float(se_v), power=pw), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=float)
    print('check', 'PASSED' if ok else 'FAILED', flush=True)

def vault(user_go):
    res = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); mk = os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(res): sys.exit('already opened: ' + res)
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash(): sys.exit('refused: run `check` on this exact script first (cv-111)')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='VAULT 2010-03-11..2016-09-08 NQ (2,987 saved trades) + ES house break book, split by the prior week', kind='EXPLORE', tests=1,
            label='Row 644, the ONE look at 2010-2016: break and run after a down week vs after an up week, NQ + ES pooled (amendment A)', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_vault',
            notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Z = pd.read_parquet(SAVED); Bv = V.frame('NQ', 'vault'); Z = attach(Z, week_flag(Bv)).assign(root='NQ'); del Bv
    BEv = V.frame('ES', 'vault'); ZE = attach(OYC.book(BEv)[1], week_flag(BEv)).assign(root='ES'); del BEv
    R = diff(pd.concat([Z, ZE], ignore_index=True), HALF['vault']); R['NQ_alone'] = diff(Z, HALF['vault']); R['ES_alone'] = diff(ZE, HALF['vault'])
    R['verdict'] = 'CONFIRMED' if (R['p_one'] < ALPHA and R['diff'] > 0 and min(R['halves']) > 0) else ('NOT CONFIRMED' if R['diff'] > 0 else 'NOT SUPPORTED')
    R['user_go'] = user_go; R['look'] = open(mk).read().strip(); json.dump(R, open(res, 'w'), indent=1, default=float)
    print(json.dumps(R, indent=1, default=lambda v: round(v, 2) if isinstance(v, float) else v), flush=True)

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'check': check()
    elif st == 'vault': vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
    else: sys.exit('stages: check | vault --user-go "<words>"')
