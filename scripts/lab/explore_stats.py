"""Research Lab Factor Explorer statistics + verdict (design v2 section 5.3-5.5; P4, 2026-12-04). Uses only scripts/quant/validate.py.

Per session x bucket x direction ("rule"): trades = decisions in the bucket, each trade = direction x move - cost.
  * Headline: net R per trade (sum / N, hr-062) and the EDGE OVER RANDOM TIMING = real gross R per trade minus the mean of 1,000 circular-
    shift placebos of the same position series (min_shift 1, design 5.3), so a long-tilted rule in a rising market is not credited.
  * placebo p (share of placebos >= real, plus-one), deflated Sharpe against the cumulative trial count of the domain (validate.trial_count
    seed + Lab runs, trials.py), day-block 90% CI (block_ci), halves, years positive, top-5-day share.
  * Tiers (design 5.4): HIDDEN (< 10 trades or < 5 days) / GREY (10-19 trades, < 15 days, top-5 days > 50% of the total, halves disagree)
    / FULL. Verdicts: TOO FEW TRADES / NO EDGE / COULD BE LUCK / WORTH TESTING. CONFIRMED only ever comes from a one-shot CONFIRM (P5)."""
import math

import numpy as np

import validate as V

PLACEBOS = 1000
P_MAX = 0.10
DSR_MIN = 0.90


def _years(df, net, real_mask, P, r, cost_r):
    out = []
    for y in sorted(df.year.unique()):
        sel = (df.year == y).to_numpy()
        m = sel & real_mask
        if not m.any():
            continue
        pl_net = []
        for p in P:
            pm = sel & (p != 0)
            if pm.any():
                pl_net.append(float(np.mean(p[pm] * r[pm] - cost_r[pm])))
        out.append({'year': int(y), 'n': int(m.sum()), 'net_r': float(np.mean(net[m])), 'random_net_r': float(np.mean(pl_net)) if pl_net else None})
    return out


def rule_stats(df, bucket, direction, cost, n_trials, seed=0):
    """df: decisions of ONE session with r, pts, adr, year, bucket. direction +1 long / -1 short."""
    r = df.r.to_numpy(float)
    cost_r = (cost['cost_pts'] / df.adr).to_numpy(float)
    ok = df.bucket.notna().to_numpy()
    s = np.where(ok & (df.bucket == bucket).to_numpy(), float(direction), 0.0)
    real = s != 0
    n = int(real.sum())
    days = int(df.trade_date[real].dt.normalize().nunique())
    base = {'bucket': bucket, 'direction': 'long' if direction > 0 else 'short', 'n': n, 'days': days}
    if n < 10 or days < 5:
        return {**base, 'tier': 'HIDDEN', 'verdict': 'TOO FEW TRADES', 'why': f'too few trades to score: N = {n}'}
    net = s * r - cost_r                                                    # per decision; only real trades are read
    net_t = net[real]
    usd_t = (direction * df.pts.to_numpy(float) * cost['usd_per_point'] - cost['cost_usd'])[real]
    # placebo over the decisions that HAVE a bucket (the rule could only ever be in a market on those)
    idx = np.flatnonzero(ok)
    P = np.zeros((PLACEBOS, len(r)))
    P[:, idx] = V.circular_shift_placebo(s[idx], n=PLACEBOS, seed=seed, min_shift=1)
    gross_real = float(np.mean(s[real] * r[real]))
    pl_gross = np.array([np.mean(p[p != 0] * r[p != 0]) if (p != 0).any() else 0.0 for p in P])
    p_val = float((1 + np.sum(pl_gross >= gross_real)) / (PLACEBOS + 1))
    excess = gross_real - float(np.mean(pl_gross))
    half = n // 2
    h1, h2 = float(np.mean(net_t[:half])), float(np.mean(net_t[half:]))
    total = float(np.sum(net_t))
    top5 = float(np.sum(np.sort(net_t)[-5:]) / total) if total > 0 else None
    lo, hi = V.block_ci(net_t, level=0.90)
    dsr = V.deflated_sharpe(net_t, n_trials)
    years = _years(df, net, real, P[:200], r, cost_r)
    yrs_pos = sum(1 for y in years if y['net_r'] > 0)
    mean_net = float(np.mean(net_t))
    grey = []
    if n < 20: grey.append(f'only {n} trades (hr-008: under 20 is not decisive)')
    if days < 15: grey.append(f'only {days} days')
    if top5 is not None and top5 > 0.5: grey.append(f'the best 5 days make {top5:.0%} of the total')
    if (h1 > 0) != (h2 > 0): grey.append('the two halves disagree in sign')
    if mean_net <= 0 or p_val > P_MAX:
        verdict = 'NO EDGE'
        why = (f'loses {abs(mean_net):.3f} R a trade after costs' if mean_net <= 0
               else f'random timing does this well {p_val:.0%} of the time')
    elif grey or not (dsr == dsr and dsr >= DSR_MIN) or not (h1 > 0 and h2 > 0):
        verdict = 'COULD BE LUCK'
        why = (f'beats random timing (p {p_val:.3f}) but after {n_trials:,} tries on this data the chance it is more than the luckiest '
               f'try is {dsr:.0%}' if dsr == dsr else 'beats random timing but too short to judge against the trial count')
        if grey:
            why += '; ' + '; '.join(grey)
    else:
        verdict = 'WORTH TESTING'
        why = (f'beats random timing (p {p_val:.3f}) and survives {n_trials:,} tries (deflated Sharpe {dsr:.2f}); both halves positive. '
               'Next: a pre-registered CONFIRM on data it has not seen.')
    return {**base, 'tier': 'GREY' if grey else 'FULL', 'verdict': verdict, 'why': why,
            'net_r': mean_net, 'net_usd': float(np.mean(usd_t)), 'edge_over_random_r': excess, 'gross_r': gross_real,
            'random_gross_r': float(np.mean(pl_gross)), 'placebo_p': p_val, 'dsr': None if dsr != dsr else float(dsr),
            'ci90_net_r': [float(lo), float(hi)], 'halves_net_r': [h1, h2], 'top5_share': top5, 'years': years,
            'years_positive': yrs_pos, 'years_n': len(years), 'grey_reasons': grey}


def bucket_table(df):
    """Descriptive per-bucket mean move (gross R, both directions read from it), for the bucket chart."""
    rows = {}
    for b, g in df[df.bucket.notna()].groupby('bucket'):
        rows[b] = {'bucket': b, 'n': int(len(g)), 'mean_r': float(g.r.mean()), 'median_r': float(g.r.median()), 'up_share': float((g.r > 0).mean())}
    return [rows[b] for b in sort_buckets(list(rows))]


ORDER = ['Low third', 'Middle third', 'High third']


def sort_buckets(bs):
    return sorted(bs, key=lambda b: (ORDER.index(b) if b in ORDER else 99, str(b)))


def k_choices(n_buckets, n_sessions=2):
    """What the user can pick from one run: any bucket x long / short x session (design 5.2: an unchosen bucket charges K)."""
    return max(1, n_buckets * 2 * n_sessions)


def nan_none(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: nan_none(v) for k, v in x.items()}
    if isinstance(x, list):
        return [nan_none(v) for v in x]
    return x
