"""Relative-value spreads (quant toolkit plan section 14, J213 addition 7; prereg docs/SPREAD_PAIRS_PREREG_20261203.md;
family spread_pairs_20261203). PERSONAL bucket, multi-day, both legs micros.
Rule (distance method, Gatev, Goetzmann & Rouwenhorst 2006, RFS; their parameters, fixed, nothing tuned):
  pairs: NQ/ES, NQ/RTY (the plan's ES/ZN dropped before the freeze: at $1 / $1 it is mostly an ES bet); prices = px_ratio.
  Every 21 sessions a new portfolio starts: FORMATION = the prior 252 sessions, TRADING = the next 126 sessions (6 overlapping portfolios,
  1/6 each). Formation: both prices normalized to 1 at its first day; sigma = sd of the normalized price difference. Trading: prices re-based
  to 1 at the last formation mark; spread s = nA - nB; OPEN short-spread ($1 short A, $1 long B) when s > +2 sigma, long-spread when
  s < -2 sigma; CLOSE when s crosses 0; may reopen; forced flat at the end of the trading period.
  (The plan's cointegration form, an Engle-Granger p < 0.05 gate, failed the outcome-blind speed check: 2-13 of 86-95 modern formation
  windows pass, ~35 entries in 14 years; its pass counts are reported only.)
  Decided on day t's marks, executed at day t+1's marks (the papers' one-day wait), earning t+1 -> t+2.
  Daily net return per $1 of each leg: a (r_A - r_B) - costs (weights held constant daily); cost per side = (fee/2 + 1 tick) / micro
  notional, charged on every change of exposure and twice per leg rolled while held. Pooled daily return = sum over the two pairs.
Stages, each opened ONCE, each logging its look BEFORE any return is computed (hr-023); formation never reaches outside its stage:
  --stage modern : 2016-09-09..2025-05-16. Floor / futility: STOP unless mean net > 0 AND bootstrap p <= 0.20 (the vault stays closed).
  --stage vault  : 2010-03-11..2016-09-08 (NQ/ES only; RTY has no vault), needs --user-go; then the POOLED verdict.
  --counts       : outcome-blind counts (portfolios, opens, holds, exposed days, EG passes; no returns read).
  --selftest     : synthetic checks + power (no real data, no look).
Output: scratch/quant/spreads/<stage>.json"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'spread_pairs_20261203'
PREREG = 'docs/SPREAD_PAIRS_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'spreads')
STAGES = {'modern': ('2016-09-09', '2025-05-16'), 'vault': ('2010-03-11', '2016-09-08')}
SEALED = ('2025-05-17', '2026-06-14')
PAIRS = (('NQ', 'ES'), ('NQ', 'RTY'))   # ES/ZN dropped before the freeze (user 12-03 after the DeepSeek review: $1/$1 is ~an ES bet; stock-bond is the plan's separate family)
FORM, TRADE, STEP, OPEN_Z, EG_P = 252, 126, 21, 2.0, 0.05
NPORT = TRADE // STEP                                   # 6 overlapping portfolios, 1/6 each
FLOOR_P = 0.20
N_PLACEBO, SEED = 5000, 266_001


def side_cost(root, mark):
    usd, tick, fee = E.instrument(root, 'PERSONAL')
    return (fee / 2.0 + tick * usd) / (mark * usd)


def load_pair(A, B, stage):
    a, b = (pd.Timestamp(x) for x in STAGES[stage])
    allow = ('vault',) if stage == 'vault' else ()
    cols = ['contract', 'mark', 'ret', 'px_ratio', 'roll']
    L = {}
    for r in (A, B):
        D = P.load(r, allow=allow)
        D = D.reset_index() if 'trade_date' not in D.columns else D
        D = D[(D['trade_date'] >= a) & (D['trade_date'] <= b)]
        if stage == 'vault':
            D = D[D['vault']]
        assert not ((D['trade_date'] >= pd.Timestamp(SEALED[0])) & (D['trade_date'] <= pd.Timestamp(SEALED[1]))).any()
        L[r] = D.set_index('trade_date')[cols]
    if len(L[A]) == 0 or len(L[B]) == 0:
        return None, {}
    J = L[A].join(L[B], how='inner', lsuffix='_A', rsuffix='_B').sort_index()
    J = J[J['px_ratio_A'].notna() & J['px_ratio_B'].notna()]
    info = {'days_A': len(L[A]), 'days_B': len(L[B]), 'joined': len(J)}
    J = J.reset_index()
    J.attrs['A'] = A; J.attrs['B'] = B
    J['yA'] = np.log(J['px_ratio_A']); J['yB'] = np.log(J['px_ratio_B'])
    # forward return from mark u to mark u+1 on the JOINED rows, from the chained index; NaN when that next row's own ret is NaN
    for s in ('A', 'B'):
        px = J[f'px_ratio_{s}']
        nxt_ret = J[f'ret_{s}'].shift(-1)
        J[f'rf_{s}'] = (px.shift(-1) / px - 1.0).where(nxt_ret.notna())
        J[f'roll_next_{s}'] = J[f'roll_{s}'].shift(-1).fillna(False).astype(bool)
    J['cA'] = side_cost(A, J['mark_A']); J['cB'] = side_cost(B, J['mark_B'])
    return J, info


def eg_diag(yA, yB):
    """Reported only (outcome-blind): Engle-Granger p of each formation window (the cointegration form failed the speed check)."""
    out = []
    for s0 in range(FORM, len(yA), STEP):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            out.append(float(coint(yA[s0 - FORM:s0], yB[s0 - FORM:s0], trend='c')[1]))
    return np.array(out)


def portfolios(yA, yB):
    """Distance method (Gatev et al. 2006). Decided exposures per day: a_dec (A leg), b_dec = -a_dec (B leg; $1 long / $1 short), plus
    per-portfolio records. Formation strictly before the trading days; the trading spread is re-based to 0 at the last formation mark."""
    T = len(yA)
    a_dec = np.zeros(T); recs = []
    for s0 in range(FORM, T, STEP):
        f0 = s0 - FORM
        sf = np.exp(yA[f0:s0] - yA[f0]) - np.exp(yB[f0:s0] - yB[f0])
        sig = float(np.nanstd(sf, ddof=1))
        rec = {'start': s0, 'sigma': sig, 'opens': 0, 'days_held': 0, 'holds': [], 'w': []}
        e_end = min(s0 + TRADE, T); w = 0.0; t_open = None
        for t in range(s0, e_end):
            sp = np.exp(yA[t] - yA[s0 - 1]) - np.exp(yB[t] - yB[s0 - 1])
            if not np.isnan(sp) and ((w < 0 and sp <= 0) or (w > 0 and sp >= 0)):
                w = 0.0; rec['holds'].append(t - t_open)
            if w == 0 and not np.isnan(sp) and t < e_end - 1 and sig > 0:
                if sp > OPEN_Z * sig:
                    w = -1.0; rec['opens'] += 1; t_open = t
                elif sp < -OPEN_Z * sig:
                    w = 1.0; rec['opens'] += 1; t_open = t
            if t == e_end - 1 and w != 0:
                w = 0.0; rec['holds'].append(t - t_open)
            a_dec[t] += w / NPORT; rec['w'].append(w)
            rec['days_held'] += int(w != 0)
        recs.append(rec)
    return a_dec, -a_dec, recs


def pair_pnl(J, a_dec, b_dec):
    """pos(u) = dec(u-1): decided on t, executed at t+1's mark, held t+1 -> t+2. Returns per-day frame from the joined rows."""
    a = pd.Series(a_dec).shift(1).fillna(0.0).to_numpy(); b = pd.Series(b_dec).shift(1).fillna(0.0).to_numpy()
    pa, pb = np.r_[0.0, a[:-1]], np.r_[0.0, b[:-1]]
    rA, rB = J['rf_A'].to_numpy(float), J['rf_B'].to_numpy(float)
    gross = np.nan_to_num(a * rA) + np.nan_to_num(b * rB)
    cost = np.abs(a - pa) * J['cA'].to_numpy() + np.abs(b - pb) * J['cB'].to_numpy()
    cost += np.where(J['roll_next_A'].to_numpy(), 2 * np.abs(a) * J['cA'].to_numpy(), 0.0)
    cost += np.where(J['roll_next_B'].to_numpy(), 2 * np.abs(b) * J['cB'].to_numpy(), 0.0)
    unpriced = ((a != 0) & np.isnan(rA)) | ((b != 0) & np.isnan(rB))
    return pd.DataFrame({'trade_date': J['trade_date'], 'a': a, 'b': b, 'rA': rA, 'rB': rB, 'gross': gross, 'cost': cost,
                         'net': gross - cost, 'unpriced': unpriced,
                         # $ scale: 1 micro of the A leg and the SAME dollars of B ($1 / $1), so A's micro notional sizes both legs
                         'usd_A': J['mark_A'].to_numpy() * E.instrument(J.attrs['A'], 'PERSONAL')[0]})


def pair_frame(A, B, stage):
    J, info = load_pair(A, B, stage)
    if J is None or len(J) <= FORM + 2:
        return None, None, info
    a_dec, b_dec, recs = portfolios(J['yA'].to_numpy(float), J['yB'].to_numpy(float))
    L = pair_pnl(J, a_dec, b_dec)
    L['pair'] = f'{A}/{B}'
    first = J['trade_date'].iloc[FORM]                          # first possible decision day; P&L can start the day after
    return L[L['trade_date'] > first].reset_index(drop=True), recs, info


def summ(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 30 or x.std() == 0:
        return {'n': int(len(x))}
    sd = x.std(ddof=1)
    return {'n': int(len(x)), 'mean_bp_per_day': float(x.mean() * 1e4), 'sharpe_ann': float(x.mean() / sd * np.sqrt(252)),
            'p_boot': V.stationary_boot_p(x, reps=5000, seed=SEED), 'ci90_bp': [v * 1e4 for v in V.block_ci(x, reps=3000)]}


def placebo_pair(L, n=N_PLACEBO, seed=SEED):
    """Circular shift of the pair's (A, B) exposure TOGETHER (same offset: same seed, same length) within its own stage span."""
    a, b = L['a'].to_numpy(float), L['b'].to_numpy(float)
    rA, rB = np.nan_to_num(L['rA'].to_numpy(float)), np.nan_to_num(L['rB'].to_numpy(float))
    Pa = V.circular_shift_placebo(a, n=n, seed=seed); Pb = V.circular_shift_placebo(b, n=n, seed=seed)
    return float(a @ rA + b @ rB), Pa @ rA + Pb @ rB


def pooled_days(Ls):
    X = pd.concat(Ls)
    X['net0'] = np.where(X['unpriced'], -X['cost'], X['net'])      # unpriced: gross unknown -> 0, the cost is still paid (DeepSeek review 12-03)
    X['usd'] = X['net0'] * X['usd_A']
    g = X.groupby('trade_date')
    return pd.DataFrame({'net': g['net0'].sum(), 'usd': g['usd'].sum(), 'unpriced': g['unpriced'].sum()}).reset_index()


def risk(D):
    eq = D['usd'].cumsum()
    return {'max_drawdown_usd': float((eq - eq.cummax()).min()), 'worst_day_usd': float(D['usd'].min()),
            'worst_10d_usd': float(D['usd'].rolling(10).sum().min()), 'unpriced_pair_days': int(D['unpriced'].sum())}


def trades(L):
    """Round trips of the summed exposure (reported only): spells of nonzero A exposure."""
    nz = L['a'] != 0; spell = (nz != nz.shift()).cumsum()[nz]
    tr = L[nz].groupby(spell)['net'].sum()
    return {'spells': int(len(tr)), 'mean_bp': float(tr.mean() * 1e4) if len(tr) else None, 'win': float((tr > 0).mean()) if len(tr) else None}


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} NQ/ES/RTY/ZN daily marks ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/spread_pairs.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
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


def es_corr(D, stage):
    X = P.load('ES', allow=('vault',) if stage == 'vault' else ())
    X = X.reset_index() if 'trade_date' not in X.columns else X
    m = D.merge(X[['trade_date', 'ret']], on='trade_date', how='left')
    return float(m[['net', 'ret']].corr().iloc[0, 1])


def stage_result(stage):
    Ls, per, real, draws = [], {}, 0.0, 0.0
    for i, (A, B) in enumerate(PAIRS):
        L, recs, info = pair_frame(A, B, stage)
        if L is None:
            per[f'{A}/{B}'] = {'absent': True, **info}; continue
        r, d = placebo_pair(L, seed=SEED + 10 * i + (0 if stage == 'modern' else 1))
        real += r; draws = draws + d
        per[f'{A}/{B}'] = {'net': summ(L['net'].where(~L['unpriced'], -L['cost'])), 'placebo_p': float((1 + np.sum(d >= r)) / (len(d) + 1)),
                           'trades_reported': trades(L), 'exposed_share': float((L['a'] != 0).mean()),
                           'cost_bp_total': float(L['cost'].sum() * 1e4), **info}
        Ls.append(L)
    D = pooled_days(Ls)
    D['year'] = D['trade_date'].dt.year
    out = {'net': summ(D['net']), 'placebo': {'real_gross_sum': real, 'p': float((1 + np.sum(draws >= real)) / (len(draws) + 1)),
                                               'median_draw': float(np.median(draws))},
           'risk': risk(D), 'per_pair': per, 'by_year_usd': {str(y): float(g['usd'].sum()) for y, g in D.groupby('year')},
           'corr_with_ES_daily': es_corr(D, stage)}
    np.save(os.path.join(OUTD, f'{stage}_placebo.npy'), np.concatenate([[real], draws]))
    D.to_parquet(os.path.join(OUTD, f'{stage}_days.parquet'))
    pd.concat(Ls).to_parquet(os.path.join(OUTD, f'{stage}_pairs.parquet'))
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
    code = {p: sha(p) for p in ('scripts/quant/spread_pairs.py', PREREG)}
    look = reuse_look(reuse, stage) if reuse else log_look(stage, f'Spread pairs {stage.upper()}: distance-method pairs NQ/ES, NQ/RTY (2 sigma open, 0 close)',
                                                           {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        m, p = res['net'].get('mean_bp_per_day', np.nan), res['net'].get('p_boot', np.nan)
        res['floor'] = {'mean_bp_per_day': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}
        res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'stage', 'net', 'placebo', 'risk', 'floor')}, default=str))
    print(json.dumps(res['per_pair'], default=str))
    if 'VERDICT' in res:
        print(json.dumps(res['VERDICT'], default=str))


def verdict():
    """Pooled modern + vault: stationary bootstrap p(mean net > 0) <= 0.05 AND pooled joint circular-shift placebo p <= 0.05."""
    D = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_days.parquet')) for s in ('vault', 'modern')]).reset_index(drop=True)
    pl = [np.load(os.path.join(OUTD, f'{s}_placebo.npy')) for s in STAGES]
    real = sum(x[0] for x in pl); draws = sum(x[1:] for x in pl)
    pp = float((1 + np.sum(draws >= real)) / (len(draws) + 1))
    net = summ(D['net']); x = D['net'].dropna().to_numpy(float)
    out = {'pooled_net': net, 'placebo_p': pp, 'risk': risk(D),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(x, 1), 'domain_looks': V.deflated_sharpe(x, V.trial_count('nq_es_10y_2016_2025'))}}
    out['PASS'] = bool(net.get('p_boot', 1) <= 0.05 and pp <= 0.05)
    return out


def counts():
    """Outcome-blind: joined days, portfolios, opens, holds, exposed days, EG passes (price LEVELS only; no returns read)."""
    out = {}
    for s in STAGES:
        for A, B in PAIRS:
            J, info = load_pair(A, B, s)
            if J is None or len(J) <= FORM + 2:
                out[f'{s} {A}/{B}'] = {'absent': True, **info}; continue
            a_dec, b_dec, recs = portfolios(J['yA'].to_numpy(float), J['yB'].to_numpy(float))
            R = pd.DataFrame(recs); eg = eg_diag(J['yA'].to_numpy(float), J['yB'].to_numpy(float))
            holds = [h for r in recs for h in r['holds']]
            nz = a_dec != 0
            out[f'{s} {A}/{B}'] = {**info, 'first_trade_day': str(J['trade_date'].iloc[FORM].date()), 'portfolios': len(R),
                                   'opens': int(R['opens'].sum()), 'portfolios_never_open': int((R['opens'] == 0).sum()),
                                   'median_hold_days': float(np.median(holds)) if holds else None,
                                   'decided_exposed_days': int(nz.sum()), 'trading_days': int(len(J) - FORM),
                                   'exposure_spells': int(nz[0] + (nz[1:] & ~nz[:-1]).sum()),
                                   'eg_pass_reported_only': f'{int((eg < EG_P).sum())} of {len(eg)}',
                                   'next_ret_missing': int(J['rf_A'].isna().sum() + J['rf_B'].isna().sum())}
    print(json.dumps(out, indent=1))
    return out



def _fake_pair(n, phi, rng, drift=0.0, start='2016-09-09', A='NQ', B='ES'):
    """Synthetic joined frame: common factor + leg noise; log spread u = yA - yB is AR(1) with coefficient phi (phi = 1: no reversion,
    a random walk with `drift`). Same columns as load_pair()."""
    t = pd.bdate_range(start, periods=n)
    f = rng.standard_t(3, n) / np.sqrt(3) * 0.011
    u = np.zeros(n); eps = rng.standard_t(3, n) / np.sqrt(3) * 0.004
    for i in range(1, n):
        u[i] = phi * u[i - 1] + drift + eps[i]
    yB = np.cumsum(f); yA = yB + u
    J = pd.DataFrame({'trade_date': t, 'yA': yA, 'yB': yB, 'px_ratio_A': np.exp(yA), 'px_ratio_B': np.exp(yB), 'mark_A': 20000.0, 'mark_B': 5000.0})
    for sfx in ('A', 'B'):
        px = J[f'px_ratio_{sfx}']; J[f'rf_{sfx}'] = px.shift(-1) / px - 1.0; J[f'roll_next_{sfx}'] = False
    J['cA'] = side_cost(A, J['mark_A']); J['cB'] = side_cost(B, J['mark_B'])
    J.attrs['A'] = A; J.attrs['B'] = B
    return J


def _sim_stage(lengths, phi, rng, drift=0.0):
    Ls = []
    for n in lengths:
        J = _fake_pair(n, phi, rng, drift)
        a_dec, b_dec, _ = portfolios(J['yA'].to_numpy(float), J['yB'].to_numpy(float))
        L = pair_pnl(J, a_dec, b_dec); Ls.append(L[L['trade_date'] > J['trade_date'].iloc[FORM]].reset_index(drop=True))
    return Ls


def _stage_stats(Ls, seed, n):
    real = 0.0; draws = 0.0
    for i, L in enumerate(Ls):
        r, d = placebo_pair(L, n=n, seed=seed + i); real += r; draws = draws + d
    D = pooled_days(Ls)
    return D['net'].to_numpy(float), real, draws


def selftest(power_reps=100):
    res = []
    # 1. distance rule on a hand-made path: formation flat-ish, then A rallies (short spread), comes back (close), falls (long spread)
    T = FORM + 40
    rng = np.random.default_rng(5)
    yB = np.zeros(T); yA = np.r_[rng.normal(0, 0.002, FORM), np.zeros(40)]
    yA[FORM - 1] = 0.0
    yA[FORM:FORM + 10] = 0.05; yA[FORM + 10:FORM + 20] = -0.001; yA[FORM + 20:FORM + 30] = -0.05; yA[FORM + 30:] = 0.0
    a_dec, b_dec, recs = portfolios(yA, yB)
    w = np.array(recs[0]['w'][:40])                    # portfolio 0 alone (later portfolios overlap it in a_dec)
    exp_w = np.r_[-np.ones(10), np.zeros(10), np.ones(10), np.zeros(10)]
    res.append(('distance rule: open short at +2 sigma, close at the crossing, open long at -2 sigma, close; B leg = -A leg',
                bool((w == exp_w).all() and np.allclose(b_dec, -a_dec) and recs[0]['opens'] == 2), w.tolist()))
    res.append(('each portfolio holds 1/6; the last trading day of a portfolio is flat', bool(np.isclose(np.abs(a_dec).max(), 1 / NPORT)), float(np.abs(a_dec).max())))
    # 2. formation never sees the trading days: changing prices AFTER a portfolio's start leaves its sigma unchanged
    yA2 = yA.copy(); yA2[FORM:] += 0.3
    s1 = portfolios(yA, yB)[2][0]['sigma']; s2 = portfolios(yA2, yB)[2][0]['sigma']
    res.append(('no lookahead in formation: sigma uses only the 252 sessions before the start', s1 == s2, [s1, s2]))
    # 3. execution lag: a decision that knows the next mark-to-mark move earns ~0 gross once lagged
    n = 2000; J = _fake_pair(n, 1.0, rng)
    rel = (J['rf_A'] - J['rf_B']).fillna(0.0).to_numpy()
    a_cheat = np.sign(rel) / NPORT
    L = pair_pnl(J, a_cheat, -a_cheat)
    same = float(np.nanmean(a_cheat * rel)); lagged = float(L['gross'].mean())
    res.append(('no lookahead in execution: a same-day-perfect decision earns ~0 once executed a day later', abs(lagged) < 0.1 * same and same > 0, [same, lagged]))
    # 4. costs: enter, hold, flip, exit; roll while held costs 2 sides per leg
    J = _fake_pair(6, 1.0, rng); J['roll_next_A'] = [False, False, True, False, False, False]
    dec = np.array([1, 1, 1, -1, 0, 0], float) / NPORT
    L = pair_pnl(J, dec, -dec)
    sides_A = np.round((L['cost'] / (J['cA'] + J['cB'])) * NPORT, 6).tolist()
    # pos = dec lagged one day: [0, 1, 1, 1, -1, 0] / 6 -> sides [0, 1, 0 (+2 roll on A), 0, 2, 1]
    exp_sides = np.array([0, 1, 0, 0, 2, 1]) / NPORT * (J['cA'] + J['cB']).to_numpy()
    exp_sides[2] += 2 / NPORT * J['cA'].iloc[2]
    res.append(('cost sides per leg: enter 1, hold 0, roll while held +2 on the rolled leg only, flip 2, exit 1 (one-day lag applied)',
                bool(np.allclose(L['cost'].to_numpy(), exp_sides)), sides_A))
    # 5. the joint placebo shifts both legs by the same offset
    x = np.arange(500, dtype=float)
    Pa = V.circular_shift_placebo(x, n=50, seed=7); Pb = V.circular_shift_placebo(-x, n=50, seed=7)
    res.append(('joint placebo: same seed + length -> identical offsets for both legs', bool(np.array_equal(Pa, -Pb)), None))
    # 6. placebo calibration on the null (no reversion, with a drift like NQ's outperformance)
    pn = []
    for s in range(60):
        Ls = _sim_stage([1986, 1795], 1.0, rng, drift=0.0003)
        _, real, draws = _stage_stats(Ls, s, 1000); pn.append((1 + np.sum(draws >= real)) / 1001)
    res.append(('placebo calibrated on a drifting null: p<=0.05 in <= 7 of 60 (cv-120)', int((np.array(pn) <= 0.05).sum()) <= 7, int((np.array(pn) <= 0.05).sum())))
    # 7. power of the full rule (floor + pooled boot + pooled placebo); modern 2 pairs, vault 1 pair
    power = {}
    for phi in (0.97, 0.985, 0.995, 1.0):
        ok = 0; shs = []
        for s in range(power_reps):
            xm, rm, dm = _stage_stats(_sim_stage([1986, 1795], phi, rng), s, 600)
            shs.append(xm.mean() / xm.std() * np.sqrt(252) if xm.std() > 0 else 0.0)
            if not (xm.mean() > 0 and V.stationary_boot_p(xm, reps=600, seed=s) <= FLOOR_P):
                continue
            xv, rv, dv = _stage_stats(_sim_stage([1426], phi, rng), s + 50, 600)
            xa = np.r_[xm, xv]
            ok += int(V.stationary_boot_p(xa, reps=600, seed=s) <= 0.05 and (1 + np.sum(dm + dv >= rm + rv)) / 601 <= 0.05)
        power[phi] = {'pass': ok / power_reps, 'median_sharpe_ann_modern': round(float(np.median(shs)), 2)}
    res.append(('power reported per reversion strength (gate: false pass at phi=1 <= 0.08)', power[1.0]['pass'] <= 0.08, power))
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
