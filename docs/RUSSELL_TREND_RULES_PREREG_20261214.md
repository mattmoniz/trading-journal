# The two published day-trend rules that passed on NQ, unchanged, on the micro Russell (register row 517)

Status: FROZEN 2026-12-14 06:44 ET, before any signed outcome (section 7).
Family: `russell_trend_rules_20261214`. Script: `scripts/edge_plan/russell_trend_rules.py` (a wrapper; every rule
function is imported from the frozen row 500 / 503 scripts, nothing re-implemented).

## 1. Why

The user (2026-12-13): offer whole setups that work on other markets, not tweaks. Row 509: a seat helps the
50K race only if its money comes on different days from the NQ trend seat. Two published rules passed on NQ
in-sample: the noise-band trend rule (row 500; its held-back look, row 502, did not tell it apart) and the
ATR-band breakout (row 503). Neither was ever run on the Russell (M2K is on the prop list, 0.50 a side).
The S&P was run (row 500: weak). Crude / gold were run (row 510: not shown).

## 2. Rules (unchanged)

- T1 NOISE BAND: `noise_band_momentum.py` section 2 rule (VM 1, 14 sessions, half-hour checks 10:00-15:30,
  stop = band or VWAP, flat at the close), via its `load / features / trades / daily / stats`.
- T2 ATR BAND: `authors_other_rules.py` T3 rule (open +- half the 14-day ATR, quarter-hour checks, out back at
  the open, flat at the close), via its `books`-equivalent calls `NB.load / NB.features / atr_band / session`.
- One M2K, cost = one tick a side + the Lucid fee: 2 x 0.50 + 2 x 0.50 = 2.00 dollars a round trip (`NB.spec('RTY')`).

## 3. Window

Russell sessions 2017-06-08 (its first bar, = its vault date in the panel manifest) .. 2025-05-16, explore
years; `screen_lib.load` refuses anything later. Halves split 2021-01-01 (row 500's). Held-back months
2025-05-17 on: not read (the user's go).

## 4. Counted

Mean net dollars a session (no-trade sessions = 0), one-sided, 2 tests (T1, T2), Holm 0.10. PASS = Holm p <= 0.10,
mean > 0, both halves > 0. LEAN = raw p instead of Holm. Else NOT SHOWN. Exactly row 500's bar.

Beside, counted 0: by year; long vs short; the cost ladder; session-dollar correlation with the NQ noise-band
seat (`scratch/edge_plan/noise_band_momentum/daily_NQ.parquet`) and with the NQ ATR-band (`daily_NQ_BAND`)
on common days; the share of Russell-positive sessions on days the NQ seat lost.

## 5. What each result does

- PASS / LEAN: Leads card + forward paper log the same session; second-method check; then the 50K race
  replay with the NQ seat (row 509's method) to see if it adds pass odds more than fail odds; the held-back
  months are the fresh check (the user's go); no orders without the user's word.
- NOT SHOWN: parked; no variants on these years without a new prereg.

## 6. Limits known before the look

These years are inside the paper's own sample period (on SPY). The NQ pass did not hold on the held-back months
(row 502), so a Russell pass here is the same kind of evidence, not fresh evidence. Russell and NQ move
together on most days; the correlation line says whether any of the money is on different days.

## 7. Freeze record

Frozen 2026-12-14 06:44 ET. Wrapper `scripts/edge_plan/russell_trend_rules.py` (sha256 prefix 41451d41c93d700c), written by Claude; self-test 5/5
(spec, tick, window refusal, module changes limited to the Russell's first day and tick, overlap arithmetic). Unsigned counts: 1,948 sessions
2017-06-28..2025-05-16; noise band 1,942 trades, ATR band 1,196; spread of a session 53 / 62 dollars; finds 2.99 / 3.48 dollars a session at 80% power.

## 8. RESULT (the one look: ledger look 1417, run 2026-12-14 06:45 ET, exit 0)

**Both NOT SHOWN.** One M2K after 2.00 a round trip, 1,948 sessions 2017-06-28..2025-05-16:

| Rule | per session | t | Holm p | halves | trades | deepest fall |
|---|---|---|---|---|---|---|
| T1 noise band | -3.09 | -2.76 | 1.00 | -2.60 / -3.47 | 1,942 | 7,232 |
| T2 ATR band | -1.24 | -0.97 | 1.00 | -0.85 / -1.55 | 1,196 | 4,140 |

Beside: session correlation with the NQ noise-band seat 0.40 / 0.34, with the NQ ATR band 0.34 / 0.46; on days the
NQ seat lost, the Russell seat was positive only 21-25% of the time (mean -14 to -20 dollars): it loses on the same
days, so it could not have helped the race even at break-even.

Autopsy: the Russell's cash session does not carry a break of its own noise band the way NQ does; the trend rule
loses in both halves and the negative t (-2.76) is a reversal tendency, but the reversed trade is worth about
+1.09 a session before a 2.00 cost (gross of the T1 loss), so no direction pays. One pre-registered null each
(MDE about 3 dollars a session); parked, no variants without a new prereg.
