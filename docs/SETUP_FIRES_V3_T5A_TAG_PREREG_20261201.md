# Watch-only tag: v3 direction + Move-Size Forecast on every live setup fire (register row 240)

Written 2026-12-01 ~19:50 ET, BEFORE any fire is tagged. The user asked for it on 2026-12-01, relaying Hydrogen: "log T5A (and v3) as a
watch-only tag on your live setup fires". The tag NEVER gates, sizes or places an order. It only collects clean forward data. Family
`setup_fire_v3_t5a_tag_20261201`.

## Why
- **Direction filters have already failed once.** v2's direction did not help the user's Globex setups (T4, row 232): 1,194 fires, where
  v2 agreed was −$3.87 per fire vs disagreed, p 0.73.
- **v3 direction on setups is untested.** Mining it on the ~5 months of live-like fires would be mined data, so it is logged forward.
- **Move size is the untested angle.** The size forecast replicated on fresh ES day-session data (look 710; PROVISIONAL, forward pending).
  It says nothing about long vs short. It says whether the next 2 hours are likely to expand or chop.
- **Honest limit.** The raw setup universe loses money (unified_account), so a range filter cannot rescue negative-expectancy setups across
  the board. This is a description, not a promotion path.

## 1. Population and tag (causal)
**Population:**
- Every real setup fire in active_setups from the first session after the build is merged.
- Real means origin_status ACTIVE or SHADOW (hr-006) and is_cluster_primary (hr-007).
- Both RTH and Globex (hr-002).
- The setup's own direction comes from its stored side field, never parsed from the setup_type name (cv-083 / cv-084).

**Tag per fire**, from the NQ v3 event stream:
- The v3 event used is the latest one with decision_ts <= fired_at floored to the minute (cv-010 / cv-118). Its age in minutes is stored
  too.
- v3 fields: s (demeaned), thr, |s| / thr, and v3_agree = sign(s) == the setup's side.
- Size-forecast fields: forecast, and its percentile within the trailing 60 completed sessions' NQ events plus the earlier same-session
  events. This uses the same trailing window as row 239.
- Window ids of both models, and a data-health flag.

Fires whose nearest event is older than 120 min, or which have no forecast, are kept with a reason. They are never silently dropped.

## 2. The one read (fixed now)
**When:** the first nightly on or after 2027-06-01. Before then, the tag file is counts only. Blind SIM_FORWARD_TEST streams stay blind
until their own unblinding (their outcomes are left out of this read, and they are counted only).

**Outcome:** each fire's own realised actual_pnl in $ per 1 MNQ, on non-blind fires, under REAL_TRADE_FILTER semantics.

**PRIMARY:** the mean $ of fires in the top half of the forecast percentile minus the bottom half. Day-block bootstrap; two-sided p < 0.05.
- Reported split by setup family (continuation/breakout vs fade), session (RTH / Globex) and ACTIVE vs SHADOW.
- Mechanism stated in advance: big forecast moves help continuation and breakout setups and hurt fades. The family split is
  REPORTED, not gated.

**SECONDARY (reported):**
- v3 agree minus disagree, overall and by session.
- v3 agree with |s| >= thr (a v3 "fire-strength" agreement) vs the rest.

**Never:** a result chosen per setup type and then promoted. Any filter idea from this read needs its own forward prereg (cv-006).

## 3. Next steps
- **PRIMARY significant:** a forward-only prereg for one size rule on the setup families it fits, through hr-031 and hr-073 (all
  trade-prevention gates are one family), with the user's go.
- **Null:** keep logging (the cost is nil). State the detectable size at the read N.
- **Tagging broken** (coverage < 90 % of fires): fix it first. That is not a finding.

## 4. Amendments (appended 2026-12-01 23:12 EST, before any fire is tagged; Opus xhigh, row-239 critique, section "ROW 240 vs ROW 239"; BINDING)
- R1. The forecast model for a window with no walk-forward rows (2027, 2028) is accepted only if refitting the latest window that has rows
  reproduces them to < 1e-9; otherwise fail closed. Forecasts must not stop at the 2026-12-14 retrain.
- R2. ONE pct60, owned by the shared log `<root>_t5a_forecast.parquet` (row 239 section 9 A): as-of forecasts, each computed once by the
  window model in force that day (history = t5a_preds_<root> pred_model, never re-predicted by a later model). The tagger reads pct60 from
  the log; it never recomputes it.
- R3. Missing tags carry separate reason codes: structural (15:00-16:59 and 18:00-18:29 ET, where the forecast cannot exist) vs data.
  Coverage (the < 90 % "tagging broken" rule) is measured only over minutes where a forecast can exist.
- R4. The PRIMARY (top-half minus bottom-half pct60) is STRATIFIED by session: computed within RTH and within Globex separately and combined
  as the fire-weighted mean of the two within-session differences (same day-block bootstrap). The pooled split is reported only.
- R5. This read never changes rows 237 or 239 (rule, timing, kill, next steps), and no v3 or gate promotion follows from it (cv-006).
- R6 / R7. Reported: the forecast's own forward skill (relative MSE and DM-HAC 20 vs the strong baseline) and results by event age
  (age_min tercile).

## 5. Pre-registered secondary: the CONTINUATION lead from row 241 (appended 2026-12-02 06:46 EST, before any forward fire was read; BINDING)
- Source: row 241's one look (767) found, as ONE reported slice among many (cv-006; not a finding), that CONTINUATION fires taken in BIG
  moments did worse than in QUIET ones: -$31.8 per fire (p 0.020, n 1,094, Jul-Nov 2026), opposite to the stated mechanism.
- Forward test, read ONCE on 2027-06-01 together with this row's primary:
  - fires: this row's population restricted to strategy_family == CONTINUATION (family as stored at fire time);
  - label: row 241's definition exactly (section 7 C there): pct_hour of the as-of forecast within the matched event's ET hour over the 60
    prior trade dates, from the shared forecast log; BIG iff pct_hour >= 0.5;
  - statistic: row 241's stratified BIG minus QUIET $/fire (setup_type x direction x session x month strata), delete-a-block jackknife
    (G = min(20, floor(sessions / 5)); fewer than 8 blocks -> report only, no p);
  - ONE-sided, H1: BIG < QUIET; p < 0.05; Holm (m = 2) with this row's primary.
- If it holds: a forward-only prereg of ONE stand-down rule (skip CONTINUATION fires in BIG moments), judged on the combined B0 replay with
  every live gate (hr-073), then hr-031 and the user's go. If not: the lead is closed.

## 6. Section 5 data mapping and power (appended 2026-12-02 07:08 EST, before any forward read; Hydrogen High J173; BINDING)
- Population mapping: setup_fire_tags.parquet stores bet_class, not strategy_family. The section-5 read rebuilds strategy_family with the SAME
  mapping unified_account.build uses (setupTypes.js via the fire_sim universe; tags' bet_class 'CONTINUATION_LEGACY' is not the family
  name). It joins tags to that universe by active_setups.id and applies row 241's drops: DEMOTED, 16:00-17:59 ET, 09:30:00-09:34:59 ET,
  blind streams.
- Label: pct_hour is NOT stored in the tags. At the read it is recomputed from the as-of forecasts (t5a_preds_NQ for the pre-forward
  reference + <root>_t5a_forecast.parquet forward), exactly as row 241 section 7 C. The tags' pooled pct60 is not used for section 5.
- Power, stated now: on 101 historical sessions the CONTINUATION slice had SE $12.41 and MDE $36.90 per fire. With about 125 forward
  sessions by 2027-06-01 the MDE stays about $34-38, larger than the historical -$31.8. A non-rejection is NOT a powered null (co-025).
