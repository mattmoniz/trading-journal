"""J160 (user go 2026-11-28, docs/J160_REGIME_MODEL_INPUTS_PLAN_20261127.md): balance / expansion regime as a MODEL INPUT.
The Engine B-ML day switch decides each unit ON/OFF before its session starts, so only the PRIOR session's regime is causal:
prev_exp_share = share of the prior RTH session's 5-minute checkpoints (09:45..15:55) at which the shared causal va_ib regime
(scripts/fire_sim/va_ib_regime.compute_causal_va_ib, hr-022) was EXPANSION. Fade / continuation interactions let the
model treat the two styles differently (responsive vs initiative)."""
import numpy as np

import va_ib_regime as R

CHECKPOINTS_MIN = list(range(585, 960, 5))   # 09:45 .. 15:55 ET


def rth_expansion_share_by_day(bars_by_day, va_map):
    """{eff_d: share of RTH 5-min checkpoints in EXPANSION} (each checkpoint uses only bars before it)."""
    svd = sorted(va_map)
    out = {}
    for d, b in bars_by_day.items():
        pva = R.get_prior_va(va_map, svd, d)
        if pva is None:
            continue
        em, ts = b['et_min'], b['ts_sec']
        rth_idx = np.flatnonzero((em >= 570) & (em < 960))
        if len(rth_idx) < 60:
            continue
        hits, n = 0, 0
        for cm in CHECKPOINTS_MIN:
            j = rth_idx[em[rth_idx] == cm]
            if len(j) == 0:
                continue
            t_cut = int(ts[j[0]])   # the checkpoint bar's start: bars strictly before it are used (cv-118)
            reg, _sub, _ = R.compute_causal_va_ib(b, pva, t_cut, 'RTH')
            n += 1
            hits += int(reg == 'EXPANSION')
        if n >= 20:
            out[d] = hits / n
    return out


def add_prev_session_regime_features(panel, share_by_day):
    """Adds prev_exp_share (the PRIOR trading day's share; strictly before the unit-day), fade_/cont_ interactions."""
    days = sorted(share_by_day)
    import bisect
    prev = []
    for d in panel['eff_session_date'].astype(str).values:
        k = bisect.bisect_left(days, d) - 1
        prev.append(share_by_day[days[k]] if k >= 0 else np.nan)
    p = panel.copy()
    p['prev_exp_share'] = np.array(prev, dtype=float)
    p['prev_exp_share'] = p['prev_exp_share'].fillna(0.0)   # constant fill (a panel-wide median would leak later days)
    p['fade_prev_exp_share'] = p['prev_exp_share'] * p['is_fade']
    p['cont_prev_exp_share'] = p['prev_exp_share'] * (1.0 - p['is_fade'])
    return p


REGIME_FEATURES = ['prev_exp_share', 'fade_prev_exp_share', 'cont_prev_exp_share']
