# Pre-registration: no shorts into a calm grind-up, and the balance-day defended-IB-edge side filter (combined B0 book, hr-073)

Register row 227. Family `calm_grind_balance_gate_20261130`. Script `scripts/fire_sim/calm_grind_balance_gate_replay.py`.
Written 2026-11-30 ~20:40 ET, before any outcome in the test window was read for this question. Frozen at its commit.

## Why (user, 2026-11-30)

On 11-30 the user's charts showed a balance overnight and a balance morning, with the IB high and IB low both defended, and then a grind up. "The model is struggling": Sim1 took 12 of 12 RTH orders SHORT that day. The user approved this test ("#3 gate test") with two parts, both folded in here:
- (a) no shorts into a calm grind-up (on VIX-down days)
- (b) on a balance day, no shorts near a defended IB low and no longs near a defended IB high

Prior evidence for (a) comes from other windows:
- row 221: grind-up rest-of-day lean on NQ 2023-26
- row 224: VIX trending down gives grind entries of +0.41 U vs -0.13
- row 225: the same split replicates on ES

None of these used the window below.

## Population and window

- **Population:** every fire in the fire_sim universe that the live-like B0 book judges (`ovn_orderflow_full_review.load_fire_sim_universe(allow_forward=True)`, then `j146_ovn_combined_replay.live_like_context_from_universe`). This is the same engine as the B0 card and the ODTE gate replay.
- **Window:** 2026-07-09 to 2026-11-27 (`WINDOW_END = 2026-11-28`).
- **11-30 excluded:** the motivating day is left out of the primary read. It is reported on its own, non-gating, once its fires are in the universe.
- **Window reuse:** this window has already judged other gates (L1, ODTE, B5). That reuse is a known multiple-look cost, so a PASS here earns a live-go request or a forward shadow, not a promise.

## Gate definitions (all causal at the fire's decision minute t, minute bars closed before t only, cv-118)

### G1: calm grind-up short stand-down

Applies to SHORT fires (`dir_sign == -1`) in RTH (`session == 'RTH'`, et_min 570-959). All of the following must hold:
1. `V1_vix_trend_down == 1` for the fire's date. This is the prior VIX close below the mean of the last 5 closes, `scripts/grind_up/vix_exit_read.vix_flags`, reused as is (hr-022).
2. Take the latest NQ grind confirmation of a LOW (`side == 1`) on that date with T <= t, from `scripts/grind_up/build_events.py` run `--to 2026-11-28 --sigma sigma_live.parquet` (file `scratch/grind_up/events_gate_20261130.parquet`; identical to `events.parquet` through 2026-06-12). It must have `k >= 2` and `quiet == True`: the GRIND ENTRY definition of row 221.
3. The grind is not broken: the last 1-minute close before t is >= that confirmation's `swing` price.

### G2: balance-day defended IB edge side filter

Applies to RTH fires with et_min >= 630 whose causal `va_ib_regime` (`setup_capture_arming.tag_fires_causal`) is `BALANCE`.
- IB high and IB low are the high and low of RTH bars with et_min 570-629 (same as `_fast_regime_series`).
- `d = 0.05 x ADR20`. ADR20 is the mean RTH high-low range of the prior 20 sessions that have RTH bars (rolling, hr-003).
- **IB low DEFENDED at t:** some bar with et_min >= 630 closed before t has low <= IB low + d (tested), AND no bar with et_min >= 630 closed before t has close < IB low (held).
- **Stand down a SHORT** if the IB low is defended and 0 <= last close - IB low <= d.
- **Mirror:** stand down a LONG if the IB high is defended (tested within d, no close above) and 0 <= IB high - last close <= d.

### Combined gate

G = G1 OR G2, added on top of every live gate the B0 card already applies (L1 expansion-fade, ODTE expansion-only, S2 switch, off-for-the-day, $1k DLL, no opposite stacking, OVN lock). Fail-open on missing data: no VIX row, no grind event, or no IB means no stand-down.

## Primary read (one EXPLORE look, logged before outcomes are read, hr-023)

```
delta = book P&L with G - book P&L without G
```
Both books come from `j146.run_live_like_book`, and P&L counts only trades the book takes.

**PASS** (eligible to ask the user for a live go behind a flag) iff ALL of:
1. delta > 0
2. delta >= 0 in both chronological halves of the window's days
3. the 80% day-block bootstrap CI of the total delta has a lower bound > 0. It uses the same resampling as `setup_capture_arming.block_bootstrap_ci` (5-day blocks, 1,000 resamples, seed 20261127) on daily deltas. The lower bound is the 10th percentile; that function's own 95% CI is reported too.

The look is logged with tests = 3 (G, G1, G2). The primary verdict is G.

Otherwise NOT PASSED. Each part is then parked with a next step (co-025), never retired on this read.

## Reported, not gating

- G1 alone and G2 alone, with the same three numbers
- stood-down fires (count, and how many the book had taken)
- knock-on fires: the book's decision on another fire changed
- up / down days
- by setup family: counts only for SIM_FORWARD_TEST blind streams
- d = 0.03 and 0.08 x ADR20 for G2
- G1 without the VIX condition

## Next-step tree

- **PASS:** ask the user for a live go behind its own env flag. Add a TRADE_PREVENTION_REGISTER row first, plus a forward check of the first 20 stood-down fires.
- **G1 or G2 passes alone:** the same, for that part only.
- **NOT PASSED:** park each part with its numbers. Next step for G1: a forward watch-only log of stood-down shorts (counts until 40 fires). For G2: retest at the 150-trade read with the user's two-spike and 4-hour-retest ideas, which stay queued separately.
