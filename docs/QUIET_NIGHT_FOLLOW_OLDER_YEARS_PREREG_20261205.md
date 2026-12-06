# After a quiet night, follow the night's direction: the older years (2010-2016), one look

Register row 326. Family / claim `quiet_night_follow_older_years_20261205`. Runner `scripts/edge_plan/older_years_checks.py`
(family B). Drafted 2026-12-05 19:48 ET. User, about 19:42 ET: "Can we use it effectively and trade it / Go both", in reply to
"Reply "go" for the break trade alone, or "go both" to add the quiet-night test." Sections 1 to 8 are FROZEN at the commit that
adds this file, before any bar of 2010-03-11..2016-09-08 is opened for this rule. Section 9 (the code check on 2016-2025 and
the power) is added and committed before the look. The result goes in section 10.

## 1. The question

In 2016-2025, after a night of low volume, the NQ cash session went the same way as the night more often than not, and
following the night from 09:35 to the close read +96 dollars a trade on one MNQ. Did the same rule pay in 2010-2016?

## 2. What has already been seen (disclosed)

- Row 324 rigor (look 936), a description with no verdict, NQ 2016-09-09..2025-05-16, one MNQ at ADR20 910.4 after a 1-point
  cost: quiet nights, follow the night from the 09:35 open to the 15:59 close, +96.18 [+38.94, +151.53], one-sided p 0.0039,
  n 709, wins 55.9%, halves +68.10 / +123.40, 2023-25 +113, 8 of 10 years above zero, +32 without the best 20 trades.
- Against it: ES read +14.15 (p 0.34), and the lean was larger when the night's move was small.
- Selection: it came out of a description that showed two groups (busy, quiet), three exits and two markets. It was never a
  registered test. That is why unread years are needed.
- The busy-night fade from the same description is NOT read here. I advised against spending a look on it (about 1 chance in
  10) and the user's go covers the quiet-night rule only.
- The 2010-2016 bars have been read four times for other rules (looks 865, 883, 899, 921). None used the night's volume or the
  night's direction.

## 3. Data

NQ full-history stitched 1-minute bars, trade dates 2010-03-11..2016-09-08. ES, same window, is the second market. Thin-front
sessions are excluded. Sessions without an ADR20 or without 30 reference sessions for the rank drop out.

## 4. The rule (frozen; row 324's reading and walk, unchanged)

- **Session.** A full cash session (at least 385 bars), a night of at least 300 bars, one contract, not thin.
- **Quiet night.** The night's volume (18:00-09:29) ranked against the same span of the prior 60 traded, non-thin sessions (at
  least 30 needed). QUIET = rank 1/3 or lower. Known at 09:30; no cash bar is used.
- **Direction.** The sign of the 09:29 close minus the 18:00 open. A flat night is dropped.
- **Trade.** Enter at the open of the 09:35 bar (after the app's opening dead zone), in the night's direction. Out at the close
  of the 15:59 bar. No stop.
- **Units.** Points with the trade divided by that day's ADR20, less a 1.0-point round trip at today's range (ADR20 910.4).
  Dollars on one MNQ = 2 x 910.4 x the mean.
- BUSY-night sessions (rank 2/3 or higher) are dropped before any outcome is computed.

## 5. The counted test and the rule (frozen)

ONE test: NQ, quiet nights, the mean above zero, one-sided. p = the larger of the day-block and the month-block bootstrap.

- **CONFIRMED** = p under 0.05, AND dollars above zero, AND both halves of the window above zero (split at 2013-06-10), AND ES
  above zero.
- **SAME DIRECTION, UNDER THE BAR** = NQ is above zero and a condition fails.
- **NOT SUPPORTED** = NQ is at or under zero.

## 6. Described, no verdict

Exits at 10:29 and 11:59; nights that went up and nights that went down; the larger and the smaller half of the night's move;
each year; without the best 20 trades; the same rule on middle-volume nights and the gap quiet minus middle (a control: is it
the quiet night, or did nights carry in general in those years?); the same trades at their own years' range with a 1-point
cost. Not read on these years: busy nights, other cut points, other entry times.

## 7. Next steps

- **CONFIRMED.** A registered candidate. Next, in order: (1) one look at the bars after 2025-05-16 on a separate go ("is it true
  now"); (2) a stop for it, registered and tested on bars it has not seen, because a trade with no stop swings about 900
  dollars a day on one MNQ at today's range, which is too large against a 2,000-dollar loss limit; (3) a paper log.
- **SAME DIRECTION, UNDER THE BAR.** Not a tested edge. Parked as described. Only new bars can add evidence.
- **NOT SUPPORTED.** Parked. The 2016-2025 reading is put down to selection among the groups, exits and markets of row 324.
- Whatever the outcome, no variant (cut point, entry, exit, stop, busy nights) is read on 2010-2016 afterwards under this go.
- A failure gets its autopsy in the register row.

## 8. Limits

- 2010-2016 answers "was it true then", not "is it true now".
- About one trade every three sessions, and no stop: as it stands it is a lean, not yet a trade that fits the Lucid rules.
- Night volume grew over these years; the rank compares each night with the 60 sessions before it, so a trend in volume does
  not move it much.
- The dollar figures are today's dollars (ADR20 910.4, 1-point cost).

## 9. Code check and power (before the look; no bar of 2010-2016 opened)

Check (look 940, logged 2026-12-05 19:50:02 ET, `check B`): the older-years code path run on 2016-2025 reproduces the saved figures of
look 936 exactly: NQ 709 quiet nights at +96.18 and ES 754 at +14.15 (and the 10:29 exits). The look refuses to run unless
this check passed on the same file (hash stored).

Seen on 2016-2025 (in-sample, the reference; not a test):

| | N | $ a trade | 90% interval | one-sided p | same way as the night | halves | years above zero | middle-volume nights | quiet minus middle |
|---|---|---|---|---|---|---|---|---|---|
| NQ | 709 | +96.18 | +38.94, +151.53 | 0.0039 | 55.9% | +68.10 / +123.40 | 8 of 10 | -21.18 (n 656) | +117.35 [+35.77, +197.88], p 0.018 |
| ES | 754 | +14.15 | -38.29, +67.11 | 0.34 | 50.9% | -41.05 / +71.13 | 4 of 10 | -6.35 (n 629) | +20.50 [-60.47, +99.69], p 0.69 |

Expected in 2010-2016 (scaled by the length of the window): about 530 quiet nights, standard error about 40 dollars. A p under
0.05 needs about +65.5 dollars a trade, 68% of the seen size.

| If the true edge is | the look finds it |
|---|---|
| the seen size (+96) | 78% |
| three quarters of it (+72) | 57% |
| half of it (+48) | 33% |
| a quarter of it (+24) | 15% |
| nothing | under 5% |

Odds given to the user before the go: about 1 in 5 to pass. ES did not show the lean on 2016-2025, and the pass needs ES above
zero and both halves above zero.

## 10. RESULT (look 942, logged 2026-12-05 19:51:31 ET, after commits 25142b46, bcf332f4, ecb78c09): SAME DIRECTION, UNDER THE BAR; parked

User go: "Can we use it effectively and trade it / Go both". One look, the frozen rule, nothing changed. Recounts after the
look: 200 of 200 quiet-night trades (direction, entry, exit) and 200 of 200 night-volume ranks equal the plain recounts.

2010-03-11..2016-09-08, dollars a trade on one MNQ at ADR20 910.4 after a 1-point cost:

| | N | $ a trade | 90% interval | one-sided p | same way as the night | halves | years above zero | without best 20 | night up / night down |
|---|---|---|---|---|---|---|---|---|---|
| **NQ (counted)** | 541 | **+46.31** | -11.21, +103.60 | **0.0887** | 51.4% | -30.10 / +115.97 | 5 of 7 | -30.87 | +97.48 (n 326) / -31.28 (n 215) |
| ES | 552 | +49.29 | -6.09, +106.15 | 0.109 | 51.3% | -19.93 / +106.18 | 5 of 7 | -29.44 | +109.58 (n 303) / -24.08 (n 249) |

**Verdict by the frozen rule: SAME DIRECTION, UNDER THE BAR.** p is 0.089, not under 0.05, and the first half is below zero.

- Exits at 10:29 and 11:59: +15.33 and +14.28. By year: 2010 -85.3, 2011 +13.9, 2012 -71.1, 2013 +85.9, 2014 +310.1,
  2015 +16.6, 2016 +54.3. The top 5 days hold 55% of the total.
- The larger half of night moves +58.06, the smaller half +34.51 (on 2016-2025 it was the other way round).
- Control: middle-volume nights -50.18 (n 466); quiet minus middle +96.48 [+5.34, +188.78], two-sided p 0.084. On ES the
  gap is +26.17 (p 0.65).

**Autopsy.** The dollars come from one side only: following an up night paid (+97), following a down night lost (-31), in years
when the index rose. That is the market's rise carried by the longs, not the night's direction carrying into the day. The
share of sessions going the night's way was 51.4%, against 55.9% on 2016-2025. Without the best 20 trades the rule loses. The
one part that repeated in sign is quiet nights doing better than middle-volume nights on NQ, and it is not strong enough to
stand on.

**Next steps.** Parked as described. The look at 2010-2016 is spent; no variant is read on those years. Only new bars could add
evidence, and I do not recommend spending the look after 2025-05-16 on it.
