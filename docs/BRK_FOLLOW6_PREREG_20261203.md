# Final batch: does anything pick the high-Brk breaks that carry on? Prereg FROZEN (2026-12-03 17:31 ET)

Family `brk_follow6_20261203`, register row 271. Rows 269 (look 823) and 270 (look 824): after a Brk >= 95% reading a stop entry at the broken
edge is a coin flip on follow-through, and pre-reading order flow / first-passage drift do not sort it. The user then relayed three more rounds of
Gemini ideas; Claude audited them against the record and proposed ONE final batch of six with a hard stop; the user: "Go and then have deep seek
check how you ran it". Runner `scripts/edge_plan/brk_follow6.py`, selftest 9/9 (`scratch/edge_plan/brk_follow6_selftest.log`). Gemini paused:
the critique is Claude's own (section 7); DeepSeek reviews the run afterwards (user request).

**Decision rule agreed before the run: if all six are null, "high-Brk follow-through" is RETIRED (third null after rows 269 and 270); only the
user revives it, and an idea that only changes the angle on the same question is a reason to reopen, not a fresh test.**

## 1. Bench (fixed)
Row 269's frozen trade list `scratch/edge_plan/brk_run_trades_{NQ,ES}.parquet` (sha256/16 NQ da3b8b1aa0dac6db, ES dad09c4d5a88584a): 5,777 NQ /
5,508 ES trades 2021-2026 without the sealed year 2025-05-17 .. 2026-06-14. c = net points in the break direction / ADR20 after a stop fill at
the broken edge, ~60-min hold, 1 tick slip per side + commission (NQ 1.0 pt, ES 0.4 pt). H / L / ADR20 per trade from `brk_swing.points`
(asserted equal to the trade list). Bars: `stitched_1m_{ROOT}` (raw contract prices; checked equal to the tick store on 3 dates per root).
Ticks: `scratch/stat_model/ticks/{ROOT}/<ET date>.parquet` (price, size, aggressor side), 2016-2026.

## 2. Six tests
| | Idea (source) | Reading or trade | Outcome |
|---|---|---|---|
| T1 | POC skew (Gemini, AMT) | x1 = s x ((POC - L) / (H - L) - 0.5); POC of the part so far, house `compute_profile` (hr-021 / hr-022), bars closed by the reading | c |
| T2 | Failed-break fade (Gemini's trap, made clean) | if a 1-min bar CLOSES back inside the old range within 15 min of the fill, enter the OTHER way at the next bar's open, ~60 min, same costs | f = net pts / ADR20 |
| T3 | Trade-size entropy drop (Gemini) | x3 = -(entropy of log2 trade-size bins over the 30 min before the reading - the same over the 120 min before that); bigger = more structured flow now | c |
| T4 | Same-side trade runs (Gemini's Markov chain) | x4 = P(break-side trade after a break-side trade) - P(break-side trade), 30 min of ticks before the reading | c |
| T5 | Persistence (Gemini's Hurst) | x5 = DFA exponent of 1-min log returns over the 120 bars before the reading (1-min, not 500V: 100 NQ 500V bars reach back 10-25 h overnight) | c |
| T6 | Post-break hold (user: refill / pull-stack) | x6 = share of the volume traded in [first tick past the edge, fill bar start + 5 min) that traded PAST the edge (bids / offers holding the new tier) | c6 = NEW entry with the break at the open of the bar starting fill + 5 min, ~60 min, same costs |

s = +1 for a break of the high, -1 for the low. Every reading uses only data that existed before its outcome starts (selftest: x1, x3, x4, x5
unchanged when every bar / tick at or after the reading is altered; x6 unchanged when data from fill + 5 min is altered; c6 unchanged by bars
between the fill and fill + 5 min).

## 3. Statistics (ONE look; Holm m = 6 on NQ; one-sided)
- Filter tests (T1, T3-T6): each trade goes in the bottom / middle / top third of its reading by cutoffs from the last 500 EARLIER trades of the
  SAME part (RTH or Globex, >= 300 earlier; row 270 lesson: pooled cutoffs turned a Globex / RTH mix into a fake effect). diff = mean outcome of the top
  third - the bottom third, pooled over parts; stationary bootstrap over the scored trades in time order (`validate.stationary_boot_p`).
- T2: mean f > 0 over trades that failed; same bootstrap.
- PASS per test: Holm p <= 0.05 AND NQ top-third mean (T2: mean f) >= 0.010 ADR20 (~3-4 NQ pts net per trade, tradable on its own) AND ES diff
  (T2: ES mean f) > 0.
- Power (selftest, 5,500 synthetic trades, thirds within two parts): a planted top third at ~+0.013 ADR20 passes 0.76 at alpha 0.05 / 6 with the
  floor; false pass at zero 0.00 / 100.
- Reported, never gating: RTH / Globex / 10:00-11:59 splits, middle third, T2 failed share and points; absorption (opposite-side aggressor volume
  traded past the edge / all volume in the T6 window) vs c6; NQ depth-era side check: support-side stack (+) / pull (-) inside 5 levels in the fill
  minute and the next (`scratch/pull_stack`, row 255's rebuild of Sierra's definition) vs c6, ~590 trades, so only a big effect could show.

## 4. Counts (outcome-blind: readings only, no fade / c6 / c computed or read; `scratch/edge_plan/brk_follow6_counts.json`)
NQ 5,777 trades (scored = has a reading and >= 300 earlier readings in its part; top / bottom third):
x1 POC skew 4,558 scored (1,525 / 1,513; 619 missing: too few bars early in a part); x3 entropy drop 5,176 (1,748 / 1,714); x4 same-side runs
5,177 (1,860 / 1,653); x5 DFA 4,715 (1,606 / 1,575; 462 missing: the 120 bars cross the 17:00 break or a roll); x6 post-break hold 5,167
(1,700 / 1,761); depth side check available on 501 trades. Readings are nearly unrelated (|Spearman| <= 0.09). ES 5,508 trades, similar
(x1 4,403, x3 4,906, x4 4,908, x5 4,430, x6 4,906 scored).
Two changes after the first counts run, before any outcome: (a) x6 was first "the share of the window before the first trade back inside";
its median was 0.0006 (the first trade back AT the old high comes within milliseconds: bid / ask bounce at the edge), so it measured the bounce,
not holding; now the share of volume traded past the edge (median 0.57). (b) Cutoffs were first from ALL earlier trades of the part; readings
drift over the years and the thirds came out lopsided (x4 top 2,164 vs bottom 1,263), mixing time into the comparison; now the last 500.

## 5. Next-step tree
- Any PASS: a display line beside Brk on the phone, from the result file (hr-019), plus a forward SHADOW count; no Sim1 orders without the user's
  go and the trade-prevention review (hr-073).
- All six NOT SHOWN: "high-Brk follow-through" RETIRED (decision rule above). Brk stays what it is: a chance that an edge is touched.

## 6. What this is not
Not a test of the Brk model itself (row 249) nor of which side breaks (the nearer edge, 86-91%). Not order-book OFI / micro-price / bid-refill in
milliseconds (only ~104 depth days; rows 92, 130, 255); T6 is the 10-year trade-based stand-in and the depth side check is reported only.

## 7. Claude's own critique
1. Six readings on one bench is a garden of forking paths; Holm m = 6 plus the 0.010 floor plus ES agreement is the guard, and this is the last
   batch on the question by rule.
2. x1 (POC skew) and x5 (DFA) are noisy on short sessions (Globex at 18:xx has few bars; DFA on 119 returns has SE ~0.1); thirds blunt that.
3. Entropy and same-side runs depend on Sierra's record bundling (one aggressive order sweeping several prices can be one record); that is the
   same in every year of the store, so it biases levels, not the comparison.
4. T6's outcome starts 5 minutes after the fill, so it is a different trade from c; a pass would be "wait 5 minutes, then join if it held".
5. T2 and T6 are mirror ideas (fade a failure / join a hold) on overlapping trades: Holm treats them as separate tests, which is conservative.

## 8. Change log
- 17:31 ET: FROZEN after the 9/9 selftest (rerun after the two count-driven changes in section 4 and after moving the ledger look ahead of every
  outcome computation in run()) (one toy check was itself wrong: it shifted entry and exit bars together, so c6 could not move;
  fixed to shift only later closes; the runner did not change) and the outcome-blind counts. No outcome read before the freeze.

## 9. Result (post-freeze; nothing above was changed)
- Look 827 (17:31), `scratch/edge_plan/brk_follow6.json`, per-trade readings / outcomes `scratch/edge_plan/brk_follow6_outcomes_{NQ,ES}.parquet`.
  ALL SIX NOT SHOWN -> "high-Brk follow-through" RETIRED (decision rule). Looks 825 / 826 between are the nightly HTF forward scorer, not this work.
- Mean follow-through per trade, ADR20 units (1 unit ~ 260-400 NQ pts), top third / middle / bottom, NQ (ES diff):
  T1 POC skew: -0.0050 / +0.0063 / +0.0017, diff -0.0067, p 0.87 (ES -0.0104).
  T3 entropy drop: +0.0004 / +0.0018 / +0.0001, diff +0.0004, p 0.48 (ES +0.0002).
  T4 same-side runs: -0.0028 / -0.0018 / +0.0073, diff -0.0101, p 0.94 (wrong way; ES -0.0030).
  T5 DFA persistence: -0.0005 / -0.0018 / +0.0073, diff -0.0078, p 0.88 (wrong way; ES +0.0014).
  T6 post-break hold (join 5 min after the fill): +0.0070 / +0.0000 / -0.0027, diff +0.0097, raw p 0.061, Holm 0.36; top third under the 0.010
  floor; ES -0.0012.
- T2 failed-break fade: 83% of trades close back inside within 15 min (the break is usually by a tick or two); fading them loses -0.0098 ADR20
  = -2.6 NQ pts net per trade (90% CI -0.014..-0.006, i.e. about the cost of the trade); ES -0.0145. Failed breaks do not reverse either.
- Leads (reported, not findings, the question is retired): T6 inside NQ RTH top +0.0160 vs bottom +0.0024 (Globex -0.0012 vs -0.0074), and the
  NQ depth-era side check on 501 trades: support-side stacked third +0.0065 vs pulled third -0.0201 on the same 5-min-late entry (Spearman
  +0.07). Both say "after a break, if the new level is being held / stacked, joining late is a little better"; ES does not agree.
- Plain terms: after a high Brk, none of POC location, trade-size structure, same-side runs, persistence or fading a failure tells you whether
  the break carries on. Brk stays a chance that an edge is touched, not a direction or follow-through signal.

## 10. DeepSeek review of the run (user request; 17:39, `scratch/deepseek_response_20261203_173923.md`; read-only, ledger max look and git
status checked unchanged after) and Claude's audit of it
- Verdict: SOUND WITH MINOR ISSUES; nothing that can move a result. Lookahead, trade math, causal thirds, the pooled statistic, POC sign, Holm /
  floor / ES rule, look-before-outcomes order and every number in section 9: SOUND.
- Confirmed (errata, wording only; the tests are unchanged): (a) x5 uses the 121 bars starting in [dec - 121 min, dec - 1 min] = 120 returns;
  section 2's "120 bars" means 120 returns, and section 7's "DFA on 119 returns" is wrong (the selftest's toy uses 119). (b) Section 3's planted
  power is 0.79 in the final selftest log (0.76 was the run before the rolling-cutoff change). (c) The selftest does not unit-test hold_trade()
  or the T2 fade; DeepSeek checked both by hand and found them right. (d) The depth side check uses the fill bar's whole minute, so part of it
  can precede the break (reported only, disclosed).
- Not accepted: "x5 missing ... cross the 17:00 break should say 16:00-18:00": x5 uses ALL 1-minute bars, not the part's; bars exist 16:00-16:59
  and none 17:00-17:59 (checked on 2026-11-18), so the gap is the 17:00 halt as written.
- Resolved GUESS: the tick files are keyed by ET calendar date (2026-11-18 spans 00:00:00.7 .. 23:59:57.8 ET), so Ticks.window's date spanning
  is right.
