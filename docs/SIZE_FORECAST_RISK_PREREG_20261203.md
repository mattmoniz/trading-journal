# Size forecast as a risk lever (mining C5): pre-registration DRAFT (row 258)

Status: SUPERSEDED 2026-12-03 by docs/SIZE_SKIP_FORWARD_PREREG_20261203.md (J211 REDESIGN: forward skip arm). Never run as written here.
Family: `size_forecast_risk_20261203`. Registry: `c5_size_forecast_risk` (cohort 2027-Q1, class B). Pending user decision
`free_forward_slot_choice_20261203` (this is option A); a history replay needs no slot, a forward arm would.

## 1. Why
Tonight's tests sorted the evidence: SIZE information is real and confirmed (T5A 2h forecast, the break chip, ABVDIFF speed under forward
test in row 252 T3); DIRECTION information from flow, book and styles keeps failing (rows 253-256, several powered nulls). C5 uses the
part that works: not to pick trades (no alpha claim) but to shape risk, the user's real objective (payoff distribution, drawdown, P(pass)).

## 2. Data and population
- The combined B0 replay (scripts/fire_sim/tournament.py simulate_book, every live gate, hr-073), real fires 2026-07-09..2026-11-30
  (fire_sim forward window; cv-051 post-close flood excluded), exactly as Sim1 trades them today.
- Forecast at each fire = the most recent T5A forecast with decision_ts strictly before the fire (as live sees it), expressed as the
  hour-relative rank (the forecast's percentile among the same ET hour over the prior 60 sessions, as the phone chip's pct60).

## 3. Arms (fixed here)
- BASE: B0 as is (1 MNQ per fire).
- SIZE: contracts per fire = 3 if pct60 <= 1/3, 2 if 1/3 < pct60 < 2/3, 1 if pct60 >= 2/3 (equal risk per fire: smaller size when a bigger
  move is forecast); stops / targets unchanged in points.
- STAND: BASE, but no new entry for the rest of the session once the forecast pct60 >= 0.9 AND the session's realised P&L so far is below
  -1 x the trailing 60-session SD of daily P&L.
- SIZE+STAND.
## 4. Measures (risk, at an unchanged mean)
- Primary: daily P&L SD and maximum drawdown of each arm vs BASE scaled to the same mean daily P&L (so a bigger book cannot win by size).
- Secondary: P(pass) by the pass_race intraday race (row 243 code) when available; worst day; mean daily P&L difference (must not be
  worse beyond its 5-day block bootstrap 90% interval).
- Tests (m = 3 arms, Holm at 0.10, one-sided): the ratio SD(arm) / SD(BASE at equal mean) < 1, 5-day block bootstrap.
## 5. Decision
A pass is a candidate for a SIZING change on Sim1, which needs hr-031 + hr-073 + the user's go (cv-064: the user trades exactly 1 MNQ;
any >1 contract sizing is the user's call). A fail = the forecast stays display-only (chips).

## 6. J211 critique (REDESIGN) and the redesign direction (scratch/hydrogen_queue_reports/J211.md)
- Engine: live-parity B0 is unified_account.build -> j146.run_live_like_book -> flip_stale_engine.simulate_session (not tournament
  .simulate_book); neither supports per-fire contracts or an intraday latched stand-down: needs default-off hooks (hr-022) + identity checks.
- Forecast: the phone chip's pct60 pools ALL hours (a clock: 09:xx mean 0.83, Globex ~0.1-0.3); use row 241's pct_hour (same ET hour, prior
  60 sessions). Freshness: Globex forecasts are > 120 min stale for 12.6% of fires (max 4,570 min); needs a freshness rule (e.g. <= 60 min,
  same session) and a fallback (no forecast = BASE behaviour).
- Power: ~104 sessions gives ~4% power for STAND and < 40% for SIZE even at a 2x volatility ratio; the 07-09..11-30 window is also spent by
  B0 tuning and row 241. -> a history replay cannot judge C5.
- cv-064: the user trades 1 MNQ: express SIZE as SKIP (0 / 1: skip the fires in the top pct_hour tercile) rather than 1-3 contracts.
Redesign direction: a FORWARD paper arm (needs the free slot, user decision free_forward_slot_choice_20261203) 'SKIP fires when the
same-hour forecast is top-tercile and fresh', scored daily vs BASE on SD / drawdown at equal mean with the mining evidence engine.
