"""Trend or fade, chosen by the regime (prereg docs/REGIME_SWITCH_PREREG_20261203.md; family regime_switch_20261203; register row 276).
User 2026-12-03 "Go 1" after Narang (Inside the Black Box: trend and reversion take turns; conditional blending, Exhibit 3.9) and Halls-Moore
(Successful Algorithmic Trading ch. 10: measure trending vs mean-reverting with the Hurst exponent / variance ratio). Bucket PROP (MNQ traded,
flat by the close; MES replication).
Decision points = the stat model's own RTH events (events_<ROOT>: a CUSUM move fired; d = cusum_side = the move's direction), 09:35-13:59 ET,
so the 120-minute hold ends by 15:59. Two regime readings, both known at the decision:
  E (expansion) = the T5A walk-forward out-of-sample 2-hour size forecast (pred_model, log range / ADR20) vs the median of the previous 250
      forecasts in the same 30-minute clock bucket (high = above);
  P (persistence) = variance ratio VR(6) of 5-minute RTH returns over the last 5 completed sessions plus today up to the decision, vs the
      median of the previous 250 VR readings in the same clock bucket (high = above).
Switch (fixed before any look; the book's 'act only when both agree'): s = +1 (TREND: go with d) when E high AND P high; s = -1 (FADE: against
d) when E low AND P low; else no trade. Trade: entry = close of the bar before the decision, exit = close 120 minutes later (same contract).
x = (s d (exit - entry) - cost) / ADR20; cost = Lucid MNQ fee 2 x $0.50 + 1 tick per side, in points.
ONE stage here: 2019-12-16..2025-05-16 (the forecasts start 2019-12; there is no vault). PASS: NQ day-mean x stationary bootstrap one-sided
p <= 0.05 (mean block 5 days) AND rotation placebo p <= 0.05 (s rotated over the events in time, all offsets) AND ES mean x > 0.
Then the sealed year (+ 2026-06-15..11-30, unread) only on the user's explicit go. --counts (outcome-blind) | --selftest | --run --user-go."""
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
import f2_pre_fomc as F2  # noqa: E402  (load_minutes: sealed-year assertion; summ; sha)
import validate as V  # noqa: E402

FAMILY = 'regime_switch_20261203'
PREREG = 'docs/REGIME_SWITCH_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'regswitch')
SM = os.path.join(ROOT, 'scratch', 'stat_model')
ET = 'America/New_York'
STAGE = ('2019-12-16', '2025-05-16')
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
DEC0, DEC1 = 9 * 60 + 35, 14 * 60          # decision minute-of-day window [09:35, 14:00)
HOLD = 120
RTH_MARKS = np.arange(9 * 60 + 34, 16 * 60, 5)   # 5-minute marks: closes of the bars starting 09:34, 09:39, ..., 15:59
Q = 6                                       # VR(6): 30-minute vs 5-minute variance
LOOKBACK_SESS = 5
REF_N, REF_MIN = 250, 100                   # rolling median reference: previous 250 readings in the same clock bucket (>= 100)
BLOCK = 5
N_PLACEBO, SEED = 10000, 276_001
SLIP_TICKS = 1.0


def vr_from(sessions_r):
    """Lo-MacKinlay style uncentred VR(Q) over a list of per-session 5-minute return arrays (Q-sums never cross a session)."""
    n1 = s1 = nq = sq = 0.0
    for r in sessions_r:
        if len(r) == 0:
            continue
        s1 += float(np.sum(r * r)); n1 += len(r)
        if len(r) >= Q:
            c = np.convolve(r, np.ones(Q), 'valid'); sq += float(np.sum(c * c)); nq += len(c)
    if n1 < 60 or nq < 20 or s1 <= 0:
        return np.nan
    return (sq / nq) / (Q * s1 / n1)


def minute_grid(root, a, b):
    """Per ET date: close and contract by minute-of-day (bars stamped at their start; F2.load_minutes asserts the sealed year never loads)."""
    M = F2.load_minutes(root, a, b)
    dates = pd.DatetimeIndex(sorted(M['d'].unique()))
    pos = {d: i for i, d in enumerate(dates)}
    C = np.full((len(dates), 1440), np.nan); K = np.full((len(dates), 1440), '', dtype=object)
    i = M['d'].map(pos).to_numpy(); m = M['mod'].to_numpy()
    C[i, m] = M['close'].to_numpy(float); K[i, m] = M['contract'].to_numpy()
    return dates, pos, C, K


def session_r5(C, K, i, upto=None):
    """5-minute log returns of RTH session row i from the 5-minute marks (only marks <= upto minute, if given; same contract pairs only)."""
    mk = RTH_MARKS if upto is None else RTH_MARKS[RTH_MARKS <= upto]
    if len(mk) < 2:
        return np.empty(0)
    p = C[i, mk]; k = K[i, mk]
    ok = np.isfinite(p[1:]) & np.isfinite(p[:-1]) & (k[1:] == k[:-1])
    r = np.log(p[1:] / p[:-1])
    return r[ok]


def load_events(root, with_pred=True, upto=STAGE[1]):
    P = pd.read_parquet(os.path.join(SM, 'v3', f't5a_preds_{root}.parquet'), columns=['eid', 'trade_date', 'session', 'pred_model'])
    P['trade_date'] = pd.to_datetime(P['trade_date'])
    P = P[~((P.trade_date >= SEALED[0]) & (P.trade_date <= SEALED[1]))]
    P = P[P.trade_date <= pd.Timestamp(upto)].copy()                       # default STAGE end: 2026-06-15.. unread (row 277 confirm passes upto)
    assert not ((P.trade_date >= SEALED[0]) & (P.trade_date <= SEALED[1])).any()
    Ev = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'), columns=['decision_ts', 'cusum_side', 'adr20', 'contract'])
    for c in ('decision_ts', 'cusum_side', 'adr20', 'contract'):
        P[c] = Ev[c].reindex(P.eid).to_numpy()
    P = P[P.decision_ts.notna() & np.isfinite(P.pred_model)].copy()
    t = pd.DatetimeIndex(P.decision_ts).tz_convert(ET)
    P['et_date'] = t.tz_localize(None).normalize(); P['mod'] = t.hour * 60 + t.minute
    P['bucket'] = (P['mod'] // 30) * 30
    return P.sort_values('decision_ts').reset_index(drop=True)


def rolling_ref(v, bucket, order):
    """Median of the previous REF_N values in the same clock bucket (strictly before; >= REF_MIN), in time order."""
    s = pd.Series(np.asarray(v, float), index=order)
    out = pd.Series(np.nan, index=order)
    for b, g in s.groupby(np.asarray(bucket)):
        out.loc[g.index] = g.shift(1).rolling(REF_N, min_periods=REF_MIN).median().to_numpy()
    return out.to_numpy()


def build(root, counts_only=False):
    """All RTH events (whole T5A span before the stage end, for the rolling references), with E, P, s, d, entry / exit prices."""
    P = load_events(root)
    rth = (P['mod'] >= 9 * 60 + 30) & (P['mod'] < 16 * 60)
    P = P[rth].reset_index(drop=True)
    a = (P.et_date.min() - pd.Timedelta(days=15)).strftime('%Y-%m-%d'); b = STAGE[1]
    P = vr_prices(P, root, a, b)
    return finish(P, counts_only, root)


def vr_prices(P, root, a, b):
    """VR(6) reading and entry / exit prices for each RTH event of P, from the minute grid loaded for [a - 15 d, b] (shared with
    regime_confirm.py, which calls it once per side of the sealed year)."""
    P = P.copy()
    dates, pos, C, K = minute_grid(root, a, b)
    # completed-session r5 cache (rows with RTH bars only)
    has_rth = np.isfinite(C[:, RTH_MARKS]).sum(axis=1) >= 40
    full = {i: session_r5(C, K, i) for i in np.where(has_rth)[0]}
    vr, ent, ext, ok = [], [], [], []
    for e in P.itertuples():
        i = pos.get(e.et_date)
        if i is None:
            vr.append(np.nan); ent.append(np.nan); ext.append(np.nan); ok.append(False); continue
        prev = [j for j in range(i - 1, max(-1, i - 15), -1) if has_rth[j]][:LOOKBACK_SESS]
        today = session_r5(C, K, i, upto=e.mod - 1)
        vr.append(vr_from([full[j] for j in prev] + [today]) if len(prev) == LOOKBACK_SESS else np.nan)
        m0, m1 = e.mod - 1, e.mod - 1 + HOLD
        p0 = C[i, m0] if m0 >= 0 else np.nan; p1 = C[i, m1] if m1 < 1440 else np.nan
        good = bool(np.isfinite(p0) and np.isfinite(p1) and K[i, m0] == K[i, m1])
        ent.append(p0); ext.append(p1); ok.append(good)
    P['vr'] = vr; P['px_in'] = ent; P['px_out'] = ext; P['eligible'] = ok
    return P


def finish(P, counts_only, root, window=STAGE):
    """Rolling references (time order over all rows of P), E / P flags, the switch s, d, and the in-stage mask for `window`."""
    P = P.sort_values('decision_ts', kind='stable').reset_index(drop=True)
    order = np.arange(len(P))
    P['E_ref'] = rolling_ref(P.pred_model, P.bucket, order)
    P['P_ref'] = rolling_ref(P.vr, P.bucket, order)
    P['E_hi'] = np.where(P.E_ref.notna(), P.pred_model > P.E_ref, np.nan)
    P['P_hi'] = np.where(P.P_ref.notna() & P.vr.notna(), P.vr > P.P_ref, np.nan)
    P['s'] = np.where((P.E_hi == 1) & (P.P_hi == 1), 1, np.where((P.E_hi == 0) & (P.P_hi == 0), -1, 0)).astype(int)
    P['d'] = P.cusum_side.astype(int)
    P['in_stage'] = (P.trade_date >= pd.Timestamp(window[0])) & (P.trade_date <= pd.Timestamp(window[1])) \
        & (P['mod'] >= DEC0) & (P['mod'] < DEC1) & P.eligible & P.adr20.notna() & (P.adr20 > 0)
    if counts_only:
        return P
    return add_outcomes(P, root)


def add_outcomes(P, root):
    P = P.copy()
    usd, tick, fee = E.instrument(root, 'PROP')
    cost = fee / usd + 2 * SLIP_TICKS * tick                     # points per round trip
    P['g'] = P.d * (P.px_out - P.px_in) / P.adr20                # with-the-move result, ADR20 units (gross)
    P['cs'] = cost / P.adr20
    P['x'] = np.where(P.s != 0, P.s * P.g - P.cs, np.nan)
    P['usd'] = np.where(P.s != 0, P.s * P.d * (P.px_out - P.px_in) * usd - fee - 2 * SLIP_TICKS * tick * usd, np.nan)
    return P


def day_series(T, col='x'):
    t = T[T.in_stage & (T.s != 0)]
    return t.groupby('trade_date')[col].mean()


def placebo(T, n=N_PLACEBO, seed=SEED):
    """s rotated over the stage's events in time (all offsets; validate.circular_shift_placebo with min_shift=1, which is calibrated for a
    persistent signal, cf. row 275): statistic = mean over traded events of s g - |s| cs. Returns (real, draws)."""
    t = T[T.in_stage].sort_values('decision_ts')
    g = t.g.to_numpy(float); cs = t.cs.to_numpy(float); s = t.s.to_numpy(float)
    real = float((s @ g - np.abs(s) @ cs) / np.abs(s).sum())
    Pm = V.circular_shift_placebo(s, n=n, seed=seed, min_shift=1)
    return real, (Pm @ g - np.abs(Pm) @ cs) / np.abs(Pm).sum(axis=1)


def p_one(real, draws):
    return float((1 + np.sum(draws >= real)) / (len(draws) + 1))


def prop_form(T, root):
    """Reported PROP form: one MNQ position at a time; take the first traded event, hold 120 min, the next only after the exit."""
    usd, tick, fee = E.instrument(root, 'PROP')
    t = T[T.in_stage & (T.s != 0)].sort_values('decision_ts')
    out = []; busy_until = None
    for e in t.itertuples():
        if busy_until is not None and e.decision_ts < busy_until:
            continue
        out.append(e.usd); busy_until = e.decision_ts + pd.Timedelta(minutes=HOLD)
    u = pd.Series(out, dtype=float)
    return {'trades': int(len(u)), 'usd_per_trade': float(u.mean()), 'usd_total': float(u.sum()), 'win': float((u > 0).mean())}


def cells(T):
    """Reported: the four E x P cells, with-the-move result g (gross, ADR20) on every stage event."""
    t = T[T.in_stage & T.E_hi.notna() & T.P_hi.notna()]
    return {f'E{"hi" if a else "lo"}_P{"hi" if b else "lo"}': {'n_events': int(len(g)), 'n_days': int(g.trade_date.nunique()),
                                                              'mean_g_with_move': float(g.g.mean())}
            for (a, b), g in t.groupby([t.E_hi.astype(int), t.P_hi.astype(int)])}


def result_root(root, seed):
    T = build(root)
    dx = day_series(T)
    real, draws = placebo(T, seed=seed)
    st = T[T.in_stage]
    r = {'days': F2.summ(dx), 'p_boot_block5': V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=10000, seed=seed),
         'event_mean_x': real, 'placebo': {'median': float(np.median(draws)), 'p': p_one(real, draws)},
         'traded_events': int((st.s != 0).sum()), 'trend_events': int((st.s == 1).sum()), 'fade_events': int((st.s == -1).sum()),
         'always_trend_all_events_g': float(st.g.mean()), 'always_trend_on_traded_g': float(st[st.s != 0].g.mean()),
         'trend_side_x': float(st[st.s == 1].x.mean()), 'fade_side_x': float(st[st.s == -1].x.mean()),
         'cells': cells(T), 'prop_form_1_mnq' if root == 'NQ' else 'prop_form_1_mes': prop_form(T, root),
         'usd_per_traded_event': float(st[st.s != 0].usd.mean()),
         'by_year': {int(k): {'days': int(len(v)), 'mean_x': float(v.mean())} for k, v in dx.groupby(dx.index.year)},
         'E_only_switch_x': float((np.where(st.E_hi == 1, 1, np.where(st.E_hi == 0, -1, np.nan)) * st.g - st.cs).mean()),
         'P_only_switch_x': float((np.where(st.P_hi == 1, 1, np.where(st.P_hi == 0, -1, np.nan)) * st.g - st.cs).mean())}
    return T, r


def log_look(label, notes):
    lk = dict(family=FAMILY, dataWindow=f'{STAGE[0]}..{STAGE[1]} NQ+ES RTH stat-model events x T5A forecast + VR(6)', kind='EXPLORE', tests=1,
              label=label, script='scripts/quant/regime_switch.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(user_go):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, 'modern.json')
    if os.path.exists(out_p):
        sys.exit(f'already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    code = {p: F2.sha(p) for p in ('scripts/quant/regime_switch.py', 'scripts/quant/f2_pre_fomc.py', PREREG)}
    look = log_look('Regime switch: trend when T5A expansion AND VR persistence high, fade when both low; RTH stat-model events, 120-min hold, MNQ PROP',
                    {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'window': STAGE, 'code_sha256_16': code}
    T, res['NQ'] = result_root('NQ', SEED)
    T[T.in_stage].to_parquet(os.path.join(OUTD, 'modern_events_NQ.parquet'))
    _, res['ES_replication'] = result_root('ES', SEED + 7)
    nq = res['NQ']
    res['PASS'] = bool(nq['days'].get('mean', 0) > 0 and nq['p_boot_block5'] <= 0.05 and nq['placebo']['p'] <= 0.05
                       and res['ES_replication']['days'].get('mean', 0) > 0)
    dx = T[T.in_stage & (T.s != 0)].x.dropna().to_numpy(float)
    res['deflated_sharpe_reported'] = {'n1': V.deflated_sharpe(dx, 1), 'domain_looks': V.deflated_sharpe(dx, V.trial_count('nq_es_10y_2016_2025'))}
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        T = build(root, counts_only=True); st = T[T.in_stage]
        out[root] = {'stage_events': int(len(st)), 'stage_days': int(st.trade_date.nunique()), 'traded': int((st.s != 0).sum()),
                     'trend': int((st.s == 1).sum()), 'fade': int((st.s == -1).sum()), 'traded_days': int(st[st.s != 0].trade_date.nunique()),
                     'no_reference_yet': int(st.E_hi.isna().sum() + st.P_hi.isna().sum()),
                     'E_hi_share': float(st.E_hi.mean()), 'P_hi_share': float(st.P_hi.mean()),
                     'corr_E_P': float(st[['E_hi', 'P_hi']].astype(float).corr().iloc[0, 1]),
                     'events_per_traded_day_median': float(st[st.s != 0].groupby('trade_date').size().median()),
                     'first_stage_day': str(st.trade_date.min())[:10], 'vr_median': float(st.vr.median())}
    print(json.dumps(out, indent=1, default=str))
    return out


def _synthetic_g(st, rng, sigma_2h=0.20, eff=0.0):
    """Null-world with-the-move results on the REAL event structure: one random-walk minute path per day (events in a day share it, so their
    120-minute windows overlap as in the data), fat tails; g = d x (p[m-1+120] - p[m-1]) + eff x s (ADR20 units)."""
    days = st.trade_date.to_numpy(); u, inv = np.unique(days, return_inverse=True)
    sd = sigma_2h / np.sqrt(HOLD)
    steps = rng.standard_t(5, (len(u), 1440)) / np.sqrt(5 / 3) * sd
    path = np.cumsum(steps, axis=1)
    m0 = st['mod'].to_numpy() - 1
    mv = path[inv, m0 + HOLD] - path[inv, m0]
    return st.d.to_numpy() * mv + eff * st.s.to_numpy()


def selftest(power_reps=200):
    res = []
    rng = np.random.default_rng(3)
    rw = [rng.normal(0, 1, 77) for _ in range(6)]
    ar = []
    for phi, store in ((0.3, []), (-0.3, [])):
        for _ in range(6):
            e = rng.normal(0, 1, 77); r = np.zeros(77)
            for k in range(1, 77):
                r[k] = phi * r[k - 1] + e[k]
            store.append(r)
        ar.append(vr_from(store))
    big = vr_from([rng.normal(0, 1, 77) for _ in range(600)])
    res.append(('VR: random walk ~1 (600 sessions), AR(+0.3) > 1.2, AR(-0.3) < 0.8', abs(big - 1) < 0.05 and ar[0] > 1.2 and ar[1] < 0.8,
                {'rw_600': big, 'ar+': ar[0], 'ar-': ar[1], 'rw_6': vr_from(rw)}))
    # causality of the 5-minute returns: changing bars after the decision does not change today's returns used
    C = np.cumsum(rng.normal(0, 1, (3, 1440)), axis=1) + 1000; K = np.full((3, 1440), 'X', dtype=object)
    a = session_r5(C, K, 1, upto=640); C2 = C.copy(); C2[1, 641:] += 50.0; b = session_r5(C2, K, 1, upto=640)
    c = session_r5(C, K, 1, upto=640 - 1)
    res.append(('today\'s VR returns use marks <= decision - 1 only (bars after it changed: identical); roll pairs dropped',
                np.array_equal(a, b) and len(a) == len(RTH_MARKS[RTH_MARKS <= 640]) - 1 and len(c) <= len(a)
                and len(session_r5(C, np.where(np.arange(1440) < 600, 'A', 'B').astype(object)[None].repeat(3, 0), 1)) == len(RTH_MARKS) - 2, len(a)))
    # rolling reference: strictly prior values of the same bucket
    v = np.arange(400, dtype=float); bk = np.r_[np.zeros(200), np.ones(200)]
    ref = rolling_ref(v, bk, np.arange(400)); v2 = v.copy(); v2[300:] = -999; ref2 = rolling_ref(v2, bk, np.arange(400))
    ok_ref = (np.isnan(ref[99]) and ref[100] == np.median(v[:100]) and np.allclose(ref[:301], ref2[:301], equal_nan=True)
              and np.isnan(ref[299]) and ref[300] == np.median(v[200:300]) and ref[199] == np.median(v[:199][-250:]))
    res.append(('rolling median: previous 250 of the same bucket only, >= 100 (later values changed: earlier refs identical)', bool(ok_ref),
                {'ref100': ref[100], 'ref300': ref[300]}))
    # real data: entry / exit prices against raw bars; switch definition
    T = build('NQ', counts_only=True); st = T[T.in_stage].copy()
    e0 = st.iloc[len(st) // 2]
    M = F2.load_minutes('NQ', str(e0.et_date.date()), str(e0.et_date.date())); m = M[M.d == e0.et_date]
    raw_in = float(m[m['mod'] == e0['mod'] - 1].close.iloc[0]); raw_out = float(m[m['mod'] == e0['mod'] - 1 + HOLD].close.iloc[0])
    res.append(('entry = close of the bar before the decision, exit = 120 bars later (raw bars)', raw_in == e0.px_in and raw_out == e0.px_out,
                {'date': str(e0.et_date.date()), 'mod': int(e0['mod']), 'in': e0.px_in, 'out': e0.px_out}))
    sw = ((st.s == 1) == ((st.E_hi == 1) & (st.P_hi == 1))).all() and ((st.s == -1) == ((st.E_hi == 0) & (st.P_hi == 0))).all()
    res.append(('switch: trend only when both high, fade only when both low; decisions 09:35-13:59 and exits by 15:59',
                bool(sw and st['mod'].between(DEC0, DEC1 - 1).all() and (st['mod'] - 1 + HOLD).max() <= 959), None))
    fk = pd.DataFrame({'s': [1, -1, 0], 'd': [1, 1, -1], 'px_in': [20000.0] * 3, 'px_out': [20010.0, 20010.0, 19990.0], 'adr20': [200.0] * 3})
    fk = add_outcomes(fk, 'NQ')
    res.append(('x and $ by hand (Lucid MNQ: fee 2 x $0.50 + 1 tick per side = 1.0 pt)', abs(fk.x[0] - (10 - 1.0) / 200) < 1e-12
                and abs(fk.x[1] - (-10 - 1.0) / 200) < 1e-12 and abs(fk.usd[0] - 18.0) < 1e-9 and np.isnan(fk.x[2]), fk[['x', 'usd']].to_dict('list')))
    # calibration (null) and power on the real event structure
    st = st[st.E_hi.notna() & st.P_hi.notna()].copy(); st['cs'] = 1.0 / st.adr20
    pl, bt = [], []
    for s_ in range(300):
        st['g'] = _synthetic_g(st, rng); st['x'] = np.where(st.s != 0, st.s * st.g - st.cs, np.nan)
        real, dr = placebo(st.assign(in_stage=True), n=1000, seed=s_); pl.append(p_one(real, dr) <= 0.05)
        dx = st[st.s != 0].groupby('trade_date').x.mean() + st[st.s != 0].groupby('trade_date').cs.mean()   # cost added back: null mean 0
        bt.append(V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=1000, seed=s_) <= 0.05)
    res.append(('placebo calibrated on the null: p<=0.05 in <= 8% of 300', np.mean(pl) <= 0.08, float(np.mean(pl))))
    res.append(('day bootstrap calibrated on the null: <= 8% of 300', np.mean(bt) <= 0.08, float(np.mean(bt))))
    power = {}
    for eff in (0.03, 0.02, 0.015, 0.01):
        ok = 0
        for s_ in range(power_reps):
            st['g'] = _synthetic_g(st, rng, eff=eff)          # s x eff added to the with-the-move result: traded x gains eff
            st['x'] = np.where(st.s != 0, st.s * st.g - st.cs, np.nan)
            dx = st[st.s != 0].groupby('trade_date').x.mean()
            if not (dx.mean() > 0 and V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=500, seed=s_) <= 0.05):
                continue
            real, dr = placebo(st.assign(in_stage=True), n=500, seed=s_)
            ok += int(p_one(real, dr) <= 0.05)
        power[eff] = ok / power_reps
    res.append(('power reported (ADR20 per traded event, after the real Lucid cost)', True, power))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUTD, exist_ok=True)
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.counts:
        json.dump(counts(), open(os.path.join(OUTD, 'counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if not a.run:
        ap.error('give --run, --counts or --selftest')
    run(a.user_go)
