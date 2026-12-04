"""Flow-calendar batch: two pre-registered tests of FORCED flows (prereg docs/FLOW_CALENDAR_PREREG_20261203.md; family flow_calendar_20261203;
register row 274). User 2026-12-03: "Yea lets try them" (Claude's ideas 1 + 2 after row 273). PERSONAL bucket (held overnight), 1 MES; NQ reported.

TEST R, month-end rebalancing (Harvey, Mazzoleni & Melone 2025, NBER w33554, Appendix B eq. B.2 + Section 4):
  a 60/40 S&P / 10-year-note portfolio drifts with daily ES and ZN futures returns and resets to 60% at the close of the last NYSE session
  of each month: w <- w(1+R_ES) / (w(1+R_ES) + (1-w)(1+R_ZN)); Calendar signal_t = w_t - 60% (after day t's returns, before a reset).
  On each of the month's last 5 NYSE sessions t, hold sign(-signal_t) x 1 MES from t's close to the next session's close; on the first
  session of the new month, hold sign(signal at the 4th-to-last session) (the paper's reversal day). Flat otherwise. One window per month.
TEST X, option-expiration week (Stivers & Sun 2010 / 2013): long 1 MES from the close of the last NYSE session before the monthly expiration
  week's Monday to the close of expiration day (the third Friday; the session before it when that Friday is an NYSE holiday), then short 1
  MES to the close of the last NYSE session of the following week. One window per month; drift cancels (long one week, short the next).
Window x = net $ of the window (evaluate.pnl_from_positions, PERSONAL MES, 1 tick per side) / (1 MES notional at entry x sigma20 x sqrt(NYSE
  sessions held)); sigma20 = f2_pre_fomc.sigma20 at the entry session (known at entry).
Stages per test, as F2 / F2b (look logged before any return is read, hr-023):
  --stage modern : 2016-09-09..2025-05-16; FLOOR per test: STOP unless mean x > 0 AND bootstrap p <= 0.20.
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go; only tests that passed their floor are scored.
  POOLED per test: bootstrap p(mean x > 0), Holm over the 2 tests (a stopped test counts p = 1) <= 0.05 AND its placebo p <= 0.05.
  Placebos: R = each month's sign pattern replaced by another month's (keeps the long / short mix, breaks the link to the signal);
  X = the same two-week trade anchored on a random NON-expiration Friday within +-63 sessions (10,000 draws, pooled sums).
  --counts (outcome-blind: windows and sign mix only) / --selftest (synthetic)."""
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
import f2b_calendar as F2B  # noqa: E402  (xnys calendar)
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'flow_calendar_20261203'
PREREG = 'docs/FLOW_CALENDAR_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'flowcal')
STAGES = F2.STAGES
SLIP_TICKS = F2.SLIP_TICKS
FLOOR_P = F2.FLOOR_P
TARGET = 0.60
N_PLACEBO, SEED, NEIGHBOR = 10000, 274_001, 63
TESTS = ('R', 'X')
ERAS = [('2010', '2011'), ('2012', '2015'), ('2016', '2019'), ('2020', '2025')]


# ---------------------------------------------------------------- calendar
def nyse(a, b):
    cal = F2B.xnys()
    S = cal.sessions_in_range(pd.Timestamp(a) - pd.Timedelta(days=45), pd.Timestamp(b) + pd.Timedelta(days=45))
    return pd.DatetimeIndex(S).tz_localize(None) if S.tz is not None else pd.DatetimeIndex(S)


def month_ends(S):
    return pd.DatetimeIndex(pd.Series(S, index=S).groupby(S.to_period('M')).max().to_numpy())


def expiry_days(S):
    """Monthly expiration: the third Friday; the NYSE session before it when that Friday is not a session."""
    out = []
    for per in pd.period_range(S[0], S[-1], freq='M'):
        fr = pd.date_range(per.start_time, per.end_time.normalize(), freq='W-FRI')
        if len(fr) < 3:
            continue
        f = fr[2]; prior = S[S <= f]
        if len(prior):
            out.append((f, prior[-1]))
    return out


# ---------------------------------------------------------------- data
def stage_rows(root, stage):
    D = P.load(root, allow=('vault',) if stage == 'vault' else ())
    D = (D.set_index('trade_date') if 'trade_date' in D.columns else D).sort_index()
    a, b = (pd.Timestamp(x) for x in STAGES[stage])
    return D[(D.index >= a) & (D.index <= b)]


def calendar_signal(es_ret, zn_ret, resets):
    """Drift a 60/40 portfolio row by row; record w - 60% after each row's returns; reset to 60% after a month-end row. NaN until the first
    reset. es_ret / zn_ret: per-row returns (NaN = 0); resets: boolean per row (last NYSE session of a month)."""
    r1 = np.nan_to_num(np.asarray(es_ret, float)); r2 = np.nan_to_num(np.asarray(zn_ret, float)); rs = np.asarray(resets, bool)
    sig = np.full(len(r1), np.nan); w = None
    for t in range(len(r1)):
        if w is not None:
            a = w * (1 + r1[t]); w = a / (a + (1 - w) * (1 + r2[t])); sig[t] = w - TARGET
        if rs[t]:
            w = TARGET
    return sig


# ---------------------------------------------------------------- windows
def r_windows(D, zn_ret, S, a, b):
    """TEST R windows from ES rows D and ZN returns. Returns dicts: entry, exit, the 6 decision dates (`anchors`: last 5 sessions + the
    first of the new month) and their 6 signs. Rows held between anchors (CME-only sessions) keep the last decision."""
    me = month_ends(S); isme = D.index.isin(me)
    sig = pd.Series(calendar_signal(D['ret'], zn_ret.reindex(D.index), isme), index=D.index)
    out = []
    for T in me:
        i = S.get_loc(T)
        if i < 4 or i + 2 >= len(S):
            continue
        last5 = S[i - 4:i + 1]; T1, T2 = S[i + 1], S[i + 2]
        if last5[0] < a or T2 > b or not all(d in D.index for d in list(last5) + [T1, T2]):
            continue
        s5 = np.sign(-sig.loc[last5].to_numpy()); srev = np.sign(sig.loc[S[i - 3]])
        if np.isnan(s5).any() or np.isnan(srev):
            continue
        out.append({'month': str(T.to_period('M')), 'entry': last5[0], 'exit': T2, 'anchors': pd.DatetimeIndex(list(last5) + [T1]),
                    'signs': np.r_[s5, srev], 'sig_T': float(sig.loc[T]), 'n_sessions': 6})
    return out


def x_windows(D, S, a, b, anchors=None):
    """TEST X windows (or placebo windows when `anchors` = other Fridays): +1 from the close before the expiry week to the expiry close,
    -1 to the close of the last session of the next week."""
    out = []
    for f, e in (anchors if anchors is not None else expiry_days(S)):
        mon = f - pd.Timedelta(days=4)
        pre = S[S < mon]; end = S[(S > e) & (S <= f + pd.Timedelta(days=7))]
        if not len(pre) or not len(end):
            continue
        A, B = pre[-1], end[-1]
        if A < a or B > b or not all(d in D.index for d in (A, e, B)):
            continue
        out.append({'month': str(e.to_period('M')), 'entry': A, 'exit': B, 'expiry': e, 'anchors': pd.DatetimeIndex([A, e]),
                    'signs': np.array([1.0, -1.0]),
                    'n_sessions': int(((S > A) & (S <= B)).sum())})
    return out


def held_rows(D, w):
    """Rows of D held in window w (entry <= row < exit) and the decision index in force on each (latest anchor <= row)."""
    rows = D.index[(D.index >= w['entry']) & (D.index < w['exit'])]
    return rows, np.searchsorted(w['anchors'].to_numpy(), rows.to_numpy(), side='right') - 1


def score(D, W, root, sig20):
    """Per window: positions from its signs on D's rows, evaluate.pnl_from_positions over entry..exit, x = net / (notional x sigma20 x
    sqrt(NYSE sessions held)). Keeps the per-row unsigned gross ($ per 1 MES) and the cost so a placebo can re-sign the same rows:
    net = sum(signs[kk] x g) - cost (asserted)."""
    usd = E.instrument(root, 'PERSONAL')[0]
    pts = D['pts'].astype(float); out = []
    for w in W:
        if not (w['entry'] in D.index and w['exit'] in D.index):
            continue
        rows, k = held_rows(D, w)
        seg = D.index[(D.index >= w['entry']) & (D.index <= w['exit'])]
        pos = pd.Series(0.0, index=seg); pos.loc[rows] = w['signs'][k]
        pn = E.pnl_from_positions(D.loc[seg], pos, root, 'PERSONAL', SLIP_TICKS)
        g = (pts.loc[seg].iloc[1:] * usd).fillna(0.0).to_numpy()            # gross of rows entry+1..exit per 1 MES, unsigned
        net = float(pn.net.sum()); cost = float(pn.cost.sum())
        assert abs(float((w['signs'][k] * g).sum()) - cost - net) < 1e-6
        s20 = sig20.get(w['entry'], np.nan)
        norm = float(D['mark'].loc[w['entry']] * usd * s20 * np.sqrt(w['n_sessions']))
        out.append({**{c: w[c] for c in ('month', 'entry', 'exit', 'n_sessions')}, 'expiry': w.get('expiry'), 'usd': net, 'cost': cost, 'norm': norm,
                    'x': net / norm if norm > 0 else np.nan, 'g': g, 'kk': k, 'signs': w['signs'],
                    'unpriced': int(pn.unpriced.sum()), 'n_short_rows': int((w['signs'][k] < 0).sum())})
    return pd.DataFrame(out)


# ---------------------------------------------------------------- placebos
def r_placebo(T, n=N_PLACEBO, seed=SEED):
    """Real sum of x and n placebo sums: each window's signs replaced by another window's (a random permutation of the months)."""
    M = len(T); K = max(len(v) for v in T.signs)
    H = np.stack([np.bincount(r.kk, weights=r.g, minlength=K) for r in T.itertuples()])       # gross per decision, per window
    Sg = np.stack([np.r_[v, np.zeros(K - len(v))] for v in T.signs])
    G = H @ Sg.T                                                                               # G[m, j] = window m re-signed with j's signs
    cost, norm = T.cost.to_numpy(), T.norm.to_numpy()
    rng = np.random.default_rng(seed); perms = np.argsort(rng.random((n, M)), axis=1)
    draws = ((G[np.arange(M)[None, :], perms] - cost[None, :]) / norm[None, :]).sum(axis=1)
    real = float(((np.diag(G) - cost) / norm).sum())
    return real, draws


def x_placebo(T, C, S, n=N_PLACEBO, seed=SEED):
    """Real sum of x and n placebo sums: each real window replaced by a random non-expiration-Friday window whose anchor is within +-63
    NYSE sessions (C = scored placebo windows)."""
    pos = {d: i for i, d in enumerate(S)}
    ce = np.array([pos[e] for e in C.expiry]); cx = C.x.to_numpy(); rng = np.random.default_rng(seed); picks = []
    for e in T.expiry:
        cand = np.where(np.abs(ce - pos[e]) <= NEIGHBOR)[0]
        picks.append(cx[cand[rng.integers(0, len(cand), n)]])
    return float(T.x.sum()), np.sum(picks, axis=0)


def placebo_anchors(S, a, b):
    real = {f for f, _ in expiry_days(S)}
    out = []
    for f in pd.date_range(a, b, freq='W-FRI'):
        prior = S[S <= f]
        if f not in real and len(prior):
            out.append((f, prior[-1]))
    real_e = {e for _, e in expiry_days(S)}
    return [(f, e) for f, e in out if e not in real_e]


# ---------------------------------------------------------------- stages
def stage_tables(root, stage, counts_only=False):
    a, b = (pd.Timestamp(x) for x in STAGES[stage]); S = nyse(a, b)
    DES = stage_rows('ES', stage); ZN = stage_rows('ZN', stage)['ret']
    WR = r_windows(DES, ZN, S, a, b); WX = x_windows(DES, S, a, b); WP = x_windows(DES, S, a, b, anchors=placebo_anchors(S, a, b))
    if counts_only:
        return S, WR, WX, WP
    D = DES if root == 'ES' else stage_rows(root, stage)
    sig20 = F2.sigma20(root, stage)
    return S, score(D, WR, root, sig20), score(D, WX, root, sig20), score(D, WP, root, sig20), D, ZN


def era(d):
    y = pd.Timestamp(d).year
    return next(f'{a}-{b}' for a, b in ERAS if int(a) <= y <= int(b))


def describe(T):
    x = F2.summ(T.x)
    return {'x': x, 'usd_per_window_mean': float(T.usd.mean()), 'usd_total': float(T.usd.sum()), 'windows': int(len(T)),
            'unpriced_rows': int(T.unpriced.sum()), 'by_era': {k: F2.summ(g.x) for k, g in T.groupby(T.entry.map(era))}}


def r_extra(T, D, ZN):
    """Reported for TEST R: gross of the last-week part vs the reversal day (x units), the share of short months, and the paper's own
    cross-asset form: sign x (ES return - ZN return) summed over the held rows, raw (no costs)."""
    lw = np.array([(r.signs[r.kk] * r.g * (r.kk < 5)).sum() / r.norm for r in T.itertuples()])
    rv = np.array([(r.signs[r.kk] * r.g * (r.kk == 5)).sum() / r.norm for r in T.itertuples()])
    es, zn = D['ret'].astype(float), ZN.reindex(D.index).astype(float).fillna(0.0)
    xa = []
    for r in T.itertuples():
        seg = D.index[(D.index > r.entry) & (D.index <= r.exit)]
        xa.append(float((r.signs[r.kk] * (es.loc[seg].fillna(0.0) - zn.loc[seg]).to_numpy()).sum()))
    return {'last_week_part_x': F2.summ(lw), 'reversal_day_part_x': F2.summ(rv),
            'share_windows_short_last_week': float(np.mean([r.signs[0] < 0 for r in T.itertuples()])),
            'paper_form_es_minus_zn_raw_pct': F2.summ(np.array(xa) * 100)}


def x_extra(T):
    lw = np.array([(r.signs[r.kk] * r.g * (r.kk == 0)).sum() / r.norm for r in T.itertuples()])
    nw = np.array([(r.signs[r.kk] * r.g * (r.kk == 1)).sum() / r.norm for r in T.itertuples()])
    return {'long_expiry_week_part_x': F2.summ(lw), 'short_next_week_part_x': F2.summ(nw)}


def stage_result(stage, tests):
    res = {}
    for root in ('ES', 'NQ'):
        S, TR, TX, TP, D, ZN = stage_tables(root, stage)
        R = {}
        if 'R' in tests:
            real, dr = r_placebo(TR); R['R'] = {**describe(TR), **r_extra(TR, D, ZN), 'placebo_p': float((1 + np.sum(dr >= real)) / (len(dr) + 1)),
                                                'placebo_mean_x': float(dr.mean() / len(TR))}
            if root == 'ES':
                np.save(os.path.join(OUTD, f'{stage}_placebo_R.npy'), np.r_[real, dr])
                TR.drop(columns=['g', 'kk', 'signs']).to_parquet(os.path.join(OUTD, f'{stage}_windows_R.parquet'))
        if 'X' in tests:
            real, dx = x_placebo(TX, TP, S); R['X'] = {**describe(TX), **x_extra(TX), 'placebo_p': float((1 + np.sum(dx >= real)) / (len(dx) + 1)),
                                                      'placebo_mean_x': float(dx.mean() / len(TX)), 'placebo_pool': int(len(TP))}
            if root == 'ES':
                np.save(os.path.join(OUTD, f'{stage}_placebo_X.npy'), np.r_[real, dx])
                TX.drop(columns=['g', 'kk', 'signs']).to_parquet(os.path.join(OUTD, f'{stage}_windows_X.parquet'))
        res[root] = R
    return res


def log_look(stage, label, notes, tests):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ (+ZN signal) month-end / expiry windows ({stage})', kind='EXPLORE', tests=len(tests),
              label=label, script='scripts/quant/flow_calendar.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def verdict(passed_floor):
    out, ps = {}, []
    for t in TESTS:
        if t not in passed_floor:
            ps.append(1.0); out[t] = {'stopped_at_floor': True}; continue
        W = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_windows_{t}.parquet')) for s in STAGES])
        pl = [np.load(os.path.join(OUTD, f'{s}_placebo_{t}.npy')) for s in STAGES]
        real = sum(a[0] for a in pl); draws = sum(a[1:] for a in pl)
        x = F2.summ(W.x); ps.append(x.get('p_boot', 1.0))
        out[t] = {'pooled_x': x, 'placebo_p': float((1 + np.sum(draws >= real)) / (len(draws) + 1)), 'usd_per_window': float(W.usd.mean()),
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
    code = {p: F2.sha(p) for p in ('scripts/quant/flow_calendar.py', 'scripts/quant/f2_pre_fomc.py', 'scripts/quant/f2b_calendar.py', PREREG)}
    look = log_look(stage, f'Flow calendar {stage.upper()}: tests {"+".join(tests)} (R month-end rebalancing, X expiry week), ES 1 MES',
                    {'code_sha256_16': code, 'user_go': user_go, 'tests': tests}, tests)
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'tests': tests, 'code_sha256_16': code, **stage_result(stage, tests)}
    if stage == 'modern':
        res['floor'] = {}
        for t in TESTS:
            x = res['ES'][t]['x']; m, p = x.get('mean', np.nan), x.get('p_boot', np.nan)
            res['floor'][t] = {'mean_x': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['VERDICT'] = verdict(tests)
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    """Outcome-blind: windows per test and stage, sessions held, placebo pool size. No return, sign or x is read."""
    out = {}
    for s in STAGES:
        S, WR, WX, WP = stage_tables('ES', s, counts_only=True)
        out[s] = {'R_windows': len(WR), 'R_first': str(WR[0]['entry'].date()) if WR else None, 'R_last_exit': str(WR[-1]['exit'].date()) if WR else None,
                  'X_windows': len(WX), 'X_sessions_held': {int(k): int(v) for k, v in pd.Series([w['n_sessions'] for w in WX]).value_counts().items()},
                  'X_placebo_pool': len(WP)}
    print(json.dumps(out, indent=1, default=str))
    return out


# ---------------------------------------------------------------- selftest
def _syn_r(M, eff, rng):
    """Synthetic TEST R windows: 6 held days, signs = 5 x s + reversal -s (P(short) 0.6), unit t(5) daily noise; the planted edge adds
    eff per day in the direction of the sign. x = (sum signs x g) / sqrt(6), no cost."""
    s = np.where(rng.random(M) < 0.6, -1.0, 1.0); rows = []
    for m in range(M):
        sg = np.r_[np.full(5, s[m]), -s[m]]; g = rng.standard_t(5, 6) / np.sqrt(5 / 3) + eff * sg
        rows.append({'signs': sg, 'kk': np.arange(6), 'g': g, 'cost': 0.0, 'norm': np.sqrt(6.0)})
    T = pd.DataFrame(rows); T['x'] = [(r.signs[r.kk] * r.g).sum() / r.norm for r in T.itertuples()]
    return T


def _syn_x(M, eff, rng):
    t = lambda n: rng.standard_t(5, n) / np.sqrt(5 / 3)
    return t(M) + eff, t(4 * M)


def _rule(stats, pls):
    """stats: per test (modern x, vault x); pls: per test placebo p pooled. Floor, then Holm m = 2 on pooled boot p, then placebo."""
    ps = []
    for (xm, xv) in stats:
        pm = V.stationary_boot_p(xm, mean_block=1, reps=1000, seed=1)
        ps.append(V.stationary_boot_p(np.r_[xm, xv], mean_block=1, reps=1000, seed=2) if (xm.mean() > 0 and pm <= FLOOR_P) else 1.0)
    adj = V.holm(ps)
    return [bool(a <= 0.05 and p <= 0.05) for a, p in zip(adj, pls)]


def selftest(reps=400):
    res = []; rng = np.random.default_rng(274)
    sig = calendar_signal([0.0, 0.10], [0.0, 0.0], [True, False])
    res.append(('signal: stocks +10% vs bonds 0 in one day from 60/40 -> +2.26% (the paper\'s own example)', abs(sig[1] - 0.022642) < 1e-5, float(sig[1])))
    sig2 = calendar_signal([0.0, 0.05, 0.01, 0.02], [0.0, 0.0, 0.0, 0.0], [True, True, False, False])
    res.append(('reset: the row after a month-end starts from 60% again; NaN before the first reset', np.isnan(calendar_signal([0.1], [0.0], [False])[0])
                and abs(sig2[2] - (0.6 * 1.01 / (0.6 * 1.01 + 0.4) - 0.6)) < 1e-12, [float(v) for v in sig2]))
    r = rng.normal(0, 0.01, 60); z = rng.normal(0, 0.003, 60); me = np.zeros(60, bool); me[[9, 30, 51]] = True
    s1 = calendar_signal(r, z, me); r2 = r.copy(); r2[41:] = rng.normal(0, 0.05, 19); s2 = calendar_signal(r2, z, me)
    res.append(('causal: signal through row 40 unchanged when returns after row 40 change', np.allclose(s1[:41], s2[:41], equal_nan=True), None))
    S = nyse('2019-10-01', '2022-06-30')
    D = pd.DataFrame({'ret': 0.0, 'pts': 1.0, 'mark': 3000.0, 'roll': False}, index=S)
    W = r_windows(D, pd.Series(0.001, index=S), S, S[0], S[-1])
    w = [x for x in W if x['month'] == '2019-11'][0]
    want = pd.DatetimeIndex(['2019-11-22', '2019-11-25', '2019-11-26', '2019-11-27', '2019-11-29', '2019-12-02'])
    res.append(('R window Nov 2019: last 5 NYSE sessions 11-22..11-29 (Thanksgiving skipped) + reversal 12-02, exit 12-03',
                w['anchors'].equals(want) and w['exit'] == pd.Timestamp('2019-12-03'), [str(d.date()) for d in w['anchors']]))
    res.append(('R signs: ZN up, ES flat -> stocks underweight -> LONG last week, SHORT the reversal day', list(w['signs']) == [1, 1, 1, 1, 1, -1], list(w['signs'])))
    X = {x['month']: x for x in x_windows(D, S, S[0], S[-1])}
    g = X['2022-04']; n = X['2019-11']
    res.append(('X window Apr 2022: expiry Thu 04-14 (Good Friday), entry 04-08, exit 04-22; Nov 2019: 11-08 -> 11-15 -> 11-22',
                g['expiry'] == pd.Timestamp('2022-04-14') and g['entry'] == pd.Timestamp('2022-04-08') and g['exit'] == pd.Timestamp('2022-04-22')
                and n['entry'] == pd.Timestamp('2019-11-08') and n['expiry'] == pd.Timestamp('2019-11-15') and n['exit'] == pd.Timestamp('2019-11-22'), None))
    D2 = D.copy(); D2['pts'] = rng.normal(0, 20, len(D2)); D2.loc[D2.index[::63], 'roll'] = True
    sg = pd.Series(0.01, index=S)
    TR = score(D2, W, 'ES', sg); TX = score(D2, list(X.values()), 'ES', sg)
    res.append(('score: windows priced with the evaluator, net = signed gross - cost (asserted per window), costs > 0', len(TR) > 25 and len(TX) > 25
                and (TR.cost > 0).all() and (TX.cost > 0).all(), {'R': int(len(TR)), 'X': int(len(TX))}))
    pn = []
    for k in range(100):
        T = _syn_r(104, 0.0, rng); real, d = r_placebo(T, n=500, seed=k); pn.append((1 + np.sum(d >= real)) / 501)
    res.append(('R placebo calibrated on null: p <= 0.05 in <= 9 of 100 (cv-120)', int((np.array(pn) <= 0.05).sum()) <= 9, int((np.array(pn) <= 0.05).sum())))
    power = {}
    for test, effs in (('R', (0.135, 0.08, 0.045, 0.0)), ('X', (0.33, 0.15, 0.06, 0.0))):
        for eff in effs:
            ok = 0
            for k in range(reps):
                if test == 'R':
                    Tm, Tv = _syn_r(104, eff, rng), _syn_r(77, eff, rng)
                    rm, dm = r_placebo(Tm, n=300, seed=k); rv, dv = r_placebo(Tv, n=300, seed=k + 1)
                    pp = (1 + np.sum(dm + dv >= rm + rv)) / 301; xm, xv = Tm.x.to_numpy(), Tv.x.to_numpy()
                else:
                    (xm, pm_), (xv, pv_) = _syn_x(104, eff, rng), _syn_x(77, eff, rng)
                    dr = rng.choice(pm_, (300, 104)).sum(axis=1) + rng.choice(pv_, (300, 77)).sum(axis=1)
                    pp = (1 + np.sum(dr >= xm.sum() + xv.sum())) / 301
                ok += _rule([(xm, xv), (np.zeros(3) - 1, np.zeros(3) - 1)], [pp, 1.0])[0]
            power[f'{test}_{eff}'] = ok / reps
    pw = {k: v for k, v in power.items() if not k.endswith('_0.0')}
    res.append(('false pass at zero <= 0.08 for each test (Holm m = 2, the other test stopped)', power['R_0.0'] <= 0.08 and power['X_0.0'] <= 0.08,
                {'R': power['R_0.0'], 'X': power['X_0.0']}))
    res.append(('power reported: R per-day edge 0.135 / 0.08 / 0.045 sd (window x ~0.33 / 0.20 / 0.11); X window x 0.33 / 0.15 / 0.06', True, pw))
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
