"""Volatility-managed long ES, size DOWN only (quant toolkit design doc section 4 'sizing' idea + section 12.5 'no leverage-up'; prereg
docs/VOLMANAGED_LONG_PREREG_20261203.md; family volmanaged_long_20261203; register row 273). User 2026-12-03: Claude's idea #2 ("Go").
PERSONAL bucket (held overnight, MES); NQ reported.
Rule (Moreira & Muir 2017, 'Volatility-Managed Portfolios', variance form; capped at 1 = no leverage):
  s_t = sd of the last 20 same-contract daily returns ending at session t (= f2_pre_fomc.sigma20 at t+1; known at t's 16:00 mark)
  m_t = median of s over the last 252 sessions ending at t (>= 120 values; rolling, hr-003)
  e_t = min(1, (m_t / s_t)^2) = the exposure held from t's mark to t+1's mark (1 = one full unit, the buy-and-hold size)
  buy-and-hold: e_t = 1 always. Both arms: same rows, same costs model as evaluate.pnl_from_positions (PERSONAL MES fee + 1 tick per side on
  every exposure change, a round trip on every roll held through), in return units (net $ of e units / previous same-contract mark x $/pt).
Statistic: dSR = annualized Sharpe(managed) - Sharpe(buy-and-hold) on the same days; centred stationary bootstrap of paired days (mean block
20 sessions), p = share of (dSR* - dSR) >= dSR. Placebo: the exposure series rotated in time (validate.circular_shift_placebo), its Sharpe.
Stages exactly as F2 / F2b (look logged before any return is read, hr-023):
  --stage modern : 2016-09-09..2025-05-16; FLOOR: STOP unless dSR > 0 AND bootstrap p <= 0.20 (vault stays closed).
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go; then POOLED: bootstrap p <= 0.05 AND placebo p <= 0.05 on the joined days.
  --counts : outcome-blind (row / price-availability counts only; no return or sd value read).  --selftest : synthetic checks + power."""
import argparse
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
import f2_pre_fomc as F2  # noqa: E402  (sigma20, sha, STAGES: frozen F2 pieces, hr-022)
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'volmanaged_long_20261203'
PREREG = 'docs/VOLMANAGED_LONG_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'volman')
STAGES = F2.STAGES
SLIP_TICKS = F2.SLIP_TICKS
FLOOR_P = F2.FLOOR_P
SD_N, SD_MIN = 20, 15            # = f2_pre_fomc.sigma20 (asserted equal on the real data)
MED_N, MED_MIN = 252, 120
POWER = 2.0                      # Moreira & Muir: weight ~ 1 / variance
MEAN_BLOCK = 20
N_BOOT, N_PLACEBO, SEED = 10000, 2000, 273_001
ANN = 252
ERAS = [('2010-03-11', '2011-12-31'), ('2012-01-01', '2015-12-31'), ('2016-01-01', '2019-12-31'), ('2020-01-01', '2025-05-16')]


# ---------------------------------------------------------------- rule
def sd_through(ret):
    """s_t: sd of the 20 returns ending at row t (known at t's mark)."""
    return pd.Series(ret, dtype=float).rolling(SD_N, min_periods=SD_MIN).std()


def exposure(s, power=POWER):
    """e_t = min(1, (m_t / s_t)^power), m_t = rolling 252-session median of s ending at t. NaN during warm-up."""
    s = pd.Series(s, dtype=float)
    m = s.rolling(MED_N, min_periods=MED_MIN).median()
    return np.minimum(1.0, (m / s) ** power)


def _arrays(D, root):
    usd, tick, fee = E.instrument(root, 'PERSONAL')
    side = fee / 2.0 + SLIP_TICKS * tick * usd
    pts = D['pts'].to_numpy(float); mark = D['mark'].to_numpy(float)
    base = np.where(np.isnan(pts), np.r_[np.nan, mark[:-1]], mark - pts)          # previous mark, same contract
    return {'ret': D['ret'].to_numpy(float), 'roll': D['roll'].fillna(False).to_numpy(bool), 'den': base * usd, 'side': side}


def _net(e, A):
    """e: exposure per row (NaN before warm-up). Returns (net, cost, scored mask) per row; see net_returns."""
    ok = ~np.isnan(e); ef = np.where(ok, e, 0.0); prev = np.r_[0.0, ef[:-1]]; okp = np.r_[False, ok[:-1]]
    cost = (np.abs(ef - prev) * A['side'] + np.where(A['roll'], np.abs(prev) * 2.0 * A['side'], 0.0)) / A['den']
    net = np.nan_to_num(prev * A['ret']) - cost
    first = np.argmax(okp) if okp.any() else len(e)
    sc = okp.copy(); sc[:first + 1] = False          # the first scored row would carry only the entry cost: dropped for both arms
    return net, cost, sc


def net_returns(D, e, root='ES'):
    """D: panel rows (sorted) with mark, pts, ret, roll. e: exposure held FROM row t's mark TO row t+1's (fractional units of 1 MES).
    Row t earns e[t-1] x ret[t]; costs at row t: |e[t] - e[t-1]| x side + roll[t] x |e[t-1]| x 2 side, side = fee/2 + slip (evaluate.py),
    divided by the previous same-contract mark x $/pt (so integer e reproduces pnl_from_positions $ / that notional exactly).
    Scored rows: e[t-1] defined, minus the first one."""
    A = _arrays(D, root); e = pd.Series(e, index=D.index, dtype=float).to_numpy()
    net, cost, sc = _net(e, A)
    prev = np.r_[0.0, np.nan_to_num(e[:-1])]
    return pd.DataFrame({'e_prev': prev, 'ret': A['ret'], 'net': net, 'cost': cost, 'unpriced': (prev != 0) & np.isnan(A['ret'])},
                        index=D.index)[sc]


def sharpe(x):
    x = np.asarray(x, float); sd = x.std(ddof=1)
    return float(x.mean() / sd * np.sqrt(ANN)) if sd > 0 else float('nan')


def _sr_rows(X):
    m = X.mean(axis=1); sd = X.std(axis=1, ddof=1)
    return m / sd * np.sqrt(ANN)


def dsr_test(rm, rb, mean_block=MEAN_BLOCK, reps=N_BOOT, seed=SEED):
    """dSR = Sharpe(rm) - Sharpe(rb) on paired days; centred stationary bootstrap (V._stationary_idx), one-sided p, 90% percentile CI."""
    rm = np.asarray(rm, float); rb = np.asarray(rb, float); n = len(rm)
    d = sharpe(rm) - sharpe(rb); rng = np.random.default_rng(seed); out = []
    for k in range(0, reps, 1000):
        idx = V._stationary_idx(n, mean_block, min(1000, reps - k), rng)
        out.append(_sr_rows(rm[idx]) - _sr_rows(rb[idx]))
    b = np.concatenate(out)
    return {'dSR': float(d), 'p': float((1 + np.sum(b - d >= d)) / (len(b) + 1)), 'ci90': [float(np.quantile(b, 0.05)), float(np.quantile(b, 0.95))]}


def placebo_moments(D, e, root, n=N_PLACEBO, seed=SEED):
    """Real + n placebo exposure series: the defined part of e rotated in time (validate.circular_shift_placebo keeps its distribution
    and persistence, breaks its timing), each scored like the real one. Returns (sum, sum of squares, count) of the managed net per
    draw, row 0 = real; moments pool across stages."""
    A = _arrays(D, root); e = pd.Series(e, index=D.index, dtype=float).to_numpy(); defined = ~np.isnan(e)
    ed = e[defined]; mom = []
    for ee in [ed] + list(V.circular_shift_placebo(ed, n=n, seed=seed)):
        e2 = e.copy(); e2[defined] = ee
        net, _, sc = _net(e2, A); x = net[sc]
        mom.append((x.sum(), (x * x).sum(), len(x)))
    return np.array(mom)


def sr_from_moments(M):
    s, q, n = M[..., 0], M[..., 1], M[..., 2]
    mu = s / n; var = (q - n * mu * mu) / (n - 1)
    return mu / np.sqrt(var) * np.sqrt(ANN)


def maxdd(x):
    eq = np.cumsum(np.asarray(x, float)); return float((eq - np.maximum.accumulate(np.r_[0.0, eq])[1:]).min())


def arm_stats(x):
    x = np.asarray(x, float)
    return {'sharpe': sharpe(x), 'ann_return': float(x.mean() * ANN), 'ann_vol': float(x.std(ddof=1) * np.sqrt(ANN)), 'max_dd': maxdd(x),
            'return_per_dd': float(x.mean() * ANN / -maxdd(x)) if maxdd(x) < 0 else None}
# ---------------------------------------------------------------- synthetic market (selftest only)
def _fake(n, k, rng, sr_annual=0.5, start='2012-01-02'):
    """GARCH(1,1) daily returns, t(6) shocks, unconditional sd 1.1%; mean mu_t = c x sbar x (sigma_t / sbar)^k with c set so the
    buy-and-hold Sharpe is ~sr_annual at average vol. k = 0: the mean does not rise with risk (Moreira & Muir's world, managed wins);
    k = K_NULL: managed and buy-and-hold have equal population Sharpe (the null boundary). A roll every 63 rows."""
    a, b, sbar = 0.10, 0.88, 0.011; om = sbar ** 2 * (1 - a - b); c = sr_annual / np.sqrt(ANN)
    z = rng.standard_t(6, n) / np.sqrt(6 / 4); h = np.empty(n); r = np.empty(n); h[0] = sbar ** 2
    for t in range(n):
        if t:
            h[t] = om + a * (r[t - 1] - mu) ** 2 + b * h[t - 1]
        sig = np.sqrt(h[t]); mu = c * sbar * (sig / sbar) ** k; r[t] = mu + sig * z[t]
    mark = 2000.0 * np.cumprod(1 + r); prev = np.r_[2000.0, mark[:-1]]
    idx = pd.bdate_range(start, periods=n)
    return pd.DataFrame({'mark': mark, 'pts': mark - prev, 'ret': r, 'roll': (np.arange(n) % 63) == 62}, index=idx)


def _pop_dsr(k, rng, n=400_000):
    D = _fake(n, k, rng); e = exposure(sd_through(D.ret)).to_numpy()
    A = _arrays(D, 'ES'); nm, _, sc = _net(e, A); nb, _, scb = _net(np.where(np.isnan(e), np.nan, 1.0), A)
    return sharpe(nm[sc]) - sharpe(nb[sc])

K_NULL = 1.35        # pilot (selftest generator, 3 x 1,000,000 days each): population dSR +0.0047 at k 1.3, -0.0104 at 1.4; k 0 -> +0.097


# ---------------------------------------------------------------- real data
def iv_close(symbol):
    """Daily index close from iv_daily_history (CBOE, ~16:15 ET: AFTER the 16:00 ES mark, so a decision at session t uses the close of
    the session BEFORE t). Implied vol is not an outcome; read-only."""
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); env[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=env['DB_HOST'], port=int(env['DB_PORT']), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])
    cur = c.cursor()
    cur.execute('select trade_date, close::float from iv_daily_history where symbol = %s and close > 0 order by trade_date', (symbol,))
    rows = cur.fetchall(); c.close()
    return pd.Series([r[1] for r in rows], index=pd.to_datetime([r[0] for r in rows]).astype('datetime64[ns]'), dtype=float)


def prev_close_on(index, s):
    """For each session date, the close of the latest date strictly BEFORE it."""
    L = pd.merge_asof(pd.DataFrame({'d': pd.DatetimeIndex(index).astype('datetime64[ns]')}),
                      pd.DataFrame({'d': pd.DatetimeIndex(s.index).astype('datetime64[ns]'), 'v': s.to_numpy(float)}), on='d', allow_exact_matches=False)
    return pd.Series(L.v.to_numpy(float), index=index)


def stage_frame(root, stage):
    D = P.load(root, allow=('vault',) if stage == 'vault' else ())
    D = (D.set_index('trade_date') if 'trade_date' in D.columns else D).sort_index()
    a, b = (pd.Timestamp(x) for x in STAGES[stage])
    return D[(D.index >= a) & (D.index <= b)]


def both_arms(D, e, root):
    rm = net_returns(D, e, root); rb = net_returns(D, e.where(e.isna(), 1.0), root)
    assert rm.index.equals(rb.index)
    return rm, rb


def binary_mes(D, e, root, idx):
    """Reported $4k form: hold 1 MES when e >= 0.5 else flat, vs 1 MES always; evaluate.pnl_from_positions + personal_eval."""
    pos_m = (e >= 0.5).astype(float).where(e.notna(), 0.0); pos_b = e.notna().astype(float)
    out = {}
    for name, pos in (('managed_1_or_0_MES', pos_m), ('buy_and_hold_1_MES', pos_b)):
        net = E.pnl_from_positions(D, pos, root, 'PERSONAL', SLIP_TICKS).loc[idx, 'net'].to_numpy(float)
        ev = E.personal_eval(net)
        ev['return_per_dd'] = float(ev['per_year_usd'] / -ev['max_drawdown_usd']) if ev['max_drawdown_usd'] < 0 else None
        ev['share_days_held'] = float(pos.loc[idx].mean()) if name.startswith('managed') else 1.0
        out[name] = ev
    return out


def stage_result(stage):
    res = {}
    for root in ('ES', 'NQ'):
        D = stage_frame(root, stage); s = sd_through(D['ret'])
        f2 = F2.sigma20(root, stage).reindex(D.index); both = s.shift(1).notna() & f2.notna()
        assert float((s.shift(1)[both] - f2[both]).abs().max()) < 1e-12, 'sd_through != f2_pre_fomc.sigma20'      # hr-022 parity
        e = exposure(s); rm, rb = both_arms(D, e, root)
        R = {'days': int(len(rm)), 'first': str(rm.index[0].date()), 'last': str(rm.index[-1].date()), 'unpriced': int(rm.unpriced.sum()),
             'mean_exposure': float(rm.e_prev.mean()), 'share_full': float((rm.e_prev >= 1.0).mean()),
             'managed': arm_stats(rm.net), 'buy_and_hold': arm_stats(rb.net), 'test': dsr_test(rm.net, rb.net),
             'test_block5': dsr_test(rm.net, rb.net, 5, 2000), 'test_block60': dsr_test(rm.net, rb.net, 60, 2000)}
        R['eras'] = {}
        for a, b in ERAS:
            m = (rm.index >= a) & (rm.index <= b)
            if m.sum() > 120:
                R['eras'][f'{a[:4]}-{b[:4]}'] = {'days': int(m.sum()), **dsr_test(rm.net[m], rb.net[m], MEAN_BLOCK, 2000)}
        R['binary_mes'] = binary_mes(D, e, root, rm.index)
        if root == 'ES':
            Mo = placebo_moments(D, e, root); np.save(os.path.join(OUTD, f'{stage}_placebo_ES.npy'), Mo)
            sr = sr_from_moments(Mo)
            assert abs(sr[0] - sharpe(rm.net)) < 1e-9
            R['placebo'] = {'p': float((1 + np.sum(sr[1:] >= sr[0])) / len(sr)), 'sr_real': float(sr[0]), 'sr_p95': float(np.quantile(sr[1:], 0.95)),
                            'sr_median': float(np.median(sr[1:]))}
            pd.DataFrame({'rm': rm.net, 'rb': rb.net, 'e_prev': rm.e_prev}).to_parquet(os.path.join(OUTD, f'{stage}_days_ES.parquet'))
            R['deflated_sharpe_managed'] = {'n1': V.deflated_sharpe(rm.net.to_numpy(float), 1),
                                            'domain_looks': V.deflated_sharpe(rm.net.to_numpy(float), V.trial_count('nq_es_10y_2016_2025'))}
            var = {'vol_target_1_over_sd': exposure(s, 1.0)}
            for sym in ('VIX', 'VIX1D'):
                var[f'{sym}_prev_close'] = exposure(prev_close_on(D.index, iv_close(sym)))
            R['variants'] = {}
            for k, ev in var.items():
                vm, vb = both_arms(D, ev, root)
                if len(vm) > 120:
                    R['variants'][k] = {'days': int(len(vm)), 'first': str(vm.index[0].date()), 'mean_exposure': float(vm.e_prev.mean()),
                                        'managed': arm_stats(vm.net), 'buy_and_hold': arm_stats(vb.net), **dsr_test(vm.net, vb.net, MEAN_BLOCK, 2000)}
        res[root] = R
    return res


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ daily, vol-managed long ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/volman_long.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def verdict():
    d = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_days_ES.parquet')) for s in ('vault', 'modern')])
    Mo = sum(np.load(os.path.join(OUTD, f'{s}_placebo_ES.npy')) for s in STAGES)
    sr = sr_from_moments(Mo); pp = float((1 + np.sum(sr[1:] >= sr[0])) / len(sr))
    t = dsr_test(d.rm, d.rb)
    return {'days': int(len(d)), 'managed': arm_stats(d.rm), 'buy_and_hold': arm_stats(d.rb), 'test': t, 'placebo_p': pp,
            'PASS': bool(t['p'] <= 0.05 and pp <= 0.05)}


def run(stage, user_go):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if stage == 'vault':
        mp = os.path.join(OUTD, 'modern.json')
        if not os.path.exists(mp) or json.load(open(mp))['floor']['STOP']:
            sys.exit('vault refused: modern not opened or failed the floor (prereg)')
    code = {p: F2.sha(p) for p in ('scripts/quant/volman_long.py', 'scripts/quant/f2_pre_fomc.py', PREREG)}
    look = log_look(stage, f'Vol-managed long {stage.upper()}: ES e = min(1, (median sd / sd)^2) vs buy-and-hold, Sharpe difference',
                    {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        t = res['ES']['test']
        res['floor'] = {'dSR': t['dSR'], 'p': t['p'], 'STOP': bool(not (t['dSR'] > 0 and t['p'] <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}; res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


# ---------------------------------------------------------------- outcome-blind counts
def counts():
    """Row / price-availability masks only: no return, sd or exposure VALUE is read."""
    out = {}
    for s in STAGES:
        for root in ('ES', 'NQ'):
            D = stage_frame(root, s); have = D['ret'].notna()
            sd_ok = have.astype(float).rolling(SD_N, min_periods=1).sum() >= SD_MIN
            e_ok = sd_ok.astype(float).rolling(MED_N, min_periods=1).sum() >= MED_MIN
            first = e_ok[e_ok].index.min()
            out[f'{s}_{root}'] = {'sessions': int(len(D)), 'with_return': int(have.sum()), 'rolls': int(D['roll'].fillna(False).sum()),
                                  'first_exposure': str(first.date()) if first is not pd.NaT else None,
                                  'scored_days_approx': int(e_ok.sum()) - 1 if first is not pd.NaT else 0}
        D = stage_frame('ES', s)
        for sym in ('VIX', 'VIX1D'):
            out[f'{s}_{sym}_prev_close_available'] = int(prev_close_on(D.index, iv_close(sym)).notna().sum())
    print(json.dumps(out, indent=1, default=str))
    return out


# ---------------------------------------------------------------- selftest
def _rule_pass(Dm, Dv, n_boot=1000, n_pl=200, seed=0):
    """The full frozen rule on two synthetic stages: floor on the first, then pooled bootstrap + pooled placebo."""
    em = exposure(sd_through(Dm.ret)); rm, rb = both_arms(Dm, em, 'ES')
    t = dsr_test(rm.net, rb.net, MEAN_BLOCK, n_boot, seed)
    if not (t['dSR'] > 0 and t['p'] <= FLOOR_P):
        return False, t['p']
    ev = exposure(sd_through(Dv.ret)); vm, vb = both_arms(Dv, ev, 'ES')
    tp = dsr_test(np.r_[vm.net, rm.net], np.r_[vb.net, rb.net], MEAN_BLOCK, n_boot, seed + 1)
    sr = sr_from_moments(placebo_moments(Dm, em, 'ES', n_pl, seed) + placebo_moments(Dv, ev, 'ES', n_pl, seed + 7))
    pp = (1 + np.sum(sr[1:] >= sr[0])) / len(sr)
    return bool(tp['p'] <= 0.05 and pp <= 0.05), t['p']


def selftest(reps_null=600, reps_alt=300):
    res = []; rng = np.random.default_rng(273)
    D = _fake(1500, 0.0, rng); e1 = exposure(sd_through(D.ret))
    D2 = D.copy(); D2.iloc[801:, D2.columns.get_loc('ret')] = rng.normal(0, 0.05, len(D2) - 801)
    e2 = exposure(sd_through(D2.ret))
    res.append(('causal: e[t] unchanged when every return after t is altered (t = 800)', np.allclose(e1[:801], e2[:801], equal_nan=True)
                and not np.allclose(e1[801:], e2[801:], equal_nan=True), None))
    s = sd_through(D.ret); m = s.rolling(MED_N, min_periods=MED_MIN).median(); ok = e1.notna()
    res.append(('cap: 0 < e <= 1; e = 1 exactly where sd <= its median; warm-up NaN', bool((e1[ok] > 0).all() and (e1[ok] <= 1).all()
                and ((e1[ok] == 1) == (s[ok] <= m[ok])).all() and e1.isna().sum() == MED_MIN - 1 + SD_MIN - 1), int(e1.isna().sum())))
    ei = (e1 >= 0.5).astype(float).where(e1.notna())
    mine = net_returns(D, ei, 'ES'); A = _arrays(D, 'ES')
    ev = E.pnl_from_positions(D, ei.fillna(0.0), 'ES', 'PERSONAL', SLIP_TICKS).loc[mine.index, 'net']
    diff = float(np.abs(mine.net.to_numpy() * A['den'][D.index.get_indexer(mine.index)] - ev.to_numpy()).max())
    res.append(('cost parity: whole-contract exposure reproduces evaluate.pnl_from_positions $ (rolls and changes included)', diff < 1e-8
                and int(D.roll.sum()) > 10, diff))
    Mo = placebo_moments(D, e1, 'ES', 50, 1); sr = sr_from_moments(Mo)
    res.append(('placebo row 0 = the real managed Sharpe; draws differ', abs(sr[0] - sharpe(net_returns(D, e1).net)) < 1e-9
                and np.std(sr[1:]) > 0, float(sr[0])))
    p1, full = [], 0
    for k in range(reps_null):
        Dm, Dv = _fake(2150, K_NULL, rng), _fake(1500, K_NULL, rng, start='2010-03-11')
        ps, p = _rule_pass(Dm, Dv, seed=k); full += ps; p1.append(p)
    a1 = float(np.mean(np.array(p1) <= 0.05)); a2 = full / reps_null
    res.append((f'null (k = {K_NULL}, population dSR ~0): single-stage dSR test p <= 0.05 in <= 0.08 of {reps_null} (cv-120)', a1 <= 0.08, a1))
    res.append(('null: the full rule (floor + pooled + placebo) passes <= 0.08', a2 <= 0.08, a2))
    power = {}
    for kk in (0.0, 0.7):
        ok_ = 0
        for k in range(reps_alt):
            Dm, Dv = _fake(2150, kk, rng), _fake(1500, kk, rng, start='2010-03-11')
            ok_ += _rule_pass(Dm, Dv, seed=10_000 + k)[0]
        power[kk] = ok_ / reps_alt
    res.append(('power reported: k 0 = Moreira-Muir world (population dSR ~+0.10), k 0.7 (~+0.05)', True, power))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=list(STAGES)); ap.add_argument('--user-go', default=None)
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUTD, exist_ok=True)
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.counts:
        json.dump(counts(), open(os.path.join(OUTD, 'counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if not a.stage:
        ap.error('give --stage, --counts or --selftest')
    run(a.stage, a.user_go)
