# Statistical Edge Model v3 gated by the Move-Size Forecast: FORWARD-ONLY test (register row 239)

Status: **DRAFT 2026-12-01**, written before any forward session is scored. Needs an Opus xhigh critique, then the user's OK, before it
is frozen. Nothing in this test places an order. Family `stat_edge_model_v3_20261201` (forward reads are charged there).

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
