# Tell only in BALANCE: confirmation prereg (2026-11-28, frozen before any read of the confirmation sample)

User go 2026-11-27 ("You have my go" / "Keep research queue going"); lead #1 of the Opus xhigh 3-day review (scratch/opus_edge_review_20261127.md, look 621). Register row 210. Family `tell_balance_only_20261128`.

## Hypothesis (Market Profile: responsive vs initiative)
The AMT tell is a responsive trade: it pays while the market rotates in and around value and loses once price has accepted outside value. So tells fired while the causal va_ib regime is EXPANSION earn less than tells fired in BALANCE.

## Already seen (explore, NOT re-judged here)
V1 tell book 2023-04-04..2025-05-16 (scripts/amt_vbars/trades_V1_explore.csv, 1,760 trades): BALANCE +$6.41/trade (N 1,113) vs EXPANSION -$5.77 (N 647); day-blocked 90% CI of the gap [-22.4, -2.7] (Opus, look 621).

## Confirmation sample (never read for this question)
The SAME V1 rule (scripts/amt_vbars/trade.py simulate 'V1', run_trade.py context: 20-session warm-up of range / hourly baselines) on the 500-volume bars in scratch/volbars500_20260615 (2026-06-15..2026-10-27; non-sealed; before the live tell). Regime: the shared scripts/fire_sim/va_ib_regime.compute_causal_va_ib on NQ 1-min bars with ts < floor(signal-bar close) and the prior RTH value area (exactly the explore tagging, MF-2 fixed). One read, one look (tests = 1).

## Primary test (frozen)
Gap = mean net/trade of EXPANSION tells minus mean of BALANCE tells. PASS = the day-blocked bootstrap (5,000 draws, days resampled) 90% CI of the gap lies entirely below 0 AND standing down the EXPANSION tells (book delta = - sum of EXPANSION tells' net) is > 0. FAIL = the gap's point estimate >= 0. Otherwise INCONCLUSIVE. N floor: >= 40 EXPANSION and >= 40 BALANCE tells, else INCONCLUSIVE.
Reported, not judged: by direction, with-expansion vs against, halves of the sample, time of day.

## What happens next
PASS -> a log-only regime tag on every live tell fire (the L1 sidecar /regime), forward read at 40 EXPANSION-tagged live tells; then propose to the user replacing the direction-based tell LONG pause with the regime gate (user go; hr-073 combined replay first). FAIL -> park with the number (cv-034). INCONCLUSIVE -> forward tag only.
How it could fail: the V1 book is a bar-index simulation, not live fills; the live tell (TELL_DETECTOR_EXIT, book C flips) may behave differently; the regime and the tell's own break logic may overlap.
