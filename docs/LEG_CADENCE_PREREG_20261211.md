# Is there a cadence to the day's good moves? (row 448) — describe-only pre-registration

Family / claim: `leg_cadence_20261211`. Script: `scripts/tape_state/leg_cadence.py`. Written 2026-12-11, before any outcome is read.

User (2026-12-11, after the leads summary): "Is there any cadence to those swings".

- **Legs:** the same as row 446 Part A. A zigzag on NQ minute bars with reversal ADR20 / 6; a GOOD leg moves >= ADR20 / 3.
  Data: 938 eligible days, 2023-04..2026-12.
- **Measures:**
  1. Minutes between consecutive good-leg starts, and the rest between one good leg's end and the next one's start (median, IQR, CV).
  2. P(the next good leg goes the same way as the last one).
  3. The retrace after a good leg: the next swing's size / the good leg's size (quantiles, share < 0.382 / 0.5 / 0.618).
  4. Good-leg starts by RTH half-hour.
  5. Good-leg duration.
  6. Good legs per day after a big vs a small first RTH leg.
- **Null:** the same days with minute bars permuted within each clock hour. Each bar keeps its own shape (high / low / close vs its open),
  and the path is re-chained from the session's first open. This keeps the intraday volatility clock but destroys any sequence or timing
  structure. Three permutations per day (fixed seeds).
- **Reading:** a cadence exists only where the real days differ from the null by more than the null's own spread across permutations.
  The results are described, not traded. Any rule that comes out of this gets its own frozen prereg.
