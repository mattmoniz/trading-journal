# Prereg: the POC join's 24h-VWAP distance rule, checked ONCE on the live paper rows (register row 583)

Frozen 2026-12-15 13:00 ET, before any live outcome is read. Family / claim `poc_join_vwap24_live_20261215`. 1 counted test.

## Where the rule comes from
- Row 581's described add-ons, looks 1556 / 1557: post hoc, on the 10-year fires.
- Fires whose price was >= 0.10 ADR20 PAST the 24h (18:00) VWAP in the trade's direction paid +$11 a trade at ADR 637.9 (both halves, n 1,382). Under 0.10 they lost.
- The cutoff was chosen after seeing the data, so this check is the honest test.

## Frozen rule
- IN when x = s x (P - VWAP24) / ADR20 >= 0.10. Otherwise OUT.
  - s = +1 LONG, -1 SHORT.
  - P = the close of the last COMPLETED 1-min bar before the fire, at ts <= floor(fired_at) - 1 min (cv-118).
  - VWAP24 = the volume-weighted typical price (H+L+C)/3 from 18:00 ET of the fire's CME session through that bar.
  - ADR20 = the mean full-session (18:00-17:00) range of the 20 prior sessions.
- Bars: `price_bars_primary` NQ 1-min, both bounds (cv-009).

## Sample (fresh: never used for the rule)
- `active_setups` with setup_type `POC_ROTATION_JOIN_LONG` / `_SHORT`;
- origin_status ACTIVE or SHADOW (hr-006);
- `is_cluster_primary` (hr-007);
- actual_pnl not null;
- `stale_entry_price_basis` not true;
- fired from 2026-08-31 to 2026-12-15 12:59 ET (the end is pinned, cv-021).
- The outcome is `actual_pnl` as stored (the live exit, $ per MNQ).

## Counted test
- H1: mean actual_pnl(IN) > mean actual_pnl(OUT), one-sided, from a day-blocked bootstrap (2,000 resamples of fire dates). Pass if p < 0.05.
- AND mean actual_pnl(IN) > 0.

## Beside
- n IN / OUT.
- Before / after 2026-10-12 (hr-061 boundary).
- Cash / overnight.
- A 0.05 and a 0.15 cutoff, described only.

## Power, stated before the run
- With ~1 in 8 fires IN (~55 of ~450) and a live per-trade sd of about $60, the minimum detectable gap is about $20. The 10-year gap is about $12-15 at that range.
- So the power is about 35-45%. A miss parks the rule (not a retire); a pass makes it a forward paper filter on the SHADOW rows.
- Nothing live changes either way. Promotion is the user's word.
