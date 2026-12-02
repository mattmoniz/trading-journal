# Statistical Edge Model v3 gated by the Move-Size Forecast: FORWARD-ONLY test (register row 239)

Status: **FROZEN 2026-12-01 23:12 EST** as a DESCRIPTION with a stated profit criterion (section 9 G; the synthetic power DRY, 9 H, upgrades it to a test only if P(PASS) >= 0.5 at the x1 mechanism plant). The user gave the go on 2026-12-01 ("Let Claude/Opus launch the v3 + v3 gated by T5A paper lines"). Opus xhigh critique: freeze with amendments; section 9 is BINDING and supersedes sections 1-8 where they conflict. Outcome-free check: look 716. Nothing in this test places an order. Family `stat_edge_model_v3_20261201`. From here on: append only.

## Why
- v3's ES look (709) found **skill without profit**. Its timing beats a random entry at the same hour and side by about +0.017 R, but costs
  take more than that: ES gross is +0.011 R per trade against about 0.060 R of STRESS cost. Spent NQ is break-even.
- The Move-Size Forecast (T5 / T5A) predicts the size of the next 2 hours well: MSE −8.9 % against a strong baseline on never-read ES
  day-session events (710). It does not predict direction.
- **Mechanism, stated in advance:** costs are fixed in points. At a fixed timing skill, a trade's expected gross points grow with the size of
  the move that follows. So v3 fires taken when a large move is forecast should clear costs more often than fires taken when the
  forecast is small.
- **Where:** forward data only. No historical data is left fresh for this pair:
  - ES 2019-12..2026-11 was spent by looks 709, 710, 712 and 713.
  - NQ was spent by the describe run, the DRY and the arms.
  - Any cut-off chosen on history would be mined.

## 1. Population
- **v3 forward fires:** the frozen model, fire rule (`demean`), 0.40 × ADR20 / 120-minute bracket, and halt cuts, exactly as
  `forward_shadow_v3.py` scores them from 2026-12-02.
- **Roots:** NQ is primary because MNQ is what gets traded. ES runs the same rule and is reported only.
- **Hours:** all hours. The live-tradeable subset is reported, never gated (prereg v3 section 10).

## 2. The gate (one rule, fixed now, no typed number; hr-003)
- **Rule:** a v3 fire counts only if its size forecast is at or above the median of that forecast over the trailing 60 sessions' events
  of the same root.
- **Forecast:** the T5A LightGBM forecast of log(next-120-min range / ADR20), from the walk-forward window that contains the date (the same
  Dec 14 windows as v3). Its saved per-window model must reproduce `t5a_preds_<root>.parquet` on the 2026 window, with the same parity
  tolerance as v3, before the first scored session.
- **Trailing median:** taken over every event of the 60 completed sessions before the fire's session, plus the earlier events of the same
  session. That is causal.
- **One position at a time, per arm:**
  - The gated arm is its own position stream. A fire that fails the gate does not occupy the position.
  - The ungated arm is the 7 F read itself.

## 3. Primary measure and PASS (one read)
- **Measure:** NQ mean net dollars per MNQ per gated fire at REALISTIC (`next_tests.common.mnq_usd_per_R(0.40)`), with a day-block
  bootstrap.
- **PASS needs both:**
  - (i) the 90 % lower bound is above $0, which means profit and not just skill; and
  - (ii) gated minus ungated is above 0, computed in the same pass with the same costs (hr-041). This difference is computed per day
    over the days on which either arm traded.
- **Also reported:** the LIVE band, STRESS, and ES.

## 4. Controls
- **(a) Placebo:** the same gate on the same fires, with a random side (seeded, 200 draws). It shows what the gate alone does to cost and
  variance, without v3's direction (cv-029 / hr-042).
- **(b) Ungated v3:** the 7 F read.
- **(c) Report only:** a forecast-scaled bracket arm, W = 0.40 × ADR20 × clip(forecast / its trailing median, 0.5, 2). This is never the
  primary measure.

## 5. Reported only (never gates; cv-006)
- Session index in the model window: 1-60 versus 61+.
- The live-tradeable subset: minus 09:30-09:35 and 16:00-18:00 ET.
- ET 08:00-11:59 versus all other hours.
- Gated share of fires, by hour.

## 6. Timing, kill, power
- **ONE read:** on the first nightly after 2028-12-01, with the 7 F 2-year read. There are no interim significance checks.
- **Kill check (not a significance test):** after 100 gated NQ fires, a mean net REALISTIC below −0.10 R stops the test. The stop is a park
  (co-025), not a retirement.
- **Honest power:**
  - NQ v3 fires about 600 times a year. The gate keeps about half, so about 600 gated fires in 2 years.
  - Per-fire SD is about 0.55-0.6 R (1 R ≈ $402 per MNQ), which gives a standard error of about 0.025 R (about $10).
  - The profit criterion therefore needs a true net of roughly +$13 to +$25 per fire.
  - A gated-versus-ungated difference below about 0.09 R cannot be detected in 2 years.
  - A null below this power does not retire the idea (co-025).
- **Before the forward start:** a SYNTHETIC power DRY on NQ (shuffled labels plus a planted effect of the size the mechanism predicts)
  states the minimum detectable effect. If the realistic effect is far below it, this runs as a monitored description, not a test. The
  frozen rule is never run on real spent outcomes as a "check".

## 7. Next-step tree
- **PASS:**
  - Propose a time-boxed Sim1 trial through hr-031 (critique, analysis, review) and hr-073 (the combined B0 replay with every live gate).
  - It needs the user's go.
  - The champion stays until then.
- **Skill improves but profit is not shown:** the bracket arm (4 c) becomes the next forward prereg.
- **Fail or kill:** park with an autopsy in the register. Size stays a forecast for exits and sizing only.

## 8. Build list (Hydrogen, after the freeze)
1. **`forward_model_t5a.py`:** saves the T5A per-window model and the forecast; parity against `t5a_preds_*` on window 2026; outcome-free,
   with a tests = 0 look for the label read during fitting.
2. **`forward_size_gate_v3.py`:** reads the v3 forward log and the forecasts; writes the gated arm, the placebo, the bracket arm and the
   reports. Nightly step 7, `|| echo` guarded.
3. **The synthetic power DRY** (section 6).
4. **A chart line and a card:** under Models (cv-110), with a next-step tree (co-022).

## 9. Critique amendments (2026-12-01, Opus xhigh critique `opus_critique_size_gate_prereg.md`, session scratchpad; BINDING, they supersede
## sections 1-8 wherever they conflict; written before any forward session is scored; the user's go covers this paper line only)

Outcome-free facts behind them (look 716, tests = 0: T5A pred_model and v3 s / thr only, walk-forward 2020-02..2026-11; NQ / ES):
- v3 candidates (abs(s) >= thr): 1,836 / 1,940 per year. With a T5A forecast: 91.3 / 87.9 percent. The rest are 99 percent at 15:00-16:59 ET
  (x1 needs a full 120-min window before the 17:00 halt) and 18:00-18:29 ET (x2 needs >= 30 prior bars).
- ET hour alone explains 56 / 47 percent of the forecast's variance. Hours 08-14 ET pass 70-96 percent and overnight hours 2-33 percent;
  87-91 percent of gated candidates are in 08:00-14:59 ET. The gate largely stands in for the spent post-hoc 08-11 ET slice (look 712),
  so a PASS is credited to SIZE only through control C below.
- 99 percent of forecasts are negative (log scale).
- Fixed 120-min-hold streams per year: ungated 533 / 527, gated 235 / 220; 78-79 percent of gated trades are also ungated trades;
  37-40 percent of ungated trades pass the gate.

A. Forecast and reference
- f = the T5A forecast for EVERY v3 event with finite x1, x2 and the 149 inputs, computed only from data before the decision; never
  filtered on the target y.
- f is computed ONCE per event by the window model in force on the event's own session and appended to the shared log
  `<root>_t5a_forecast.parquet` (row 240's log, one source of truth). It is never re-predicted by a later model. The warm-up for
  2026-12-02 = the 2026 window model's forecasts for the 60 sessions before it.
- pct60 = the share of reference forecasts strictly below f. The reference = every event of the 60 completed sessions before the event's
  session, plus the earlier events of the same session. Gate PASS iff pct60 >= 0.5.
- The gate scorer reads pct60 from the shared log; it never recomputes it.
- No forecast: the fire is not gated and does not occupy the gated stream. Reason code: structural (15:00-16:59, 18:00-18:29 ET) or data.
- Parity: window 2026, max abs(delta f) < 1e-9 against t5a_preds_<root> on every shared event, both roots. A window with no walk-forward
  rows (2027, 2028) is accepted only if refitting the latest window that has rows reproduces them to < 1e-9 (forward_model_v3's
  convention). Otherwise fail closed. Each window's meta stores the strong-baseline betas.

B. Labels and streams
- forward_shadow_v3 persists, in the same pass that scores 7 F, the full per-session label table to `<root>_forward_labels.parquet`
  (append-only): every event, both sides, STRESS and REALISTIC, t_exit_us, cap_us. This is an added output; 7 F's decisions are unchanged.
  Every arm is scored from this table.
- ONE stream function (factored out of forward_shadow_v3, hr-022) takes a keep-mask. Mask = all must reproduce 7 F's fired set exactly
  (asserted nightly).
- In every arm, occupancy follows the STRESS exit (as 7 F); positions carry across sessions.
- Arms, NQ and ES:
  - G = gated;
  - U = 7 F;
  - U* = U's fires that have a forecast;
  - C = hour-matched random keep;
  - P = direction placebo;
  - B = bracket arm;
  - S = same-hour gate.
- Every arm uses exactly the sessions 7 F scored. A session whose forecasts are missing for data reasons is dropped from ALL arms and
  counted.

C. Statistic, PASS, attribution (replaces the PASS in section 3)
- Unit = one fire. Value = net R at REALISTIC. "Dollars" = R x next_tests.common.mnq_usd_per_R(0.40), a constant ("R-dollars").
  Real MNQ dollars, (gross_pts - cost_pts) x $2, are also reported.
- (i) common.mean_ci(G values, G trade dates; block 5, n 5000, seed 1201): one-sided p for mean > 0.
- (ii) common.diff_ci(G, U*): per-fire mean of G minus per-fire mean of U*, with days resampled jointly in 5-session moving blocks over the
  union of trade dates. Point estimate > 0 (p reported). Never a difference of daily sums.
- Multiplicity: at the read, (i)'s p enters Holm (alpha 0.10, m = 2) with 7 F's NQ primary, whose p = the largest of its own component p's
  (the v3_family convention).
- PASS = (i) rejects under Holm AND (ii) > 0.
- Attribution (decides the branch, not PASS): C = 200 seeded draws, each run through its own stream. Each draw keeps a candidate with
  probability = the gate's pass share among candidates of the same ET hour over the trailing 60 sessions (0 where the forecast is
  structurally undefined).
  - SIZE if mean(G) > the median of C's draw means; otherwise SESSION.
  - The randomisation p = (1 + #{draw means >= mean(G)}) / 201 is reported.
  - "Size-attributable" may be claimed only if that p < 0.10.

D. Controls and arms (replaces section 4)
- P, report-only: G's candidates with a random side, the long share matched per calendar month to G's realised long share; own stream per
  draw; 200 seeded draws. It measures direction at the gated moments, not the gate.
- B, report-only: all v3 candidates (ungated), own stream. W = 0.40 x ADR20 x clip(exp(f - m), 0.5, 2), where m = the trailing reference
  median of A. (f is a log: f / m would shrink the bracket when the forecast is larger.)
  - Events without a forecast use W = 0.40 x ADR20.
  - Labels by labels_v2.label_session with a per-event width (extended in place; scalar-width output byte-identical), with the same bands,
    halts and 120-min barrier, in the same nightly pass.
  - Scored with train_v3.net_R (reference R = 0.40 x ADR20, comparable across arms).
- S, report-only: the gate with a same-ET-hour reference (that hour's events of the trailing 60 sessions).

E. Reported only (adds to section 5)
- Pass-minus-fail among U's own fires, and the slope of net R on pct60 among U's fires (no stream confound).
- Gated share by hour; day-session share of G vs U.
- STRESS: a PASS whose STRESS mean is <= 0 is labelled fill-sensitive.
- Forward T5A skill: relative MSE and DM-HAC 20 against the strong baseline, on forward NQ and ES events.
- A sensitivity run without the low_label_cover and short_session sessions.
- The 9 pre-retrain sessions (2026-12-02..12, index ~245+ of the 2026 window), shown apart from the 1-60 / 61+ slices.
- "LIVE band" in section 3 = REALISTIC. v3 would run as a sidecar (frozen live lag: sidecar p50 11.6 s, p75 16.1 s, vs 15 s / 1 tick).
  There is no separate LIVE label pass.
- Blindness: the nightly summary, card and chart show counts, the gated share by hour and the kill flag only, until the read. Scorer
  replays on spent history output flags and counts only.

F. Kill (replaces the kill in section 6)
- Checked once at the 100th and once at the 300th gated NQ fire: mean net REALISTIC < -0.10 R gives a PARKED label (co-025).
- No order exists, so logging and the read continue as a description.
- A 7 F kill does not stop the forward scorer or this row.

G. Power (replaces the numbers in section 6)
- NQ ungated is ~596 fires a year (spent count). The gated stream is ~260-270 a year, so ~520-560 gated fires in 2 years. The gate keeps
  ~60 percent of candidates that have a forecast and ~40 percent of 7 F's own fires.
- Per-fire SD 0.6-0.7 R gives a standard error of the gated mean of ~0.03 R (~$12).
- (i) has 50 percent power at a true +0.038 R (~$15) and 80 percent power at +0.064 R (~$26).
- The mechanism applied to the spent figures predicts +0.003..+0.012 R (~$1-5), so P(PASS) is ~10-20 percent.
- Gated minus ungated: the 80 percent MDE is ~0.05-0.06 R (= pass minus fail ~0.09 R). The predicted difference is ~0.002-0.005 R.
- This row is therefore registered as a DESCRIPTION with a stated profit criterion. The DRY (H) upgrades it to a test only if
  P(PASS) >= 0.5 at the x1 mechanism plant.
- A FAIL is never a powered null (co-025).

H. Synthetic power DRY (replaces the DRY sentence in section 6)
- Data and logging:
  - NQ walk-forward candidates 2019-12..2026-11.
  - As-of forecasts = t5a_preds_NQ pred_model.
  - Labels from train_v3.shuffle_within_hour (hr-022).
  - Logged tests = 0.
- Samples: three non-overlapping 500-session blocks x 10 seeds per level.
- Levels:
  - N0: shuffle only.
  - N1: a size-INDEPENDENT plant: +a R on sign(s), with a chosen so that U's REALISTIC net = +0.02 R.
  - M1-M4: a MECHANISM plant. With probability eps per event, v3's side gets the better of the event's two side outcomes (the R values of
    the two sides are swapped, in all bands). eps is set so that U's gross gain = +0.015 R (x1), then x2, x3 and x4. The planted gain then
    scales with the realised move.
- Report per level: P(i), P(ii), P(PASS), P(SIZE), mean N_G, mean G - U.
- MDE = the smallest multiple with P(PASS) >= 0.8.
- The frozen rule is never run on real spent outcomes.

I. Next steps (amends section 7)
- PASS + SIZE + the live-tradeable subset (minus 09:30-09:35 and 16:00-18:00 ET) mean net REALISTIC > 0 lead to a Sim1 proposal through
  hr-031 and hr-073 and the user's go. Before it, v3's real decision-to-submit latency is measured and G is re-scored with
  fills.live_band at the measured p50.
- PASS + SESSION is recorded as "v3 earns in high-range hours (mostly 08:00-15:00 ET)". It goes to the user as a time-window question; no
  sizing layer follows.
- PASS with a non-positive live-tradeable subset is recorded as "profit only in untradeable minutes".
- Row 240's read (2027-06-01) never changes this row's rule, timing, kill or next steps. No v3 or gate promotion follows from it (cv-006).
