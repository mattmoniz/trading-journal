# Pre-registration (EXPLORE, leads only; written 2026-11-30 before these outcomes are read): grind-up x VIX state, and how to exit a grind

User, 2026-11-30, about the grind-up setup (register row 221): "does this trigger when VIX tends to go down ... less volatility
and usually means a move up in price? Also, is there any contango effect here or any kind of other VIX adjacent elements that
could ... signal a move up is coming ... the mornings tend to be busier and then once ... the bottom has been established ... it
grinds the rest of the day ... but not all the way up, so we would need to decide how to exit". Two families, one look each:
`grind_up_vix_20261130` (tests 4) and `grind_up_exit_20261130` (tests 3). Script scripts/grind_up/vix_exit_read.py. Results go
to OPEN_THREADS, the claims and register row 221, not into this file.

## 0. Status of the data

The population is the 563 research grind entries (scratch/grind_up/events.parquet: long, k >= 2, quiet, 10:00-15:00;
2023-03-07..2026-06-12 = the explore window, read by look 651, plus the sealed year, spent by look 656). Both windows' entry
outcomes are already read, so anything here is a LEAD. Confirmation = the live forward entries (docs/
GRIND_UP_FORWARD_PREREG_20261130.md), where these exact definitions will be reported beside the primary.

## 1. VIX state at entry (family grind_up_vix_20261130; daily CBOE data, iv_daily_history; all causal at T >= 10:00)

- V1 VIX trending down: VIX close(d-1) < the mean of VIX closes d-5..d-1.
- V2 VIX opened down: VIX open(d) < VIX close(d-1) (the 09:30 print, known before 10:00).
- V3 front of the curve calm (the contango-like shape available on history; VIX3M is not in the data): VIX9D open(d) < VIX open(d).
- V4 Nasdaq vol low: VXN open(d) below the median of VXN closes over the 60 sessions before d.
Statistic: the research's EXCESS (rest-of-day move from the close at T, in U, minus the same-clock long baseline over all
sessions of the same window). For each flag: mean EXCESS of entries with the flag minus without it, 1-day block bootstrap
(5,000 draws, seed 642), Holm 0.05 over the 4. A flag is a LEAD iff Holm-significant AND the difference is > 0 in both the
explore and sealed windows. Reported: each group's n and mean, USD per entry, VIX1D / VIX (from 2022-05) and VVIX level as
context only.

## 2. Exits (family grind_up_exit_20261130)

Same entries, same entry price (the close at T); exit rules walked forward with the SAME zigzag state (GrindWalker over all
bars, the research build), exit at the close of the deciding bar; anything not triggered holds to the RTH close (E0):
- E1 grind breaks: the first r 0.5 swing LOW confirmed after T that is not a higher low (close at or below the previous
  confirmed low).
- E2 time: 15:00 (the close of the 14:59 bar).
- E3 highs stop rising: the first r 0.5 swing HIGH confirmed after T whose close is below the previous confirmed swing high.
Statistic: per entry, (exit rule's move - E0's move) in U, paired, 1-day block bootstrap; Holm 0.05 over E1-E3. A rule is a
LEAD iff its paired mean is > 0, Holm-significant, and > 0 in both windows. Reported: each rule's mean move and USD per
entry, how often it triggered, median minutes held. Prior from this app (not a test): exits have rarely beaten holding (0 of
14 earlier landmark exit rules), and the grind's gain builds late (60 minutes +0.03 / +0.09 U vs the close +0.23 / +0.20 U).

## 3. Resolution (stated before the read)

DRY (random outcomes, VIX part): reported in section 4. The exit rules' trigger times use prices after T, so no blind DRY
exists for them; their paired SE is reported with the read. Both families are leads at most.

## 4. Frozen facts before the read

- 563 entries (explore 377, sealed 186). Flag counts (yes / no / missing): V1 362 / 201 / 0; V2 189 / 374 / 0; V3 426 / 127 / 10;
  V4 319 / 234 / 10 (missing = sessions with no CBOE print, e.g. CME-only holidays).
- Blind base rates over all 2023-04..2026-06 sessions vs the grind entries: VIX trending down 55 vs 64 percent; VXN low 48 vs
  58 percent; VIX9D < VIX 72 vs 77 percent; VIX opened down 35 vs 34 percent. The grind rule (NQ's own quiet tape) already
  leans toward calm-VIX days without using VIX.
- DRY (random outcomes): the flag-minus-rest differences have 95 percent CI half-widths of about 0.29-0.34 U, so only a VIX
  effect of roughly 0.4-0.5 U or more could clear Holm (more with real fat tails). The live reader's outcome code is
  checked against looks 651 / 656 inside the counted run (any mismatch aborts before a number is reported).
