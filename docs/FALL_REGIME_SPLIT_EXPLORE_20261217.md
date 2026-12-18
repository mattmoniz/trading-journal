# After a big overnight fall: does a regime read at 09:29 tell "keeps falling" from "bounces"? — EXPLORE map, written 2026-12-17 08:13 ET before any outcome

Family `fall_regime_split_20261217`. Script `scripts/edge_plan/fall_regime_split.py`. Register row 629.

## Why (the user, 2026-12-17)
After rows 627 / 628: since July the live book's cash-session shorts after a big overnight fall made +$252 a day (35 days; 5 days = 75% of it; mostly Oct-Dec while NQ fell),
while over 2016-2025 big overnight falls BOUNCED (cash session up 59%). "So can we how can we turn this lean into a proper edge".
The two windows disagree in sign, so a fixed rule cannot work; an edge needs a reading, known at the open, that says which kind of stretch it is.

## Mechanism to test (named before the data)
Falls continue when sellers are forced (stress: short-dated implied vol above 30-day, i.e. VIX9D / VIX >= 1; or a market already in a downtrend, where de-risking and
vol-targeted funds keep selling). Falls bounce in calm up-trending markets (dip buyers, dealers long gamma).

## Data and windows
NQ stitched 1-min bars, sessions 2016-10-07..2025-12-31 (EXPLORE). Held back, untouched: 2010-2015 (pre-stitch panel bars) and 2026 (the window that produced the idea).
Same session table and readings as row 627 (`globex_shorts_day_direction.sessions`): ON = (09:29 close - 18:00 open) / ADR20; R1 = 09:30 -> 16:00; R2 = 10:00 -> 16:00 (after the
gap-reversal half hour). Big fall = ON in this window's bottom 20%; big rise = top 20% (mirror).

## Regime readings at 09:29 (all from closes BEFORE the session)
A. VIX9D / VIX prior close >= 1.0 (stress) vs < 1.0.
B. NQ prior cash close below its 50-session average of cash closes (downtrend) vs above.
C. NQ prior 20-session cash-close change < 0 vs >= 0.

## Map and bar
Per reading: big-fall days in each regime -> R1, R2 (ADR20 and points at 638 ADR), share down, t over days, both halves of the window. The mirror on big-rise days.
A reading is a CANDIDATE only if, on big-fall days, one regime's R2 < 0 with t <= -2 and >= 55% down, the other regime's R2 >= 0, the difference holds in both halves, and the
mirror does not contradict it. A candidate then becomes one concrete trade (10:00 short on big-fall + stress days, stop / target from the next-minutes forecast), tested on this
window, then ONE frozen check on 2010-2015 (the user's word, spendSealedLook), then a forward watch, then Sim1 only on the user's word.

## Result (2026-12-17 08:14 ET, look 1700; 2,291 sessions 2016-10-07..2025-12-31; 459 big falls ON <= -0.23 ADR20)
- No regime makes a big fall keep going: in EVERY split the cash session after a big fall leans UP and is down <= 47% of the time.
  A stress (VIX9D/VIX >= 1, 123): R2 +0.036 (+23 pts), down 47%; calm (336): +0.052, down 38%.
  B below the 50-day average (143): R2 +0.082 (+52 pts, t 1.7), down 43%; above (308): +0.021, down 41%.
  C 20-day change < 0 (174): R2 +0.071 (+45 pts), down 44%; >= 0 (282): +0.030, down 39%.
  The bounce is if anything BIGGER in downtrends (B, C). Mirror (big rises): nothing in any regime (|t| <= 0.7), halves flip.
VERDICT: no candidate (none meets the bar). Over 2016-2025 no causal regime read turns "a big overnight fall" into "the cash session keeps falling". The live Jul-Dec 2026 short lean
is most likely this autumn's falling market (5 days = 75% of it), not a rule. Held-back 2010-2015 and 2026 untouched. CORRECTION 12-17 09:02: this map ran to 2025-12-31 and so read 154 sessions of the SEALED window 2025-05-17..2026-06-14 (27 big falls) by mistake, logged as EXPLORE (look 1700); A1's sell-off cell had 0 sealed sessions. Row 630 (docs/SELLOFF_BIG_FALL_LONG_VAULT_PREREG_20261217.md) reads none.

## Amendment A1 (08:15 ET, before any outcome under it; the user: "I think it pays in most stretches like this")
B / C catch ordinary pullbacks. The user's "stretches like this" = real sell-offs. Added reading D: NQ's prior cash close >= 10% below its highest prior cash close of the last
252 sessions (drawdown, causal; chained roll-free index as B / C); also D15 (>= 15%) described. Per-stretch listing (described): every run of consecutive D days (gaps <= 5
sessions merged) with its big-fall days' R2 and down share. Same bar as above for D; the stretch list is a picture, not a verdict.

## Result A1 (08:15 ET, look 1701): real sell-off stretches
- NQ >= 10% below its 1-year high (22% of sessions; 107 big-fall days): cash session 10:00-16:00 R2 +0.139 ADR20 (+88 pts at 638), t +2.9, down only 37%; both halves up (+0.348 / +0.110).
  Not in a sell-off (321): +0.003. >= 15% below (75): +0.116 (+74 pts), t 2.1, down 40%.
- Every stretch since 2016, big-fall days' R2: 2018-11..2019-02 +163 pts (10 days, down 20%); 2020-02..04 +79 (6, down 67%: mean carried by big up days); 2020-09 +149 (2);
  2022-01..2023-04 +60 (83, down 43%); 2025-03..05 +27 (13, down 38%).
- Big rises in a sell-off: nothing (t 0.3 / -0.7).
VERDICT on the user's idea (falls keep going in stretches like this): NOT SHOWN, the opposite holds in every past stretch. Described CANDIDATE, the reverse side: a LONG from 10:00 after a
big overnight fall while NQ is >= 10% below its 1-year high (t 2.9 on explore; ~12 days a year; picked among ~10 readings x 2 sides, so it needs its own frozen check).
The 2026 Oct-Dec stretch (where the live book's shorts paid on big-fall days) is held back and points the other way: the check must include it.

## Row 630 outcome (2026-12-17 09:02 ET)
The frozen check of the A1 long (docs/SELLOFF_BIG_FALL_LONG_VAULT_PREREG_20261217.md): vault 2010-2016 TOO FEW (9 days, +0.22 ADR20, 5 of 9 up); 2026 Nov-Dec (described, not
blind) 8 days, 7 down, -2,363 pts. NOT CONFIRMED, parked, no paper log.
