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


def nq_minutes():
    st = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    et = st.index.tz_convert('America/New_York').tz_localize(None)
    st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute)
    st['trade_date'] = pd.to_datetime(st['trade_date'])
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
    return pd.DataFrame(out, columns=['trade_date', 'minute_et', 'clock', 'side', 'level'])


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
    j = BF.asof_join(E['minute_et'] + pd.Timedelta(minutes=1), F)          # row m, known at m+1 (decision = entry bar open)
    E = E.reset_index(drop=True).copy()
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
    j = BF.asof_join(P['minute_et'] + pd.Timedelta(minutes=1), F)
    P = P.reset_index(drop=True).copy()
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
    st = nq_minutes()
    E = classify_breaks(break_events(st), F)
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
                           up_share=float((Eb.side == 1).mean()), by_hour=Eb.groupby(Eb.clock // 60).size().to_dict()),
               pushes=dict(total=len(P), no_breadth_dropped=int((~P.has_breadth).sum()), by_class=Pb.cls.value_counts().to_dict(),
                           per_year=P.groupby(yr(P)).size().to_dict()),
               sessions_with=dict(BROAD=nB, HOLLOW=nH, CLIMAX=nC, NOT_CLIMAX=nO, FUEL_GONE=nG, FUEL_ON=nN),
               power=dict(note='80% power, one-sided Holm-minimum alpha 0.05/3; sessions as the unit; run-rate SD from p=0.45; moves SD 0.40 ADR20 assumed (Hydrogen J271)',
                          T1_run_rate_points=round(100 * mde_rate(nB, nH), 1), T2_adr20=round(mde_mean(nC, nO), 3), T3_adr20=round(mde_mean(nG, nN), 3)))
    json.dump(res, open(os.path.join(OUTD, 'count.json'), 'w'), indent=1, default=int)
    print(json.dumps(res, indent=1, default=int))


if __name__ == '__main__':
    if (sys.argv[1] if len(sys.argv) > 1 else '') == 'count':
        count()
    else:
        print('commands: count   (run is written only after the freeze)')
