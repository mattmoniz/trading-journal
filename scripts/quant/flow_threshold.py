"""Published-flow batch: two pre-registered tests of FORCED flows taken from published papers, neither tested here before (prereg
docs/PUBLISHED_FLOWS_PREREG_20261213.md; family published_flows_20261213; register row 492). The user 2026-12-13: "my challenge to you was
trying to find out and scour around for [edge] yourself ... either in the data or in research online, anything". PERSONAL bucket pricing.

TEST T, THRESHOLD rebalancing signal (Harvey, Mazzoleni & Melone 2025, NBER w33554, Appendix B eq. B.1 + eq. 2; row 274 tested only the
  paper's Calendar signal): 26 copies of a 60/40 S&P / 10-year-note portfolio, one per tolerance band delta = 0%, 0.1%, ... 2.5%. Each
  drifts with daily ES and ZN futures returns: d = w(1+R_ES) / (w(1+R_ES) + (1-w)(1+R_ZN)); its signal that day = d - 60%; its weight
  after the day = 60% when the weight BEFORE the day was at least delta away from 60% (it rebalanced during the day), else d. Threshold
  signal_t = the simple mean of the 26 signals (eq. 2). TRADE: every session t after a 63-session warm-up hold sign(-c_t) x 1 MES from
  t's 16:00 ET mark to the next row's mark, c_t = signal_t minus the mean of its own prior 252 values (validate.causal_demean: stocks
  more overweight than usual -> funds must sell more than usual -> short). The centring was fixed BEFORE the freeze on the outcome-blind
  counts: sign(-signal_t) itself is short on 79% of 2016-25 days (stocks out-ran bonds), a bet against the market's drift, not on the
  flow; the paper's regression has an intercept that does the same job. The raw sign rule is reported. Daily x_t = net $ of the day
  (evaluate.pnl_from_positions, PERSONAL MES, 1 tick per side on every change) / (1 MES notional at the entry mark x sigma20).
TEST M, MONTH-END Treasury buying (Hartley & Schwarz: bond index funds must buy as the index's duration extends at month-end; 10-year
  futures +0.17% over the last 3 sessions, 1990-2018): long 1 unit of ZN from the 15:00 ET mark of the 4th-to-last NYSE session of the
  month to the mark of the last session. One window per month. x = net $ / (notional at entry x sigma20 x sqrt(3)), scored with
  flow_calendar.score (the frozen row-274 scorer, hr-022).
Stages per test, as row 274 (look logged before any return is read, hr-023):
  --stage modern : 2016-09-09..2025-05-16; FLOOR per test: STOP unless mean x > 0 AND bootstrap p <= 0.20.
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go; only tests that passed their floor are scored.
  POOLED per test: bootstrap p(mean x > 0), Holm over the 2 tests (a stopped test counts p = 1) <= 0.05 AND its placebo p <= 0.05.
  Placebos: T = the position series rotated in time (validate.circular_shift_placebo: keeps the long / short mix and the persistence,
  breaks the timing); M = the same 3-session long anchored on a random session that touches no month's last 3, within +-63 sessions.
  --counts (outcome-blind: rows, windows, the signal's own spread and persistence) / --selftest (synthetic)."""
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
import f2_pre_fomc as F2  # noqa: E402  (sigma20, summ, sha, STAGES; frozen, hr-022)
import flow_calendar as FC  # noqa: E402  (nyse, month_ends, stage_rows, score, x_placebo, calendar_signal; frozen row 274, hr-022)
import validate as V  # noqa: E402

FAMILY = 'published_flows_20261213'
PREREG = 'docs/PUBLISHED_FLOWS_PREREG_20261213.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'pubflows')
STAGES = F2.STAGES
SLIP_TICKS = F2.SLIP_TICKS
FLOOR_P = F2.FLOOR_P
TARGET = FC.TARGET
DELTAS = np.round(np.arange(0, 26) * 0.001, 4)      # the paper's eq. 2: 0% .. 2.5% in 0.1% steps (26 bands)
BURN = 63                                           # sessions before the first trade: the widest band rebalances about once a quarter (paper)
CENTER_WINDOW, CENTER_MIN = 252, 60                 # validate.causal_demean's own defaults (trailing year of PRIOR rows)
M_DAYS = 3                                          # TEST M primary: the month's last 3 sessions (2 and 5 reported)
N_PLACEBO, SEED, NEIGHBOR = 10000, 492_001, FC.NEIGHBOR
BOOT_REPS_T = 5000                                  # daily x (about 2,100 rows): 5,000 paths keep the index arrays under ~300 MB
TESTS = ('T', 'M')
PAPER_END = pd.Timestamp('2023-03-17')              # last day of the rebalancing paper's sample
STRIKE_MOVE = pd.Timestamp('2021-01-14')            # bond index month-end strike moved from 15:00 to 16:00 ET
M_PAPER_END = pd.Timestamp('2018-12-31')            # last year of the month-end paper's sample


# ---------------------------------------------------------------- TEST T: signal
def threshold_signal(es_ret, zn_ret, deltas=DELTAS):
    """Eq. B.1 + eq. 2, literally. State w[j] = band j's weight after the previous row. Each row: d = drifted weight; signal_j = d - 60%;
    new w[j] = 60% when |w[j] - 60%| >= delta_j (the band was breached BEFORE this row, so it rebalanced during it), else d.
    Returns (mean over bands, per-band matrix rows x bands). NaN returns count as 0. Row 0 starts every band at 60%."""
    r1 = np.nan_to_num(np.asarray(es_ret, float)); r2 = np.nan_to_num(np.asarray(zn_ret, float))
    dl = np.asarray(deltas, float); w = np.full(len(dl), TARGET); S = np.empty((len(r1), len(dl)))
    for t in range(len(r1)):
        a = w * (1 + r1[t]); d = a / (a + (1 - w) * (1 + r2[t]))
        S[t] = d - TARGET
        w = np.where(np.abs(w - TARGET) >= dl - 1e-12, TARGET, d)
    return S.mean(axis=1), S


def t_signal(DES, ZN):
    """Signal on the ES rows of a stage (ZN returns aligned by trade date; a date ZN lacks counts as a flat bond day)."""
    sig, _ = threshold_signal(DES['ret'], ZN.reindex(DES.index))
    return pd.Series(sig, index=DES.index)


def t_center(sig):
    """Signal minus the mean of its own PRIOR 252 values (validate.causal_demean, prior rows only; NaN until 60 exist)."""
    return pd.Series(V.causal_demean(sig.to_numpy(float), window=CENTER_WINDOW, min_periods=CENTER_MIN), index=sig.index)


def t_positions(sig, index, centered=True):
    """sign(-centred signal) on every row from the warm-up on (centered=False: the raw sign(-signal), reported only); flat in the
    warm-up and on the last row (closed out at the stage end)."""
    s = t_center(sig) if centered else sig
    pos = np.sign(-s.reindex(index).fillna(0.0).to_numpy())
    pos[:BURN] = 0.0; pos[-1] = 0.0
    return pd.Series(pos, index=index)


def t_score(D, pos, root, sig20):
    """Daily table from the evaluator: net / cost per row, x = net / (entry mark x $ per point x sigma20), and the unsigned gross x `u`
    (so a placebo can re-sign the same rows: gross x = prev position x u). Rows before the first trade are dropped."""
    usd = E.instrument(root, 'PERSONAL')[0]
    pn = E.pnl_from_positions(D, pos, root, 'PERSONAL', SLIP_TICKS)
    norm = D['mark'].shift(1).astype(float) * usd * sig20.reindex(D.index).astype(float)
    T = pd.DataFrame({'net': pn.net, 'cost': pn.cost, 'gross': pn.gross, 'prev': pos.shift(1).fillna(0.0), 'pos': pos, 'norm': norm,
                      'u': (D['pts'].astype(float) * usd).fillna(0.0) / norm, 'unpriced': pn.unpriced}, index=D.index)
    T['x'] = T.net / T.norm
    T = T.iloc[BURN:]
    assert abs(float((T.prev * T.u * T.norm).sum() - T.cost.sum() - T.net.sum())) < 1e-6 * max(1.0, float(T.net.abs().sum()))
    return T


def t_placebo(T, n=N_PLACEBO, seed=SEED):
    """Real sum of gross x and n placebo sums: the held position series rotated by a random offset (at least a tenth of the rows)."""
    p = T.prev.to_numpy(float); u = T.u.fillna(0.0).to_numpy(float)
    P = V.circular_shift_placebo(p, n, seed)
    return float((p * u).sum()), P @ u


def hc_reg(y, x):
    """OLS y = a + b x with White (HC0) standard errors: the paper's own regression form. Returns b, its t and n."""
    y = np.asarray(y, float); x = np.asarray(x, float); ok = ~(np.isnan(y) | np.isnan(x)); y, x = y[ok], x[ok]
    if len(y) < 30:
        return {'n': int(len(y))}
    X = np.c_[np.ones(len(x)), x]; XtXi = np.linalg.inv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    cov = XtXi @ (X.T * e ** 2) @ X @ XtXi
    return {'n': int(len(y)), 'b': float(b[1]), 't': float(b[1] / np.sqrt(cov[1, 1]))}


def t_summ(x, seed=SEED):
    """Daily x: stationary bootstrap with the Politis-White block (the position is persistent), plus the Newey-West t as a second method."""
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 30:
        return {'n': int(len(x))}
    h = V.hac_mean_test(x)
    return {'n': int(len(x)), 'mean': float(x.mean()), 't': float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))),
            'p_boot': V.stationary_boot_p(x, mean_block=None, reps=BOOT_REPS_T, seed=seed), 'block': V.optimal_block(x),
            'ci90': V.block_ci(x, mean_block=None, reps=BOOT_REPS_T), 'hac_t': h['t'], 'hac_p': h['p_one'], 'win': float((x > 0).mean())}


def size_rank(sig, window=252, min_periods=126):
    """Causal size rank of |signal_t|: its percentile among the prior `window` values of |signal| (NaN until min_periods exist)."""
    a = sig.abs()
    return a.rolling(window + 1, min_periods=min_periods + 1).apply(lambda v: float((v[:-1] < v[-1]).mean()), raw=True)


def t_extra(T, D, sig, ZN):
    """Reported for TEST T: the paper's regression on our rows (next-day return on the RAW signal, with an intercept; index minus ZN,
    index, ZN), inside and after the paper's sample; the trade split by the centred signal's size (top third of its own trailing year vs
    the rest); long vs short days; flips."""
    es = D['ret'].astype(float); zn = ZN.reindex(D.index).astype(float)
    s = sig.reindex(D.index).shift(1); s.iloc[:BURN + 1] = np.nan                       # signal known at the previous row's mark
    reg = {}
    for name, y in (('index_minus_zn', es - zn.fillna(0.0)), ('index', es), ('zn', zn)):
        reg[name] = {'all': hc_reg(y, s), 'inside_paper_sample': hc_reg(y[D.index <= PAPER_END], s[D.index <= PAPER_END]),
                     'after_paper_sample': hc_reg(y[D.index > PAPER_END], s[D.index > PAPER_END])}
    rk = size_rank(t_center(sig)).reindex(T.index).shift(1)
    held = T.prev != 0
    out = {'paper_regression_next_day_return_on_signal': reg,
           'by_signal_size': {'top_third': F2.summ(T.x[held & (rk >= 2 / 3)]), 'rest': F2.summ(T.x[held & (rk < 2 / 3)])},
           'by_side': {'long_days': F2.summ(T.x[T.prev > 0]), 'short_days': F2.summ(T.x[T.prev < 0])},
           'share_days_short': float((T.prev < 0).sum() / max(1, int(held.sum()))),
           'position_flips': int((T.pos.diff().abs() == 2).sum()), 'usd_per_day_mean': float(T.net.mean()),
           'usd_per_year': float(T.net.sum() / (len(T) / 252.0)), 'usd_total': float(T.net.sum()), 'cost_total': float(T.cost.sum()),
           'by_year': {int(y): {'n': int(len(g)), 'mean_x': float(g.x.mean()), 'usd': float(g.net.sum())} for y, g in T.groupby(T.index.year)}}
    return out


# ---------------------------------------------------------------- TEST M: windows
def m_windows(D, S, a, b, days=M_DAYS, anchors=None):
    """Long windows: entry = the mark of the session `days` before the anchor, exit = the anchor's mark. Real anchors = the last NYSE
    session of each month; `anchors` = other sessions (placebo). The window keys match flow_calendar.score / x_placebo (`expiry` = anchor)."""
    out = []
    for T_ in (FC.month_ends(S) if anchors is None else anchors):
        i = S.get_loc(T_)
        if i < days:
            continue
        A = S[i - days]
        if A < a or T_ > b or A not in D.index or T_ not in D.index:
            continue
        out.append({'month': str(T_.to_period('M')), 'entry': A, 'exit': T_, 'expiry': T_, 'anchors': pd.DatetimeIndex([A]),
                    'signs': np.array([1.0]), 'n_sessions': days})
    return out


def m_placebo_anchors(S, days=M_DAYS):
    """Every session whose `days` held sessions touch no month's last `days` sessions."""
    pos = {d: i for i, d in enumerate(S)}
    hot = set()
    for T_ in FC.month_ends(S):
        hot.update(range(pos[T_] - days + 1, pos[T_] + 1))
    return [S[j] for j in range(days, len(S)) if not (set(range(j - days + 1, j + 1)) & hot)]


def m_era(d):
    d = pd.Timestamp(d)
    return 'inside paper sample (to 2018)' if d <= M_PAPER_END else ('2019 to 2021-01-13' if d < STRIKE_MOVE else 'from 2021-01-14 (16:00 strike)')


def m_profile(D, S, sig20):
    """Raw move map: mean of (ZN daily return / sigma20) by session offset from the month's last session (-5 .. +3), against the mean of
    every other session. Offset 0 = the last session; -2, -1, 0 are the traded days."""
    z = (D['ret'].astype(float) / sig20.reindex(D.index).astype(float)).dropna()
    pos = {d: i for i, d in enumerate(S)}; off = pd.Series(np.nan, index=z.index)
    for T_ in FC.month_ends(S):
        for k in range(-5, 4):
            j = pos[T_] + k
            if 0 <= j < len(S) and S[j] in off.index:
                off.loc[S[j]] = k
    out = {int(k): F2.summ(g.to_numpy()) for k, g in z.groupby(off.dropna())}
    out['all_other_sessions'] = {'n': int(off.isna().sum()), 'mean': float(z[off.isna()].mean())}
    return out


def m_describe(TM):
    TM = TM.dropna(subset=['x'])
    return {'x': F2.summ(TM.x), 'usd_per_window_mean': float(TM.usd.mean()), 'usd_total': float(TM.usd.sum()), 'windows': int(len(TM)),
            'unpriced_rows': int(TM.unpriced.sum()), 'by_era': {k: F2.summ(g.x) for k, g in TM.groupby(TM.exit.map(m_era))},
            'by_year': {int(y): {'n': int(len(g)), 'mean_x': float(g.x.mean()), 'usd': float(g.usd.sum())} for y, g in TM.groupby(TM.exit.dt.year)}}


# ---------------------------------------------------------------- stages
def t_tables(root, stage):
    DES = FC.stage_rows('ES', stage); ZN = FC.stage_rows('ZN', stage)['ret']
    sig = t_signal(DES, ZN)
    D = DES if root == 'ES' else FC.stage_rows(root, stage)
    s20 = F2.sigma20(root, stage)
    T = t_score(D, t_positions(sig, D.index), root, s20)
    RAW = t_score(D, t_positions(sig, D.index, centered=False), root, s20)
    return T, D, sig, ZN, RAW


def m_tables(stage, days=M_DAYS, with_placebo=True):
    a, b = (pd.Timestamp(x) for x in STAGES[stage]); S = FC.nyse(a, b)
    D = FC.stage_rows('ZN', stage); sig20 = F2.sigma20('ZN', stage)
    TM = FC.score(D, m_windows(D, S, a, b, days), 'ZN', sig20).dropna(subset=['x'])
    TP = FC.score(D, m_windows(D, S, a, b, days, anchors=m_placebo_anchors(S, days)), 'ZN', sig20).dropna(subset=['x']) if with_placebo else None
    return S, TM, TP, D, sig20


def stage_result(stage, tests):
    res = {}
    if 'T' in tests:
        res['T'] = {}
        for root in ('ES', 'NQ'):
            T, D, sig, ZN, RAW = t_tables(root, stage)
            real, dr = t_placebo(T); rreal, rdr = t_placebo(RAW)
            res['T'][root] = {'x': t_summ(T.x), 'days': int(len(T)), 'first_trade_day': str(T.index[0].date()), 'last_day': str(T.index[-1].date()),
                              'unpriced_rows': int(T.unpriced.sum()), **t_extra(T, D, sig, ZN),
                              'raw_sign_rule_reported': {'x': t_summ(RAW.x), 'share_days_short': float((RAW.prev < 0).sum() / max(1, int((RAW.prev != 0).sum()))),
                                                         'usd_total': float(RAW.net.sum()), 'placebo_p': float((1 + np.sum(rdr >= rreal)) / (len(rdr) + 1))},
                              'placebo_p': float((1 + np.sum(dr >= real)) / (len(dr) + 1)), 'placebo_mean_x': float(dr.mean() / len(T))}
            if root == 'ES':
                np.save(os.path.join(OUTD, f'{stage}_placebo_T.npy'), np.r_[real, dr])
                T.to_parquet(os.path.join(OUTD, f'{stage}_days_T.parquet'))
    if 'M' in tests:
        S, TM, TP, D, sig20 = m_tables(stage)
        real, dm = FC.x_placebo(TM, TP, S, N_PLACEBO, SEED)
        alt = {f'last_{k}_sessions': F2.summ(m_tables(stage, k, with_placebo=False)[1].x) for k in (2, 5)}
        res['M'] = {'ZN': {**m_describe(TM), 'placebo_p': float((1 + np.sum(dm >= real)) / (len(dm) + 1)), 'placebo_mean_x': float(dm.mean() / len(TM)),
                           'placebo_pool': int(len(TP)), 'placebo_pool_mean_x': float(TP.x.mean()), **alt, 'day_profile_ret_over_sigma20': m_profile(D, S, sig20)}}
        np.save(os.path.join(OUTD, f'{stage}_placebo_M.npy'), np.r_[real, dm])
        TM.drop(columns=['g', 'kk', 'signs']).to_parquet(os.path.join(OUTD, f'{stage}_windows_M.parquet'))
    return res


def log_look(stage, label, notes, tests):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ daily (T, ZN in the signal) and ZN month-end windows (M) ({stage})', kind='EXPLORE',
              tests=len(tests), label=label, script='scripts/quant/flow_threshold.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def floor_x(res, t):
    return res['T']['ES']['x'] if t == 'T' else res['M']['ZN']['x']


def verdict(passed_floor):
    out, ps = {}, []
    for t in TESTS:
        if t not in passed_floor:
            ps.append(1.0); out[t] = {'stopped_at_floor': True}; continue
        name = 'days_T' if t == 'T' else 'windows_M'
        W = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_{name}.parquet')) for s in STAGES])
        pl = [np.load(os.path.join(OUTD, f'{s}_placebo_{t}.npy')) for s in STAGES]
        real = sum(a[0] for a in pl); draws = sum(a[1:] for a in pl)
        x = t_summ(W.x) if t == 'T' else F2.summ(W.x); ps.append(x.get('p_boot', 1.0))
        usd = W.net if t == 'T' else W.usd
        out[t] = {'pooled_x': x, 'placebo_p': float((1 + np.sum(draws >= real)) / (len(draws) + 1)), 'usd_mean': float(usd.mean()),
                  'deflated_sharpe_reported': {'n1': V.deflated_sharpe(W.x.dropna().to_numpy(float), 1),
                                               'domain_looks': V.deflated_sharpe(W.x.dropna().to_numpy(float), V.trial_count('nq_es_10y_2016_2025'))}}
    adj = V.holm(ps)
    for t, a in zip(TESTS, adj):
        out[t]['holm_p'] = float(a)
        out[t]['PASS'] = bool(t in passed_floor and a <= 0.05 and out[t]['placebo_p'] <= 0.05)
    return out


def run(stage, user_go):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    tests = list(TESTS)
    if stage == 'vault':
        mp = os.path.join(OUTD, 'modern.json')
        if not os.path.exists(mp):
            sys.exit('vault refused: modern not opened')
        tests = [t for t in TESTS if not json.load(open(mp))['floor'][t]['STOP']]
        if not tests:
            sys.exit('vault refused: no test passed its modern floor (prereg)')
    code = {p: F2.sha(p) for p in ('scripts/quant/flow_threshold.py', 'scripts/quant/flow_calendar.py', 'scripts/quant/f2_pre_fomc.py', PREREG)}
    look = log_look(stage, f'Published flows {stage.upper()}: tests {"+".join(tests)} (T threshold rebalancing signal on ES 1 MES, M month-end ZN long)',
                    {'code_sha256_16': code, 'user_go': user_go, 'tests': tests}, tests)
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'tests': tests, 'code_sha256_16': code, **stage_result(stage, tests)}
    if stage == 'modern':
        res['floor'] = {}
        for t in TESTS:
            x = floor_x(res, t); m, p = x.get('mean', np.nan), x.get('p_boot', np.nan)
            res['floor'][t] = {'mean_x': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['VERDICT'] = verdict(tests)
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    """Outcome-blind. Modern: rows, trade days, M windows and placebo pool, and the signal's own spread / persistence / short share /
    flips (the signal is built from returns up to each day; no next-day return is paired with it). Vault: session and window counts
    from the calendar only (no vault price or return is read)."""
    a, b = (pd.Timestamp(x) for x in STAGES['modern']); S = FC.nyse(a, b)
    DES = FC.stage_rows('ES', 'modern'); DZN = FC.stage_rows('ZN', 'modern')
    sig = t_signal(DES, DZN['ret']); s = sig.iloc[BURN:]; pos = t_positions(sig, DES.index); raw = t_positions(sig, DES.index, centered=False)
    _, B = threshold_signal(DES['ret'], DZN['ret'].reindex(DES.index))
    yrs = len(s) / 252.0
    reb = {f'{DELTAS[j] * 100:.1f}%': round(float((np.abs(B[BURN:-1, j]) >= DELTAS[j] - 1e-12).sum() / yrs), 1) for j in (0, 11, 25)}
    WM = m_windows(DZN, S, a, b); WP = m_windows(DZN, S, a, b, anchors=m_placebo_anchors(S))
    va, vb = (pd.Timestamp(x) for x in STAGES['vault']); SV = FC.nyse(va, vb); SVin = SV[(SV >= va) & (SV <= vb)]
    out = {'modern': {'es_rows': int(len(DES)), 'T_trade_days': int(len(DES) - BURN), 'T_first_trade_day': str(DES.index[BURN].date()),
                      'T_last_day': str(DES.index[-1].date()), 'zn_dates_missing_on_es_rows': int(DZN['ret'].reindex(DES.index).isna().sum()),
                      'signal_daily_sd_pct': float(s.std() * 100), 'signal_mean_pct': float(s.mean() * 100), 'signal_ar1': float(s.autocorr(1)),
                      'signal_sd_annualized_as_paper_table_c1': float(s.std() * np.sqrt(252)), 'share_days_short': float((pos.iloc[BURN:-1] < 0).mean()),
                      'position_flips': int((pos.iloc[BURN:-1].diff().abs() == 2).sum()), 'flat_days_after_warmup': int((pos.iloc[BURN:-1] == 0).sum()),
                      'raw_sign_rule_share_days_short': float((raw.iloc[BURN:-1] < 0).mean()),
                      'raw_sign_rule_flips': int((raw.iloc[BURN:-1].diff().abs() == 2).sum()), 'rebalances_per_year_by_band': reb,
                      'M_windows': len(WM), 'M_first_entry': str(WM[0]['entry'].date()), 'M_last_exit': str(WM[-1]['exit'].date()), 'M_placebo_pool': len(WP)},
           'vault': {'nyse_sessions': int(len(SVin)), 'T_trade_days_approx': int(len(SVin) - BURN), 'M_windows_approx': int(len(FC.month_ends(SVin)) - 1)}}
    print(json.dumps(out, indent=1, default=str))
    return out


# ---------------------------------------------------------------- selftest
def _syn_t(n, eff, rng, flip=0.08, p_short=0.65):
    """Synthetic TEST T days: a persistent +-1 position (Markov, short more often), unit t(5) daily noise u, planted edge eff per day in
    the position's direction. Returns (x = position x u, position, u)."""
    p = np.empty(n); p[0] = -1.0
    for t in range(1, n):
        p[t] = (-1.0 if rng.random() < p_short else 1.0) if rng.random() < flip * 2 else p[t - 1]
    u = rng.standard_t(5, n) / np.sqrt(5 / 3) + eff * p
    return p * u, p, u


def selftest(reps=200, n_mod=(2100, 103), n_vau=(1570, 77)):
    res = []; rng = np.random.default_rng(492)
    one = threshold_signal([0.10], [0.0], deltas=[0.0])[0]
    res.append(("band 0%: stocks +10% vs bonds 0 in one day from 60/40 -> +2.26% (the paper's own example)", abs(one[0] - 0.022642) < 1e-5, float(one[0])))
    r = rng.normal(0, 0.01, 80); z = rng.normal(0, 0.003, 80); r[0] = z[0] = 0.0
    never = threshold_signal(r, z, deltas=[10.0])[0]; rs = np.zeros(80, bool); rs[0] = True
    res.append(('a band that never rebalances = the frozen row-274 drift (flow_calendar.calendar_signal, one reset at row 0)',
                np.allclose(never[1:], FC.calendar_signal(r, z, rs)[1:]), float(np.abs(never[1:] - FC.calendar_signal(r, z, rs)[1:]).max())))
    lit = threshold_signal([0.05, 0.0, 0.0, 0.0], [0.0] * 4, deltas=[0.01])[0]; d1 = 0.63 / 1.03 - 0.6
    res.append(('eq. B.1 literal, 1% band: +5% day breaches -> signal stays at +1.165% on the rebalancing day, 0 after',
                np.allclose(lit, [d1, d1, 0.0, 0.0]), [round(float(v), 6) for v in lit]))
    daily = threshold_signal(r, z, deltas=[0.0])[0]; a = 0.6 * (1 + r); manual = a / (a + 0.4 * (1 + z)) - 0.6
    res.append(('band 0% rebalances every day: signal = that one day\'s drift from 60/40', np.allclose(daily, manual), None))
    res.append(('26 bands, 0% .. 2.5% in 0.1% steps; signal = their simple mean', len(DELTAS) == 26 and DELTAS[0] == 0 and abs(DELTAS[-1] - 0.025) < 1e-12
                and np.allclose(threshold_signal(r, z)[0], threshold_signal(r, z)[1].mean(axis=1)), [float(DELTAS[0]), float(DELTAS[1]), float(DELTAS[-1])]))
    r2 = r.copy(); r2[41:] = rng.normal(0, 0.05, 39)
    res.append(('causal: signal through row 40 unchanged when returns after row 40 change', np.allclose(threshold_signal(r, z)[0][:41], threshold_signal(r2, z)[0][:41]), None))
    S = FC.nyse('2019-01-01', '2024-06-30'); n = len(S)
    D = pd.DataFrame({'ret': rng.normal(0.0003, 0.01, n), 'mark': 3000.0, 'roll': False}, index=S); D['pts'] = D.ret * 3000.0
    D.loc[D.index[::63], 'roll'] = True
    sig = t_signal(D, pd.Series(rng.normal(0, 0.003, n), index=S)); pos = t_positions(sig, D.index)
    c = t_center(sig); k = 400
    res.append(('centring: signal minus the mean of its own prior 252 rows (prior rows only); NaN for the first 60',
                abs(c.iloc[k] - (sig.iloc[k] - sig.iloc[k - 252:k].mean())) < 1e-12 and c.iloc[:60].isna().all() and not np.isnan(c.iloc[60]), float(c.iloc[k])))
    res.append(('positions: flat in the 63-session warm-up and on the last row, sign(-centred signal) between; raw rule = sign(-signal)',
                (pos.iloc[:BURN] == 0).all() and pos.iloc[-1] == 0 and (pos.iloc[BURN:-1] == np.sign(-c.iloc[BURN:-1])).all()
                and (t_positions(sig, D.index, centered=False).iloc[BURN:-1] == np.sign(-sig.iloc[BURN:-1])).all(), int((pos != 0).sum())))
    T = t_score(D, pos, 'ES', pd.Series(0.01, index=S))
    res.append(('score: evaluator net = signed gross - cost (asserted), costs > 0, one x per row after the warm-up',
                len(T) == n - BURN and T.cost.sum() > 0 and abs(T.x.sum() - ((T.prev * T.u).sum() - (T.cost / T.norm).sum())) < 1e-9, {'days': int(len(T)), 'cost': float(T.cost.sum())}))
    Dz = pd.DataFrame({'ret': 0.0, 'pts': 0.1, 'mark': 110.0, 'roll': False}, index=S)
    W = {w['month']: w for w in m_windows(Dz, S, S[0], S[-1])}
    ok = (W['2019-11']['entry'] == pd.Timestamp('2019-11-25') and W['2019-11']['exit'] == pd.Timestamp('2019-11-29')
          and W['2024-03']['entry'] == pd.Timestamp('2024-03-25') and W['2024-03']['exit'] == pd.Timestamp('2024-03-28'))
    res.append(('M window Nov 2019: 11-25 -> 11-29 (Thanksgiving skipped); Mar 2024: 03-25 -> 03-28 (Good Friday closed)', ok,
                [str(W['2019-11']['entry'].date()), str(W['2024-03']['exit'].date())]))
    PA = m_placebo_anchors(S); posn = {d: i for i, d in enumerate(S)}; hot = set()
    for T_ in FC.month_ends(S):
        hot.update(range(posn[T_] - M_DAYS + 1, posn[T_] + 1))
    res.append(('M placebo anchors: no held session inside any month\'s last 3; pool is large',
                all(not (set(range(posn[d] - M_DAYS + 1, posn[d] + 1)) & hot) for d in PA) and len(PA) > 800, len(PA)))
    TM = FC.score(Dz, list(W.values()), 'ZN', pd.Series(0.004, index=S))
    usd, tick, fee = E.instrument('ZN', 'PERSONAL')
    res.append(('M score: 3 rows of +0.1 pt long = 0.3 pt x $ per point - (fee + 2 ticks)', abs(TM.usd.iloc[5] - (0.3 * usd - fee - 2 * tick * usd)) < 1e-9, float(TM.usd.iloc[5])))
    pn = []
    for k in range(100):
        x, p, u = _syn_t(1200, 0.0, rng); P = V.circular_shift_placebo(p, 500, k); pn.append((1 + np.sum(P @ u >= (p * u).sum())) / 501)
    res.append(('T placebo calibrated on null: p <= 0.05 in <= 9 of 100 (cv-120)', int((np.array(pn) <= 0.05).sum()) <= 9, int((np.array(pn) <= 0.05).sum())))
    power = {}
    for test, effs in (('T', (0.046, 0.03, 0.015, 0.0)), ('M', (0.30, 0.20, 0.10, 0.0))):
        for eff in effs:
            ok = 0
            for k in range(reps):
                if test == 'T':
                    (xm, pm, um), (xv, pv, uv) = _syn_t(n_mod[0], eff, rng), _syn_t(n_vau[0], eff, rng)
                    dr = V.circular_shift_placebo(pm, 300, k) @ um + V.circular_shift_placebo(pv, 300, k + 1) @ uv
                    pp = (1 + np.sum(dr >= (pm * um).sum() + (pv * uv).sum())) / 301
                else:
                    (xm, pm_), (xv, pv_) = FC._syn_x(n_mod[1], eff, rng), FC._syn_x(n_vau[1], eff, rng)
                    dr = rng.choice(pm_, (300, n_mod[1])).sum(axis=1) + rng.choice(pv_, (300, n_vau[1])).sum(axis=1)
                    pp = (1 + np.sum(dr >= xm.sum() + xv.sum())) / 301
                ok += FC._rule([(xm, xv), (np.zeros(3) - 1, np.zeros(3) - 1)], [pp, 1.0])[0]
            power[f'{test}_{eff}'] = ok / reps
    res.append(('false pass at zero <= 0.08 for each test (Holm m = 2, the other test stopped; cv-120 bound for 200 runs at alpha 0.025)',
                power['T_0.0'] <= 0.08 and power['M_0.0'] <= 0.08, {'T': power['T_0.0'], 'M': power['M_0.0']}))
    res.append(('power reported: T per-day x 0.046 (the paper\'s t of ~4 over 25 years) / 0.03 / 0.015; M window x 0.30 / 0.20 / 0.10', True,
                {k: v for k, v in power.items() if not k.endswith('_0.0')}))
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
