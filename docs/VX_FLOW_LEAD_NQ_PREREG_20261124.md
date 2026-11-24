# VX aggressor-flow ratio as a lead for NQ direction (explore prereg, 2026-11-24)

Family: `vx_flow_lead_nq_20261124`. Script: `scripts/vx_flow/vx_flow_lead_explore.py`.
Origin: user saw the VXZ26 depth heatmap on the 500V chart (2026-11-24) and asked whether the VIX book / ratio can gate NQ.

## Data
- VX front month from Sierra `.scid` tick files (VXN26..VXF27, bid/ask volume per trade), causal forward-only roll (RTH volume cross or CFE expiry cutoff, same rule as `scratch/build_vx_1m_cache_20261119.py`).
- NQ 1-min `price_bars_primary` (bars stamped at START, cv-118). Windows that span an NQ contract change are dropped.
- Explore window: 2026-06-15..2026-11-24. Sealed (untouched, spent once only via `spendSealedLook()`): 2026-01-27..2026-06-14.
- VX depth (`.depth`) exists only for 2026-11-19..24: descriptive only, no test here.

## Signal (no lookahead)
At decision minute t: F_k = (askVol - bidVol) / (askVol + bidVol) of VX front over 1-min bars [t-L-k, t-L-1].
L = 0 (what a real-time CFE feed would give) and L = 15 (the delayed feed the user has now).

## Outcome and controls
NQ forward return close[t-1] -> close[t+h-1], points. Controls: NQ return over the same k window, VX price change over the same k window.
Decision points every 15 min. RTH: 09:45..(16:00 - h). Globex: 18:30..(09:30 - h), excluding 17:00-18:00 (hr-002: both sessions, reported separately).

## Statistic
OLS of forward return on z(F_k) + z(controls); report the F coefficient in NQ points per 1 SD of F. 90% day-block bootstrap CI (2,000). Chronological thirds sign check. Expected sign negative (VX buying -> NQ down); tested two-sided.

## Tests (counted)
Primary: k = 15, h = 30, L in {0, 15}, session in {RTH, Globex} = 4 tests, Holm at 0.10. Secondary (descriptive, counted in the ledger): k = 5, h = 15, same 4 cells. Ledger tests = 8.

## Next-step tree
- L = 0 holds (Holm, thirds agree) and |effect| is a meaningful share of the 2 pt MNQ round trip -> spend the sealed window once; if L = 15 fails there, the CFE real-time subscription becomes a user decision.
- L = 15 holds -> usable with the current feed; sealed confirm, then a SHADOW gate prereg.
- Nothing holds -> park (not retire). Reopen with the VX book ratio once >= 20 sessions of VX depth exist (recording since 2026-11-19; historical depth download can go further back per contract).

## Amendment 1 (2026-11-24, after the first explore run, look 511)
The only Holm-passing cell (k15 h30 L15 RTH, +3.1 pts / SD, POSITIVE sign = VX buying -> NQ up) had an unmatched control: with L = 15 the NQ past-return control covered [t-16, t-1], not the VX window [t-31, t-16]. Confound check (`--ctl2`): add NQ return over the exact VX window and NQ return since the window end. If the effect disappears, it was NQ mean reversion seen through VX. Logged as its own ledger look.

Result of amendment 1 (look 512): the cell survives (+3.10 pts / SD, CI90 [0.98, 5.22], thirds +1.56 / +3.12 / +5.16). Quintiles: top minus bottom +11.0 pts, CI90 [4.4, 18.1]; but the top quintile's 5 best days sum to more than its whole total (day-concentrated), and the 10:00 hour carries most of it. Lag 0, Globex and k5/h15 show nothing.

## Amendment 2 (2026-11-24, frozen BEFORE any sealed data exists on disk)
Sealed confirm = ONE run of exactly this cell: k 15, h 30, L 15, RTH, controls nq_past + vx_chg + nq_vxwin + nq_since (`--ctl2 --window sealed`), window 2026-01-27..2026-06-14. PASS if the coefficient is > 0 with CI90 lower bound > 0 AND top-minus-bottom quintile > 0. Anything else = NOT CONFIRMED (park). Blocked: the front months for that window (VXG26..VXM26) are not on disk; the chain in the script must add them (and their expiry cutoffs) before the spend, then run end-to-end on the explore window first (cv-111).

## Sealed result (look 514, 2026-11-24): NOT CONFIRMED
VXF26..VXM26 downloaded by the user; parity re-run on explore identical (look 513). Frozen cell on 2026-01-27..06-14 (98 days, n 2,319): -0.87 pts / SD, CI90 [-2.71, 0.96], top-minus-bottom quintile -0.99, thirds +1.13 / -1.20 / -2.40. The explore lead flips sign out of sample. Parked (book-ratio test still open, after >= 20 VX depth sessions).
