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
