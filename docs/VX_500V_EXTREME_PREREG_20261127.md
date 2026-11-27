# VX 500V extreme (ROC band break + bar-duration extreme, + book Ratio forward) as an NQ exit / trigger: prereg DRAFT (2026-11-27)

Family: `vx_500v_extreme_20261127`. Status: **DRAFT, awaiting Hydrogen High design critique (J135); no outcome read yet.** Register row 205.

## The user's idea (verbatim intent)
User, 2026-11-27, with a screenshot of the VX (VIX futures) 500-volume chart at about 03:50 ET that morning: "can we look for extremes like this in vix to help trigger trades or exits in nq?" In the box: VX fell from about 24.4 through VAL / IB Low to Ext1 Down (about 22.9), then snapped back up toward POC. At the same time three of the user's indicators sat at extremes: **Ratio** above its top band (Bollinger 50, 1.5, simple), **Bar Time Duration** spiking, **ROC10** below its bottom band (Bollinger 50, 1.5, exponential). Chart = **500-volume bars**; the Ratio is the **same study as the NQ one** (user confirmed: EMA10 true range / EMA10 bid+ask depth, `docs/USER_SIERRA_INDICATOR_SETTINGS_20261108.md`). NQ at that moment: rallied about 90 pts 03:35 to 03:50, topped near 26,855, fell about 135 pts by 04:55 (one example, not evidence).

## What is already known (do not re-test, cite)
- VX price-only spike fade into NQ (30-min change beyond trailing P5/P95), lag 0 and lag 15: NOT SHOWN (claim `vx_triggers_nq_20261124`, look 515).
- VIX spike onset before / at the end of NQ moves: NOT SHOWN, CLOSED (claim `vx_spike_onset_20261125`). VX does not lead NQ minute to minute (claim `vx_nq_leadlag_descriptive_20261124`).
- The user's Ratio on the **NQ** book as an absorption wall for fades: NOT SHOWN, PARKED (claim `r1_ratio_roc_gate_20261125`; Ratio z 91% correlated with plain volatility on 500V bars).
- The **VX book** (door 5B, `docs/VX_THIN_SIDE_NQ_PREREG_20261124.md` Part B, features incl. the user's Ratio from `scripts/vx_flow/vx_book_features.py`, nightly): registered, verdict at >= 60 forward depth sessions (VX depth recorded since 2026-11-20 only).
- **Feed:** the live VX feed in Sierra is **15 minutes delayed** (verified 2026-11-27: newest VXF27 record 15:35:37 UTC at 15:50:56 UTC). Real-time CFE data would be a paid change (user to decide; fees quoted from Sierra/CFE, never guessed).

## The user's reasoning (2026-11-27)
"I just think VIX tends to move more directly than NQ." Clarified by the user the same day: **per 500-volume bar, not over 30 minutes.** Descriptive check before any outcome: within each 500V bar, how directly price travels (bar efficiency = |close - open| / (high - low), and the share of bars that close near their high or low), VX 500V bars vs NQ 500V bars, RTH and Globex separately, overall and on the event bars. A clock-time window (30 / 60 min) is NOT the user's framing and is not used for this check. If VX is cleaner, its band breaks are less noise-driven than NQ's, which is the reason the extreme might mark NQ's exhaustion better than NQ's own indicators do. Report it whatever it shows.

## What is new here
The **conjunction** on VX 500-volume bars: ROC10 beyond its band AND a bar-duration extreme (AND, forward only, the Ratio beyond its top band). Price-change-only versions were null; whether the duration term (the user's "institutional involvement" signal) adds anything is untested.

## Definitions (reuse code, hr-022)
- VX 500-volume bars from the VX `.scid` tick files of the front contract (forward-only roll schedule as `server/services/vxTermStructure.js` / `scratch/build_vx_1m_cache_20261119.py`), bar construction exactly as the NQ 500V builder in `scripts/vacuum_sim/depth_sessions.py` (split vs whole overflow: report both, primary = the one that matches the user's chart; ask if unknown).
- ROC10 = Last_t - Last_{t-10} bars; band = 50-bar mean +- 1.5 sd, **exponential** MA as on the user's VX chart (the NQ chart uses simple, 2 sd; record the difference).
- Duration = bar end - bar start (seconds). Extreme = beyond the trailing 50-bar band (+-1.5 sd of log duration), **two-sided, direction reported** (the screenshot does not settle whether the spike is slow or fast bars; data-derived, hr-003). Question for the critique: is a one-sided definition justified?
- EVENT_DOWN = ROC10 below its lower band AND duration extreme (VIX dumping: NQ expected to have rallied). EVENT_UP = the mirror. Onset only (first bar of a run), cooldown 30 min.
- Ratio (forward only): user Ratio on VX depth > top band; descriptive until door 5B's 60 sessions.

## Window and data
Explore: VX ticks 2026-06-15 .. 2026-11-26 (the sealed window 2025-05-17..2026-06-14 is never read). RTH and Globex separately (hr-002, hr-039). NQ outcome from `price_bars_primary` minute bars (cv-118: only bars completed before the signal time at each lag).

## Tests (lags 0 and 15 min for every test; lag 15 is what the live feed can do today, lag 0 says whether real-time data is worth buying)
- **T1 EXIT (primary):** real fire_sim B0 trades open at an event and aligned with it (NQ long open at EVENT_DOWN, NQ short open at EVENT_UP): exit at the next NQ bar open after the signal (+ lag) vs the trade's actual exit. Metric: $ per affected trade, day-block bootstrap CI (cv-025 cluster collapse), on the combined B0 book (hr-073: exits change what other gates see; report the overlap).
- **T2 TRIGGER (secondary):** NQ forward return over 30 / 60 min after the event, in the reversal direction (EVENT_DOWN -> NQ short), vs a matched placebo (same session, same hour, NQ already moved the same amount over the prior 30 min, no event). Net of $4 MNQ friction per round trip at 1 MNQ ($2/pt, $2 RT, slippage).
- **T3 CONTROL:** the ROC-only event (no duration term) on the same bars: the duration term counts only if T1/T2 beat ROC-only (the prior null).
- Primaries: T1 at lag 15 and lag 0, RTH and Globex = 4 tests; Holm 0.10. Ledger tests = all cells.

## Next-step tree (co-022)
- T1 passes at lag 15 -> SHADOW exit tag on live B0 trades from the delayed feed, forward read at 40 tagged trades; no live exit without the combined replay + the user's go.
- Passes at lag 0 only -> quote real-time CFE data cost to the user (fees from Sierra/CFE docs, hr-027); forward test only after a purchase decision.
- Duration adds nothing over ROC-only -> the conjunction collapses to the prior null; park (co-025), Ratio still read at door 5B's 60 sessions.
- Nothing -> state exactly what could not be shown (power / MDE per cell); VIX stays day-level (row 163); park, not retire.

## Amendment 1 (2026-11-27 ~11:50 ET, after Hydrogen High J135 design critique, FREEZE WITH AMENDMENTS; audited by Claude; no outcome read)
Report: `scratch/hydrogen_queue_reports/J135.md` (descriptive VX counts only, zero NQ outcome reads, zero sealed reads). Accepted:
1. **Bands per session track.** ROC10 and log(duration) 50-bar bands are computed separately for RTH (09:30-16:00) and Globex (18:00-09:30) bars (carry within a track only). VX Globex 500V bars are ~13x slower than RTH (median 1,233 s vs 91 s), so one continuous band makes most Globex duration extremes SLOW by construction. Continuous bands = chart-parity sensitivity only. Duration stays two-sided; FAST and SLOW are always reported separately (cv-033). The 11-27 03:50 example bars were SLOW (post-Thanksgiving thin overnight), not fast sweeps.
2. **Primaries re-balanced (hr-057, power):** PRIMARY = T2 (NQ reversal after the event, 30-min forward, 60-min reported descriptively) at **lag 15**, RTH and Globex = 2 tests, Holm 0.10. SECONDARY = lag 0 everywhere (prices a real-time CFE purchase, +15 s processing buffer) and T1 (exit). Reason: aligned open B0 trades at an event are only ~15-35 RTH / ~4-14 Globex (MDE ~$90-135 / $310+ per trade); T2 has N ~125-130 RTH / ~36 Globex (MDE ~$38 / ~$48 per trade). Any null is underpowered vs co-025's ~$14 bar: PARK, never retire.
3. **T1 mechanics:** full combined B0 replay via the audited `scripts/fire_sim/flip_stale_engine.py` / `tournament.simulate_book` (0 baseline mismatches), next-NQ-bar-open exits (cv-030, cv-118), AMT_TELL exempt (J110/J113); report per-exited-trade delta AND net book delta with OFF_FOR_DAY / DLL cascade overlap (hr-073); placebos: random-time exits (200 seeds) and a profit-state-matched control (same open R and prior-30-min NQ move), since exiting a trade already in profit can win without VX (J113).
4. **T2 controls:** matched on session, hour, prior-30-min NQ move, prior VIX tercile and trailing NQ volatility; controls excluded only AFTER an event (causal); pass needs event net > 0 AND event - control > 0 with a day-block bootstrap resampling both sides; plus a same-day residual check (the trap that killed vx_boogie).
5. **T3 = disjoint ablation:** CONJ (ROC beyond band AND duration extreme) vs ROC_ONLY_NO_DUR (ROC beyond band, duration NOT extreme); DUR_ONLY descriptive.
6. **Bars:** builder = `scripts/amt_tell_live/barbuilder.py` SessionBars(vb=500) (not depth_sessions.py, a loader); VX .scid prices unscaled; keep 0.01-increment prints (26-46% of records, spreads / TAS) as Sierra's chart does; causal duration floor (trailing P01 per track, sensitivity at 1 s) instead of 1e-3 (2.9% of split bars are ~0 s and create -16 SD outliers); reset bars per CME session; front contract by `vx_front(confirm_days=2)` (confirm_days=1 rolled a month early on Juneteenth); clamp the 2 non-monotonic VXZ26 timestamps. Sierra docs (fetched 2026-11-27): Bollinger with Exponential MA = EMA50 +- 1.5 x population SD over 50 bars (as tested); volume-bar overflow is the chart setting "Split Data Records" (Chart Settings >> Chart Data; Sierra recommends ON for volume bars). **Primary = split (Split Data Records ON, Sierra's recommendation for volume bars; decided by Claude 2026-11-27 before any outcome read, the user had no preference); whole = sensitivity, reported side by side** (counts are near-identical: RTH CONJ 150 split vs 137 whole).
7. **Ratio** stays out of any verdict until door 5B's 60 sessions; an outcome-blind plumbing check now (5 VX depth sessions: bar-end alignment, top-10 vs 2-pt depth, how many CONJ events sit above the Ratio band).
8. **Directness check (user):** per 500V bar efficiency |close - open| / (high - low) and close location, VX vs NQ, RTH and Globex, all bars and event bars (descriptive, no outcome).
Ledger: explore tests = 2 primaries + secondaries listed at run time; look 586 covers registration, the run logs its own EXPLORE look.
