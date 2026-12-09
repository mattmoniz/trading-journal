"""Register row 412: TURNING-POINT ANATOMY. Prereg docs/INFLECTION_ANATOMY_PREREG_20261209.md; family inflection_anatomy_20261209.
The user 2026-12-09: 'look at the histories inflection points and compare the market statistics data to our bid ask size volume'.

A turning point picked in hindsight is selected on the outcome, so the comparison is made at moments a trader can see IN REAL TIME:
  candidate  bar m (10:00 .. 90 min before the close): NQ's close is the highest (lowest) close of the last 60 cash-session minutes and the
             advance from that window's low (high) is at least 0.25 x ADR20. One position at a time: the next candidate is looked for only
             after this one has resolved.
  label      from the open of bar m+1: TURN if price moves 0.25 x ADR20 AGAINST the run before 0.25 x ADR20 beyond it, CONTINUE if the
             reverse; a bar touching both = TIE, neither by the close = OPEN (both counted, neither used in the rate).
  readings   everything known at the close of bar m (cv-118): NQ's own flow from the one-minute bars (ask minus bid volume, volume,
             trade size) and the stock-market statistics (breadth_features.py, hr-022), each signed so that + = 'supports the run'.
Stages
  build      outcome-blind: the per-minute table of NQ flow + breadth readings and the candidate flags (no label, no price after m)
  anatomy    discovery half 2016-10-03..2020-12-31: the average path of each reading over the 30 minutes INTO a candidate, turns
             against continuations (the picture), and each reading's separation of the two; logs its look
  freeze | confirm --dry | confirm --go   written after the discovery result (the prereg says what may be frozen)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/inflection_anatomy.py build|anatomy"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402

REPO = BF.REPO; OUTD = os.path.join(BF.BD, 'inflection'); FAMILY, PREREG = 'inflection_anatomy_20261209', 'docs/INFLECTION_ANATOMY_PREREG_20261209.md'
MIN = os.path.join(OUTD, 'minutes.parquet')
DISC = ('2016-10-03', '2020-12-31'); CONF = ('2021-01-01', '2025-05-16'); SPLIT = {'disc': '2019-01-01', 'conf': '2023-03-01'}
RUN_ADR, BAR_ADR, LOOK, MINP = 0.25, 0.25, 60, 30          # run to qualify, barrier each way, look-back minutes, minimum bars in the window
START_CLOCK, STOP_BEFORE_CLOSE = 600, 90                    # 10:00; no new candidate in the last 90 minutes
USD_PT, COST = 2.0, 4.0; NPERM, NBOOT, SEED = 1000, 2000, 20261213
FLOW = ['f_delta60', 'f_delta15', 'f_delta5', 'f_cdpos', 'f_vol5', 'f_tsize5', 'f_thin15']
BREADTH = ['b_conf', 'b_tickpos', 'b_adpos', 'b_tick15', 'b_ad15', 'b_trin', 'b_ext_with', 'b_ext_against', 'b_nyse', 'b_price_vs_ad', 'b_top100_vs_all']
CROSS = ['x_flow_vs_ad', 'x_flow_vs_tick', 'x_confirm']
CONTROLS = ['c_run', 'c_clock', 'c_rv', 'c_dayret', 'c_sessext', 'c_er30', 'c_ret15']
PRIMARY = ('P1', 'P2', 'P3'); ALPHA = 0.05; HURDLE = (0.45, 0.55)   # P1 the stocks confirm, P2 NQ's own net buying confirms, P3 their interaction; a third of events must turn <= 45% or >= 55%
READINGS = FLOW + BREADTH + CROSS


def log_look(tests, label, window, kind='EXPLORE'):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': kind, 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/inflection_anatomy.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def _pos(s, n=LOOK, minp=MINP):
    """Where s sits in its own range of the last n minutes: 1 = at the high, 0 = at the low (0.5 when the range is zero)."""
    hi, lo = s.rolling(n, min_periods=minp).max(), s.rolling(n, min_periods=minp).min()
    return ((s - lo) / (hi - lo)).where(hi > lo, 0.5).where(hi.notna())


def build(save=True):
    """OUTCOME-BLIND. One row per cash-session minute. Every column of row m uses bars and breadth through the END of minute m only, and
    every reference distribution is the same clock minute of PRIOR sessions (BF.same_clock_z, shifted one session; hr-003)."""
    raw = X.nq_raw(extra=('volume', 'bid_volume', 'ask_volume', 'trades'))
    st, L = X.nq_minutes(raw), X.session_levels(raw)
    st['adr'] = st.trade_date.map(L.adr20); st['delta'] = st.ask_volume - st.bid_volume
    g = st.groupby('trade_date', sort=False)

    def roll(col, n, fn, minp=None):
        return g[col].transform(lambda s: getattr(s.rolling(n, min_periods=minp or min(n, MINP)), fn)())
    st['hi_c'], st['lo_c'] = roll('close', LOOK, 'max'), roll('close', LOOK, 'min'); st['hi_h'], st['lo_l'] = roll('high', LOOK, 'max'), roll('low', LOOK, 'min')
    ok = (st.clock >= START_CLOCK) & (st.clock < st.close_clock - STOP_BEFORE_CLOSE) & st.adr.notna()
    st['cand'] = np.where(ok & (st.close >= st.hi_c) & (st.close - st.lo_l >= RUN_ADR * st.adr), 1, np.where(ok & (st.close <= st.lo_c) & (st.hi_h - st.close >= RUN_ADR * st.adr), -1, 0))
    st['run_up'], st['run_dn'] = (st.close - st.lo_l) / st.adr, (st.hi_h - st.close) / st.adr
    st['dayret'] = (st.close - g['open'].transform('first')) / st.adr
    st['sess_hi'], st['sess_lo'] = (st.close >= g['close'].cummax()).astype(float), (st.close <= g['close'].cummin()).astype(float)
    st['r1'] = g['close'].diff(); st['rv60'] = roll('r1', LOOK, 'std'); st['er30'] = g['close'].transform(lambda s: pd.Series(X.price_er30(s.to_numpy()), index=s.index))
    st['ret15'] = g['close'].transform(lambda s: s - s.shift(15)) / st.adr
    # NQ's own flow
    st['cd'] = g['delta'].cumsum(); st['cdpos'] = g['cd'].transform(_pos)
    for n in (5, 15, 60):
        st[f'dsh{n}'] = roll('delta', n, 'sum') / roll('volume', n, 'sum').clip(lower=1)
    v5, t5 = roll('volume', 5, 'sum'), roll('trades', 5, 'sum')
    st['lv5'], st['lts5'] = np.log(v5.clip(lower=1)), np.log((v5 / t5.clip(lower=1)).clip(lower=1e-6))
    for c in ('dsh5', 'dsh15', 'dsh60', 'lv5', 'lts5', 'rv60', 'ret15'):
        st[f'{c}_z'] = pd.Series(BF.same_clock_z(st, c), index=st.index).clip(-6, 6)
    # the stock-market statistics (row m of the feature file = data through the end of minute m)
    F = pd.read_parquet(BF.OUT, columns=['minute_et', 't_mean', 't_cum_slope15_zc', 't_ext_hi15', 't_ext_lo15', 'y_mean_zc', 'r_last_zc', 'n_last', 'n_slope15_zc',
                                         'd_nq15_minus_niss15', 'd_ndx_minus_nasdaq_ad'])
    st = st.merge(F, on='minute_et', how='left'); g = st.groupby('trade_date', sort=False)
    st['t5'] = g['t_mean'].transform(lambda s: s.rolling(5, min_periods=3).mean()); st['tickpos'] = g['t5'].transform(_pos); st['adpos'] = g['n_last'].transform(_pos)
    for c in ('t_ext_hi15', 't_ext_lo15'):
        st[f'{c}_z'] = pd.Series(BF.same_clock_z(st, c), index=st.index).clip(-6, 6)
    keep = ['minute_et', 'trade_date', 'clock', 'close_clock', 'contract', 'open', 'high', 'low', 'close', 'adr', 'cand', 'run_up', 'run_dn', 'dayret', 'sess_hi', 'sess_lo', 'rv60_z', 'er30',
            'ret15_z', 'cdpos', 'dsh5_z', 'dsh15_z', 'dsh60_z', 'lv5_z', 'lts5_z', 'tickpos', 'adpos', 't_cum_slope15_zc', 'n_slope15_zc', 'r_last_zc', 't_ext_hi15_z', 't_ext_lo15_z',
            'y_mean_zc', 'd_nq15_minus_niss15', 'd_ndx_minus_nasdaq_ad', 't_mean', 'n_last', 'cd', 'volume']
    M = st[keep].sort_values('minute_et').reset_index(drop=True)
    if save:
        os.makedirs(OUTD, exist_ok=True); M.to_parquet(MIN, index=False)
        c = M[M.cand != 0]; yr = c.groupby(c.trade_date.dt.year).size()
        print(json.dumps(dict(rows=len(M), sessions=int(M.trade_date.nunique()), raw_candidate_minutes=int(len(c)), by_year={int(k): int(v) for k, v in yr.items()},
                              breadth_missing_at_candidates=float(c.tickpos.isna().mean()), note='raw candidate MINUTES before the one-at-a-time rule; no label read'), indent=1))
    return M


NQ_COLS = ['cdpos', 'dsh5_z', 'dsh15_z', 'dsh60_z', 'lv5_z', 'lts5_z', 'ret15_z', 'run_up', 'run_dn', 'clock', 'rv60_z', 'dayret', 'sess_hi', 'sess_lo', 'er30']
BR_COLS = ['tickpos', 'adpos', 't_cum_slope15_zc', 'n_slope15_zc', 'r_last_zc', 't_ext_hi15_z', 't_ext_lo15_z', 'y_mean_zc', 'd_nq15_minus_niss15', 'd_ndx_minus_nasdaq_ad']


def readings(side, q, b):
    """Signed readings at a candidate: + = supports the run. `q` = NQ-side columns of the candidate's row, `b` = breadth-side columns (the
    real row, or another session's row at the same clock for the placebo). Position readings run 0 (fully diverging) to 1 (confirming)."""
    s = np.asarray(side, float); up = s > 0; R = pd.DataFrame(index=q.index)
    R['f_delta60'], R['f_delta15'], R['f_delta5'] = s * q.dsh60_z.to_numpy(), s * q.dsh15_z.to_numpy(), s * q.dsh5_z.to_numpy()
    R['f_cdpos'] = np.where(up, q.cdpos, 1 - q.cdpos); R['f_vol5'] = q.lv5_z.to_numpy(); R['f_tsize5'] = q.lts5_z.to_numpy()
    R['f_thin15'] = s * (q.ret15_z.to_numpy() - q.dsh15_z.to_numpy())                    # price moved more than the flow behind it
    R['b_tickpos'], R['b_adpos'] = np.where(up, b.tickpos, 1 - b.tickpos), np.where(up, b.adpos, 1 - b.adpos)
    R['b_tick15'], R['b_ad15'] = s * b.t_cum_slope15_zc.to_numpy(), s * b.n_slope15_zc.to_numpy(); R['b_trin'] = -s * b.r_last_zc.to_numpy()
    R['b_ext_with'], R['b_ext_against'] = np.where(up, b.t_ext_hi15_z, b.t_ext_lo15_z), np.where(up, b.t_ext_lo15_z, b.t_ext_hi15_z)
    R['b_nyse'] = s * b.y_mean_zc.to_numpy(); R['b_price_vs_ad'] = s * b.d_nq15_minus_niss15.to_numpy(); R['b_top100_vs_all'] = s * b.d_ndx_minus_nasdaq_ad.to_numpy()
    R['x_flow_vs_ad'], R['x_flow_vs_tick'] = R.f_delta15 - R.b_ad15, R.f_delta15 - R.b_tick15                                  # futures pushing harder than the stocks follow
    R['b_conf'] = (R.b_tickpos + R.b_adpos) / 2                                                                                # the stocks sit at their own extreme with price
    R['x_confirm'] = (R.f_cdpos + R.b_tickpos + R.b_adpos) / 3                                                                # all three at their extreme with price
    R['c_run'] = np.where(up, q.run_up, q.run_dn); R['c_clock'] = (q.clock.to_numpy() - 780) / 180; R['c_rv'] = q.rv60_z.to_numpy(); R['c_dayret'] = s * q.dayret.to_numpy()
    R['c_sessext'] = np.where(up, q.sess_hi, q.sess_lo); R['c_er30'] = q.er30.to_numpy(); R['c_ret15'] = s * q.ret15_z.to_numpy()
    return R


# ---------- from here on outcomes are read ----------
def walk(M, lo, hi, bar=BAR_ADR):
    """READS OUTCOMES. One position at a time inside each session: a candidate at bar i is entered at the open of bar i+1 and followed to the
    first touch of entry +- bar x ADR20; the search resumes at the bar that resolved it (its close is known before the next open)."""
    M = M[(M.trade_date >= pd.Timestamp(lo)) & (M.trade_date <= pd.Timestamp(hi))]; rows = []
    for td, g in M.groupby('trade_date', sort=True):
        cand, o, h, l, c = (g[k].to_numpy() for k in ('cand', 'open', 'high', 'low', 'close')); A = float(g.adr.iloc[0]); ix = g.index.to_numpy(); n = len(g); i = 0
        while i < n - 1:
            s = int(cand[i])
            if s == 0:
                i += 1; continue
            e = o[i + 1]; up_t, dn_t = e + bar * A, e - bar * A; res, j = 'OPEN', n - 1
            for k in range(i + 1, n):
                hu, hd = h[k] >= up_t, l[k] <= dn_t
                if hu or hd:
                    res, j = ('TIE' if hu and hd else ('CONT' if (hu and s == 1) or (hd and s == -1) else 'TURN')), k; break
            move = {'TURN': -bar * A, 'CONT': bar * A, 'TIE': np.nan, 'OPEN': s * (c[n - 1] - e)}[res]      # price move in the run's direction, points
            a60 = -s * (c[i + 60] - e) / A if i + 60 < n else np.nan                                          # the move AGAINST the run over the next 60 minutes, in ADR20 (uncensored)
            rows.append((ix[i], td, s, res, j - i, e, A, move, a60)); i = j
    E = pd.DataFrame(rows, columns=['row', 'trade_date', 'side', 'res', 'bars', 'entry', 'adr', 'move', 'against60']).set_index('row')
    E['turn'] = np.where(E.res == 'TURN', 1.0, np.where(E.res == 'CONT', 0.0, np.nan))
    E['fade_usd'] = np.where(E.res == 'TIE', -bar * E.adr, -E.move) * USD_PT - COST; E['follow_usd'] = np.where(E.res == 'TIE', -bar * E.adr, E.move) * USD_PT - COST   # a tie = a loss either way
    return E


def events(M, lo, hi, bar=BAR_ADR):
    E = walk(M, lo, hi, bar); q = M.loc[E.index]; R = readings(E.side.to_numpy(), q[NQ_COLS], q[BR_COLS])
    return pd.concat([E, R, q[['minute_et', 'clock']]], axis=1)


def ols_cl(y, A, groups):
    """OLS; standard errors clustered by session. Returns coefficients and t values."""
    b, *_ = np.linalg.lstsq(A, y, rcond=None); e = y - A @ b; XtXi = np.linalg.pinv(A.T @ A)      # pinv: a one-side subset makes the side column constant
    S = pd.DataFrame(A * e[:, None]).groupby(np.asarray(groups)).sum().to_numpy(); G = len(S)
    V = XtXi @ (S.T @ S) @ XtXi * G / (G - 1) * (len(y) - 1) / (len(y) - A.shape[1])
    return b, b / np.sqrt(np.diag(V))


def _std(x):
    x = x.clip(x.quantile(0.01), x.quantile(0.99)); return (x - x.mean()) / (x.std() + 1e-12)


def sep(E, r, m=None, controlled=True, y='turn'):
    """Change in outcome y (x100: turn rate in percentage points, or the 60-minute move in hundredths of ADR20) per 1 sd of reading r, with the
    NQ-only controls; t clustered by session."""
    D = E if m is None else E[m]; D = D[D[y].notna()].dropna(subset=[r] + CONTROLS)
    if len(D) < 200:
        return dict(n=len(D), pts=np.nan, t=np.nan)
    cols = [np.ones(len(D)), _std(D[r]).to_numpy()] + ([_std(D[c]).to_numpy() for c in CONTROLS] + [D.side.to_numpy(float)] if controlled else [])
    b, t = ols_cl(D[y].to_numpy(), np.column_stack(cols), D.trade_date.to_numpy())
    return dict(n=len(D), pts=float(100 * b[1]), t=float(t[1]))


def terciles(E, r):
    D = E[E.turn.notna()].dropna(subset=[r]); a, b = D[r].quantile(1 / 3), D[r].quantile(2 / 3); lo, hi = D[D[r] <= a], D[D[r] >= b]
    return dict(low_turn=float(lo.turn.mean()), high_turn=float(hi.turn.mean()), low_n=len(lo), high_n=len(hi), low_fade_usd=float(lo.fade_usd.mean()), high_fade_usd=float(hi.fade_usd.mean()))


def primary(E, m=None):
    """The three tests written down first. Outcome = the 60-minute move against the run (ADR20). P1, P2: the reading alone with the NQ-only
    controls; P3: the product of the two (standardised) with both main effects in the regression. Two-sided, t clustered by session."""
    from scipy.stats import norm
    D = E if m is None else E[m]; D = D[D.against60.notna()].dropna(subset=['b_conf', 'f_cdpos'] + CONTROLS); out = {}
    C = [_std(D[c]).to_numpy() for c in CONTROLS] + [D.side.to_numpy(float)]; one = np.ones(len(D)); zb, zf = _std(D.b_conf).to_numpy(), _std(D.f_cdpos).to_numpy(); y, g = D.against60.to_numpy(), D.trade_date.to_numpy()
    for k, cols in (('P1', [one, zb]), ('P2', [one, zf]), ('P3', [one, zb * zf, zb, zf])):
        b, t = ols_cl(y, np.column_stack(cols + C), g); out[k] = dict(n=len(D), beta_adr=float(b[1]), t=float(t[1]), p=float(2 * norm.sf(abs(t[1]))))
    return out


def holm(ps, alpha=ALPHA):
    order = sorted(ps, key=ps.get); ok, passed = True, {}
    for i, k in enumerate(order):
        ok = ok and ps[k] < alpha / (len(order) - i); passed[k] = bool(ok)
    return passed


PROFILE = {'price': 'run in ADR20, 0 at the candidate', 'tick': 'TICK (Nasdaq-100), with the run', 'ad': 'advance-decline change, with the run', 'cumdelta': 'net buying share of volume, cumulative, with the run',
           'vol': 'NQ volume vs usual (z)', 'tsize': 'NQ trade size vs usual (z)', 'trin': 'TRIN vs usual (z), + = supports the run'}
LAGS = 30


def profile(M, E):
    """Average path of each quantity over the LAGS minutes into the candidate (lag 0 = the candidate bar), turns against continuations."""
    out = {}; E = E[E.turn.notna()]
    cols = {k: M[k].to_numpy(float) for k in ('close', 'adr', 't_mean', 'n_last', 'cd', 'volume', 'lv5_z', 'lts5_z', 'r_last_zc')}; td = M.trade_date.to_numpy()
    rows = E.index.to_numpy(); ok = (rows - LAGS >= 0); ok[ok] &= td[rows[ok] - LAGS] == td[rows[ok]]; rows, s, turn = rows[ok], E.side.to_numpy(float)[ok], E.turn.to_numpy()[ok]
    W = rows[:, None] + np.arange(-LAGS, 1)[None, :]
    vol = np.cumsum(cols['volume'][W], axis=1)
    P = {'price': s[:, None] * (cols['close'][W] - cols['close'][rows][:, None]) / cols['adr'][rows][:, None], 'tick': s[:, None] * cols['t_mean'][W],
         'ad': s[:, None] * (cols['n_last'][W] - cols['n_last'][W[:, :1]]), 'cumdelta': s[:, None] * (cols['cd'][W] - cols['cd'][W[:, :1]]) / np.maximum(vol[:, -1:], 1),
         'vol': cols['lv5_z'][W], 'tsize': cols['lts5_z'][W], 'trin': -s[:, None] * cols['r_last_zc'][W]}
    for k, a in P.items():
        out[k] = {lab: dict(mean=np.nanmean(a[turn == v], axis=0).tolist(), se=(np.nanstd(a[turn == v], axis=0) / np.sqrt((turn == v).sum())).tolist()) for lab, v in (('turn', 1.0), ('cont', 0.0))}
    out['n'] = dict(turn=int((turn == 1).sum()), cont=int((turn == 0).sum())); return out


def cv_model(E, groups_cols):
    """Out-of-sample (5 contiguous blocks of sessions) logistic model of TURN. Returns per-event out-of-sample probabilities per feature group."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    allc = sorted({c for v in groups_cols.values() for c in v}); D = E[E.turn.notna()].dropna(subset=allc).copy()
    days = np.array(sorted(D.trade_date.unique())); fold = pd.Series(np.minimum(np.arange(len(days)) * 5 // len(days), 4), index=days); f = D.trade_date.map(fold).to_numpy()
    for name, cols in groups_cols.items():
        p = np.full(len(D), np.nan); Xa = D[cols].clip(D[cols].quantile(0.01), D[cols].quantile(0.99), axis=1).to_numpy(float); y = D.turn.to_numpy()
        for k in range(5):
            tr, te = f != k, f == k; mdl = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500)).fit(Xa[tr], y[tr]); p[te] = mdl.predict_proba(Xa[te])[:, 1]
        D[f'p_{name}'] = p
    return D


def ll(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def gain(D, a, b, rng):
    """Out-of-sample log-loss gain of model a over model b per event (x1000, + = a better), with a 5-session block bootstrap."""
    d = pd.Series(ll(D.turn.to_numpy(), D[f'p_{b}'].to_numpy()) - ll(D.turn.to_numpy(), D[f'p_{a}'].to_numpy()), index=D.trade_date.to_numpy())
    byday = d.groupby(level=0).agg(['sum', 'count']); days = byday.index.to_numpy(); nb = int(np.ceil(len(days) / 5)); S, C = byday['sum'].to_numpy(), byday['count'].to_numpy()
    blocks = [np.arange(k * 5, min((k + 1) * 5, len(days))) for k in range(nb)]; out = np.empty(NBOOT)
    for t in range(NBOOT):
        pick = np.concatenate([blocks[x] for x in rng.integers(0, nb, nb)]); out[t] = S[pick].sum() / C[pick].sum()
    return dict(gain_x1000=float(1000 * d.mean()), p_one_sided=float((out <= 0).mean()), ci90=[float(1000 * np.quantile(out, 0.05)), float(1000 * np.quantile(out, 0.95))])


def summary(E):
    r = E.res.value_counts(); n = int(E.turn.notna().sum()); k = E.groupby('trade_date').turn.mean().dropna()
    return dict(events=len(E), sessions=int(E.trade_date.nunique()), per_session=float(len(E) / E.trade_date.nunique()), turn=int(r.get('TURN', 0)), cont=int(r.get('CONT', 0)), tie=int(r.get('TIE', 0)),
                open=int(r.get('OPEN', 0)), turn_rate=float(E.turn.mean()), turn_rate_se_by_session=float(k.std() / np.sqrt(len(k))), median_bars=float(E.bars.median()),
                fade_usd=float(E.fade_usd.mean()), follow_usd=float(E.follow_usd.mean()), against60_mean=float(E.against60.mean()), against60_sd=float(E.against60.std()), adr_mean=float(E.adr.mean()), by_year={int(y): dict(n=int(g.turn.notna().sum()), turn_rate=float(g.turn.mean())) for y, g in E.groupby(E.trade_date.dt.year)})


def anatomy():
    M = pd.read_parquet(MIN)
    look = log_look(len(PRIMARY) + len(READINGS) + 4, 'Turning-point anatomy: discovery (real-time candidates; turn against continuation; NQ flow + breadth readings; model groups)', f'{DISC[0]}..{DISC[1]} NQ cash session one-minute bars + breadth v3')
    Mi = M[(M.trade_date >= pd.Timestamp(DISC[0])) & (M.trade_date <= pd.Timestamp(DISC[1]))]; assert Mi.minute_et.max() <= pd.Timestamp(DISC[1]) + pd.Timedelta(days=1)
    E = events(Mi, *DISC); out = dict(look=look, window=DISC, summary=summary(E)); print('SUMMARY', json.dumps(out['summary']))
    a = E.trade_date < pd.Timestamp(SPLIT['disc']); tab = {}
    P, Pa, Pb = primary(E), primary(E, a), primary(E, ~a); hp = holm({k: P[k]['p'] for k in PRIMARY})
    out['primary'] = {k: dict(**P[k], t_sub1=Pa[k]['t'], t_sub2=Pb[k]['t'], holm_pass=hp[k], both_parts=bool(np.sign(Pa[k]['t']) == np.sign(Pb[k]['t']) == np.sign(P[k]['t']))) for k in PRIMARY}
    for k, r in (('P1', 'b_conf'), ('P2', 'f_cdpos')):
        out['primary'][k].update(terciles(E, r))
    print('PRIMARY', json.dumps(out['primary'], default=float))
    for r in READINGS + CONTROLS:
        tab[r] = dict(**sep(E, r, controlled=r not in CONTROLS), t60=sep(E, r, controlled=r not in CONTROLS, y='against60')['t'], raw_t=sep(E, r, controlled=False)['t'], t_sub1=sep(E, r, a, r not in CONTROLS)['t'], t_sub2=sep(E, r, ~a, r not in CONTROLS)['t'], **terciles(E, r))
        print(r, json.dumps(tab[r], default=float))
    out['readings'] = tab; out['profile'] = profile(Mi, E)
    rng = np.random.default_rng(SEED); base = CONTROLS + ['side']
    D = cv_model(E, {'base': base, 'flow': base + FLOW, 'breadth': base + BREADTH, 'all': base + FLOW + BREADTH + CROSS})
    out['model'] = dict(n=len(D), base_ll=float(ll(D.turn.to_numpy(), D.p_base.to_numpy()).mean()), coin_ll=float(np.log(2)), flow=gain(D, 'flow', 'base', rng), breadth=gain(D, 'breadth', 'base', rng), all=gain(D, 'all', 'base', rng),
                        all_over_flow=gain(D, 'all', 'flow', rng))
    q = D.p_all.rank(pct=True); out['model']['all_top_fifth'] = dict(n=int((q >= 0.8).sum()), turn_rate=float(D.turn[q >= 0.8].mean()), fade_usd=float(D.fade_usd[q >= 0.8].mean()))
    out['model']['all_bottom_fifth'] = dict(n=int((q <= 0.2).sum()), turn_rate=float(D.turn[q <= 0.2].mean()), follow_usd=float(D.follow_usd[q <= 0.2].mean()))
    print('MODEL', json.dumps(out['model']))
    out['sensitivity'] = {str(b): summary(walk(Mi, *DISC, bar=b)) for b in (0.15, 0.40)}
    json.dump(out, open(os.path.join(OUTD, 'discovery.json'), 'w'), indent=1, default=float); E.to_parquet(os.path.join(OUTD, 'discovery_events.parquet'))


# ---------- the one lead from the description (register row 413, family flow_ahead_of_stocks_20261209) ----------
LEAD, LEAD_FAMILY, LEAD_PREREG = 'x_flow_vs_ad', 'flow_ahead_of_stocks_20261209', 'docs/FLOW_AHEAD_OF_STOCKS_PREREG_20261209.md'
RANK_WIN, RANK_MIN = 500, 200          # the rule's cut-off: this event's reading against the previous 500 events (at least 200), no fixed number
LRES = os.path.join(OUTD, 'lead_confirmation.json')


def prior_rank(x):
    """Share of the previous RANK_WIN events' readings below this one (causal; NaN until RANK_MIN are available)."""
    v = np.asarray(x, float); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - RANK_WIN):i]; w = w[~np.isnan(w)]
        if len(w) >= RANK_MIN and v[i] == v[i]:
            out[i] = (w < v[i]).mean()
    return out


def rule(E):
    """FOLLOW the run when the reading is in the top third of the previous 500 events. A tie = a loss; an open one exits at the close."""
    E = E.sort_values('minute_et'); r = prior_rank(E[LEAD].to_numpy()); out = {}
    for name, m in (('top_third', r >= 2 / 3), ('middle', (r > 1 / 3) & (r < 2 / 3)), ('bottom_third', r <= 1 / 3)):
        T = E[m]; mv = np.where(T.res == 'TIE', -BAR_ADR, T.move / T.adr); d = pd.Series(T.follow_usd.to_numpy(), index=T.trade_date.to_numpy()).groupby(level=0).sum()
        out[name] = dict(n=len(T), resolved=int(T.turn.notna().sum()), turn_rate=float(T.turn.mean()), follow_usd=float(T.follow_usd.mean()), follow_adr=float(np.mean(mv)), follow_total_usd=float(T.follow_usd.sum()),
                         days=len(d), day_t=float(d.mean() / (d.std() / np.sqrt(len(d)))) if len(d) > 2 else np.nan, without_top5_days_usd=float(d.sum() - d.nlargest(5).sum()), adr_mean=float(T.adr.mean()))
    out['unranked_first_events'] = int(np.isnan(r).sum()); return out


def lead_stats(E, split):
    a = E.trade_date < pd.Timestamp(split); yr = E.trade_date.dt.year
    out = dict(all=sep(E, LEAD), sub1=sep(E, LEAD, a), sub2=sep(E, LEAD, ~a), t60=sep(E, LEAD, y='against60')['t'], raw_t=sep(E, LEAD, controlled=False)['t'])
    D = E[E.turn.notna()].dropna(subset=['f_delta15', 'b_ad15'] + CONTROLS)
    b, t = ols_cl(D.turn.to_numpy(), np.column_stack([np.ones(len(D)), _std(D.f_delta15), _std(D.b_ad15)] + [_std(D[c]).to_numpy() for c in CONTROLS] + [D.side.to_numpy(float)]), D.trade_date.to_numpy())
    out['legs_together'] = dict(flow_pts=float(100 * b[1]), flow_t=float(t[1]), stocks_pts=float(100 * b[2]), stocks_t=float(t[2]))
    out['by_year'] = {int(y): sep(E, LEAD, yr == y) for y in sorted(yr.unique())}
    out['by_side'] = dict(up=sep(E, LEAD, E.side == 1), down=sep(E, LEAD, E.side == -1)); out['by_clock'] = dict(before_1230=sep(E, LEAD, E.clock < 750), after_1230=sep(E, LEAD, E.clock >= 750))
    out['thirds'] = terciles(E, LEAD); out['rule'] = rule(E); return out


def lead_placebo(M, E, rng):
    """The stocks' leg from a DIFFERENT session at the same clock minute (sessions permuted inside 20-session blocks): does the real
    same-session advance-decline matter, or is it NQ's own flow alone? Returns the placebo t values of the reading."""
    D = E[E.turn.notna()].dropna(subset=[LEAD] + CONTROLS); days = np.array(sorted(M.trade_date.unique())); B = M.set_index(['trade_date', 'clock'])['n_slope15_zc']
    C = np.column_stack([_std(D[c]).to_numpy() for c in CONTROLS] + [D.side.to_numpy(float)]); y, g, s, f, ck, td = D.turn.to_numpy(), D.trade_date.to_numpy(), D.side.to_numpy(float), D.f_delta15.to_numpy(), D.clock.to_numpy(), D.trade_date
    out = []
    for _ in range(NPERM):
        mp = {}
        for k in range(0, len(days), 20):
            blk = days[k:k + 20]; mp.update(dict(zip(blk, rng.permutation(blk))))
        ad = B.reindex(pd.MultiIndex.from_arrays([td.map(mp).to_numpy(), ck])).to_numpy(); x = pd.Series(f - s * ad); ok = x.notna().to_numpy()
        _, t = ols_cl(y[ok], np.column_stack([np.ones(ok.sum()), _std(x[ok]).to_numpy(), C[ok]]), g[ok]); out.append(t[1])
    return np.array(out)


def lead(stage, go=False):
    """lead explore: the search half, more detail on the one reading (logged). lead confirm --dry: the search half must reproduce.
    lead confirm --go: the ONE look at 2021-01-01..2025-05-16."""
    global FAMILY, PREREG
    from scipy.stats import norm
    M = pd.read_parquet(MIN)
    if stage == 'explore':
        look = log_look(14, 'Turning-point anatomy: the one description lead (NQ net buying ahead of the advance-decline line), search half detail', f'{DISC[0]}..{DISC[1]} NQ cash session one-minute bars + breadth v3')
        Mi = M[(M.trade_date >= pd.Timestamp(DISC[0])) & (M.trade_date <= pd.Timestamp(DISC[1]))]; E = events(Mi, *DISC); out = dict(look=look, **lead_stats(E, SPLIT['disc']))
        pl = lead_placebo(Mi, E, np.random.default_rng(SEED)); out['placebo_stocks_leg'] = dict(p=float((pl <= out['all']['t']).mean()), mean_t=float(pl.mean()))
        out['barriers'] = {str(b): sep(events(Mi, *DISC, bar=b), LEAD) for b in (0.15, 0.40)}
        print(json.dumps(out, indent=1, default=float)); json.dump(out, open(os.path.join(OUTD, 'lead_explore.json'), 'w'), indent=1, default=float); return
    FAMILY, PREREG = LEAD_FAMILY, LEAD_PREREG
    if not go:
        Mi = M[(M.trade_date >= pd.Timestamp(DISC[0])) & (M.trade_date <= pd.Timestamp(DISC[1]))]; E = events(Mi, *DISC); st = lead_stats(E, SPLIT['disc']); saved = json.load(open(os.path.join(OUTD, 'lead_explore.json')))
        same = abs(st['all']['t'] - saved['all']['t']) < 1e-9 and st['rule']['top_third']['n'] == saved['rule']['top_third']['n']
        print('DRY (search half, already read):', json.dumps(dict(t=st['all']['t'], saved_t=saved['all']['t'], rule_n=st['rule']['top_third']['n'], reproduces=bool(same)))); sys.exit(0 if same else 1)
    if os.path.exists(LRES):
        sys.exit(f'already spent: {LRES} exists')
    look = log_look(1, 'NQ net buying ahead of the advance-decline line at a fresh extreme -> the run continues: the ONE confirmation look', f'{CONF[0]}..{CONF[1]} NQ cash session one-minute bars + breadth v3')
    Mi = M[(M.trade_date >= pd.Timestamp(CONF[0])) & (M.trade_date <= pd.Timestamp(CONF[1]))]; assert Mi.minute_et.min() >= pd.Timestamp(CONF[0])
    E = events(Mi, *CONF); st = lead_stats(E, SPLIT['conf']); t = st['all']['t']; p = float(norm.cdf(t)); pl = lead_placebo(Mi, E, np.random.default_rng(SEED + 1)); top = st['rule']['top_third']
    parts = st['sub1']['t'] < 0 and st['sub2']['t'] < 0; stat = p < 0.05 and parts; money = top['turn_rate'] <= HURDLE[0] and top['follow_usd'] > 0
    verdict = 'SHOWN' if stat and money else ('STATISTIC SHOWN, TOO SMALL TO TRADE' if stat else ('LEAN' if t <= -1.3 else 'NOT SHOWN'))
    out = dict(look=look, window=CONF, summary=summary(E), p_one_sided=p, both_parts_negative=bool(parts), money_hurdle=bool(money), verdict=verdict, placebo_stocks_leg=dict(p=float((pl <= t).mean()), mean_t=float(pl.mean())), **st)
    print(json.dumps(out, indent=1, default=float)); json.dump(out, open(LRES, 'w'), indent=1, default=float); E.to_parquet(os.path.join(OUTD, 'lead_confirmation_events.parquet'))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'build':
        build()
    elif cmd == 'anatomy':
        anatomy()
    elif cmd == 'lead' and len(sys.argv) > 2 and sys.argv[2] in ('explore', 'confirm'):
        lead(sys.argv[2], go='--go' in sys.argv)
    else:
        sys.exit(__doc__)
