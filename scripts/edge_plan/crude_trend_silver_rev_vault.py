#!/usr/bin/env python3
"""ONE 2010-2016 LOOK on two leads from inside register row 676's scan (look 1788), the user's go 2026-12-17 ('Yea run it').
Prereg: docs/CRUDE_TREND_SILVER_REVERSAL_VAULT_PREREG_20261217.md (frozen before any vault price is read).
  Lead 1 (CL): trade WITH the MOP blend trend (sign of mean of 20/60/120/250-session signs, all four present), 3 sessions mark-to-mark
               (entry = first bar at/after 14:30 ET on day t, exit = same clock on day t+3, same contract), every day the blend did not flip.
  Lead 2 (SI): trade AGAINST the 60-session trend sign, 3 sessions mark-to-mark at 13:30 ET, every day s60 did not flip.
  R = (points - cost) / ADR20 (house session range). Overlapping daily trades -> centred stationary bootstrap p (validate.py), Holm over 2.
Stages (each its own command; markers written only AFTER log_look returns an id):
  check  EXPLORE 2016-09-09..2025-05-16: must reproduce look 1788's cells exactly (CL +0.1036 R N 1330; SI with-trend -0.1403 R N 1882).
  count  VAULT trade counts only (no outcomes).
  vault  --user-go : the one 2010-03-11..2016-09-08 read.
"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); import validate as V  # noqa: E402
FAMILY = CLAIM = 'crude_trend_silver_rev_vault_20261217'
PREREG = 'docs/CRUDE_TREND_SILVER_REVERSAL_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/crude_trend_silver_rev_vault.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'crude_trend_silver_rev_vault'); os.makedirs(OUT, exist_ok=True)
EXPLORE = ('2016-09-09', '2025-05-16'); VAULT = ('2010-03-11', '2016-09-08')
CLOCK = {'CL': 870, 'SI': 810}; COST = {'CL': 0.03, 'SI': 0.0132}; H = 3


def log_look(window_kind_label, data_window, label, tests, ref):
    lk = dict(family=FAMILY, dataWindow=data_window, kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=ref)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    assert lid is not None, 'log_look returned null'
    return lid


def marker(name):
    p = os.path.join(OUT, f'{name}.look'); return p, (open(p).read().strip() if os.path.exists(p) else '')


def daily(r, a, b, outcomes=True):
    df = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', f'stitched_1m_{r}.parquet'),
                         columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                         filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
    assert len(df) and df.trade_date.min() >= pd.Timestamp(a) and df.trade_date.max() <= pd.Timestamp(b), f'{r} window bound violated'
    ny = df.index.tz_convert('America/New_York'); df = df.assign(m=ny.hour * 60 + ny.minute)
    T = CLOCK[r]
    rng = df.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'), n=('open', 'size'))
    mk = df[(df.m >= T - 15) & (df.m <= T - 1)].groupby('trade_date').agg(mark=('close', 'last'), mc=('contract', 'last'))
    en = df[(df.m >= T) & (df.m <= T + 5)].groupby('trade_date').agg(entry=('open', 'first'), ec=('contract', 'first'))
    d = rng[rng.n >= 60].join(mk, how='inner').join(en, how='inner').sort_index()
    d['ret'] = np.where(d.mc == d.mc.shift(1), d.mark / d.mark.shift(1) - 1, np.nan)
    d['idx'] = np.log1p(pd.Series(d['ret']).fillna(0)).cumsum()
    d['adr'] = (d.h - d.l).shift(1).rolling(20, min_periods=15).mean()
    for L in (20, 60, 120, 250): d[f's{L}'] = np.sign(d.idx - d.idx.shift(L))
    d['blend'] = np.sign(d[['s20', 's60', 's120', 's250']].mean(axis=1, skipna=False))
    return d


def trades(d, r, sig, side_mult, outcomes=True):
    s = d[sig]; prev = s.shift(1)
    flip = (s != prev) & (s != 0) & (prev != 0) & s.notna() & prev.notna()
    exc = d.ec.shift(-H)
    ok = (exc == d.ec) & np.isfinite(d.adr) & d.entry.shift(-H).notna() & (s != 0) & s.notna() & ~flip
    out = pd.DataFrame({'side': side_mult * s}, index=d.index)[ok]
    if outcomes:
        pts = side_mult * s * (d.entry.shift(-H) - d.entry) - COST[r]
        out['R'] = (pts / d.adr)[ok]
    return out


LEADS = (('CL', 'blend', +1, 'crude WITH blend trend'), ('SI', 's60', -1, 'silver AGAINST 60-session trend'))


def st(x):
    x = np.asarray(x, float); return dict(n=int(len(x)), mean_r=round(float(x.mean()), 4), t_naive=round(float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))), 2))


def check():
    p, mk = marker('check')
    if not mk:
        lid = log_look('EXPLORE', f'{EXPLORE[0]}..{EXPLORE[1]} stitched 1m CL SI (parity re-read of look 1788 cells)',
                       'check: reproduce look 1788 described cells before the 2010-2016 read (cv-111)', 0, f'{FAMILY}_check')
        open(p, 'w').write(str(lid)); print('check look', lid)
    res = {}
    for r, sig, sm, lab in LEADS:
        t = trades(daily(r, *EXPLORE), r, sig, sm); res[r] = st(t.R); res[r]['p_boot'] = round(V.stationary_boot_p(t.R.to_numpy(), seed=1789), 4)
        print(lab, res[r])
    assert res['CL']['n'] == 1330 and abs(res['CL']['mean_r'] - 0.1036) < 0.0002, 'CL parity FAILED'
    # Look 1788 printed silver's WITH-trend cell (-0.1403 R). Against = -(with) - 2 x cost/ADR per trade (the cost is paid on both sides),
    # so the against-trend reference is +0.0811 R, not +0.1403 (Claude's 12-17 slip, corrected before the vault read). Check the identity.
    d = daily('SI', *EXPLORE); w = trades(d, 'SI', 's60', +1); a = trades(d, 'SI', 's60', -1)
    assert len(w) == 1882 and abs(w.R.mean() + 0.1403) < 0.0002, 'SI with-trend parity FAILED'
    c2 = float((2 * COST['SI'] / d.adr.reindex(a.index)).mean())
    assert abs(a.R.mean() - (-w.R.mean() - c2)) < 1e-9, 'SI against/with identity FAILED'
    assert res['SI']['n'] == 1882 and abs(res['SI']['mean_r'] - 0.0811) < 0.0002, 'SI against-trend parity FAILED'
    print('check PASS: both cells reproduce look 1788')


def count():
    p, mk = marker('count')
    if not mk:
        lid = log_look('EXPLORE', f'VAULT {VAULT[0]}..{VAULT[1]} stitched 1m CL SI: trade COUNTS only, no outcomes',
                       'count: 2010-2016 trade counts for the two leads (hr-023), outcome-blind', 0, f'{FAMILY}_count')
        open(p, 'w').write(str(lid)); print('count look', lid)
    for r, sig, sm, lab in LEADS:
        t = trades(daily(r, *VAULT), r, sig, sm, outcomes=False)
        print(lab, 'trades', len(t), 'from', str(t.index.min())[:10], 'to', str(t.index.max())[:10], 'long share %.2f' % (t.side > 0).mean())


def vault(go):
    assert go == '--user-go', 'vault needs --user-go (the user 2026-12-17 "Yea run it")'
    p, mk = marker('vault')
    assert not mk, 'VAULT look already spent: ' + mk
    lid = log_look('EXPLORE', f'VAULT {VAULT[0]}..{VAULT[1]} stitched 1m CL SI',
                   'ONE 2010-2016 LOOK: crude WITH blend trend + silver AGAINST 60-session trend, 3-session holds, Holm over 2', 2, f'{FAMILY}_vault')
    open(p, 'w').write(str(lid)); print('vault look', lid)
    res = {'look': lid}
    ps = []
    for r, sig, sm, lab in LEADS:
        t = trades(daily(r, *VAULT), r, sig, sm); x = t.R
        s = st(x); s['p_boot'] = V.stationary_boot_p(x.to_numpy(), seed=1790); s['ci90'] = [round(v, 4) for v in V.block_ci(x.to_numpy())]
        h = len(x) // 2; s['halves'] = [round(float(x.iloc[:h].mean()), 4), round(float(x.iloc[h:].mean()), 4)]
        s['by_year'] = {int(k): round(float(v), 3) for k, v in x.groupby(x.index.year).mean().items()}
        s['long_mean'] = round(float(x[t.side > 0].mean()), 4); s['short_mean'] = round(float(x[t.side < 0].mean()), 4)
        res[r] = s; ps.append(s['p_boot'])
    hp = V.holm(ps)
    for (r, _, _, lab), hpp in zip(LEADS, hp):
        s = res[r]; s['p_holm'] = round(float(hpp), 4)
        s['verdict'] = 'HELD ON 2010-2016' if s['mean_r'] > 0 and hpp <= 0.05 else ('LEAN' if s['mean_r'] > 0 else 'NOT SHOWN')
        print(lab, json.dumps(s))
    json.dump(res, open(os.path.join(OUT, 'vault_result.json'), 'w'), indent=1)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'check': check, 'count': count}.get(cmd, lambda: vault(sys.argv[2] if len(sys.argv) > 2 else '') if cmd == 'vault' else print(__doc__))()
