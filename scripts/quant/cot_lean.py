"""COT lean for PROP: CFTC Traders in Financial Futures leveraged-fund positioning extremes as a weekly lean, traded INSIDE the regular session
(prereg docs/COT_LEAN_PREREG_20261203.md; family cot_lean_20261203; register row 275). User 2026-12-03: "Go on COT" (after "Ignore the 4k im not
trading personal anytime soon": judged for PROP, intraday, flat by 16:59; MES traded, MNQ reported).
Signal (the stat model's own COT input, hr-022): lev = (leveraged-fund long - short) / open interest of the S&P 500 Consolidated report;
lev_pct = share of the previous 155 reports below the current one (rolling 156, min 52), as features_v3_fix.f_cot_v3 computes it, with its
availability rule (as_of + 7 days 18:00 ET, the 2023 ION delays, shutdown windows -> no value). The value known at 09:30 ET of each NYSE session.
Lean (contrarian, fixed before any look): +1 (long) when lev_pct <= 0.20 (funds among the most short of their last 3 years), -1 when >= 0.80, else 0.
Trade on a lean session: 1 MES in the lean direction from 09:35 ET (px_at: the 09:34 bar's close; the 09:30-09:34 dead zone, cv-057) to the NYSE
close (16:00, 13:00 on early closes). Same contract at entry and exit, else ineligible. x = (lean x log return - round-trip cost) / sigma20
(F2.sigma20: daily sd known at entry). PROP cost: Lucid MES fee x 2 + 1 tick per side (evaluate.instrument('ES', 'PROP')).
TWO-SIDED primary (the literature disagrees on the sign: section 1 of the prereg): p = 2 min(p(mean > 0), p(mean < 0)).
Stages (each opened ONCE, look logged before any return, hr-023):
  --stage modern : 2016-09-09..2025-05-16 (lean from 2017 after the 52-report warm-up); FLOOR: STOP unless two-sided bootstrap p <= 0.20.
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go AND a TFF 2009-2016 file (the public CFTC API; not fetched unless the floor passes);
                   then the POOLED verdict.
  --counts (outcome-blind) / --selftest."""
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
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model'))
import evaluate as E  # noqa: E402
import f2_pre_fomc as F2  # noqa: E402  (load_minutes, px_at, sigma20, summ, sha, era, STAGES: frozen, hr-022)
import f2b_calendar as F2B  # noqa: E402  (long_days: XNYS sessions + early-close clocks)
import features_v3_fix as FV3  # noqa: E402  (f_cot_v3: the stat model's COT inputs, hr-022)
import validate as V  # noqa: E402

FAMILY = 'cot_lean_20261203'
PREREG = 'docs/COT_LEAN_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'cotlean')
STAGES = F2.STAGES
SLIP_TICKS = F2.SLIP_TICKS
FLOOR_P = F2.FLOOR_P
LO, HI = 0.20, 0.80                    # extreme fifths of the rolling 3-year percentile (rank-based, hr-003)
ENTRY = '09:35'
BLOCK = 5                              # stationary bootstrap mean block = one lean week of sessions
N_PLACEBO, SEED = 10000, 275_001
TAG = {'ES': 'es', 'NQ': 'nq'}


def two_sided(x, reps=10000, seed=SEED, block=BLOCK):
    x = np.asarray(pd.Series(x).dropna(), float)
    if len(x) < 10:
        return float('nan')
    return float(min(1.0, 2 * min(V.stationary_boot_p(x, mean_block=block, reps=reps, seed=seed),
                                  V.stationary_boot_p(-x, mean_block=block, reps=reps, seed=seed))))


def cot_at(sessions, clock, root):
    """f_cot_v3's lev_pct (and lev) for `root` known at `clock` ET on each session date (the stat model's exact function and mask)."""
    S = pd.DatetimeIndex(sessions)
    ts = pd.to_datetime([f'{d:%Y-%m-%d} {clock}' for d in S]).tz_localize('America/New_York').tz_convert('UTC')
    ev = pd.DataFrame({'decision_ts': pd.Series(ts), 'trade_date': pd.Series(S)})
    out = FV3.f_cot_v3(ev)
    t = TAG[root]
    return pd.DataFrame({'lev': out[f'cot_{t}_lev'].to_numpy(), 'lev_pct': out[f'cot_{t}_lev_pct'].to_numpy()}, index=S)


def lean_of(pct):
    p = np.asarray(pct, float)
    return np.where(np.isnan(p), 0, np.where(p <= LO, 1, np.where(p >= HI, -1, 0))).astype(int)


def session_table(root, stage, counts_only=False):
    """One row per NYSE session in the stage: lean (known 09:30), entry 09:35 and close prices, contracts, and (unless counts_only) the
    long-side RTH log return r, cost, sigma20; plus the reported hold form (lean known at the previous close, close-to-close and overnight)."""
    a, b = STAGES[stage]
    S, D = F2B.long_days(a, b)
    S = S[(S >= pd.Timestamp(a)) & (S <= pd.Timestamp(b))]
    D = D.loc[S]
    M = F2.load_minutes(root, a, b)
    p_in = F2.px_at(M, ENTRY)
    p16, p13 = F2.px_at(M, '16:00'), F2.px_at(M, '13:00')
    cl = pd.DataFrame({d: (p13 if ck == '13:00' else p16).reindex([d]).iloc[0] for d, ck in D.close_clock.items()}).T
    en = p_in.reindex(S)
    c = cot_at(S, '09:30', root)
    prev = pd.Series(S[:-1], index=S[1:])
    T = pd.DataFrame(index=S)
    T['lev_pct'] = c.lev_pct; T['lean'] = lean_of(c.lev_pct)
    T['px_in'] = en.px.astype(float); T['c_in'] = en.contract
    T['px_out'] = cl.px.astype(float); T['c_out'] = cl.contract
    T['eligible'] = T.px_in.notna() & T.px_out.notna() & (T.c_in == T.c_out)
    # reported hold form: lean known at the PREVIOUS session's close clock (reports become available 18:00 ET, so after that close)
    pc = cot_at(prev.to_numpy(), '16:00', root)
    T['lean_hold'] = pd.Series(lean_of(pc.lev_pct.to_numpy()), index=prev.index).reindex(S).fillna(0).astype(int)
    T['px_prev'] = cl.px.astype(float).reindex(prev.reindex(S).to_numpy()).to_numpy()
    T['c_prev'] = cl.contract.reindex(prev.reindex(S).to_numpy()).to_numpy()
    T['hold_ok'] = T.px_prev.notna() & T.px_out.notna() & (T.c_prev == T.c_out) & T.eligible
    if counts_only:
        return T
    return add_outcomes(T, root, F2.sigma20(root, stage).reindex(S).to_numpy())


def add_outcomes(T, root, sigma):
    """Returns and costs for a session table (separate so the selftest checks the arithmetic on synthetic prices, outcome-blind)."""
    T = T.copy()
    usd, tick, fee = E.instrument(root, 'PROP')
    T['sigma'] = sigma
    T['r'] = np.where(T.eligible, np.log(T.px_out / T.px_in), np.nan)
    T['cost'] = (fee + 2.0 * SLIP_TICKS * tick * usd) / (T.px_in * usd)
    T['g'] = T.r / T.sigma                               # long-side RTH move in sigma units (gross)
    T['cs'] = T.cost / T.sigma
    T['x'] = np.where(T.lean != 0, T.lean * T.g - T.cs, np.nan)
    T['usd'] = np.where(T.lean != 0, T.lean * (T.px_out - T.px_in) * usd - fee - 2 * SLIP_TICKS * tick * usd, np.nan)
    T['r_cc'] = np.where(T.hold_ok, np.log(T.px_out / T.px_prev), np.nan)
    T['r_on'] = np.where(T.hold_ok, np.log(T.px_in / T.px_prev), np.nan)
    T['x_hold'] = np.where(T.lean_hold != 0, T.lean_hold * T.r_cc / T.sigma, np.nan)
    T['x_on'] = np.where(T.lean_hold != 0, T.lean_hold * T.r_on / T.sigma, np.nan)
    return T


def placebo(T, n=N_PLACEBO, seed=SEED):
    """The lean series rotated in time over the stage's sessions (validate.circular_shift_placebo: long / short / flat shares and the
    lean's persistence kept, timing broken); statistic = mean x over the sessions the rotated lean trades. Returns (real, draws)."""
    ok = (T.eligible & T.g.notna() & T.cs.notna()).to_numpy()
    g = np.where(ok, T.g.to_numpy(float), 0.0); cs = np.where(ok, T.cs.to_numpy(float), 0.0)
    L = T.lean.to_numpy(float)
    real_n = np.sum(np.abs(L) * ok); real = float(np.sum(L * g - np.abs(L) * cs) / real_n)
    P = V.circular_shift_placebo(L, n=n, seed=seed, min_shift=1)   # ALL offsets: the kit default (skip offsets within T/10) rejected a
    #   true null 8.5-9.9% of the time at 0.05 for this persistent lean (12-03 calibration, 1,000 runs); all offsets 5.7% (exact 4.7%)
    num = P @ g - np.abs(P) @ cs; den = np.abs(P) @ ok.astype(float)
    return real, num / np.where(den > 0, den, np.nan), np.c_[num, den]


def placebo_p2(real, draws):
    d = draws[~np.isnan(draws)]
    return float(min(1.0, 2 * min((1 + np.sum(d >= real)) / (len(d) + 1), (1 + np.sum(d <= real)) / (len(d) + 1))))


def stage_result(stage):
    out = {}
    for root, seed in (('ES', SEED), ('NQ', SEED + 7)):
        T = session_table(root, stage)
        ev = T[(T.lean != 0) & T.eligible & T.x.notna()]
        real, draws, nd = placebo(T, seed=seed)
        x = F2.summ(ev.x); x['p_two_sided'] = two_sided(ev.x, seed=seed); x['p_boot_block1_one_sided'] = x.pop('p_boot', None)
        r = {'x': x, 'usd_per_session': float(ev.usd.mean()),
             'placebo': {'real': real, 'median': float(np.nanmedian(draws)), 'p_two_sided': placebo_p2(real, draws)},
             'by_lean': {int(k): {'n': int(len(g)), 'mean_x': float(g.x.mean()), 'usd': float(g.usd.mean())} for k, g in ev.groupby('lean')},
             'by_era': {k: {'n': int(len(g)), 'mean_x': float(g.x.mean())} for k, g in ev.groupby(ev.index.map(lambda d: F2.era(pd.Timestamp(d))))},
             'by_year': {int(k): {'n': int(len(g)), 'mean_x': float(g.x.mean())} for k, g in ev.groupby(ev.index.year)},
             'hold_form_reported': {'close_to_close': F2.summ(T.x_hold), 'overnight_part': F2.summ(T.x_on)},
             'lean_sessions': int((T.lean != 0).sum()), 'ineligible_lean_sessions': int(((T.lean != 0) & ~T.eligible).sum())}
        r['x']['p_two_sided_block1'] = two_sided(ev.x, seed=seed, block=1); r['x']['p_two_sided_block20'] = two_sided(ev.x, seed=seed, block=20)
        out[root if root == 'ES' else 'NQ_reported'] = r
        if root == 'ES':
            np.save(os.path.join(OUTD, f'{stage}_placebo_ES.npy'), nd)
            T.to_parquet(os.path.join(OUTD, f'{stage}_sessions_ES.parquet'))
    return out


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ RTH sessions x CFTC TFF lean ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/cot_lean.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def verdict():
    T = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_sessions_ES.parquet')) for s in STAGES])
    ev = T[(T.lean != 0) & T.eligible & T.x.notna()]
    nd = sum(np.load(os.path.join(OUTD, f'{s}_placebo_ES.npy')) for s in STAGES)          # pooled placebo: summed numerators / denominators
    real = float(ev.x.sum() / len(ev)); draws = nd[:, 0] / nd[:, 1]
    st = {s: json.load(open(os.path.join(OUTD, f'{s}.json')))['ES']['x']['mean'] for s in STAGES}
    p2 = two_sided(ev.x); pp = placebo_p2(real, draws)
    same = bool(np.sign(st['modern']) == np.sign(st['vault']) == np.sign(real))
    out = {'pooled_x': F2.summ(ev.x), 'p_two_sided': p2, 'placebo_p_two_sided': pp, 'stage_means': st, 'same_sign_both_stages': same,
           'direction': 'contrarian' if real > 0 else 'follow', 'usd_per_session': float(ev.usd.mean()),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(ev.x.to_numpy(float), 1),
                                        'domain_looks': V.deflated_sharpe(ev.x.to_numpy(float), V.trial_count('nq_es_10y_2016_2025'))}}
    out['PASS'] = bool(p2 <= 0.05 and pp <= 0.05 and same)
    return out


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
        sys.exit('vault needs the TFF 2009-2016 file first (prereg section 4); not built at freeze')
    code = {p: F2.sha(p) for p in ('scripts/quant/cot_lean.py', 'scripts/quant/f2_pre_fomc.py', 'scripts/quant/f2b_calendar.py',
                                    'scripts/stat_model/features_v3_fix.py', PREREG)}
    look = log_look(stage, f'COT lean {stage.upper()}: leveraged-fund positioning extremes, contrarian, RTH 09:35-close, ES 1 MES (PROP), two-sided',
                    {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        x = res['ES']['x']
        res['floor'] = {'mean_x': x.get('mean'), 'p_two_sided': x['p_two_sided'], 'STOP': bool(not (x['p_two_sided'] <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}; res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    out = {}
    for root in ('ES', 'NQ'):
        T = session_table(root, 'modern', counts_only=True)
        L = T.lean; run_id = (L != L.shift()).cumsum(); runs = T[L != 0].groupby(run_id[L != 0]).size()
        out[f'modern_{root}'] = {'sessions': int(len(T)), 'first_lean_value': str(T.lev_pct.first_valid_index()), 'lean_long': int((L == 1).sum()),
                                 'lean_short': int((L == -1).sum()), 'lean_eligible': int(((L != 0) & T.eligible).sum()), 'lean_runs': int(len(runs)),
                                 'median_run_sessions': float(runs.median()), 'by_year_long': L.groupby(T.index.year).apply(lambda s: int((s == 1).sum())).to_dict(),
                                 'by_year_short': L.groupby(T.index.year).apply(lambda s: int((s == -1).sum())).to_dict(),
                                 'hold_lean_sessions': int((T.lean_hold != 0).sum())}
    out['vault'] = 'no TFF file before 2016 on disk; fetched (public CFTC API, positions only) only if the modern floor passes and the user says go'
    print(json.dumps(out, indent=1, default=str))
    return out


def _indep_lev_pct(sessions, clock='09:30'):
    """Independent re-derivation (cv-020) from the raw parquet by plain loops: the latest ES_CONSOL report with available_from_et <= the clock,
    lev = (lev long - lev short) / OI, pct = share of the previous 155 reports' lev below it (>= 52 reports). No 2023 ION overrides, no
    shutdown mask: those dates are expected to differ and are excluded by the caller."""
    c = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'cot_tff_2016_2026.parquet'))
    g = c[c.series == 'ES_CONSOL'].sort_values('as_of_date').reset_index(drop=True)
    lev = ((g.Lev_Money_Positions_Long_All - g.Lev_Money_Positions_Short_All) / g.Open_Interest_All.astype(float)).to_list()
    av = pd.to_datetime(g.available_from_et).to_list()
    out = {}
    for d in sessions:
        t = pd.Timestamp(f'{d:%Y-%m-%d} {clock}')
        k = max([i for i in range(len(av)) if av[i] <= t], default=None)
        if k is None:
            out[d] = np.nan; continue
        lo = max(0, k - 155); prior = lev[lo:k]
        out[d] = np.nan if k - lo + 1 < 52 else sum(v < lev[k] for v in prior) / len(prior)
    return pd.Series(out)


def selftest(power_reps=300):
    res = []
    # 1. signal = an independent loop re-derivation (outside the ION 2023 delay and shutdown windows)
    S = pd.DatetimeIndex(pd.bdate_range('2017-01-03', '2025-05-16')[::7])
    mine = cot_at(S, '09:30', 'ES').lev_pct; ind = _indep_lev_pct(S)
    skip = ((S >= '2018-12-22') & (S <= '2019-03-22')) | ((S >= '2023-01-31') & (S <= '2023-04-30'))
    a_, b_ = mine[~skip], ind[~skip]; d = (a_ - b_).abs()
    res.append(('lev_pct == independent loop re-derivation (outside ION-2023 / shutdown windows); NaN in the same places',
                bool(d.max() < 1e-12 and (a_.isna() == b_.isna()).all() and a_.notna().sum() >= len(a_) - 2),
                {'n': int((~skip).sum()), 'max_diff': float(d.max()), 'nan_both': int(a_.isna().sum())}))
    # 2. causality: the report behind each session's value was available by 09:30 that day (a report as_of Tue counts from the NEXT Tue 18:00)
    tue = pd.Timestamp('2022-06-14'); s1 = cot_at(pd.DatetimeIndex([pd.Timestamp('2022-06-21'), pd.Timestamp('2022-06-22')]), '09:30', 'ES').lev
    c = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'cot_tff_2016_2026.parquet')); g = c[c.series == 'ES_CONSOL'].set_index('as_of_date')
    lv = lambda a: float((g.loc[a].Lev_Money_Positions_Long_All - g.loc[a].Lev_Money_Positions_Short_All) / g.loc[a].Open_Interest_All)
    res.append(('report as_of 2022-06-14 used from 2022-06-22 09:30, not 06-21 (06-21 uses as_of 06-07)',
                abs(s1.iloc[1] - lv('2022-06-14')) < 1e-12 and abs(s1.iloc[0] - lv('2022-06-07')) < 1e-12, {str(k)[:10]: v for k, v in s1.items()}))
    # 3. lean mapping
    res.append(('lean: <=0.20 long, >=0.80 short, NaN flat', list(lean_of([0.0, 0.2, 0.21, 0.79, 0.8, 1.0, np.nan])) == [1, 1, 0, 0, -1, -1, 0], None))
    # 4. prices: entry = the 09:34 bar close, early close exits at the 12:59 bar close; x and $ by hand
    T = session_table('ES', 'modern', counts_only=True)          # prices + lean only: no return of any session is computed (outcome-blind)
    M = F2.load_minutes('ES', '2019-11-25', '2019-11-29')
    bar = lambda dd, mod: float(M[(M.d == pd.Timestamp(dd)) & (M['mod'] == mod)].close.iloc[0])
    r4 = T.loc[pd.Timestamp('2019-11-29')]
    res.append(('2019-11-29: entry = 09:34 bar close, exit = 12:59 bar close (13:00 early close)',
                r4.px_in == bar('2019-11-29', 574) and r4.px_out == bar('2019-11-29', 779), {'in': r4.px_in, 'out': r4.px_out}))
    usd, tick, fee = E.instrument('ES', 'PROP')
    fk = pd.DataFrame({'lean': [-1, 1, 0], 'eligible': [True, True, True], 'px_in': [4000.0, 4000.0, 4000.0], 'px_out': [3990.0, 4010.25, 4010.0],
                       'lean_hold': [-1, 0, 1], 'hold_ok': [True, True, True], 'px_prev': [4005.0, 4005.0, 4005.0]})
    fk = add_outcomes(fk, 'ES', np.array([0.01, 0.01, 0.01])); row = fk.iloc[0]
    hx = (row.lean * np.log(row.px_out / row.px_in) - (fee + 2 * tick * usd) / (row.px_in * usd)) / row.sigma
    hu = row.lean * (row.px_out - row.px_in) * usd - fee - 2 * tick * usd
    res.append(('x and $ by hand on synthetic prices (PROP: Lucid MES fee 2 x $0.50 + 1 tick per side); flat session has no x',
                abs(hx - row.x) < 1e-12 and abs(hu - row.usd) < 1e-9 and abs(hu - 46.5) < 1e-9 and fee == 1.0 and np.isnan(fk.x.iloc[2])
                and abs(fk.x_hold.iloc[0] - (-np.log(3990 / 4005) / 0.01)) < 1e-12, {'x': row.x, 'usd': row.usd}))
    # 5-6. null calibration with the REAL lean series and synthetic moves (drift on: the placebo must stay calibrated, the bootstrap is
    #      expected to be fooled by drift x long/short mix, which is why both gates are needed)
    L = T.lean.to_numpy(float); n = len(L); rng = np.random.default_rng(5)
    t5 = lambda k: rng.standard_t(5, k) / np.sqrt(5 / 3) * 0.8
    pl, bt = [], []
    for s in range(400):
        Tm = pd.DataFrame({'lean': L.astype(int), 'eligible': True, 'g': t5(n) + 0.04, 'cs': 0.01}, index=T.index)
        real, dr, _ = placebo(Tm, n=1000, seed=s); pl.append(placebo_p2(real, dr) <= 0.05)
        Tz = Tm.assign(g=t5(n)); xz = (Tz.lean * Tz.g)[Tz.lean != 0]; bt.append(two_sided(xz, reps=1000, seed=s) <= 0.05)
    res.append(('placebo two-sided calibrated under drift: p<=0.05 in <= 8% of 400 (cv-120 binomial bound)', np.mean(pl) <= 0.08, float(np.mean(pl))))
    res.append(('bootstrap two-sided calibrated at zero drift: <= 8% of 400', np.mean(bt) <= 0.08, float(np.mean(bt))))
    # 7. power of the FULL rule (floor, vault same sign, pooled bootstrap + placebo): modern = the real lean, vault = the real lean rotated
    power = {}
    for eff in (0.10, 0.07, 0.05, 0.03, 0.0):
        ok = 0; reps = 300 if eff == 0.0 else power_reps
        for s in range(reps):
            Lv = np.roll(L, 700 + s)[:1630]
            Tm = pd.DataFrame({'lean': L.astype(int), 'eligible': True, 'g': t5(n) + eff * L, 'cs': 0.0})
            Tv = pd.DataFrame({'lean': Lv.astype(int), 'eligible': True, 'g': t5(len(Lv)) + eff * Lv, 'cs': 0.0})
            xm = (Tm.lean * Tm.g)[Tm.lean != 0]; xv = (Tv.lean * Tv.g)[Tv.lean != 0]
            if not two_sided(xm, reps=500, seed=s) <= FLOOR_P:
                continue
            rm, _, nm = placebo(Tm, n=500, seed=s); rv, _, nv = placebo(Tv, n=500, seed=s + 1)
            nd = nm + nv; real = float((xm.sum() + xv.sum()) / (len(xm) + len(xv)))
            same = np.sign(xm.mean()) == np.sign(xv.mean()) == np.sign(real)
            ok += int(same and two_sided(np.r_[xm, xv], reps=500, seed=s) <= 0.05 and placebo_p2(real, nd[:, 0] / nd[:, 1]) <= 0.05)
        power[eff] = ok / reps
    res.append(('power reported; false pass at 0 <= 0.06 (two-sided 0.05 x same-sign)', power[0.0] <= 0.06, power))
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
