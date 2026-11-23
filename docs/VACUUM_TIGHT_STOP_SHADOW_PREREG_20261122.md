# Pre-registration: liquidity pull (VACUUM_EXP) tight-stop shadow variant (2026-11-22)

Status: FROZEN at commit 4c26ad2, 2026-11-22, written BEFORE any post-freeze outcome exists. User go 2026-11-22 ("easy yes", relaying Hydrogen). Register row 135.
Origin (post hoc, disclosed): Hydrogen J21 EXPLORE look 454 found VACUUM_EXP Globex fires with the stop at 0.75 x the designed distance did +$18.2 / fire better than designed (Holm-adjusted 95% LB +$14) but on only 20 fires over 5 nights, all in the second half, and the setup still lost (-$9.5 / fire with it vs -$27.7 designed). Claim globex_targets_vacuum_explore_20261122. This test is confirmatory and forward-only.

## 1. Hypothesis
On new VACUUM_EXP fires, a stop at 0.75 x the designed stop distance (everything else unchanged: entry at the live lag, the designed TIMED_VOLBAR_30 hold of 30 x 500-volume bars, the designed hard flat) improves net $ / fire versus the designed stop.

## 2. MDE printed first (co-025)
0.015 x ADR20 (full-session ADR20 median 512.4 pt over 2026-07-09..11-20) = 7.7 pt = $15.4 / fire on 1 MNQ. Estimate [GUESS]: paired SD ~$40-60 / fire -> 80%-power MDE <= $15.4 needs roughly n >= 60-120 paired fires.

## 3. Population (outcome-blind)
VACUUM_EXP_LONG / VACUUM_EXP_SHORT fires (not VACUUM_EXP_TURN_*) with session_date >= 2026-11-23, exit model TIMED_VOLBAR_30, the clean filters of leaderboard.load_clean_sim_data (cluster primary, REAL_TRADE_FILTER, cv-051, valid geometry), BOTH sessions; RTH and Globex reported separately (the origin was Globex-only; hr-002 / hr-039), long and short separately and pooled. The same fires as the J15 later-entry VACUUM_EXP baseline arm.

## 4. Arms (frozen)
- BASE: designed stop, entry delay = the frozen live lag 11.63 s (scratch/fire_sim/live_lag.json of 2026-11-22), fills.live_band.
- TIGHT_075: identical except stop distance x 0.75 from the same entry (floor at 1 tick from the entry).
Simulated by scripts/fire_sim/forward_variants.py with fire_sim.simulate_volbar_timed_fire; counts only until the read.

## 5. Read trigger and test
Read at the first nightly run where Globex paired fires n >= 60 on >= 20 nights (or 60 clean sessions after 2026-11-23, ~2027-02-20, whichever comes first); RTH read separately at the same trigger on its own n. One-sided day-block paired bootstrap (B = 10,000, seed 20261123), Holm across the two sessions (m = 2), alpha 0.05; also both chronological halves of the forward window > 0 and top-5-day share reported. No placebo needed (symmetric change to one parameter with the same entry and hold; cv-029 concerns asymmetric targets with long holds).

## 6. Next-step tree (co-022)
- PASS (Globex and / or RTH): propose to the user a frozen Sim1 order change for VACUUM_EXP in that session only (live order path: user go, flat-broker deploy).
- FAIL with MDE <= 0.015 ADR20: counts as one powered null (co-025: a second one retires the idea).
- UNDERPOWERED at the trigger: continue to the 60-session cap, then report as not shown.

## 7. Blind rules
Counts only until the read: no P&L, means or CIs are inspected or displayed. No live order behavior changes from this document.

---

## Amendment: interim futility (J25, 2026-11-23, pre-outcome)

Added before any post-freeze outcome exists (`scratch/fire_sim/forward_variants_counts.json` at `2026-11-23T06:16:20+00:00` confirms `0` fires in both `GLOBEX` and `RTH`; `watermark: null`).

1. **Interim look schedule (fixed fractions; paired difference ONLY):**
   `GLOBEX` and `RTH` are evaluated on independent session tracks at two fixed fractions (`1/3` and `2/3`) of the Section 5 `n = 60` / `20`-session milestone, inspecting **ONLY** the paired per-fire dollar difference $\Delta_i = \text{dollars}_{i,\text{TIGHT\_075}} - \text{dollars}_{i,\text{BASE}}$ within that session (zero directional splits, zero absolute arm means, and zero top-5-day share inspected at interim looks):
   - **`GLOBEX` track (planned `n = 60` fires, `nights >= 20`):**
     - **Look 1 ($1/3$):** first ended session where `n >= 20` Globex paired fires AND `nights >= 7` (`N >= 20` floor respected).
     - **Look 2 ($2/3$):** first ended session where `n >= 40` Globex paired fires AND `nights >= 14`.
   - **`RTH` track (evaluated separately on its own `n = 60` / `days >= 20` milestone):**
     - **Look 1 ($1/3$):** first ended session where `n >= 20` RTH paired fires AND `days >= 7`.
     - **Look 2 ($2/3$):** first ended session where `n >= 40` RTH paired fires AND `days >= 14`.
   - If one session track stops early for futility, that session stops while the other continues to its own checkpoints / final read.

2. **Binding futility rule (80% one-sided upper bound `< 0.015 * ADR20`):**
   At Look $k \in \{1, 2\}$ for a session track, run the pre-registered 1-day day-block bootstrap (`B = 10,000`, seed `20261123`) on $\Delta_1, \dots, \Delta_{n_k}$ and take $\text{UB}_{80}(\bar{\Delta}_k)$, the 80th percentile of the bootstrap distribution of $\bar{\Delta}_k$ (the one-sided 80% day-block upper confidence bound). Compute the realized `co-025` bar causally from full-session `NQ_minutes.parquet` over the counted forward sessions through Look $k$:
   $$\text{MDE}_{\text{co-025}, k} = 0.015 \times \text{median}(\text{ADR20}_{\text{forward to } k}) \times \$2/\text{pt}$$
   (historical Section 2 reference: `0.015 * 512.4 pt = $15.4 / fire`; zero static dollar literal per `hr-003`).
   - **Stop that session track for futility iff $\text{UB}_{80}(\bar{\Delta}_k) < \text{MDE}_{\text{co-025}, k}$** (i.e., the one-sided 80% day-block upper bound is strictly below `0.015 * ADR20`).
   - **Justification (why `UB_80 < 0.015 * ADR20` rather than `CP_obs < 10%`):** Unlike `LATER_ENTRY` and `TRUN`, `VACUUM_TIGHT_STOP` has wide paired dispersion (`SD ~ $40–$60/fire`, Section 2), so its planned `n = 60` 80%-power MDE matches `0.015 * ADR20` (`$15.4/fire`) and its J21 origin was `+$18.2/fire` (`> $15.4`). Thus `UB_80 < 0.015 * ADR20` directly tests whether the interim data rule out a `co-025`-sized effect at 80% confidence (corresponding numerically to `Z_1 < ~0.56` and `Z_2 < ~1.1` at expected `SD ~ $50/fire`, closely tracking `CP_obs < 10%` without needing an assumption about final `n` if the 60-session cap binds). When `n = 20` is noisy (`SE_1` large), `0.8416 * SE_1` protects against stopping unless the observed paired difference is clearly weak or negative.
   - **Why Type-I error cannot inflate:** Because there is no early-success stop, the futility-monitored rejection event is $R_{\text{futility}} = C_1 \cap C_2 \cap R_{\text{fixed}} \subseteq R_{\text{fixed}}$ ($C_k =$ continuation at Look $k$). Under any null $H_0$, $P_{H_0}(R_{\text{futility}}) \le P_{H_0}(R_{\text{fixed}}) \le \alpha$. Futility-only stopping can only lower Type-I error; Holm `m = 2` across `{GLOBEX, RTH}` (retained at `m = 2` even if one session stopped early) and family-wise $\alpha = 0.05$ at the final read require zero upward adjustment. References: Jennison & Turnbull (2000), *Group Sequential Methods with Applications to Clinical Trials*, Ch. 3 (§3.3) & Ch. 10; Proschan, Lan & Wittes (2006), *Statistical Monitoring of Clinical Trials*, §3.2.

3. **No early-success stop:**
   An interim look can never declare `PASS`. Even if $\text{UB}_{80} \gg 0.015 \cdot \text{ADR20}$, the session track continues to the Section 5 final read trigger (`Globex n >= 60` on `>= 20` nights or `60`-session cap), which remains the sole place a pass can be declared ($\alpha = 0.05$ unchanged).

4. **Monitor page disclosure (strictly blind):**
   Until a session track ends, the Monitor & Learning page (`SimForwardTestSection.jsx` / `quick-check.html` via `forward_variants_counts.json`) may display **only** blind counts (`fires`, `nights`/`days`, `trading_sessions`) and the categorical interim state per session (`GLOBEX`, `RTH`): `PENDING` (before Look 1), `CONTINUE` (passed Look $k$), or `STOPPED FOR FUTILITY at look k` (`k in {1, 2}`). **Never** display $\bar{\Delta}_k$, $\text{UB}_{80}$, CIs, `p`-values, or arm P&L before the test ends.

5. **`co-025` bookkeeping on a futility stop:**
   When a session track stops at Look $k$, log one closing `CONFIRM` look (`scripts/msm/log_look.mjs`), record the claim (`recordClaim()`), and compute realized Holm 80%-power MDE = `3.05 * SE_k` from that stopped sample's 1-day day-block bootstrap `SE_k` against realized `0.015 * median(ADR20_forward_to_k) * $2/pt`:
   - If `3.05 * SE_k <= 0.015 * ADR20`: record as **one powered null (`co-025` count #1)** for that session in `docs/IMPROVEMENT_REGISTER_20261104.md` with autopsy and reopen trigger (`co-022`).
   - Otherwise (`3.05 * SE_k > 0.015 * ADR20` — expected at Look 1/Look 2 under `SD ~ $40–$60/fire`): record as **"not shown, stopped early"** (does **not** increment the `co-025` powered-null counter; park with realized MDE and `co-022` salvage/next-step note).
