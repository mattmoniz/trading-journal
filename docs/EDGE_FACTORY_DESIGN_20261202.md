# Edge Factory: a perpetual, honest loop that finds, rides and retires edges (design, register row 244)

Status: **DESIGN DRAFT 2026-12-02**. It needs a Hydrogen High critique (user, 2026-12-02: "Design it and have hydrogen check it first,
hydrogen high"), then the user's OK. Each family's first screen gets its own frozen prereg before it runs. Nothing here places an order.
Any live change needs hr-031, hr-073 and the user's go.

## 0. What the user asked for (verbatim intent)
- "a model that can cross-reference and search for edges perpetually and build and grow the edges", including "between markets as
  confirmation of one market".
- And: "If we can forecast the direction based on how the setups are shaping up, what's paying, what's not, the other markets, all of it,
  and we just have edge for one month, that is the edge too ... as long as we know when to stop and we do a statistically".
- So the unit of edge is a **RULE that detects a regime, rides it, and stops** (memory feedback_regime_riding_is_edge_20261202). It is not a
  fixed signal that must work forever.

## 1. The one principle: history suggests, new data decides
- A search that keeps mining the same history always "finds" edges, and most are mirages. Tonight's case: the tell / order-flow shorts were
  November's direction, and the LONG side of the same setups lost the same amount.
- So the factory has two halves:
  - a SCREEN on history that only filters, with multiple-testing control;
  - a FORWARD stage on new data that decides.
- Nothing is promoted on history alone.

## 2. The unit: an "arm"
An arm is a causal rule that maps state at a decision time to a stance for the next period:
- for setup families: on / off per strategy_family x direction (the same shape as the live S2 day switch);
- for direction: long-bias / short-bias / neutral for NQ, which turns long or short setups on or off.

Each arm includes its own START and STOP logic (riding a regime and exiting at a change-point). The judged object is the whole
ride-plus-stop rule, as one rule.

Arms run as paper stand-down / allow masks inside the combined B0 engine (unified_account.build / j146, hr-022 / hr-073), next to:
- the incumbent (live B0 with S2);
- an always-on control.
The comparison is always paired against the incumbent, in the same pass (hr-041).

## 3. Hypothesis families (v1). Each family is a small, fixed grid registered BEFORE its screen
**F1 "What's paying" (strategy momentum, the user's idea).**
- State: trailing realized P&L of each strategy_family x direction over the candidate universe. This uses ALL causal candidate fires,
  including those not taken, at LIVE fills.
- Grid: lookback in {5, 10, 20} sessions; signal = sign of the trailing mean, or a t-stat above a rolling quantile (hr-003).
- Stance: ride the unit while positive.
- STOP: a CUSUM change-point on the unit's own P&L, with its threshold from the unit's rolling SD.
- The incumbent S2 is already a version of this. F1 must beat S2, not just "nothing".

**F2 Cross-market direction (confirmation between markets).**
- State, all causal, prior bars only (cv-118): ES vs NQ relative strength, ZN (bonds) move, VIX / VIX9D / VX term structure, the
  stock-vs-bond 20-day gap, the realized-vs-implied volatility gap, and RTY / DX when the user supplies the data.
- Target: NQ's next-session (or next-4-hour) direction. Arms turn long or short setups on.
- History: 10 years of bars exist, so this family gets a real historical screen.
- Prior evidence to respect: row 238's lean (NQ described, ES not shown), and v2 / v3 skill without profit.

**F3 Today's setup tape ("how the setups are shaping up").**
- State: intraday counts and early outcomes of long vs short candidate fires so far today (e.g. "shorts paying, longs stopped out").
- Target: the rest-of-day direction.
- History: the fire universe only exists from 2026-07-08, so the screen is thin. This family is judged forward.

**F4 Combination (later).** Only arms that each survived forward can be combined (a confirmation AND rule, or a meta-model). Never
combined on history.

## 4. Pipeline
**S0 Registry.** Every family and grid is registered at its start (co-023: prereg, ledger look, register row). The grid size counts as the
number of tests.

**S1 Historical screen** (a filter, never a promotion):
- walk-forward and causal; LIVE-band costs;
- both sessions (hr-002); the hr-061 boundary is reported;
- inference calibrated on synthetic nulls first (row 241's lesson: a failed bootstrap calibration means a jackknife or block method
  chosen BEFORE any real read);
- Benjamini-Hochberg q = 0.10 across the family's grid;
- a survivor must also have the same sign in both halves and beat a placebo (time-shifted or sign-randomized state);
- the MDE is stated before the look.

**S2 Forward paper arms.**
- Survivors (and, for F1 / F3, the pre-registered grid itself, since history is too thin) enter as paper arms, scored nightly.
- **Statistic:** the paired daily P&L difference vs the incumbent.
- **Reads:** group-sequential (Lan-DeMets O'Brien-Fleming, one-sided 0.05). There is no efficacy read before 60 sessions; reads at 60 and
  120 (and 250 if pre-registered).
- **Harm stop:** a pre-registered alpha-spent harm boundary.
- Between reads: counts only on the card (cv-006).
- At most 8 live forward arms at a time (co-024).

**S3 Promotion.** A PASS leads to a Sim1 proposal through hr-031 (critique, analysis, review) and hr-073 (the combined B0 replay with every
live gate), with the user's go. Never automatic.

**S4 Pruning and refill.**
- Arms that fail their read, or hit the harm stop, are retired with a co-025 autopsy.
- Their slots refill from the queue on the quarterly cadence (co-024).
- A retired idea is revived only by the user.

## 5. What makes it "perpetual"
- A nightly job scores the forward arms and updates the card.
- A quarterly job opens the next family screen (new data since the last screen plus new families) and refills slots.
- Every arm's ride / stop decisions are logged append-only (hr-068), so a "one-month edge" can be audited after the fact: when it
  turned on, how much it made, and when the CUSUM stopped it.

## 6. Honest expectations
- Intraday futures edges are small and costs are similar in size (v2 / v3: real skill, about 0 net).
- The factory's value is DISCIPLINE plus COMPOUNDING: it finds regime-riding rules that survive new data, slowly (60-120 sessions per
  verdict), and it stops us chasing mirages.
- The first family most likely to matter is F1 / F2 steering the existing on / off switch by direction. Tonight's evidence: the book's
  results swing with market direction.

## 7. Build plan (after the critique and the user's OK)
1. The arm framework inside the card engine: allow / stand-down masks per arm, a paired scorer, a group-sequential reader, a CUSUM stop
   helper, the card.
2. The F2 historical screen (prereg first). It has the most data.
3. F1 / F3 grids registered straight to forward.
4. The nightly + quarterly jobs.
