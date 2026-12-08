# J254 (Hydrogen HIGH, design critique, READ-ONLY): what factors is the break-and-run trade-path map missing?

Read `docs/TRADE_PATH_MAP_PREREG_20261208.md` (row 393) and `scripts/hydrogen_queue/job_J253_medium_build_trade_path_map_20261208.md` (the build running now). The user asked: "have hydrogen review it as well in case we missed any other factors that might be important, including where other futures and indices are as well, as well as the 0 DTE volatility".

Rules: read-only. No edits, no git, no database writes, no server restart, no network, no other agents. Never run a repo script with `--help`. Do NOT read any outcome (no trade results, no gross / usd columns, no map output): this is design only. Never touch data after 2025-05-16, the 2010-2016 vault, tick or .depth files.

Answer, at most 700 words, ranked by how likely each factor is to matter for a BREAK trade's path (run vs give back), each with:
- the mechanism in one line (why it would change how far a break runs or how much it gives back);
- whether the data EXISTS in this repo for 2016-10..2025-05-16, with the exact table / file / loader (search: `scripts/quant/panel.py`, `price_bars_es`, `scripts/stat_model/`, `scratch/stat_model/`, `iv_daily_history`, `scripts/edge_plan/`, ARCHITECTURE.md, `docs/CLAUDE_MD_ARCHIVE/where_to_look.md`), and from what date;
- how to compute it causally at the entry bar (minute bars stamped at their start).

Cover at least:
1. Other markets at entry: ES, RTY, YM (and any other index or future the repo holds: bonds, dollar, crude, gold, VX futures): is the move confirmed or diverging (e.g. NQ breaks its range while ES has not broken its own), relative strength over the session so far.
2. 0DTE / short-dated volatility: VIX1D (from 2022-05-13 only), VIX9D/VIX, any SPX / NDX options data, gamma (SqueezeMetrics GEX used in `vix_gamma_sizing.py`): what is available and what it could tell a break.
3. Anything else that plausibly drives run vs give-back: overnight gap, where the break sits vs the prior day's range / value area / VWAP, the break bar's own size, how many earlier attempts at the same edge, the 2-hour move-size forecast (T5A), day of the monthly options expiry, quarter-end, index rebalance / roll weeks.
4. Which of these should be ADDED to J253's tags now (cheap, data exists, causal) and which should wait (thin data, short history: say how many trades they would cover).
5. Any flaw in the plan itself (a tag that is not causal as written, a population problem, a summary that could mislead).
