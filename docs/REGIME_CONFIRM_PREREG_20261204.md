# Confirm the REVERSED regime switch on never-read data: fade busy + persistent CUSUM moves, follow quiet + choppy ones (RTH, MNQ, PROP). Prereg FROZEN (2026-12-04 08:40 ET)

Family `regime_confirm_20261204`, register row 277. The user (12-04): "I just want to find some tradeable edge. If i can make a $100 a day thats
fine", then "Test it" (after Claude proposed confirming row 276's backwards result on the six unread months, no sealed spend). Bucket **PROP**
(Lucid; MNQ traded, flat by the close; ES / MES replication). Runner `scripts/quant/regime_confirm.py` (everything else is row 276's
`regime_switch.py`: load_events, vr_prices, finish, add_outcomes, placebo, prop_form, cells; hr-022; the 12-04 refactor reproduced row 276's
counts byte-identically). Selftest 8/8 (`scratch/quant/regconfirm/selftest.log`). Gemini paused: the critique is Claude's own (section 7).

## 1. Why
Row 276 (look 834) tested "follow the move when busy AND persistent, fade it when quiet AND choppy" and came out significantly BACKWARDS
(NQ -0.0105 ADR20 per day, t -2.8; ES -0.0206): busy + persistent moves gave ground over 2 hours, quiet + choppy moves kept going, and the
two markets agreed on those two cells. Reversed, it earned about +0.008 ADR20 gross per NQ event, post hoc. A post-hoc reversal is not a
finding; this is its one clean test.

## 2. The rule (row 276's readings and references exactly; only the sign is flipped; nothing tuned)
- Decision points: the stat model's RTH CUSUM events (`events_<ROOT>`, d = `cusum_side`), 09:35-13:59 ET.
- E = T5A walk-forward 2-hour size forecast vs the median of the previous 250 in its 30-minute clock bucket (>= 100); P = VR(6) of 5-minute
  RTH returns over the last 5 completed sessions + today up to the bar before, vs the median of its previous 250 in the bucket (>= 100).
- **FADE the move (against d) when E high AND P high; FOLLOW it (with d) when E low AND P low; otherwise no trade.**
- Entry = close of the bar before the decision; exit = close 120 minutes later, same contract. x = (s d (exit - entry) - 1.0 pt) / ADR20
  (Lucid MNQ: $0.50 x 2 fee + 1 tick per side = $2.00 per round trip).

## 3. Data and counts (outcome-blind; `scratch/quant/regconfirm/counts.json`)
Window **2026-06-15..2026-11-30** (after the sealed year; never read for this question; T5A forecasts there are fold 2026, trained on data
before 2025-12-15, so out of sample). The sealed year 2025-05-17..2026-06-14 never loads (asserted): the rolling references skip it (the
previous 250 readings per bucket are the stage's last ones, 2024-25, until the window's own readings replace them), and the VR lookback
restarts at 06-15 (first reading 06-22; 06-19's short CME session counts as a session, as everywhere in row 276).
NQ: 2,126 window events on 116 days; **1,071 traded (546 fade, 525 follow) on 91 days**, median 10 per traded day; E / P correlation 0.04;
ADR20 median 631 points, so the Lucid cost is ~0.0016 ADR20 (net ~= gross here). ES: 2,318 events, 1,249 traded (657 / 592) on 94 days.
Disclosed: in the first ~20 window days E is mostly LOW (NQ 18% high, ES 5%): the carried-over reference is from the volatile spring of
2025; the window's own readings take over after ~2 months. This is the rule as written (no re-reference was tuned or chosen after counts).

## 4. PASS rule (ONE stage, opened once, look logged before any outcome is read)
1. NQ day-mean x (net) > 0 with stationary bootstrap one-sided p <= 0.05 (mean block 5 days);
2. NQ rotation placebo p <= 0.05 (s rotated in time over the window's events, all offsets, 10,000 draws; keeps the fade / follow mix);
3. ES replication: the day-mean GROSS reversed result > 0 (direction; MES costs are ~7x larger in ES ADR units, and in row 276 they ate
   ES's net, so the replication is on the pattern, not the MES $).
**Power (selftest: the window's real event structure and switch, null random-walk minute paths shared within a day, 2-hour sd 0.20 ADR20,
fat tails, the real cost): 0.09 at +0.006, 0.20 at +0.008 (the row 276 hint), 0.23 at 0.010, 0.31 at 0.012, 0.52 at 0.015, 0.68 at 0.020
ADR20 per traded event. Calibration on the null (300 runs): placebo 0.04, bootstrap 0.05.** So a pass at the hinted size is ~1 in 5 even if
it is real: a NOT SHOWN here is a weak null (MDE ~0.02 ADR20, above co-025's 0.015), stated as such.
0.008 ADR20 at a 631-point ADR is ~5 NQ points = ~$10 gross per MNQ trade.

## 5. Reported, never gating
Fade side and follow side separately; the four E x P cells (with-the-move, gross); gross per event and the mean cost; $ per traded event;
by month; the PROP form (one MNQ position at a time: trades, $ per trade, total, win share); ES the same; deflated Sharpe (n 1 and the
domain look count).

## 6. Next-step tree
- PASS: the first confirmed direction rule of this program. Then (a) the sealed year (2025-05-17..2026-06-14) as a second confirmation, only
  on the user's explicit go (spendSealedLook); (b) a forward SHADOW log of the rule's would-be trades (counts on the phone); (c) the PROP
  sizing question. No Sim1 change without the user's go.
- NOT SHOWN: the reversed switch is parked as a weak null (underpowered); with row 276's backwards result already counted, "regime-routed
  trend / fade" in either direction is closed unless the user revives it. Nothing is re-run on this window.

## 7. Claude's own critique (Gemini paused)
1. Post-hoc origin: the reversal was seen in the data. This window is the honest test; the sealed year stays unspent.
2. Underpowered (0.20 at the hinted size): disclosed before the look; the user chose to run it knowing ~1 in 4 (now ~1 in 5).
3. The window was read by OTHER tests (breadth looks 792 / 793, live trading, the T5A live scorer), never for this rule: its prices are not
   new to the project, only to this question.
4. The carried-over reference (section 3) makes early-window E mostly low: fewer fades early; disclosed, not corrected.
5. 2026 NQ is unusually wide (ADR ~631): the cost is tiny in ADR units; the $ per trade is reported so the size is visible in money.
6. Many overlapping events per day (2-hour windows): the unit is the day, block-bootstrapped; the placebo keeps the within-day clustering.

## 8. Change log
- 08:40 ET: FROZEN on the user's "Test it" after the 8/8 selftest (one fix: the selftest's own VR-lookback check counted sessions by
  event dates; it now counts RTH sessions as vr_prices does) and the outcome-blind counts. No outcome of the window read before the freeze.
