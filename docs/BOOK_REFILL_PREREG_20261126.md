# Pre-registration (2026-11-26, FROZEN before any outcome read): Order-Book Resilience — Refill Speed After Sweeps (Explore, User-Directed)

**Origin:** User-directed search (2026-11-26: *"Looking in spaces where people don't think to look ... You can run some of it"*) — user path of `docs/CANDIDATE_QUEUE_PROTOCOL_20261108.md` (Q4 unsolicited queue is full). Every explore-era result is **LEAD at most** (never live).
**Ledger:** ONE `EXPLORE` look (`family = book_refill_20261126`, `tests = 14`) logged via `scripts/msm/log_look.mjs` BEFORE any outcome evaluation.
**Claim & Register:** `scripts/record_claim.mjs` (`slug = book_refill_20261126`), `docs/IMPROVEMENT_REGISTER_20261104.md`, rebuilt `docs/RESEARCH_INDEX.md`, verified by `node scripts/check_research_organized.mjs`.

---

## 1. Sample & Strict Hygiene (`2026-06-15..2026-11-16`)

- **Hard refusals (enforced mechanically):**
  - Sealed window `2025-05-17..2026-06-14` (`2026-06-14` in `depth_selected.csv` is excluded and never read).
  - Active blind forward depth window `>= 2026-11-18` (and incomplete design day `2026-11-17`) is never read.
  - All `12` `SIM_FORWARD_TEST` streams (`>= addedDate`) and `ODTE_ORB_* >= 2026-11-25` are blind-masked via `scripts/fire_sim/leaderboard.py` (`load_clean_sim_data`).
- **Clean session selection (outcome-blind, matching `docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md` §2):**
  - Weekday sessions in `2026-06-15..2026-11-16` (`87` clean dates `2026-07-10..2026-11-16`) passing:
    1. `depth_selected.csv`: `error == ""`, `has_rth == True`, `rth_gaps_gt_60s <= 0`, `rth_missing_open_s <= 60.0`, `rth_missing_close_s <= 60.0`.
    2. `build_<d>.json`: `scale_check == "OK"` (`depth_code == tick_code` and `0.98 <= book_mid_median / tick_median <= 1.02` using `depth_reader.detect_price_scale`).
    3. Not in `eval_head1.exclusions(NQ_minutes)` (`bad | unsafe | roll | thin`).
    4. `ticks/NQ/<d>.parquet` exists (`store.load_session(d, 'NQ')`).
- **Session tracks (`cv-033`):**
  - **RTH:** `[09:30:00 ET, 16:00:00 ET)` (`[rth_start_us, rth_end_us)`).
  - **Globex:** `[18:00:00 ET prior day, 09:30:00 ET)` (`[session_open_utc_us(d), rth_start_us)`), stitching the prior calendar day's `.depth` file from its last `CLEAR_BOOK` before `18:00 ET` up to `00:00 UTC` whenever that prior `.depth` file is `>= 2026-06-15`, `scale_check == "OK"`, and holds the same contract as `d`.
- **Discovery / Confirm split (fixed by date):**
  - **Discovery (H1):** first `43` clean dates (`2026-07-10..2026-09-10`).
  - **Confirm (H2):** last `44` clean dates (`2026-09-11..2026-11-16`).

---

## 2. Sweep & Refill Definitions (Causal, Reusing `depth_reader`, `reconstruct_stage0`, `features_s1`, `store`)

- **Replay & data-quality guards:**
  - `.depth` files are replayed **one session at a time** (`hr-028`) using `depth_reader.detect_price_scale()` and `OrderBook` / `reconstruct_stage0.build_bbo_and_ofi` atomic `CLEAR_BOOK..FLAG_END_OF_BATCH` semantics, clamped monotonic timestamps (`np.maximum.accumulate`), and `features_s1` stall masking (`dt >= 5 s` -> mask `[gap_start, gap_end + 60 s)`).
- **Sweep definition (ticks + book):**
  - At valid book state (`bb > 0`, `ba > 0`, `bb < ba`, non-snapshot, non-stalled), an aggressive same-side trade burst (`store.load_session(d, 'NQ')`, inter-trade gap `<= 100 ms`) hits the touch `P_0` (`ba_start` for `side == +1`, `bb_start` for `side == -1`) with pre-burst touch size `Q_0` and next-level size `Q_next_pre`, executes `V_exec >= max(1, ceil(0.5 * Q_0))`, and within `<= 100 ms` of the last trade in the burst the book's best quote clears `P_0` (`ba > P_0` and `ask[P_0] == 0` for ask sweep; `bb < P_0` and `bid[P_0] == 0` for bid sweep), with `1.0 s` refractory per side.
  - **Heavy Sweep (`is_heavy`, no static cutoff `hr-003`):** `V_exec > rolling_P75(V_exec)` from trailing `<= 20` clean sessions in the same `(session, 30-min TOD bucket)` (fallback: trailing `60 min` within-session).
- **Refill time (`W_obs = 5.0 s` causal window):**
  - **`refill_p0_s` (primary):** seconds from `t_sweep` until `swept_side[P_0] >= Q_0` (with `ba <= P_0` for ask / `bb >= P_0` for bid), censored at `5.0 s` (`5000 ms`).
  - **`refill_pair_s` (secondary):** seconds from `t_sweep` until `swept_side[P_0] + swept_side[P_next] >= Q_0 + Q_next_pre`, censored at `5.0 s`, where `P_next` is the post-sweep best level on the swept side.
- **Causal normalization (`hr-003`):**
  - `y_ref = log1p(refill_p0_ms)`. Reference set = trailing `<= 20` clean prior sessions (`d' < d`) in the same `(session, 30-min ET TOD bucket)` (widened to `+-1` adjacent TOD bucket if `< 60` sweeps; fallback to trailing `60 min` within-session on cold start).
  - `z_refill = (y_ref - mu_ref) / max(sd_ref, 0.1)`.
  - **Fragile (Slow Refill):** `z_refill >= q75_prior` (top quartile of trailing reference).
  - **Resilient (Fast Refill):** `z_refill <= q25_prior` (bottom quartile of trailing reference).

---

## 3. Registered Tests (`tests = 14`, Holm-Bonferroni, Day-Block CIs, Placebos)

All predictive tests `(a)` and `(b)` enforce **strict zero lookahead**: outcomes are measured strictly **after** `t_obs = t_sweep + 5.0 s` (and within `[09:30, 16:00)` for RTH / `[18:00, 09:30)` for Globex). Setup tests `(c)` censor refill at `min(5.0 s, t_fire - t_sweep)` so zero data past `t_fire` is ever used.

1. **Q0 Asymmetry (2 tests):** `Bid - Ask` difference in daily-mean `log1p(refill_p0_ms)` in `{RTH, Globex}`.
2. **(a) Continuation (6 tests):** `Slow - Fast` (`cont_H = sweep_dir * (mid(t_obs + H) - mid(t_obs))` in NQ pts) for `H in {30 s, 120 s, 300 s} x {RTH, Globex}`.
   - *Diagnostics (reported, not gated):* `r_during = sweep_dir * (mid(t_obs) - mid(t_sweep))` controlled partial effect (`cont_H` residualized on `r_during`), `Heavy Sweeps` subsample, `refill_pair_s` variant, continuous Spearman `corr(z_refill, cont_H)`, and `|z_refill| > 1` threshold sensitivity.
3. **(b) 15-min Range Expansion (2 tests):** `Slow - Fast` (`range_15m_excess = range_15m - mu_range_tod` over `[t_obs, t_obs + 900 s]` where `mu_range_tod` is trailing 20-session same-TOD mean) in `{RTH, Globex}`.
4. **(c) System Setups within 2 min after Sweep (4 tests):** `Slow - Fast` (`dollars_LIVE` per fire on clean non-blind `fire_sim` `ACTIVE+SHADOW` primaries firing in `(t_sweep, t_sweep + 120 s]`, matched to most recent sweep) across `{With-Sweep (setup_dir == sweep_dir), Against-Sweep (setup_dir == -sweep_dir)} x {RTH, Globex}`. Minimum `N >= 20` per arm (`hr-004`).

### Placebos & Decision Gate
- **Placebo P1 (matched-count random timestamps, `M = 100` draws):** shift sweep timestamps uniformly to random non-stalled seconds within the same `(session_date, session)`, preserving matched counts and `(z_refill, sweep_dir)` labels.
- **Placebo P2 (within-TOD permutation, `M = 100` draws):** permute `z_refill` across sweeps within the same `(session_date, tod_bucket)`.
- **Inference:** Equal-weight daily-mean differences (`mean_day`), 1-day circular block bootstrap (`B = 2000` reps, 95% CI primary + 5-day block sensitivity), Holm-Bonferroni over the `14` primary tests.
- **Verdict rule:** A cell becomes a **LEAD** (for a future prospective `2026-11-18+` forward prereg, never live) iff: `N >= 20` in both arms, Holm-adjusted `p < 0.10` (with 1-day 95% CI excluding 0), same sign in BOTH Discovery (`H1`) and Confirm (`H2`), and beats both `(P1)` random-timestamp and `(P2)` within-TOD placebos (`>= 95th` pct).
