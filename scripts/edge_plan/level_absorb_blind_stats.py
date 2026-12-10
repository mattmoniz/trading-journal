"""Row 427 addendum 3b: per-moment STATISTICS table (stats.json beside facts.json) for the 100 blind moments of scratch/neon_blind3 (spec: docs/LEVEL_ABSORB_500V_PREREG_20261209.md 'Addendum 3b').
Causality: every number of a moment uses the bars / minutes / ticks at or before the signal bar's end (the moment's own session is cut with BS.causal_view); history-based numbers use ONLY sessions strictly before the
moment's date (prior 250 sessions for the base rates, prior 20 for the volatility / delta / absorption / trade-size references), inside the build window 2016-10-03..2020-12-31 (build_ctx refuses anything later).
The base rates read outcome labels of earlier sessions: the EXPLORE look (tests 0) is logged before anything is read. Blinding: no date, side, touched-level name or rule side in the output.
Reuses level_absorb (build_ctx, prep_day, day_levels, day_sigma, roll_delta, tempo_z, atr14, atr_at, volume constants) and the sheet-3 builder (all_levels, pd_profile, prior_rth, ENTRY); the touch band is the builder's own
(scan_day inlines it, so it is mirrored here from the same LA.SW_LO / SW_HI constants and checked against every moment: its signal bar must be a touch bar of its level and side).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_absorb_blind_stats.py"""
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402
import level_absorb_blind_sheet as BS  # noqa: E402
import level_absorb_blind_sheet3 as BL  # noqa: E402

SCR = BL.SCR; KEYF = BL.KEY; LOOKF = SCR + 'stats3b_look.json'; OUT = BL.OUT; HIST_N, REF_N, Z90, ZERO = 250, 20, 1.6449, 1e-9
CTX = H = KEY = None
LEGEND = {
    'touched_level_base_rate': 'Over the prior 250 sessions (n_sessions says how many exist; early moments have fewer), how often a touch of THIS level type approached the same way was a rejection: price moved 1 ATR (the 1-min ATR14 at that touch) '
        'away from the level on the bounce side before moving 1 ATR through it, same session by 15:50 (ties / neither = not a rejection). One touch per approach episode (a re-touch counts only after price left by >= 1 ATR). '
        'unconditioned = all such touches; cell = same approach-speed tercile (slow/mid/fast, price change over the 5 bars before the touch toward the level in ATR, terciles from those sessions), same 0 / 1+ earlier touches of the level today, '
        'same time bucket (open 09:35-10:30, mid 10:30-14:00, late 14:00-15:40); by_* = each condition alone. rate / n / lo90-hi90 (Wilson 90% interval). n < 20 = thin, do not lean on it. A moving level (a VWAP) is almost always touched near the open, so for it by_prior_touches ~ unconditioned.',
    'volatility': 'atr1m_pts = 1-minute ATR14 now; atr_pct_vs_20d = its percentile (0-100, ties half) among the same clock time of the prior 20 sessions; atr_ratio_to_20d_median = now / that median. 2-hour size forecast: not available (no causal historical series).',
    'delta_z': 'd20 = rolling 20-bar delta / volume (the chart panel / 10,000); d20_z and bar_delta_z = z-score vs all 500V bars in the same clock hour (RTH part only) of the prior 20 sessions; *_pct = percentile in that pool. '
        'bar_delta = signal bar buy minus sell contracts. Signed like the chart (negative = selling).',
    'location': 'vwap_z = (close - RTH VWAP) / RMS of today\'s closed 1-minute closes around that VWAP; dist_to_level_atr = |close - touched level| / 1-min ATR14 (unsigned); pct_adr20_used = RTH range so far / mean RTH range of the prior 20 sessions x 100; '
        'range_position_pct = where the close sits in today\'s RTH range so far (0 = low, 100 = high).',
    'touches': 'episodes_before_this_one = earlier approach episodes of the touched level today (either direction); min_since_prev_episode_touch = minutes from the last touch of the previous episode to the signal bar end; '
        'min_in_this_episode = minutes since this episode\'s first touch bar ended (0 = first touch); touch_bars_in_episode = touch bars so far in this episode.',
    'absorption': 'log_lambda_ratio = ln(lambda_away / lambda_into), lambda = |price change| / |net aggressor volume| (contracts, floors 1 tick / 1 contract): into = the 5 bars before the signal bar, away = the signal bar. Large positive = the approach flow moved price little '
        'but the signal bar moved a lot per contract (absorption). pct_vs_20d_touches = percentile of that ratio among all level touches (any level) of the prior 20 sessions (ref_n of them).',
    'variance_ratio_5': 'VR(5) of the last 60 closed 1-minute returns: var(5-min returns) / (5 x var(1-min returns)). About 1 = random walk, above 1 = trending / persistent, below 1 = mean-reverting.',
    'acceptance': 'Over the current test episode (first touch bar to now), from ticks: share_seconds_beyond / share_volume_beyond = share of time / traded volume with price beyond the touched level on the far side from where price came; '
        'max_overshoot_atr = deepest push through the level in ATR (0 = never traded through); episode_minutes = length of the window.',
    'large_print_skew': 'Prints >= p90_size (90th percentile trade size, same clock hour, prior 20 sessions) over the test episode. large_bounce_minus_push = (bounce-direction large volume - push-direction large volume) / their sum (-1..1); '
        'bounce direction = aggressors that move price away from the touched level back the way it came, push = aggressors pushing into it. all_prints_bounce_minus_push = the same over all prints (baseline). large_share_of_aggressive_volume = large prints\' share of all aggressive volume.'}


def R(x, k=3):
    return None if x is None or not np.isfinite(x) else round(float(x), k)


def wilson(k, n, z=Z90):
    """Rate with a Wilson interval (90% by default)."""
    if n == 0:
        return dict(rate=None, n=0, lo90=None, hi90=None)
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den; w = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return dict(rate=R(p), n=int(n), lo90=R(max(0.0, c - w)), hi90=R(min(1.0, c + w)))


def pct(ref, x):
    ref = np.asarray(ref, float); ref = ref[np.isfinite(ref)]
    return None if not len(ref) or not np.isfinite(x) else R(100 * ((ref < x).mean() + 0.5 * (ref == x).mean()), 1)


def zsc(ref, x):
    ref = np.asarray(ref, float); ref = ref[np.isfinite(ref)]
    return None if len(ref) < 2 or ref.std(ddof=1) == 0 or not np.isfinite(x) else R((x - ref.mean()) / ref.std(ddof=1), 2)


def tbucket(sec):
    return 'open' if sec < LA.T(10, 30) else ('mid' if sec < LA.T(14, 0) else 'late')


def log_look():
    """EXPLORE look (tests 0) BEFORE any outcome label is read; a rerun of this script reuses the id (same purpose, same family)."""
    if os.path.exists(LOOKF):
        return json.load(open(LOOKF))['id']
    payload = dict(family=LA.FAMILY, dataWindow='2016-10..2020-12 NQ build window', kind='EXPLORE', tests=0, script='scripts/edge_plan/level_absorb_blind_stats.py', prereg=LA.PREREG,
                   label='Row 427 addendum 3b: per-moment base rates and statistics for the 100 blind moments (causal, prior sessions only)',
                   commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=LA.REPO, capture_output=True, text=True).stdout.strip())
    r = subprocess.run(['node', os.path.join(LA.REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=LA.REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    i = json.loads(r.stdout.strip().splitlines()[-1])['id']; json.dump(dict(id=i), open(LOOKF, 'w')); return i


# ------------------------------------------------------------------ touches, episodes, outcome (one session; arrays may be cut at the signal bar)
def gates(D, sig, bl):
    """The builder's scan_day gate WITHOUT its delta pre-filter: finite features, >= 50 RTH bars, 09:35-15:40, no blackout. Returns (ok, m)."""
    sec = D['sec']; dt = LA.roll_delta(D['buy'], LA.N0); s = pd.Series(dt); pmin = s.shift(1).rolling(LA.K).min().to_numpy(); pmax = s.shift(1).rolling(LA.K).max().to_numpy()
    rth = (sec - D['dur']) >= LA.T(9, 30); m = np.cumsum(rth) * rth; z = LA.tempo_z(D['dur'], int(np.argmax(rth)) if rth.any() else None); inb = np.zeros(len(sec), bool)
    for a, b in bl:
        inb |= (sec >= a) & (sec < b)
    ok = np.isfinite(sig) & np.isfinite(dt) & np.isfinite(pmin) & np.isfinite(pmax) & np.isfinite(z) & (m >= LA.M_MIN) & (sec >= LA.T(9, 35)) & (sec <= LA.T(15, 40)) & ~inb
    return ok, m


def episodes(D, E, sig, m):
    """Approach episodes per (level, side): touch bars (builder band, bars <= t only) grouped so a new episode starts only after a close >= 1 sigma away from the level. Each: level, side, start, bars, prior
    (earlier episodes of that level today, either side)."""
    c, h, l = D['c'], D['h'], D['l']; A = np.column_stack([E[k] for k in BL.ENTRY]); base = np.isfinite(sig) & (m > 0); sg = sig[:, None]; out = []
    with np.errstate(invalid='ignore'):
        far = np.abs(c[:, None] - A) >= sg
        for side in (1, -1):
            sw = np.fmin(l, np.r_[np.nan, l[:-1]]) if side == 1 else np.fmax(h, np.r_[np.nan, h[:-1]])
            lo_b, hi_b = (A - LA.SW_LO * sg, A + LA.SW_HI * sg) if side == 1 else (A - LA.SW_HI * sg, A + LA.SW_LO * sg)
            touch = (sw[:, None] >= lo_b) & (sw[:, None] <= hi_b) & np.isfinite(A) & base[:, None]
            for j in np.nonzero(touch.any(0))[0]:
                tb = np.nonzero(touch[:, j])[0]; cf = np.cumsum(far[:, j]); new = np.r_[True, (cf[tb[1:] - 1] - cf[tb[:-1]]) > 0]; ep = np.cumsum(new) - 1
                out += [dict(level=BL.ENTRY[j], side=side, start=int(tb[ep == e][0]), bars=tb[ep == e]) for e in range(ep[-1] + 1)]
    for e in out:
        e['prior'] = sum(o['start'] < e['start'] for o in out if o['level'] == e['level'])
    return out


def outcome(D, i, lvl, sg, side):
    """True = rejection: after bar i (until 15:50) price reaches level + side*sigma (bounce side) strictly before level - side*sigma (through); same bar or neither = False."""
    j1 = int(np.searchsorted(D['sec'], LA.FLAT_EOD, 'right'))
    if j1 <= i + 1:
        return False
    h, l = D['h'][i + 1:j1], D['l'][i + 1:j1]; rej, thr = ((h >= lvl + sg), (l <= lvl - sg)) if side == 1 else ((l <= lvl - sg), (h >= lvl + sg))
    a = int(np.argmax(rej)) if rej.any() else 10 ** 9; b = int(np.argmax(thr)) if thr.any() else 10 ** 9
    return bool(a < b)


def absorb(D, i):
    """ln(lambda_away / lambda_into): into = the 5 bars before bar i, away = bar i; lambda = |price change| / |net aggressor volume| with floors (1 tick, 1 contract)."""
    into = max(abs(D['c'][i - 1] - D['o'][i - 5]), LA.TICK) / max(abs((2.0 * D['buy'][i - 5:i] - LA.VB).sum()), 1.0)
    away = max(abs(D['c'][i] - D['o'][i]), LA.TICK) / max(abs(2.0 * D['buy'][i] - LA.VB), 1.0)
    return float(np.log(away / into))


def day_hist(d):
    """History rows of one session: the first touch bar of every approach episode that passes the gate, with its approach speed, time bucket, prior-touch flag, outcome and absorption ratio."""
    D, M, LV, sig, bl, _ = LA.prep_day(CTX, d); E = BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX, d))); ok, m = gates(D, sig, bl); rows = []
    for e in episodes(D, E, sig, m):
        i, s = e['start'], e['side']
        if ok[i] and i >= 6:
            rows.append(dict(date=d, level=e['level'], side=s, speed=s * (D['c'][i - 6] - D['c'][i - 1]) / sig[i], tb=tbucket(D['sec'][i]), prior=min(e['prior'], 1),
                             rej=outcome(D, i, E[e['level']][i], sig[i], s), ratio=absorb(D, i)))
    return rows


# ------------------------------------------------------------------ ticks
def read_ticks(d, lo_s, hi_s):
    """Ticks of session d with lo_s < t <= hi_s (seconds since the 18:00 open): (t, price, size, sign)."""
    o = LA.ST.session_open_utc_us(d); f = os.path.join(LA.TICKS, d + '.parquet')
    if not os.path.exists(f):
        return None
    t = pq.read_table(f, columns=['ts_us', 'price', 'size', 'side'], filters=[('ts_us', '>', o + int(round(lo_s * 1e6))), ('ts_us', '<=', o + int(round(hi_s * 1e6)))]).to_pandas().sort_values('ts_us', kind='stable')
    return (t.ts_us.to_numpy() - o) / 1e6, t.price.to_numpy(float), t['size'].to_numpy(float), np.sign(t.side.to_numpy())


# ------------------------------------------------------------------ shared measures (moment() and the scan, level_absorb_scan.py, call these; arrays may be the whole session: every value at bar i uses bars <= i only)
def adr_used_series(D, a20):
    """Per bar: 100 x (RTH high so far - RTH low so far) / a20 (bars that started at or after 09:30); NaN before the first RTH bar or when a20 is NaN. Running max / min, so the value at bar i never sees a later bar."""
    rth = (D['sec'] - D['dur']) >= LA.T(9, 30); hh = np.maximum.accumulate(np.where(rth, D['h'], -np.inf)); ll = np.minimum.accumulate(np.where(rth, D['l'], np.inf))
    with np.errstate(invalid='ignore'):
        return np.where(np.isfinite(hh) & np.isfinite(ll), 100 * (hh - ll) / a20, np.nan)


def touch_stats(eps, ep, D, bar):
    """Touch counts of one episode `ep` of a level as of bar `bar` (touch bars after `bar` are ignored): earlier episodes of the same level (either side), minutes since the last of their touches, minutes in this episode, touch bars so far."""
    end = float(D['sec'][bar]); s0 = ep['start']; prev = [e for e in eps if e['level'] == ep['level'] and e['start'] < s0]; last = max((e['bars'][e['bars'] <= bar][-1] for e in prev), default=None)
    return dict(episodes_before_this_one=len(prev), min_since_prev_episode_touch=None if last is None else R((end - D['sec'][last]) / 60.0, 1), min_in_this_episode=R((end - D['sec'][s0]) / 60.0, 1),
                touch_bars_in_episode=int((ep['bars'] <= bar).sum()))


def atr_ref(CTX, p20, ends, cache=None):
    """1-minute ATR14 of each prior session in p20 at each time in `ends` (seconds; the last minute closed by then): array (len(p20), len(ends)); `cache` (dict date -> ATR array) saves recomputing."""
    ends = np.atleast_1d(np.asarray(ends, float)); rows = []
    for p in p20:
        mp = CTX['mins'][p]; a = None if cache is None else cache.get(p)
        if a is None:
            a = LA.atr14(mp['mh'], mp['ml'], mp['mc'])
            if cache is not None:
                cache[p] = a
        rows.append(LA.atr_at(mp['msec'], a, ends))
    return np.array(rows).reshape(len(p20), len(ends))


def delta_ref(CTX, p20, end):
    """Reference pools for the delta z-scores: D~(20) values and bar deltas (buy - sell) of every 500V bar in the same clock hour (RTH part) of the sessions in p20."""
    h0 = max(np.floor(end / 3600.0) * 3600.0, LA.T(9, 30)); dref, bref = [], []
    for p in p20:
        Dp = CTX['bars'][p]; s = (Dp['sec'] >= h0) & (Dp['sec'] < np.floor(end / 3600.0) * 3600.0 + 3600.0); dref += LA.roll_delta(Dp['buy'], LA.N0)[s].tolist(); bref += (2.0 * Dp['buy'][s] - LA.VB).tolist()
    return dref, bref


def episode_ticks(d, D, s0, end):
    """(t0, ticks) of the test episode: from the end of the bar before the episode's first touch bar (or that bar's start) to `end`; ticks = the read_ticks tuple or None."""
    t0 = float(D['sec'][s0 - 1]) if s0 > 0 else float(D['sec'][s0] - D['dur'][s0]); return t0, read_ticks(d, t0, end)


def acceptance(tk, t0, D, Lvl, side, sg, bar, end):
    """Acceptance beyond the level over the episode ticks `tk` (None / empty -> None); Lvl = the touched level's per-bar array."""
    if tk is None or not len(tk[0]):
        return None
    ts, px, sz, sd = tk; assert ts.max() <= end + 1e-6; Lv = Lvl[np.minimum(np.searchsorted(D['sec'], ts, 'left'), bar)]; beyond = side * (px - Lv) < 0; dts = np.diff(np.r_[ts, end])
    return dict(share_seconds_beyond=R(dts[beyond].sum() / dts.sum()) if dts.sum() > 0 else None, share_volume_beyond=R(sz[beyond].sum() / sz.sum()), max_overshoot_atr=R(max(0.0, np.nanmax(side * (Lv - px)) / sg), 2), episode_minutes=R((end - t0) / 60.0, 1))


def print_sizes(p20, end):
    """Trade sizes of every print in the same clock hour of the sessions in p20 (the pool the large-print cut is taken from)."""
    h0 = max(np.floor(end / 3600.0) * 3600.0, LA.T(9, 30)); pool = [read_ticks(p, h0, np.floor(end / 3600.0) * 3600.0 + 3600.0) for p in p20]
    return np.concatenate([x[2] for x in pool if x is not None and len(x[0])]) if any(x is not None and len(x[0]) for x in pool) else np.array([])


def large_print(tk, sizes, side):
    """Large-print skew of the episode ticks `tk` against the 90th percentile of `sizes` (None with no ticks or fewer than 1000 reference prints)."""
    if tk is None or not len(tk[0]) or len(sizes) < 1000:
        return None
    ts, px, sz, sd = tk; p90 = float(np.quantile(sizes, 0.9)); big = sz >= p90; ag = sd != 0; lf, lt = sz[big & (sd == side)].sum(), sz[big & (sd == -side)].sum(); af, at = sz[sd == side].sum(), sz[sd == -side].sum()
    return dict(p90_size=R(p90, 1), large_share_of_aggressive_volume=R((lf + lt) / sz[ag].sum()) if ag.any() else None, large_bounce_minus_push=R((lf - lt) / (lf + lt)) if lf + lt > 0 else None,
                all_prints_bounce_minus_push=R((af - at) / (af + at)) if af + at > 0 else None, n_large_prints=int(big.sum()))


def variance_ratio(mc, k=2):
    """VR(5) of the last 60 returns of the CLOSED 1-minute closes `mc` (oldest first; the caller has already cut them at the signal bar's end): var(5-minute returns) / (5 x var(1-minute returns)), ddof 1; None with fewer than 61 closes or a flat series. k = rounding digits."""
    if len(mc) < 61:
        return None
    cl = mc[-61:]; r1 = np.diff(cl); r5 = cl[5:] - cl[:-5]
    return R(r5.var(ddof=1) / (5 * r1.var(ddof=1)), k) if r1.var(ddof=1) > 0 else None


# ------------------------------------------------------------------ one moment
def moment(pid):
    k = KEY[pid]; d, bar, end, lvl, side = k['date'], k['bar'], k['end_sec'], k['level'], k['side']; days = CTX['days']; di = days.index(d); p250, p20 = days[max(0, di - HIST_N):di], days[max(0, di - REF_N):di]
    D, M = BS.causal_view(CTX, d, bar, end); assert len(D['sec']) == bar + 1 and M['msec'].max() + 60 <= end + 1e-6
    LV = LA.day_levels(D, M, *CTX['pd'][d], *CTX['va'][d]); sig = LA.day_sigma(D, M); E = BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX, d))); ok, m = gates(D, sig, CTX_BL(d)); sg = float(sig[bar]); c = float(D['c'][bar])
    assert ok[bar] and abs(sg - k['sigma']) < 1e-6 and abs(E[lvl][bar] - k['level_true']) < 1e-9
    eps = episodes(D, E, sig, m); ep = [e for e in eps if e['level'] == lvl and e['side'] == side and bar in e['bars']]; assert len(ep) == 1; ep = ep[0]; s0 = ep['start']; L = float(E[lvl][bar])
    # 1. base rates from the prior 250 sessions (strictly before d)
    S = H[(H.date < d) & (H.date >= (p250[0] if p250 else d)) & (H.level == lvl) & (H.side == side)]; n_sess = len(p250); spd = side * (D['c'][bar - 6] - D['c'][bar - 1]) / sg
    q = np.quantile(S.speed, [1 / 3, 2 / 3]) if len(S) >= 3 else None; lab = lambda x: 'slow' if x <= q[0] else ('mid' if x <= q[1] else 'fast')  # noqa: E731
    me = dict(speed=None if q is None else lab(spd), prior=int(min(ep['prior'], 1)), tb=tbucket(end)); sp_lab = None if q is None else S.speed.map(lab)
    by = {'speed': None if q is None else S[sp_lab == me['speed']], 'prior': S[S.prior == me['prior']], 'tb': S[S.tb == me['tb']]}
    ww = lambda X: wilson(int(X.rej.sum()), len(X)) if X is not None else wilson(0, 0)  # noqa: E731
    cell = S if q is None else S[(sp_lab == me['speed']) & (S.prior == me['prior']) & (S.tb == me['tb'])]
    base = dict(n_sessions=n_sess, unconditioned=ww(S), cell=dict(speed_tercile=me['speed'], touched_before_today='1+' if me['prior'] else '0', time_bucket=me['tb'], **ww(cell if q is not None else None)),
                by_speed=ww(by['speed']), by_prior_touches=ww(by['prior']), by_time=ww(by['tb']))
    # 2. volatility percentile (1-minute ATR14, same clock time, prior 20 sessions)
    ref = atr_ref(CTX, p20, [end])[:, 0] if p20 else []; rf = np.array([x for x in ref if np.isfinite(x)])
    vol = dict(atr1m_pts=R(sg, 2), atr_pct_vs_20d=pct(rf, sg), atr_ratio_to_20d_median=R(sg / np.median(rf), 2) if len(rf) else None, ref_sessions=len(rf), size_forecast_2h='not available')
    # 3. delta z-scores (same clock hour, RTH part, prior 20 sessions)
    dref, bref = delta_ref(CTX, p20, end)
    d20 = float(LA.roll_delta(D['buy'], LA.N0)[bar]); bd = float(2.0 * D['buy'][bar] - LA.VB)
    dz = dict(d20=R(d20, 4), d20_z=zsc(dref, d20), d20_pct=pct(dref, d20), bar_delta=R(bd, 0), bar_delta_z=zsc(bref, bd), bar_delta_pct=pct(bref, bd), ref_bars=int(np.isfinite(dref).sum()), ref_sessions=len(p20))
    # 4. location
    rth = (D['sec'] - D['dur']) >= LA.T(9, 30); rh, rl = float(D['h'][rth].max()), float(D['l'][rth].min()); a20 = BS.adr20(CTX, d); mm = M['msec'] >= LA.T(9, 30); vw = float(E['vwap_rth'][bar])
    rms = float(np.sqrt(np.mean((M['mc'][mm] - vw) ** 2))) if mm.sum() >= 10 and np.isfinite(vw) else np.nan
    loc = dict(vwap_z=R((c - vw) / rms, 2) if rms > 0 else None, dist_to_level_atr=R(abs(c - L) / sg, 2), pct_adr20_used=None if np.isnan(a20) else R(adr_used_series(D, a20)[bar], 1), range_position_pct=R(100 * (c - rl) / (rh - rl), 1) if rh > rl else None)
    # 5. touches of the level today
    tch = touch_stats(eps, ep, D, bar)
    # 6a. absorption (percentile among all touches of the prior 20 sessions)
    rr = absorb(D, bar); Hr = H[(H.date < d) & (H.date >= (p20[0] if p20 else d))]; ab = dict(log_lambda_ratio=R(rr, 2), pct_vs_20d_touches=pct(Hr.ratio.to_numpy(), rr), ref_n=int(len(Hr)))
    # 6b. variance ratio
    vr = variance_ratio(M['mc'])
    # 6c / 6d. test-episode ticks: acceptance and large-print skew
    t0, tk = episode_ticks(d, D, s0, end); acc = lp = None
    if tk is not None and len(tk[0]):
        acc = acceptance(tk, t0, D, E[lvl], side, sg, bar, end); lp = large_print(tk, print_sizes(p20, end), side)
    st = dict(touched_level_base_rate=base, volatility=vol, delta_z=dz, location=loc, touches=tch, absorption=ab, variance_ratio_5=vr, acceptance=acc, large_print_skew=lp)
    return pid, st, dict(date=d, hist_max=None if not len(S) else S.date.max(), hist_sessions_used=n_sess, p250_max=p250[-1] if p250 else None, p20_max=p20[-1] if p20 else None, hist_n=len(S), unc_k=int(S.rej.sum()))


def CTX_BL(d):
    return LA.day_blackouts(CTX['fomc'].get(d))[0]


def main():
    global CTX, H, KEY
    t0 = time.time(); look = log_look(); print('look', look, flush=True); KEY = json.load(open(KEYF)); CTX = LA.build_ctx(LA.BUILD); print(f'ctx {time.time() - t0:.0f}s, {len(CTX["days"])} sessions', flush=True)
    with Pool(2) as pool:
        H = pd.DataFrame([r for rs in pool.imap(day_hist, CTX['days'], chunksize=8) for r in rs])
    print(f'history rows {len(H)} {time.time() - t0:.0f}s; unconditioned rejection rate {H.rej.mean():.3f}', flush=True)
    with Pool(2) as pool:
        res = list(pool.imap(moment, sorted(KEY)))
    batches = {b: json.load(open(os.path.join(OUT, b, 'facts.json'))).keys() for b in sorted(os.listdir(OUT)) if b.startswith('batch')}; dbg = {}
    for b, ids in batches.items():
        json.dump(dict(_legend=LEGEND, **{pid: st for pid, st, _ in res if pid in ids}), open(os.path.join(OUT, b, 'stats.json'), 'w'), indent=1)
    for pid, _, g in res:
        dbg[pid] = g; assert g['p250_max'] is None or g['p250_max'] < g['date']; assert g['hist_max'] is None or g['hist_max'] < g['date']; assert g['p20_max'] is None or g['p20_max'] < g['date']
    for pid in ('U001', 'U050', 'U100'):
        print(pid, dbg[pid])
    print(f'done {time.time() - t0:.0f}s look {look}')


if __name__ == '__main__':
    main()
