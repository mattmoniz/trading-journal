# Busy down days: short the last half hour (15:30-16:00 ET). Confirmation prereg FROZEN (2026-12-03 12:49 ET, v2 as drafted 12:45 ET)

Family `busy_down_close_short_20261203`: a confirmation of row 259's post-hoc lead, and the intraday form of the quant toolkit plan's F4
"busy down days". Bucket: PROP (Lucid; intraday, flat by 16:00). Status: FROZEN on the user's go 2026-12-03 12:48 ET ("Yes on freeze"),
after the J215 Hydrogen High critique (FREEZE AFTER EDITS: all 9 edits applied, 2 deviations stated in the change log). At the freeze no
15:30-16:00 return of the fresh windows had been read and no look was logged.
Runner `scripts/edge_plan/busy_down_close_short.py`: selftest 4/4, plus a synthetic end-to-end dry run. Frozen constants:
`scripts/edge_plan/busy_down_constants.json`.

## 1. Why
- Row 259 (frozen, look 811, screen 2016-09..2022) found no survivor. Its REPORTED slice, rule B on BIG days SHORT side, made +$9.70 per
  trade net (n 305, p 0.014). The LONG side made +$2.09 (n 210). B paid in the sell-off years (2018, 2020, 2022).
- In ADR20 units the whole B-on-BIG arm was weaker: p 0.19 against 0.08 in dollars, because 2020 and 2022 at NQ ~12k dominate the dollar
  sum (J215, confirmed from the screen JSON). The B-short slice's true size in era-neutral units is probably smaller than its dollars
  suggest.
- Mechanism (Baltussen, Da, Lammers, Martens 2021): short-gamma option dealers and leveraged ETFs (TQQQ / SQQQ for NQ) trade with the
  day's move near the close, and the push is strongest on volatile days. The user's own read: "downs are fast".
- It is a post-hoc slice, picked from 4 seen (2 arms x 2 sides), so expect it to shrink. Only fresh data can confirm it.

## 2. The rule (as row 259 defined it; nothing re-tuned)
Row 259's code is reused (hr-022): `scripts/edge_plan/intraday_momentum.py` `day_table()`, with new options whose defaults leave
row 259's behavior unchanged (its selftest re-run OK). The options are `stitched_dir`, `max_date`, and `strict` (below).
- Price at T = close of the last bar stamped in [T-5, T-1] (cv-118).
- BUSY: the 09:30-15:29 activity ranks in the top third of the prior 60 eligible sessions (at least 40).
- DOWN: P(15:30) < P(16:00 of the day before).
- TRADE: short 1 MNQ at the open of the first bar in [15:30, 15:32], cover at the open of the first bar in [16:00, 16:02].
- Eligible day (row 259, plus strict, J215 edit 2):
  - all prices exist; not a roll session; the same contract at the prior 16:00, at 15:30, at entry and at exit;
  - at least 300 bars in 09:30..15:29, a 15:59 bar, the stress fills exist;
  - the roll calendar does not flag a thin front.
- BANNED as separate families (J215 edit 6): row 259's other screen slices, B long, G short and G long. They are reported here as
  diagnostics only.

## 3. Data
- One continuous front-month 1-minute series per root, 2010-2026: `scripts/quant/roll_full.py --keep-stitched`, written to
  scratch/quant/roll ONLY (wl-131).
- FIXED 12-03 (J215 edit 1, verified by Claude): the shared roll followed stray prints on non-trading days into the next contract early.
  The cause was weekend prints in 2011-2012, and on Good Friday 2011-04-22 ESU11 printed 6 lots against ESM11's 3. The early switches:
  - NQ: 2011-11-21, 2012-02-20, 2012-05-21;
  - ES: 2011-04-25 (7 weeks early), 2011-11-21, 2012-08-06, 2014-09-01.

  roll_full.py now drops off-schedule bars (Fri 17:00 to Sun 18:00 ET) and CMES non-session bars before the ONE roll (roll.py itself is
  not edited). Every NQ / ES / RTY / 6E roll now falls in its expiry month, and ZN on the 1st. Since 2016 the calendar equals the live
  one except the known start seam, plus 5 dropped non-session dates (2018-12-05, 2021-04-02, 2023-04-07, 2025-01-09, 2026-04-03).
  Writes are atomic (temp folder + os.replace), the output is asserted never to be scratch/stat_model, and the overlap is asserted
  (J215 edit 7).
- Only trade dates up to the window's end are loaded (parquet filter): the sealed year and later dates never enter memory.
- Outcome-blind counts (12:43 ET; eligible / busy / busy-down days):
  | Window | NQ | ES |
  |---|---|---|
  | Confirm (2023-01-03..2025-05-16) | 564 / 202 / **113** | 564 / 189 / 108 |
  | Vault (2010-05-10..2016-09-08, after warm-up) | 1,509 / 490 / **307** | 1,509 / 504 / 316 |

## 4. Windows (fresh for this question; each opened once)
| Window | Dates | Role |
|---|---|---|
| Confirm | 2023-01-03 .. 2025-05-16 | never opened by row 259; the rank / ADR20 warm-up may read late-2022 inputs (an already-read window) |
| Vault | 2010-03-11 .. 2016-09-08 | user's go per use |
| Screen 2016-09..2022 | where the lead came from | NOT in the verdict; reported as the shrinkage benchmark |
| Sealed | 2025-05-17 .. 2026-06-14 | not used |
Futility (J215 edit 3, consistent with the PASS rule): if Confirm's mean x <= 0, STOP: NOT SHOWN, and the vault stays closed. PASS
needs both windows above 0, so the vault would be wasted otherwise.

## 5. Unit, cost and PASS rule (ONE test: Confirm + Vault pooled)
- g = (entry - exit) / ADR20(D): the short's gross move in units of the day's ADR20 (era-neutral: NQ was ~2,000 in 2012, ~25,000 now).
- Cost (J215 edit 4):
  - Confirm uses its actual MNQ cost, 1.0 point / ADR20(D). Lucid MNQ is $1 round trip, plus 1 tick each side, so $2 = 1.0 point.
  - The Vault uses TODAY's hurdle h = 1.0 / 462.4 = 0.00216 ADR20. 462.4 is the median NQ RTH ADR20 over 2026-06-15..2026-12-02
    (118 sessions, post-sealed; the 688.5 in v1 was one elevated 20-day stretch). MNQ did not exist then; the question is whether the
    pattern would pay at today's economics.
  - Era dollars and basis points are reported beside it.
- x = g - cost. PASS requires ALL of:
  1. moving-block bootstrap p(mean x > 0) <= 0.05 (row 259's `block_p`, 20-trade blocks), pooled (~420 trades);
  2. circular-shift placebo (J215 edit 5): the BUSY-DOWN indicator rotated over each window's eligible days (2,000 draws), which keeps
     the count and the clustering. Pooled p <= 0.05, so busy-down days beat shorting the last half hour on random days;
  3. mean x > 0 in BOTH windows (no vault-only pass: a dead modern edge cannot be carried by 2010-2014);
  4. ES: the same rule on ES's own busy-down days, pooled mean gross > 0.
- Reported (J215 edit 6): deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 domain look count. The family joins that domain
  group at the freeze (row 259 lives there).

## 6. Power (J215 synthetic sim, 1,000 reps, regime-switching t(6) clustering, 115 + 310 trades)
| True effect | PASS (full rule) |
|---|---|
| Lead's dollar size (z ~2.2 on 305) | 0.77 |
| Half of that | 0.33 |
| ADR20-calibrated size (z ~1.6, the more realistic) | 0.54 |
| Half of the ADR20 size | 0.18 |
| No effect | 0.02-0.04 (false pass) |

If the leveraged-ETF flow is NQ-specific, the ES condition costs a lot of power (0.81 to 0.46 at full size). Read a NOT SHOWN as "not as
big as it looked".

## 7. Reported, never gating (J215 edits 8, 9)
- BUSY-DOWN minus NOT-BUSY-DOWN (block CI): is it BUSY or DOWN that carries it?
- The other cells: NOT-BUSY DOWN short, BUSY-UP short, BUSY-UP long, ALL-DOWN short.
- STRESS (entry from 15:31 and exit from 16:01, 3 ticks each side).
- House $2 commission.
- By year; basis points per era; era dollars (full-size NQ before 2019-05, MNQ after).
- The screen 2016-2022, marked as the selection sample.
- PROP pass odds (scripts/quant/evaluate.py prop_race):
  - every eligible day, net 0 on non-trade days;
  - net = (g - h) x ADR x $2;
  - dip from the 15:30-15:59 high against the entry (a short);
  - mean_block 5 and 20, sequential replay, and a 450-point ADR sensitivity.

## 8. Next-step tree
- PASS: a forward SHADOW log of the frozen rule (counts only to the user; scored with e-values / CUSUM, validate / evidence). Then a
  check of its overlap with the B0 book (hr-073). A Sim1 / prop trial only through hr-031 + the combined B0 replay + the user's go. Once a
  PROP rule has a real edge, the plan's step 5 (the adverse-move tail gate) becomes worth testing on it.
- NOT SHOWN (futility or pooled): PARKED with the stated detectable size. The sealed year is NOT spent on this slice unless the user asks
  (J215 wanted "retire at once"; co-025 retires only after 2 pre-registered nulls, so it is parked and the sealed year saved: same
  practical effect).

## 9. Change log
- v1 ~12:30 ET: draft.
- v2 12:45 ET, after J215 (scratch/hydrogen_queue_reports/J215.md, FREEZE AFTER EDITS, 9 edits). Claude verified before accepting:
  - the early roll switches (roll calendar: NQ 3 and ES 4 early, a Good Friday case found beyond J215's list);
  - the screen's ADR20-unit p 0.188;
  - that 688.5 was elevated (post-sealed median 462.4).

  Edits:
  1. roll fixed in roll_full.py, with the panel rebuilt (17/17 checks; missing daily marks fell: NQ 5->3, ES 3->2, 6E 7->1, ZN 14->3);
  2. strict eligibility + max_date + stitched_dir in day_table (defaults unchanged);
  3. futility = Confirm mean x <= 0;
  4. h from the post-sealed median; Confirm at its actual cost; bps reported;
  5. circular-shift placebo;
  6. domain group + deflated Sharpe reported + sibling slices banned;
  7. atomic, asserted roll writes;
  8. diagnostics;
  9. prop_race as specified.

  DEVIATIONS (hr-035):
  - (a) no extra 0.003 ADR20 floor on Confirm. "Both windows > 0 at Confirm's actual cost" already stops a vault-only pass; a fixed floor
    would be an unsupported static threshold (hr-003).
  - (b) NOT SHOWN parks rather than retires (co-025), and the sealed year is not spent on it.
- FROZEN 12:49 ET on the user's go ("Yes on freeze"). Added at the freeze (no rule change): `--reuse-look` in the runner (a look logged and
  then crashed before any return was computed stays THE look, as in F1); the family joined nq_es_10y_2016_2025 in
  scripts/quant/domain_groups.json; register row 263.

## 10. Result (post-freeze; nothing above was changed)
- Confirm (look 816, 2026-12-03 12:49 ET): 113 NQ trades, mean x +0.00004 ADR20 (block CI90 -0.032..+0.030, p 0.56), era MNQ -$2.54 per
  trade, win 52%; shift placebo p 0.30 (confirm only); by year 2023 +0.040, 2024 -0.020, 2025 -0.023; ES gross +0.020 (p 0.21); Lucid pass
  odds 0.27-0.28 against the 0.26 zero-edge benchmark. Output scratch/edge_plan/busy_down_confirm.json.
- Futility (mean x <= 0) was missed by a hair, so the vault was allowed on the user's go. Claude recommended stopping: a pass would have
  rested on 2010-2016 with the modern window at ~0 (the case J215's 0.003 floor targeted; deviation (a) above). The user chose to stop
  ("lets stop here"). The vault was NOT opened.
- VERDICT: NOT SHOWN (no edge at today's costs in 2023-2025). PARKED as the 1st null (co-025); the sealed year is not spent. Claim
  busy_down_close_short_20261203 NOT_SHOWN; register row 263.

