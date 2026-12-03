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
    """sd[:, t] uses x[:, :t] only (strictly before t). NaN until min_history sessions exist."""
    x2, one = _as2d(x)
    p, n = x2.shape
    c1 = np.concatenate([np.zeros((p, 1)), np.cumsum(x2, axis=1)], axis=1)
    c2 = np.concatenate([np.zeros((p, 1)), np.cumsum(x2 * x2, axis=1)], axis=1)
    t = np.arange(n)
    lo = np.maximum(0, t - window)
    cnt = (t - lo).astype(float)
    s1 = c1[:, t] - c1[:, lo]
    s2 = c2[:, t] - c2[:, lo]
    with np.errstate(invalid='ignore', divide='ignore'):
        var = (s2 - s1 * s1 / cnt) / (cnt - 1)
    sd = np.sqrt(np.maximum(var, 0.0))
    sd[:, t < min_history] = np.nan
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


def betting_eprocess(day_sums, clip_c=2.0, lam_max=0.9, sd=None, sd_window=SD_WINDOW, min_history=MIN_HISTORY, warmup=5):
    """Betting martingale K_t = prod (1 + lam_t y_t), y_t = clip(x_t / (c sd_t), -1, 1), lam_t predictable aGRAPA in [0, lam_max].
    Defaults clip_c 2 / lam_max 0.9 chosen on synthetic calibration 12-02 (worst null 2.8% at bar 20 on blocks; faster than 3 / 0.5).
    Valid for H0 mean <= 0 when clipping keeps the null mean <= 0 (symmetric or left-skewed day sums); calibrate otherwise."""
    x2, one = _as2d(day_sums)
    s = predictable_sd(x2, window=sd_window, min_history=min_history) if sd is None else _as2d(sd)[0]
    ok = np.isfinite(s) & (s > 0)
    y = np.where(ok, np.clip(x2 / (clip_c * np.where(ok, s, 1.0)), -1.0, 1.0), 0.0)
    p, n = y.shape
    logk = np.zeros((p, n))
    acc = np.zeros(p)
    m1 = np.zeros(p)
    m2 = np.zeros(p)
    k = np.zeros(p)
    for t in range(n):
        mu = np.where(k > 0, m1 / np.maximum(k, 1), 0.0)
        v = np.where(k > 0, m2 / np.maximum(k, 1), 1.0)
        lam = np.clip(mu / np.maximum(v + mu * mu, 1e-9), 0.0, lam_max)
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
    return betting_eprocess(block_sums(day_sums, 5), sd_window=24, min_history=6, warmup=3, **kw)


def block_sums(day_sums, block=5):
    """Non-overlapping block sums (drops the incomplete tail block). Use when AR(1) day dependence breaks calibration."""
    x2, one = _as2d(day_sums)
    nb = x2.shape[1] // block
    out = x2[:, :nb * block].reshape(x2.shape[0], nb, block).sum(axis=2)
    return out[0] if one else out


def placebo_difference(real_day_sums, placebo_day_sums, **kw):
    """e-process on (real - placebo twin) day sums; the design requires this >= 5 at a PASS."""
    return mixture_eprocess(np.asarray(real_day_sums, float) - np.asarray(placebo_day_sums, float), **kw)


def first_crossing(e, bar):
    """Index of the first session with e >= bar (NaN-safe), or -1."""
    e2, one = _as2d(e)
    hit = e2 >= bar
    idx = np.where(hit.any(axis=1), hit.argmax(axis=1), -1)
    return int(idx[0]) if one else idx


# ----------------------------------------------------------------------------------------------------------------------- cohort rules
def normalise_weights(w):
    w = np.asarray(w, float)
    return w * len(w) / w.sum()


def cohort_bars(weights, q=0.10):
    """Per-arm anytime bar K / (q w_i) with weights normalised to sum to K (class A 2, B 1, C 0.5 before normalising)."""
    w = normalise_weights(weights)
    return len(w) / (q * w)


def ebh(evalues, q=0.10):
    """e-BH (Wang & Ramdas 2022): reject the k* largest, k* = max{k : e_(k) >= K / (q k)}. Returns a boolean mask."""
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
def cusum_vs_zero(pnl, delta_sd, h, sd=None, sd_window=None):
    """Page CUSUM for 'the edge (mean delta_sd SD per trade) has gone to <= 0 after costs'.
    z = pnl / sd (sd predictable: trailing per-trade SD if not given). S_t = max(0, S_{t-1} + k - z_t), k = delta_sd / 2; stop when S >= h.
    Returns (S path, index of the first stop or -1). Zero is the economic reference, never the unit's own trailing mean."""
    x2, one = _as2d(pnl)
    if sd is None:
        s = predictable_sd(x2, window=sd_window or 200, min_history=30)
    else:
        s = np.broadcast_to(np.asarray(sd, float), x2.shape)
    ok = np.isfinite(s) & (s > 0)
    z = np.where(ok, x2 / np.where(ok, s, 1.0), 0.0)
    k = delta_sd / 2.0
    S = np.zeros_like(z)
    acc = np.zeros(z.shape[0])
    for t in range(z.shape[1]):
        acc = np.where(ok[:, t], np.maximum(0.0, acc + k - z[:, t]), acc)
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


# ----------------------------------------------------------------------------------------------------------------------- sizing
def n_max_sessions(mde_per_trade, fires_per_day, bar, trade_sd=80.0, zero_share=0.0, n_paths=1500, horizon=1500, pct=80, seed=7):
    """Simulated p`pct` session at which the DEFAULT score (betting_block5) first reaches `bar` when the true edge equals the MDE
    (t4 trades). Paths that never cross by `horizon` count as horizon, so the answer is conservative. Used as the futility / park
    date: an arm that has not crossed by n_max is parked as 'no edge of $MDE or more'."""
    rng = np.random.default_rng(seed)
    x, _ = synth_day_sums(rng, n_paths, horizon, fires_per_day, trade_sd, mde_per_trade, zero_share)
    idx = first_crossing(betting_block5(x), bar)
    t = np.where(idx >= 0, (idx + 1) * 5, horizon)
    return dict(n_max=int(np.percentile(t, pct)), median=int(np.median(t)), share_crossed=float(np.mean(idx >= 0)))


# ----------------------------------------------------------------------------------------------------------------------- calibration
NULL_CELLS = [dict(phi=phi, zero_share=zs, vol_switch=vs) for phi in (0.0, 0.2, 0.4) for zs in (0.0, 0.7) for vs in (False, True)]


def calibrate(n_paths=4000, n_sessions=500, seed=251202, fires_per_day=6.0, tau=0.25):
    """False-pass rate under NIGHTLY monitoring of mean-zero nulls, per cell, for the mixture and betting e-processes, at the
    single bar (20) and the cohort bars (40 / 80 / 160). Pass criterion: rate <= 1 / bar + binomial slack (cv-120: 97.5% upper
    bound of a Binomial(n_paths, 1/bar))."""
    rng = np.random.default_rng(seed)
    bars = [20, 40, 80, 160]
    out = []
    for cell in NULL_CELLS:
        x, _ = synth_day_sums(rng, n_paths, n_sessions, fires_per_day, 80.0, 0.0, **cell)
        row = dict(cell)
        for name, fn in (('mixture', lambda v: mixture_eprocess(v, tau=tau)), ('betting', betting_eprocess),
                         ('mixture_block5', lambda v: mixture_eprocess(block_sums(v, 5), tau=tau * math.sqrt(5))),
                         ('betting_block5', betting_block5)):
            emax = np.max(fn(x), axis=1)
            for b in bars:
                rate = float(np.mean(emax >= b))
                nom = 1.0 / b
                slack = nom + 1.96 * math.sqrt(nom * (1 - nom) / n_paths)
                row[f'{name}_fp_{b}'] = round(rate, 5)
                row[f'{name}_ok_{b}'] = bool(rate <= slack)
        out.append(row)
    return out


def power_check(seed=11):
    """Plants at sigma $80, 6 fires / session, bar 80 (class B), DEFAULT score: median trades to cross, beside Opus appendix A's
    mixture numbers ($10: 714, $20: 167), which assumed a score this calibration found invalid on realistic nulls."""
    res = {}
    for mde, ref in ((10.0, 714), (20.0, 167)):
        r = n_max_sessions(mde, 6.0, 80, n_paths=1000, horizon=1500, seed=seed)
        res[f'${int(mde)}'] = dict(median_sessions=r['median'], median_trades=r['median'] * 6, opus_mixture_median_trades=ref,
                                   p80_sessions=r['n_max'],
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
    keys = [k for k in cal[0] if k.endswith('_ok_20') or '_ok_' in k]
    summary = {m: all(r[f'{m}_ok_{b}'] for r in cal for b in (20, 40, 80, 160)) for m in ('mixture', 'betting', 'mixture_block5', 'betting_block5')}
    out = dict(generated_by='scripts/mining/evidence.py --calibrate', synthetic_only=True, n_paths=a.paths, n_sessions=500,
               null_cells=cal, all_cells_ok=summary, power=power_check(), cusum=cusum_arl())
    os.makedirs(os.path.dirname(CALIB_OUT), exist_ok=True)
    with open(CALIB_OUT, 'w') as f:
        json.dump(out, f, indent=1)
    print(json.dumps(dict(all_cells_ok=summary, power=out['power'], cusum=out['cusum']), indent=1))


if __name__ == '__main__':
    sys.exit(main())
