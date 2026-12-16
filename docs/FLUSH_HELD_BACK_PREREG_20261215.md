# Prereg: `RTH_FLUSH` & `GLOBEX_FLUSH` — Held-Back Check `2025-05-17..2026-12-14` (2026-12-15)

Frozen 2026-12-15 15:53 ET, before any held-back outcome is read. Family / claim `flush_held_back_20261215`. Script `scripts/edge_plan/flush_held_back.py`. **3 counted tests** (the 3 Holm survivors from Look 1567, Holm 0.10 over 3), authorized by the user ("Go ahead and spend it").

## Frozen Rules (unchanged from Look 1567)
- `BALANCE_ESTABLISH_BARS = 30`, `RESOLUTION_THRESHOLD = 0.08 × ADR20`, parity-checked `flushMechanics.js`.
- Reference bars loaded from `2025-01-01` solely for ADR20 and prior-day VAH/VAL; **no outcomes computed before `2025-05-17`**.
- **3 Counted Tests (one-sided day-blocked bootstrap `mean(Y) > 0`, Holm 0.10 over 3, AND actual 1-MNQ net USD `> 0`):**
  1. `RTH_STRUCT_60m`: `RTH_FLUSH`, structural opposite-edge stop, `60m` exit (hard flat `15:55`).
  2. `GBX_STRUCT_120m`: `GLOBEX_FLUSH` Continuation, structural opposite-edge stop, `120m` exit (hard flat `09:25`).
  3. `GBX_TIGHT_120m`: `GLOBEX_FLUSH` Continuation, `min(structural, 0.10 ADR20)` stop, `120m` exit (hard flat `09:25`).

## Held-Back Window (pinned, cv-021)
- `2025-05-17 .. 2026-12-14` (logged as `SEALED` `2025-05-17..2026-06-14` + `EXPLORE` `2026-06-15..2026-12-14`, read together as one result, both parts reported side by side).

## Beside (Described)
- `GBX_STRUCT_60m`, `RTH_STRUCT_360m` (EOD), `GLOBEX_FLUSH_REV` (`120m / 360m`), Long vs Short, sealed year vs post-sealed, actual 1-MNQ total `$`, Max DD, worst day, and green month %.
