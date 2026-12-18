# Fast Near-Book Shock (5s) + Real 30s Break + Refill & Thick-Book Fade Mirror (2026-12-17; explore, TWO counted tests, Holm)

**Motivation (written before any outcome read):**
Audit of Row 672 (`thin_book_wait_go.py`) identified five structural attenuations in the original test:
1. A 60-second rolling median delayed thin-book detection by ~30+ seconds before the wait even began (consistent with the monotonic decay 30s +3.43 -> 60s +0.16 -> 120s -1.02 pts).
2. `np.sign(mid[a] - mid[k])` triggered full trades on 1-tick noise wiggles with zero minimum-move threshold.
3. Only `b40 + a40` was read (near-book `b10 + a10`, bid/ask asymmetry, and spread jump were unread).
4. Outcomes were raw points on a naked 15-min hold (letting Oct-Dec volatility & short drift dominate), not ADR20-normalized `R` or symmetric first-passage.
5. Scheduled 10:00 AM macro / 14:00 FOMC pre-release book pulls were mixed with organic intraday liquidity shocks, and the mirror trade (fading a 30s push when the near book is THICK) was untested.

**Data & Causal Definitions (strictly RTH 2026-07-23..2026-12-16, no sealed/vault):**
- Per-second NQ book `scratch/depth_persec_20261021` (same front-month files as Row 670) + causal prior-20-day `ADR20` from stitched 1m NQ bars.
- Near-book fast thickness: `lb10(s) = log(median(b10 + a10 over [s-4..s]))` (5s median; reacts in ~3s). `z10(s) = lb10(s) - prior_20d_minute_mean`.
- Causal thresholds from prior 20 sessions (>= 10): `THIN_SHOCK <= 5th pct`, `THICK_BOOK >= 90th pct`.
- Event: first second crossing the line after >= 180s on the other side, 15-min cooldown, `09:45:00..15:30:00 ET`, **excluding 09:59:00..10:02:00 and 13:59:00..14:02:00 ET** scheduled macro release windows.
- Minimum real 30-second move filter (`W = 30s`): `|mid(t0+30) - mid(t0)| >= 0.012 * ADR20` (causal ADR20; filters out 1-tick chatter).
- Outcome: 15-min net return after `1.0 pt` cost normalized by `ADR20` (`R = (side * (mid(t0+30+900) - mid(t0+30)) - 1.0) / ADR20`).
- **Apples-to-apples control (hr-041):** for every event, 5 random non-news seconds on the SAME session that ALSO pass `|mid(k+30) - mid(k)| >= 0.012 * ADR20`, traded identically.

**Counted Tests (TWO tests, Holm at 0.05):**
1. **T1 (Fast Thin-Shock Continuation):** `THIN_SHOCK` + real 30s move -> go WITH the 30s move; event `mean_R` minus matched-move random `mean_R` > 0, day-blocked bootstrap (2,000 resamples), Holm <= 0.05, event `mean_R > 0`, and gap > 0 in both halves.
2. **T2 (Thick-Book Fade Mirror):** `THICK_BOOK` + real 30s move -> FADE the 30s move; event `mean_R` minus matched-move random fade `mean_R` > 0, day-blocked bootstrap (2,000 resamples), Holm <= 0.05, event `mean_R > 0`, and gap > 0 in both halves.

**Described (not counted):**
- Symmetric first-passage race (`+0.05 ADR` vs `-0.05 ADR`, immune to directional drift), **Book Refilled vs Stayed-Thin** during the 30s wait (`z10(t0+30)` vs `z10(t0)`), **Asymmetric Side Pull** (ahead-of-move side thinned vs behind-move side thinned), spread jump (`ask - bid >= 1.5 pts`), Long vs Short, and 5m / 30m horizons.

## Result 2026-12-17 (look 1757): BOTH NOT SHOWN
- 94 sessions (`2026-08-07..2026-12-16`), news windows excluded, `>= 0.012 ADR20` real 30s move required, matched-move same-day random control:
  - **T1 (`thin_shock_go`, N=250 across 70d):** `-0.0001 R` (`+1.42 pts`) vs matched-move random `-0.0022 R` (`-1.91 pts`); gap `+0.0021 R` (90% CI `-0.0117..+0.0151`, `p = 0.419`, Holm `0.419`, halves `-0.0137 / +0.0181`). Symmetric `±0.05 ADR` race: `47.5%` (N=236) vs `48.3%` random. 5m horizon `-0.0101 R`, 30m `+0.0003 R`.
  - **T2 (`thick_book_fade`, N=314 across 83d):** `+0.0017 R` (`+1.43 pts`) vs matched-move random fade `-0.0043 R` (`-2.44 pts`); gap `+0.0060 R` (90% CI `-0.0052..+0.0177`, `p = 0.209`, Holm `0.418`, halves `+0.0028 / +0.0097`). Symmetric `±0.05 ADR` race: `52.7%` (N=256) vs `48.7%` random.
- **Refill diagnostic:** 231/250 thin shocks already began refilling within 30s (`+0.0004 R`); the 19 that stayed thin lost (`-0.0063 R`).
- **Asymmetry note (descriptive only, small N):** In both arms, the side *ahead* of the 30s move being thin favored continuation (T1 `ahead_thin`: N=44, `+0.0091 R` / `+12.74 pts` vs `behind_thin` N=206, `-0.0021 R`; T2 fade lost `-0.0038 R` on N=45 `ahead_thin` vs `+0.0026 R` on N=269 `behind_thin`). Parked — too thin to claim without a fresh forward test.

