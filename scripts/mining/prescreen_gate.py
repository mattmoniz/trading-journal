"""Continuous-mining Gate Zero (neon_design.md 3.1 + opus_design.md 3.4), Build 1b.

Two stages, both refusing work that cannot pay before anyone looks at outcomes:
- Stage 1a `dry_check` (OUTCOME-BLIND: fire calendars and filter masks only, no P&L): fire rate floor, filter binding share
  (a filter that passes > 95% or < 5% of its base fires is vacuous or starving, Opus's row-250 finding), and MDE feasibility:
  the simulated p80 forward sessions to confirm the card's MDE with the default evidence score must fit the card's horizon.
- Stage 1b `gross_screen` (READS OUTCOMES: the caller must pass the ledger look id it logged first, hr-023): mean GROSS $/trade
  (before commission and slippage) must clear the execution class's friction floor, and beat the p95 of a random-timing placebo
  the caller computed with the same method in the same pass (hr-041).

Friction floors ($ per trade, 1 MNQ, gross) are Neon's table; they are cost-model constants, not market thresholds (hr-003 does
not apply to a commission + slippage model; ground truth for commission is server/config/instruments.js, $2 round trip). Revisit
them against scratch/fire_sim/live_lag.json when the cost monitor lands (opus_design section 7).
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence as E  # noqa: E402

GROSS_FLOOR_USD = {
    'resting_limit': 5.25,       # level-touch limit fills: $2 commission + adverse selection / misses
    'tick_detector': 8.00,       # ~12 s measured entry lag (live_lag.json), 1.5-4 ticks slip
    'minute_bar': 15.00,         # ~90 s entry lag (cv-121); must stay positive at tick-resolved +90 s
    'swing': 12.00,              # 4 h - 5 d holds
}
BINDING_MIN, BINDING_MAX = 0.05, 0.95
MIN_FIRES_PER_SESSION = 0.05     # below ~1 fire a month nothing is confirmable forward (opus 4.2: once-a-day rules = history only)


def dry_check(fires_per_session, base_fires=None, kept_fires=None, mde_usd=10.0, trade_sd_usd=80.0, bar=80.0, horizon_sessions=250,
              zero_share=None, payoff_shape='left'):
    """Outcome-blind Stage 1a. fires_per_session: array of fire COUNTS per forward-comparable session (from a dry calendar).
    base_fires / kept_fires: counts before / after the candidate's filter (optional). payoff_shape: from
    evidence.payoff_shape_from_exit (frozen exit geometry); 'left' (the default, conservative) uses the slower left-skew score.
    Returns dict(pass, reasons, ...)."""
    f = np.asarray(fires_per_session, float)
    reasons = []
    rate = float(f.mean()) if len(f) else 0.0
    zs = float(np.mean(f == 0)) if zero_share is None and len(f) else (zero_share or 0.0)
    if rate < MIN_FIRES_PER_SESSION:
        reasons.append(f'fire rate {rate:.3f} / session < {MIN_FIRES_PER_SESSION}')
    binding = None
    if base_fires is not None and kept_fires is not None and base_fires > 0:
        binding = kept_fires / base_fires
        if binding > BINDING_MAX:
            reasons.append(f'filter keeps {binding:.1%} of base fires (> {BINDING_MAX:.0%}: vacuous, the arm is the base book)')
        if binding < BINDING_MIN:
            reasons.append(f'filter keeps {binding:.1%} of base fires (< {BINDING_MIN:.0%}: starving)')
    nm = None
    if rate >= MIN_FIRES_PER_SESSION:
        fires_on = max(rate / max(1.0 - zs, 1e-9), 1e-9)    # fires on a firing day
        nm = E.n_max_sessions(mde_usd, fires_on, bar, trade_sd=trade_sd_usd, zero_share=zs, n_paths=600,
                              horizon=max(horizon_sessions * 2, 500), shape=payoff_shape)
        if nm['n_max'] > horizon_sessions:
            reasons.append(f"MDE ${mde_usd}/trade needs p80 {nm['n_max']} sessions > horizon {horizon_sessions} (cannot be confirmed in time)")
    return dict(stage='1a', outcome_blind=True, passed=not reasons, reasons=reasons, fires_per_session=round(rate, 4), zero_share=round(zs, 3),
                filter_binding=None if binding is None else round(binding, 4), n_max=nm)


def gross_screen(gross_pnl_per_trade, exec_class, placebo_mean_gross=None, look_id=None):
    """Stage 1b. gross_pnl_per_trade: per-trade P&L BEFORE commission and slippage. placebo_mean_gross: the caller's random-timing
    placebo means (same method, same pass). Refuses without a ledger look id (hr-023)."""
    if not look_id:
        raise RuntimeError('REFUSED: Stage 1b reads outcomes; log a research_looks row first and pass its id (hr-023)')
    if exec_class not in GROSS_FLOOR_USD:
        raise ValueError(f'exec_class must be one of {sorted(GROSS_FLOOR_USD)}')
    g = np.asarray(gross_pnl_per_trade, float)
    g = g[np.isfinite(g)]
    floor = GROSS_FLOOR_USD[exec_class]
    mean = float(g.mean()) if len(g) else float('nan')
    reasons = []
    if not len(g):
        reasons.append('no trades')
    elif mean < floor:
        reasons.append(f'gross ${mean:.2f}/trade < {exec_class} floor ${floor:.2f}')
    p95 = None
    if placebo_mean_gross is not None:
        pm = np.asarray(placebo_mean_gross, float)
        pm = pm[np.isfinite(pm)]
        if not len(pm):
            reasons.append('placebo missing (fails closed)')
        else:
            p95 = float(np.quantile(pm, 0.95))
            if not (mean > p95):
                reasons.append(f'gross ${mean:.2f} does not beat placebo p95 ${p95:.2f}')
    else:
        reasons.append('placebo not supplied (fails closed)')
    return dict(stage='1b', look_id=look_id, passed=not reasons, reasons=reasons, n=int(len(g)), gross_mean=None if math.isnan(mean) else round(mean, 2),
                floor=floor, placebo_p95=None if p95 is None else round(p95, 2))


def main():
    ap = argparse.ArgumentParser(description='Mining Gate Zero; --dry runs Stage 1a on a fire-count JSON (no outcomes)')
    ap.add_argument('--dry', metavar='FIRE_COUNTS_JSON', help='JSON: {"fires_per_session": [...], "base_fires": n, "kept_fires": n, "mde_usd": x, "horizon_sessions": n}')
    a = ap.parse_args()
    if not a.dry:
        ap.print_help()
        return 0
    with open(a.dry) as fh:
        spec = json.load(fh)
    print(json.dumps(dry_check(**spec), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
