# Grind up: the ONE sealed spend (decision record, written 2026-11-30 before the sealed read)

Family `grind_up_20261130`, register row 221, prereg `docs/GRIND_UP_PREREG_20261130.md` (frozen; not edited). This note
records the user's decision and everything fixed before the sealed window is read. Results go to OPEN_THREADS, the claim and
the register row, not into this file.

## Decision

- User, 2026-11-30, after the explore read (look 651: +0.226 U rest-of-day excess, p 0.066, both halves positive, +24.83 USD
  per entry; not a lead at the CI bar): "Sure do the grind up test" = spend the sealed year now.
- DEVIATION from the prereg's section 6 (which spends the sealed year only after an explore lead): the user chose the spend on
  a leaning result, knowing the power is low (about 1 in 5). Nothing else changes.

## Fixed before the read

- Window 2025-05-17..2026-06-14, spent once via spendSealedLook (dataWindow `2025-05-17..2026-06-14 (sealed, RTH 1-minute
  bars)`; ledger check: AVAILABLE before the spend).
- Population, statistic and lead rule exactly as prereg sections 3-5: GRIND entries (k >= 2 strict higher lows, QUIET,
  10:00-15:00 RTH, long); PRIMARY mean EXCESS M_day > 0 with the 1-day block bootstrap 95 percent CI (5,000 draws, seed 642)
  above 0; PASS iff that holds AND the mean EXCESS is > 0 in both chronological halves AND raw USD per entry > 0.
- Same-clock baseline: the mean from each clock minute over ALL sessions of the window being read (the explore read used the
  explore sessions), the same method in the same pass (hr-041).
- Code: scripts/grind_up/read.py `--window sealed` (the only change: the window table, the sealed ledger call and the output
  name). Checks before the spend (cv-111, separate commands): the explore DRY is byte-identical to before the edit; the
  explore counted path re-run (`--repro`, look 655, 0 tests) reproduces look 651 on every field (+0.226 U, halves
  +0.252 / +0.200, +24.83 USD, price check 0.0); the sealed DRY runs end to end.
- Blind facts (sealed DRY, random-walk outcomes): 1,131 long higher-low confirmations, 186 GRIND entries on 103 sessions
  (1.8 per session); SE of the mean excess 0.144 U. At the explore effect size (0.226 U) the chance of the CI clearing 0 is
  about 35 percent at that SE and about 20 percent at a realistic one (the explore real-outcome SE was about 1.5 x its DRY).
  Sealed data complete: 269 RTH sessions, sigma present on every RTH minute; 15 short (holiday) sessions, as in explore.

## Next-step tree

- PASS -> a forward watch-only log on live bars plus the order-book layer at the defended pullbacks (2026-06-15+ explore,
  11-18+ forward); any Sim1 use only through hr-031, hr-073 and the user's go.
- NOT PASSED -> the sealed year is spent for this family. At about 20 percent power this is not a powered null (co-025): the
  idea stays PARKED with both reads reported side by side, and the forward watch-only log is the remaining path.
