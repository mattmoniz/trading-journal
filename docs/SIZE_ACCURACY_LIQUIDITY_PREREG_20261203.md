# Is the 2-hour size forecast tighter when the market is most active? Prereg FROZEN (2026-12-03 14:42 ET)

Family `size_accuracy_liquidity_20261203`, register row 267. The user's idea (2026-12-03, after watching a 100% Brk at ~10:00 ET with a ~340-pt
size forecast come true): "those things tend to come through fruition when the market is most active and liquid"; "I'm not saying pick
direction". The user said "Go" (received before 14:33 ET, per `date`) after the design was laid out. Runner `scripts/edge_plan/size_accuracy_liquidity.py`, selftest 2/2
(`scratch/edge_plan/size_accuracy_liquidity_selftest.log`). Gemini paused: the critique is Claude's own (section 7).

## 1. Question (no direction anywhere)
Does the T5A 2-hour size forecast come closer to the realized 2-hour range when it is made (T1) between 10:00 and 11:59 ET, or (T2) in the
busiest third of RTH volume, than at other RTH times? If yes, the phone can say when the size number deserves more trust.

## 2. Data
- `scratch/stat_model/v3/t5a_preds_<ROOT>.parquet`: every forecast event 2019-12-16 .. 2026-11-30 with the walk-forward OUT-OF-SAMPLE forecast
  (`pred_model`, each yearly fold from a model trained only on windows that ended before the fold) and the realized target `y` (log of the
  next-120-minute high-low range / ADR20, the same units). NQ primary, ES replication.
- Decision time from `events_<ROOT>`; volume = the 30 one-minute bars starting in [decision - 31 min, decision - 1 min] (stitched_1m, Sierra).
- Sealed year 2025-05-17 .. 2026-06-14 dropped first (11,965 NQ rows; asserted). The rest of 2026 (06-15 .. 11-30) is kept.
- Outcome-blind counts (`scratch/edge_plan/size_accuracy_liquidity_counts.json`, forecasts only): NQ 36,331 RTH forecasts on 1,480 days
  (10:00-11:59: 15,448; rest of RTH: 20,883; all 1,480 days have both); ES 35,319 (14,662 / 20,657; 1,476 days). RTH volume terciles
  ~12,100 each (NQ); the busy third sits 64% inside 10:00-11:59 (it also covers the open and early afternoon).
- Change after the counts, before any look: T2 was first written over ALL hours; its busy third was 98-99% RTH, i.e. "RTH vs Globex", not
  liquidity. T2 is now RTH-only with terciles among RTH forecasts of each calendar year.

## 3. Tests (ONE look; Holm m = 2 on NQ; one-sided alpha 0.05)
Error e = y - forecast (log; e = 0.10 = realized ~10.5% above the forecast). Accuracy = mean |e| (lower = tighter).
- T1 clock: per session day with forecasts in both groups, d = mean|e| (rest of RTH) - mean|e| (10:00-11:59); stationary bootstrap
  p(mean d > 0) over days (`validate.stationary_boot_p`). Day pairing removes day-level difficulty (news days, trend days).
- T2 liquidity: per day with both, d = mean|e| (quietest RTH volume third) - mean|e| (busiest third); same bootstrap.
- PASS per test: NQ Holm p <= 0.05 AND the window / busy third at least 5% tighter (relative mean|e|) AND ES the same sign.
- Power (selftest on 600 synthetic days, half the real count): a 10% tightening passes 0.58 (T1) / 0.42 (T2); 6%: 0.28 / 0.15; false pass at
  zero 0.015 / 0.02. With 1,480 real days power is higher; a tightening under ~5% is not practically useful anyway.

## 4. Reported, never gating
Per RTH half-hour and per 2-hour Globex block: n, mean|e|, bias (mean e), and the share of forecasts where the realized range reached the
forecast ("came to fruition"); volume terciles the same; T1's relative tightening by year.

## 5. Next-step tree
- PASS (either test): show it on the phone next to the size forecast, from this result file (hr-019), e.g. "made in peak hours: historically
  N% tighter"; a forward check on live forecasts after 60 sessions. Display only; nothing gates or sizes a trade.
- NOT SHOWN: the size number is about as reliable at any RTH hour; say so in the popup's honest notes. PARKED (co-025).

## 6. What this is not
Not direction, not whether a 100% Brk "runs" (a separate question, not tested here), not a test of the user's 10:00 observation (one day).

## 7. Claude's own critique
1. Big-range windows look accurate in points: avoided, the error is in log units relative to the forecast.
2. The model already knows the time of day (minute-of-day usual move): a pass means it is still tighter there, which is what the user asked.
3. In-sample forecasts would flatter accuracy: only walk-forward out-of-sample forecasts are used.
4. T1 and T2 overlap (64%): Holm over both; reported separately.
5. 15:00-15:59 has almost no forecasts (the 2-hour window would cross the close), so "rest of RTH" is mostly 09:30-09:59 and 12:00-14:59.

## 8. Change log
- 14:42 ET: FROZEN on the user's "Go" after the 2/2 selftest and the outcome-blind counts. No realized range read before the freeze.

## 9. Result (post-freeze; nothing above was changed)
- Look 821 (14:42), `scratch/edge_plan/size_accuracy_liquidity.json`. PASS on both tests.
- T1 clock, NQ: forecasts made 10:00-11:59 mean |log error| 0.270 vs 0.291 for the rest of RTH = 7.1% tighter; day-paired p 0.0006 (Holm
  0.0006) over 1,480 days. ES: 0.274 vs 0.297 = 7.8% tighter, p 0.007.
- T2 liquidity, NQ: busiest RTH volume third 0.271 vs quietest 0.298 = 9.2% tighter; p 0.0002 (Holm 0.0004) over 1,291 days. ES: 9.7%, p 0.0002.
- Shape (NQ): 09:30 0.263, 10:00 0.269, 10:30 0.265, 11:00 0.274, 11:30 0.276, 12:00 0.287, 12:30 0.291, 13:00 0.297, 13:30 0.305, 14:00 0.321,
  14:30 0.318. The best accuracy is the whole morning (the open is in "rest" and is just as tight), and it loosens every half-hour after noon.
  ES is the same shape. Globex blocks 0.27-0.33.
- Not a calibration bias: the realized range reached the forecast 47-50% of the time at every half-hour (14:00: 56%, bias +0.077, the
  windows that run into the close come in bigger than forecast).
- By year (T1, NQ): 2020 +2.1%, 2021 +4.4%, 2022 +5.5%, 2023 +11.6%, 2024 +11.7%, 2025 +8.3%, 2026 +6.6% (2019 = two weeks only).
- Independent recount (plain pandas, separate code): NQ 0.2703 vs 0.2908 (7.08%), ES 0.2740 vs 0.2972; exact match.
- Size of it in plain terms: the typical (median) miss is about x1.25 for a forecast made at 10-12 and x1.30 at 14:00-15:00. Real and
  consistent, but modest: the morning number is more trustworthy, not exact.

