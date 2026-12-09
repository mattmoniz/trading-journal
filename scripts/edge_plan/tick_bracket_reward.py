"""Register row 425: TICK AS A BRACKET (size without direction) AND THE TICK 'REWARD' (price paid per unit of TICK).
FROZEN prereg docs/TICK_BRACKET_REWARD_PREREG_20261209.md; family / claim tick_bracket_reward_20261209. ONE look, SEARCH HALF ONLY
(2016-10-03..2020-12-31, NQ cash decisions 10:00-15:30 ET). The 2021-2025 half is never read here (asserted).

Stages (run with scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tick_bracket_reward.py <stage>):
  dry       OUTCOME-BLIND counts (T1 triggers, the count-matched NQ-own threshold, T2 decision points / trades, skips); no bar after a decision.
  selftest  fake tape (a random walk inside every bar, 40 seeds) for T1, T2 and the T2 other-session placebo; fake prices, no real outcome.
  run       logs ONE ledger look first, then T1 and T2 exactly as the prereg says, Holm over the two.

Causality (cv-118): a decision at minute t uses NQ bars stamped <= t-1 and breadth rows with avail_et <= t (breadth_features.asof_join).
All arrays below are on a GRID: row = session, column i = clock - 570; a quantity 'known at i' uses bar / breadth row i-1 at most."""
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402
import validate as V  # noqa: E402

FAMILY, PREREG = 'tick_bracket_reward_20261209', 'docs/TICK_BRACKET_REWARD_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'breadth', 'tick_bracket_reward')
W0, W1 = pd.Timestamp('2016-10-03'), pd.Timestamp('2020-12-31')
NB, G0 = 390, 570                      # grid columns = clock 570..959
USD_PT, COST, TICK = 2.0, 4.0, 0.25    # MNQ $2 / point, $4 round trip, one tick = 0.25 point
K_ADR, TRIG_Z, GAP, HOLD1, HOLD2 = 0.015, 2.0, 30, 15, 30
T1_LO, T1_HI = 600 - G0, 930 - G0      # decision indices (10:00 .. 15:30)
T2_DEC = np.arange(600 - G0, 915 - G0 + 1, 15)   # :00 / :15 / :30 / :45, 10:00 .. 15:15
BETA_WIN, BETA_MIN, X15, HIST_MAX, HIST_MIN, ZCUT, NOON = 60, 45, 15, 500, 100, 1.0, 720 - G0
SEEDS, BOOT = 40, 10000


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/tick_bracket_reward.py',
               'prereg': PREREG, 'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ the world (real data, search half only)
def load_world():
    raw = X.nq_raw(); raw = raw[raw.trade_date <= W1].copy()          # nq_raw reads the whole stitched file; cut at once, nothing later is used
    L = X.session_levels(raw); st = X.nq_minutes(raw); del raw
    cols = ['minute_et', 'avail_et', 'trade_date', 'clock', 't_mean', 't_std_zc', 'd_nq15_minus_tick15']
    F = pd.read_parquet(BF.OUT, columns=cols, filters=[('trade_date', '<=', W1)])
    assert st.trade_date.max() <= W1 and F.trade_date.max() <= W1 and st.trade_date.min() >= W0, 'window breach'
    dates = pd.DatetimeIndex(sorted(st.trade_date.unique())); ns = len(dates); di = pd.Series(np.arange(ns), index=dates)
    s_idx, c_idx = di.reindex(st.trade_date).to_numpy(), (st.clock.to_numpy() - G0)
    grid = {}
    for k in ('open', 'high', 'low', 'close'):
        a = np.full((ns, NB), np.nan); a[s_idx, c_idx] = st[k].to_numpy(float); grid[k] = a
    cl = st.groupby('trade_date').close_clock.first().reindex(dates).to_numpy(float) - G0       # first column index that is NOT a cash minute
    adr = L.adr20.reindex(dates).to_numpy(float)
    # breadth known at decision i: asof_join over every grid cell (the row with avail_et <= t, same day, <= 3 min stale)
    dec = (dates.to_numpy('datetime64[m]')[:, None] + (np.arange(NB) + G0).astype('timedelta64[m]')[None, :]).ravel()
    j = BF.asof_join(pd.Series(dec), F)
    src = j['clock'].to_numpy(float).reshape(ns, NB); ok = np.isfinite(src)
    want = np.arange(NB)[None, :].repeat(ns, 0) + G0 - 1
    assert np.all(src[ok] <= want[ok]), 'asof_join returned a row from the future'
    fresh = ok & (src == want)                       # a row older than minute t-1 (feed gap, up to 3 min stale) is treated as MISSING, never carried forward
    feat = {k: np.where(fresh, j[k].to_numpy(float).reshape(ns, NB), np.nan) for k in ('t_mean', 't_std_zc', 'd_nq15_minus_tick15')}
    return dict(dates=dates, O=grid['open'], H=grid['high'], L=grid['low'], C=grid['close'], cl=cl.astype(int) if np.all(np.isfinite(cl)) else cl, adr=adr,
                XT=feat['t_mean'], SZ=feat['t_std_zc'], DK=feat['d_nq15_minus_tick15'], year=dates.year.to_numpy())


def with_prices(W, O, H, L, C):
    return dict(W, O=O, H=H, L=L, C=C)


def fake_prices(W, rng, sub=400):
    """A random walk inside every bar (as row 417): each real bar's high-low range sets the step size, direction is independent of everything.
    Bar o = the previous fake close; h / l / c from a `sub`-step path; missing real bars stay missing. Real TICK is kept. sub = 400 (row 417 used 20):
    with 20 steps the walk jumps past a stop level, the rule fills AT the level, and that overshoot alone gave the bracket +$1.6 a trade on pure noise."""
    rg = W['H'] - W['L']; ns = len(rg); s = np.nan_to_num(rg) / math.sqrt(8 * sub / math.pi)     # E[range of an n-step walk] = sqrt(8n/pi) sd
    tot, pmx, pmn = (np.zeros((ns, NB)) for _ in range(3))
    for a in range(0, ns, 40):
        path = np.cumsum(rng.standard_normal((min(40, ns - a), NB, sub), dtype=np.float32) * s[a:a + 40, :, None].astype(np.float32), axis=2)
        tot[a:a + 40], pmx[a:a + 40], pmn[a:a + 40] = path[..., -1], path.max(2), path.min(2)
    c = 10000.0 + np.cumsum(tot, axis=1); o = np.concatenate([np.full((ns, 1), 10000.0), c[:, :-1]], axis=1)
    h, l = o + np.maximum(pmx, 0), o + np.minimum(pmn, 0); nan = np.isnan(rg)
    return [np.where(nan, np.nan, x) for x in (o, h, l, c)]


# ------------------------------------------------------------------ T1: the bracket
def tick_reading(W):
    return W['SZ']                                                       # t_std_zc of minute i-1, known at i


def own_reading(W):
    """NQ's own last-5-minute high-low range as a same-clock z (breadth_features.same_clock_z: prior 20 sessions, >= 10 present), known at i."""
    rng5 = pd.DataFrame((W['H']).T).rolling(5, min_periods=5).max().T.to_numpy() - pd.DataFrame(W['L'].T).rolling(5, min_periods=5).min().T.to_numpy()
    ns = len(W['dates']); df = pd.DataFrame({'trade_date': np.repeat(W['dates'].to_numpy(), NB), 'clock': np.tile(np.arange(NB) + G0, ns), 'r': rng5.ravel()}).dropna()
    z = BF.same_clock_z(df, 'r'); out = np.full((ns, NB), np.nan)
    out[np.searchsorted(W['dates'].to_numpy(), df.trade_date.to_numpy()), df.clock.to_numpy() - G0] = z
    res = np.full((ns, NB), np.nan); res[:, 1:] = out[:, :-1]            # the z of minute i-1 is known at decision i
    return res


def triggers(v, W, thr):
    """First minute the reading is >= thr from below (previous minute finite and < thr), at most one per GAP minutes per session, decisions
    10:00-15:30 with ADR20 and the whole HOLD1-bar window inside the cash session (calendar only)."""
    with np.errstate(invalid='ignore'):
        m = (v[:, T1_LO:T1_HI + 1] >= thr) & (v[:, T1_LO - 1:T1_HI] < thr)
    out = []
    for s in np.flatnonzero(m.any(1)):
        if not np.isfinite(W['adr'][s]):
            continue
        last = -10 ** 9
        for i in np.flatnonzero(m[s]) + T1_LO:
            if i + HOLD1 > W['cl'][s] or i - last < GAP:
                continue
            out.append((s, i)); last = i
    return out


def match_threshold(v, W, target):
    """OUTCOME-BLIND: the threshold (a value of the reading itself) whose trigger count is closest to `target`. The count is not monotone at very low
    thresholds (a cross needs the previous minute below), so the search runs only on the falling side, above the threshold where the count peaks."""
    x = v[:, T1_LO - 1:T1_HI + 1]; vals = np.unique(x[np.isfinite(x)]); grid = np.unique(np.linspace(0, len(vals) - 1, 80).astype(int))
    pk = grid[int(np.argmax([len(triggers(v, W, vals[g])) for g in grid]))]; lo, hi = int(pk), len(vals) - 1
    while lo < hi:                                                       # smallest threshold on the falling side with count <= target
        mid = (lo + hi) // 2
        if len(triggers(v, W, vals[mid])) <= target:
            hi = mid
        else:
            lo = mid + 1
    best = min((max(lo - 1, int(pk)), lo), key=lambda q: abs(len(triggers(v, W, vals[q])) - target))
    return float(vals[best]), len(triggers(v, W, vals[best]))


def bracket(W, s, i, slip):
    """Decision after bar i-1 closes, C = that close. Buy stop C+k / sell stop C-k from bar i for HOLD1 bars; the first side traded fills at its
    level + slip against; the other level is the stop (fill = stop -/+ slip, or the bar's open if it opens beyond it; cv-030); both inside the
    first bar = entry then stop-out; exit at the close of bar i+HOLD1-1. Returns (kind, side, entry, exit, points) or a skip reason."""
    O, H, L, C = W['O'][s], W['H'][s], W['L'][s], W['C'][s]; k = K_ADR * W['adr'][s]; c0 = C[i - 1]
    if not np.all(np.isfinite([c0] + [x for j in range(i, i + HOLD1) for x in (O[j], H[j], L[j], C[j])])):
        return ('missing_bar', 0, np.nan, np.nan, np.nan, False)
    up, dn = c0 + k, c0 - k
    for j in range(i, i + HOLD1):
        hu, hd = H[j] >= up, L[j] <= dn
        if hu or hd:
            break
    else:
        return ('nofill', 0, np.nan, np.nan, np.nan, False)
    if hu and hd:
        return ('both', 0, np.nan, np.nan, -(2 * k + 2 * slip), False)
    side = 1 if hu else -1; entry = up + slip if hu else dn - slip; stop = dn if hu else up; gap_entry = bool(O[j] > up if hu else O[j] < dn)
    ex, kind = C[i + HOLD1 - 1], 'timed'
    for q in range(j + 1, i + HOLD1):
        if side > 0 and L[q] <= stop:
            ex, kind = min(O[q], stop - slip), 'stopped'; break
        if side < 0 and H[q] >= stop:
            ex, kind = max(O[q], stop + slip), 'stopped'; break
    return (kind, side, entry, ex, side * (ex - entry), gap_entry)


def t1_triggers(W):
    """OUTCOME-BLIND: TICK triggers (t_std_zc >= 2 from below) and the NQ-own range-z triggers at the threshold matching the TICK count."""
    tt = triggers(tick_reading(W), W, TRIG_Z); vo = own_reading(W); thr, n_own = match_threshold(vo, W, len(tt))
    return tt, triggers(vo, W, thr), thr, vo


def t1_fills(W, trig, slip, cost):
    rows = [(s, i) + bracket(W, s, i, slip) for s, i in trig]
    D = pd.DataFrame(rows, columns=['s', 'i', 'kind', 'side', 'entry', 'exit', 'pts', 'gap_entry'])
    D['net'] = D.pts * USD_PT - cost
    return D


def sess_p(D, col='net'):
    """Sessions as the unit: per-session mean, Newey-West lag 5 (validate.hac_mean_test), one-sided for mean > 0."""
    g = D.groupby('s')[col].mean().to_numpy()
    if len(g) < 30:
        return dict(p=1.0, t=None, sessions=len(g))
    r = V.hac_mean_test(g, lag=5); return dict(p=float(r['p_one']), t=float(r['t']), sessions=len(g))


def boot_diff(Da, Db, ns, reps, seed=7):
    """Session block bootstrap of mean(Da.net) - mean(Db.net) (a/b = TICK / NQ-own arms): resample all sessions with replacement; one-sided p = share of draws <= 0."""
    f = lambda D: tuple(np.bincount(D.s.to_numpy(int), weights=w, minlength=ns) for w in (D.net.to_numpy(float), np.ones(len(D))))
    sa, na, sb, nb_ = *f(Da), *f(Db); idx = np.random.default_rng(seed).integers(0, ns, (reps, ns))
    with np.errstate(invalid='ignore', divide='ignore'):
        d = sa[idx].sum(1) / na[idx].sum(1) - sb[idx].sum(1) / nb_[idx].sum(1)
    d = d[np.isfinite(d)]
    return dict(diff=float(Da.net.mean() - Db.net.mean()), p=float(((d <= 0).sum() + 1) / (len(d) + 1)), ci90=[float(np.quantile(d, .05)), float(np.quantile(d, .95))])


def summarize(D, W, col='net'):
    if len(D) == 0:
        return dict(n=0)
    p = sess_p(D, col); yr = pd.Series(W['year'][D.s.to_numpy(int)], index=D.index)
    return dict(n=int(len(D)), sessions=p['sessions'], net_per_trade=round(float(D[col].mean()), 2), median=round(float(D[col].median()), 2), winners_pct=round(float((D[col] > 0).mean() * 100), 1),
                p_one=round(p['p'], 4), t=None if p['t'] is None else round(p['t'], 2), by_year={int(y): dict(n=int(len(g)), net_per_trade=round(float(g.mean()), 2)) for y, g in D[col].groupby(yr)})


def t1_score(W, tt, to, slip, cost, reps):
    dt, do = t1_fills(W, tt, slip, cost), t1_fills(W, to, slip, cost); ft, fo = dt[dt.kind.isin(['both', 'stopped', 'timed'])], do[do.kind.isin(['both', 'stopped', 'timed'])]
    a, b = sess_p(ft), boot_diff(ft, fo, len(W['dates']), reps) if len(ft) and len(fo) else dict(diff=np.nan, p=1.0, ci90=None)
    return dict(tick_fills=ft, own_fills=fo, tick_all=dt, own_all=do, p_bracket=a['p'], p_diff=b['p'], p_t1=max(a['p'], b['p']), diff=b)


# ------------------------------------------------------------------ T2: the TICK 'reward'
def roll(a, w):
    cs = np.cumsum(a, axis=1); r = cs.copy(); r[:, w:] -= cs[:, :-w]; return r


def t2_residuals(W, Xg):
    """At each decision point i in T2_DEC: beta = OLS slope (with intercept) of y = NQ 1-min close-to-close change / ADR20 on x = TICK minute mean over the
    previous BETA_WIN one-minute pairs known at i (pairs inside the session only; the session's first pair is that bar's close - open); expected = beta x
    (sum of x over the last 15 pairs); resid = the 15-pair y sum - expected. Returns resid (ns, len(T2_DEC)) and a reason code (0 ok, 1 no ADR, 2 <45 pairs, 3 last 15 incomplete)."""
    C, O, adr = W['C'], W['O'], W['adr'][:, None]; Y = np.full(C.shape, np.nan)
    Y[:, 2:] = (C[:, 1:-1] - C[:, :-2]) / adr; Y[:, 1] = (C[:, 0] - O[:, 0]) / adr[:, 0]       # the pair known at i is bar i-1's change and breadth row i-1
    v = np.isfinite(Y) & np.isfinite(Xg); x, y = np.where(v, Xg, 0.0), np.where(v, Y, 0.0)
    n, sx, sy, sxx, sxy = (roll(a, BETA_WIN) for a in (v.astype(float), x, y, x * x, x * y)); n15, x15, y15 = (roll(a, X15) for a in (v.astype(float), x, y))
    with np.errstate(invalid='ignore', divide='ignore'):
        den = n * sxx - sx ** 2; beta = np.where(den > 1e-12, (n * sxy - sx * sy) / den, np.nan); res = y15 - beta * x15
    res, n_, n15_ = res[:, T2_DEC], n[:, T2_DEC], n15[:, T2_DEC]; why = np.zeros(res.shape, int)
    why[n15_ < X15] = 3; why[(n_ < BETA_MIN) | ~np.isfinite(beta[:, T2_DEC])] = 2; why[~np.isfinite(W['adr'])[:, None].repeat(len(T2_DEC), 1)] = 1
    res = np.where(why == 0, res, np.nan)
    return res, why


def t2_z(res, why):
    """z = resid / sd of resid over the previous HIST_MAX decision points (chronological across sessions, expanding until HIST_MIN exist, else skip, code 4)."""
    flat = res.ravel(); ok = np.flatnonzero(np.isfinite(flat)); r = flat[ok]; cs1, cs2 = np.concatenate([[0], np.cumsum(r)]), np.concatenate([[0], np.cumsum(r * r)])
    k = np.arange(len(r)); m = np.minimum(k, HIST_MAX); a = k - m
    with np.errstate(invalid='ignore', divide='ignore'):
        sd = np.sqrt(np.maximum((cs2[k] - cs2[a] - (cs1[k] - cs1[a]) ** 2 / m) / (m - 1), 0)); z = np.where(m >= HIST_MIN, r / sd, np.nan)
    out = np.full(flat.shape, np.nan); out[ok] = z; out = out.reshape(res.shape); why = why.copy(); why[np.isfinite(res) & ~np.isfinite(out)] = 4
    return out, why


def t2_score(W, z, why, slip_cost, label_reason=True):
    """|z| >= ZCUT -> direction sign(z); entry = open of bar i, exit = close of bar i+HOLD2-1; calendar: the window must end inside the cash session."""
    ss, jj = np.nonzero(np.isfinite(z) & (np.abs(z) >= ZCUT)); ii = T2_DEC[jj]; reasons = {}
    cal = ii + HOLD2 <= W['cl'][ss]; reasons['exit_beyond_session_close'] = int((~cal).sum()); ss, ii, jj = ss[cal], ii[cal], jj[cal]
    en, ex = W['O'][ss, ii], W['C'][ss, ii + HOLD2 - 1]; good = np.isfinite(en) & np.isfinite(ex); reasons['missing_bar'] = int((~good).sum())
    ss, ii, jj, en, ex = ss[good], ii[good], jj[good], en[good], ex[good]; d = np.sign(z[ss, jj])
    D = pd.DataFrame(dict(s=ss, i=ii, dirn=d, z=z[ss, jj], entry=en, exit=ex, pts=d * (ex - en)))
    D['net'] = D.pts * USD_PT - slip_cost; return D, reasons


def t2_run(W, Xg, cost):
    res, why = t2_residuals(W, Xg); z, why = t2_z(res, why); D, r = t2_score(W, z, why, cost)
    return D, dict(r, decision_points=int(why.size), no_adr20=int((why == 1).sum()), beta_pairs_below_45=int((why == 2).sum()), last15_incomplete=int((why == 3).sum()),
                   history_below_100=int((why == 4).sum()), scored_z=int(np.isfinite(z).sum()), abs_z_ge_1=int((np.isfinite(z) & (np.abs(z) >= ZCUT)).sum()), trades=len(D)), z


def crude_run(W, cost):
    z = np.where(np.isfinite(W['adr'])[:, None], W['DK'][:, T2_DEC], np.nan); D, r = t2_score(W, z, None, cost)
    return D, dict(r, decision_points=int(z.size), reading_missing_or_no_adr=int((~np.isfinite(z)).sum()), abs_d_ge_1=int((np.isfinite(z) & (np.abs(z) >= ZCUT)).sum()), trades=len(D))


def placebo_x(W, rng):
    """x taken from a different random session at the same clock minute (one donor session per session, never itself)."""
    ns = len(W['dates']); don = rng.integers(0, ns - 1, ns); don = don + (don >= np.arange(ns)); return W['XT'][don]


# ------------------------------------------------------------------ stages
def jd(o):
    return o.item() if hasattr(o, 'item') else (o.tolist() if hasattr(o, 'tolist') else str(o))


def dry():
    """OUTCOME-BLIND: counts only. No bar after a decision is read (the T2 residual uses bars before the decision; triggers use the reading at the decision)."""
    W = load_world(); ns = len(W['dates']); has = np.isfinite(W['adr'])
    tt, to, thr, vo = t1_triggers(W); yrs = lambda L: {int(y): int(c) for y, c in pd.Series(W['year'][[s for s, _ in L]]).value_counts().sort_index().items()}
    res, why = t2_residuals(W, W['XT']); z, why = t2_z(res, why); D_, r2, _ = t2_run(W, W['XT'], COST); _, rc = crude_run(W, COST)
    out = dict(window=[str(W['dates'].min().date()), str(W['dates'].max().date())], sessions=ns, sessions_with_adr20=int(has.sum()),
               T1=dict(tick_triggers=len(tt), tick_sessions=len({s for s, _ in tt}), tick_by_year=yrs(tt), own_threshold_z=thr, own_triggers=len(to), own_sessions=len({s for s, _ in to}),
                       own_by_year=yrs(to), count_difference=len(to) - len(tt)),
               T2=dict(r2, decision_points_valid_session=int(has.sum() * len(T2_DEC)), by_clock_valid_resid={f'{(G0 + int(i)) // 60}:{(G0 + int(i)) % 60:02d}': int(np.isfinite(res[:, j]).sum()) for j, i in enumerate(T2_DEC)},
                       long_share=float((D_.dirn > 0).mean())), crude=rc)
    print(json.dumps(out, indent=1, default=jd))


def selftest():
    W = load_world(); R = []
    for sd in range(SEEDS):
        rng = np.random.default_rng(1000 + sd); Wf = with_prices(W, *fake_prices(W, rng)); tt, to, thr, _ = t1_triggers(Wf)
        a = t1_score(Wf, tt, to, TICK, 0.0, 2000); nt, no = a['tick_fills'], a['own_fills']; p0 = t1_fills(Wf, tt, 0.0, 0.0); p0 = p0[p0.kind.isin(['both', 'stopped', 'timed'])]
        D2, _, _ = t2_run(Wf, W['XT'], 0.0); Dp, _, _ = t2_run(Wf, placebo_x(W, rng), 0.0)
        R.append(dict(seed=sd, tick_trig=len(tt), own_trig=len(to), p_bracket=a['p_bracket'], p_diff=a['p_diff'], p_t1=a['p_t1'], slip0_no_cost_tick=p0.net.mean(), slip_no_cost_tick=nt.net.mean(), slip_no_cost_own=no.net.mean(), p_t2=sess_p(D2)['p'], t2_price_only=D2.net.mean(), t2_net=D2.net.mean() - COST, t2_n=len(D2),
                      p_placebo=sess_p(Dp)['p'], placebo_price_only=Dp.net.mean()))
        print(f"seed {sd}: " + ' '.join(f'{k}={v:.3f}' if isinstance(v, float) else f'{k}={v}' for k, v in R[-1].items() if k != 'seed'), flush=True)
    T = pd.DataFrame(R); share = {k: int((T[k] <= 0.05).sum()) for k in ('p_bracket', 'p_diff', 'p_t1', 'p_t2', 'p_placebo')}
    T['net_tick'], T['net_own'] = T.slip_no_cost_tick - COST, T.slip_no_cost_own - COST; means = {k: round(float(T[k].mean()), 3) for k in ('slip0_no_cost_tick', 'slip_no_cost_tick', 'slip_no_cost_own', 'net_tick', 'net_own', 't2_price_only', 't2_net', 'placebo_price_only')}
    print(json.dumps(dict(seeds=SEEDS, seeds_with_p_le_0_05_of_40=share, mean_dollars_per_trade=means), indent=1))
    T.to_csv(os.path.join(OUTD, 'selftest_fake_tape.csv'), index=False)


def run():
    path = os.path.join(OUTD, 'result.json')
    if os.path.exists(path):
        sys.exit('the one look is spent: result.json exists')
    look = log_look(2, 'row 425 TICK bracket + reward', '2016-10-03..2020-12-31 cash 10:00-15:30 NQ')        # BEFORE any outcome is read (hr-023)
    W = load_world(); dts = W['dates']; res = dict(look=look, window=[str(dts.min().date()), str(dts.max().date())]); assert dts.max() <= W1
    tt, to, thr, _ = t1_triggers(W); S = t1_score(W, tt, to, TICK, COST, BOOT); ft, fo = S['tick_fills'], S['own_fills']
    D2, r2, z = t2_run(W, W['XT'], COST); p2 = sess_p(D2); ho = V.holm([S['p_t1'], p2['p']])
    res['T1'] = dict(tick_triggers=len(tt), own_triggers=len(to), own_threshold_z=thr, tick=summarize(ft, W), own=summarize(fo, W),
                     tick_kinds=S['tick_all'].kind.value_counts().to_dict(), own_kinds=S['own_all'].kind.value_counts().to_dict(), tick_entry_gap_open=int(ft.gap_entry.sum()),
                     p_bracket=S['p_bracket'], diff_tick_minus_own=S['diff'], p_diff=S['p_diff'], p_t1_larger=S['p_t1'], holm_p=float(ho[0]))
    res['T2'] = dict(summary=summarize(D2, W), skips=r2, p_one=p2['p'], holm_p=float(ho[1]), noon_split={k: summarize(D2[m], W) for k, m in (('10:00-11:59', D2.i < NOON), ('12:00-15:15', D2.i >= NOON))})
    Pd, _, _ = t2_run(W, placebo_x(W, np.random.default_rng(11)), COST); Dc, rc = crude_run(W, COST)
    res['T2_placebo_other_session_x'] = summarize(Pd, W); res['descriptive_crude_d_nq15_minus_tick15'] = dict(summary=summarize(Dc, W), skips=rc, noon_split={k: summarize(Dc[m], W) for k, m in (('10:00-11:59', Dc.i < NOON), ('12:00-15:15', Dc.i >= NOON))})
    for name, D in (('t1_tick', S['tick_all']), ('t1_own', S['own_all']), ('t2', D2), ('t2_placebo', Pd), ('t2_crude', Dc)):
        D.assign(date=dts[D.s.to_numpy(int)]).to_parquet(os.path.join(OUTD, f'trades_{name}.parquet'), index=False)
    json.dump(res, open(path, 'w'), indent=1, default=jd); print(json.dumps(res, indent=1, default=jd))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'dry':
        dry()
    elif stage == 'selftest':
        selftest()
    elif stage == 'run':
        run()
    else:
        sys.exit('usage: tick_bracket_reward.py dry | selftest | run')
