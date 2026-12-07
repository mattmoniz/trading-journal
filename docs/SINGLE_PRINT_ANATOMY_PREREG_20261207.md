# What a single print looks like at the trade level (register row 370; describe only)

STATUS: REGISTERED 2026-12-07 14:23 ET, before the measurement is run. Describe only: NO counted test, NO trade, no verdict word.
Family `single_print_20261207` (the look is logged with 0 tests). Script `scripts/edge_plan/single_print_anatomy.py`; claim `single_print_anatomy_20261207`.

## 1. The user's question (2026-12-07, after the balance-day result and the single-print plan)

> "Odds aren't showing up right from what you see because I think you're probably not testing the right question. are the right aspect. It takes a
> little bit of memory, but also forecasting with statistics and just sort of following certain attributes of the trade. I see single prints on daily
> charts. Like the moment a single print happens, what do you see on the bedside in the ask size and the tick level that like represents that
> precipitous drop with no overlap or retracement? It just goes down until it doesn't. Like, what is the actual smallest level of data show you and is
> that something we can target or put a signature to or something?"

Every test today asked what happens AFTER the fast move, when price returns to what it left behind. The user asks about the fast move itself. This
row measures it before anything is proposed.

## 2. What data exists

- 2016-2025 (the test window): every trade, with its time to the millisecond, price, size, and whether the aggressor hit the bid or lifted the ask.
  No resting sizes.
- The book (resting bid and ask sizes, 10 levels): only since 2026-06-15, about 100 to 170 sessions. Not read here. What it showed around fast moves
  was measured on 2026-11-23 (claim `vacuum_book_pull_seconds_20261123`, 1,081 onsets on 82 sessions): the book thinning on the side price moves into,
  in the 15 seconds before, did not separate the moves that paid from those that did not (it could only have seen 23 to 33 dollars a trade or more).

## 3. What is measured

For each of the 2,376 strip-making half-hours of row 369 (2016-09-09..2025-05-16, all hours), from the trades:

- **The one-way leg**: from the LAST trade at the extreme against the move to the FIRST trade at the extreme with it, inside the half-hour. Its size
  (points, share of ADR20), its time, the worst pullback inside it.
- **Who was hitting**: the share of contracts whose aggressor was with the move. **How busy**: contracts a second. **How easily it moved**: points
  per 1,000 contracts. **Big prints**: the share of contracts in prints of 10 or more.
- **Before it starts**: the same readings over the minute before the leg.
- **How it starts**: how much of the leg is done, and who is hitting, after 10 and 30 seconds.
- **Its shape**: the share of the leg made in each third of its time.
- **How it ends** ("it just goes down until it doesn't"): who is hitting and how busy it is in the 30 seconds before and after the extreme; the
  bounce over the next 5 minutes; how often a new extreme follows within 5 minutes and after how deep a pullback.

**The yardstick**: the same clock half-hour on the nearest earlier day that made no strip there, with that half-hour's own biggest one-way leg in its
own direction. Only half-hours whose trades span exactly the minute bars' high-to-low range are kept (the tick-level alignment check).

## 4. What would make the reading misleading (said before the numbers)

- The strip-making legs are chosen BECAUSE they went far. Their size, speed and one-sidedness are true by construction and are not a signature. Only
  the readings from BEFORE the leg and from its FIRST SECONDS could be one, and only against the ordinary half-hours' same readings.
- The ordinary leg is also the biggest leg of its window, so part of any "hitting with the move" figure is mechanical in both columns.
- A difference seen here is a description on the years it was found in. A signature needs its own registered test over every moment of every day
  (with the false starts that never became a strip), against the exact random-walk yardstick, power stated first.

## 5. What is already known that bears on it (not repeated here)

- The user's own liquidity-pull detector (thin book, fast bars, rate of change) finds these moves live and logs them in shadow. On 9,116 starts the
  move after the detection continued 50.2 times in 100.
- A burst out of a quiet market (row 284) carried on in 2016-2025 and did not on the held-back year.
- The one tick reading that held up on untouched years is the opening half-hour's one-sidedness (rows 295-298), now the strong open on Sim1.

## 6. Next steps, fixed now

- **A before-or-first-seconds reading clearly different from ordinary half-hours**: it becomes ONE registered signature test (every moment the
  signature appears, all hours; does price go another fixed distance before it gives the same distance back; exact baseline one in two), with power
  and odds told to the user first.
- **Differences only in what is true by construction** (size, speed, one-sidedness during the leg): said plainly; no signature test from this row.
- **The end**: if the last 30 seconds look different from the middle (who is hitting, how busy), that is a candidate GET-OUT reading, also to be
  registered before any test.
- Pictures: three strip-making half-hours drawn by a fixed seed from the measured list, second by second (price, who was hitting, contracts a second).
