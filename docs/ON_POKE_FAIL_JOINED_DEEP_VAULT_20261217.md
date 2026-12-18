# One look at 2010-2016: the poke-and-fail when ES pokes too and the NQ poke is deep (2026-12-17, register row 668; ONE counted test on held-back years)

**Asked:** the user 12-17 'Ok do it', to my question 'Do you want me to spend that one look at the 2010-2016 years on the rule: ES also pokes its overnight extreme, and the NQ poke is in the deepest third?'
**Where the idea came from (explore, NQ 2016-09-09..2025-05-16, already read):** row 666 (look 1749) all 1,844 poke-and-fails +$7 a trade, p 0.17; the ES-joined arm +$25 (806). Row 667 (look 1750): poke depth predicted the OPPOSITE of its registered side (deep did better); described inside ES-joined, the deepest third +$84 a trade (269) against the shallow third -$7. This is a hypothesis born from looking, so it gets the untouched years, once.

**The rule, frozen now (written before any 2010-2016 event was built):**
- Events: row 666's trade, unchanged (failed_breaks.py situation S1 with the poke window 09:30-15:00: NQ trades past its overnight high / low (18:00-09:29), a 1-minute close back inside within 30 minutes, enter the next open against the poke, stop one tick past the poke's extreme, target 2x risk, else out at the 15:59 open; risk at least 3% ADR20; first event a session).
- Kept only if BOTH: (a) arm == 'joined' (ES was beyond its own overnight extreme on the same side during the poke, failed_breaks.refusals), and (b) poke depth = (level - (stop + 1 tick)) / ADR20 >= **0.0965** in the long frame.
- 0.0965 ADR20 is the fixed explore cut of the deepest third of the joined pokes (exact 0.096493). It is a FIXED number, not re-ranked on 2010-2016, so the rule is the one that would trade live. (Correction stated now: my message to the user quoted 0.069, which is the deepest-third cut over ALL pokes; the +$84 group the user approved is the joined-only third, cut 0.0965.) Explore curve around it, for the record: cut 0.08 -> +$78 (321), 0.09 -> +$80 (286), 0.0965 -> +$84 (269), 0.11 -> +$89 (222): not a knife edge.
- Window: NQ and ES 2010-03-11..2016-09-08 (screen_lib vault; never opened for this trade: no VAULT / SEALED look in the ledger on pokes or failed breaks).

**Counted test (one):** mean a trade after a cost of 1.5 points at today's ADR20 910 (FB.COST_NOW, the same measure as every explore number above) > 0, one-sided p <= 0.05 (house `screen_lib.summary`, calendar months resampled), AND both halves (split 2013-07-01) above zero. PASS = all three; otherwise NOT CONFIRMED ON 2010-2016.
**Described, not counted:** dollars at today's ADR20 910, the cost at the era's own range (1.5 points / that day's ADR20), target / stop / time shares, long vs short, by year, all joined, all pokes, joined-shallow.
**Power (stated before the look):** from the explore spread, with the vault's event count from the outcome-blind count stage (filled in below before the spend). If the real effect is half of the explore +$84 (selection shrinks a found effect), the test is about a coin flip to pass.
**Before the spend (cv-111, hr-023):** stage `check` (the same code path on explore rows must reproduce the 269 events and +$84 exactly) and stage `count` (2010-2016 events built WITHOUT outcomes: counts only), each its own command.
**Then:** PASS -> a forward paper log (no orders) and the user's word before any Sim1 seat. NOT CONFIRMED -> the joined lead stays a watch line only; the deep cut is dropped.

## Count stage (outcome-blind, filled before the spend)
- Check (look 1751): the vault code path on the explore years reproduces row 667's joined-deep events exactly: 268 at the frozen 0.0965 (the 269th sits at 0.096493), +0.0470 ADR20 after cost, ~+$85.58 a trade.
- Count (look 1752, no outcome computed): 2010-2016 has 1,399 pokes, 572 joined, **171 kept** (halves 89 / 82; 22-29 a year; 88 long / 83 short).
- Power from the explore spread at n 171: the test finds +0.060 ADR20 (~$110 a trade at ADR20 910) 80% of the time. Chance to PASS if the explore effect is the real one: **61%**; if the real effect is half of it: **25%** (the usual shrink for a found effect). Worse than the 'about a coin flip at half' I told the user before the count; reported to the user before the spend.
