"""Continuous-mining evidence engine, Build 1 (design: scratch/mining_design/opus_design.md sections 4.2-4.5 + neon_design.md 3.1).

Outcome-blind by construction: every function takes arrays the CALLER supplies; this module reads no data file and logs no look.
The calibration CLI (`--calibrate`) runs on synthetic nulls / plants only.

Pieces
- e-processes on per-SESSION sums (the unit of evidence is the day, cv-025: collapse cluster siblings first):
  * `mixture_eprocess`  one-sided normal-mixture (half-normal prior on mu > 0) with a PREDICTABLE plug-in SD (trailing sessions only).
  * `betting_eprocess`  Waudby-Smith / Ramdas style betting martingale on clipped, predictably-scaled day sums (fallback).
  * `block_sums`        5-session block sums for when AR(1) dependence breaks the day-level calibration.
- Cohort rules: `cohort_bars` (arm passes the first night e_i >= K / (q w_i); FWER <= q under any dependence by Ville + union bound),
  `ebh` (e-BH at the fixed cohort close, FDR <= q under arbitrary dependence).
- Twins: `placebo_difference` (real minus placebo-twin day sums, its own e-process must reach >= 5).
- Kill switch: `cusum_vs_zero` (Page CUSUM of standardised per-trade net P&L against the alive-edge reference: S = max(0, S + k - z),
  k = delta / 2, stop at h). Zero after costs is the economic reference (the A0.2 fix: never the unit's own trailing mean).
- Sizing: `n_max_sessions` (simulated p80 stopping time at an MDE) for futility / park dates.
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
CALIB_OUT = os.path.join(ROOT, 'scratch', 'mining', 'evidence_calibration.json')

MIN_HISTORY = 20          # sessions before any evidence accrues (the plug-in SD needs a history; predictable, so validity holds)
SD_WINDOW = 60            # trailing sessions for the plug-in SD
SD_FLOOR_FRAC = 0.05      # floor the plug-in SD at 5% of the running mean SD, so a run of zero days cannot explode z


# ----------------------------------------------------------------------------------------------------------------------- helpers
def _as2d(x):
    x = np.asarray(x, dtype=float)
    return (x[None, :], True) if x.ndim == 1 else (x, False)


def predictable_sd(x, window=SD_WINDOW, min_history=MIN_HISTORY):
    """sd[:, t] uses x[:, :t] only (strictly before t). NaN until min_history FINITE sessions exist in the window.
    NaN sessions (gaps) are skipped, never propagated (J202: a raw cumsum let one NaN poison every later sd)."""
    x2, one = _as2d(x)
    p, n = x2.shape
    fx = np.isfinite(x2)
    xz = np.where(fx, x2, 0.0)
    c0 = np.concatenate([np.zeros((p, 1)), np.cumsum(fx, axis=1)], axis=1)
    c1 = np.concatenate([np.zeros((p, 1)), np.cumsum(xz, axis=1)], axis=1)
    c2 = np.concatenate([np.zeros((p, 1)), np.cumsum(xz * xz, axis=1)], axis=1)
    t = np.arange(n)
    lo = np.maximum(0, t - window)
    cnt = (c0[:, t] - c0[:, lo]).astype(float)
    s1 = c1[:, t] - c1[:, lo]
    s2 = c2[:, t] - c2[:, lo]
    with np.errstate(invalid='ignore', divide='ignore'):
        var = (s2 - s1 * s1 / cnt) / (cnt - 1)
    sd = np.sqrt(np.maximum(var, 0.0))
    sd[cnt < max(min_history, 2)] = np.nan
    # floor: a fraction of the running MEAN of the plug-in SDs so far (each sd[:, j] is itself predictable, so this is too)
    fin = np.isfinite(sd)
    csd = np.cumsum(np.where(fin, sd, 0.0), axis=1)
    ccnt = np.maximum(np.cumsum(fin, axis=1), 1)
    sd = np.where(fin, np.maximum(sd, SD_FLOOR_FRAC * csd / ccnt), np.nan)
    return sd[0] if one else sd


# ----------------------------------------------------------------------------------------------------------------------- e-processes
def mixture_eprocess(day_sums, tau=0.25, sd=None):
    """One-sided normal-mixture e-process for H0: mean day sum <= 0.

    z_t = x_t / sd_t (predictable plug-in). Mixing density on mu (in SD units) is half-normal(tau) on mu > 0:
        E_n = 2 / (tau sqrt(a)) * exp(b^2 / (2a)) * Phi(b / sqrt(a)),   a = n + 1/tau^2,  b = sum z.
    Exact supermartingale for Gaussian z with known scale; heavy tails / AR(1) / plug-in error are what --calibrate measures.
    tau = the target effect in day-SD units (Opus: mixing SD = the target effect). Returns E per session (1.0 before history)."""
    x2, one = _as2d(day_sums)
    s = predictable_sd(x2) if sd is None else _as2d(sd)[0]
    ok = np.isfinite(s) & (s > 0)
    z = np.where(ok, x2 / np.where(ok, s, 1.0), 0.0)
    n = np.cumsum(ok, axis=1).astype(float)
    b = np.cumsum(z, axis=1)
    a = n + 1.0 / tau ** 2
    loge = math.log(2.0) - math.log(tau) - 0.5 * np.log(a) + b * b / (2 * a) + norm.logcdf(b / np.sqrt(a))
    e = np.where(n > 0, np.exp(np.minimum(loge, 700.0)), 1.0)
    return e[0] if one else e


def betting_eprocess(day_sums, clip_c=2.0, lam_max=0.9, sd=None, sd_window=SD_WINDOW, min_history=MIN_HISTORY, warmup=5, clip_lo=None,
                     clip_hi=None):
    """Betting martingale K_t = prod (1 + lam_t y_t), y_t = clip(x_t / (c sd_t), -1, 1), lam_t predictable aGRAPA in [0, lam_max].
    Defaults clip_c 2 / lam_max 0.9 chosen on synthetic calibration 12-02 (worst null 2.8% at bar 20 on blocks; faster than 3 / 0.5).
    Symmetric clipping keeps the null clipped mean <= 0 only for SYMMETRIC or RIGHT-skewed sums (J202: it biases LEFT-skewed nulls,
    many small wins + rare big losses, upward). For left-skewed payoffs clip asymmetrically: x / s clipped to [-clip_lo, +clip_hi],
    then scaled into [-1, 1] by the larger bound (see `score_for_payoff`)."""
    if not lam_max < 1.0:
        raise ValueError('lam_max must be < 1 (1 + lam y must stay > 0)')
    x2, one = _as2d(day_sums)
    s = predictable_sd(x2, window=sd_window, min_history=min_history) if sd is None else _as2d(sd)[0]
    ok = np.isfinite(s) & (s > 0) & np.isfinite(x2)
    lo_b = clip_c if clip_lo is None else clip_lo
    hi_b = clip_c if clip_hi is None else clip_hi
    zz = np.where(ok, np.nan_to_num(x2) / np.where(ok, s, 1.0), 0.0)
    y = np.clip(zz, -lo_b, hi_b) / max(lo_b, hi_b)
    p, n = y.shape
    logk = np.zeros((p, n))
    acc = np.zeros(p)
    m1 = np.zeros(p)
    m2 = np.zeros(p)
    k = np.zeros(p)
    for t in range(n):
        mu = np.where(k > 0, m1 / np.maximum(k, 1), 0.0)
        v = np.where(k > 0, m2 / np.maximum(k, 1), 1.0)             # uncentred E[y^2] = var + mu^2 already (J202 fix)
        lam = np.clip(mu / np.maximum(v, 1e-9), 0.0, lam_max)
        lam = np.where(k >= warmup, lam, 0.0)            # no bet before `warmup` informative units
        acc = acc + np.log1p(lam * y[:, t])
        logk[:, t] = acc
        upd = ok[:, t]
        m1 = m1 + np.where(upd, y[:, t], 0.0)
        m2 = m2 + np.where(upd, y[:, t] ** 2, 0.0)
        k = k + upd
    e = np.exp(np.minimum(logk, 700.0))
    return e[0] if one else e


def betting_block5(day_sums, **kw):
    """THE DEFAULT forward evidence score. Betting e-process on 5-session block sums, block SD window 24 (120 sessions),
    6-block history, 3-block bet warm-up. Synthetic calibration 12-02: the only family valid in all 12 null cells (AR(1) phi up to
    0.4, 70% no-fire days, vol switch; worst false pass 3.7% at bar 20). The day-level normal mixture FAILED (up to 32%) on
    zero-heavy and autocorrelated days, so the design's 'mixture' sample sizes are optimistic: $10 / trade at 6 fires / day needs a
    median ~180 sessions here (p80 ~240), $20 ~115. Index i of the output = block i (sessions 5i..5i+4)."""
    kw.setdefault('sd_window', 24)
    kw.setdefault('min_history', 6)
    kw.setdefault('warmup', 3)
    return betting_eprocess(block_sums(day_sums, 5), **kw)


def betting_block10_asym(day_sums, **kw):
    """Score for LEFT-skewed payoffs (J202 b10_asym3_1.5): 10-session blocks, clip [-3, +1.5] SD, SD window 12 blocks, 4-block
    history, 1-block warm-up, lam_max 0.95. Valid on the 12 null cells + 1500-session + 1-fire/day + 6 skewed nulls (J202); slower."""
    for k_, v_ in dict(sd_window=12, min_history=4, warmup=1, lam_max=0.95, clip_lo=3.0, clip_hi=1.5).items():
        kw.setdefault(k_, v_)
    return betting_eprocess(block_sums(day_sums, 10), **kw)


PAYOFF_SHAPES = ('symmetric_or_right', 'left')
BLOCK_OF_SCORE = {'symmetric_or_right': 5, 'left': 10}


def payoff_shape_from_exit(target_pts, stop_pts):
    """Outcome-blind payoff shape from the FROZEN exit geometry at registration: a target smaller than the stop (high win rate,
    rare big losses) is left-skewed. Rules without a fixed target / stop declare their shape on the card; unknown -> 'left'
    (the conservative score)."""
    if not (target_pts and stop_pts) or target_pts <= 0 or stop_pts <= 0:
        return 'left'
    return 'left' if target_pts < stop_pts else 'symmetric_or_right'


def score_for_payoff(day_sums, shape):
    """The registered evidence score for a card: returns (e per block, block length in sessions)."""
    if shape not in PAYOFF_SHAPES:
        raise ValueError(f'shape must be one of {PAYOFF_SHAPES}')
    e = betting_block5(day_sums) if shape == 'symmetric_or_right' else betting_block10_asym(day_sums)
    return e, BLOCK_OF_SCORE[shape]


def block_sums(day_sums, block=5):
    """Non-overlapping block sums (drops the incomplete tail block). Use when AR(1) day dependence breaks calibration."""
    x2, one = _as2d(day_sums)
    nb = x2.shape[1] // block
    out = x2[:, :nb * block].reshape(x2.shape[0], nb, block).sum(axis=2)
    return out[0] if one else out


def placebo_difference(real_day_sums, placebo_day_sums, shape='left'):
    """e-process on (real - placebo twin) day sums with the CALIBRATED score (J202: the day mixture had 48% false passes at bar 5).
    The difference of two payoffs has no registered shape, so the default is the conservative 'left' score. PASS needs >= 5."""
    return score_for_payoff(np.asarray(real_day_sums, float) - np.asarray(placebo_day_sums, float), shape)[0]


def first_crossing(e, bar):
    """Index of the first session with e >= bar (NaN-safe), or -1."""
    e2, one = _as2d(e)
    if e2.shape[1] == 0:                       # fewer sessions than one score block (e.g. < 10 for 'left'): nothing crossed yet
        idx = np.full(e2.shape[0], -1)          # (2026-12-03 C5 plumbing: argmax of an empty axis raised)
        return int(idx[0]) if one else idx
    hit = e2 >= bar
    idx = np.where(hit.any(axis=1), hit.argmax(axis=1), -1)
    return int(idx[0]) if one else idx


# ----------------------------------------------------------------------------------------------------------------------- cohort rules
def normalise_weights(w):
    w = np.asarray(w, float)
    return w * len(w) / w.sum()


def cohort_bars(weights, q=0.10):
    """Per-arm anytime bar K / (q w_i) with weights normalised to sum to K (class A 2, B 1, C 0.5 before normalising)."""
    w = np.asarray(weights, float)
    if not len(w) or np.any(~np.isfinite(w)) or np.any(w <= 0):
        raise ValueError('weights must be a non-empty array of positive numbers')
    w = normalise_weights(w)
    return len(w) / (q * w)


def ebh(evalues, q=0.10):
    """e-BH (Wang & Ramdas 2022): reject the k* largest, k* = max{k : e_(k) >= K / (q k)}. Returns a boolean mask.
    Pass ALL K arms of the cohort, including ones that already passed or stopped (J202: running it on the open arms only
    double-spends q)."""
    e = np.asarray(evalues, float)
    K = len(e)
    order = np.argsort(-e)
    kstar = 0
    for k in range(1, K + 1):
        if e[order[k - 1]] >= K / (q * k):
            kstar = k
    rej = np.zeros(K, bool)
    rej[order[:kstar]] = True
    return rej


# ----------------------------------------------------------------------------------------------------------------------- kill switch
def cusum_vs_zero(pnl, delta, h, sd=None, sd_window=200, winsor=3.5):
    """Page CUSUM for 'the edge (mean `delta` per trade, in P&L units, e.g. $) has gone to <= 0 after costs'.
    Increment = (delta / 2 - x_t) / sd_t, winsorised at +-`winsor` (Neon 4.4: one freak trade cannot trip it); S_t = max(0, S + inc);
    stop when S >= h. The alive reference is in DOLLARS (J202: an SD-unit reference falsely stopped a steady $10 edge whose SD doubled);
    the SD (predictable trailing per-trade SD if not given) only scales. Zero after costs is the economic reference, never the
    unit's own trailing mean (the A0.2 fix). Returns (S path, first stop index or -1)."""
    x2, one = _as2d(pnl)
    if sd is None:
        # fast-up / slow-down predictable SD: max(trailing sd_window, trailing 30). J202 + 12-02 check: SD $80 -> $160 with a steady
        # +$10 edge gave 45% false stops in trades 300-500 on the 200-trade SD, 32% fast-up, 27% with the true SD (the floor: a
        # noisier edge IS harder to tell from zero); dead-edge median stop unchanged (153 vs 157 trades).
        slow = predictable_sd(x2, window=sd_window, min_history=30)
        fast = predictable_sd(x2, window=30, min_history=10)
        s = np.where(np.isfinite(slow), np.fmax(slow, fast), np.nan)
    else:
        s = np.broadcast_to(np.asarray(sd, float), x2.shape)
    ok = np.isfinite(s) & (s > 0) & np.isfinite(x2)
    inc = np.where(ok, (delta / 2.0 - np.nan_to_num(x2)) / np.where(ok, s, 1.0), 0.0)
    if winsor:
        inc = np.clip(inc, -winsor, winsor)
    S = np.zeros_like(inc)
    acc = np.zeros(inc.shape[0])
    for t in range(inc.shape[1]):
        acc = np.where(ok[:, t], np.maximum(0.0, acc + inc[:, t]), acc)
        S[:, t] = acc
    stop = first_crossing(S, h)
    return (S[0], int(stop)) if one else (S, stop)


# ----------------------------------------------------------------------------------------------------------------------- synthetic generators
def synth_day_sums(rng, n_paths, n_sessions, fires_per_day=6.0, trade_sd=80.0, mean_per_trade=0.0, zero_share=0.0,
                   phi=0.0, vol_switch=False, df=4):
    """Day sums of t(df) trades (scaled to trade_sd), Poisson fire counts, a share of no-fire days, AR(1) day-level effect, and an
    optional vol regime switch (SD x2 for the middle third). Mean per trade is added per fire, so the day mean = n_fires x mean."""
    n_f = rng.poisson(fires_per_day, size=(n_paths, n_sessions))
    if zero_share > 0:
        n_f = np.where(rng.random((n_paths, n_sessions)) < zero_share, 0, np.maximum(n_f, 1))
    tscale = trade_sd / math.sqrt(df / (df - 2))
    # sum of n t-draws: draw per fire would be large; use the exact sum via normal-variance mixture per fire count bucket
    tot = np.zeros((n_paths, n_sessions))
    maxf = int(n_f.max()) if n_f.size else 0
    for j in range(maxf):
        draw = rng.standard_t(df, size=(n_paths, n_sessions)) * tscale
        tot += np.where(n_f > j, draw, 0.0)
    vol = np.ones(n_sessions)
    if vol_switch:
        vol[n_sessions // 3: 2 * n_sessions // 3] = 2.0
    tot = tot * vol
    if phi:
        # AR(1) on the day-level noise, variance-preserving
        out = np.empty_like(tot)
        out[:, 0] = tot[:, 0]
        c = math.sqrt(1 - phi * phi)
        for t in range(1, n_sessions):
            out[:, t] = phi * out[:, t - 1] + c * tot[:, t]
        tot = out
    return tot + n_f * mean_per_trade, n_f


def synth_two_point(rng, n_paths, n_sessions, fires_per_day, win, p_win, mean_per_trade=0.0, zero_share=0.0):
    """Skewed per-trade payoffs (target / stop style): +win w.p. p_win, else the loss that makes the mean `mean_per_trade`.
    win > 0 with small p_win = right-skewed; small win with large p_win = left-skewed (J202 nulls R1-R3 / L1-L3)."""
    loss = (mean_per_trade - p_win * win) / (1 - p_win)
    n_f = rng.poisson(fires_per_day, size=(n_paths, n_sessions))
    if zero_share > 0:
        n_f = np.where(rng.random((n_paths, n_sessions)) < zero_share, 0, np.maximum(n_f, 1))
    wins = rng.binomial(n_f, p_win)
    return wins * win + (n_f - wins) * loss, n_f


# ----------------------------------------------------------------------------------------------------------------------- sizing
def n_max_sessions(mde_per_trade, fires_per_day, bar, trade_sd=80.0, zero_share=0.0, n_paths=1500, horizon=1500, pct=80, seed=7,
                   shape='symmetric_or_right'):
    """Simulated p`pct` session at which the DEFAULT score (betting_block5) first reaches `bar` when the true edge equals the MDE
    (t4 trades). Paths that never cross by `horizon` count as horizon, so the answer is conservative. Used as the futility / park
    date: an arm that has not crossed by n_max is parked as 'no edge of $MDE or more'."""
    rng = np.random.default_rng(seed)
    x, _ = synth_day_sums(rng, n_paths, horizon, fires_per_day, trade_sd, mde_per_trade, zero_share)
    e, blk = score_for_payoff(x, shape)
    idx = first_crossing(e, bar)
    t = np.where(idx >= 0, (idx + 1) * blk, horizon)
    return dict(n_max=int(np.percentile(t, pct)), median=int(np.median(t)), share_crossed=float(np.mean(idx >= 0)))


# ----------------------------------------------------------------------------------------------------------------------- calibration
NULL_CELLS = [dict(phi=phi, zero_share=zs, vol_switch=vs) for phi in (0.0, 0.2, 0.4) for zs in (0.0, 0.7) for vs in (False, True)]


SKEW_CELLS = [  # (label, fires_per_day, win, p_win, n_sessions)
    ('R1_fpd6', 6, 60.0, 0.3, 500), ('R2_fpd1', 1, 180.0, 0.1, 500),
    ('L1_fpd6', 6, 25.71, 0.7, 500), ('L2_fpd1_1500', 1, 20.0, 0.9, 1500), ('L3_fpd1_500', 1, 20.0, 0.95, 500),
    ('L3_fpd1_1500', 1, 20.0, 0.95, 1500), ('L3_fpd6', 6, 20.0, 0.95, 500)]
EXT_CELLS = [('phi4_z7_vs_1500', dict(phi=0.4, zero_share=0.7, vol_switch=True), 6, 1500),
             ('phi4_z7_vs_fpd1', dict(phi=0.4, zero_share=0.7, vol_switch=True), 1, 500)]
BARS = (20, 40, 80, 160)


def _fp_row(e, n_paths, label, score):
    emax = np.max(e, axis=1)
    row = dict(cell=label, score=score)
    for b in BARS:
        rate = float(np.mean(emax >= b))
        nom = 1.0 / b
        row[f'fp_{b}'] = round(rate, 5)
        row[f'ok_{b}'] = bool(rate <= nom + 1.96 * math.sqrt(nom * (1 - nom) / n_paths))
    return row


def calibrate(n_paths=4000, seed=251202):
    """False-pass rate under NIGHTLY monitoring of mean-zero nulls for both registered scores. Pass = rate <= 1 / bar + binomial
    slack (cv-120: 97.5% upper bound of Binomial(n_paths, 1/bar)). The left score must pass every cell; the symmetric score must pass
    every non-left cell (left-skewed arms are routed to the left score at registration)."""
    rng = np.random.default_rng(seed)
    rows = []
    for cell in NULL_CELLS:
        x, _ = synth_day_sums(rng, n_paths, 500, 6.0, 80.0, 0.0, **cell)
        lab = f"phi{cell['phi']}_z{cell['zero_share']}_vs{int(cell['vol_switch'])}"
        rows += [_fp_row(betting_block5(x), n_paths, lab, 'symmetric_or_right'), _fp_row(betting_block10_asym(x), n_paths, lab, 'left')]
    for lab, cell, fpd, n in EXT_CELLS:
        x, _ = synth_day_sums(rng, n_paths, n, fpd, 80.0, 0.0, **cell)
        rows += [_fp_row(betting_block5(x), n_paths, lab, 'symmetric_or_right'), _fp_row(betting_block10_asym(x), n_paths, lab, 'left')]
    for lab, fpd, win, pw, n in SKEW_CELLS:
        x, _ = synth_two_point(rng, n_paths, n, fpd, win, pw)
        rows.append(_fp_row(betting_block10_asym(x), n_paths, lab, 'left'))
        if lab.startswith('R'):
            rows.append(_fp_row(betting_block5(x), n_paths, lab, 'symmetric_or_right'))
        else:
            r = _fp_row(betting_block5(x), n_paths, lab, 'symmetric_or_right')
            r['informational_only'] = True                 # left payoffs never use this score
            rows.append(r)
    return rows


def power_check(seed=11):
    """Plants at sigma $80, 6 fires / session, bar 80 (class B), DEFAULT score: median trades to cross, beside Opus appendix A's
    mixture numbers ($10: 714, $20: 167), which assumed a score this calibration found invalid on realistic nulls."""
    res = {}
    for mde, ref in ((10.0, 714), (20.0, 167)):
        r = n_max_sessions(mde, 6.0, 80, n_paths=1000, horizon=1500, seed=seed)
        rl = n_max_sessions(mde, 6.0, 80, n_paths=1000, horizon=1500, seed=seed, shape='left')
        res[f'${int(mde)}'] = dict(median_sessions=r['median'], median_trades=r['median'] * 6, opus_mixture_median_trades=ref,
                                   p80_sessions=r['n_max'], left_score_median_sessions=rl['median'], left_score_p80_sessions=rl['n_max'],
                                   share_crossed=r['share_crossed'])
    return res


def cusum_arl(delta_usd=10.0, trade_sd=80.0, hs=(8, 12, 16), n_paths=2000, n=6000, seed=5):
    """ARL0 (mean trades to a false stop while the edge is alive at delta) and median trades to stop after the edge goes to 0,
    known SD, t4 tails. Opus appendix A: h 8 147 / 50, h 12 376 / 88, h 16 729 / 131."""
    rng = np.random.default_rng(seed)
    d = delta_usd / trade_sd
    tsc = 1.0 / math.sqrt(2.0)                                   # t4 scaled to unit SD
    alive = rng.standard_t(4, size=(n_paths, n)) * tsc + d
    dead = rng.standard_t(4, size=(n_paths, n)) * tsc
    res = {}
    for h in hs:
        _, s_alive = cusum_vs_zero(alive, d, h, sd=1.0)
        _, s_dead = cusum_vs_zero(dead, d, h, sd=1.0)
        ta = np.where(s_alive >= 0, s_alive + 1, n)
        td = np.where(s_dead >= 0, s_dead + 1, n)
        res[f'h{h}'] = dict(arl0_mean_trades=float(np.mean(ta)), censored_share=float(np.mean(s_alive < 0)),
                            median_trades_to_stop_dead=int(np.median(td)))
    return res


def main():
    ap = argparse.ArgumentParser(description='Mining evidence engine (synthetic calibration only; reads no outcomes)')
    ap.add_argument('--calibrate', action='store_true')
    ap.add_argument('--paths', type=int, default=4000)
    a = ap.parse_args()
    if not a.calibrate:
        ap.print_help()
        return
    cal = calibrate(n_paths=a.paths)
    summary = {}
    for sc in PAYOFF_SHAPES:
        rr = [r for r in cal if r['score'] == sc and not r.get('informational_only')]
        summary[sc] = dict(all_ok=all(r[f'ok_{b}'] for r in rr for b in BARS), n_cells=len(rr),
                           worst={b: max(r[f'fp_{b}'] for r in rr) for b in BARS},
                           failing=[r['cell'] for r in rr if not all(r[f'ok_{b}'] for b in BARS)])
    out = dict(generated_by='scripts/mining/evidence.py --calibrate', synthetic_only=True, n_paths=a.paths, cells=cal, summary=summary,
               power=power_check(), cusum=cusum_arl())
    os.makedirs(os.path.dirname(CALIB_OUT), exist_ok=True)
    with open(CALIB_OUT, 'w') as f:
        json.dump(out, f, indent=1)
    print(json.dumps(dict(summary=summary, power=out['power'], cusum=out['cusum']), indent=1))


if __name__ == '__main__':
    sys.exit(main())
