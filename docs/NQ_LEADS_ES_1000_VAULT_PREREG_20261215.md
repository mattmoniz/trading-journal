# Row 605: NQ up while ES is down at 10:00, long NQ to 15:55, ONE look at 2010-2016

Registered 2026-12-15 ~22:50 ET, before any 2010-2016 bar was read for it. Family / claim `nq_leads_es_1000_20261215`, ONE counted test. Script `scripts/edge_plan/nq_leads_es_vault.py`.
The user, asked "Do you want me to pre-register the NQ-leads-ES long and spend one look on the 2010-16 vault for it?", answered (2026-12-15 ~22:20 ET): "Im going to bed. Dont wait on me please work through all of this".

## 1. The question, in plain words

When NQ is up from the 09:30 open at 10:00 but ES is down, is buying NQ at 10:00 and selling at 15:55 better than on days when both were up?
Mechanism (a guess, not tested): a buyer working a big order in the large technology names lifts NQ while the wider S&P does not join. Such orders are usually worked over the whole day, so NQ's own buying carries on. On days when both rise, the morning move is the whole market and has no such leftover order behind it.

## 2. Where it comes from (and why it needs unseen years)

- Gemini's 10-year scan (`research_notes/gemini_es_nq_intraday_microstructure_handoff_20261215.md`, section 2C, on an external dataset 2016-05-31..2026-10-20): NQ 10:00-16:00 green 60.6% on 264 such days, IS 61.1% / OOS 59.8%. It was one of about 500 scans (retroactive look 1620), so on its own it is one sighting picked from many.
- Claude's re-derivation on repo bars 2016-06-09..2025-05-16 (look 1621): 62.2% green on 241 days against a 55.2% base rate (p 0.028 against the base, single test); the reverse (ES up, NQ down) 54.7%, both up 56.0%, both down 52.3%.
- Related but different: row 320 (markets AGREEING, NQ + ES + RTY one way) NOT SHOWN; rows 295-309 (the opening half hour's one-sidedness on NQ alone, the strong open) used a different reading at the same clock and spent its own vault look (row 296, family `opening_half_hour_20261204`). This row conditions on ES disagreeing with NQ; that cut was never read on 2010-2016.
- 2016-05-31 onward was read by Gemini and by look 1621 for this exact cut, so the vault window stops at **2016-05-30**. The sealed year (2025-05-17..2026-06-14) was read by Gemini's external data and is not used here or later for this family.

## 3. The rule (fixed now)

- Data: NQ and ES 1-minute bars (stitched front month, `screen_lib.load`, thin-front days dropped, prices in integer ticks). A day counts when both cash sessions have at least 300 bars and one contract, and NQ's cash-session ADR20 (mean range of the prior 20 usable cash sessions, at least 15) is known before the day. Bars are stamped at their start (cv-118).
- **sN, sE** = close of the 09:59 bar minus the open of the 09:30 bar, NQ and ES. Known at 10:00:00.
- **DIV** (the signal): sN > 0 and sE < 0. **AGR** (the control): sN > 0 and sE > 0. Any zero = not counted.
- **Trade**: on DIV days, long NQ at the open of the 10:00 bar, out at the open of the 15:55 bar (flat before the close, the prop account's rule). One trade a day.
- **R** = (15:55 open minus 10:00 open) / NQ cash ADR20.
- **Cost**: 1.5 points on today's NQ cash-session ADR20 (the rule's own range function, computed by the check stage from bars through 2026-12-15; the full-session ADR20 is printed beside it) = 3 dollars on one MNQ.
- **Counted (ONE test)**: diff = mean R on DIV minus mean R on AGR, one-sided p from the month-block bootstrap of both groups together (`screen_lib.diff_boot`). The AGR control removes NQ's own drift and its own morning direction, so a bull market alone cannot pass it.
- Halves split at 2013-06-01. Vault window **2010-03-11..2016-05-30**, `load(vault=True)`. Check window 2016-09-09..2025-05-16 (already seen; a 0-test look). Nothing after 2025-05-16 is read. The vault look is logged before a vault bar is loaded, and the script refuses to spend unless the check ran on the exact same file (hash, cv-111).
- RTH and Globex (hr-002): a cash-hours rule by construction (ES and NQ both need their 09:30 open); it does not apply overnight. Recorded, not untested.

## 4. Verdict (frozen)

- **HELD ON 2010-2016**: trade (mean R minus cost on DIV) > 0 AND diff > 0 AND diff p <= 0.05 AND diff > 0 in both halves.
- **POSITIVE, NOT CLEAR**: trade > 0 AND diff > 0, otherwise.
- **NOT SHOWN**: anything else.

Described, no verdict: the AGR control as a trade; all NQ-up days; NQ's plain 10:00-15:55 drift; DIV held 120 minutes; DIV before cost and at the cost then (6 ticks on that day's ADR20); DIV without the best 20 days; the reverse case (ES up, NQ down) as a short; both-down as a short; a random side on DIV days; eras 2010-11 / 2012-13 / 2014-16 and each year; the user's three context splits (2026-12-14 rule): prior-day VIX9D/VIX and VXN/VIX ranked against the prior 250 days, and NQ's 09:30-09:59 volume against its prior 20 days, in thirds (VIX9D starts 2011-01; VIX1D does not exist before 2022 and is not used).

## 5. Second build and checks before the spend

- Selftest 8 cases (clock of each price, groups, a missing ES bar or unusable ES session drops the day, frozen verdict, second build agrees day by day, windows and cost).
- Random walks (60 pairs of independent NQ / ES walks): DIV minus AGR +0.005 ADR20 (se 0.016): no built-in lean.
- Second build of every day from raw float prices with its own ADR20 loop (no `screen_lib` / `higher_tf` code): 0 mismatches required on both windows, or no result is computed.
- A review-only pass of this file and the script by a reviewer that did not write them, before the spend (hr-031).

## 6. What follows

- **HELD**: saved as a lead the same session (Leads to watch card from the result file, a forward paper log from the next session, a register line). No Sim1 orders: a trial seat is the user's call. The held-back year stays unopened.
- **POSITIVE, NOT CLEAR**: a lean; forward paper log, counts only.
- **NOT SHOWN**: parked as "2016-2025 only"; the forward count still runs as a cheap check if it costs nothing.
- In every case 2010-2016 is spent for this family: no other clock, cut, hold or side is read there afterwards.
- Retire rule (co-025): two pre-registered nulls, each able to see 0.015 ADR20 or less; this look's power is in section 7.

## 7. The check on 2016-2025 and the power of the look (written before the spend)

Check stage, look 1622 (0 tests), 2026-12-15 ~23:05 ET; result file `scratch/edge_plan/nq_leads_es/check.json`. Selftest 8 of 8; random walks DIV minus AGR +0.005 (se 0.016). Second build of every day: 2,150 days, 0 mismatches (the first run showed 403 days apart: my second build had averaged the last 20 USABLE sessions while `screen_lib.sessions` averages the usable ones among the last 20 SESSIONS; the second build now uses the rule's definition, the rule itself was not changed). Today's NQ cash-session ADR20 648.4 points (full-session 864.8; the rule uses the cash one), so the cost is 0.00231 ADR20 = 3 dollars.

The exact rule on the years it was found on (NOT evidence; the reference size), 2016-09-09..2025-05-16:
- DIV 229 days, AGR 883. Trade on DIV after cost +0.066 ADR20 (about +$86 a trade on one MNQ), p 0.052, 62% up; halves +0.077 / +0.054.
- **Counted contrast DIV minus AGR +0.034 ADR20 (about +$44), p 0.24**, 90% band -0.043..+0.112; halves +0.035 / +0.031. The frozen rule would read POSITIVE, NOT CLEAR on these years themselves.
- AGR as a trade +0.032 ($42); all NQ-up days +0.039 ($51; NQ's own morning lean, the row 300 / 320 sighting); plain drift +0.011.
- **DIV without its best 20 days -0.031 ADR20 (-$41)**: the whole gain sits in about 9% of the days.
- By year DIV beats AGR in 6 of 10 years (2017, 2019, 2021 and 2025 lose). Reverse case (ES up, NQ down) as a short: -0.001. Random side on DIV days: -0.004.
- Context (described): no clean pattern; the DIV gain sits in the low third of VIX9D/VIX and of opening volume, and in the middle / top thirds of VXN/VIX, each third about 70 days (se about 0.07): noise-sized.

**Power of the 2010-03-11..2016-05-30 look**: 1,559 sessions, about 163 DIV and 629 AGR days; standard error of the contrast about 0.053 ADR20. The look finds +0.132 ADR20 (about $171) 80% of the time. **Chance of p <= 0.05: 16% if the effect is as large as on 2016-2025, 9% if half, 8% if a third; 5% if nothing is there.** It also cannot count toward retirement (co-025 needs a look able to see 0.015 ADR20 or less).

## 8. Decision before the spend (Claude, 2026-12-15 ~23:10 ET): the vault look is NOT spent

The user's go was given before this power was known. On the years the idea came from, the money version of "NQ green 62% against 56%" is +$44 a trade with p 0.24 and turns negative without the best 20 days; a look with a 16% chance of clearing, which cannot retire the idea either, would spend the only unseen history for almost no information. The look stays unspent and available: running `vault --user-go "<words>"` spends it exactly as frozen above (the check hash is stored; any edit to the script needs the check re-run first, cv-111). Pending decision `nq_leads_es_vault_look_held_20261215` holds the user's override. Status: PARKED, 2016-2025 only, the counted contrast not shown on its own years.
