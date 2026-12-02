# Passing a $2,000-trailing evaluation with B0: which simple risk rule gives the best pass odds? (register row 243)

Status: **DRAFT v2, 2026-12-02**. v1 was redesigned after the Opus xhigh critique (`opus_critique_rows242_243.md`) and Hydrogen High J173. It needs
a Hydrogen High critique before it is frozen. The user gave the go on 2026-12-02 ("Both"). Family `b0_risk_of_ruin_2k_20261202`. Nothing
here changes Sim1. A chosen rule needs a forward paper arm, then hr-031, hr-073 and the user's go.

## Facts that shape the design
**The evaluation's rules** (memory reference_prop_account_rules_20261102):
- $3,000 target.
- The floor = best END-OF-DAY balance minus $2,000. It is fixed during the day, and ANY intraday dip below it busts, open P&L included.
- It stops trailing at +$3,000.
- No daily loss limit. One-time fee, no deadline.
- More than one micro may be open at once (user, 2026-12-02: "up to 30/40 micros").
- So the objective is **P(pass)**, i.e. expected fees per pass = 1 / P(pass). It is not survival over a fixed horizon.

**B0**, with the card corrected on 2026-12-02 (J174, Sim1 refusals mirrored), 2026-07-09..12-01:
- today's-rules line: +$4,181 over 575 trades, max EOD drawdown -$6,358;
- as-of line: -$2,480 over 775 trades, drawdown -$9,886.
- Both breach a $2k EOD trailing floor in August.
- The window mean is known only to about +-$60 a day, so the edge is uncertain. Results are shown with the edge as is AND with the edge
  removed (demeaned).

**What a rule can do:** with an edge near zero, a rule cannot create profit. It changes the pass odds by shaping volatility relative to the
floor (memory, 11-02 simulation: no stop 20 %, a cushion-scaled stop about 36 %). Trading less at random leaves P(pass) unchanged.

## 1. Baselines and per-day trade sequences (engine-exact)
- For each baseline (today's-rules line and as-of line) and each IN-ENGINE rule, the card's live-like engine
  (unified_account.build / j146 run_live_like_book, hr-022 / hr-073) is run ONCE over the window.
- Each session gives an ordered list of taken trades with:
  - net $ (LIVE fills, $2 round trip);
  - planned risk $ (entry to stop);
  - side;
  - entry / exit times;
  - the trade's MAE $.
- In-engine rules (day-local, so re-running the engine is exact; the day switch is untouched, as live):
  - **E1:** an intraday daily loss limit of $400 replaces the $1k DLL;
  - **E2:** the same at $250.

## 2. The race (path-dependent, reuses and extends scripts/lib/pass_race.race_intraday)
- **Sessions:** drawn by a STATIONARY BLOCK bootstrap (mean block 5 sessions) instead of iid days. This is the extension, behind a
  parameter: the iid output stays byte-identical.
- **Paths:** 20,000; horizon 1,500 sessions; common random numbers across rules.
- **Intraday breach, two bounds, both reported:**
  - (a) realized only: the balance after each closed trade vs the floor (race_intraday as is);
  - (b) open-P&L bound: at each trade's worst point, the realized balance plus the SUM of the MAEs of all trades open at that moment
    (conservative when positions overlap).
  - The primary is (b) (the rule counts open P&L); (a) is reported.
- **Account-level rules** (need the path's cushion; applied on the path):
  - **P1:** day stop: no new entry once the day's realized loss is >= 0.25 x the cushion at the day's start (race_intraday 'day_stop');
  - **P2:** risk cap: skip a trade whose planned risk is > 0.15 x the current cushion (race_intraday 'risk_cap');
  - **P3:** cushion stand-down: no new entry while the cushion is < $600.
- **The rule set:** R0 (none), E1, E2, P1, P2, P3, each alone. Six rules x two baselines x two edges (as is, demeaned).

## 3. What is reported and how a rule is chosen (fixed now)
- **Per cell:** P(pass), P(bust), P(unresolved at 1,500), fees per pass, median sessions to finish, trades per day.
- **Uncertainty:** an outer bootstrap of the window mean (200 draws) gives a 90 % interval for P(pass).
- **Choice:** the rule with the highest P(pass) under bound (b) in BOTH edge cases (as is AND demeaned), on the as-of baseline. The as-of
  line is the honest one, because today's-rules carries hindsight.
  - A rule is RECOMMENDED only if its P(pass) beats R0's by >= 0.05 (absolute) in both edge cases.
  - Otherwise the answer is "no simple rule materially improves the pass odds", reported with every number.
  - If the ranking differs between the edge cases, the answer is "it depends on the edge", with both shown.
- **Honesty:** the window is the one already read. This is a risk description; the recommended rule is then followed FORWARD as a paper arm
  before any live proposal.

## 4. Build (Hydrogen)
- Extend pass_race.race_intraday:
  - add the block bootstrap option and the open-P&L bound (b) with overlapping positions;
  - prove that the iid / realized output is byte-identical to today's.
- Export per-day trade sequences for each baseline and in-engine rule from the card engine. The R0 identity reproduces the card's taken set
  and P&L exactly.
- Write scratch/fire_sim/risk_of_ruin_2k.json and a short table.
