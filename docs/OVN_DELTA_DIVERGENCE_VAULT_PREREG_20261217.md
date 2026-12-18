# Evening tug-of-war (delta vs price diverging hour by hour): the ONE look at 2011-2016 (register rows 645 / 646)

Frozen 2026-12-17 11:20 ET before any 2011-2016 outcome is read. Family / claim `ovn_delta_divergence_vault_20261217`. Script `scripts/edge_plan/ovn_delta_divergence_vault.py`.
The user's idea (11:17): "cumulative delta lean one way versus price going the other as the night progresses". Explore (row 645, look 1727, 500V bars, found AFTER looking, best of ~7 cuts): nights where 4+ of the 6 evening hours had hourly delta and hourly price change opposite, traded with the evening's price direction 00:00 -> 14:30: +$385 a night (90% +132..+645, 40 nights), halves +267 / +515, dose rising with hours (3: +17, 4: +385, 5: +1,161 on 4). User's go (about 11:20): "Do it if you think we should".

## Rule (1-minute bars, the stitched front month; V.frame)
- Night = a trade date's Globex evening. Hours k = 0..5 start 18:00 + k hours ET (bar START minutes; V.frame `clock` is the END minute, start = clock - 1, cv-140). Thin-front sessions skipped.
- Hourly delta = sum(ask volume - bid volume) of the hour's bars; hourly price change = close of its last bar - open of its first bar. An hour DIVERGES when the two have opposite signs.
- Fires when 4 or more of the evening's hours diverge. Side = sign(last close before 00:00 - first open at/after 18:00) (the evening's price direction).
- Entry = open of the first bar starting at/after 00:00 ET; exit = close of the last bar starting before 14:30 ET; no stop (as explored). $ = side x move / ADR20 x 872.1 x 2 - 2; ADR20 = mean session high-low of the 20 prior sessions (15+).

## Check stage (years already read, 2016-09-09..2025-05-16; cv-111)
The minute-bar rule must flag at least 70% of the 500V explore nights (row 645's 40), and its own explore result is printed (the figure the vault is held to). Vault COUNT of firing nights 2011-01-01..2016-09-08 (2010 has no buy / sell split) and the power, before any outcome.

## The one counted read
Mean $ a night on the vault nights > 0 with one-sided p < 0.05 (nights resampled) = CONFIRMED. Mean > 0 but p >= 0.05 = NOT CONFIRMED (lean stays, forward log decides). Mean <= 0 = NOT SUPPORTED (parked; co-025 floor not met at this N). Halves (split 2014-01-01) and the 3 / 5-hour doses described.

## What follows
CONFIRMED -> stays a forward paper log on the watch list with the vault result attached; a Sim1 seat is the user's decision. Otherwise as above.

## Check result (look 1728, 2026-12-17 11:21): FAILED, vault NOT opened
Minute-bar rule flags 41 explore nights, 10 of row 645's 40 (coverage 0.25 < 0.70) and makes -$63.6 a night (90% -373..+242, median -$256, 50% win); dose 2 h +29, 3 h -2, 4 h -122, 5 h +476. The 500V result depended on how volume bars straddle the hour boundaries. Row 645 lean withdrawn; no paper log; 2011-2016 unspent for this family.
