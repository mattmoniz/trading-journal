# The edge machine: find, prove, trade, watch, adjust, retire (plan v2, 2026-12-17 night)

**The user (2026-12-17):** "I just want to account for edge loss and always searching for new edge as things change. Especially tracking equities closely and feeding new trades and reducing failing ones or changes the times for those trades to fire or lower quantity ... some sort of a well oiled machine with contingencies all around for trades and seeking trade setups." Then: "Im just not sure this is possible? Can we backtest an idea once its built to see how it moves?" and "will it adjust in an appropriate amount of time, like how much money does it decide to lose before changing".

**Status: a plan. Nothing here is built or wired.** v2 replaces v1 (same evening) after the Hydrogen critique (`scratch/antigravity_response_20261217_200312.md`) and a second read. What changed is listed in section 14. Status words only on anything blind (no P&L before a seat's own read).

## 1. What the machine can and cannot do (read this first)

| Question | Honest answer | Basis |
|---|---|---|
| Can it stop a blow-up the same day? | Yes. Account rules already do it (size by cushion, flat for the day). | `propCushionSizing.js`, exists |
| Can it catch a seat that is not trading the way it was tested (orders not filling, late entries, stale feed)? | Yes, within days. This is the fastest signal and the first build. | Section 4, layer B |
| Can it catch the whole NQ book turning against us? | In about 2 to 4 months, not weeks. The six MNQ seats filled 17 times in two weeks (about 1.7 a day). | Section 4, layer C |
| Can it tell that ONE seat's edge is gone from that seat's own results? | Not in useful time. About 150 trades to see an edge drop to zero, about 90 to see it reverse; at one trade a day that is 4 to 7 months. | Real `cusum_vs_zero`, section 13 |
| How much does one reversed seat lose before its own alarm trips? | Roughly $4,000 at 1 MNQ (illustrative: 0.04 ADR20 a trade, ADR20 about 600 pts). More than the $2,000 trailing floor, so layers A to C must trip first. | Section 13 |
| Does it adjust to volatility? | Yes, already, with no wait: stops, targets and size scale with the expected range. | ADR20-scaled rules |
| Does it notice a trade moving from time A to time B, or playing out quicker? | Not from a few weeks of live trades. It finds it by searching the 10-year history, then the new version must earn its place like any new idea (paper, Sim1, the user's word). Realistically 2 to 6 months. | Section 7 |
| Does it invent new setups? | No. It proposes candidates (a known trade in a new time or condition, a known rule on a new market). New ideas still come from the search side. | Section 8 |
| Can we test the machine before trusting it? | Yes: replay it over the 10-year trade lists with breaks put in on purpose, machine ON vs OFF. No automatic cut is wired before that. | Section 9 |

Two limits that no design removes: (1) new proof arrives at the speed of the calendar (the history is already heavily searched, every further search costs looks); (2) cutting fast and being right are opposed, with about one trade a day per seat.

## 1b. The top-line measure: the account's equity curve

**The user (2026-12-17):** "I guess the point is to make sure that the accounts equity curve is moving up consistently." Yes. Every layer below serves that one line, and the machine is judged by it.

What "consistently" can honestly mean for today's book (five index seats under the live one-position rule, row 579 / 651, today's dollars: a day swings about $500):

| | Average day | Up weeks | Up months | Up quarters |
|---|---|---|---|---|
| If the seats earn their full backtest | +$62 | 61% | 72% | 84% |
| At the marked-down (FRESH) estimate | +$10 | 52% | 54% | 56% |

(Normal approximation from the stored book mean and spread; described, in-sample.) An ordinary bad week is about -$1,100 and the trailing floor is $2,000 away, which is why the pass estimate is about 30%. Up months 8 times in 10 would need about +$92 a day at the same swing.

What moves the curve from "barely tilted" to "consistently up", in order of effect: (1) the seats' real edge being nearer the backtest than the markdown (only forward days tell; layer B makes sure the live trade IS the tested trade); (2) more seats that pay at different times and for different reasons (the ratio of average day to daily swing grows with the square root of the number of independent seats); (3) size set so an ordinary bad week does not reach the floor. The alarms protect the curve; they do not tilt it.

**Scoreboard (BUILT 2026-12-18, `scripts/edge_machine/scoreboard.py`, nightly, weekly page section H; WORDS ONLY because every live seat is blind, prereg `docs/EDGE_MACHINE_SCOREBOARD_PREREG_20261218.md`; first read at 11 sessions: inside both bands, drawdown ordinary. The per-candidate 'raises the ratio' line waits for a candidate in forward):** account equity against the expected band of the marked-down book and of the full-backtest book; share of up weeks / months so far against the table above; depth and length of the current drawdown against the book's history; average day divided by daily swing; and, for any candidate seat, how much it raises that ratio (the reason to add it).

## 2. The loop

| Stage | What happens | Exists today | Owed |
|---|---|---|---|
| **1. Find** | The user's reads, published rules, forced-flow calendars, the port tool, anatomy books, and candidates from the history drift scan | Candidate queue (co-024, max 8 a quarter), agreed cadence of about 2 mechanism-first ideas a month (12-06), `scratch/edge_plan/port_roster/` | Drift-scan hits feed the queue; a pipeline count (section 8) |
| **2. Prove** | Rules written first, explore look, held-back look, Holm; the ledger counts every look | Prereg + `log_look.mjs` + `record_claim.mjs` + register | none |
| **3. Paper** | A nightly paper log per passed idea, judged on forward days only | About 35 paper logs (`public/forward_shadow_counts.json`); watch-list scoreboard (row 578) | none |
| **4. Sim1 seat** | Real orders on Sim1, blind, with written leave rules | `SIM1_TRADE_ROSTER`, weekly roster review (counts, entry time, fill gap) | Fill-rate and silent-seat alarms (layer B) |
| **5. Prop mirror** | The proven MNQ seats on the Lucid account at the cushion-sized quantity | `propCushionSizing.js`, one-position rule, stacking onto winners | none |
| **6. Watch** | Layers A to E of section 4, nightly | Layer A; parts of B (`live_attestations`, roll checks, feed checks); report-day matrix (row 597) | Layers B (rest), C, D |
| **7. Adjust** | The ladder of section 5 | Leave rules, decided by the user | The ladder, only after the replay (section 9) |
| **8. Retire / revive** | A seat that fails its read leaves; its paper log keeps running at full size so a comeback is seen | Leave rules; co-025 | A fast route back (section 5) |
| **9. Report** | One weekly page: every seat's word, what changed, pipeline count, the machine's own heartbeat | Models / Health tabs, OPEN_THREADS, flags | The weekly page (phone card deferred) |

## 3. Principles

1. **Down is automatic only where a test showed it helps; up always needs the user's word.** No automatic cut before the replay passes its frozen bar.
2. **Fastest signal first.** Plumbing and fills (days) before pooled results (months) before one seat's results (many months).
3. **The judged record never changes.** A seat's paper log runs at its fixed size whatever the ladder does, so a cut cannot flatter or damage the seat's own read (no optional stopping).
4. **Compare like with like.** A seat is judged against a marked-down expectation in the same market conditions, never against its raw backtest average.
5. **Every cut is a trade-prevention gate** (hr-073): it goes in `docs/TRADE_PREVENTION_REGISTER.md` and is judged on the whole book (one-position rule, stacking, the other gates), not seat by seat.
6. **A replaced seat is replaced only by one that passed its own read**, never by "the best of what is left".
7. **The machine reports on itself.** A monitor that stops silently is worse than none (hr-001).

## 4. The defence layers, fastest first

| Layer | Watches | Reacts in | Action | State |
|---|---|---|---|---|
| **A. Account** | Cushion to the trailing floor, the day's loss | Same day | Size by cushion; flat for the day | Exists |
| **B. Plumbing and fills** | Per seat: did it fire when its rule says it should, was an order sent, did it fill, how far from the trigger, how late; stale / delayed feed; roll mismatch; model P&L vs broker P&L | 1 to 10 days | Flag; a seat with broken plumbing is blocked from ordering until fixed | Partly exists; the per-seat fill and silent-seat alarms are owed |
| **C. Book alarm** | The pooled daily dollars of the NQ seats against the marked-down book expectation | About 2 to 4 months for a reversal | Report only at first; after the replay, the only result-based trigger allowed to cut size | Owed |
| **D. Seat alarm** | One seat's own results | 4 to 7 months | Report only. It is a harm detector (the seat is losing clearly more than a zero-edge seat would), not a "weaker than the backtest" detector | Owed; the report-day matrix (row 597) already does this for its cells |
| **E. History drift scan** | Whether a seat's edge has been moving in time of day or by condition across the years | Quarterly | A hit becomes a candidate in the queue | Owed |

### Layer B in detail (first build)

- **Fill rate.** Two weeks of Sim1: break and run 8 of 16 filled, noise band 4 of 13, grind-up 0 of 14, retest add-on 0 of 6, strong open 5 of 6. First job: write down for each seat whether the gap is by design (a limit entry that should miss, a log-only seat) or a fault. Then the alarm: live fill rate against the fill rate the seat's own backtest shows, on a binomial bound (cv-120), with the count floor scaled to the seat's fire rate (hr-072).
- **Same-day parity.** For each live fire, run the seat's backtest rule (the real function, hr-022) on that day's bars: same day, same side, entry price within the fill-gap band, same exit rule. A mismatch is a DIVERGENCE row in `live_attestations` (today it covers the tell replay, broker entry / exit pairing and the model vs broker P&L gap, not the roster seats).
- **Silent seat.** A seat whose backtest fires N times in two weeks and has fired 0 live (OOB ORB today: no fire since 12-12) is flagged for a wiring check.
- **Entry lag and fill gap.** From `order_placements` purpose ENTRY (cv-121); the weekly roster review already prints the fill gap, the alarm adds a bound.
- **Feed.** Gold / crude delayed feed, stale prices (hr-014), roll mismatch: existing checks, listed on the weekly page.
- Reads no result of any blind seat (counts, times and prices only), so it needs no change to the blind.

### Layer C in detail

- Input: the NQ seats' day sums (one number a day, so stacked or same-moment trades count once; cv-025).
- Reference: the marked-down book (section 6), in the same conditions.
- Method: the existing tools (`evidence.cusum_vs_zero`, `evidence.betting_eprocess`); bounds set in the replay, not by hand.
- It reads blind results as a pooled number and prints one word (HOLDING / FADING). That word leaks the book's direction on purpose; the leak is written in its prereg and no single seat's result is shown.

## 5. The contingency ladder (revised)

| State | Trigger | Action | Who |
|---|---|---|---|
| HOLDING | nothing tripped | Normal quantity | automatic |
| BLOCKED (plumbing) | layer B: no fills where the rule should fill, stale feed, roll mismatch, parity DIVERGENCE | Seat stops ordering until fixed; its paper log keeps running; HIGH flag | automatic (protective, reversible; several checks exist) |
| FADING, level 1 | layer C book alarm past its first bound | Book quantity cut (bound and size of the cut come from the replay) | automatic ONLY after the replay passes and the user OKs the ladder |
| FADING, level 2 | layer C past a much deeper bound | NQ seats paused to SHADOW (rows still written, paper logs keep running) | same |
| Seat note | layer D seat alarm | A flag and a line on the weekly page. No size change by itself | report only |
| RECOVERED | set by the replay (a short pooled read, not hundreds of trades) | Back to normal quantity | **the user's word** |
| MOVE / ADD | a drift-scan candidate passed its paper read | New seat or new clock | **the user's word** |

Removed from v1: "level 1 for 10 trading days goes to level 2". Ten days is 5 to 20 trades; a seat that just crossed a bound usually stays below it that long, so the rule was an automatic kill.

Wiring rules for any pause (learned the hard way, do not skip):
- A paused seat must still write its `active_setups` SHADOW row, or its forward tracker starves (cv-125, cv-127); SHADOW status + origin, a `GUARD_*` reason, an `isOrderEligible` refusal first (cv-131).
- Read every existing override and their order before adding one (hr-064, hr-065); a manual suppress is not lifted by any pipeline.
- A cut changes which seat takes the single MNQ slot (row 579) and what gets stacked (row 651), so it is simulated inside the book, never seat by seat.
- Count floors scale to each seat's fire rate (hr-072).

## 6. What "healthy" means (the alarm's reference)

- **Marked down, not raw.** Seats were chosen because they did well on the history, so live results run lower with nothing wrong. The repo already has the convention: the FRESH share of each seat's measured edge (`scripts/edge_plan/trimmed_book.py`: noise band 0.19, strong open 0.0, vol-control close / OOB ORB / gap 0.25; the about 30% pass estimate rests on it). The alarms use the same shares.
- **What that implies.** At a quarter of the measured edge, one seat's expectation is too close to zero to tell apart from zero in years. So layer D cannot answer "is it weaker", only "is it clearly losing". Checked on the real alarm with the RAW edge as reference: a seat earning exactly its backtest edge is flagged within 250 trades 34% of the time, a seat earning half of it 62%. Both are unacceptable; the reference and the bound are set in the replay and reported at 100% / 75% / 50% / 25% of the measured edge.
- **Same conditions.** A short seat in a rising month looks dead and is not. Each day's expectation is the seat's history in the same up / down week and the same volatility third (two conditions only; more cells than that cannot be filled).
- **Volatility is not a fade.** A doubled spread of results with the edge intact gave 32% false stops on the existing alarm (`scripts/mining/evidence.py` 232-234). The replay includes that case as a trap the machine must not fall into.

## 7. Adapting when things move

| What moved | How the machine handles it | Time to act |
|---|---|---|
| The day's range (volatility) | Stops, targets, size already scale with ADR20 | Immediate |
| A fixed-dollar cap against a rising range | Existing check (cv-145) on the weekly page | Days |
| The time of day a trade works | History drift scan: the seat's edge by clock (shifts of 30 min to 4 h) across the years, shrunk toward the seat's mean, against a shuffle baseline corrected for the best of all cells tried. A hit is a CANDIDATE: paper log at the new clock, its own read, then the user's word | 2 to 6 months |
| The condition a trade works in | Same scan on two pre-registered conditions (clock, volatility); no more axes | 2 to 6 months |
| Moves playing out quicker or slower | Same route: an exit-time variant is a candidate, never a live retune | 2 to 6 months |
| Volume leaving NQ for another market | Deferred tracker (section 12). Until then the first look stands: NQ's share of dollar volume rose from 7.6% (2017) to 26.5% (2026) | Later |

The scan is a search of history: every run is a logged look, charged to the quarterly queue (co-024), and a hit is judged on forward days only. It is not a live monitor; a few weeks of live trades split across clock cells has an error about 3 times the size of the edge.

## 7b. Forecasts: what the machine uses and what it does not

**The user (2026-12-17):** "Any need to incorporate a forecasting mechanism for any or all indices or setups?"

| Forecast | State | Use in the machine |
|---|---|---|
| How BIG the move will be (2-hour size forecast T5A, live on NQ; the 09:25 expected cash-hours range; next-hour range model; next day from VIX1D / VIX) | Exists; the 2-hour one is tighter in the morning and in busy volume (row 267 PASS) | YES, as the ONE shared input: stops / targets sized to the move left, the volatility third of the matched reference (section 6), the day's expected band on the scoreboard (section 1b) |
| "Days like today" (stat book day outlook, NQ / ES / RTY, frozen and graded nightly; 10:30 is the trustworthy one) | Exists (rows 475 / 476) | Context on the weekly page and the day; not a gate |
| WHICH WAY the index goes | Tested many times, coin flip (price-only models retired 12-10; overnight order-flow side 49.7% on 10 years) | NO. Not built again without a named mechanism |
| "Will THIS setup pay today" | Tested 12-15 (rows 581, 587-591: null; a one-setup split is not a lead until the all-setups scan beats a shuffle) | Not a gate. Only as the expectation the alarms compare against |
| Whether a seat's edge will last | Cannot be forecast; that is what layers B to D watch | none |

Owed (small, with build item 2): (a) every forecast the machine reads is itself graded nightly (forecast vs what happened) and a forecast that drifts from its own record raises a flag, since a bad size forecast silently mis-sizes every stop; (b) check that the MES and M2K seats read a size forecast for their own market, not NQ's (the live 2-hour file is NQ; confirm before relying on it).

## 7c. The 1 to 3 month outlook (conditions ahead: a tailwind or a headwind for each seat)

**The user (2026-12-17):** "Oh i mean forecasting for the next 1-3 months. As in this could help edge or hurt it." Nothing in the repo looks that far ahead today (the existing forecasts stop at the next day). Worth adding, in this form.

**What can be known 1 to 3 months ahead:**

| Thing | How well | Source |
|---|---|---|
| The calendar: expiry weeks, FOMC / CPI / payrolls dates, month and quarter ends, roll weeks, holidays and half days | Exactly | `event_calendar`, `release_dates_forward.csv`, the roll process |
| The LEVEL of the daily range (quiet, normal, wide) | Fairly: range comes in long stretches, and the options market prices the next month (VXN / VIX on disk). To be measured, check A | bars + `scratch/iv/` |
| Seasonal thin periods (late December, mid-summer) | Partly | bars |
| A shock that changes the regime | Not at all | |
| Whether the index goes up or down | Not at all (tested, coin flip) | |

**What the outlook produces (monthly, frozen, graded like the day outlook):**
1. **Per seat, a word: TAILWIND / NEUTRAL / HEADWIND**, from two parts: how many chances it gets (calendar seats: expiry week, payrolls, retail eve, gold month have a known count) and how its history went in the range level expected (only where check C shows the seat really differs by range level).
2. **For the book: the expected equity band for the next 1 to 3 months** (feeds the scoreboard, section 1b) and the pass / fail odds at the expected range level.
3. **The fixed-floor problem, made visible.** The trailing floor is $2,000 whatever the market does, while every stop and target grows with the range. Illustration: today's book swings about $500 a day; a range 30% wider makes that about $650 and an ordinary bad week about -$1,450 of the $2,000. With 1 MNQ as the smallest size, the only way to shrink is fewer seats. So a wide-range outlook is a reason to plan which seats sit out BEFORE it arrives (cv-145 is the same trap seat by seat). **WITHDRAWN 2026-12-18 by check B (row 685):** scaling every dollar 0.7x to 1.5x with the floor fixed moves the race only between 30% and 34% pass; wider months decide sooner, not worse. The outlook is a planning read, not a reason to cut seats.
4. **For the miner:** which kinds of candidate suit the months ahead (weights only).

**Spreads as outlook inputs (the user, 2026-12-17: worked at a bank, "we're always looking at different spreads to figure out yield curves ... I don't know if there's anything like that for equities").** The equity versions of a curve, and where each stands here:

| Spread | What it prices | Tested here | Use |
|---|---|---|---|
| Volatility curve (VIX9D / VIX, VX front vs second month) | Turbulence expected now vs later; inverted = stress | Context split on every test; as a trade NOT SHOWN (VX carry row 265, rows 246, 629) | Outlook input for the RANGE level (check A) |
| Implied minus realized volatility (VXN or VIX against NQ's own recent range) | The premium paid for insurance | Not tested here; published elsewhere as a 1 to 3 month read | Check A input; on disk today |
| NQ vs ES, NQ vs RTY | Growth vs broad, large vs small: risk appetite | Pairs held for days NOT SHOWN (row 266); first-hour relative strength a LEAN fading by era (378); 20-day leader NOT SHOWN (572) | Outlook input only (described), not a trade |
| Breadth (TICK / TRIN / advance-decline) | How many stocks carry the move | Improves the SIZE forecast a little (405, 407); direction NOT SHOWN (406, 414) | Already in the size forecast |
| Credit spreads (high-yield vs Treasuries), yield curve (2s10s) | Default risk; the cycle | Not tested; daily series not on disk (a small public file, not a multi-GB download; needs the user's OK) | Candidate outlook inputs at the 3-month end |
| NQ front vs next contract (the roll spread) | The financing rate | Not tested; both contracts on disk | Roll-week and quarter-end stress read; low priority |
| Other markets into NQ (yen, bonds, gold, crude, euro) | Cross-asset shocks | Chance level on report days (603); yen NOT CONFIRMED (618) | none |

Pattern so far: spreads say something about HOW BIG and HOW STRESSED, not which way, and relative-value trades do not cover a micro's costs. So they enter as inputs to check A (does adding the volatility curve and implied-minus-realized improve the 21 / 63-session range forecast over ADR20 alone), judged there, and nowhere else until that passes. **Result (row 683): only implied volatility helped, as a lean; the curve and credit spreads did not.**

**How it could hurt, and the guard for each:**
- Seat-by-condition differences are mostly noise at these sample sizes (the 12-15 tests were null). Guard: a seat gets a word other than NEUTRAL only if check C passes for it.
- Benching a seat on a forecast is a new trade-prevention gate (hr-073). Guard: the outlook is information and a planning input first; it gates nothing until its own test on the whole book.
- Regimes arrive as shocks. Guard: the outlook is graded every month against the simplest rule ("the next 3 months look like the last 3") and is dropped if it does not beat it.

**First checks (each registered before it runs):**
- **A.** How well the average daily range of the next 21 and 63 sessions follows from ADR20 + VXN, on NQ / ES / RTY (error band, vs the simple rule).
  - **DONE 2026-12-17 (row 683, looks 1799 / 1800): implied vol = LEAN at 1 month (NQ error 9% lower, Holm 0.45; same sign on ES and RTY), nothing at 3 months; the volatility curve adds nothing; the credit spread adds nothing; the yield curve makes it WORSE. Typical miss about 33% at 1 month, 38% at 3. So the outlook says quiet / normal / wide only roughly, uses recent range + implied vol, and must beat "next = last" forward.**
- **B.** The 50K race re-run with the book in each range third: do pass / fail odds change with the range level? (The one that matters most; it uses the stored trade lists.)
  - **DONE 2026-12-18 (row 685, look 1805): NOT SHOWN.** The book earns about the same per unit of range in QUIET / NORMAL / WIDE (+$62 / +$73 / +$69 a session, placebo p 0.84). Scaling dollars 0.7-1.5x leaves the race at 30-34% pass. The fixed-floor worry (point 3 above) is withdrawn.
- **C.** Does any seat's result differ by range third, beyond a shuffle of the whole scan?
  - **DONE 2026-12-18 (row 686, look 1806): NOT SHOWN for all 6 seats (scan p 0.93).** No seat gets a TAILWIND / HEADWIND word.

## 8. The supply side (the real bottleneck)

- The bench was empty at the last leads map (0 of 79, 12-07; recount when the pipeline count is built) and tonight's five gold / crude ideas were all NOT SHOWN. A machine that retires faster than the search finds leaves an empty book.
- **Pipeline count** on the weekly page: candidates at each stage (idea, proved, paper, Sim1, prop), paper logs due in the next 30 days, and a flag when the paper stage has nothing due within a quarter.
- **Sources, in order:** the user's own reads; dull primary documents (rulebooks, clearing notices, fund prospectuses); published rules (Zarattini / Aziz / Barbon); the port tool for a proven rule on another Lucid market; drift-scan candidates.
- **Replacement rule:** principle 6. An empty slot stays empty until something passes.
- **Portfolio view:** a new seat is judged by what it adds to the book (its own slice of the day), not alone.

## 8b. The miner: continuous and automatic

**The user (2026-12-17):** "I feel like there should be a continuous edge mining component to this. That happens automatically."

**Most of it was built on 2026-12-02 and then left idle.** Design: `scratch/mining_design/opus_design.md` (+ `neon_design.md`). What runs or exists:

| Part | State |
|---|---|
| Nightly scorekeeper over the paper logs, honest to check every night, corrected for how many ideas are running (watch list, row 578) | RUNS: 25 ideas in 2 groups, 0 passed so far, 14 still without data (2026-12-16) |
| Candidate registry with a freeze stamp per idea (`scripts/mining/registry.mjs`, tables `mining_candidates` / `mining_candidate_history`) | Built; holds 3 ideas, all PARKED |
| Gates before any result is read: fires enough, move big enough to pay costs, filter not vacuous (`prescreen_gate.py`) | Built |
| Result gate: no outcome without a logged look, only a verdict comes out (`outcome_gate.py`) | Built |
| Evidence engine (`evidence.py`: e-process, cohort bars with prior weights, CUSUM vs zero) | Built, tested |
| **Generator: something that writes new candidates with no person involved** | **MISSING** |
| **Conveyor: a nightly job that moves a candidate through the gates into a paper log, parks it at its limit and refills the slot** | **MISSING** (each step is run by hand today) |

So the judging half is automatic; the feeding half is not. That is why it stalled.

**The generator (owed).** It writes candidate cards from four grids, each anchored to a reason (who is forced to trade, and when), never free-form pattern search on prices (agreed 12-06 and 12-10):
1. **Proven rule x market x session:** every rule that passed, on every Lucid-approved market on disk, cash hours and overnight apart (the port tool does one in about an hour).
2. **Forced-flow calendar x market:** expiry, month / quarter end, report days, auctions, settlements (the report-day matrix already holds 129 paper cells; same pattern).
3. **Seat x clock x volatility** (the history drift scan, section 7).
4. **New kinds of data only we have been recording:** depth since 2026-06-14, the option-chain recorder since 2026-12-15. Nobody has searched these, so a find there is worth more.

**The conveyor (owed), nightly, no person:** card written -> gates that read no results -> ONE charged history screen on a split (first half finds, second half checks, the whole scan must beat a shuffle of itself) -> the survivors fill free paper slots, rule frozen -> the scorekeeper updates nightly -> PASSED (flag to the user) or PARKED at its limit (slot refilled from the queue). **Never automatic:** a Sim1 seat, a prop seat, any held-back look. Those stay the user's word.

**How it digs is fixed in its own page: `docs/EDGE_MINER_PROTOCOL_20261217.md`** (stage gates, the generator's rules, the causality lint, the history screen, the forward judgment, the miner's tests of itself, the promotion gauntlet).

**The honest limits (from the 12-02 design, still true):**
- New proof comes only from new days. The history can rank candidates; it cannot prove them.
- The more ideas run at once, the higher each one's bar (25 ideas today: a bar of 70 to 180 against 10 for one idea alone). Continuous means a steady conveyor with a fixed number of slots, not thousands of ideas at once. Machine-written candidates get the lowest prior weight; the user's own ideas and published rules the highest.
- A strong edge (about $10 a trade, about 6 trades a day) passes in about 6 months. A small one ($2 to $5) cannot be proven on new days in useful time, and the miner says so.
- Realistic yield: 0 to 2 new rules a year. Its value is that the search never stops and never fools us, not that it finds something every month.
- No new downloads (the user, 12-14): markets and years already on disk only.

## 9. Testing the machine itself (the replay): built before any automatic cut

**Question:** does the machine, switched on, raise the odds of passing and lower the odds of failing, compared with the same book with the machine off?

- **Data:** the 10-year seat trade lists already used for the 50K race (`seat_book_today`, `one_position_rule_book.py` row 579, `prop_book_brk_stack_winners.py` row 651), with the live one-position rule, stacking and `propCushionSizing` as the OFF baseline. In-sample and already opened: the replay tests the machine, it is not evidence for any seat (0 counted tests on seat edges, registered at start per co-023).
- **Windows:** set bounds on the first half of 2016-10..2025-05, score on the second half. **Not 2010-16** (the one-time-look window for several seats; reading it per seat needs the user's word) and not the held-back window after 2025-05-17.
- **Episodes:** rolling 84-trading-day Lucid 50K runs (+$3,000 before -$2,000 end-of-day trailing), plus the 4-month deadline variant.
- **State updates only at trade exit**, in time order (hr-020); the alarms see only what was known then.
- **Worlds (each run in all of them):**
  1. No break, seats at the FRESH shares (the false-cut test).
  2. No break, seats at zero edge from the start (the "it never worked live" world).
  3. One seat drops to zero at a random date.
  4. One seat reverses.
  5. One seat decays over 60 / 120 days.
  6. All NQ seats break together (zero, and reversed).
  7. Results twice as spread out, edge intact (the trap).
  8. The trade moves 2 hours later (the old clock stops paying).
  9. **The real bad stretches in the history, nothing put in** (the honest test; the others only prove the machine against breaks we invented).
- **Measures, ON vs OFF:** pass rate, fail rate, days to pass, false cuts per run, trades and days to catch a break, dollars saved after the break, dollars given up before a false cut is undone, how often a good seat is still paused at the end.
- **The bar (frozen in the replay prereg before the first run):** ON ships only if (a) in world 1 it costs no more than 1.0 point of pass rate (the same margin as row 651), (b) in worlds 4 and 6 it lowers the fail rate by more than the replay's own run-to-run error, (c) in world 7 its false-cut rate is no higher than in world 1 by more than that error, (d) world 9 is not worse than OFF. Anything less: the layer stays report-only.
- **Selftest first** (synthetic lists with a known answer: a machine that never cuts must reproduce the OFF numbers exactly).
- **Two settings, reported apart:** the evaluation (target and deadline: a cut lowers the fail rate and the pass rate together) and a funded account (no target, payouts).

## 10. Blind forward tests and the alarms

- Layer B reads no results. Layers C and D read results of blind seats inside the job and print words only; that is written into each alarm's prereg as a planned harm stop.
- Before any per-seat number is printed for a person, blind types are masked (`blindRegistry`).
- The seat's own read uses its full paper log at fixed size, cut or not (principle 3).

## 11. The machine's own health and the weekly page

- **Heartbeat:** one row per nightly run per layer (ran, rows read, last date covered), a stale-run flag if a layer has not run on a trading day; `job_timings` exit code checked (cv-123).
- **Weekly page** (with the Saturday review, no new tab; cv-110): each seat's word, layer B findings, the book word, pipeline count, heartbeat, decisions waiting on the user.
- Every layer ships with its next-step tree and a failure autopsy entry (co-022).

## 12. Build order

| # | Build | Why this position | Size | Needs from the user |
|---|---|---|---|---|
| 1 | Layer B: fill-rate, same-day parity, silent-seat alarms (report + flag), starting with the four fill gaps and the OOB ORB wiring check. **BUILT 2026-12-17 (v1), see below** | Reacts in days; the only new layer that can matter inside the challenge; reads no results | Small to medium | Nothing |
| 2 | Heartbeat + weekly page. **BUILT 2026-12-17 (v1)** | Cheap; makes 1 visible | Small | Nothing |
| 2b | The miner's generator + conveyor (section 8b): the judging half already runs, so this is the feeding half. **PARTLY BUILT 2026-12-18: lint, conveyor (nightly), monthly self-test (green), grid-1 generator (4 new cards: break and run on ES and RTY at DRY_OK). BLOCKED: 0 free paper slots (decision miner_slot_pool_over_cap_20261218). M3 screen module built (screen_m3.py, synthetic selftest PASS, never run on data). Not built: the per-rule outcome + placebo adapter, golden self-test, grids 2-4** | Supply is the bottleneck; more independent seats is the main lever on the equity curve | Medium | Nothing to build; slot count stays as agreed unless the user changes it |
| 2c | The 1 to 3 month outlook (section 7c): checks A, B, C, then a monthly block on the weekly page. **DONE 2026-12-18: outlook job BUILT (v1, weekly page section E); checks A (row 683), B (row 685, the fixed-floor worry withdrawn) and C (row 686, no seat differs) done** | Shows a wide-range stretch against the fixed $2,000 floor before it arrives; small build on stored data | Small to medium | Nothing |
| 3 | The replay (section 9). **DONE 2026-12-18 (row 687): bar NOT met. In the evaluation the alarm can never act before the race is decided (races end in ~17 sessions, the alarm needs 52-68). Funded: saves only on a real break. No automatic cut** | Nothing automatic is allowed before it | Medium to large | Nothing to build; the result decides the ladder |
| 4 | Layer C book alarm, report only. **BUILT 2026-12-18 (`scripts/edge_machine/book_alarm.py`, nightly, weekly page section F; word only, cuts nothing)** | Bounds come from 3 | Small after 3 | Nothing |
| 5 | The ladder wired behind a flag, OFF. **NOT BUILT: the replay failed its bar (row 687); decision resolved** | Only if 3 passes its bar | Medium (order path: harness tests, cv-115) | **The user's OK** (the pending ladder decision) |
| 6 | Layer D seat alarm, report only. **BUILT 2026-12-18 (`scripts/edge_machine/seat_alarm.py`, nightly, weekly page G): e-process vs a zero-edge seat after costs + a bootstrap bound; every seat THIN so far** | Low power; a note, not a trigger | Small | Nothing |
| 7 | History drift scan on clock + volatility | Feeds the queue; charged looks | Medium | Queue slots (co-024) |
| 8 | Deferred until after the challenge: volume migration tracker, phone status card, other markets (gold, crude, silver, FX get layers A and B only) | Do not help pass the evaluation | | |

During the challenge (to about mid-April 2027) only items 1 to 4 can change anything. Items 5 to 8 pay on a funded account.

## 13. Numbers behind the plan (audited 2026-12-17)

- Real `evidence.cusum_vs_zero`, h 16, edge 0.04 ADR20 a trade, spread 0.5, 400 runs of 2,000 trades: median trades to trip = 148 (edge to zero), 91 (reversed), 67 (reversed twice as hard); a healthy seat trips within 85 trades 5.5% of the time. Hydrogen's 488 to 950 trades was about 3 times too slow; its conclusion stands.
- Same alarm, reference = the raw backtest edge: flagged within 250 trades 34% (live = backtest), 42% (live = 75%), 62% (live = 50%).
- Book fire rate: six MNQ seats, 17 fills in the two weeks from 12-03 (about 1.7 a day; the roster grew inside those two weeks, so the rate now is somewhat higher and the replay measures it per seat). Hydrogen assumed 6 to 10 a day; at 1.7 a day a reversal of the whole book shows in about 2.5 months and a drop to zero in about 4.
- Illustrative dollars: 0.04 ADR20 at ADR20 about 600 pts is about 24 pts, $48 at 1 MNQ; a reversed seat over 91 trades is roughly $4,000.
- Scratch scripts (not kept): `/tmp/claude-1000/s/878808773731/scratchpad/cusum_check.py`, `cusum_haircut.py`. The replay prereg re-derives all of these with its own selftest.

## 14. What changed from v1, and open risks

Changed: replay before any automatic cut; result-based cuts only from the book alarm; seat alarm report-only; the 10-day rule removed; a fast route back; live drift map replaced by a quarterly history scan on two conditions; marked-down and condition-matched reference; fill-rate / parity / silent-seat alarms added and moved first; supply-side pipeline count and replacement rule; heartbeat; evaluation vs funded settings; volume tracker and phone card deferred; no 2010-16 calibration.

Open risks:
1. The replay's trade lists are in-sample, so even its "healthy" world is kinder than live. World 2 (zero edge from the start) and the FRESH shares are the guard; they are estimates.
2. Real edge loss may not look like any injected break. World 9 helps; it is one history.
3. With about 1.7 fills a day, no result-based layer reacts inside one evaluation run. Passing rests on the account rules and on the trades being real.
4. More moving parts means more ways to break. Each layer starts report-only and is switched to act one at a time.
5. Seats without 10 years of history (depth and order-flow seats) cannot be replayed; they get layers A and B only.

Pending on the user: `edge_machine_auto_downsize_ladder_20261217` (now: decide after the replay result, build item 5).

## 15. Build log

**2026-12-17 night, item 1 (layer B) v1 BUILT** (the user: "Ok letsbuild the plan"). `scripts/edge_machine/plumbingWatch.mjs` + nightly runner + `scripts/test_plumbing_watch.mjs` (10 pass, incl. the roll-week replay); nightly step in `run_daily_calibration.sh`; heartbeat row `live_attestations` / `edge_machine_plumbing`; page `reports/edge_machine/plumbing_<date>.txt`.

What the first runs found (12-04..12-17):
- **The "fill gaps" were not fill gaps.** Every MARKET entry since 12-03 filled (24 of 24); limits 16 filled, 2 cancelled (the retest add-on, by design). The gap was fires that never ordered: break and run paused by the user 12-12..12-17 (back on down weeks from the 12-17 restart); noise band before its 12-14 switch-on, then the one-position rule (BUSY); grind-up orders off since 12-12 19:17 (user go, prop-mirror lineup; its roster text still says on: decision `grind_up_roster_text_stale_20261217`).
- **Roll week caught from data alone:** 7 fills on 12-10 / 12-11 went to H27 while the signal was priced on Z26 (the incident handled 12-12..14). Acknowledged, not re-alarmed.
- **Open fault:** the MES vol-control seat prices its trigger and stored stop on the stitched back-adjusted ES series (12-15: 7014 vs ESH27 6987.25). Live risk is right (stop from the fill); stored rows are on the wrong basis. Decision `vol_control_mes_trigger_basis_20261217`.
- **OOB ORB is not broken, it is starved** by its $200 cap: NQ's 30-minute opening range was <= 100 pts on 6 of 144 sessions since June. Decision `oob_orb_starved_by_stop_cap_20261217`.
- Fixed stop caps benched strong open and vol-control close once each on 12-14 (WARN).

Not in v1 (owed): same-day parity against each seat's backtest rule on the day's bars (the replay rules per seat are needed; comes with build item 3); an EXPECTED fire rate per seat so "silent" is judged against its own history, not shown as INFO; MES / MGC / MCL bar contracts (the view holds NQ only; the stop-distance check covers them meanwhile).

**2026-12-17 night, item 2 (weekly page + heartbeat) v1 BUILT.** `scripts/edge_machine/weekly_page.mjs`, nightly step (writes Fridays), page `reports/edge_machine/weekly_<date>.txt`, row `live_attestations` / `edge_machine_weekly`; tests in `scripts/test_plumbing_watch.mjs` (11 pass). First page: 38 roster seats (13 ordering, 5 paper only, 20 silent: most are calendar seats waiting for their dates); 37 paper logs; watch list 12 NOT DECIDED / 13 NO DATA; mining registry 3 PARKED; this week 555 explore looks and 276 new provisional claims across all agents (the search is busy; the miner's rule 1 applies). Not in v1 (owed with layer C): the equity scoreboard of section 1b, which must not leak blind seat results (pooled words only, its own prereg).

### Build item 2c: the range outlook job (v1, 2026-12-18)

- **Code:** `scripts/edge_machine/range_outlook_monthly.py run`, nightly in `run_daily_calibration.sh` after the panel and CBOE IV refresh, before the weekly page.
- **Model:** row 683's M1 (log of the last 20 and 63 sessions' mean range + log implied vol: VXN / VIX / RVX), code reused from `range_outlook_spreads.py`.
- **Fit:** coefficients and the 80% error band (walk-forward log-error 10th / 90th percentiles) are fitted on 2016-09..2025-05-16 only. An assert refuses any fitted target past that date.
- **Monthly freeze:** `reports/edge_machine/outlook/outlook_<YYYY-MM>.json`; `--force` refuses once a month is graded.
- **Grading:** each forecast is graded once its 21 / 63 sessions close, against 'the next h look like the last h'.
- **Drop rule:** after 12 graded NQ one-month forecasts, if the model is not better, the page says so and points to the simple rule.
- **Outputs:**
  - `reports/edge_machine/outlook_latest.json`
  - live_attestations `edge_machine_outlook` (in the weekly heartbeat since 2026-12-18)
  - weekly page section E
- **Gaps:** a missing panel day (RTY 2026-12-03) blanked the strict 20-session mean, so those gaps are filled with a NaN-tolerant mean (cv-134).
- **First freeze (sessions to 2026-12-17):** NQ next month ~642 pts a day (80% band 455-916), WIDE vs the last year but 28% below the last 20 sessions (896). The simple rule says 921. VXN 27 implies calmer days than the last month delivered.
- **Walk-forward error 2016-25:**
  - 1 month: model 0.084 vs simple rule 0.111.
  - 3 months: model 0.106 vs simple rule 0.155.

