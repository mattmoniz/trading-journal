"""Row 427: Neon's level-absorption reversal (L-ABSORB-500V v2.0). FROZEN spec: docs/LEVEL_ABSORB_500V_PREREG_20261209.md (family level_absorb_500v_20261209).
Implements the prereg exactly; any resolved ambiguity is marked `AMBIG:` below and listed in the hand-off report. Stages (argv[1]):
  selftest  synthetic checks only, no market outcomes.            dry     features + signals + audit table, NO exits simulated (outcome-blind).
  null      synthetic-null harness on the build window (EXPLORE look first).   build   build window, all 9 cells, ticks (EXPLORE look first).
  sealed    2021-01-01..2025-05-16, ONE sealed look, evaluates the PASS gate, writes result.json.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_absorb.py <stage>"""
import datetime
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(REPO, 'scripts', 'msm'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, p)
import store as ST  # noqa: E402  (session_open_utc_us: the one session convention)
import validate as V  # noqa: E402

FAMILY, PREREG = 'level_absorb_500v_20261209', 'docs/LEVEL_ABSORB_500V_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'level_absorb'); BARS = os.path.join(REPO, 'scratch', 'tape_burst', 'bars500.parquet')
TICKS = os.path.join(REPO, 'scratch', 'stat_model', 'ticks', 'NQ'); FOMC_CSV = os.path.join(REPO, 'scripts', 'quant', 'data', 'fomc_scheduled_2010_2025.csv')
BUILD, SEALED, LAST, HALF2 = ('2016-10-03', '2020-12-31'), ('2021-01-01', '2025-05-16'), '2025-05-16', '2023-03-01'
VB, TICK, PT_USD, COMM = 500, 0.25, 2.0, 2.0                                   # 500-volume bars; NQ tick; MNQ $2/pt and $2 round trip (hr-005)
N0, THETA0, K = 20, 0.05, 8                                                    # Neon's primary cell (frozen)
GRID = [(n, t) for n in (15, 20, 25) for t in (0.04, 0.05, 0.06)]; PRIMARY = (N0, THETA0)
SW_LO, SW_HI, CL_HI, STOP_X, R_MIN, R_MAX, TGT_R, CHASE = 0.50, 0.15, 0.40, 0.40, 0.35, 1.25, 1.75, 0.35   # all in sigma (R_* and TGT_R: sigma / R)
M_MIN, RHO, TZ, TEMPO_WIN, ATR_N = 50, (5.0, 45.0), (-1.50, 1.25), 100, 14
COOL, MAX_TR, MAX_LOSS_ROW, DAY_CAP, Q_BUDGET, Q_CAP = 10, 3, 2, -450.0, 180.0, 4
LAT_PRIMARY, SLIP_BASE, SLIP_STRESS, SEED, REPS = 2.0, 2, 5, 20261209, 10000
TIERS = {'ib_h': 1, 'ib_l': 1, 'pd_h': 2, 'pd_l': 2, 'pw_vah': 3, 'pw_val': 3, 'vwap_rth': 4, 'vwap_day': 5, 'pd_mid': 6}   # priority, high to low
NAMES = list(TIERS); MIRROR = {'ib_h': 'ib_l', 'ib_l': 'ib_h', 'pd_h': 'pd_l', 'pd_l': 'pd_h', 'pw_vah': 'pw_val', 'pw_val': 'pw_vah'}


def T(h, m):
    """Seconds since the 18:00 ET session open for ET clock h:m (09:30 = 55800 = store.RTH_OPEN_S)."""
    return (h * 60 + m - 570) * 60 + ST.RTH_OPEN_S


FLAT_EOD, BL_10 = T(15, 50), (T(9, 55), T(10, 5))


def tk(x, up):
    """Tick rounding. AMBIG: 'tick-rounded' is not directional in the spec; stops and limits round OUTWARD (long stop / limit down, short up): conservative and mirror-symmetric."""
    return np.ceil(np.asarray(x, float) / TICK - 1e-9) * TICK if up else np.floor(np.asarray(x, float) / TICK + 1e-9) * TICK


def log_look(kind, tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': kind, 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/level_absorb.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def guard_window(win):
    if win[1] > LAST or win[0] < '2016-10-03':
        sys.exit(f'window {win} is outside 2016-10-03..{LAST}: refused (the held-back months are never read)')


# ------------------------------------------------------------------ features (every one known at the bar's END)
def roll_delta(buy, N):
    """D~(t,N) = sum(ask - bid) over the last N bars / sum(volume); ask = buyer-initiated volume `buy`, bid = VB - buy, volume = VB per bar."""
    return (pd.Series(2.0 * np.asarray(buy, float) - VB).rolling(N).sum() / (N * VB)).to_numpy()


def tempo_z(dur, r0):
    """z of ln(max(bar seconds, 0.1)) over the last min(m, 100) RTH bars, the current bar included. AMBIG: sample std (ddof=1)."""
    z = np.full(len(dur), np.nan)
    if r0 is None:
        return z
    x = pd.Series(np.log(np.maximum(np.asarray(dur, float)[r0:], 0.1))); sd = x.rolling(TEMPO_WIN, min_periods=2).std().replace(0, np.nan)
    z[r0:] = ((x - x.rolling(TEMPO_WIN, min_periods=2).mean()) / sd).to_numpy()
    return z


def atr14(mh, ml, mc):
    """14-bar simple ATR of 1-minute bars (true range with the previous 1-minute close)."""
    pc = np.r_[np.nan, mc[:-1]]; tr = np.maximum.reduce([mh - ml, np.abs(mh - pc), np.abs(ml - pc)]); tr[0] = mh[0] - ml[0]
    return pd.Series(tr).rolling(ATR_N).mean().to_numpy()


def atr_at(msec, atr, end_sec):
    """ATR as of the last 1-minute bar whose CLOSE (start + 60 s) is <= the 500V bar's end (cv-118): an unclosed minute is never used."""
    j = np.searchsorted(msec, np.asarray(end_sec, float) - 60.0, side='right') - 1
    return np.where(j >= 0, atr[np.clip(j, 0, None)], np.nan)


def volume_profile(h, l, v):
    """(base_tick, vs): volume per price tick (index i = price (base_tick + i) * TICK), each bar's volume spread evenly over its high-low ticks (hr-021); (None, None) when empty.
    Factored out of value_area so a chart can draw the same profile the value area is computed from (blind sheet 3); value_area's result is unchanged."""
    lo_t = np.rint(np.asarray(l) / TICK).astype(np.int64); hi_t = np.rint(np.asarray(h) / TICK).astype(np.int64); ok = (hi_t >= lo_t) & (np.asarray(v) > 0)
    lo_t, hi_t, v = lo_t[ok], hi_t[ok], np.asarray(v, float)[ok]
    if len(v) == 0:
        return None, None
    base = lo_t.min(); diff = np.zeros(hi_t.max() - base + 2); np.add.at(diff, lo_t - base, v / (hi_t - lo_t + 1)); np.add.at(diff, hi_t - base + 1, -v / (hi_t - lo_t + 1)); return int(base), np.cumsum(diff)[:-1]


def value_area(h, l, v, pct=0.70):
    """Value area of 1-minute bars: each bar's volume spread evenly over its high-low ticks (hr-021), POC = lowest max, grown one price at a time toward the larger neighbour
    (ties go up) until 70% of volume = the repo convention (scripts/msm/audit_value_area.py, a port of server computeProfile; ported, not imported: that module pulls in the DB driver)."""
    base, vs = volume_profile(h, l, v)
    if vs is None or len(vs) < 3:
        return np.nan, np.nan
    poc = int(np.argmax(vs)); acc, up, dn, tot = vs[poc], poc + 1, poc - 1, vs.sum()
    while acc < pct * tot and (up < len(vs) or dn >= 0):
        ua = vs[up] if up < len(vs) else -1.0; da = vs[dn] if dn >= 0 else -1.0
        if ua >= da:
            acc += ua; up += 1
        else:
            acc += da; dn -= 1
    return (up - 1 + base) * TICK, (dn + 1 + base) * TICK


def day_levels(D, M, pdh, pdl, vah, val):
    """Per-bar level arrays (NaN = not available at that bar). VWAPs use bars through t-1 (AMBIG: a standing reference, not containing the bar being tested; price proxy
    (h+l+c)/3, every 500V bar has equal volume). IB = minute bars 09:30-10:29, usable only when the bar ends at or after 10:30:00. PD / weekly levels are constants (NaN on a roll)."""
    sec, n = D['sec'], len(D['sec']); LV = {k: np.full(n, np.nan) for k in NAMES}; tp = (D['h'] + D['l'] + D['c']) / 3.0
    LV['vwap_day'][1:] = (np.cumsum(tp) / np.arange(1, n + 1))[:-1]
    rth = (sec - D['dur']) >= T(9, 30)
    if rth.any():
        r0 = int(np.argmax(rth)); LV['vwap_rth'][r0 + 1:] = (np.cumsum(tp[r0:]) / np.arange(1, n - r0 + 1))[:-1]
    ib = (M['msec'] >= T(9, 30)) & (M['msec'] < T(10, 30))
    if ib.any():
        ok = sec >= T(10, 30); LV['ib_h'][ok] = M['mh'][ib].max(); LV['ib_l'][ok] = M['ml'][ib].min()
    LV['pd_h'][:], LV['pd_l'][:], LV['pw_vah'][:], LV['pw_val'][:] = pdh, pdl, vah, val
    LV['pd_mid'][:] = np.floor((pdh + pdl) / 2 / TICK + 0.5) * TICK
    return LV


def day_sigma(D, M):
    return atr_at(M['msec'], atr14(M['mh'], M['ml'], M['mc']), D['sec'])


# ------------------------------------------------------------------ the rule: every level touch with its first failing filter
def pick(df):
    """Among candidates (reason 'CAND') per bar and side: highest tier, tie -> nearest to the close; the rest LOWER_PRIORITY. A bar with BOTH sides selected: both rejected
    (CONFLICT_DUAL_SIGNAL; unreachable by construction, long needs D~(t) > 0 and short D~(t) < 0, kept as the spec's own safeguard)."""
    c = df[df.reason == 'CAND']
    if len(c):
        c = c.assign(score=c.tier * 1e6 + c.dist).sort_values(['bar', 'side', 'score'])
        best = c.drop_duplicates(['bar', 'side']).index; df.loc[c.index, 'reason'] = 'LOWER_PRIORITY'; df.loc[best, 'reason'] = 'SIGNAL'
        s = df[df.reason == 'SIGNAL']; both = s.groupby('bar').side.nunique(); both = both[both > 1].index
        if len(both):
            df.loc[s.index[s.bar.isin(both)], 'reason'] = 'CONFLICT_DUAL_SIGNAL'
    return df


def day_signals(D, LV, sig, N, theta, bl):
    """Audit rows (bar, side, level, reason ...) for every level TOUCH of one session; reason = the first failing filter, or SIGNAL. Uses bars <= t only."""
    n = len(D['sec']); sec, o, h, l, c = D['sec'], D['o'], D['h'], D['l'], D['c']; sig = np.asarray(sig, float)
    dt = roll_delta(D['buy'], N); s = pd.Series(dt); pmin = s.shift(1).rolling(K).min().to_numpy(); pmax = s.shift(1).rolling(K).max().to_numpy(); dprev = np.r_[np.nan, dt[:-1]]
    rth = (sec - D['dur']) >= T(9, 30); m = np.cumsum(rth) * rth; z = tempo_z(D['dur'], int(np.argmax(rth)) if rth.any() else None); rho = 1e4 * sig / c
    inb = np.zeros(n, bool)
    for a, b in bl:
        inb |= (sec >= a) & (sec < b)
    with np.errstate(invalid='ignore'):
        gate = np.select([~(np.isfinite(sig) & np.isfinite(dt) & np.isfinite(pmin) & np.isfinite(z)), m < M_MIN, (sec < T(9, 35)) | (sec > T(15, 40)), inb, (rho < RHO[0]) | (rho > RHO[1]),
                          (z < TZ[0]) | (z > TZ[1])], ['NO_FEATURE', 'M_LT_50', 'OUT_OF_WINDOW', 'BLACKOUT', 'RHO_OUT', 'TEMPO_OUT'], '')
        A = np.column_stack([LV[k] for k in NAMES]); frames = []; sg = sig[:, None]
        for side in (1, -1):
            sw = np.fmin(l, np.r_[np.nan, l[:-1]]) if side == 1 else np.fmax(h, np.r_[np.nan, h[:-1]])      # sweep extreme min(L_t, L_t-1) / max(H_t, H_t-1)
            lo_b, hi_b = (A - SW_LO * sg, A + SW_HI * sg) if side == 1 else (A - SW_HI * sg, A + SW_LO * sg)
            touch = (sw[:, None] >= lo_b) & (sw[:, None] <= hi_b) & np.isfinite(A) & (np.isfinite(sig) & (m > 0))[:, None]
            ex = (pmin <= -theta) if side == 1 else (pmax >= theta); turn = ((dt > dprev) & (dt > 0)) if side == 1 else ((dt < dprev) & (dt < 0)); rej = (c > o) if side == 1 else (c < o)
            band = ((c[:, None] > A) & (c[:, None] <= A + CL_HI * sg)) if side == 1 else ((c[:, None] < A) & (c[:, None] >= A - CL_HI * sg))
            stop = tk(sw - STOP_X * sig, False) if side == 1 else tk(sw + STOP_X * sig, True); R = side * (c - stop); rok = (R >= R_MIN * sig) & (R <= R_MAX * sig)
            ii, jj = np.nonzero(touch)
            if not len(ii):
                continue
            reason = np.select([gate[ii] != '', ~ex[ii], ~turn[ii], ~rej[ii], ~band[ii, jj], ~rok[ii]], [gate[ii], 'NO_EXHAUSTION', 'NO_DELTA_TURN', 'NOT_REJECTION_BAR', 'CLOSE_OUTSIDE_BAND', 'R_OUT_OF_RANGE'], 'CAND')
            frames.append(pd.DataFrame({'bar': ii, 'side': side, 'level': np.array(NAMES)[jj], 'tier': [TIERS[NAMES[j]] for j in jj], 'lvl': A[ii, jj], 'dist': np.abs(c[ii] - A[ii, jj]), 'reason': reason,
                                        'end_sec': sec[ii], 'close': c[ii], 'sigma': sig[ii], 'sweep': sw[ii], 'stop': stop[ii], 'R': R[ii], 'rho': rho[ii], 'tz': z[ii], 'm': m[ii],
                                        'limit': tk(c[ii] + side * CHASE * sig[ii], side == -1)}))
    return pick(pd.concat(frames, ignore_index=True)) if frames else pd.DataFrame(columns=['bar', 'side', 'level', 'tier', 'lvl', 'dist', 'reason', 'end_sec', 'close', 'sigma', 'sweep', 'stop', 'R', 'rho', 'tz', 'm', 'limit'])


# ------------------------------------------------------------------ execution on ticks (and a bar-level twin for the synthetic nulls)
def walk_ticks(tsec, px, s, lat, flat):
    """Entry at the first tick at or after bar end + latency, price = that tick's price (marketable limit): beyond close +/- 0.35 sigma -> IOC_CANCEL_CHASE (no fill, no retry).
    AMBIG: a fill already at or beyond the stop is skipped (ENTRY_BEYOND_STOP, no order placed). Target = round-to-tick(signal close +/- 1.75 R), as the spec's P_ref = C_t (Claude audit 12-09: Sonnet's fill re-anchor reverted to the spec).
    Then walk ticks in time order: the first tick through the stop fills AT THAT TICK'S PRICE (cv-030: a market already beyond the stop fills there); a resting target fills at the
    target; the first tick of a stop / target decides, so stop-first holds only when the stop printed first. Time exit = the first tick at or after `flat`."""
    side = s['side']; i0 = int(np.searchsorted(tsec, s['end_sec'] + lat, 'left'))
    if i0 >= len(px) or tsec[i0] >= flat:
        return dict(status='NO_TICK')
    p0 = px[i0]
    if side * (p0 - s['limit']) > 0:
        return dict(status='IOC_CANCEL_CHASE')
    if side * (p0 - s['stop']) <= 0:
        return dict(status='ENTRY_BEYOND_STOP')
    tgt = np.round((s['close'] + side * TGT_R * s['R']) / TICK) * TICK; j = int(np.searchsorted(tsec, flat, 'left')); seg = px[i0 + 1:j]
    ms, mt = side * (seg - s['stop']) <= 0, side * (seg - tgt) >= 0; a = int(np.argmax(ms)) if ms.any() else 10 ** 12; b = int(np.argmax(mt)) if mt.any() else 10 ** 12
    if a < b:
        ex, esec, why = seg[a], tsec[i0 + 1 + a], 'STOP'
    elif b < a:
        ex, esec, why = tgt, tsec[i0 + 1 + b], 'TARGET'
    else:
        ex, esec, why = (px[j], tsec[j], 'TIME') if j < len(px) else (px[-1], flat, 'TIME')
    return dict(status='FILLED', fill_sec=float(tsec[i0]), entry=float(p0), exit=float(ex), exit_sec=float(esec), why=why, gross=float(side * (ex - p0)))


def walk_bars(D, s, flat):
    """Bar-level twin used ONLY by the synthetic null (no ticks exist there): entry at the next bar's open, a bar touching both stop and target = stop (conservative), a gap
    through the stop fills at the bar's open, time exit at the close of the first bar ending at or after `flat`."""
    i, side, n = s['bar'], s['side'], len(D['sec'])
    if i + 1 >= n:
        return dict(status='NO_TICK')
    p0 = D['o'][i + 1]
    if side * (p0 - s['limit']) > 0:
        return dict(status='IOC_CANCEL_CHASE')
    if side * (p0 - s['stop']) <= 0:
        return dict(status='ENTRY_BEYOND_STOP')
    tgt = np.round((s['close'] + side * TGT_R * s['R']) / TICK) * TICK
    for j in range(i + 1, n):
        adv, fav = (D['l'][j], D['h'][j]) if side == 1 else (D['h'][j], D['l'][j])
        if j > i + 1 and side * (D['o'][j] - s['stop']) <= 0:
            ex, why = D['o'][j], 'STOP'
        elif side * (adv - s['stop']) <= 0:
            ex, why = s['stop'], 'STOP'
        elif side * (fav - tgt) >= 0:
            ex, why = tgt, 'TARGET'
        elif D['sec'][j] >= flat:
            ex, why = D['c'][j], 'TIME'
        else:
            continue
        return dict(status='FILLED', fill_sec=float(D['sec'][i]), entry=float(p0), exit=float(ex), exit_sec=float(D['sec'][j]), why=why, gross=float(side * (ex - p0)))
    return dict(status='NO_TICK')


def cost_usd(q, slip):
    """Per-trade cost on q contracts: $2 commission round trip + slip ticks a side x 2 sides x $0.50 a tick (baseline slip 2 -> $4.00, stressed 5 -> $7.00)."""
    return q * (COMM + 2 * slip * TICK * PT_USD)


def net_usd(gross_pts, q, slip):
    return q * gross_pts * PT_USD - cost_usd(q, slip)


class DayState:
    """Risk state of one session: one position at a time, 10-bar cool-down after each exit (AMBIG: signals at bars <= exit bar + 10 are blocked), max 3 trades, lockout after
    2 consecutive losses (a loss = net < 0 at the arm's own cost), daily loss cap."""
    def __init__(self, cap=DAY_CAP):
        self.n, self.row, self.pnl, self.busy, self.cool, self.cap = 0, 0, 0.0, -1e18, -1, cap

    def blocked(self, bar, end_sec):
        if self.n >= MAX_TR:
            return 'MAX_TRADES'
        if self.row >= MAX_LOSS_ROW:
            return 'LOSS_LOCKOUT'
        if self.pnl <= self.cap:
            return 'DAILY_CAP'
        if end_sec < self.busy:
            return 'IN_POSITION'
        return 'COOLDOWN' if bar <= self.cool else ''

    def done(self, net, exit_sec, exit_bar):
        self.n += 1; self.pnl += net; self.row = self.row + 1 if net < 0 else 0; self.busy = exit_sec; self.cool = exit_bar + COOL


def run_arm(sigs, D, ex, slip, qsize, fomc_flat=None):
    """Sequentially process one session's SIGNAL rows (dicts, time order) for one arm; `ex(sig, flat)` is the executor (ticks or bars). Returns one row per processed signal."""
    st, out = DayState(), []
    for s in sigs:
        why = st.blocked(s['bar'], s['end_sec'])
        if why in ('MAX_TRADES', 'LOSS_LOCKOUT', 'DAILY_CAP'):
            break
        if why:
            out.append(dict(s, status=why)); continue
        q = (min(Q_CAP, int(Q_BUDGET // (s['R'] * PT_USD + COMM))) or (1 if s['R'] * PT_USD + COMM <= 220.0 else 0)) if qsize else 1   # spec 5.2: floor($180 / (2R + fee_rt)), cap 4; 0 -> 1 if 2R + fee <= $220 (fee_rt = $2 commission, hr-005)
        if q < 1:
            out.append(dict(s, status='Q_ZERO')); continue
        r = ex(s, fomc_flat if (fomc_flat and s['end_sec'] < fomc_flat) else FLAT_EOD)
        if r['status'] != 'FILLED':
            out.append(dict(s, status=r['status'])); continue
        net = net_usd(r['gross'], q, slip); eb = int(np.searchsorted(D['sec'], r['exit_sec'], 'left')); st.done(net, r['exit_sec'], eb)
        out.append(dict(s, status='FILLED', q=q, net=net, **{k: r[k] for k in ('entry', 'exit', 'exit_sec', 'why', 'gross')}))
    return out


def day_blackouts(fomc_sec):
    """Every day 09:55-10:05 (AMBIG: no 10:00 release list exists, prereg deviation 4); FOMC days release -5..+5 min, flat 2 minutes before the release (13:58 for a 14:00 release)."""
    return [BL_10] + ([(fomc_sec - 300, fomc_sec + 300)] if fomc_sec else []), (fomc_sec - 120 if fomc_sec else None)


# ------------------------------------------------------------------ real-data context (500V bars, 1-minute bars, PD / weekly levels, FOMC)
def build_ctx(win, raw=None, bars=None, fomc_csvs=(FOMC_CSV,)):
    """Everything per trade date in `win`: bars (D), minutes (M, same contract as the RTH open), PD high / low (breadth_xray.session_levels, NaN on a roll), the prior completed
    week's value area (NaN unless that week is >= 99% the same contract as today's RTH), the FOMC release second. Nothing after win[1] is read.
    Row 431 (tracking tournament): `raw` (the stitched minute frame, X.nq_raw's columns incl. volume), `bars` (a 500V frame of tape_burst.day_bars) and `fomc_csvs` may be supplied for live days; the caller then owns the
    date guard (the default path keeps guard_window). Everything below the three inputs is the same code."""
    import breadth_xray as X
    if raw is None:
        guard_window(win); raw = X.nq_raw(extra=('volume',))
    raw = raw[raw.trade_date <= pd.Timestamp(win[1])]; PD = X.session_levels(raw)
    ts_us = ((raw.index.tz_convert('UTC').tz_localize(None) - pd.Timestamp('1970-01-01')) // pd.Timedelta('1us')).to_numpy('int64'); td = raw.trade_date.dt.strftime('%Y-%m-%d')
    opn = pd.Series({d: ST.session_open_utc_us(d) for d in td.unique()}); msec = (ts_us - td.map(opn).to_numpy('int64')) / 1e6
    iso = raw.trade_date.dt.isocalendar(); wk = (iso.year * 100 + iso.week).to_numpy(); WK = {}
    for key, g in raw.groupby(wk):
        cm = g.contract.mode().iloc[0]; gg = g[g.contract == cm]; WK[key] = (*value_area(gg.high.to_numpy(), gg.low.to_numpy(), gg.volume.to_numpy()), cm, float((g.contract == cm).mean()))
    MIN, rthc = {}, {}
    for d, idx in td.groupby(td).indices.items():
        g = raw.iloc[idx]; r = g[g.clock >= 570]
        if not len(r):
            continue
        c0 = r.contract.iloc[0]; keep = (g.contract == c0).to_numpy(); rthc[d] = c0
        MIN[d] = dict(msec=msec[idx][keep], mo=g.open.to_numpy()[keep], mh=g.high.to_numpy()[keep], ml=g.low.to_numpy()[keep], mc=g.close.to_numpy()[keep], mv=g.volume.to_numpy()[keep])
    B = pd.read_parquet(BARS) if bars is None else bars; B = B[(B.date >= win[0]) & (B.date <= win[1])]; BD = {}
    for d, g in B.groupby('date', sort=True):
        if d in MIN and len(g) >= 100:
            BD[d] = {k: g[k].to_numpy(float) for k in ('sec', 'dur', 'o', 'h', 'l', 'c', 'buy')}
    fm = pd.concat([pd.read_csv(f) for f in fomc_csvs], ignore_index=True); fomc = {r.event_date: T(int(r.release_et[:2]), int(r.release_et[3:])) for r in fm.itertuples()}; pdl, vas = {}, {}
    for d in BD:
        t = pd.Timestamp(d); pdl[d] = (PD.pdh.get(t, np.nan), PD.pdl.get(t, np.nan)); p = (t - pd.Timedelta(days=7)).isocalendar(); w = WK.get(p.year * 100 + p.week)
        vas[d] = (w[0], w[1]) if w and w[2] == rthc[d] and w[3] >= 0.99 else (np.nan, np.nan)
    return dict(days=sorted(BD), bars=BD, mins=MIN, pd=pdl, va=vas, fomc=fomc, win=win)


def prep_day(CTX, d):
    """(D, M, LV, sigma, blackouts, fomc_flat) of one trade date."""
    D, M = CTX['bars'][d], CTX['mins'][d]; bl, ff = day_blackouts(CTX['fomc'].get(d)); pdh, pdl = CTX['pd'][d]; vah, val = CTX['va'][d]
    return D, M, day_levels(D, M, pdh, pdl, vah, val), day_sigma(D, M), bl, ff


def sig_rows(aud):
    s = aud[aud.reason == 'SIGNAL'].sort_values('bar'); return s.to_dict('records')


def load_ticks(d):
    """RTH ticks of trade date d (the file is the ET calendar day) as (seconds since the 18:00 open, price)."""
    t = pq.read_table(os.path.join(TICKS, d + '.parquet'), columns=['ts_us', 'price']).to_pandas(); ts = (t.ts_us.to_numpy() - ST.session_open_utc_us(d)) / 1e6
    m = (ts >= T(9, 29)) & (ts <= T(16, 1)); return ts[m], t.price.to_numpy(float)[m]


# ------------------------------------------------------------------ stage dry (outcome-blind)
def dry():
    t0 = time.time(); CTX = build_ctx(BUILD); frames = []
    for d in CTX['days']:
        D, M, LV, sig, bl, _ = prep_day(CTX, d); a = day_signals(D, LV, sig, N0, THETA0, bl)
        if len(a):
            frames.append(a.assign(date=d))
    A = pd.concat(frames, ignore_index=True); A.to_parquet(os.path.join(OUTD, 'audit_dry.parquet'), index=False); S = A[A.reason == 'SIGNAL']; yr = lambda x: x.date.str[:4]
    res = dict(days=len(CTX['days']), touches=len(A), signals=len(S), signal_days=int(S.date.nunique()), per_year=S.groupby(yr(S)).size().to_dict(), by_side=S.side.value_counts().to_dict(),
               by_level=S.level.value_counts().to_dict(), by_et_hour=S.groupby((S.end_sec // 3600 - 6).astype(int)).size().to_dict(), touch_reasons=A.reason.value_counts().to_dict(),
               touches_by_level=A.level.value_counts().to_dict(), days_without_pd=int(sum(np.isnan(CTX['pd'][d][0]) for d in CTX['days'])),
               days_without_pw_va=int(sum(np.isnan(CTX['va'][d][0]) for d in CTX['days'])), note='state filters (cooldown, 3-a-day, 2-loss, in-position) and IOC_CANCEL_CHASE need exits / ticks: not in dry',
               seconds=round(time.time() - t0, 1))
    print(json.dumps(res, indent=1, default=int))


# ------------------------------------------------------------------ stage null (prereg deviation 6): synthetic nulls on the build window
def synth_day(D, rng):
    """One session's 500V bar returns block-permuted (blocks of 20 bars) with a random sign per block; each bar keeps its (high, low, close) offsets from its open (flipped when the
    block is); the path is chained (open = previous close); times, durations and the buy volume stay in place (so delta and price are decoupled)."""
    n = len(D['sec']); blocks = [np.arange(a, min(a + 20, n)) for a in range(0, n, 20)]; order = rng.permutation(len(blocks)); sg = rng.choice([-1.0, 1.0], len(blocks))
    idx = np.concatenate([blocks[k] for k in order]); sgn = np.concatenate([np.full(len(blocks[k]), sg[k]) for k in order])
    rh, rl, rc = (D['h'] - D['o'])[idx], (D['l'] - D['o'])[idx], (D['c'] - D['o'])[idx]; fh, fl, fc = np.where(sgn > 0, rh, -rl), np.where(sgn > 0, rl, -rh), sgn * rc
    c = D['o'][0] + np.cumsum(fc); o = np.r_[D['o'][0], c[:-1]]
    return dict(sec=D['sec'], dur=D['dur'], buy=D['buy'], o=o, c=c, h=np.maximum(o + fh, np.maximum(o, c)), l=np.minimum(o + fl, np.minimum(o, c)))


def minutes_from_bars(D):
    """Synthetic 1-minute bars from a synthetic 500V path: bars ENDING in a minute build it (so a minute closed by time t holds only bars that ended before t); empty minutes carry the last close."""
    g = pd.DataFrame({'k': (D['sec'] // 60).astype(int), 'o': D['o'], 'h': D['h'], 'l': D['l'], 'c': D['c'], 'v': float(VB)}).groupby('k').agg(o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), v=('v', 'sum'))
    g = g.reindex(np.arange(g.index.min(), g.index.max() + 1)); g['c'] = g.c.ffill(); g['v'] = g.v.fillna(0.0)
    for k in 'ohl':
        g[k] = g[k].fillna(g.c)
    return dict(msec=g.index.to_numpy(float) * 60.0, mo=g.o.to_numpy(), mh=g.h.to_numpy(), ml=g.l.to_numpy(), mc=g.c.to_numpy(), mv=g.v.to_numpy())


def null_one(k):
    """One synthetic null over the whole build window: day sums of baseline-cost net dollars of the primary cell (bar-level fills, no ticks exist for a synthetic path)."""
    rng = np.random.default_rng([SEED, k]); WKS, VAS, prev, sums = {}, {}, None, []
    for d in CTX['days']:
        D = synth_day(CTX['bars'][d], rng); M = minutes_from_bars(D); t = pd.Timestamp(d); iso = t.isocalendar(); key = iso.year * 100 + iso.week; p = (t - pd.Timedelta(days=7)).isocalendar(); pk = p.year * 100 + p.week
        WKS.setdefault(key, []).append((M['mh'], M['ml'], M['mv']))
        if pk not in VAS and pk in WKS:
            VAS[pk] = value_area(*[np.concatenate([w[i] for w in WKS[pk]]) for i in range(3)])
        vah, val = VAS.get(pk, (np.nan, np.nan)) if np.isfinite(CTX['va'][d][0]) else (np.nan, np.nan)
        pdh, pdl = prev if (prev and np.isfinite(CTX['pd'][d][0])) else (np.nan, np.nan); LV = day_levels(D, M, pdh, pdl, vah, val); bl, ff = day_blackouts(CTX['fomc'].get(d))
        rows = run_arm(sig_rows(day_signals(D, LV, day_sigma(D, M), N0, THETA0, bl)), D, lambda s, fl: walk_bars(D, s, fl), SLIP_BASE, False, ff); sums.append(sum(r['net'] for r in rows if r['status'] == 'FILLED'))
        rm = (M['msec'] >= T(9, 30)) & (M['msec'] < T(16, 0)); prev = (M['mh'][rm].max(), M['ml'][rm].min()) if rm.any() else None
    return np.array(sums)


def null_stage():
    global CTX
    if os.path.exists(os.path.join(OUTD, 'null_result.json')):
        sys.exit('null_result.json exists; the harness has run')
    CTX = build_ctx(BUILD); nn = 1000; look = log_look('EXPLORE', 1, 'row 427 synthetic-null harness, build window: 1,000 block-permuted / sign-flipped nulls, share with one-sided p < 0.05 vs the binomial bound', f'{BUILD[0]}..{BUILD[1]}')
    with Pool(4) as pool:
        S = np.array(list(pool.imap(null_one, range(nn), chunksize=4)))
    ps = np.array([V.hac_mean_test(x, lag=5)['p_one'] for x in S]); bound = int(0.05 * nn + 2.326 * np.sqrt(nn * 0.05 * 0.95))
    res = dict(look=look, nulls=nn, rejects=int((ps < 0.05).sum()), bound=bound, passed=bool((ps < 0.05).sum() <= bound), mean_day_net=float(S.mean()), p_quantiles=[float(np.quantile(ps, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)],
               note='test = Newey-West lag 5 on day sums (cheaper than the bootstrap; same one-sided question); fills are bar-level (next open, a bar touching stop and target = stop)')
    json.dump(res, open(os.path.join(OUTD, 'null_result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ stages build / sealed: tick-level simulation, all cells, the gate
CTX = None
ARMS = [dict(cell=c, lat=LAT_PRIMARY, slip=SLIP_BASE, qs=False) for c in GRID] + [dict(cell=PRIMARY, lat=l, slip=s, qs=q) for l, s, q in ((0.25, SLIP_BASE, False), (10.0, SLIP_BASE, False), (LAT_PRIMARY, SLIP_STRESS, False), (LAT_PRIMARY, SLIP_BASE, True))]


def sim_worker(d):
    """All arms of one session on its ticks (an arm's executor result is shared across cells: the outcome depends only on bar / side / latency)."""
    D, M, LV, sig, bl, ff = prep_day(CTX, d)
    try:
        tsec, px = load_ticks(d)
    except (FileNotFoundError, OSError):
        return [dict(date=d, status='NO_TICK_FILE')]
    sigs = {c: sig_rows(day_signals(D, LV, sig, c[0], c[1], bl)) for c in GRID}; memo, rows = {}, []
    for a in ARMS:
        def ex(s, flat, lat=a['lat']):
            key = (lat, s['bar'], s['side'], flat)
            if key not in memo:
                memo[key] = walk_ticks(tsec, px, s, lat, flat)
            return memo[key]
        rows += [dict(r, date=d, N=a['cell'][0], theta=a['cell'][1], lat=a['lat'], slip=a['slip'], qs=a['qs']) for r in run_arm(sigs[a['cell']], D, ex, a['slip'], a['qs'], ff)]
    return rows


def arm_rows(Tt, cell=PRIMARY, lat=LAT_PRIMARY, slip=SLIP_BASE, qs=False):
    return Tt[(Tt.N == cell[0]) & np.isclose(Tt.theta, cell[1]) & (Tt.lat == lat) & (Tt.slip == slip) & (Tt.qs == qs) & (Tt.status == 'FILLED')]


def day_vec(a, days):
    return a.groupby('date').net.sum().reindex(days, fill_value=0.0).to_numpy(), a.groupby('date').size().reindex(days, fill_value=0).to_numpy()


def boot_p(s, c, mean_block, reps=REPS, seed=SEED):
    """One-sided p for mean net $ a trade > 0: centred bootstrap over TRADING DAYS (zero-trade days included), statistic sum / count. mean_block 1 = day-block (iid days),
    21 = month-block (AMBIG: validate.py has no cluster bootstrap; its stationary-bootstrap index generator is used with a ~21-day mean block)."""
    rng = np.random.default_rng(seed); m0 = s.sum() / max(c.sum(), 1); ge = 0
    for _ in range(reps // 2500):
        idx = V._stationary_idx(len(s), mean_block, 2500, rng); ge += int(((s[idx].sum(1) / np.maximum(c[idx].sum(1), 1) - m0) >= m0).sum())
    return (1 + ge) / (reps + 1)


def prop_sim(day_pnl, block, reps=REPS, horizon=500, seed=SEED):
    """+$3,000 target before a -$2,000 end-of-day trailing floor that locks at $0 once the EOD high reaches +$2,000; circular block bootstrap of whole days."""
    rng = np.random.default_rng(seed + block); n = len(day_pnl); nb = -(-horizon // block); st = rng.integers(0, n, (reps, nb))
    P = day_pnl[((st[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :horizon]]; eq = np.cumsum(P, 1); hi = np.maximum.accumulate(np.maximum(eq, 0), 1); floor = np.minimum(hi - 2000.0, 0.0)
    tp = np.where((eq >= 3000).any(1), (eq >= 3000).argmax(1), 10 ** 9); tf = np.where((eq <= floor).any(1), (eq <= floor).argmax(1), 10 ** 9); passed = tp < tf
    end = np.minimum(np.minimum(tp, tf), horizon - 1); dd = np.where(np.arange(horizon)[None, :] <= end[:, None], hi - eq, 0.0).max(1)
    return dict(block=block, pass_rate=float(passed.mean()), median_days_to_pass=float(np.median(tp[passed]) + 1) if passed.any() else None, dd95=float(np.quantile(dd, .95)), dd99=float(np.quantile(dd, .99)))


def mde(sd, n):
    """Minimum detectable mean at 80% power, one-sided alpha 0.05."""
    return float((1.6449 + 0.8416) * sd / np.sqrt(max(n, 1)))


def analyze(Tt, days, split):
    out = dict(days=len(days), fills=int((Tt.status == 'FILLED').sum()), status_counts=Tt[(Tt.N == N0) & np.isclose(Tt.theta, THETA0) & (Tt.lat == LAT_PRIMARY) & (Tt.slip == SLIP_BASE) & (~Tt.qs)].status.value_counts().to_dict()); cells = {}
    for c in GRID:
        a = arm_rows(Tt, c); s, n = day_vec(a, days); cells[f'{c[0]}_{c[1]}'] = dict(n=int(n.sum()), mean=float(s.sum() / max(n.sum(), 1)), p_day=boot_p(s, n, 1), p_month=boot_p(s, n, 21))
        cells[f'{c[0]}_{c[1]}']['p'] = max(cells[f'{c[0]}_{c[1]}']['p_day'], cells[f'{c[0]}_{c[1]}']['p_month'])
    ps = [v['p'] for v in cells.values()]; q = dict(zip(cells, V.bh(ps))); pr = cells[f'{N0}_{THETA0}']; out['cells'] = {k: dict(v, bh_q=float(q[k])) for k, v in cells.items()}
    A = arm_rows(Tt); s, n = day_vec(A, days); sd = float(A.net.std()); dsd = float(s.std())
    arm_mean = lambda **kw: (lambda a: dict(n=len(a), mean=float(a.net.mean()) if len(a) else None))(arm_rows(Tt, **kw))
    out['arms'] = dict(base_2s=arm_mean(), base_250ms=arm_mean(lat=0.25), base_10s=arm_mean(lat=10.0), stressed_2s=arm_mean(slip=SLIP_STRESS), q_sized_2s=arm_mean(qs=True))
    out['primary'] = dict(n=int(n.sum()), mean=pr['mean'], p=pr['p'], sd_trade=sd, win_rate=float((A.net > 0).mean()), by_side=A.groupby('side').net.agg(['size', 'mean']).to_dict('index'), by_level=A.groupby('level').net.agg(['size', 'mean']).to_dict('index'),
                          exits=A.why.value_counts().to_dict(), gross_mean_pts=float(A.gross.mean()), deflated_sharpe_M9=float(V.deflated_sharpe(s, 9)))
    out['power'] = dict(note='80% power, one-sided alpha 0.05', mde_trade_usd=mde(sd, n.sum()), mde_day_clustered_usd=mde(dsd, len(days)) / max(n.sum() / len(days), 1e-9), trades_per_year=float(n.sum() / (len(days) / 252)))
    out['halves'] = {'first': float(A[A.date < split].net.mean()), 'second': float(A[A.date >= split].net.mean()), 'n': [int((A.date < split).sum()), int((A.date >= split).sum())]}
    out['breakeven_slip_ticks_a_side'] = float(A.gross.mean() * PT_USD - COMM)           # cost = COMM + slip dollars (2 sides x slip ticks x $0.50)
    out['prop_1mnq'] = [prop_sim(s, b) for b in (5, 10, 20)]; Aq = arm_rows(Tt, qs=True); out['prop_q_sized'] = [prop_sim(day_vec(Aq, days)[0], b) for b in (5, 10, 20)]
    return out


def gate(R, null_passed):
    """The prereg PASS gate, exactly. AMBIG: the prop-simulation >= 60% requirement is judged on the 1 MNQ run (the counted size); the Q-sized run is reported."""
    p = R['primary']; g = dict(primary_p_lt_005=bool(p['p'] < 0.05 and p['mean'] > 0), stressed_2s_gt0=bool((R['arms']['stressed_2s']['mean'] or -1) > 0), base_10s_gt0=bool((R['arms']['base_10s']['mean'] or -1) > 0),
                              cells_same_sign_ge7=bool(sum(np.sign(v['mean']) == np.sign(p['mean']) for v in R['cells'].values()) >= 7), bh_q_lt_010=bool(R['cells'][f'{N0}_{THETA0}']['bh_q'] < 0.10),
                              both_halves_gt0=bool(R['halves']['first'] > 0 and R['halves']['second'] > 0), prop_ge60_all_blocks=bool(all(x['pass_rate'] >= 0.60 for x in R['prop_1mnq'])), null_harness_passed=bool(null_passed))
    g['PASS'] = all(g.values()); return g


def run_window(win, tag):
    global CTX
    CTX = build_ctx(win); t0 = time.time()
    with Pool(4) as pool:
        rows = [r for rs in pool.imap(sim_worker, CTX['days'], chunksize=8) for r in rs]
    Tt = pd.DataFrame(rows); Tt.to_parquet(os.path.join(OUTD, f'trades_{tag}.parquet'), index=False)
    if 'NO_TICK_FILE' in set(Tt.status):
        print('days without a tick file:', int((Tt.status == 'NO_TICK_FILE').sum()))
    R = analyze(Tt[Tt.status != 'NO_TICK_FILE'], CTX['days'], HALF2 if tag == 'sealed' else CTX['days'][len(CTX['days']) // 2]); R['seconds'] = round(time.time() - t0, 1); return R


def build_stage():
    look = log_look('EXPLORE', 1, 'row 427 level-absorb build window: 9 cells, 3 latencies, baseline + stressed cost, primary = N20 theta0.05 at 2 s baseline; reported, nothing tuned', f'{BUILD[0]}..{BUILD[1]}')
    R = run_window(BUILD, 'build'); R['look'] = look; json.dump(R, open(os.path.join(OUTD, 'result_build.json'), 'w'), indent=1, default=float); print(json.dumps(R, indent=1, default=float))


def sealed_stage():
    guard_window(SEALED)
    if os.path.exists(os.path.join(OUTD, 'result.json')):
        sys.exit('result.json exists: the sealed look is spent')
    nf = os.path.join(OUTD, 'null_result.json'); nulls_ok = json.load(open(nf))['passed'] if os.path.exists(nf) else False
    look = log_look('SEALED', 1, 'row 427 level-absorb SEALED check 2021-01-01..2025-05-16: ONE counted test (primary net $/trade > 0, 1 MNQ, baseline cost, 2 s); gate parts reported', f'{SEALED[0]}..{SEALED[1]}')
    R = run_window(SEALED, 'sealed'); R['look'] = look; R['null_result_found'] = os.path.exists(nf); R['gate'] = gate(R, nulls_ok)
    json.dump(R, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float); print(json.dumps(R, indent=1, default=float))


# ------------------------------------------------------------------ stage selftest: synthetic only, no market data, no outcomes
def scen(n=120):
    """A synthetic session with ONE planted long: sellers 95-100, buyers 101-108, a sweep of PD low (14990) on bar 108 closing back above it. sigma 20 (rho 13.3 bps)."""
    dur = 20.0 + 2 * (np.arange(n) % 7); sec = T(9, 30) + np.cumsum(dur); buy = np.full(n, 250.0); buy[95:101] = 100.0; buy[101:109] = 450.0
    D = dict(sec=sec, dur=dur, o=np.full(n, 15000.0), h=np.full(n, 15001.0), l=np.full(n, 14999.0), c=np.full(n, 15000.0), buy=buy)
    D['o'][108], D['h'][108], D['l'][108], D['c'][108] = 14989.0, 14997.0, 14988.0, 14996.0
    LV = {k: np.full(n, np.nan) for k in NAMES}; LV['pd_l'][:] = 14990.0; return D, LV, np.full(n, 20.0)


def flip(D, LV, K_=30000.0):
    F = dict(sec=D['sec'], dur=D['dur'], o=K_ - D['o'], h=K_ - D['l'], l=K_ - D['h'], c=K_ - D['c'], buy=VB - D['buy'])
    return F, {MIRROR.get(k, k): K_ - LV[k] for k in NAMES}


def selftest():
    res = []
    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)
    D, LV, sig = scen(); a = day_signals(D, LV, sig, N0, THETA0, [BL_10]); s = a[a.reason == 'SIGNAL']
    chk('tick rounding: outward, exact grid kept', tk(100.1, False) == 100.0 and tk(100.1, True) == 100.25 and tk(100.25, True) == 100.25 and tk(100.25, False) == 100.25)
    d = roll_delta([500, 0, 250, 250], 2); chk('rolling normalized delta', np.isnan(d[0]) and np.allclose(d[1:], [0.0, -0.5, 0.0]))
    du = np.array([5, 5, 2, 4, 8, 16.0] + list(np.exp(np.random.default_rng(1).normal(size=150)))); z = tempo_z(du, 2); x = np.log(np.maximum(du[2:], .1))
    chk('tempo z: expanding below 100 bars, last 100 after', abs(z[5] - (x[3] - x[:4].mean()) / x[:4].std(ddof=1)) < 1e-9 and abs(z[-1] - (x[-1] - x[-100:].mean()) / x[-100:].std(ddof=1)) < 1e-9 and np.isnan(z[0]))
    rg = np.random.default_rng(2); msec = 60.0 * np.arange(30); mc = 100 + np.cumsum(rg.normal(size=30)); mh, ml = mc + 1 + rg.random(30), mc - 1 - rg.random(30); at = atr14(mh, ml, mc)
    mh2, ml2, mc2 = mh.copy(), ml.copy(), mc.copy(); mh2[20:] += 50; ml2[20:] -= 50; mc2[20:] += 9; at2 = atr14(mh2, ml2, mc2); e = np.array([20 * 60 - 0.5, 20 * 60 + 60 + 5.0])
    chk('ATR join uses closed minutes only (mutating the open minute changes nothing)', np.allclose(atr_at(msec, at, e[:1]), atr_at(msec, at2, e[:1])) and atr_at(msec, at, e[:1])[0] == at[18] and atr_at(msec, at, e[1:])[0] == at[20])
    chk('planted long fires exactly once: bar 108, pd_l, stop 14980, R 16 = 0.8 sigma', len(s) == 1 and s.bar.iloc[0] == 108 and s.side.iloc[0] == 1 and s.level.iloc[0] == 'pd_l' and s.stop.iloc[0] == 14980.0 and s.R.iloc[0] == 16.0)
    Dm = dict(D); Mm = dict(msec=T(9, 30) + 60.0 * np.arange(80), mo=np.full(80, 15000.0), mh=np.full(80, 15010.0), ml=np.full(80, 14990.0), mc=np.full(80, 15000.0))
    sg1 = day_sigma(D, Mm); L1 = day_levels(D, Mm, 15100.0, 14990.0, np.nan, np.nan); a1 = day_signals(D, L1, sg1, N0, THETA0, [BL_10]); k = 108
    D2 = {kk: v.copy() for kk, v in D.items()}; M2 = {kk: v.copy() for kk, v in Mm.items()}
    for kk, sh in (('o', 7), ('h', 60), ('l', -60), ('c', -33)):
        D2[kk][k + 1:] += sh
    D2['buy'][k + 1:] = 0.0; D2['dur'][k + 1:] *= 3; fut = (M2['msec'] + 60) > D['sec'][k]; M2['mh'][fut] += 100; M2['ml'][fut] -= 100; M2['mc'][fut] += 40
    L2 = day_levels(D2, M2, 15100.0, 14990.0, np.nan, np.nan); a2 = day_signals(D2, L2, day_sigma(D2, M2), N0, THETA0, [BL_10])
    cols = [c for c in a1.columns if c != 'reason']; x1, x2 = a1[a1.bar <= k].reset_index(drop=True), a2[a2.bar <= k].reset_index(drop=True)
    chk('no lookahead: mutating every later bar / unclosed minute leaves earlier features and audit rows identical', len(x1) > 0 and x1[cols].equals(x2[cols]) and (x1.reason == x2.reason).all())
    L = {kk: v.copy() for kk, v in LV.items()}; L['vwap_rth'][:] = 14991.0; b = day_signals(D, L, sig, N0, THETA0, [BL_10]); chk('priority: PD low beats RTH VWAP; the loser is LOWER_PRIORITY', (b[b.reason == 'SIGNAL'].level == 'pd_l').all() and 'LOWER_PRIORITY' in set(b.reason))
    L = {kk: np.full(len(sig), np.nan) for kk in NAMES}; L['ib_l'][:] = 14991.0; L['ib_h'][:] = 14993.0; L['pd_l'][:] = 14990.0; b = day_signals(D, L, sig, N0, THETA0, [BL_10])
    chk('tie at equal priority: nearest to the close (IB high 14993 over IB low 14991), IB over PD', b[b.reason == 'SIGNAL'].level.tolist() == ['ib_h'])
    F, LF = flip(D, LV); f = day_signals(F, LF, sig, N0, THETA0, [BL_10]); fs = f[f.reason == 'SIGNAL']
    chk('mirror symmetry: price-flipped session gives the mirrored short (same bar, pd_h, mirrored stop / limit)', len(fs) == 1 and fs.bar.iloc[0] == 108 and fs.side.iloc[0] == -1 and fs.level.iloc[0] == 'pd_h' and fs.stop.iloc[0] == 30000 - s.stop.iloc[0] and fs.limit.iloc[0] == 30000 - s.limit.iloc[0])
    Di = dict(sec=T(9, 30) + 60.0 * np.arange(1, 101), dur=np.full(100, 60.0), o=np.full(100, 100.0), h=np.full(100, 101.0), l=np.full(100, 99.0), c=np.full(100, 100.0), buy=np.full(100, 250.0))
    Mi = dict(msec=T(9, 30) + 60.0 * np.arange(100), mh=np.r_[np.full(60, 105.0), np.full(40, 120.0)], ml=np.r_[np.full(60, 95.0), np.full(40, 80.0)]); Li = day_levels(Di, Mi, np.nan, np.nan, np.nan, np.nan)
    chk('IB high / low exist only from the bar ending at 10:30:00 (value from minutes 09:30-10:29 only)', np.isnan(Li['ib_h'][Di['sec'] < T(10, 30)]).all() and (Li['ib_h'][Di['sec'] >= T(10, 30)] == 105.0).all() and (Li['ib_l'][Di['sec'] >= T(10, 30)] == 95.0).all())
    cf = pick(pd.DataFrame({'bar': [5, 5], 'side': [1, -1], 'tier': [1, 1], 'dist': [1.0, 1.0], 'reason': ['CAND', 'CAND']})); chk('long and short on one bar: both CONFLICT_DUAL_SIGNAL', (cf.reason == 'CONFLICT_DUAL_SIGNAL').all())
    ts = 1000 + 0.1 * np.arange(8); sg = dict(side=1, end_sec=1000.0, close=15000.0, limit=15002.0, stop=14990.0, R=10.0)
    r = walk_ticks(ts, np.array([15000, 14995, 14989, 15020, 15020, 15020, 15020, 15020.]), sg, 0.0, 2000.0); chk('gapped stop fills at the market tick (14989), not the stop (14990)', r['why'] == 'STOP' and r['exit'] == 14989.0 and r['gross'] == -11.0)
    r = walk_ticks(ts, np.array([15000, 15010, 15018, 14980, 14980, 14980, 14980, 14980.]), sg, 0.0, 2000.0); chk('target traded first on the ticks: target fills at the target (15017.5)', r['why'] == 'TARGET' and r['exit'] == 15017.5 and r['gross'] == 17.5)
    r = walk_ticks(ts, np.array([15000, 14990, 15030, 15030, 15030, 15030, 15030, 15030.]), sg, 0.0, 2000.0); chk('stop touched at its price fills at the stop; later target does not matter', r['why'] == 'STOP' and r['exit'] == 14990.0)
    r = walk_ticks(ts, np.full(8, 15003.0), sg, 0.0, 2000.0); chk('IOC_CANCEL_CHASE: first tick beyond close + 0.35 sigma, no fill', r['status'] == 'IOC_CANCEL_CHASE')
    r = walk_ticks(ts, np.array([15000, 15000, 15000, 15000, 15001, 15001, 15001, 15001.]), sg, 0.25, 1000.5); chk('latency picks the first tick at/after bar end + latency; flat exit at the first tick at/after the flat time', r['status'] == 'FILLED' and r['fill_sec'] == ts[3] and r['why'] == 'TIME' and r['exit_sec'] == ts[5])
    ss = dict(sg, side=-1, limit=14998.0, stop=15010.0); r = walk_ticks(ts, np.array([15000, 15005, 15012, 14980, 14980, 14980, 14980, 14980.]), ss, 0.0, 2000.0); r2 = walk_ticks(ts, np.full(8, 14997.0), ss, 0.0, 2000.0)
    chk('short mirror on ticks: stop through 15010 fills at the tick (15012), a first tick below the sell limit cancels', r['why'] == 'STOP' and r['exit'] == 15012.0 and r['gross'] == -12.0 and r2['status'] == 'IOC_CANCEL_CHASE')
    st = DayState(); st.done(-5, 100.0, 10); chk('cool-down 10 bars after the exit bar; position blocks until the exit', st.blocked(20, 200.0) == 'COOLDOWN' and st.blocked(21, 200.0) == '' and st.blocked(30, 50.0) == 'IN_POSITION')
    st.done(-5, 300.0, 40); chk('two losses in a row lock the day', st.blocked(99, 999.0) == 'LOSS_LOCKOUT')
    st = DayState(); [st.done(5, 10.0 * i, i) for i in (1, 2, 3)]; chk('max 3 trades a day', st.blocked(999, 999.0) == 'MAX_TRADES'); st = DayState(); st.done(-460.0, 1.0, 1); chk('daily loss cap -$450', st.blocked(99, 99.0) == 'DAILY_CAP')
    Dr = dict(sec=np.arange(0, 2000.0, 10)); sgs = [dict(bar=b, end_sec=Dr['sec'][b], side=1, R=10.0, level='x') for b in (10, 15, 40, 42, 70)]
    out = run_arm(sgs, Dr, lambda s_, fl: dict(status='FILLED', exit_sec=s_['end_sec'] + 1, gross=-1.0, entry=1.0, exit=0.0, why='STOP'), SLIP_BASE, False)
    chk('run_arm: bar 15 in cool-down, bar 40 filled (loss 2), then locked out', [o['status'] for o in out] == ['FILLED', 'COOLDOWN', 'FILLED'] and run_arm(sgs[:1], Dr, lambda s_, fl: dict(status='FILLED', exit_sec=1.0, gross=1.0, entry=1, exit=2, why='T'), 2, True)[0]['q'] == 4)
    fx = lambda s_, fl: dict(status='FILLED', exit_sec=2.0, gross=1.0, entry=1, exit=2, why='T'); qa = lambda R: run_arm([dict(bar=1, end_sec=1.0, side=1, R=R, level='x')], Dr, fx, 2, True)[0]
    chk('Q sizing (spec 5.2): floor($180 / (2R + $2)), cap 4; 0 -> 1 if 2R + $2 <= $220, else none', qa(20.0)['q'] == 4 and qa(45.0)['q'] == 1 and qa(100.0)['q'] == 1 and qa(120.0)['status'] == 'Q_ZERO')
    bl, ff = day_blackouts(T(14, 0)); b2 = day_signals(D, LV, sig, N0, THETA0, [(D['sec'][108] - 1, D['sec'][108] + 1)]); cs = pd.read_csv(FOMC_CSV)
    chk('blackouts: 09:55-10:05 daily; FOMC release +-5 min, flat 13:58; a blackout bar is rejected; FOMC csv read', bl == [BL_10, (T(13, 55), T(14, 5))] and ff == T(13, 58) and (b2[b2.bar == 108].reason == 'BLACKOUT').all() and day_blackouts(None) == ([BL_10], None) and len(cs) > 100)
    chk('cost math: $4.00 baseline, $7.00 stressed a contract; 1 tick gross loses; 10 pts nets $16', cost_usd(1, 2) == 4.0 and cost_usd(1, 5) == 7.0 and cost_usd(2, 2) == 8.0 and net_usd(10, 1, 2) == 16.0 and net_usd(0.25, 1, 2) == -3.5)
    vah, val = value_area(np.array([100, 101, 101.0]), np.array([100, 100, 101.0]), np.array([100, 500, 100.0])); chk('value area: volume spread over each bar high-low ticks, 70% grown from the POC', (vah, val) == (100.75, 100.0))
    rg = np.random.default_rng(3); Dn = dict(sec=np.arange(1, 101) * 10.0, dur=np.full(100, 10.0), buy=rg.integers(0, 500, 100).astype(float), o=np.cumsum(rg.normal(size=100)).round(2), c=None, h=None, l=None)
    Dn['c'] = Dn['o'] + 1; Dn['h'], Dn['l'] = Dn['c'] + 2, Dn['o'] - 1; sy = synth_day(Dn, np.random.default_rng(4)); mf = minutes_from_bars(sy)
    chk('null synth: times / durations / buy kept, path chained, ranges valid, |returns| multiset kept; synthetic minutes aligned', (sy['buy'] == Dn['buy']).all() and np.allclose(sy['o'][1:], sy['c'][:-1]) and (sy['h'] >= np.maximum(sy['o'], sy['c'])).all() and (sy['l'] <= np.minimum(sy['o'], sy['c'])).all()
        and np.allclose(np.sort(np.abs(sy['c'] - sy['o'])), np.sort(np.abs(Dn['c'] - Dn['o']))) and mf['msec'][0] == 0.0 and len(mf['msec']) == 17)
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'dry': dry, 'null': null_stage, 'build': build_stage, 'sealed': sealed_stage}.get(stage, lambda: sys.exit('usage: level_absorb.py selftest | dry | null | build | sealed'))()
