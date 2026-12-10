# Break-and-run longs through an unfinished high, read on 5-minute and 1-hour bars (register row 437)

**FROZEN 2026-12-10 07:55 ET, before any code exists and before any outcome of this question is read.** Family / claim `unfinished_break_timeframes_20261210`. Script (to be built): `scripts/edge_plan/unfinished_break_timeframes.py`.

## Where this comes from

Row 436 read the footprint on 500-volume bars: break-and-run longs through an unfinished range high +$5.40 a trade (n 183) vs -$0.71 through a finished one (n 910), +$6.11, p 0.155, both halves positive, UNDERPOWERED. The user asked whether it is proven on a 5-minute chart ("Is it not proven at 500 volume, but proven at like five minute chart"), then: "Check it on one hour chart too". Most footprint traders read time charts, and on a longer bar the top price carries more trades, so "unfinished" is more common and the two arms are more even (more power). This is the SAME idea on two more chart scales, so the forking is stated: three scales have now been looked at (500V in row 436 plus the two here).

## Population and trades

Exactly row 436's BRK_UNF population and trades (break-and-run LONGS, ON and IB ranges, cash hours, the research replay's own entries, stops, targets, exits; 2016-10-03..2020-12-31; 1 MNQ, $4 a round trip). Reuse `tilt_unfinished_break.py`'s outcome-free preparation and its outcome code; nothing after 2020-12-31 is read.

## The label on a time chart (causal)

- **Bars:** 5-minute and 60-minute bars built from the tick store, aligned to the clock from the 18:00 ET session open (5m: :00, :05, ...; 60m: 18:00, 19:00, ..., 09:00, 10:00, ...). AMBIG fixed now: clock-hour bars, not RTH-anchored 09:30 bars.
- **The bar that made the high:** the time bar containing the LAST tick at the range-high price inside the range's own span (ON or IB, the replay's definition).
- **UNFINISHED** if, inside that bar, ticks at the range-high price traded on both bid and ask, counting only ticks before the earlier of (the bar's end, the start of the break bar). That is what a live footprint shows at that price before price goes through it, so it is known before entry. Else FINISHED. Threshold-5 variant reported (both sides at least 5 contracts).
- A trade whose range-high price cannot be found in its span's ticks is excluded and counted (must be under 2%, else refused before the look).
- On a 60-minute chart the break often happens inside the same bar that made the high; the "before the break bar" cut handles it.

## Counted tests (2) and verdict

- `UNF_5M`, `UNF_60M`: mean net a trade UNFINISHED minus FINISHED, one-sided (unfinished higher), day-block bootstrap (the repo's `diff_stats`), Holm over the 2 at family alpha 0.10.
- PASS: Holm p < 0.10 AND positive in both halves AND the unfinished arm positive after $4.
- **Forking stated:** the result line also reports Holm over all three scales (adding row 436's 500V p 0.155); a pass that does not survive that three-way Holm is called a LEAN, not shown.
- **Reported, not counted:** ON and IB separately; the threshold-5 label; the unfinished share by year; the mirror shorts (unfinished low); the agreement between the three scales' labels on the same trades.

## Power (printed by the outcome-free `dry` before the look)

Same method as row 436 addendum 1 (2 x stop distance as the per-trade spread). A scale whose detectable difference is above $15 is UNDERPOWERED and its null is not evidence against the idea.

## Next steps (co-022)

- Pass (surviving the three-way Holm): the forward paper flag (row 436 addendum 3) adds that scale's label beside the 500V one; live use only with the user's go.
- Lean or underpowered: the forward flag adds both time-scale labels anyway (free), judged at the same read.
- Powered null on both: the time-chart reading is parked (co-025); the 500V flag continues as frozen.

## Addendum 1 (frozen 2026-12-10 07:59 ET, after the outcome-free dry run, before the look)

Built by Gemini (J285) as `scripts/edge_plan/unfinished_break_timeframes.py`; selftest 10/10 rerun by Claude; replay check equal 1,980. No outcome was read.

- **Dry counts:** 1,108 longs, 1,106 labelled on both scales (2 days with no tick file). Unfinished: 5m 204 (18.4%), 60m 265 (24.0%); threshold-5 8.1% / 13.4%. Detectable difference: 5m $14.04, 60m $13.08: both POWERED.
- **Label agreement with row 436's 500V label on the same trades:** 5m 97.0%, 60m 92.6%, all three 92.0%. Claude's guess in the prereg (about half unfinished on a time chart) was wrong; the time-chart tests mostly re-test the same split, so their results are strongly correlated with row 436's, not independent evidence. The three-scale Holm stays as written (it is conservative under that correlation).
- **Builder's calls accepted:** half-open spans (ON [0, 55800) s, IB [55800, 59400) s) and bars ([b W, (b+1) W)); price match within half a tick; the look is logged as a 2-test look with this row's label; LEAN = passes the 2-way Holm but not the 3-way.

## Addendum 2 (frozen 2026-12-10 08:08 ET, after look 1182, before any 2021-2025 data is read): the ONE held-back confirmation

**The user's go (2026-12-10, after Claude asked to spend the 2021-2025 look on the version written down after row 437):** "OK, that's fine. I'm just looking for deeper confirmation for more real real trades ... but let's proceed with". Web research done just before (no published hit rate; practitioners apply unfinished auctions at SESSION extremes) supports the overnight-high version; it changed nothing below.

- **Window:** 2021-01-01..2025-05-16 (the confirm window; nothing after 2025-05-16 is read; not the sealed year). Never read for this idea before.
- **The one counted test, CONF_ON_5M:** break-and-run LONGS of the OVERNIGHT range only (cell ON_BO; the research replay's own entries, stops, targets and exits; cash hours; 1 MNQ, $4 a round trip). Label = row 437's 5-minute label exactly (clock 5m bars from 18:00 ET; the bar containing the last tick at the overnight-high price inside the ON span; bid and ask both traded at that price before the break bar's start). Statistic: mean net a trade UNFINISHED minus FINISHED, one-sided (unfinished higher), day-block bootstrap (the repo's `diff_stats`).
- **CONFIRMED** only if ALL of: p < 0.05 (one test, no Holm needed); the difference positive in both halves of the window (split at the middle trading day); the unfinished arm's own mean net positive after $4. Otherwise **NOT CONFIRMED**, stating which part failed. (Stricter than the explore bar on purpose: this is the check that keeps us from fooling ourselves.)
- **Power (estimated now, printed again by the outcome-free dry before the look):** explore had 89 unfinished ON longs in 4.2 years with a gap of about +$13; 2021-2025 is 4.4 years, so about 85-95; detectable difference about $20 a trade, so about 1 in 2 to confirm a true +$13, and less if the true gap is smaller. A NOT CONFIRMED is therefore weak evidence against the idea, but it ends the held-back route for it: no second look at 2021-2025 for any variant of this idea.
- **Reported only, never counted:** the 500V and 60m labels on the same trades; opening-range (IB) longs; all break-and-run longs pooled; mirror shorts; by year.
- **Next steps (co-022):** CONFIRMED -> the forward paper flag adds the 5m overnight-high label beside the 500V one, and the user decides on a size tilt or a Sim1 trial (with the row 347 loss-room check). NOT CONFIRMED -> the idea is parked with its record (co-025); the forward flag runs to its own read.
