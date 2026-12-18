# Short at the brightest OFFER wall, 2nd-4th approach, pooled NQ / ES / GC / CL — ONE held-back check — prereg 2026-12-16 20:30 ET

Family `offer_wall_short_pooled_20261216`. Register row 626. Written before any held-back (2026-11-02..12-15) depth day is built or read.
STATUS: PLAN ONLY. The held-back look is spent only on the user's explicit word (OPEN_DECISION offer_wall_short_pooled_spend_20261216), via spendSealedLook.

## Why
In every wall cut of row 624 (A14 time clock, A15 250V) the offer wall -> short side ran ahead of the bid wall -> long side, in NQ, ES and GC (described in Result 6).
The user (2026-12-16) agreed to a written plan for this pooled check instead of an ES-only held-back spend (ES alone: ~63 trades, ~10% power).

## Where it comes from (explore, look 1691 describing looks 1684 / 1686 / 1687 data; A14 time-clock brightness, approach 2-4, bow-away entry)
DIR300 / F5 (5-min points with the side, in units of the next-5-min range forecast), offer wall short vs ordinary-price shorts, per-day excess:
NQ +0.05 (t 1.4, 51/88 days, n 1,014); ES +0.31 (t 1.4, 14/20, n 53); GC +0.10 (t 2.5, 44/67, n 615); CL +0.24 (t 1.4, 11/17, n 40). F-scalp after cost: GC +$1.35 / MGC,
NQ -$2.42 / MNQ (ordinary shorts -$3.86), ES -$6.27 / MES, CL -$4.61 / MCL. Bid wall -> long: no market better than ordinary longs (t -1.1..+0.6).
Selection: the side was picked after seeing it (2 sides x 4 markets x 2 clocks described). CL is included although its walls are few, so the market set is not cherry-picked.

## Power (stated before the spend)
Held-back days with depth: NQ 32, ES 32, GC 20 (GCZ26 / GCG27 front), CL 18 (CLF27, 11-19..12-14). If the explore per-market excesses were the truth, the pooled
day-level t is ~1.7 (P(PASS) ~ 1 in 2); if half of it is real (likely, given the side was picked after seeing it), ~0.85 (P(PASS) ~ 1 in 5).

## Frozen rules
- Data: the held-back window 2026-11-02..12-15 only: NQ / ES largest depth file per date (NQ >= 20 MB, ES >= 100 MB), GC / CL front file per front_{GC,CL}.csv (>= 50 MB).
  Built with flash_lines.py scan, flash_lines_brackets.brackets_day, flash_walls_bright.py A14 brightness (rank 1 within 100 ticks, >= 20x, showings started in the prior 30 min),
  all as of this commit, nothing tuned.
- Population: bow-away entries, approach 2-4, sg == -1 (offer wall -> short), A14 wall. Control: ordinary-price shorts (standout < 1), same approach / entry / exits / days.
- Primary: z = DIR300 / F5. Per market-day: wall mean minus control mean. Per CALENDAR day: the mean over the markets with both that day (NQ and ES share a day's move; this
  keeps one value per day). Mean over days, one-sided t.
- PASS = mean excess > 0, one-sided p <= 0.05, AND pooled offer-wall F-scalp $ (per micro, after cost, summed over markets / N) > ordinary shorts' AND > 0 in at least one market.
  LEAN = mean excess > 0 and p <= 0.10. NOT CONFIRMED otherwise (no paper log, no question about one).
- Described beside the verdict, not counted: each market alone, cash hours vs Globex, VIX9D / VIX, VXN / VIX (OVX / GVZ for CL / GC), relative volume, the bid wall long side.
- A PASS gives a forward watch + a Sim1 question to the user; nothing is wired without their word.
