# ES depth walls on downloaded history: explore / held-back split — pre-registration — 2026-12-16 16:54 ET

Family `es_walls_forward_20261216` (rule E check) and `vix_wall_proxy_20261216` (explore). Row 623. Written while the ESZ26 depth download is still running, BEFORE any
ESZ26 / ESU26 depth day is built or read. Seen so far: ESH27 2026-12-14 .. 12-16 only (docs/VIX_WALL_PROXY_EXPLORE_20261216.md, looks 1671/1672).

## Data
The user pulled 180 days of ESZ26 depth from Sierra's servers on 2026-12-16 (ESU26 may follow). Per date the largest file of any ES contract is used (wall_age_map.files_for),
i.e. the front month: ESU26 until the September roll, ESZ26 from about 2026-09-14 to 12-11. A day counts only if its file is >= 100 MB (a real front-month day; back-month
days are 2-45 MB). Bars / volume bars: ESZ26 / ESU26 .scid on disk.

## Split (fixed now)
- EXPLORE: every usable day up to and including 2026-10-30. Free mapping: 5 / 30-min / 250-volume walls (the user's 250V chart; colour settings still to come from the user),
  test number, flashes, size vs neighbours, RTH vs Globex, VIX beside where VX depth exists (from 11-19 only, so not in this half). Any new rule from here is frozen in a dated
  amendment BEFORE the held-back half is touched.
- HELD BACK: usable days 2026-11-02 .. 2026-12-11 (~28 market-days). Not built for outcomes, not read, until one single check is spent with the user's word
  (spendSealedLook). It judges, together, (1) frozen rule E as written 2026-12-16 16:12 (ES 5-min walls, 2nd+ test vs ghost; per-day paired excess, one-sided t;
  CONFIRMED if excess > 0, p <= 0.05 and $/MES > 0 after $4.50) and (2) at most two rules frozen from the explore half. Holm across all rules judged in that one look.
- Rule E's forward judge on new days (>= 20 market-days from 2026-12-17) stays as written; it is a second, separate check.

## Not done
No orders, no paper log. Building the held-back days' walls (no outcomes) is allowed for counts only.
