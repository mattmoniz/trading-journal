# Expiry-week morning long on the untouched 2010-2015 years (register row 486)

**FROZEN 2026-12-13 12:22 ET, before any 2010-2015 result.** The user's go, 12:20: "Yes, open the vault". It answers my offer: "whether to run the 2010-15 test of the morning trade. I can include the confirmed version". The go covers this test only:

- the morning long, at the open and half-hour-confirmed;
- NQ and ES.

The Monday-night overnight piece and every other idea are NOT read from the vault here.

## 1. The question

Is the expiry-week Mon-Thu morning up-move real, or an artifact of mining 2016-25? It was mined on 2016-01..2025-05-16 (claims `expiry_week_morning_map_20261213` and `expiry_week_confirm_overnight_map_20261213`, looks 1352-1355). It is also fading: 4 of the last 5 years were flat or negative, and the last 6 expiry weeks lost. So a pass here says the pattern was real over 16 years. It does NOT say it works now. The row 485 forward paper log is the "now" test.

## 2. Frozen rules (unchanged from row 485)

- **Expiry week:** the calendar rule `expiry_week_forward.expiry_friday_of()`. Mon-Thu of a Mon-Fri week whose Friday is dated the 15th to the 21st.
- **Trades:** built by the real functions `expiry_week_forward.calendar_keys()` / `build_rows()` / `legs_for()` (hr-022), on `scripts/statbook/days.py load()` bars, stat-book `full` sessions only.

| Arm | Rule (NQ and ES separately) |
|---|---|
| **V1 / V2: blind morning long** (row 485 arm A) | Long at the 09:30 open, out at the 11:29 close |
| **V1k / V2k: half-hour confirmed** (row 485 arm K1A) | Only if the 09:30-10:00 half hour closes above the open: long at the 09:59 close, out at the 11:29 close |

- **Net:** gross points / that day's ADR20, minus TODAY's cost ratio (NQ 1.5/628, ES 0.9/95; `calendar_vault.COST_ADR`, the house convention, archive hr-005 update). The era cost (1.5 or 0.9 pts / that day's ADR20) is shown as a described side number.
- **Window:** 2010-01-01..2015-12-31. The first usable day is the first with an ADR20, 2010-04-09 in row 484. That is about 68 expiry weeks: ~272 blind mornings and ~144 confirmed ones per market.

## 3. Counted tests and multiplicity

There are four hypotheses. Each is a one-sided `stationary_boot_p` (`scripts/quant/validate.py`) for mean net ADR20 > 0, on that arm's trades in date order. They are controlled by one graphical (gatekeeping) procedure, so the whole family's error rate is 0.05:

- V1 (NQ blind) and V2 (ES blind) each start with alpha 0.025.
- A rejected blind test passes its alpha to its own confirmed version (V1 to V1k, V2 to V2k).
- A rejected confirmed version passes its alpha to the other market's blind test (V1k to V2, V2k to V1).
- A confirmed version is never judged unless its own market's blind test was rejected first.

| Verdict (per arm) | Needs |
|---|---|
| **CONFIRMED** | Rejected by the procedure, AND both halves (2010-12 and 2013-15) have a positive mean, AND (blind arms only) the expiry-week mean is above the same rule's mean in other weeks' Mon-Thu mornings |
| **LEAN** | Raw p < 0.10 and both halves positive |
| **NOT SHOWN** | Otherwise |

Described, not counted:
- the other-weeks contrast for each arm;
- results by year, win rate, median, worst;
- the era-cost net;
- each arm's points and dollars at today's ADR20 (MNQ $2/pt, MES $5/pt).

## 4. Power, stated before the look

The planning standard deviations are the 2016-25 ones: NQ blind 0.377, NQ confirmed 0.275, ES blind 0.329, ES confirmed 0.254 ADR20.

| Arm | n (about) | Power at the mined size, alpha 0.025 (its starting alpha) | at half the mined size | MDE (5%) |
|---|---|---|---|---|
| V1 NQ blind (+0.046) | 272 | 0.53 | 0.17 | 0.057 |
| V2 ES blind (+0.040) | 272 | 0.53 | 0.17 | 0.050 |
| V1k NQ confirmed (+0.049), if V1 passes | 144 | 0.58 (0.69 at 0.05) | 0.19 | 0.057 |
| V2k ES confirmed (+0.038), if V2 passes | 144 | 0.44 (0.57 at 0.05) | 0.15 | 0.053 |

**Plainly:** mined effects usually shrink when tested on new data. If the true effect is half the mined size, the most likely outcome is NOT SHOWN, even if it is real. If it is the full mined size, the result is roughly a coin flip for each market.

## 5. Code check first

`scripts/mining/expiry_week_vault.py check` runs on the already-read 2016-01..2025-05-16 years. It must reproduce the map before the vault is touched (look 1355), at 3 decimals:

| | Mean (ADR20) | n |
|---|---|---|
| NQ blind | +0.046 | 432 |
| NQ confirmed | +0.049 | 229 |
| ES blind | +0.040 | 432 |
| ES confirmed | +0.038 | 228 |

`selftest` checks the graphical procedure on hand-worked cases.

## 6. Next-step tree (co-022)

- **CONFIRMED (either market):** the effect is real over 2010-25 for that market and arm. It goes into the 2027-Q1 mining registry (class B). The row 485 paper log keeps running as the "works now" test. Sim1 orders only on the user's word, with the recent fade stated plainly next to the offer. If built, it gets the 09:30 entry exemption (row 485 section 6), and NQ and ES stay separate.
- **LEAN:** parked. The paper log continues. No Sim1 offer from a lean.
- **NOT SHOWN:** the morning effect is most likely a 2016-25 mining artifact. The paper log arms A / K1A keep running, because they are frozen and free, but the morning trade is parked with its MDE. That is not a co-025 retirement count: the MDE is far above 0.015 ADR20. The Friday short (row 484 LEAN) is unaffected.
- **Autopsy on a failure:** the by-year signs, the expiry-calendar rule on Good Friday weeks (2014-04-14..17 included), half sessions, and whether the 2010-12 era of small ADR20 changes the sign under the era cost.

## 7. Result (added after the look, 12:24; nothing above was changed)

**NOT SHOWN on all four.** Vault look 1359. Code check look 1358 reproduced the 2016-25 map exactly. Claim `expiry_week_morning_vault_20261213`.

| Arm | n | Net ADR20 | p | Halves | Other weeks | Years up | Today (1 contract) |
|---|---|---|---|---|---|---|---|
| V1 NQ blind | 267 | +0.024 | 0.151 | +0.021 / +0.027 | +0.008 | 5 of 6 | ~+15 pts, +$30 |
| V2 ES blind | 267 | +0.025 | 0.105 (LEAN needs < 0.10) | +0.013 / +0.035 | -0.007 | 5 of 6 | ~+2.3 pts, +$12 |
| V1k NQ confirmed | 155 | +0.005 | 0.448 (never eligible) | | +0.022 | | |
| V2k ES confirmed | 141 | -0.001 | 0.511 (never eligible) | | | | |

- The blind entry kept its sign at about HALF the mined size. That is the usual shrink of a mined effect, and too small to tell from zero in 6 years.
- The confirmed entry is about zero.
- At the 2010-15 era cost every arm is negative.

Per section 6:
- The morning long is PARKED, with its MDE 0.057 / 0.050. That is not a co-025 count.
- The row 485 paper log keeps running.
- The Friday short (row 484, LEAN) is unaffected.
