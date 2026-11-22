# Setup-Free Bar-Level Pivot Audit vs. Matched Random Minutes (`2026-07-15..2026-11-18`)

* **Pre-Registration:** `docs/SETUP_FREE_PIVOT_PREREG_20261119.md`
* **Script:** `scripts/backtest_setup_free_pivots_20261119.mjs`
* **Window:** `FORWARD` (`2026-07-15..2026-11-18`; `H1 = 07/15..09/14`, `H2 = 09/15..11/18`; `hr-023` sealed `2025-05-17..2026-06-14` untouched).
* **Methodology Fix Audited (`2026-11-19`):** `P1` `.depth` iceberg quantile `iceWin` updated unconditionally every 5th RTH bar over a strict 5-bar window (`k = i - 4 .. i`), eliminating prior-cooldown (`busyR`) and shock conditioning (`highIce` evaluated prior to `push`).
* **Look Ledger:** `setup_free_pivot_detection_20261119` (`FORWARD`, `4` counted tests, Holm-Bonferroni α = `0.10`, `3,000` day-blocked bootstrap resamples).

---

## Summary Result (`0/4` Full Pass)

| Test | `N` (`Days`) | Signal Net (`$`) | Matched Random (`$`) | Lift vs Random `[95% CI]` | Holm p | `H1` / `H2` Lift | Pass? |
|---|---|---|---|---|---|---|---|
| **P1: RTH Contango `.depth` Iceberg Fade** | `20` (`10d`) | `-$17.46` | `-$35.79` | `+$18.33` `[-69.18, +100.48]` | `1.000` | `+$22.49` / `+$14.94` | **NO** |
| **P2: RTH Stress `.depth` Thin-Book Push** | `340` (`34d`) | `+$2.68` | `+$5.02` | `-$2.33` `[-15.53, +11.56]` | `1.000` | `+$9.82` / `-$7.05` | **NO** |
| **P3: Globex Stress `VWAP`-Stretch Hook** | `250` (`43d`) | **`-$4.01`** | `-$12.88` | **`+$8.87` `[+3.22, +15.50]`** | **`0.000`** | `+$6.77` / `+$9.46` | **NO** *(Net < 0)* |
| **P4: Globex Contango `VWAP`-Stretch Hook** | `215` (`33d`) | `-$0.79` | `-$5.85` | `+$5.06` `[-1.38, +12.87]` | `0.390` | `+$2.63` / `+$21.98` | **NO** |

### Takeaway
* **Setup-free bar pivots do NOT clear costs on their own (`0/4` passes):** With unconditional 5-bar `.depth` quantile normalization (`P1` `n=20`), generic bar-level hooks remain unprofitable net of costs (`-$17.46/tr` to `+$2.68/tr`). Named structural setups (`FLOOR_PIVOT_FADE_SHORT_OVERNIGHT`, `GLOBEX_VWAP_FADE_SHORT`, `Sim1 Fwd`, `OR5`/`OR30`, `AMT Tell`) carry structural location edge that bar-level detectors don't replace.
* **`P3` (`Holm p = 0.000`) explains why `GLOBEX_VWAP_FADE_SHORT` works:** Globex Stress stretch-reversions outperform matched random Globex minutes by `+$8.87/tr` in both halves, *but* only clear `$2.00` costs reliably when anchored by the formal asymmetric short rule (`GLOBEX_VWAP_FADE_SHORT` `+$13.03/tr` in Stress vs `-$7.36/tr` Contango).
