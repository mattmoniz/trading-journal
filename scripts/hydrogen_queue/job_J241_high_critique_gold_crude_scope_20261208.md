# J241 (Hydrogen HIGH, DESIGN CRITIQUE ONLY): gold and crude oil study plan, before any result is read

Read only. Do NOT run any script, do NOT read any parquet / scid / database, do NOT edit files, do NOT run any repo script with `--help`, do NOT spawn agents. At most 700 words. Plain English, no praise.

Read: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md (the plan). For context only: scripts/stat_model/roll.py (how the front month is chosen and stitched), scripts/stat_model/ingest_scid.py (how minute bars and at-bid / at-ask volume are built from ticks).

The trader: one micro contract, intraday only, flat before 17:00 ET, a prop evaluation account. Goal: a second market beside NQ.

Answer each, briefly, most important first:
1. WHAT WOULD FAKE A RESULT in stages C and D for GC and CL specifically? (roll handling with raw unadjusted prices and monthly CL rolls; the prior day's high / low / close when the front month changes overnight; settlement vs last-trade close for pivots; the 2020-04 crude collapse; daylight-saving shifts of the London fix; thin Asia hours; the at-bid / at-ask split of old tick files.) For each: how to detect it and the fix.
2. THE CONTROL in stage D ("matched non-pivot prices at the same distance and clock"): is it the right control? Name a better one if there is one, in two sentences.
3. TIMEFRAMES AND CLOCKS in section 2 and stage C: any clock that matters for these two markets and is missing, or any listed one that is wrong (give the correct ET time and source if you are sure; say NOT SURE otherwise, do not guess).
4. COST in stage B: what is a realistic round-trip cost assumption for MGC and MCL for a retail / prop trader (spread in ticks at New York hours vs Asia), and does using full-size GC / CL ticks to study a micro trade mislead anywhere?
5. WINDOWS: discovery 2011-03..2018-12, confirm 2019-01..2025-05-16. Any reason this split is poor for these markets (regime, tick-size or contract changes)? State facts you are sure of only.
6. The ONE thing most likely to waste the trader's time in this plan, and what to do instead.
