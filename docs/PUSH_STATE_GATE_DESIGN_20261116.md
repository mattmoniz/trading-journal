# Push-state recognition and trade gating: DESIGN (phase 1 of 3 per hr-031; written 2026-11-16 BEFORE any push label is joined to any outcome)

User directive 2026-11-16: "You need to start recognizing when market is pushing in certain directions and gating trades", and earlier "have Hydrogen High replay the past 6 months at 500v, note all the attributes of the market, where price is and how it moves, and spit out patterns and stats". Then "Yes start design". Nothing here changes live behaviour; there is no restart, no order change, no gate.

## 0. What already exists (reuse, and the new thing must add value beyond it, hr-022 / hr-052)
- `rotation_65pt_gate` (`isRotationDirectionConflict()`, `server/services/acdRiskGates.js`): LIVE force-SHADOW gate since 2026-10-11 (a 65-point rotation against the fade direction).
- Day state (`dayState.js`, `dayStateService.js`, table `day_state_log`): symmetric liquidation / melt-up machine, LIVE as the AMT tell LONG gate since 2026-11-09 (forward judgement per docs/DAY_STATE_TELL_GATE_FORWARD_PREREG_20261109.md).
- Observation-only tags on `active_setups`: `direction_gate_shadow`, `momentum_against_fade_shadow`, `rotation_65pt_gate_shadow`, `entry_orderflow_shadow`, `touch_orderflow_pressure_shadow`, `step_trail_shadow` and others.
- Drift guard (execution drift, LOG_ONLY, read 1 FAILED 11-15) and the Globex gap gate / open-level gate in `vacuumLiveOrders.js`.
- Finding to respect (hr-039): RTH-validated "momentum or flow against the fade" signals REVERSE in Globex. RTH and Globex are separate tests from the start (hr-002).
- Data on disk (verified 2026-11-16): 500-contract volume bars with volume-at-price for the FULL day (Globex 18:00 ET through 17:00 ET) for 564 explore dates 2023-03-07..2025-05-16 in `scratch/volbars500_full_20261028/` (`*.bars.tsv`, `*.vap.tsv`; builder `scripts/amt_tell_live/barbuilder.py` is the single bar rule; extractor `scripts/tick_microstructure/extract_volbars_20261028.py`, which validates a date against `price_bars_primary` volume within 3 percent). NQ tick files for the 2026 contracts exist in `/mnt/c/SierraChart/Data/` (NQM6, NQU6, NQZ26): forward-era dates (2026-06-15+) need extracting with the same script (not yet done).
- Sealed window 2025-05-17..2026-06-14 stays sealed (hr-023); it can be spent once via `spendSealedLook()` with the user's explicit go.

## 1. Purpose and the one question
Can a CAUSAL, known-at-that-moment description of "the market is pushing UP / DOWN / not pushing" (a) predict the next move at 500-volume-bar resolution, and (b) when it is AGAINST a setup's direction, identify entries whose outcome is worse by enough dollars, with the big winners kept in every number, that skipping or down-sizing them improves EV and the payoff shape?
Two layers, never mixed (hr-057): **Layer A** tests market behaviour on raw bars (no setups). **Layer B** tests the gate on the system's own setups (`active_setups`).

## 2. The push state (every definition causal; each cutoff a rolling past distribution, never a literal: hr-003, cv-028)
Computed at each 500V bar CLOSE using only bars up to and including it (live: the live bar builder is the same code). Candidate measures, in volume-bar units so pace is built in:
- **P1 displacement**: signed close-to-close move over the last k bars (k in {6, 12, 24, 48} bars) divided by the rolling std of the same-k move, sampled at the SAME frequency (cv-028), over the previous 60 sessions of the same session kind.
- **P2 persistence**: share of the last k bars closing in the move direction, and delta (ask minus bid) efficiency over the same window.
- **P3 structure**: breaks of unbroken swing10 walls, the prior-day high / low, the opening range, the developing value area (price accepted outside VAH / VAL), and the count of levels cleared in the push (use the existing level machinery, do not re-implement).
- **P4 pace**: seconds per 500V bar against the same clock-time past distribution (a push at fast pace differs from a drift).
- **P5 value migration**: developing POC migration over the session (volume-at-price in the `.vap` files; `computeProfile()` spreads volume across the bar's range, hr-021).
- Output per bar: direction (UP / DOWN / NONE) and strength tercile, each against its own rolling past. The existing day state and the 65-pt rotation are carried as separate columns so the new state is judged against them.

## 3. The state table (the 'memory'; outcome-blind)
`market_state_500v` (to be created with the DB migration protocol, docs/DB_MIGRATION_PROTOCOL.md): one row per session per 500V bar close with the measures above, level distances (in rolling-ATR units), time since the open, session kind (RTH / Globex), gap state, volatility scale (GARCH), release windows (`event_calendar`), and the existing gate flags. Forward rows are appended nightly and are never revised (like `swing10_fade_tags`, which is the model: append-only, `ON CONFLICT DO NOTHING`, code version string). Outcome labels live in a SEPARATE join (forward move at 6 / 12 / 24 / 48 bars, MFE and MAE), so a feature can never see its own label. The wide 'million factor' idea is handled as a width limit, not a promise: a fixed list of at most about 40 features in the families above, written down BEFORE the first outcome join (Section 7).

## 4. Data split (frozen now)
- **Discovery**: explore 2023-03-07..2025-05-16 (500V bars exist). Layer B on this window uses the synthetic BACKFILL replay of the system's own setups (hr-006): it says how a gate would have treated the system's own setups, never a realised result.
- **Confirmation**: forward era 2026-06-15 onward (ACTIVE + SHADOW real rows; needs the 500V extraction of those dates). Everything that is not confirmed here stays a lead.
- **Sealed**: not read. One `spendSealedLook()` is possible later, with the user's explicit go.
- Overlapping bars are highly dependent: the unit of resampling is the trading DATE (day-blocked bootstrap), and event studies thin to non-overlapping events.

## 5. Tests (pre-registered shape; exact cutoffs are rolling terciles, not numbers)
- **Layer A (raw bars)**: for each push measure, forward k-bar signed return in the push direction, strong tercile minus none, day-block CI, against two placebos (a same-clock-time random bar, and the opposite-signed state), RTH and Globex separately, explore first, then forward. Holm over the measure x horizon cells in the pre-registered list.
- **Layer B (gate on setups)**: for every setup fire the state at the fire minute (bars up to floor(fire) - 1 minute, cv-118) gives AGAINST / NONE / WITH relative to the trade direction. Primary statistic: mean dollars per trade AGAINST-strong minus the rest, day-blocked CI, paired with the setup's own placebo (flipped-direction, as in the setup screen), a distance / volatility control (cv-094), and a same-side control. Per bet class first (VALUE_FADE, GLOBEX_LEVEL, vacuum, tell), pooled second (cv-033). The gate's worth is the DOLLARS: total dollars removed against the winners lost with them, payoff ratio and drawdown before and after (night-based pass race as in `payoff_shape_eval.mjs`). A gate that removes the tail winners is judged on EV and the payoff shape, never on win rate (the user's stated metric).
- **Incremental value**: the new state must beat or complement the live gates: report the new state's effect inside the 65-pt gate's rejected and kept sets and inside the day-state sets.
- **WITH-push arm (secondary, separate, labelled)**: fades fired WITH a strong push, and continuation entries; this is where a larger tail could live ('volatility is the name of the game'); counted separately.

## 6. The path to live (hr-031, co-025)
1. Design (this note) -> Hydrogen High design critique -> amend.
2. Build `market_state_500v` and a data audit (tick vs DB RTH high / low, the 3 percent volume validation) -> Layer A -> Layer B on explore.
3. Forward silent tag from the first night the table exists (outcome-blind `*_push_tags`, nothing gated); forward read when N allows; a review-only pass before any wiring.
4. Only then a live gate: the existing chain (force-SHADOW, same convention as `isRotationDirectionConflict()`), first as a Sim1 forward test, with the user's go; a restart disarms the Sierra switch (cv-102), so it is staged for a flat moment.
Retire rule: two pre-registered nulls, each MDE <= 0.015 ADR20 (co-025); otherwise park with a next step.

## 7. Open design questions for Hydrogen High (the design critique)
1. Are P1 to P5 the right families? What is missing that a trader reads as 'the market is pushing' (e.g. breadth of levels cleared, absorption failure, speed of retracements, range expansion by the clock)?
2. Bar-count windows k and the rolling-distribution length: sensible, or tied to volume instead of bars?
3. Is the gate better as a binary skip, a size reduction, or a different target / stop? What is the cleanest statistic for 'dollars saved versus tail winners lost'?
4. Overlap and autocorrelation: is thinning plus day-blocking enough? What placebo kills a push state that is only a volatility or time-of-day marker?
5. How should the 'about 40 features' be capped and ordered so a wide mining pass cannot manufacture a pattern (what is the right selection-bias correction when the same discovery window feeds both layers)?
6. Is explore BACKFILL replay a fair stand-in for Layer B, given its synthetic exits?

## 8. Next-step tree (co-022)
- Critique accepted -> amend, then build the table and the audit (no outcome join until the feature list is frozen in an amendment).
- Layer A shows nothing in discovery or forward -> push state does not predict at this resolution: record the MDE, park.
- Layer A shows an effect and Layer B shows the gate adds EV beyond the live gates -> forward silent tag, then the review-only pass, then the user's go for a Sim1 forward test.
- Effect in discovery only -> a lead, not a gate; wait for forward counts.

## Amendment A1 (2026-11-16 ~11:05 ET from `date`; after Hydrogen High's design critique, written BEFORE any outcome is joined to any push label; the baseline in item 9 reads outcomes of EXISTING live tags only)
Accepted, with the change each one makes:
1. **Layer A is a diagnostic, not a kill switch for Layer B** (Hydrogen: raw bars can mean-revert unconditionally while fades at touched levels still get run over in a strong push, or the reverse). Layer B is tested regardless of Layer A; Layer A explains the mechanism.
2. **One frozen composite, not a mining pass over 40 features** (40 features x 4 horizons x 2 sessions = 320 cells would guarantee post-selection optimism when the same explore window feeds Layer B). Before ANY outcome label is touched, P1-P5 plus two additions (retracement asymmetry: depth of pullbacks against the push as a share of the push; absorption failure: heavy volume at a level without progress, followed by a break) collapse into ONE frozen Push Score of 3 rank-standardised axes (Displacement + Structure, Pace + Persistence, Delta / POC migration). Only the composite is tested in Layer B: 2 sessions x 4 bet classes = 8 Holm cells. Thresholds are never tuned on explore Layer B and then confirmed on explore. The feature list and composite are frozen in a further amendment (A2) before the build.
3. **Globex 500V bars over-aggregate** (a 500-contract bar spans far more clock time overnight): the lookback k is capped by clock minutes as well as bars, or a session-scaled `vb` is used (`barbuilder.py` accepts `vb`; the 2026-11-10 Globex bar-size research already built 100/125/1000/2000-volume sets). Normalisers: 60 sessions for pace, ATR_20 / GARCH scale for displacement so volatility shifts do not lag (`dayState.js` constants).
4. **Gate shape = binary skip implemented as force-SHADOW** (`acdRiskGates.js`, the `isRotationDirectionConflict` convention). Size reduction is blocked: `orderSweep.js:333` sends quantity 1 (verified) and the user trades exactly 1 MNQ (cv-064). Target / stop alteration is a strategy redesign, a separate project.
5. **The dollar statistic (frozen, all winners included).** Gate Value per Blocked Trade GVBT = -(1/N_blk) x sum of blocked pnl; Portfolio Dollar Delta dEV_port = -(1/N) x sum over ALL fires of (blocked flag x pnl), net dollars per trade added across all fires and immune to a shrinking N_blk; plus passRace deltas (P(pass), MaxDD) and the share of top-decile winners the gate would have removed. CI: day-blocked bootstrap (B >= 3,000), blocks = (session kind, trade_date), `is_cluster_primary` only, stratified by the live gates for incremental value.
6. **The killer placebo.** AGAINST-strong versus WITH-strong at the same |strength| tercile and the same clock hour: if both hurt fades equally the feature is an undirected volatility / pace marker, not a direction. Plus a same-session random-time placebo.
7. **BACKFILL is NOT a Layer B stand-in** (Hydrogen, in line with hr-006): static full-sample stops and targets, clock exits scored as zero unless repaired, no live fill mechanics. Directional bug check only. Layer B selection and confirmation live on the forward real rows; the older explore window is for sanity only.
8. **Power (GUESS by Hydrogen, to be re-derived from real counts)**: forward 2026-06-15+ is about 105 trading days; the pooled-per-session MDE is about $22-30 per trade and about $40-65 per bet class. Forward can confirm only a toxic slice (more than about $25 per trade), not a small filter edge. Stated in advance: a small gate effect cannot be confirmed within months; the forward silent tag keeps counting.
9. **Reject / first-cheaper-test rule.** Before building `market_state_500v` or extracting 2026 ticks: score the EXISTING live tags (`rotation_65pt_gate_shadow`, `direction_gate_shadow`, `momentum_against_fade_shadow`, `touch_orderflow_pressure_shadow`, `entry_orderflow_shadow`; `day_state_log` only exists from 2026-11-09, so it is reported as too young) on the forward real rows with GVBT and dEV_port (`scripts/push_gate_baseline.mjs`). If they already capture most AGAINST-strong fires, or blocked N < 20 per session, a new corpus is not justified. The baseline is also the power check (real blocked counts replace the guessed ones).

**Revised build order:** (1) baseline of the existing tags (read-only, no extraction, no tables); (2) A2 freezes the composite and the Globex bar scale; (3) extract the 2026-06-15+ 500V bars, audit them (RTH high / low versus ticks, 3 percent volume check), score the composite incrementally over the live gates; (4) only if the incremental CI is above 0 or a clear lead appears: migrate `market_state_500v`, run the blind nightly tag, a review-only pass, then the user's go for a Sim1 forward test.
