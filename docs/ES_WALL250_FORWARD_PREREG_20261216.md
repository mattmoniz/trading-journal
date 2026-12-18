# ES brightest wall on the 250V volume clock, cash hours, 2nd-4th approach — FORWARD watch (no orders) — prereg 2026-12-16 20:28 ET

Family `es_wall250_forward_20261216`. Script `scripts/tape_state/es_wall250_forward.py`. Register row 625. Written BEFORE any ES day after 2026-12-16 is built or read.
NO orders, no Sim1, no paper log of fills: a scored watch only. The Nov 2 - Dec 15 held-back ES days are NOT used (kept for another question).

## Why (the user, 2026-12-16)
"Ok and you also says that es shows nothing at 250v?" then, offered a forward watch or a frozen held-back check, "Which do you think?" -> forward watch ("Sure").

## Where it comes from (explore, look 1687, docs/NQ_FLUSH_WALL_EXPLORE_20261216.md A15 / Result 6; ESZ26 2026-09-14..10-30, 35 days)
A15 WALL250 (brightness = peak lots x contracts traded while showing, showings started within the last 60,000 ES contracts; rank 1 within 100 ticks and >= 20x the median lit
price), A11 bow-away entry at the 2nd-4th approach (approach = retests of the price in the prior 60 min + 1). All sessions: 154 walls, DIR300 +0.65 pts vs ordinary prices +0.01
(t +0.8, 19/32 days); F-scalp -$1.75 vs -$7.24 per MES. Cash hours (69 walls, under the 200 floor, described): F-scalp +$1.91, F-runner +$3.64 per MES; per-trade sd ~$30 / ~$48.
The cash-hours cut was picked after seeing it (one of 3 sessions): expect the forward mean to shrink.

## Power (stated before any forward day)
If the explore cash-hours F-scalp mean (+$1.91, sd $30) were the truth: at 200 trades the expected t is ~0.9 -> P(PASS below) ~ 15%, P(mean > 0) ~ 80%. At the explore rate
(~3.5 wall trades per cash session) 200 trades takes ~57 sessions (~mid-March 2027). The watch can show the sign and the size; it cannot prove a $2 edge on its own.

## Frozen rules
- Data: every ES depth day from 2026-12-17 (the largest ES depth file per date, files >= 100 MB = the front contract; ESH27 from the 12-14 roll, ESM27 after the next),
  complete days only (date < today ET). Built with flash_lines.py scan (A10/A11 rules as of this commit), flash_lines_brackets.brackets_day (A12 forecast, coefficients fitted on
  explore minutes only), flash_walls_vol.bright_at with VWIN ES 60,000 (A15), unchanged.
- Population: bow-away entries (entry_i >= 0), session = rth (09:30-15:50 ET), approach 2-4, WALL250 (vrank == 1 and vx >= 20).
- Primary: F-scalp $ per MES after cost (usd_fs: 1.0 x F5 target / stop, 15 min). Secondary (reported, not judged): F-runner usd_fr, DIR300, fixed bracket.
- Comparison: ordinary prices (standout < 1) at the same session / approach, same entries and exits, same days.
- Judge ONCE when the population reaches 200 trades, or at 2027-06-30 if it has >= 100 (else UNDERPOWERED, judged at 200 whenever reached):
  PASS = mean usd_fs > 0 AND the day-blocked 90% CI (scripts/quant/validate.py block_ci over per-day means) lower bound > 0 AND per-day wall-minus-ordinary mean > 0;
  LEAN = mean usd_fs > 0 and wall-minus-ordinary > 0 (CI includes 0); NOT CONFIRMED otherwise (no paper log, no question about one: the user's 12-16 rule).
  A PASS goes to the user for a Sim1 decision; nothing is wired without their word.
- Interim: counts only (days, trades) nightly; no outcome is printed or read before the judge.
- Context splits (described beside the verdict, not counted): VIX9D / VIX, VXN / VIX, relative volume.
- Related, separate: row 623 rule E (ES walls on the 5-min redraw, wall_any_tf A1, first passage +/-0.75 U, judged at 20 days ~2027-01-20). Different wall definition and
  measure; no shared correction (noted).
