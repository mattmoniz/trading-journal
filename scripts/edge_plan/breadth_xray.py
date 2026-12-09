"""Breadth 'X-ray' at decision points (register row 406; prereg docs/BREADTH_XRAY_DECISION_POINTS_PREREG_20261209.md + Amendment 1 = J271).

Stage `count` (this file, v1): LABEL-FREE. Builds the E-BREAK and E-PUSH events and their breadth classes from NQ prices UP TO each event and the
breadth features (breadth_features.py v2, hr-022), counts them per year and class, and states power. Reads no price after an event; logs a
ledger look with tests = 0 (hr-023). Stage `run` is written only after the freeze.

Causality (cv-118): bar m (stamped at its start) closes the condition; entry = bar m+1 open; breadth row = asof_join at m+1 (row m).
Cut-offs: every percentile is SAME-CLOCK over the prior 20 sessions (min 10), shifted one session (Amendment 1 item 7; hr-003).
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_xray.py count
"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402

REPO = BF.REPO
OUTD = os.path.join(REPO, 'scratch', 'breadth', 'xray')
PREREG = 'docs/BREADTH_XRAY_DECISION_POINTS_PREREG_20261209.md'
FAMILY = 'breadth_xray_20261209'
BREAK_START, PUSH_START, STOP_BEFORE_CLOSE = 600, 630, 90     # 10:00 / 10:30; entries stop 90 min before the XNYS close
HELD_MIN = 30                                                   # the broken extreme is at least 30 min old
PUSH_ADR = 0.5
ALPHA_HOLM_MIN = 0.05 / 3


def sc_quant(F, col, q, win=20, minp=10):
    """Same-clock prior-session quantile of F[col] (pivot date x clock, rolling over sessions, shifted one session)."""
    pv = F.pivot_table(index='trade_date', columns='clock', values=col, aggfunc='first')
    r = pv.rolling(win, min_periods=minp).quantile(q).shift(1)
    s = r.stack().rename('_q').reset_index()
    return F[['trade_date', 'clock']].merge(s, on=['trade_date', 'clock'], how='left')['_q'].to_numpy()


def nq_raw(extra=()):
    """`extra`: more stitched columns (e.g. volume, bid_volume, ask_volume, trades) for callers that control for NQ's own flow."""
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'] + list(extra))
    et = st.index.tz_convert('America/New_York').tz_localize(None)
    st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute)
    st['trade_date'] = pd.to_datetime(st['trade_date'])
    return st[(st.trade_date >= BF.START) & (st.minute_et <= BF.END)]


def session_levels(raw):
    """Per trade date: overnight high / low (Globex bars of the same trade date before 09:30, same contract as the RTH open), yesterday's RTH
    high / low (NaN when yesterday's RTH contract differs: roll), and ADR20 (prior 20 sessions' RTH range, shifted one session)."""
    rth = BF.cash_rth(raw)
    rth = rth[rth.contract == rth.groupby('trade_date')['contract'].transform('first')]
    g = rth.groupby('trade_date')
    d = pd.DataFrame({'rth_hi': g['high'].max(), 'rth_lo': g['low'].min(), 'contract': g['contract'].first()})
    on = raw[(raw.clock < BF.RTH0) | (raw.clock >= 1080)]
    on = on.merge(d[['contract']].rename(columns={'contract': 'c0'}), left_on='trade_date', right_index=True)
    on = on[(on.contract == on.c0) & ~((on.clock >= BF.RTH0) & (on.clock < 1080))]
    og = on.groupby('trade_date')
    d['onh'], d['onl'] = og['high'].max(), og['low'].min()
    same = d['contract'].eq(d['contract'].shift())
    d['pdh'], d['pdl'] = d['rth_hi'].shift().where(same), d['rth_lo'].shift().where(same)
    d['adr20'] = (d.rth_hi - d.rth_lo).rolling(20, min_periods=10).mean().shift(1)
    return d


def nq_minutes(raw=None):
    st = nq_raw() if raw is None else raw
    st = BF.cash_rth(st)
    st = st[st.contract == st.groupby('trade_date')['contract'].transform('first')].copy()
    st['close_clock'] = st['trade_date'].map(BF.session_close_clock())
    return st.sort_values('minute_et').reset_index(drop=True)


def price_er30(c):
    s = pd.Series(c)
    return ((s - s.shift(30)).abs() / (s.diff().abs().rolling(30, min_periods=30).sum() + 1e-9)).to_numpy()


def break_events(st):
    """First close beyond a running RTH high / low that is >= HELD_MIN minutes old; uses bars <= m only."""
    out = []
    for td, g in st.groupby('trade_date', sort=True):
        h, l, c, k = g['high'].to_numpy(), g['low'].to_numpy(), g['close'].to_numpy(), g['clock'].to_numpy()
        last_ok = int(g['close_clock'].iloc[0]) - STOP_BEFORE_CLOSE
        hi, lo, t_hi, t_lo = h[0], l[0], k[0], k[0]
        for i in range(1, len(g) - 1):
            if BREAK_START <= k[i] < last_ok:
                if c[i] > hi and k[i] - t_hi >= HELD_MIN:
                    out.append((td, g['minute_et'].iloc[i], int(k[i]), 1, float(hi)))
                if c[i] < lo and k[i] - t_lo >= HELD_MIN:
                    out.append((td, g['minute_et'].iloc[i], int(k[i]), -1, float(lo)))
            if h[i] > hi:
                hi, t_hi = h[i], k[i]
            if l[i] < lo:
                lo, t_lo = l[i], k[i]
    return pd.DataFrame(out, columns=['trade_date', 'minute_et', 'clock', 'side', 'level']).assign(kind='HELD')


def level_events(st, L):
    """Amendment 2: first 1-minute close beyond PDH / PDL / ONH / ONL from 10:00; a level already exceeded before 10:00 is skipped."""
    out = []
    for td, g in st.groupby('trade_date', sort=True):
        if td not in L.index:
            continue
        lv = L.loc[td]
        h, l, c, k = g['high'].to_numpy(), g['low'].to_numpy(), g['close'].to_numpy(), g['clock'].to_numpy()
        last_ok = int(g['close_clock'].iloc[0]) - STOP_BEFORE_CLOSE
        pre = k < BREAK_START
        for name, side, kind in (('pdh', 1, 'PD'), ('pdl', -1, 'PD'), ('onh', 1, 'ON'), ('onl', -1, 'ON')):
            x = lv[name]
            if not np.isfinite(x):
                continue
            if (side == 1 and pre.any() and h[pre].max() > x) or (side == -1 and pre.any() and l[pre].min() < x):
                continue
            for i in range(len(g) - 1):
                if BREAK_START <= k[i] < last_ok and ((side == 1 and c[i] > x) or (side == -1 and c[i] < x)):
                    out.append((td, g['minute_et'].iloc[i], int(k[i]), side, float(x), kind))
                    break
    return pd.DataFrame(out, columns=['trade_date', 'minute_et', 'clock', 'side', 'level', 'kind'])


def all_breaks(st, L):
    """HELD + PD + ON; same-direction breaks within 5 minutes in one session = ONE event (the first), Amendment 2 item 2."""
    E = pd.concat([break_events(st), level_events(st, L)]).sort_values(['trade_date', 'side', 'minute_et']).reset_index(drop=True)
    keep, last = [], {}
    for r in E.itertuples():
        key = (r.trade_date, r.side)
        if key in last and (r.minute_et - last[key]) <= pd.Timedelta(minutes=5):
            keep.append(False)
            continue
        last[key] = r.minute_et
        keep.append(True)
    return E[keep].sort_values('minute_et').reset_index(drop=True)


def push_events(st, F):
    """First minute per session per side >= PUSH_START with |move since open| >= 0.5 ADR20, 60-min move in the same direction and the
    price ER30 above its same-clock prior-20-session median."""
    st = st.copy()
    st['er30p'] = st.groupby('trade_date')['close'].transform(lambda s: pd.Series(price_er30(s.to_numpy()), index=s.index))
    st['ret60'] = st.groupby('trade_date')['close'].transform(lambda s: s - s.shift(60))
    st['er30p_med'] = sc_quant(st, 'er30p', 0.5)
    m = st.merge(F[['minute_et', 'q_ret_open_adr']], on='minute_et', how='left')
    ok = (m.clock >= PUSH_START) & (m.clock < m.close_clock - STOP_BEFORE_CLOSE) & (m.q_ret_open_adr.abs() >= PUSH_ADR) & \
         (np.sign(m.ret60) == np.sign(m.q_ret_open_adr)) & (m.er30p > m.er30p_med)
    e = m[ok].assign(side=np.sign(m.loc[ok, 'q_ret_open_adr']).astype(int))
    e = e.sort_values('minute_et').groupby(['trade_date', 'side'], as_index=False).first()
    return e[['trade_date', 'minute_et', 'clock', 'side']]


def add_cutoffs(F):
    F = F.copy()
    for col, qs in {'t_cum_zc': (0.4, 0.6), 'd_nq_minus_niss': (0.2, 0.8), 't_er30': (0.5,)}.items():
        for q in qs:
            F[f'{col}_q{int(q * 100)}'] = sc_quant(F, col, q)
    for col in ('t_ext_hi_run15', 't_ext_lo_run15'):
        F[f'{col}_q90'] = sc_quant(F, col, 0.9)
    return F


def classify_breaks(E, F):
    return classify_break_rows(E, BF.asof_join(E['minute_et'] + pd.Timedelta(minutes=1), F))   # row m, known at m+1 (entry bar open)


def classify_break_rows(E, j):
    """Classes from breadth rows j aligned 1:1 with E (the real rows, or another session's rows for the placebo)."""
    E = E.reset_index(drop=True).copy()
    j = j.reset_index(drop=True)
    E['has_breadth'] = j['clock'].notna().to_numpy()
    up = E.side.to_numpy() == 1
    rp, tz, dv = j.n_rangepos.to_numpy(), j.t_cum_zc.to_numpy(), j.d_nq_minus_niss.to_numpy()
    hollow = np.where(up, (rp <= 0.5) | (dv > j.d_nq_minus_niss_q80), ((1 - rp) <= 0.5) | (dv < j.d_nq_minus_niss_q20))
    broad = np.where(up, (rp >= 0.8) & (tz >= j.t_cum_zc_q60), (rp <= 0.2) & (tz <= j.t_cum_zc_q40)) & ~hollow
    sweep = np.where(up, j.t_ext_hi_run15 > j.t_ext_hi_run15_q90, j.t_ext_lo_run15 > j.t_ext_lo_run15_q90)
    churn = np.where(up, j.r_last_zc >= 0, j.r_last_zc <= 0)
    E['cls'] = np.select([broad, hollow], ['BROAD', 'HOLLOW'], 'MIXED')
    E['climax'] = sweep & churn & ~broad
    E.loc[~E.has_breadth, ['cls']] = 'NO_BREADTH'
    E.loc[~E.has_breadth, 'climax'] = False
    return E


def classify_push(P, F):
    return classify_push_rows(P, BF.asof_join(P['minute_et'] + pd.Timedelta(minutes=1), F))


def classify_push_rows(P, j):
    P = P.reset_index(drop=True).copy()
    j = j.reset_index(drop=True)
    P['has_breadth'] = j['clock'].notna().to_numpy()
    against = np.sign(j.t_cum_slope15.to_numpy()) == -P.side.to_numpy()
    P['cls'] = np.where(against & (j.t_er30 < j.t_er30_q50), 'FUEL_GONE', 'FUEL_ON')
    P.loc[~P.has_breadth, 'cls'] = 'NO_BREADTH'
    return P


def mde_rate(n1, n2, p=0.45, alpha=ALPHA_HOLM_MIN, power=0.8):
    return float((norm.ppf(1 - alpha) + norm.ppf(power)) * np.sqrt(p * (1 - p) / max(n1, 1) + p * (1 - p) / max(n2, 1)))


def mde_mean(n1, n2, sd=0.40, alpha=ALPHA_HOLM_MIN, power=0.8):
    return float((norm.ppf(1 - alpha) + norm.ppf(power)) * sd * np.sqrt(1 / max(n1, 1) + 1 / max(n2, 1)))


def log_look(tests, label):
    payload = {'family': FAMILY, 'dataWindow': '2016-10-03..2025-05-16 NQ cash session, breadth v2', 'kind': 'EXPLORE', 'tests': tests,
               'label': label, 'script': 'scripts/edge_plan/breadth_xray.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def count():
    look = log_look(0, 'Breadth X-ray: label-free event count + power (no price after any event)')
    F = add_cutoffs(pd.read_parquet(BF.OUT))
    raw = nq_raw()
    st, L = nq_minutes(raw), session_levels(raw)
    E = classify_breaks(all_breaks(st, L), F)
    P = classify_push(push_events(st, F), F)
    os.makedirs(OUTD, exist_ok=True)
    E.to_parquet(os.path.join(OUTD, 'events_break.parquet'), index=False)
    P.to_parquet(os.path.join(OUTD, 'events_push.parquet'), index=False)
    yr = lambda d: pd.to_datetime(d.trade_date).dt.year
    ses = lambda d: int(d.trade_date.nunique())                     # sessions = the effective unit after collapsing (cv-025)
    Eb = E[E.has_breadth]
    nB, nH = ses(Eb[Eb.cls == 'BROAD']), ses(Eb[Eb.cls == 'HOLLOW'])
    nC, nO = ses(Eb[Eb.climax]), ses(Eb[~Eb.climax])
    Pb = P[P.has_breadth]
    nG, nN = ses(Pb[Pb.cls == 'FUEL_GONE']), ses(Pb[Pb.cls == 'FUEL_ON'])
    res = dict(look=look, sessions=int(st.trade_date.nunique()),
               breaks=dict(total=len(E), no_breadth_dropped=int((~E.has_breadth).sum()), by_class=Eb.cls.value_counts().to_dict(),
                           climax=int(Eb.climax.sum()), per_year=E.groupby(yr(E)).size().to_dict(),
                           by_class_year=Eb.groupby([yr(Eb), 'cls']).size().unstack(fill_value=0).to_dict(orient='index'),
                           up_share=float((Eb.side == 1).mean()), by_hour=Eb.groupby(Eb.clock // 60).size().to_dict(),
                           by_kind=Eb.kind.value_counts().to_dict()),
               pushes=dict(total=len(P), no_breadth_dropped=int((~P.has_breadth).sum()), by_class=Pb.cls.value_counts().to_dict(),
                           per_year=P.groupby(yr(P)).size().to_dict()),
               sessions_with=dict(BROAD=nB, HOLLOW=nH, CLIMAX=nC, NOT_CLIMAX=nO, FUEL_GONE=nG, FUEL_ON=nN),
               power=dict(note='80% power, one-sided Holm-minimum alpha 0.05/3; sessions as the unit; run-rate SD from p=0.45; moves SD 0.40 ADR20 assumed (Hydrogen J271)',
                          T1_run_rate_points=round(100 * mde_rate(nB, nH), 1), T2_adr20=round(mde_mean(nC, nO), 3), T3_adr20=round(mde_mean(nG, nN), 3)))
    json.dump(res, open(os.path.join(OUTD, 'count.json'), 'w'), indent=1, default=int)
    print(json.dumps(res, indent=1, default=int))



# ---------- stage run (after the freeze; ONE explore look, tests = 3) ----------
import hashlib  # noqa: E402

RUN_ADR, FAIL_ADR, BRACKET_MIN, MOVE_MIN = 0.25, 0.15, 90, 60
NBOOT, NPERM, BLOCK, SEED = 2000, 500, 5, 20261209
FREEZE_HASH_FILE = os.path.join(OUTD, 'freeze_hash.txt')


def doc_hash():
    return hashlib.sha256(open(os.path.join(REPO, PREREG), 'rb').read()).hexdigest()


def outcomes(E, st, L):
    """Entry = open of bar m+1. RUN: +0.25 ADR20 before -0.15 ADR20 within 90 bars (a bar touching both = FAIL, counted); move60 = close of
    bar m+60 minus entry, side-signed, in ADR20; pnl_pts = the bracket's exit (target / stop / close of bar m+90), side-signed."""
    by = {td: g.reset_index(drop=True) for td, g in st.groupby('trade_date')}
    rows = []
    for r in E.itertuples():
        g = by[r.trade_date]
        i = int(np.searchsorted(g.minute_et.values, np.datetime64(r.minute_et)))
        A = L.adr20.get(r.trade_date, np.nan)
        if i + 1 >= len(g) or not np.isfinite(A):
            rows.append((np.nan, np.nan, np.nan, False)); continue
        e = g.open.iloc[i + 1]; sd = r.side
        tgt, stp = e + sd * RUN_ADR * A, e - sd * FAIL_ADR * A
        run, tie, exitp = 0.0, False, None
        w = g.iloc[i + 1:i + 1 + BRACKET_MIN]
        for hh, ll in zip(w.high.values, w.low.values):
            hit_t = hh >= tgt if sd == 1 else ll <= tgt
            hit_s = ll <= stp if sd == 1 else hh >= stp
            if hit_t and hit_s:
                tie, exitp = True, stp; break
            if hit_s:
                exitp = stp; break
            if hit_t:
                run, exitp = 1.0, tgt; break
        if exitp is None:
            exitp = w.close.values[-1]
        j = min(i + MOVE_MIN, len(g) - 1)
        rows.append((run, sd * (g.close.iloc[j] - e) / A, sd * (exitp - e), tie))
    E = E.copy()
    E[['run', 'move60', 'pnl_pts', 'tie']] = pd.DataFrame(rows, index=E.index)
    return E


def sess(E, mask, col):
    """Session-collapsed outcome (cv-025): one value per session = mean of that session's events in the class."""
    return E[mask].groupby('trade_date')[col].mean()


def block_boot(a, b, sign, rng):
    """Day-block bootstrap of mean(a) - mean(b) over 5-session blocks (sessions of both classes resampled together). One-sided p for
    'diff has the stated sign' = share of resampled diffs on the wrong side of 0."""
    days = np.array(sorted(set(a.index) | set(b.index)))
    blocks = [days[k:k + BLOCK] for k in range(0, len(days), BLOCK)]
    obs = a.mean() - b.mean()
    diffs = np.empty(NBOOT)
    for t in range(NBOOT):
        pick = np.concatenate([blocks[x] for x in rng.integers(0, len(blocks), len(blocks))])
        cnt = pd.Series(pick).value_counts()
        wa, wb = cnt.reindex(a.index).fillna(0).to_numpy(), cnt.reindex(b.index).fillna(0).to_numpy()
        diffs[t] = (a.to_numpy() * wa).sum() / max(wa.sum(), 1) - (b.to_numpy() * wb).sum() / max(wb.sum(), 1)
    p = float((diffs * sign <= 0).mean())
    return float(obs), p, [float(np.quantile(diffs, 0.05)), float(np.quantile(diffs, 0.95))]


def stratified(E, m1, m2, col, cells):
    """Inverse-variance pooled class difference within NQ-state cells (cells with < 10 sessions per class dropped)."""
    num = den = 0.0; used = dropped = 0
    for c in np.unique(cells[~pd.isna(cells)]):
        a, b = sess(E, m1 & (cells == c), col), sess(E, m2 & (cells == c), col)
        if len(a) < 10 or len(b) < 10:
            dropped += 1; continue
        v = a.var() / len(a) + b.var() / len(b)
        num += (a.mean() - b.mean()) / v; den += 1 / v; used += 1
    if den == 0:
        return None, None, used, dropped
    d, se = num / den, np.sqrt(1 / den)
    return float(d), float(se), used, dropped


def state_cells(X, F, st):
    """Side-signed 15-min NQ move z above / below 0 (same-clock robust z: median ~0) x rv_60 tercile vs its same-clock prior-20 cut-offs."""
    st = st.copy()
    st['r1'] = st.groupby('trade_date')['close'].diff()
    st['rv60'] = st.groupby('trade_date')['r1'].transform(lambda s: s.rolling(60, min_periods=30).std())
    st['rv_q33'], st['rv_q67'] = sc_quant(st, 'rv60', 1 / 3), sc_quant(st, 'rv60', 2 / 3)
    m = X[['minute_et', 'side']].merge(st[['minute_et', 'rv60', 'rv_q33', 'rv_q67']], on='minute_et', how='left')
    j = BF.asof_join(X['minute_et'] + pd.Timedelta(minutes=1), F)
    mv = np.where(X.side.to_numpy() * j.q_ret15_zc.to_numpy() > 0, 1, 0)
    terc = np.select([m.rv60 <= m.rv_q33, m.rv60 <= m.rv_q67, m.rv60 > m.rv_q67], [0, 1, 2], -1)
    cells = np.where(np.isnan(j.q_ret15_zc.to_numpy()) | (terc < 0), np.nan, mv * 3 + terc).astype(float)
    return cells


def placebo(Xc, F, cls_fn, test_fn, rng):
    """Breadth from a DIFFERENT session at the same clock minute (sessions permuted within 20-session blocks), NPERM times."""
    days = np.array(sorted(F.trade_date.unique()))
    Fi = F.set_index(['trade_date', 'clock'])
    out = []
    for _ in range(NPERM):
        mp = {}
        for k in range(0, len(days), 20):
            blk = days[k:k + 20]
            mp.update(dict(zip(blk, rng.permutation(blk))))
        X = Xc.copy()
        md = X.trade_date.map(mp)
        rows = Fi.reindex(list(zip(md, X.clock))).reset_index()
        rows['minute_et'] = X.minute_et.values
        out.append(test_fn(cls_fn(X, rows)))
    return np.array(out, float)


def run(user_go):
    if not user_go:
        sys.exit('refusing: the run is the family ONE explore look; pass --user-go (user said Yes 2026-12-09 07:26 ET)')
    if not os.path.exists(FREEZE_HASH_FILE) or open(FREEZE_HASH_FILE).read().strip() != doc_hash():
        sys.exit('refusing: prereg hash does not match the frozen hash (write it with `freeze` at the freeze commit)')
    look = log_look(3, 'Breadth X-ray RUN: T1 BROAD-HOLLOW run rate, T2 CLIMAX move60, T3 FUEL GONE move60 (Holm 3)')
    rng = np.random.default_rng(SEED)
    F = add_cutoffs(pd.read_parquet(BF.OUT))
    raw = nq_raw(); st, L = nq_minutes(raw), session_levels(raw)
    E = outcomes(classify_breaks(all_breaks(st, L), F), st, L)
    P = outcomes(classify_push(push_events(st, F), F), st, L)
    E, P = E[E.has_breadth & E.run.notna()].reset_index(drop=True), P[P.has_breadth & P.move60.notna()].reset_index(drop=True)
    tests = {
        'T1': (E, E.cls == 'BROAD', E.cls == 'HOLLOW', 'run', +1),
        'T2': (E, E.climax, ~E.climax, 'move60', -1),
        'T3': (P, P.cls == 'FUEL_GONE', P.cls == 'FUEL_ON', 'move60', -1),
    }
    R = {}
    for name, (X, m1, m2, col, sign) in tests.items():
        a, b = sess(X, m1, col), sess(X, m2, col)
        d, p, ci = block_boot(a, b, sign, rng)
        h = {}
        for half, mk in (('first', pd.to_datetime(X.trade_date) < '2021-01-01'), ('second', pd.to_datetime(X.trade_date) >= '2021-01-01')):
            h[half] = float(sess(X, m1 & mk, col).mean() - sess(X, m2 & mk, col).mean())
        cells = state_cells(X, F, st)
        sd_, sse, used, dropped = stratified(X, m1, m2, col, cells)
        strat_p = float(norm.sf(sign * sd_ / sse)) if sd_ is not None else None
        if name == 'T3':
            cls_fn, test_fn = (lambda X0, rows: classify_push_rows(X0, rows)), (lambda Y: sess(Y, Y.cls == 'FUEL_GONE', col).mean() - sess(Y, Y.cls == 'FUEL_ON', col).mean())
        elif name == 'T1':
            cls_fn, test_fn = (lambda X0, rows: classify_break_rows(X0, rows)), (lambda Y: sess(Y, Y.cls == 'BROAD', col).mean() - sess(Y, Y.cls == 'HOLLOW', col).mean())
        else:
            cls_fn, test_fn = (lambda X0, rows: classify_break_rows(X0, rows)), (lambda Y: sess(Y, Y.climax, col).mean() - sess(Y, ~Y.climax, col).mean())
        pl = placebo(X, F, cls_fn, test_fn, rng)
        pl = pl[np.isfinite(pl)]
        pl_p = float(((pl * sign) >= d * sign).mean())
        R[name] = dict(diff=d, p=p, ci90=ci, n_sessions=[len(a), len(b)], n_events=[int(m1.sum()), int(m2.sum())], mean_1=float(a.mean()),
                       mean_2=float(b.mean()), halves=h, halves_same_sign=bool(all(np.sign(v) == sign for v in h.values())),
                       strata=dict(diff=sd_, se=sse, p=strat_p, cells_used=used, cells_dropped=dropped),
                       placebo=dict(mean=float(pl.mean()), p_real_beats=pl_p, n=int(len(pl))),
                       by_kind={k: float(sess(X, m1 & (X.kind == k), col).mean() - sess(X, m2 & (X.kind == k), col).mean()) for k in ('HELD', 'PD', 'ON')} if 'kind' in X else None)
    ps = sorted(R, key=lambda k: R[k]['p'])
    for rank, k in enumerate(ps):
        R[k]['holm_alpha'] = 0.05 / (3 - rank)
    stop = False
    for k in ps:
        r = R[k]
        r['holm_pass'] = (not stop) and r['p'] < r['holm_alpha']
        stop = stop or not r['holm_pass']
        r['PASS'] = bool(r['holm_pass'] and r['placebo']['p_real_beats'] < 0.10 and r['strata']['p'] is not None and r['strata']['p'] < 0.10
                         and np.sign(r['strata']['diff']) == tests[k][4] and r['halves_same_sign'])
    money = {}
    for lab, mk in (('BROAD', E.cls == 'BROAD'), ('HOLLOW', E.cls == 'HOLLOW'), ('ALL', E.cls.notna())):
        pts = E.loc[mk, 'pnl_pts']
        money[lab] = dict(n=int(mk.sum()), usd_per_trade_2tick=float((pts * 2 - 2 - 2 * 0.5 * 2).mean()),
                          usd_per_trade_4tick=float((pts * 2 - 2 - 4 * 0.5 * 2).mean()), run_rate=float(E.loc[mk, 'run'].mean()))
    res = dict(look=look, prereg_sha256=doc_hash(), tests=R, ties=int(E.tie.sum()), money_1MNQ=money,
               events=dict(breaks=len(E), pushes=len(P), by_class=E.cls.value_counts().to_dict(), climax=int(E.climax.sum())))
    json.dump(res, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float)
    E.to_parquet(os.path.join(OUTD, 'scored_breaks.parquet'), index=False); P.to_parquet(os.path.join(OUTD, 'scored_pushes.parquet'), index=False)
    print(json.dumps(res, indent=1, default=float))

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'count':
        count()
    elif cmd == 'freeze':
        os.makedirs(OUTD, exist_ok=True); open(FREEZE_HASH_FILE, 'w').write(doc_hash()); print('frozen', doc_hash())
    elif cmd == 'run':
        run('--user-go' in sys.argv)
    else:
        print('commands: count | freeze | run --user-go')
