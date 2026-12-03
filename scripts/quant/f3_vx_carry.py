"""F3 VIX futures basis / carry (quant toolkit F3; prereg docs/F3_VX_CARRY_PREREG_20261203.md; family f3_vx_carry_20261203).
Rule (Simon & Campasano 2014, J. Derivatives, fixed, nothing tuned): daily roll DR(t) = (F(t) - VIX(t)) / business days to F's
settlement, F = the front VX future, or the second month when the front has < 10 business days left. SHORT 1 VXM when DR > +0.10,
LONG when DR < -0.10, else flat. Decided on day t's 16:00 VX settlement and 16:15 VIX close; traded at day t+1's settlement (no lookahead).
P&L in VX points per contract (x $100 for 1 VXM), net of the PERSONAL cost ($2 RT + 1 tick each side = 0.06 pt per side).
Stages, each opened ONCE, each logging its look BEFORE any return is computed (hr-023):
  --stage modern : 2016-09-09..2025-05-16. Floor / futility: STOP unless mean net > 0 AND bootstrap p <= 0.20 (the vault stays closed).
  --stage vault  : 2012-04-19..2016-09-08 (the true front month starts 2012-04-19), needs --user-go; then the POOLED verdict.
  --counts       : outcome-blind counts (signal shares and priced days; no returns).
  --selftest     : synthetic checks + power (no real data, no look).
Output: scratch/quant/f3/<stage>.json"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'f3_vx_carry_20261203'
PREREG = 'docs/F3_VX_CARRY_PREREG_20261203.md'
VIX = 'scripts/quant/data/vix_close_1990_20250516.csv'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'f3')
STAGES = {'modern': ('2016-09-09', '2025-05-16'), 'vault': ('2012-04-19', '2016-09-08')}
SEALED = ('2025-05-17', '2026-06-14')
THRESH, MIN_BDAYS = 0.10, 10
FLOOR_P = 0.20
N_PLACEBO, SEED = 5000, 265_001
_USD, _TICK, _FEE = E.instrument('VX', 'PERSONAL')
SIDE_PTS = (_FEE / 2.0 + _TICK * _USD) / _USD      # 0.06 pt per side for VXM


def sessions():
    return np.array(sorted(P.calendar_info('XCBF', '2011-01-01', '2026-12-31')[0]), dtype='datetime64[ns]')


def bdays_to(t, expiry, sess):
    """Sessions strictly after t up to and including expiry."""
    return int(np.searchsorted(sess, np.datetime64(expiry), 'right') - np.searchsorted(sess, np.datetime64(t), 'right'))


def frame(stage):
    a, b = (pd.Timestamp(x) for x in STAGES[stage])
    D = P.load('VX', allow=('vault',) if stage == 'vault' else ())
    D = D.reset_index() if 'trade_date' not in D.columns else D
    D = D[(D['trade_date'] >= a - pd.Timedelta(days=10)) & (D['trade_date'] <= b)].sort_values('trade_date').reset_index(drop=True)
    assert not ((D['trade_date'] >= pd.Timestamp(SEALED[0])) & (D['trade_date'] <= pd.Timestamp(SEALED[1]))).any()
    vix = pd.read_csv(os.path.join(ROOT, VIX), parse_dates=['trade_date']).set_index('trade_date')['vix_close']
    D['vix'] = D['trade_date'].map(vix)
    sess = sessions(); sset = set(pd.DatetimeIndex(sess))
    exp = {}
    for code in pd.unique(pd.concat([D['contract'], D['vx2']]).dropna()):
        exp[code] = P.vx_expiry(code, sset)
    D['bd1'] = [bdays_to(t, exp[c], sess) if isinstance(c, str) else np.nan for t, c in zip(D['trade_date'], D['contract'])]
    D['bd2'] = [bdays_to(t, exp[c], sess) if isinstance(c, str) else np.nan for t, c in zip(D['trade_date'], D['vx2'])]
    use2 = D['bd1'] < MIN_BDAYS
    D['c'] = np.where(use2, D['vx2'], D['contract'])
    D['F'] = np.where(use2, D['vx2_mark'].where(D['vx_pair_valid'].astype(bool)), D['mark'])
    D['bd'] = np.where(use2, D['bd2'], D['bd1'])
    D['DR'] = (D['F'] - D['vix']) / D['bd']
    D['s'] = np.where(D['DR'] > THRESH, -1.0, np.where(D['DR'] < -THRESH, 1.0, 0.0))
    D.loc[D['DR'].isna(), 's'] = 0.0
    # r(t) = change of contract c(t) from its mark on t to its mark on t+1 (looked up by NAME: front or second month on t+1)
    nxt = D[['contract', 'mark', 'vx2', 'vx2_mark']].shift(-1)
    D['F_next'] = np.where(nxt['contract'] == D['c'], nxt['mark'], np.where(nxt['vx2'] == D['c'], nxt['vx2_mark'], np.nan))
    D['r'] = D['F_next'] - D['F']
    return D, a


def pnl(D, a, s_col='s'):
    """Position decided on t is held over t+1 -> t+2: pos(u) = s(u-1), P&L(u) = pos(u) * r(u). Cost per side traded at u's mark."""
    pos = D[s_col].shift(1).fillna(0.0)
    c = D['c']; same = c == c.shift(1)
    prev = pos.shift(1).fillna(0.0)
    sides = np.where(same, (pos - prev).abs(), prev.abs() + pos.abs())
    gross = pos * D['r']
    unpriced = (pos != 0) & D['r'].isna()
    net = (gross.fillna(0.0) - sides * SIDE_PTS).where(~unpriced)
    out = pd.DataFrame({'trade_date': D['trade_date'], 'pos': pos, 'r': D['r'], 'gross': gross.fillna(0.0), 'cost': sides * SIDE_PTS,
                        'net': net, 'unpriced': unpriced})
    return out[out['trade_date'] >= a].reset_index(drop=True)


def summ(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 30:
        return {'n': int(len(x))}
    sd = x.std(ddof=1)
    return {'n': int(len(x)), 'mean_pts': float(x.mean()), 'usd_per_day_1VXM': float(x.mean() * _USD), 'sharpe_ann': float(x.mean() / sd * np.sqrt(252)) if sd > 0 else None,
            'p_boot': V.stationary_boot_p(x, reps=5000, seed=SEED), 'ci90_pts': V.block_ci(x, reps=3000)}


def placebo_parts(L, n=N_PLACEBO, seed=SEED):
    """Circular shift of the held position within the stage (same long / short / flat shares and persistence), gross P&L."""
    pos = L['pos'].to_numpy(float); r = L['r'].fillna(0.0).to_numpy(float)
    Pm = V.circular_shift_placebo(pos, n=n, seed=seed)
    return float((pos * r).sum()), (Pm * r).sum(axis=1)


def risk(L):
    eq = L['net'].fillna(0.0).cumsum() * _USD
    dd = (eq - eq.cummax()).min()
    roll10 = L['net'].fillna(0.0).rolling(10).sum().min() * _USD
    return {'max_drawdown_usd_1VXM': float(dd), 'worst_day_usd': float(L['net'].min() * _USD), 'worst_10d_usd': float(roll10),
            'share_short': float((L['pos'] < 0).mean()), 'share_long': float((L['pos'] > 0).mean()), 'share_flat': float((L['pos'] == 0).mean()),
            'unpriced_held_days': int(L['unpriced'].sum())}


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} VX daily settlements + VIX close ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/f3_vx_carry.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def reuse_look(look_id, stage):
    """A look logged then crashed BEFORE any return was computed stays THE look (as in f1_trend_run.py)."""
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    cur = c.cursor(); cur.execute('select family, data_window, outcome from research_looks where id = %s', (look_id,)); row = cur.fetchone(); c.close()
    a, b = STAGES[stage]
    if not row or row[0] != FAMILY or not row[1].startswith(f'{a}..{b}') or row[2] is not None:
        sys.exit(f'--reuse-look {look_id} refused: not an open {FAMILY} {stage} look ({row})')
    return look_id


def es_corr(L, stage):
    D = P.load('ES', allow=('vault',) if stage == 'vault' else ())
    D = D.reset_index() if 'trade_date' not in D.columns else D
    m = L.merge(D[['trade_date', 'ret']], on='trade_date', how='left')
    return float(m[['net', 'ret']].corr().iloc[0, 1])


def stage_result(stage):
    D, a = frame(stage)
    L = pnl(D, a)
    real, draws = placebo_parts(L, seed=SEED + (0 if stage == 'modern' else 1))
    D2 = D.assign(s_short=-1.0)
    Ls = pnl(D2, a, 's_short')
    L['year'] = L['trade_date'].dt.year
    out = {'net': summ(L['net']), 'placebo': {'real_gross_sum': real, 'p': float((1 + np.sum(draws >= real)) / (len(draws) + 1)),
                                               'median_draw': float(np.median(draws))},
           'risk': risk(L), 'by_year_usd_1VXM': {str(y): float(g['net'].sum() * _USD) for y, g in L.groupby('year')},
           'always_short_reported': {'net': summ(Ls['net']), 'risk': risk(Ls)}, 'corr_with_ES_daily': es_corr(L, stage)}
    np.save(os.path.join(OUTD, f'{stage}_placebo.npy'), np.concatenate([[real], draws]))
    L.to_parquet(os.path.join(OUTD, f'{stage}_days.parquet'))
    return out


def run(stage, user_go, reuse=None):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if stage == 'vault':
        mp = os.path.join(OUTD, 'modern.json')
        if not os.path.exists(mp):
            sys.exit('vault refused: modern not opened')
        if json.load(open(mp))['floor']['STOP']:
            sys.exit('vault refused: the modern stage failed the floor (prereg)')
        if not user_go:
            sys.exit("vault refused: needs --user-go with the user's words")
    code = {p: sha(p) for p in ('scripts/quant/f3_vx_carry.py', VIX, PREREG)}
    look = reuse_look(reuse, stage) if reuse else log_look(stage, f'F3 VX basis carry {stage.upper()}: short / long VXM by daily roll vs +-0.10',
                                                           {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        m, p = res['net'].get('mean_pts', np.nan), res['net'].get('p_boot', np.nan)
        res['floor'] = {'mean_pts': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}
        res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'stage', 'net', 'placebo', 'risk', 'floor')}, default=str))
    if 'VERDICT' in res:
        print(json.dumps(res['VERDICT'], default=str))


def verdict():
    """Pooled modern + vault: stationary bootstrap p(mean net > 0) <= 0.05 AND pooled circular-shift placebo p <= 0.05."""
    L = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_days.parquet')) for s in ('vault', 'modern')])
    pl = [np.load(os.path.join(OUTD, f'{s}_placebo.npy')) for s in STAGES]
    real = sum(x[0] for x in pl); draws = sum(x[1:] for x in pl)
    pp = float((1 + np.sum(draws >= real)) / (len(draws) + 1))
    net = summ(L['net']); x = L['net'].dropna().to_numpy(float)
    out = {'pooled_net': net, 'placebo_p': pp, 'risk': risk(L.reset_index(drop=True)),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(x, 1), 'domain_looks': V.deflated_sharpe(x, V.trial_count('nq_es_10y_2016_2025'))}}
    out['PASS'] = bool(net.get('p_boot', 1) <= 0.05 and pp <= 0.05)
    return out


def counts():
    """Outcome-blind: days, signal shares (from DR = basis / days, no returns), days with a usable signal."""
    out = {}
    for s in STAGES:
        D, a = frame(s); D = D[D['trade_date'] >= a]
        out[s] = {'days': int(len(D)), 'signal_ok': int(D['DR'].notna().sum()), 'short_signal': int((D['s'] < 0).sum()),
                  'long_signal': int((D['s'] > 0).sum()), 'flat': int((D['s'] == 0).sum()), 'second_month_used': int((D['bd1'] < MIN_BDAYS).sum()),
                  'next_mark_missing': int(D['F_next'].isna().sum())}
    print(json.dumps(out, indent=1))
    return out


def _fake(n, k, rng, start='2016-09-09'):
    """Synthetic: DR an AR(1) mostly in contango; next-day VX change = -k * z(DR) + fat-tailed noise (timing-only planted effect)."""
    t = pd.bdate_range(start, periods=n + 1)
    dr = np.empty(n + 1); dr[0] = 0.08
    for i in range(1, n + 1):
        dr[i] = 0.08 + 0.95 * (dr[i - 1] - 0.08) + rng.normal(0, 0.035)
    z = (dr - dr.mean()) / dr.std()
    noise = rng.standard_t(3, n + 1) / np.sqrt(3) * 1.2
    r = np.r_[np.nan, -k * z[:-1] + noise[1:]][:n + 1]               # r(u) depends on DR(u-1): the position decided on u-1 earns it
    s = np.where(dr > THRESH, -1.0, np.where(dr < -THRESH, 1.0, 0.0))
    return pd.DataFrame({'trade_date': t, 's': s, 'r': r, 'c': 'VXX00', 'DR': dr})


def selftest(power_reps=120):
    res = []
    sess = sessions()
    res.append(('VX expiry VXK12 = 2012-05-16 (CFE)', P.vx_expiry('VXK12', set(pd.DatetimeIndex(sess))) == pd.Timestamp('2012-05-16'), None))
    res.append(('bdays_to: 2012-05-09 -> 2012-05-16 = 5 sessions', bdays_to(pd.Timestamp('2012-05-09'), pd.Timestamp('2012-05-16'), sess) == 5, None))
    rng = np.random.default_rng(3)
    t = pd.bdate_range('2020-01-01', periods=2000); r = rng.standard_t(3, 2000)
    look = pd.DataFrame({'trade_date': t, 's': -np.sign(r), 'r': r, 'c': 'X'})          # s(t) "knows" r(t): lookahead if used same day
    L = pnl(look, t[0])
    res.append(('no lookahead: a signal equal to the same-day move earns ~0 GROSS (position applies to the NEXT day)', abs(L['gross'].mean()) < 0.1 and abs((look['s'] * look['r']).mean()) > 0.5,
                round(float(L['gross'].mean()), 3)))
    toy = pd.DataFrame({'trade_date': pd.bdate_range('2020-01-01', periods=5), 's': [-1.0, -1.0, 1.0, 0.0, 0.0], 'r': 0.0, 'c': ['A', 'A', 'A', 'B', 'B']})
    sides = (pnl(toy, toy['trade_date'][0])['cost'] / SIDE_PTS).round(6).tolist()
    res.append(('cost sides: enter short 1, hold, flip to long 2, exit 1 (contract change while flat costs 0)', sides == [0.0, 1.0, 0.0, 2.0, 1.0], sides))
    pn = []
    for s in range(60):
        F = _fake(2170, 0.0, rng); L = pnl(F, F['trade_date'][0])
        real, dr_ = placebo_parts(L, n=1000, seed=s); pn.append((1 + np.sum(dr_ >= real)) / 1001)
    res.append(('placebo calibrated on null: p<=0.05 in <= 7 of 60 (cv-120)', int((np.array(pn) <= 0.05).sum()) <= 7, int((np.array(pn) <= 0.05).sum())))
    power = {}
    for k in (0.12, 0.08, 0.05, 0.0):
        ok = 0; shs = []
        for s in range(power_reps):
            Fm = _fake(2170, k, rng); Fv = _fake(1100, k, rng, start='2012-04-19')
            Lm = pnl(Fm, Fm['trade_date'][0]); Lv = pnl(Fv, Fv['trade_date'][0])
            xm = Lm['net'].dropna().to_numpy(); shs.append(xm.mean() / xm.std() * np.sqrt(252))
            if not (xm.mean() > 0 and V.stationary_boot_p(xm, reps=800, seed=s) <= FLOOR_P):
                continue
            r1, d1 = placebo_parts(Lm, n=800, seed=s); r2, d2 = placebo_parts(Lv, n=800, seed=s + 1)
            xa = np.r_[xm, Lv['net'].dropna().to_numpy()]
            ok += int(V.stationary_boot_p(xa, reps=800, seed=s) <= 0.05 and (1 + np.sum(d1 + d2 >= r1 + r2)) / 801 <= 0.05)
        power[k] = {'pass': ok / power_reps, 'median_sharpe_ann': round(float(np.median(shs)), 2)}
    res.append(('power >= 0.80 at a timing effect worth annual Sharpe ~1 (k 0.12)', power[0.12]['pass'] >= 0.80, power))
    res.append(('false pass at k=0 <= 0.08', power[0.0]['pass'] <= 0.08, power[0.0]))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=list(STAGES))
    ap.add_argument('--user-go', default=None)
    ap.add_argument('--reuse-look', type=int, default=None, help='only for a look logged then crashed before any return was computed')
    ap.add_argument('--counts', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    os.makedirs(OUTD, exist_ok=True)
    if a.counts:
        counts(); sys.exit(0)
    if not a.stage:
        ap.error('give --stage, --counts or --selftest')
    run(a.stage, a.user_go, a.reuse_look)
