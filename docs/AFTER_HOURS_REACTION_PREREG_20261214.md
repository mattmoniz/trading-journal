# NQ after-hours reaction, 16:30 to 16:58 on big 16:00-16:14 days (register row 534)

Frozen 2026-12-14 10:48 ET, before any outcome was read. Script `scripts/edge_plan/after_hours_reaction.py` (sha dcb7f848f2b24e0b, selftest 21/21), family / claim `after_hours_reaction_20261214`, ONE EXPLORE look, 1 counted test.

## Why (mechanism, a named forced party)
Mega-cap companies (Apple, Microsoft, Nvidia, Amazon, Alphabet, Meta, Tesla) report after the 16:00 cash close. Their own shares then trade in a thin after-hours market, so dealers, index arbitrage desks and anyone holding index exposure must reprice it through NQ futures, the one deep market open. The question is whether the first quarter hour's repricing keeps going or gives some back before the prop account's 16:59 flat. The 16:00-17:00 slot is empty in the book, and these days are driven by company news, not by the day's own trend, so they should pay on different terms from the trend seat. Nothing in the register has tested it (row 404 covered buyback blackouts only).

## Rule (all causal)
- Event: on an ET day, the high-low range of the bars starting 16:00..16:14 (at least 10 bars) is above the 90th percentile of the same range over the previous 250 usable sessions (at least 120). No calendar is used; the tape itself flags the news. Without an earnings calendar some events will be other news, which is accepted.
- move = close of the 16:14 bar minus close of the 15:59 bar.
- Trade: 1 MNQ, in at the OPEN of the 16:30 bar, out at the CLOSE of the 16:58 bar, no stop. Before mid-2021 CME halted 16:15-16:30, so 16:30 is the first entry every year has. A missing bar, a contract change or a zero move drops the day.
- Cost: `noise_band_momentum.spec('NQ')`, $2.00 a round trip (fee plus one tick of slippage a side).

## The one look: pick, then check
- **PICK (not counted):** on 2016-09-12..2021-12-31, the side (with the move, or against it) with the higher mean net $ a trade.
- **CHECK (the one counted test):** that side on 2022-01-01..2025-05-16. PASS = mean net $ > 0 and one-sided HAC p <= 0.10. Otherwise NOT SHOWN.

## Beside (described, no verdict)
- Check-period gross; random-side placebo on the check trades.
- The whole window; by year.
- Exit at 16:44.
- Entry at 16:15, which exists only after the halt was removed.
- The same side on non-event days, to show the trigger matters.
- Reporting weeks (15 Jan-15 Feb, 15 Apr-15 May, 15 Jul-15 Aug, 15 Oct-15 Nov) vs other weeks.
- Context splits (standing rule, user 2026-12-14), on the whole window and on the check period:
  - stress = VIX9D/VIX at the prior close vs its trailing 250 median;
  - iv_level = VXN at the prior close vs its trailing 250 median;
  - rel_volume = 16:00-16:14 volume vs its 20-session median.
- VIX1D is skipped: it starts 2022-05 and only daily closes are on file; it goes on the forward log if this passes.

## Unsigned counts (read before freezing; no means, no sides)
- 281 tradeable events: 161 in the pick, 120 in the check. Per year 2017-2025: 22 / 55 / 20 / 44 / 20 / 38 / 17 / 44 / 21 (2016 is warm-up).
- 62% of events fall in reporting weeks; Tuesday to Thursday dominate (59 / 68 / 83 vs Monday 38, Friday 33).
- Event days' 16:00-16:14 range: median 62 pt vs 19 pt on all days.
- Check-period SD of the 16:30-16:58 move: $82 a trade, so the check finds about $16 a trade (8 pt) at 80% power (one-sided 0.10).
- The check-period contexts are lopsided, because big after-hours days cluster on stressed days (all sessions 55% stress-high; event days 87%):
  - stress 104 / 16;
  - iv 83 / 37;
  - rel_volume 111 / 9.
  So the low cells are thin and are read as described only.

## Odds and what happens next
My odds of a PASS are about 20%: the effect must be at least 8 pt on a 28-minute hold.
- **PASS:** a forward paper log the same session, and a LEAN on the Leads card. A Sim1 seat would need the user's word, plus a dead-zone exception: 16:00-18:00 bars new entries (cv-058).
- **NOT SHOWN:** parked (null 1). The pick-stage reading is reported anyway.

## RESULT (2026-12-14 10:49 ET, look 1445, script sha dcb7f848f2b24e0b, `scratch/edge_plan/after_hours_reaction/result.json`)
- **Pick (2016-09..2021-12, 161 trades):** WITH the move, +$7.97 net a trade (t 2.40, median +$1, 53% winners). Against the move: −$11.97.
- **CHECK (2022-01..2025-05-16, 120 trades): NOT SHOWN.** −$3.05 net a trade (t −0.34, p 0.63, CI −17.08 to +10.11); gross −$1.05. Random-side placebo: 55% of draws at or above.
- **By year:** 2017 −0.27, 2018 −0.39, 2019 +3.65, 2020 +23.90, 2021 +9.30, 2022 +16.22, 2023 −14.56, 2024 +4.42, 2025 −44.29 (n 21). The pick's edge was mostly 2020-21.
- **Beside:**
  - exit 16:44: +$1.13;
  - 16:15 entry (2021-06 on): −$1.10;
  - the same side on non-event days: −$1.47 (n 1,742), so the trigger does pick out something;
  - reporting weeks +$8.82 (n 173, t 2.06) vs other weeks −$5.65 (n 108), whole window, found after the fact.
- **Context (described):**
  - whole window: stress high +3.47 / low +2.55; VXN high +4.09 / low +1.02;
  - check period: stress high −1.47 (n 104) / low −13.38 (n 16); VXN high −3.10 / low −2.96.
  - No context rescues the check.
- **Verdict:** parked (null 1). The reporting-weeks hint is the mechanism's own variable (earnings rather than other news). It would need an earnings calendar with real release times and data not yet read (forward only, or the held-back months on the user's word), so it is noted, not chased.
