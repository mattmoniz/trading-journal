# Pre-registration (EXPLORE; written 2026-11-30 before any outcome is read): the grind up — long at a defended higher low inside a slow up-trend

User, 2026-11-30: "sometimes the market shoots up, but very often ... it grinds, it goes up, and then comes back down a little
bit, and goes back up ... those moments where it kind of gets defended and goes back up ... definitely not as dramatic as
when the market goes down"; "looking at the larger timeframe to see if the market is finding a bottom ... then blasting up";
"monitor defended areas and levels and take it from there". Family `grind_up_20261130`, register row 221. Results go to
OPEN_THREADS, the claim and the register row, not into this file.

## 1. Why a separate, long-only test

Index futures rise in steps with shallow, bought pullbacks and fall fast (negative skew; volatility rises on declines).
The direction models and the held-low test were built mirror-symmetric (a pattern must mean down when flipped), and the
held-low test only took pullbacks that gave back at least half the up-leg, so neither looked at the shallow defended
pullbacks of a grind. Post hoc hints (not findings): D-GLX sealed long calls +0.140 vs short -0.020 risk units (look 650);
held lows +0.26 vs held highs +0.09 (look 647). Long-only is judged against a same-clock long baseline, so a rising
market cannot pass it (the job of the both-directions rule elsewhere).

## 2. Data

NQ 1-minute bars (scratch/msm/minutes/NQ_minutes.parquet), msm EWMA sigma (sigma_sealed.parquet; explore rows identical to
the explore build). EXPLORE 2023-03-07..2025-05-16 (RTH). The sealed year 2025-05-17..2026-06-14 is unspent for this family:
ONE sealed spend (spendSealedLook) only if explore gives a lead, with the code and rule frozen first. No order book (none
before 2026-06-15); the book layer is a later forward step.

## 3. Events (scripts/grind_up/build_events.py; causal; built and counted before any outcome is read)

- Swings: features_dir.Zigzag on 1-minute closes over ALL bars (Globex + RTH, cv-098), reset on a contract change,
  threshold r x U per bar (U = close x sigma x sqrt(60)); r = 0.5 (the grind's steps) and r = 1.5 (the larger timeframe).
- HIGHER-LOW CONFIRMATION (decision time T = the confirming bar's close): the r = 0.5 zigzag confirms a swing low L_new
  above the previous confirmed swing low L_prev AND the 1-minute low (wick) of L_new's bar is above the wick of L_prev's
  bar (strict: price did not trade as low as the last low). k = the number of consecutive such higher lows (k = 1 for the
  first after a lower low).
- QUIET: sigma at T below the median of sigma at the same clock minute over the prior 20 sessions (rolling, hr-003).
- GRIND ENTRY (primary population): k >= 2 AND QUIET AND T in RTH 10:00-15:00.
- Context flags (pre-stated splits): HTF = the r = 1.5 zigzag's last confirmed swing low is above its previous one (the
  larger timeframe is also making higher lows: a bottom put in, turning up); depth = (H - L_new) / (H - L_prev), the
  pullback's share of the prior swing range (shallow < 0.5). Mirror (grind DOWN: k >= 2 lower highs, QUIET, short) is
  built for context only.

## 4. Outcomes (read only after the ledger look)

Long, from the close at T: M_day = (RTH close - close at T) / U_T; M60 = (last close at or before T + 60 min, capped at the RTH
close) / U_T. BASELINE(t) = the mean of the same quantity from clock minute t over ALL explore RTH sessions (same-clock
long drift). EXCESS = M - BASELINE(T's clock minute). USD per entry (1 MNQ, $2 / pt, $2 round trip) on the raw move.

## 5. Tests (one EXPLORE look, tests 1)

PRIMARY: mean EXCESS M_day over GRIND entries > 0 with the 1-day block bootstrap 95 percent CI (5,000 draws, seed 642)
above 0. LEAD iff that holds AND the mean EXCESS is > 0 in both chronological halves AND the raw USD per entry on the
rest-of-day hold is > 0. Reported, not gating: EXCESS M60; k = 1 (first higher low) vs k >= 2; QUIET vs not; HTF yes /
no; shallow vs deep pullbacks; the mirror grind-down shorts; entries per session; top-5-day share. Resolution: stated from
a DRY run (random-walk outcomes at each entry's own remaining-time scale) before the read.

## 6. Next-step tree

- Lead -> freeze the rule and code, ONE sealed spend (sealed year, same statistic and lead rule); a sealed pass -> forward
  watch-only log on live bars plus the order-book layer at the defended pullbacks (2026-06-15+ explore, 11-18+ forward);
  any Sim1 use only through hr-031 and the user's go (hr-073: judged inside B0 with every gate).
- No lead -> parked with the resolution (co-025); the 10-26 larger-timeframe preregs (four-hour defended levels; held
  overnight high + defended multi-week low) stay queued as the next variants.

## 7. Frozen facts before the read (blind build + DRY, 2026-11-30)

- Build (scripts/grind_up/build_events.py, counts only): explore 10:00-15:00 confirmations: 3,191 lows / 3,165 highs over
  560 sessions; strict higher lows 51 percent of lows; GRIND entries (k >= 2, quiet) 377 long / 277 mirror short; sealed
  year 186 long grind entries (not read). Hand check 2024-06-12: lower low (k 0) -> higher low (k 1) -> higher low 14:03
  (k 2, pullback depth 0.35), wicks consistent.
- DRY (random-walk outcomes): 377 entries with the quiet reference (first 20 sessions are warm-up), 232 sessions, 1.6
  entries per grind session; bootstrap SE of the mean excess 0.093 U, so the minimum detectable rest-of-day excess at
  80 percent power is about 0.23 U (U median roughly 40-80 pt in 2023-25).
- Counted-path check built in: the close at T read from the price table must equal the builder's px_T
  (price_check_max_abs reported).
