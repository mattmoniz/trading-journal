# Row 82: Sierra Chart TPO Poor Highs & Poor Lows — Phase 0 & Phase 1 Report (2026-11-24)

**Status:** **NOT SHOWN — STOP & PARK Row 82 (`Phase 2` not licensed)**  
**Data:** `scratch/msm/minutes/NQ_minutes.parquet` (`2023-03-07..2025-05-16` Explore, roll weeks & contract transitions excluded; sealed `2025-05-17..2026-06-14` strictly untouched via `assert_no_sealed`). `2026-10..11` timestamps inspected outcome-blind in Phase 0 only.  
**Scripts & Artifacts:**  
- [tpo_poor_extremes.py](file:///home/mmoniz/trading-journal/scratch/tpo_poor_extremes_20261124/tpo_poor_extremes.py)  
- [test_tpo_poor_extremes.py](file:///home/mmoniz/trading-journal/scratch/tpo_poor_extremes_20261124/test_tpo_poor_extremes.py) (`3/3` unit tests PASS)  
- [results.json](file:///home/mmoniz/trading-journal/scratch/tpo_poor_extremes_20261124/results.json)  

*(Note per `ANTIGRAVITY_CONSTRAINTS.md` Rule 5: run under read-only DB policy without writing to `research_looks` or `research_claims`; Claude can log/record after audit if desired.)*

---

## Plain-English Summary

Across `2` years of pre-sealed NQ history (`2023-04-05..2025-05-16`), **TPO Poor Highs and Poor Lows (`>= 2` 30-minute brackets at the extreme with no single-print tail) do NOT get revisited more often than Clean Excess extremes once you control for how far away the market opens.**

The visual illusion comes from a **pure distance confound**:
- Poor extremes usually form when price ends the day hanging near its high/low, so the next session opens much closer to them (**`0.27–0.30 × ADR20`** away vs **`0.47 × ADR20`** away for Clean Excess extremes).
- Unmatched raw rates therefore make Poor extremes look like magnets (`69.2%` vs `51.4%` at 1 tick; `63.3%` vs `51.4%` at `0.005 × ADR20`).
- **The moment you compare `POOR` vs `CLEAN` at the same distance from the open**, the advantage vanishes—and even turns slightly **negative** (`-2.34 pp` to `-8.10 pp`) across all three tolerances, both chronological halves, and both matching/regression methods.

Under the pre-declared Phase 1 stop rule, **Row 82 is stopped and parked immediately** before wasting simulator work on Phase 2.

---

## Phase 0 (Outcome-Light Funnel & Blind `MDE80`)

- **Explore dates scanned:** `561` total dates `<= 2025-05-16`; excluded `18` `D` roll-week dates, `19` incomplete `D` RTH dates (`< 380` bars), `19` ADR20 warmup dates, `1` final day with no `D+1`, `5` `D+1` roll-week dates, `4` contract switches, `1` short `D+1` RTH (`< 200` bars), `0` additional `evening_missing` losses after exclusions.

| Definition (`>= 2` 30m periods at extreme) | Explore `POOR` (H / L) | Explore `CLEAN` (H / L) | `T1` Median `d_open` (`POOR` vs `CLEAN`) | `T1` Matched (`POOR` / `CLEAN`) | `T1` Blind `MDE80` (`alpha=0.0125` 1s) | `T2` Matched (`POOR` / `CLEAN`) | `T2` Blind `MDE80` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`1tick_0.25pt`** (`<= 0.25 pt`, strict 1 tick; **below `N>=20` floor**) | `13` (`11` / `2`) | `768` (`363` / `405`) | `0.267` vs `0.467` | `13` / `314` | `43.6 pp` | `5` / `131` | `70.2 pp` |
| **`sierra_row_0.005adr`** (`<= 0.005 × ADR20`, `~1–1.5 pts` Sierra row) | `50` (`36` / `14`) | `768` (`363` / `405`) | `0.297` vs `0.467` | `49` / `709` | `22.8 pp` | `26` / `418` | `31.2 pp` |
| **`no_tail_0.010adr`** (`<= 0.010 × ADR20`, `~2–3 pts` flat extreme) | `112` (`76` / `36`) | `768` (`363` / `405`) | `0.297` vs `0.467` | `110` / `750` | `15.7 pp` | `63` / `473` | `20.7 pp` |

### Recent `2026-10..11` Examples (Phase 0 Only, No `D+1` Outcomes Read; `0.005 × ADR20`)
| Date | Side | Class | Extreme | 2nd Period Extreme | Periods |
|---|---|---|---:|---:|---|
| `2026-10-30` | HIGH | `POOR` | `28860.50` | `28858.75` | `AB` |
| `2026-11-02` | HIGH | `POOR` | `28891.25` | `28889.25` | `BC` |
| `2026-11-16` | LOW | `POOR` | `27234.75` | `27235.50` | `IM` |
| `2026-11-17` | LOW | `CLEAN` | `26658.50` | `26793.00` | `C` |
| `2026-11-19` | HIGH | `CLEAN` | `27838.00` | `27767.00` | `A` |
| `2026-11-19` | LOW | `CLEAN` | `26559.25` | `26574.25` | `L` |
| `2026-11-20` | HIGH | `CLEAN` | `26504.25` | `26451.25` | `B` |
| `2026-11-20` | LOW | `CLEAN` | `24976.50` | `25199.00` | `M` |
| `2026-11-23` | HIGH | `CLEAN` | `27137.00` | `27090.50` | `A` |
| `2026-11-23` | LOW | `CLEAN` | `26450.25` | `26638.75` | `A` |

---

## Phase 1 (Distance-Matched Revisit Test, Holm `m = 2`, Day-Cluster Bootstrap `B = 10,000`)

| Variant | Test | Raw Unmatched (`POOR` vs `CLEAN`) | Distance-Stratified (`POOR` vs `CLEAN`) | Diff (`95% CI`) | `p_one` (`Holm`) | `H1` / `H2` Diff | Caliper `1:1` Diff (`n`) | Logistic `OR` (`p_two`) |
|---|---|---|---|---|---|---|---:|---|
| **`1tick_0.25pt`** *(under `N>=20`)* | `T1` Next Sess | `69.2%` vs `51.4%` | `69.23%` vs `72.30%` | **`-3.06 pp`** `[-24.8, +16.8]` | `0.610` (`0.738`) | `+5.1` / `+1.1 pp` | `-7.69 pp` (`13`) | `0.97` (`0.960`) |
| **`1tick_0.25pt`** *(under `N>=20`)* | `T2` RTH Only | `33.3%` vs `26.4%` | `40.00%` vs `33.10%` | **`+6.90 pp`** `[-31.6, +51.5]` | `0.369` (`0.738`) | `+15.2` / `THIN` | `+0.00 pp` (`6`) | `0.77` (`0.748`) |
| **`sierra_row_0.005adr`** | `T1` Next Sess | `63.3%` vs `51.4%` | `63.27%` vs `65.60%` | **`-2.34 pp`** `[-14.5, +9.6]` | `0.649` (`1.000`) | `+2.1` / `-7.6 pp` | `-8.16 pp` (`49`) | `0.84` (`0.585`) |
| **`sierra_row_0.005adr`** | `T2` RTH Only | `30.8%` vs `26.4%` | `30.77%` vs `34.61%` | **`-3.84 pp`** `[-20.8, +13.5]` | `0.680` (`1.000`) | `-3.4` / `-0.8 pp` | `-12.00 pp` (`25`) | `0.83` (`0.685`) |
| **`no_tail_0.010adr`** | `T1` Next Sess | `57.7%` vs `51.4%` | `58.18%` vs `65.53%` | **`-7.35 pp`** `[-15.5, +0.8]` | `0.961` (`1.000`) | `-6.6` / `-8.6 pp` | `-8.18 pp` (`110`) | `0.67` (`0.070`) |
| **`no_tail_0.010adr`** | `T2` RTH Only | `25.4%` vs `26.4%` | `25.40%` vs `33.50%` | **`-8.10 pp`** `[-19.0, +2.6]` | `0.932` (`1.000`) | `-7.7` / `-7.6 pp` | `-18.03 pp` (`61`) | `0.67` (`0.196`) |

**Consecutive-periods-only sensitivity (`consec == 1`):** `T1 = -3.29 pp` (`p=0.682`), `T2 = -1.59 pp` (`p=0.566`) at `0.005 × ADR20`; `T1 = -4.44 pp` (`p=0.809`), `T2 = -1.95 pp` (`p=0.609`) at `0.010 × ADR20`.  
**Conclusion:** **NOT SHOWN.** Stop & park Row 82.
