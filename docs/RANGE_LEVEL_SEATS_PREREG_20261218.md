# Check C of the 1 to 3 month outlook: does any single seat earn differently by range level, beyond a shuffle of the whole scan? Register row 686 (FROZEN 2026-12-18, before any per-seat outcome is read)

Family `range_level_seats_20261218`. Script `scripts/edge_machine/range_level_seats.py`. EXPLORE.

## Why

This is the edge machine plan's section 7c, check C. The outlook may give a seat a word other than NEUTRAL (TAILWIND / HEADWIND) only if that seat really differs by range level. Check B (row 685) found nothing for the whole book. This check asks the same of each seat.

## Seats and data

- **Seats:** the six seats of row 651's Q1 book: noise band (nb), strong open (so), vol-control close (vcc), OOB ORB (oob), gap reversal (gap), down-week break and run (brk).
- **Data:** each seat's trades come from the same `down_week_sizing_race.q1_series()` (hr-022), in today's dollars.
- **Range thirds:** the same as row 685 (`range_level_race.thirds`).

## Test (6 counted tests + 1 scan check)

- **Per seat:** the mean $ per session the seat traded (`ser != 0`), WIDE minus QUIET.
- **Null:** the third labels circularly shifted along the session sequence (1,000 shifts, minimum 126). The SAME shift is used for every seat, so the seats' shared days stay shared.
- **Per-seat p:** two-sided (share of |shifted difference| >= |real|), with Holm across the 6 seats.
- **Scan check:** the largest |t-like| statistic (difference / its pooled SE) across seats vs the same statistic under each shift. Scan p = the share of shifts whose largest is >= the real largest.

## Verdict per seat

- **DIFFERS:** Holm p <= 0.05, the scan p <= 0.05, and both halves (2021-01-01) the same sign.
- **LEAN:** raw p <= 0.05 with both halves the same sign, when the scan check fails.
- **NOT SHOWN:** anything else.

Only a DIFFERS seat may get a TAILWIND / HEADWIND word on the outlook, and that only after its own forward check. Nothing changes on Sim1.

## Power, stated before the run

- Seats trade a few hundred times in 9 years. Each third then holds about 50 to 300 trades of a seat, with a trade SD of about $250 to $400.
- The MDE per seat is about $100 to $150 a trade. Only large regime effects can show.

## Result (look 1806, 2026-12-18): every seat NOT SHOWN; scan check p 0.934

| seat | WIDE − QUIET $/trade | p (Holm) | halves | QUIET / NORMAL / WIDE $/trade (n) |
|---|---|---|---|---|
| nb | +18.9 | 0.755 (1.0) | +77 / −42 | +54 (210) / +88 (173) / +73 (277) |
| so | +7.8 | 0.812 (1.0) | −38 / +54 | +41 (189) / +2 (175) / +49 (257) |
| vcc | −1.7 | 0.930 (1.0) | +34 / −17 | +20 (161) / +25 (141) / +18 (243) |
| oob | −18.8 | 0.836 (1.0) | +17 / +41 | +62 (81) / +26 (91) / +43 (114) |
| gap | +94.1 | 0.317 (1.0) | +182 / +2 | +67 (35) / −35 (35) / +161 (76) |
| brk | −15.9 | 0.741 (1.0) | −171 / +54 | +31 (178) / +130 (149) / +15 (450) |

The second method agreed: a groupby over the same series gave the same means and counts.

**Consequence:** no seat gets a TAILWIND / HEADWIND word. The outlook says only how wide the coming months look and what that does to the race's speed. Checks A, B and C of section 7c are all done.
