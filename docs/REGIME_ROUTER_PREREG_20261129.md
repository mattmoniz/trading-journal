# Balance / expansion router: FORWARD-only prereg (2026-11-29, frozen)

User go 2026-11-28; lead #3 of the Opus xhigh 3-day review (scratch/opus_edge_review_20261127.md s09_router). Register row 212. Family `regime_router_20261129`.

## Rule (frozen)
Route by the causal va_ib regime at the fire (shared scripts/fire_sim/va_ib_regime.py): (a) no GLOBEX level fades in EXPANSION (= the live L1 gate); (b) no GLOBEX CONTINUATION_LEGACY fires; (c) RTH CONTINUATION_LEGACY only in EXPANSION. Everything else as B0.

## Why forward-only
Found post hoc on the same 2026-07-09..11-25 window it was scored on (Opus: +$4,608 on the verified book, both halves and both market directions positive, trades 842 -> 648, max DD 10.7k -> 7.0k). That window cannot confirm it.

## Forward read (frozen)
From session 2026-11-30, scripts/fire_sim/regime_forward.py tags every fire with the router's would-stand-down flag (parts b and c; part a is live). Read at 2027-01-08 (six-week cap) or 40 acted stand-downs: book delta vs B0 on forward days only on the verified engine, both forward halves AND both market directions (beta_split) positive = PASS -> propose to the user for Sim1 (combined replay, hr-073). Otherwise park with the number.

## Amendment 1 (2026-11-29 ~19:45 ET, before any forward outcome; J162 should-fix 2, row 215)
The forward read must also print a leave-one-setup-out line with GLOBEX_FLUSH_SHORT exempt from the router. Post hoc on 07-09..11-25 (look 636): router (a+b+c) +4,772.90 vs L1-off B0; with GLOBEX_FLUSH_SHORT exempt +3,119.50 (H2 +759.20, CI [-1,913, +7,963]). The flush short's share was S2 switch timing, not the setup (all 16 fires +265). If the forward gain is mostly that one setup, judge it as "GLOBEX_FLUSH_SHORT off", not as the router.
