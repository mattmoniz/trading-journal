# Focused Review of OVERNIGHT_ORDERFLOW (J119)

- **Generated:** 2026-11-26T20:33:26
- **Prereg:** `docs/OVERNIGHT_ORDERFLOW_REVIEW_PREREG_20261126.md` (`ovn_orderflow_review_20261126`, Looks #567 & #569)
- **Replay (`fire_sim`):** `2026-07-09..2026-11-25` (`15` fires; `B0` took `14`)
- **Extended non-sealed reconstruction:** `2023-03-01..2025-05-16` (`N=17`) + `2026-06-15..2026-11-25` (`N=48`) = **`N=65`**

## Q1 Key Numbers (fire_sim LIVE 2026-07-09..2026-11-25)
- ALL (`N=15`): net `$-179.50`, mean `$-11.97`, WR `33.3%`
- LONG (`N=7`): net `$-3193.00` (`B0`: `$-2390.00` on `6`)
- SHORT (`N=8`): net `$+3013.50` (`B0`: `$+3013.50` on `8`)

## Q4 Candidate Rules (B0 Replay 2026-07-09..2026-11-25)
- **R1_EXCLUDE_OVN_OF_PROP** (`DOESN'T WORK`): `dis=39`, `delta=$-663.50`, `CI80=[-5749.65, 4624.45]`, `p_holm=0.5197`, `dd_diff=$-1142.00`, `prop busts 8->6` / `passes 2->0`
- **R2_SKIP_OVN_OF_HIGH_VIX** (`CAN'T TELL YET`): `dis=37`, `delta=$+2465.00`, `CI80=[-1531.05, 6492.3]`, `p_holm=0.4028`, `dd_diff=$-1142.00`, `prop busts 8->5` / `passes 2->1`
- **R3_SKIP_OVN_OF_LONG_HIGH_VIX** (`CAN'T TELL YET`): `dis=18`, `delta=$+2868.50`, `CI80=[1643.4, 4093.0]`, `p_holm=0.0225`, `dd_diff=$+0.00`, `prop busts 8->7` / `passes 2->2`
