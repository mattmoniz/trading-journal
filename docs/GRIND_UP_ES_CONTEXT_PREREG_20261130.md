# Pre-registration (EXPLORE; written 2026-11-30 before these outcomes are read): grind up on ES, and the overnight / busy-morning context

User, 2026-11-30: "Sure do es. Are you also considering overnight in this and rvol (for busier mornings)". Earlier the same day: "very
often the mornings tend to be busier and then once ... the bottom has been established ... it grinds the rest of the day". Two
families, one look each: `grind_up_es_20261130` (tests 1) and `grind_up_context_20261130` (tests 4). Script
scripts/grind_up/es_context.py. Register row 225. Results go to OPEN_THREADS, the claims and the register row, not into this file.

## 1. Grind up on ES (family grind_up_es_20261130, tests 1)

The FROZEN NQ rule (docs/GRIND_UP_PREREG_20261130.md; scripts/grind_up/build_events.py events_from = GrindWalker + quiet_table, the
same function the NQ build uses) on ES 1-minute bars (scratch/msm/minutes/ES_minutes.parquet, 2023-03-07..2026-11-26) with ES
sigma from the msm EWMA function (events.sigma_series, span 30 from params.json; the method must first reproduce the stored NQ
sigma exactly, else the run stops). Entries: long, k >= 2 strict higher lows, quiet, T in 10:00-15:00. Outcome and statistic:
the research's (read.py attach_outcomes): rest-of-day move from the close at T in U minus the ES same-clock long baseline over
ALL ES RTH sessions of the window; 1-day block bootstrap (5,000, seed 642). LEAD iff the 95 percent CI is above 0 AND both
chronological halves > 0 AND points per entry > 0. Reported: ES on VIX-down-trend days (look 657's V1, same definition).

ES has never been run through the grind rule, so this is fresh for the rule; but ES and NQ move together (many grind days and
minutes coincide), so an ES result is CORROBORATION of the NQ lead, not independent proof.

## 2. Overnight and busy-morning context (family grind_up_context_20261130, tests 4; Holm 0.05)

Per instrument from its own bars, all causal at T >= 10:00:
- O1 overnight up: the session's 09:29 close above its first (18:00 side) open.
- O2 overnight low holding: the RTH low from 09:30 to T (bars closed by T) is above the overnight (pre-09:30) low.
- R1 busy morning (RVOL): 09:30-09:59 volume above the median of the same window over the prior 20 sessions (>= 10).
- R2 wide morning: the 09:30-09:59 range in U (U at the 09:59 bar) above its prior-20-session median.
Statistic: EXCESS of flag = 1 minus flag = 0, block bootstrap, on the 563 NQ entries (their outcomes were read by looks 651 /
656: LEAD level only); Holm over the four. A flag is a LEAD iff Holm-significant AND the difference is > 0 in both NQ windows
AND on ES. Reported: each group's mean and n, the base rate of each flag over all sessions vs among grind entries.

## 3. Next-step tree

- ES lead -> corroboration recorded on row 221; the NQ forward read stays the verdict.
- A context lead -> reported on the live NQ grind entries with the same definition (docs/GRIND_UP_FORWARD_PREREG_20261130.md
  reports splits defined before the forward read); a refined rule only through its own forward prereg.
- Nothing -> parked with the resolution (co-025).

## 4. Frozen facts before the read

- Sigma method check: events.sigma_series on NQ_minutes reproduces the stored NQ sigma (sigma_sealed) exactly on all 1,135,360
  minutes (max difference 0.0), so the ES sigma is the msm sigma.
- ES build: 5,170 long swing confirmations 10:00-15:00; 561 grind entries on 347 of 920 ES sessions (1.6 per grind session);
  381 on a day with an NQ grind entry, 79 at the same minute as one.
- Context counts (yes / no): NQ O1 341 / 222, O2 396 / 167, R1 245 / 318, R2 299 / 264; ES O1 350 / 211, O2 425 / 136, R1 209 /
  352, R2 302 / 259. Base rates over all sessions vs grind entries: overnight up NQ 56 vs 61 pct (ES 55 vs 62); busy-morning
  volume NQ 51 vs 44 pct (ES 52 vs 37: grind entries come LESS often after a busy-volume morning, plausibly the quiet-tape
  condition); wide morning NQ 49 vs 53 pct.
- DRY (random outcomes): ES primary SE 0.087 U (MDE about 0.25 U at 80 percent power); context differences 95 percent CI
  half-widths 0.27-0.30 U. The counted run re-checks that the outcome code reproduces looks 651 / 656 before reporting.
