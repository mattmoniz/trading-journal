# The miner's rigor protocol: how it seeks, digs and judges (2026-12-17 night)

**The user (2026-12-17):** "How it mines and seeks and digs those edges is important. Needs to be rigorous."

**Status: partly automated (2026-12-18): build items 1-4 of section 12 exist in their first form; grids 2-4 and the M3 screen are not built.** It consolidates the 2026-12-02 continuous-mining design (`scratch/mining_design/opus_design.md` sections 3 and 4, `neon_design.md`; Builds 1 and 2 exist in `scripts/mining/`) and adds what that design did not have: rules for an AUTOMATIC generator, the lessons learned since, and tests of the miner itself. Parent plan: `docs/EDGE_MACHINE_DESIGN_20261217.md` section 8b. Where this page and the 12-02 design differ, this page wins.

## 1. The four rules everything else follows from

1. **History ranks, new days prove.** Our 10 years have been searched about 3,000 times; at the usual 1-in-20 bar that leaves about 150 chance "finds" in the archive. So nothing found on history is evidence. It only decides which ideas get a paper slot and how high their bar is.
2. **Counted before it is read.** Every cell the miner will try is listed and charged to the ledger before any result exists. The size of the search sets the bar.
3. **Seen once is spent.** A window that a person, an agent or the miner has read for a question cannot confirm that question again. The freshness map says what is still unread.
4. **A reason first.** Every candidate names who is forced to trade and when. No free-form pattern search on prices (agreed 12-06, 12-10).

## 2. The stages and what must pass at each

| Stage | What happens | Must pass | Recorded | Automatic? |
|---|---|---|---|---|
| **M0 Card** | The generator writes a card: the reason, the side, entry, a frozen exit, markets, cash hours and overnight apart, the smallest edge worth finding (MDE), the session limit, the kill rule, the next-step tree | Complete card; not already in the register (section 3.6) | `mining_candidates` row + freeze stamp | Yes |
| **M1 Blind gates** (no result read) | Fire count, cost feasibility, overlap with existing seats, causality lint (section 4), can it be computed live | Enough fires to reach the bar by the limit; the typical move over the hold is at least 4x the live cost; a filter that keeps more than 95% or fewer than 5% of fires is refused | Gate results on the card | Yes (`prescreen_gate.py` stage 1a) |
| **M2 Synthetic check** | The card's exact test runs on made-up data: pure noise (several kinds) and a planted edge of the MDE | False pass rate at or under its stated level under NIGHTLY checking; finds the planted edge at least 8 times in 10 by the limit | Calibration on the card | Yes (`evidence.py`) |
| **M3 One history screen** | ONE logged look on a window the freshness map shows unread for this question, in the order of section 5 | All of section 5. A pass makes the idea a LEAD, nothing more | Ledger look, claim, register row | Yes, but capped (section 3.5) |
| **M4 Paper, forward** | Rule frozen; decisions logged nightly, append-only; a scorekeeper updates the evidence each night; the running value is hidden from everyone | PASSED the first night it crosses its bar; PARKED at its limit with "no edge of X or more" | Verdict as one FORWARD look | Yes |
| **M5 Promotion** | The gauntlet of section 8 | All of it | Review notes | **Never automatic: the user's word** |
| **M6 Live** | The edge machine's layers A to D | | | As that plan says |

## 3. Rules for the automatic generator (new)

1. **The grid is declared whole.** A run names every cell it will try (rule x market x session x clock ...) before it starts; that count is the number of tests charged. No cell is added after a result is seen.
2. **The whole scan must beat a shuffle of itself.** The best cell of the real grid is compared with the best cell of the same grid on shuffled data (day-block label shuffle, the repo's own; cv-007), run in the same pass (hr-041). If the real best does not clear the 95th percentile of the shuffled bests, the run produces NO candidates, however good a cell looks.
3. **Find on the first half, check on the second.** Chronological split fixed in the run file. A cell needs the same sign in both halves and must survive removing its best single day.
4. **The best cell gets its own audit** at its exact population (hr-045): day clustering, mean against median, three chronological thirds.
5. **A cap per run:** at most the number of free paper slots, taken in rank order. A run that would fill more than its share waits.
6. **Nothing twice.** The same grid on the same window is refused (freshness map). A candidate already in the register needs a written difference in its reason, or it is refused.
7. **No finer than the data** (hr-044): clock steps, price steps and thresholds have a floor from the data's own resolution; thresholds come from rolling distributions, never typed numbers (hr-003).
8. **Cash hours and overnight are separate cells** (hr-002); a with-the-move rule is assumed to reverse overnight until shown otherwise (hr-039).
9. **Machine-written candidates carry the lowest prior weight** (class C: twice the bar of a stated-reason idea, four times that of a published, replicated one).

## 4. The causality lint (automatic, each one a past mistake)

| Check | The mistake it stops |
|---|---|
| Minute bars are stamped at their START: at time t use only bars up to t minus 1 minute | Faked 3 leads on 11-12 (cv-118) |
| No per-session average whose event count depends on what price did later; per-event numbers printed beside | The VWAP "lean" of 12-17, withdrawn (row 680) |
| Readings taken before a break end 30 minutes before the break bar | First-passage bias (12-04) |
| A limit entry needs a did-it-fill test; an entry at one price is a limit order | cv-070, cv-126 |
| A stop already passed fills at the bar's open, not the stop price | cv-030 |
| The target is never a statistic of the same trades' own outcomes | cv-022 |
| Gold / crude / RTY / euro prices snapped to the tick before any level touch | cv-142 |
| The live function is imported, never re-written for the test | hr-022 |
| Trade key = row id; bar lookup floors to the minute | cv-023, cv-010 |
| A containment or "respect" test uses an independent reference | cv-027 |

A card that fails any line is refused before a result is read. The lint is itself tested (section 7).

## 5. The history screen, in order

1. Before costs: mean above zero AND above the 95th percentile of a placebo run in the same pass. Placebo = same timing with random direction for a directional rule; the same rule on re-dated conditions for a conditional rule (cv-029). For a level or break rule, a geometry control too (cv-137, cv-094).
2. After costs at the LIVE band, charged on the side actually traded (never flip the sign of a cost-netted number: the silver slip of 12-17). Stress costs reported, not gating. Old-era results quoted before cost with the real cost beside (cv-147).
3. The unit is the DAY: fires summed per session, stacked or same-moment fires collapsed to one (cv-025). Uncertainty from a day-block or stationary bootstrap (`scripts/quant/validate.py`), never from trade counts.
4. Same sign in both halves; survives its best day removed; positive on up days and on down days (split by direction, 12-15).
5. An entry that differs from the comparison needs an entry-price-only control (hr-042).
6. The three context splits (volatility, relative volume) are DESCRIBED beside, never counted (12-14).
7. Any 100% or 0%, any result that does not change across a parameter sweep, any "too clean" number: treated as a bug until shown otherwise (co-004).

## 6. The forward judgment

- One-sided test on day sums that is honest to check every night (anytime-valid e-process; `evidence.py`), calibrated on noise with day-to-day correlation, fat tails, many zero days and a volatility switch.
- **Bars scale with the search:** a member passes at (number running) / (0.10 x its weight). 25 ideas running means bars of 70 to 180 against 10 for one idea alone.
- **A placebo twin runs beside every paper idea**, seed fixed at freeze. A pass needs the idea's own bar AND real-minus-placebo evidence of at least 5.
- **A lifetime count** of expected false passes so far is kept and shown.
- **Limits stated at the start:** the MDE and the session limit. Past the limit the idea is parked, not extended. Two properly powered nulls (MDE at or under 0.015 ADR20) retire it; only the user revives it (co-025).
- **What a slot can prove.** At about 6 fires a day, a $10-a-trade edge passes in a median of about 120 sessions; $5 needs about 450; $2 never. A once-a-day clock rule needs about 8 years forward, so it is confirmed only on unread history or other markets, with forward as a mechanics check. The card says which case it is before it takes a slot; a card that cannot be decided in its horizon is refused at M1.
- Nobody sees a running value. A person or agent who looks has spent a look, and it is logged as one.

## 7. The miner tests itself (monthly, with a heartbeat row)

| Test | Pass |
|---|---|
| **Planted edge:** a known edge of the MDE is added to real bars' outcomes for one invented rule | The miner finds it at its stated rate |
| **Pure noise:** shuffled data through the whole pipeline, generator to verdict | Passes no more often than the stated level |
| **Planted peek:** a candidate that reads one bar ahead | The lint refuses it |
| **Planted cost error:** costs dropped on one side | The screen's cost check catches it |
| **Parity:** the port tool reproduces NQ's own results exactly before it is trusted on any other market | Exact match |
| **Golden run:** a fixed seed reproduces the same survivors | Byte-equal |
| **Second method:** every survivor's key number re-derived another way (cv-020), then by a reviewer model blind to the first (hr-034); the reviewer's own assumed windows and rates checked (12-17) | Agreement, or the survivor is held |

A failed self-test stops the conveyor and raises a HIGH flag. No candidate moves while it is red.

## 8. The promotion gauntlet (M5), all required

The idea's own bar; the placebo difference; both halves positive; positive without its best day; positive on up and down days; before-cost result at least 1.5x the live cost; 20 to 30 sessions where live decisions match the replay; three phases (design critique, analysis, review-only pass; hr-031); judged inside the whole book with every gate (hr-073); **then the user's word.** A PASSED idea also goes on the Leads card the same day (12-13).

## 9. Records, every time

Look logged in its own call and the id checked before any result is read (hr-023; marker written only after the id). Every verdict, positive or negative, through `recordClaim()` (hr-024). Register row with the next test and the retire rule; index rebuilt (co-023). A next-step tree and a failure autopsy (co-022). Held-back windows only through `spendSealedLook()` and only on the user's word. Blind types masked before any per-idea number reaches a person.

## 10. What the user hears

Two words only, with the number that goes with them: **PASSED** (going to review) or **PARKED** (no edge of X or more). Counts while it runs. A history lead is called a lead, never "real" (12-16). Every answer says what is working beside what is not (12-14).

## 11. How it can still fool us

1. The grids are written by people and agents who have seen the data. Guard: lowest weight for machine candidates; forward proof only.
2. All ideas share the same market days. Guard: the bars hold under any dependence between ideas; the placebo twin shares the days too.
3. A pass inside one kind of market. Guard: up-day / down-day and both-halves requirements; the edge machine's watch afterwards.
4. Costs drift. Guard: live cost measured from real fills (layer B), not assumed.
5. Bad bars. Guard: after any bar repair every derived table is rebuilt and every candidate that read them is re-run (hr-054, cv-041).
6. The miner's own bugs. Guard: section 7.
7. Slow starvation: bars rise as more ideas run, so nothing ever passes. Guard: fixed slot count; parked ideas free their slot; the lifetime count shows whether the bar is doing its job.

## 12. To build (the feeding half), in order

1. The generator for grid 1 (proven rule x market x session) under section 3, with the whole-scan shuffle. **BUILT 2026-12-18 (M0 + M1 half): `scripts/mining/generator_grid1.py` + `intake_cards.mjs`; 18 cells declared, 4 new (break and run ES / RTY at DRY_OK; strong open and OOB on RTY at INTAKE, too rare to confirm forward). The M3 screen + whole-scan shuffle are `scripts/mining/screen_m3.py` (synthetic selftest only; refuses without a look id); the per-rule adapter (outcomes + same-timing random-direction placebo re-walk for ES / RTY) is built when a slot frees.**
2. The lint of section 4 as one module, with its planted-peek test. **BUILT 2026-12-18: `scripts/mining/causality_lint.py` (11 checks).**
3. The conveyor: nightly stage moves, slot refill, park at limit, heartbeat. **BUILT 2026-12-18: `scripts/mining/conveyor.mjs` (nightly); slot refill is a flag only, the move into FORWARD stays manual.**
4. The self-tests of section 7 on a monthly timer. **BUILT 2026-12-18: `scripts/mining/selftest.py` (nightly step, runs when 28+ days old): noise, planted edge, planted peek, planted cost (via the M3 screen), port parity GREEN; golden NOT BUILT yet.**
5. Grids 2 to 4 (forced-flow calendar, seat x clock x volatility, depth / option-chain data).
