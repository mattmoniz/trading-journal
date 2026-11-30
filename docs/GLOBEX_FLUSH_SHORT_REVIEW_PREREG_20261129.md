# GLOBEX_FLUSH_SHORT single-setup review on the verified engine (2026-11-29, frozen before the run)

Lead from J162 item 9 / Opus 3-day review s09_router: on the verified live-like engine (j146 run_live_like_book), GLOBEX_FLUSH_SHORT's 10 acted trades lost -1,653.40, about half of the regime router's parts (b)+(c) gain. Yet its active_setups SHADOW rows sum +547.4 over 18 fires (detector P&L). Register row 215. Family `globex_flush_short_review_20261129`.

## Questions (descriptive, explore window 2026-07-09..2026-11-25, already seen in part, POST HOC)
1. Per-trade list of the setup on the verified engine: which fires B0 took, which it refused and why, engine $ vs detector actual_pnl.
2. Why engine and detector disagree in sign (entry band, exit model, missed fills, timing), trade by trade.
3. Book delta of standing down ONLY GLOBEX_FLUSH_SHORT on top of the current live book (L1 Globex gate + ODTE regime gate), with halves, up/down days (beta_split), drop-best-day, and a day-blocked CI.
4. Leave-one-setup-out for the router (J162 should-fix 2): router (b+c) delta with GLOBEX_FLUSH_SHORT excluded from the router's stand-down set.
5. Session split (cv-004): every row is is_rth = false, so Globex only; recorded, not split.

## What can and cannot be concluded
N is about 10 acted trades (below hr-008's 20). Nothing here is decisive and nothing goes live from it. Possible outcomes:
- Engine loss comes from a simulation artifact (fill / exit mismatch vs live): fix the engine or record the mismatch; the router's number shrinks by that amount.
- Engine loss is real and the router gain is mostly this one setup: the router forward read (row 212) must report the leave-one-out line, and "GLOBEX_FLUSH_SHORT off" gets its own forward tag (log-only, no live change without the user's go, hr-073).
- Neither: park with the numbers.
