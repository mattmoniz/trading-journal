# LLM day read: two paper entries on the tracking tournament (register row 434)

FROZEN 2026-12-09 22:11 ET, before any read exists. User, 2026-12-09: "I want this to be as smart as llms are in predicting",
"Whats the fastest news source", then "Yes setup with free sources" and "Use gemini too for work".
Family / claim `llm_day_read_20261209`. Script (to build) `scripts/edge_plan/llm_day_read.py`. Paper only: no orders, no Sim1,
no automatic promotion (row 431's rule, "I just want to track it"). Forward only: an LLM has read the past, so any test on
history leaks; every scored day is after both models' training.

## What it is
Twice each trading day an LLM gets one briefing (today's scheduled US releases, headlines since the previous cash close, our
own NQ price numbers) and gives one forecast: direction (up / down / none), confidence (50-100), day size (smaller / normal /
larger) and a short reason.
- Morning read, about 09:00 ET: scored window 09:30 open -> 16:00 close.
- Midday read, about 12:30 ET: scored window 13:00 -> 16:00 close. Added because forward reads cannot be backfilled later and a
  second call a day raises the sample.
Two readers get the identical briefing: T10 Claude (`claude-opus-5-5`, effort high, JSON-schema output, Anthropic Python SDK)
and T11 Gemini ("Gemini 4 Hydrogen (Medium)" through the `agy` CLI in an empty working folder). The system prompt is the file
`scripts/edge_plan/llm_day_read_prompt.md`, sha256 `07a5eb4e9aad6a10e5a345f8200ec1112d347a2ea28034e6a156e264a571ed7c`, loaded at
run time and its hash logged with every read. A change to that file, to a model id or to the briefing layout ends the entry and
starts a successor under a new id (a different forecaster is a different entry). No fallback model on a refusal, for the same
reason: a refusal is a missed read.

## Sources (free; each fetched from this machine 2026-12-09 22:03 ET and returning current items)
Calendars: BLS release calendar `https://www.bls.gov/schedule/news_release/bls.ics` (ET times; runs to 2026-12-30 today, refetched
at every read); BEA `https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics` (UTC times); Census
`https://www.census.gov/economic-indicators/calendar-listview.html` (table rows; today it starts 2027-01-04, so Census releases are
missing until then); Treasury auctions `https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json`
(`competitiveAuctionCloseDate` / `competitiveAuctionCloseTime`); FOMC decision days from
`scripts/edge_plan/tracking_tournament_fomc_forward.csv`.
Headlines (title, source, time only): Federal Reserve press `https://www.federalreserve.gov/feeds/press_all.xml` and speeches
`.../feeds/speeches.xml`; BLS latest `https://www.bls.gov/feed/bls_latest.rss`; FinancialJuice
`https://www.financialjuice.com/feed.ashx?xy=rss`; CNBC `https://www.cnbc.com/id/<id>/device/rss/rss.html` for ids 100003114
(top), 20910258 (economy), 15839069 (markets), 10000664 (finance); MarketWatch
`https://feeds.content.dowjones.io/public/rss/mw_topstories`; WSJ markets `.../public/rss/RSSMarketsMain`; investingLive
`https://investinglive.com/feed/news`; Nasdaq `https://www.nasdaq.com/feed/rssoutbound?category=Markets`; Seeking Alpha
`https://seekingalpha.com/market_currents.xml`; Investing.com `https://www.investing.com/rss/news_25.rss` (its times carry no
zone; they matched UTC against the other feeds); Google News
`https://news.google.com/rss/search?q=stock+futures+when:1d&hl=en-US&gl=US&ceid=US:en`; BBC business
`https://feeds.bbci.co.uk/news/business/rss.xml`; NYT business `https://rss.nytimes.com/services/xml/rss/nyt/Business.xml`.
Tested and NOT used: MarketWatch marketpulse and realtime (last items 2025), Yahoo Finance rssindex (404).
Window: items published after 16:00 ET of the previous weekday and before the fetch; newest first; de-duplicated by link and by
normalised title; at most 40 a source and 250 in all. Every fetched item is also appended to a per-day store with our own
first-seen time, so an optional extra `snapshot` run (say 02:00) can fill the hours a short feed no longer shows.
A source that fails or returns nothing is named in the briefing and the read goes ahead; such reads are scored and counted as
degraded. Requests carry a generic client name and nothing about the user or the project.

## Price numbers in the briefing
From `price_bars_primary` (symbol NQ, both time bounds on every query, cv-009). Usable bars: stamped at or before the current
minute minus 2 (bars are stamped at their start, cv-118; ingestion lag, cv-011). If the newest usable bar is more than 6 minutes
old the block says prices are unavailable and the read is flagged `prices_stale` (hr-014).
Morning: last price and its time; previous cash session open / high / low / close / range and where it closed in its range;
change from that close in points, % and ADR20 units; overnight (since 18:00) high / low / range, range as % of ADR20, where last
sits in it; last against the previous cash session's high and low; ADR20 (mean cash range of the last 20 full sessions); the last
five full sessions' open-to-close change and range; base rate (share of the last 250 full sessions, or as many as the table
holds, that closed above their 09:30 open). Midday adds today's 09:30 open, high, low, last, range as % of ADR20, where last sits
in today's range, and the afternoon base rate (16:00 close above the 13:00 open).
A full session has at least 380 of its 390 cash minutes. Contract rolls: each day uses the contract holding most of its cash
bars; when the previous cash session is on a different contract than the newest bar, the lines comparing the two say "n/a
(contract roll)".

## The log
`scratch/edge_plan/llm_day_read/reads.jsonl`, append only: date, slot, reader, model as returned, fetch and answer times,
on-time flag, test flag, prompt hash, the full briefing text, sources ok / failed, flags, raw answer, parsed fields, token
usage, request id.
- On time: the answer is written 08:55:00-09:29:00 ET (morning) or 12:25:00-12:59:00 ET (midday). Anything else is logged and
  never scored. Reads made with `--test` are never scored.
- One scored read per date, slot and reader. After a failure (API error, timeout, refusal, invalid JSON, a field out of range)
  one retry is allowed while still on time. After a valid read there is no second call.
- A day the machine is asleep or the timer does not run is a missed read: counted, not scored.

## Scoring (after the close, same bars)
Morning: enter at the open of the 09:30 bar, exit at the close of the 15:59 bar. Midday: enter at the open of the 13:00 bar, same
exit. up = long 1 MNQ, down = short, none = no trade. $2 a point less $4 a round trip ($7 stressed), `level_absorb.net_usd`. No
stop and no target, so the exit is the same for both sides and needs no random-direction control (cv-029); the worst move against
the call inside the window is recorded for a later stop question, not tested. A window is scored only on a full session with
its entry bar and 15:59 bar present on one contract (half days and data gaps drop out, counted).
Size: the cash session's high-low range divided by the ADR20 printed in that morning's briefing.

## Tests: 4, Holm, family alpha 0.10 split evenly over two reads (0.05 each)
- D-C / D-G: each reader's direction calls, both slots pooled: mean net $ per scored call above a day-block permutation null
  (the days' outcome pairs are shuffled against the days' call pairs, 20,000 times, fixed seed; it keeps the reader's long /
  short / none mix, so a rising index cannot pass it). One-sided.
- S-C / S-G: each reader's morning size call: mean (range / ADR20) on its "larger" days minus its "smaller" days, labels
  permuted across days, one-sided; needs at least 10 calls in each class, else not testable at that read.
Reported next to them, not tested: each slot alone; always-long on the same windows; hit rate against the up share; confidence
buckets (50-59, 60-69, 70+) against realised hit rate; days both readers agree; the size call against a persistence call (the
previous session's size class); counts of missed, late, invalid and degraded reads.
Read 1: 26 weeks after the first scored day. Read 2: 52 weeks. Each uses every scored call through its date (the day cannot be
chosen). CONFIRMED = passes Holm at a read with mean net above zero at $4 and at $7. A LEAN = mean net above zero with an
uncorrected p below 0.10 (the watch bar: it earns more paper time, nothing else). Otherwise NOT SHOWN at that read.

## Power, stated before the first read
From NQ 2011-2020 (2,469 full sessions): open-to-close move SD 0.70 ADR20, mean absolute move 0.52 ADR20, close above open on
54.4% of sessions. Assuming skill is unrelated to the size of the move, about 125 scored mornings in 26 weeks, and the midday
call adding 40% to the effective sample (my assumption, not measured), the chance a direction test is CONFIRMED is roughly:

| true share of calls right | Read 1 (26 weeks) | Read 2 (52 weeks) |
|---|---|---|
| 50% (no skill) | 1% | 1% |
| 55% | 10% | 20% |
| 60% | 39% | 71% |
| 65% | 76% | 97% |

So this confirms only a strong reader: about 2 calls in 3 right within six months, or 6 in 10 within a year. A 55% reader, which
would be worth having, most likely still reads as a lean after a year. Frequent "none" answers lower every figure. The size call
is a much easier target (scheduled-news days are plainly bigger) and matters only if it beats the persistence call.

## Board, next steps (co-022), known gaps
Models > Tournament, phone and app (cv-110): today's two reads per reader (direction, confidence, size, reason), calls, hit
rate, net $, the baselines, missed / degraded counts, the read dates, "not judged until the read". Not blind.
- CONFIRMED (direction): your call: longer paper, or its own prereg to use the read as a day-bias filter on paper setups.
- A LEAN at Read 1: carry on to Read 2. NOT SHOWN at Read 2: the direction score stops; autopsy in the register names which of
  no skill / too few calls / confidence miscalibrated, with the numbers; the reason text can stay as a morning note if useful.
- Size call CONFIRMED and ahead of persistence: offer it as an input to the size forecast under its own prereg.
Known gaps: the official calendars omit ISM, jobless claims, ADP, Michigan sentiment and earnings (headlines only); Census rows
start 2027-01-04; no options data; `agy` is an agent and may search the web by itself (still pre-window information, but the
two readers are then not on identical inputs); a provider can change a model behind a fixed id (the returned model name is
logged). Timers are the user's call: the script is run by two cron lines handed over with the build.
Cost: Claude API, a briefing of roughly 10k tokens in and a few thousand out per read; measured on the first test read.
