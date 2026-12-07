# J223 (Gemini Hydrogen High): a veteran's field guide to decision points. THINKING ONLY, no data, no tests

You are the trade thinker here. A trader who is still learning asked for help with this, in their words: "market mechanisms where
traders need to make a decision and there could be great risk reward at certain points based on what the market is showing you. These
are things that veterans in the markets look for that I do not know how to spot."

They trade ONE micro Nasdaq future (MNQ), intraday only, flat by 16:59 New York time, cash hours and overnight both possible.
An earlier answer of yours gave this example of the kind of idea they mean: "When NQ sweeps the overnight high in the first 30 minutes
of cash hours while ES and TICK fail to confirm, price tends to revert back toward VWAP / the open." The work since then tested mostly
fixed clock times on every day (the same trade at 15:50 on every big day, for example) and found nothing. The trader's point is that a
veteran does not trade a clock; a veteran reads a SITUATION: someone is trapped or forced, the market SHOWS it, and there is a nearby
price where the read is plainly wrong.

## What to write

A field guide of EIGHT situations for index futures, written to teach. Plain English. No jargon unless you explain it in the same
sentence. For EACH situation, at most 170 words, in this fixed order:

1. **Name** (plain words, says what is happening).
2. **Who is trapped or forced**, and why they must act soon.
3. **What the market shows as it forms**: three tells, in the order they appear. Each tell must be something that can be computed from
   the data listed below; say which series and what comparison (for example "NQ makes a new high for the session; ES does not within
   the same two minutes").
4. **The decision point**: the moment to act.
5. **Where you are wrong**: the price that disproves the read, and roughly how far away it usually is as a share of the day's range.
6. **Where it pays**: the natural target and the reward-to-risk a veteran expects.
7. **How it fails**, and the look-alike that is NOT this situation (what a beginner mistakes for it).
8. **Best and worst kind of day** for it (balanced day, trend day, news day, quiet overnight).
9. **Your honesty line**: is this practitioner lore, or is there published evidence; and how confident are you that it survives costs
   on one micro contract (high / medium / low), in one sentence. Do not invent statistics. Say "lore" when it is lore.

Then three short sections:

- **Rank the eight** on: how clearly our data can see it; how often it happens (per week); how clear the "wrong" price is.
- **The three to learn first**, and why those.
- **A drill**: how a learner practises SEEING these on replayed charts before risking anything (what to mark, what to write down).

## Data the trader has (design only against this; say so when a situation needs something else)

- NQ one-minute bars 2010 to now; NQ ticks (every trade, with buy or sell side) about 10 years; order-book depth for about 100 recent
  sessions.
- One-minute bars for ES, the Russell (RTY), the 10-year note (ZN), the euro (6E), VIX futures (VX). Daily VIX and one-day VIX.
- Nasdaq breadth, cash hours only, since May 2026: advance-decline (NISS) and at-ask minus at-bid volume (ABVDIFF).
- Volume profile levels (point of control, value area high and low, prior day high and low, overnight high and low, opening range,
  session VWAP, weekly VWAP).
- No options data by strike. No closing-auction imbalance feed.

## What the app already detects (do not re-describe these as new; you may build on them as ingredients)

A sudden drop in resting orders followed by a fast move ("liquidity pull"); stop sweeps; absorption (heavy one-sided trading that gets
nowhere); a strong first half hour that continues; the first break of the overnight or first-hour range; a slow grind up with defended
pullbacks; fades at profile and pivot levels.

Tested ALONE on history, several single ingredients did not pay after costs: a sweep by itself, absorption by itself, a failed push by
itself, a clock time by itself. So favour situations that are a COMBINATION: a trap, plus something outside NQ refusing to confirm,
plus a clear wrong price. For each situation add one line: "pieces already tested" with register row numbers if you find them.

## Rules for this job

- READ ONLY. You may read `ARCHITECTURE.md` and `docs/IMPROVEMENT_REGISTER_20261104.md` (read a row's LAST column for its status).
- Do NOT run any script. Do NOT query the database. Do NOT open any data file, any file under `scratch/onoff_journal/`,
  `reports/sim_forward_reads/`, `public/`, or anything holding market data after 2025-05-16. No outcome of any trade is to be read.
- Do NOT edit anything in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J223.md`.
- Do not start other agents or jobs.
- Length cap: 1,500 words in total. Finish by writing the file; print one line when done.
