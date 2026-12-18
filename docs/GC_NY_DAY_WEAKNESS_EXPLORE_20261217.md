# Gold's New York daytime weakness: short GC 08:20 -> 13:30 ET (EXPLORE, 2026-12-17)

- **Why (Claude hunch, the user 12-17 'Do you have any hunches related to this work that gemini did'):** Gemini's gold overnight long (look 1778) passed, but the audit (looks 1783/1784) found its money is mostly the 2024-26 gold bull run. Its mirror image, gold falling during New York pit hours, held even in that bull year (SEALED pit day -0.008 R while gold rallied). A weakness that survives the strongest up-trend in a decade may be the trend-independent part. Mechanism candidates: Western-hours selling (London PM fix 10:00 ET, ETF / bullion-bank hedging in US hours) vs Asian physical buying overnight.
- **Family / claim:** `gc_ny_day_weakness_20261217`. Register row 674. Script: inline (scratch/edge_plan/gc_ny_day/), Claude.
- **Window:** EXPLORE only, 2016-09-09 .. 2025-05-16 (stitched 1m GC; no 2010-16 vault for GC). The held-back year is NOT read.
- **Rule (frozen):** every non-roll GC session with a causal ADR20 (prior 20 sessions' range): short at the 08:20 ET bar open, cover at the 13:30 ET bar open. Cost 0.20 pt. R = pts / ADR20.
- **Primary (1 counted test):** mean short R > 0 over the whole window with one-sided day-bootstrap p <= 0.05, AND trend-independence: mean short R > 0 both in 2016-2023 (no bull run) and in 2024-2025, AND > 0 in both gold-trend states (causal 60-session 13:30-to-13:30 change up vs down/flat).
- **Described only:** where in the day it sits (08:20-10:00 vs 10:00-13:30, around the London PM fix), by weekday, by year, SI mirror.
- **Verdict words:** PASS (explore) = all of the primary; LEAN = whole window positive but one trend state or era <= 0; NOT SHOWN = whole window <= 0 or p > 0.05.
- **Fit:** intraday (flat by 13:30). MGC IS approved at Lucid (scripts/quant/contract_specs.json prop_lucid, user-confirmed 2026-12-08; corrected 12-17 ~18:10, the first draft of this line said otherwise).

## Result (look 1786, 2026-12-17 ~17:58 ET): NOT SHOWN
- Short GC 08:20 -> 13:30, 2016-09..2025-05: N 2,167, **-0.0018 R** (t -0.18, p 0.59). 2016-2023 -0.0047 R; 2024-25 +0.0134 R (t 0.52). Trend up -0.0017 / down-flat -0.0027. Halves -0.0039 / +0.0003. SI mirror -0.0110 R.
- Where in the day: 08:20-10:00 +0.0074 R (t 1.07), 10:00-13:30 -0.0093 (t -1.29): nothing near the London PM fix either.
- **Why the hunch failed, and a correction to the gold overnight write-ups:** the NY pit day's gross move is **-0.0084 R (t -0.82)**, indistinguishable from zero. The 0.20 pt cost is **0.0102 R a trade** at these ADRs, so the "-0.0174 R / -37 R pit day" contrast in Gemini's benchmark is more than half trading cost charged on 2,125 trades. Gold's gain does still sit mostly at night (gross night about +0.03 R), but "the NY day loses" is not a separate, tradeable weakness.
