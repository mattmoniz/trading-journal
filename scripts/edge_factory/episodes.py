"""Non-causal ex-post regime episode report for the 10-year retro harness (DESIGN section 10 B).

Explicitly labelled NON-CAUSAL DESCRIPTIVE ONLY: true episode boundaries are defined after
the fact to explain HOW a rule earns (never fed back into any decision rule).

Reports:
  - episodes ridden (count and share of true positive episodes overlapped)
  - hit rate of entries (share of arm ON-runs with positive net P&L, and share overlapping a true episode)
  - median lag at entry and at exit vs the true episode's start / end
  - P&L per episode
  - share of positive-peak episodes stopped before giving back > 50% of peak gain
"""
import numpy as np


def detect_expost_episodes(daily_pnl, smooth_w=20, min_len=5, max_gap=3):
    """Identify ex-post positive regime episodes [start_idx, end_idx] (inclusive) on daily_pnl.

    Non-causal centered smoothing is used strictly for post-hoc description (section 10 B).
    Each episode is trimmed to its local cumulative-P&L trough start and peak end.
    """
    p = np.asarray(daily_pnl, dtype=np.float64)
    n = len(p)
    if n == 0:
        return []
    half = smooth_w // 2
    sm = np.empty(n, dtype=np.float64)
    for t in range(n):
        lo = max(0, t - half)
        hi = min(n, t + half + 1)
        sm[t] = float(np.mean(p[lo:hi]))

    pos = sm > 0.0
    # Bridge brief gaps <= max_gap inside positive runs
    bridged = pos.copy()
    i = 0
    while i < n:
        if not bridged[i]:
            j = i
            while j < n and not bridged[j]:
                j += 1
            if i > 0 and j < n and (j - i) <= max_gap:
                bridged[i:j] = True
            i = j
        else:
            i += 1

    raw_eps = []
    i = 0
    while i < n:
        if bridged[i]:
            j = i
            while j < n and bridged[j]:
                j += 1
            # Trim to optimal [trough, peak] inside [i, j)
            sub = p[i:j]
            if len(sub) >= min_len and float(np.sum(sub)) > 0.0:
                cum = np.concatenate([[0.0], np.cumsum(sub)])
                best_gain = -1e18
                best_a, best_b = 0, len(sub) - 1
                min_c = 0.0
                min_idx = 0
                for k in range(1, len(cum)):
                    if cum[k] - min_c > best_gain:
                        best_gain = cum[k] - min_c
                        best_a = min_idx
                        best_b = k - 1
                    if cum[k] < min_c:
                        min_c = cum[k]
                        min_idx = k
                if (best_b - best_a + 1) >= min_len and best_gain > 0.0:
                    raw_eps.append({
                        'start_idx': int(i + best_a),
                        'end_idx': int(i + best_b),
                        'gain': float(best_gain),
                        'length': int(best_b - best_a + 1),
                    })
            i = j
        else:
            i += 1
    return raw_eps


def extract_arm_runs(on_mask, daily_pnl):
    """Extract contiguous ON intervals [start_idx, end_idx] and intra-run peak / final P&L."""
    on = np.asarray(on_mask, dtype=bool)
    p = np.asarray(daily_pnl, dtype=np.float64)
    n = len(on)
    runs = []
    i = 0
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            seg = p[i:j]
            cum = np.cumsum(seg)
            peak = float(np.max(cum)) if len(cum) else 0.0
            final = float(cum[-1]) if len(cum) else 0.0
            stopped = bool(j < n)
            runs.append({
                'start_idx': int(i),
                'end_idx': int(j - 1),
                'length': int(j - i),
                'pnl': final,
                'peak_pnl': max(0.0, peak),
                'stopped': stopped,
                'stopped_before_half_giveback': bool(stopped and peak > 0.0 and final >= 0.5 * peak),
            })
            i = j
        else:
            i += 1
    return runs


def evaluate_episodes(daily_pnl, arm_on_mask, smooth_w=20, min_len=5):
    """Compute section 10 B episode-level report for one arm over a unit's daily P&L series."""
    p = np.asarray(daily_pnl, dtype=np.float64)
    on = np.asarray(arm_on_mask, dtype=bool)
    true_eps = detect_expost_episodes(p, smooth_w=smooth_w, min_len=min_len)
    runs = extract_arm_runs(on, p)

    n_true = len(true_eps)
    n_runs = len(runs)

    # Match each true episode to overlapping arm runs (for entry/exit lag & episodes ridden)
    ridden_eps = 0
    entry_lags = []
    exit_lags = []
    matched_ep_pnls = []

    for ep in true_eps:
        a, b = ep['start_idx'], ep['end_idx']
        ov = [r for r in runs if r['start_idx'] <= b and r['end_idx'] >= a]
        if ov:
            ridden_eps += 1
            first_r = ov[0]
            last_r = ov[-1]
            entry_lags.append(first_r['start_idx'] - a)
            exit_lags.append(last_r['end_idx'] - b)
            matched_ep_pnls.append(float(np.sum(p[a:b + 1][on[a:b + 1]])))

    # Entry hit rate across arm runs
    hit_pnl = sum(1 for r in runs if r['pnl'] > 0.0)
    hit_ep = sum(
        1 for r in runs
        if any(r['start_idx'] <= ep['end_idx'] and r['end_idx'] >= ep['start_idx'] for ep in true_eps)
    )
    pos_peak_runs = [r for r in runs if r['peak_pnl'] > 0.0]
    stopped_pos_peak_runs = [r for r in pos_peak_runs if r.get('stopped', True)]
    lt_half_gb = sum(1 for r in stopped_pos_peak_runs if r['stopped_before_half_giveback'])

    return {
        'non_causal_descriptive_only': True,
        'n_sessions': int(len(p)),
        'n_true_episodes': int(n_true),
        'episodes_ridden': int(ridden_eps),
        'episodes_ridden_share': round(ridden_eps / n_true, 4) if n_true else None,
        'n_arm_runs': int(n_runs),
        'entry_hit_rate_pnl': round(hit_pnl / n_runs, 4) if n_runs else None,
        'entry_hit_rate_episode': round(hit_ep / n_runs, 4) if n_runs else None,
        'median_entry_lag_sessions': float(np.median(entry_lags)) if entry_lags else None,
        'median_exit_lag_sessions': float(np.median(exit_lags)) if exit_lags else None,
        'mean_pnl_per_run': round(float(np.mean([r['pnl'] for r in runs])), 2) if runs else None,
        'mean_pnl_per_ridden_episode': round(float(np.mean(matched_ep_pnls)), 2) if matched_ep_pnls else None,
        'n_positive_peak_runs': int(len(pos_peak_runs)),
        'n_stopped_positive_peak_runs': int(len(stopped_pos_peak_runs)),
        'giveback_lt_half_share': round(lt_half_gb / len(stopped_pos_peak_runs), 4) if stopped_pos_peak_runs else None,
    }
