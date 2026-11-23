"""Fill bands for the market-state model, from the values PROPOSED in docs/FILL_MODEL_SCOPE_20261103.md line 34 (measured on explore ticks, claim fill_characterization_ticks_explore_20261103).
One MNQ: $2 per point, $2 commission and fees per round trip (server/config/instruments.js, hr-005).
REALISTIC: market entries 15 s after the decision, slippage 1 tick (RTH and Globex); stops fill at the first print at or beyond the trigger minus 1 tick (a gap fills at the gap print minus 1 tick, cv-030);
           limit targets fill at the limit price only on a 1-tick trade-through; time exits at the first print at or after expiry minus 1 tick.
STRESS:    delay 90 s, slippage 3 ticks RTH / 4 ticks Globex, limit targets need a 2-tick through."""
from dataclasses import dataclass
TICK = 0.25
DOLLARS_PER_POINT = 2.0
COMMISSION_RT = 2.0


@dataclass(frozen=True)
class Band:
    name: str
    delay_s: float
    slip_ticks_rth: int
    slip_ticks_gbx: int
    through_ticks: int

    def slip(self, rth):
        return (self.slip_ticks_rth if rth else self.slip_ticks_gbx) * TICK


REALISTIC = Band('REALISTIC', 15.0, 1, 1, 1)
STRESS = Band('STRESS', 90.0, 3, 4, 2)
BANDS = {'REALISTIC': REALISTIC, 'STRESS': STRESS}


def live_band(delay_s):
    """Construct a LIVE band with REALISTIC 1-tick slip/through and measured submit delay_s from fired_at."""
    return Band(
        'LIVE',
        float(delay_s),
        REALISTIC.slip_ticks_rth,
        REALISTIC.slip_ticks_gbx,
        REALISTIC.through_ticks,
    )


def resolve_live_delay(family, source, live_lag, min_n=10):
    """Return (delay_s, used_fallback) for (family, source) from a live_lag.json payload."""
    eff_min_n = int(live_lag.get('minFamilyN', min_n))
    fams = live_lag.get('families', live_lag)
    entry = fams.get(family) if isinstance(fams, dict) else None
    if isinstance(entry, dict) and entry.get('n', 0) >= eff_min_n and entry.get('p50') is not None and entry.get('source') in (None, source):
        return float(entry['p50']), False
    by_src = live_lag.get('by_source', {})
    src_entry = by_src.get(source)
    if not isinstance(src_entry, dict) or src_entry.get('p50') is None:
        raise KeyError(f'No live_lag fallback for source={source!r} (family={family!r})')
    return float(src_entry['p50']), True


def dollars(side, entry, exit_, contracts=1):
    k = int(contracts)
    if k != contracts or k < 0:
        raise ValueError(f'contracts must be a non-negative integer, got {contracts}')
    if k == 0:
        return 0.0
    if k == 1:
        return side * (exit_ - entry) * DOLLARS_PER_POINT - COMMISSION_RT
    return k * (side * (exit_ - entry) * DOLLARS_PER_POINT - COMMISSION_RT)
