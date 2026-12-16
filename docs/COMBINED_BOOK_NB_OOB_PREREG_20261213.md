# The trend seat next to the opening-range seat on one account: plan (register row 508)

**Frozen 2026-12-13 22:52 ET, before any combined figure was computed.** Family / claim `combined_book_nb_oob_20261213`. Script `scripts/edge_plan/combined_book_nb_oob.py`. Described only: **0 counted tests**.

## 1. Why

- The whole-day trend rule becomes a Sim1 order seat (row 505; `docs/NOISE_BAND_SIM1_DESIGN_20261213.md`). Sim1 is the prop mirror, and at today's range the mirror's seat that fires is the opening-range break (OOB_ORB): STRONG_OPEN and VOL_CONTROL_CLOSE are benched by their 200-dollar caps.
- Both seats take the morning's side on NQ. The shared-account rule (first holder keeps, an opposite-side arrival yields, the same side stacks) decides what each one actually trades.
- hr-073 and the seat design (option E) owe this replay before the seat is judged: how often the two collide, who yields, what the pair does to the 63-session evaluation race.

## 2. Data (in-sample only)

- Sessions common to both books, 2016-10-10..2025-05-05, NQ. Nothing after 2025-05-16 is read; no held-back or vault look.
- **Trend seat (NB):** the seat spec, 1 MNQ: `noise_band_stop.walk_stop` with stop 0.25 x cash-hours ADR20 from the fill and no new entry after 2 stop-outs. With the busy hook off it must reproduce the saved `trades_NQ_s025_cap2.parquet` trade for trade on these sessions, or the run stops.
- **Opening-range seat (OOB):** the plain 2R rule as rebuilt from the live scanner (`lean_test2.oob_all()`, state OK), exit bar from `context_exits.walk`, 1 MNQ. The walker's points must equal the book's on every trade, or the run stops. Two versions: every trade (as traded), and the mirror's cap at today's range (trade only when the opening range scaled to today's range is 100 points or less = a 200-dollar 1R; the MES switch is not modelled, an MES position never blocks an NQ one).
- Costs 2 dollars a round trip, 2 dollars a point. Today's dollars: each session's points x (cash-hours ADR20 for the next session / that session's cash-hours ADR20), both seats on the same basis.

## 3. The replay (the house busy rule, minute by minute)

- OOB arrives at most once a session, at the bar after its fire bar, with a side that does not depend on NB.
- NB's path before OOB arrives cannot depend on OOB. So per session: walk NB alone up to OOB's arrival; OOB yields (no trade that day) if NB holds the OPPOSITE side at that minute; otherwise OOB trades and NB is walked with the hook: an NB entry leg on the opposite side while OOB's position is open yields (a held NB position still exits; NB is flat and its next check decides again).
- Same side: both hold (2 MNQ one way).
- Same-minute ties, fixed now: both arriving in the same minute = OOB first; an NB exit in the same minute as OOB's arrival counts as NB still holding (OOB yields). The count of each tie is reported so the choice can be seen to matter or not.

## 4. What is reported (all described)

1. Sessions; sessions with an OOB trade, an NB trade, both.
2. At OOB's arrival: NB flat / same side / opposite side (OOB yields). OOB trades lost and what they earned alone.
3. NB entry legs that yield to OOB: how many, on how many sessions, and NB's dollars on those sessions with and without the rule.
4. Dollars a session (as traded and today's dollars), swing, worst session, deepest fall for: OOB alone, NB alone, the plain sum, the book under the busy rule. Correlation of the two seats' session dollars. Share of sessions holding 2 MNQ one way.
5. The 63-session race (pass +3,000 before a 2,000 end-of-day trailing fall; `noise_band_prop.race`) for the same four, each "as measured" and "no edge".
6. The same race with NB's average cut to a quarter (its swings kept): the level the one fresh-months read (row 502) came in at.

## 5. Limits, said first

- In-sample on both seats. NB's in-sample average is about four times its fresh-months read; OOB's history is the rebuild's, not audited by a second method here. The "as measured" race is an upper picture, not a forecast; line 6 is the sober one for NB.
- The replay knows nothing of fills, latency, the daily loss limit, the cushion sizing or the other mirror seats.

## 6. What it leads to

- The numbers go to the user beside the seat's switch-on. The overlap policy (option A in the design) changes only on the user's word.
- Recommendation rule, fixed now: if in line 6 the busy-rule book fails the race more often than OOB alone by more than 2 points, Claude recommends the seat stays log-only on the mirror account (its twins still record every decision) until the paper log (row 501) is read. Otherwise no change to the plan (rehearsal OFF, then ON in Sim1).
- Next test after this one: the same replay with STRONG_OPEN and VOL_CONTROL_CLOSE added, once the range falls enough for their caps to let them fire. Retire rule: none needed (a description); it is redone if the seat spec changes.

## 7. Result (2026-12-13 22:59 ET; look 1403; `scratch/edge_plan/combined_book_nb_oob/result.json`, `sessions.parquet`)

In-sample, described, 2,132 common sessions 2016-10-10..2025-05-05. Script built by Gemini Hydrogen Medium (it found the lead's brief wrong on one point: `fire_min` is already the entry minute), read line by line and run by Claude. Parity before anything else: the trend seat with the hook off equals the saved trades (1,942 on these sessions); the opening-range walker equals the rebuild on all 544 trades it could place (27 of the rebuild's 571 fall outside the stat-book context). Points x 2 dollars minus 2 dollars a round trip on both seats, no slippage on either.

1. **Sessions:** opening-range trade on 544, trend-seat trade on 1,271, both on 291.
2. **When the opening-range trade arrives:** the trend seat is flat 458 times, on the same side 85 times, on the opposite side once (that one opening-range trade is lost; alone it made +248 in today's dollars). Ties: 2 same-minute entries, 1 same-minute trend exit.
3. **Trend entries that yield:** 3, on 3 sessions (the trend seat's dollars on those sessions: -30 alone, -456 under the rule, today's dollars).
4. **Dollars a session, as traded:** opening-range seat +2.37 (t 1.77; about +9.3 a trade), trend seat +10.25 (t 4.69), plain sum +12.63, book under the busy rule +12.58. Correlation of the two seats' session dollars +0.13 as traded (+0.23 in today's dollars). Both open on the same side on 10.3% of sessions (2 MNQ one way).
5. **The opening-range seat at today's range (geometry only):** on its trade days the opening range is a median 0.36 of that day's cash-hours ADR20 (5th percentile 0.21), which is 237 points at today's 651.2 (5th percentile 137). Only 3 of 571 trades (0.5%) would keep a 1R of 200 dollars or less on MNQ; about 17% would fit on MES. **At today's range the mirror's opening-range seat does not trade MNQ.** The "every trade scaled to today's range" lines therefore carry stops far above the mirror's cap; they are shown for completeness, not as what Sim1 would do.
6. **Today's dollars and the 63-session race (pass / fail):**

| | a session | swing | worst session | as measured | no edge | trend seat at a quarter |
|---|---|---|---|---|---|---|
| Trend seat alone | +45.3 | 431 | -1,081 | 49.8% / 35.6% | 21.2% / 70.1% | 25.9% / 63.2% |
| Opening-range seat alone, capped at today's range (3 trades) | +0.04 | 9 | -194 | 0% / 0% | 0% / 0% | 0% / 0% |
| Book under the busy rule, capped | +45.3 | 431 | -1,081 | 49.8% / 35.6% | 21.3% / 70.2% | 25.9% / 63.2% |
| Opening-range seat alone, every trade scaled | +14.0 | 307 | -1,357 | 22.9% / 31.6% | 14.7% / 46.3% | 22.9% / 31.6% |
| Book under the busy rule, every trade scaled | +59.0 | 583 | -2,012 | 50.2% / 47.6% | 23.8% / 74.7% | 33.7% / 63.8% |

**Reading.**
- The busy rule is not the issue: the two seats almost never oppose each other (1 trade lost one way, 3 the other, in 544 shared arrivals). Option A in the design stands on this evidence.
- The issue is size against the evaluation's limit. One micro of the trend seat at today's range swings about 430 dollars a session against a 2,000-dollar limit. At its in-sample average it passes a 63-session race half the time and fails a third; at a quarter of that (the level of the one fresh-months read, row 502) it passes about 26% and fails about 63%, little better than no edge (21% / 70%).
- At today's range the mirror is close to idle (this seat does not fit MNQ; STRONG_OPEN and VOL_CONTROL_CLOSE are benched by their caps), so a Sim1 mock evaluation with the trend seat ON would mostly be the trend seat's result.
- **The fixed rule in section 6 triggers in both versions** (the book fails more often than the opening-range seat alone by far more than 2 points). **Claude's recommendation: log-only on the mirror account until the paper log (row 501) reads.** The user has asked twice for real Sim1 orders; the recommendation goes to them with these numbers and their word decides (decision `noise_band_seat_orders_or_log_only_20261213`).
- Not modelled: the shared daily loss limit counts the trend seat's losses, so a bad trend day can block the mirror seats' later entries. The mirror's cushion equity does not include the trend seat (by construction).
