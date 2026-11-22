# In-Window Combined Assembly Audit (`1 MNQ`, `2026-07-15..2026-11-18`)

* **Scope:** `docs/VX_COMBINED_ASSEMBLY_SCOPE_20261119.md`
* **Script:** `scripts/backtest_vx_combined_assembly_20261119.mjs`
* **Classification:** **In-Window Assembly Check ONLY (NOT Out-of-Sample Proof).** True out-of-sample proof requires prospective trades (`2026-11-19+`).

---

## Full Window (`2026-07-15..2026-11-18`, `1 MNQ`, `$2,000` Trailing-DD Account)

| Arm | Trades (`Cand`) | Win Rate | EV / Trade | Net P&L | Max Trailing DD | `$2k` Breaches | Calmar |
|---|---|---|---|---|---|---|---|
| **Arm 0: Unrouted** | `1,260` (`2,304`) | `44.4%` | `+$3.96` | `+$4,991.75` | **`$3,650.70`** | **`146` (Blown)** | `1.367` |
| **Arm 1: `VX2 - VX1` Routed** | `686` (`968`) | `48.4%` | `+$12.95` | `+$8,883.30` | `$1,984.83` | **`0`** | `4.476` |
| **Arm 2: Full Stack (`+ .depth + VAR_VETO`)** | `608` (`848`) | **`50.0%`** | **`+$14.65`** | **`+$8,910.13`** | **`$1,890.33`** | **`0`** | **`4.714`** |

---

## Overlap Window (`2026-10-28..2026-11-18`, `16` Days With Real `AMT Tell`)

| Arm | Trades (`Cand`) | Win Rate | EV / Trade | Net P&L | Max Trailing DD | `$2k` Breaches | Calmar |
|---|---|---|---|---|---|---|---|
| **Arm 0: Unrouted** | `348` (`587`) | `37.9%` | `-$3.40` | `-$1,183.45` | `$3,534.62` | `61` | `-0.335` |
| **Arm 1: `VX2 - VX1` Routed (`Tell` Contango Only)** | `174` (`211`) | **`41.4%`** | **`+$9.97`** | **`+$1,735.00`** | `$1,984.83` | `0` | **`0.874`** |
| **Arm 2: Full Stack (`Tell` Allowed in Stress via `Book C`)** | `176` (`247`) | `38.1%` | `+$3.84` | `+$675.00` | `$1,875.33` | `0` | `0.360` |

**Key Lesson from the `Oct 28–Nov 18` Sub-Check:** Allowing `AMT Tell` to stay active inside Stress when `Book C` agreed with `Book A` (`followed_a = true`) added losing `Book A` Stress trades and crowded out Stress setups (`58` vs `31` Tell trades), cutting net P&L from `+$1,735.00` (`Arm 1`) to `+$675.00` (`Arm 2`). **`AMT Tell` in Stress should ONLY be active on `Book C` flip signals (`followed_a = false`), never when following `Book A`.**
