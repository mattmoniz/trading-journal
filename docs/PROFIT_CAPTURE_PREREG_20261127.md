# Profit capture: (A) day lock on slow days, (B) per-trade lock for long-hold setups: prereg DRAFT (2026-11-27)

Status: **DRAFT, awaiting Hydrogen High design critique (J137).** Families `slow_day_lock_20261127` (A, register row 206) and `long_hold_profit_lock_20261127` (B, row 207). Look 588 = the descriptive OVN peak-vs-final read that motivated B (below); no other outcome read.

## The user's ideas (2026-11-27, verbatim intent)
A: "when we somehow get to a high PNL level, like we did today in Sim ... over $1000 PNL in Sim shadow, should we just close up the account on that day when it's a slow day like a holiday day or just a slow day in general ... we're probably not gonna do much better than this today, let's close it out."
B: "the overnight order flow setups ... get to huge PNL and then ... price comes back around ... Is there a way to take profit on a trade that is destined for longer, but in reality, once it's up $2000, it's probably not gonna go much further even though we have a 12-hour time limit ... once statistically the profits as good as it's gonna get, we just close it out." And: "a few times with overnight order flow, it makes huge gain, over $1500 to $2000, and then walks its way back, and that's kind of annoying."

## What is already known (cite, do not re-test)
- Trailing-giveback DAY profit lock applied EVERY day: DOESN'T WORK, hurt in both halves (row 175, claim `intraday_brakes_20261125`).
- Afternoon giveback after a good morning: NOT SHOWN, underpowered (row 95); one-position lens a lead.
- VIX1D / VIX top tercile at the prior close -> bigger NQ day (CONFIRMED, claim `iv_0dte_vix1d_nq_20261124`); so the bottom tercile marks smaller days (the 'slow day' handle, causal at the open).
- Per-trade: J113 (reports/time_in_trade_2026-11-26.md) Globex B0 trades already >= +0.5R open at the 15-min landmark: hold minus close-now = -$53/trade (N 27, CI80 [-76, -32], thirds same sign); RTH not. Exits overall are not the edge (flip, time exits, 0/14 landmark rules), so B must beat placebos, not just look good.
- Descriptive (look 588): OVERNIGHT_ORDERFLOW closed rows 07-09..11-26 N=16 total -$695; 5 reached >= +$1,000 MFE (mean peak +$2,132, mean final +$916; two went +$1,800 -> -$802 and +$1,888 -> -$279). N=5 cannot set a level (cv-022: a level chosen from the same trades' own MFE is a tautology).

## A: slow-day day lock (trade-prevention family, hr-073)
- Slow day, causal at decision time, defined before outcomes: (a) prior-close VIX1D/VIX in its bottom tercile of the trailing 60 sessions (same pct machinery as the ODTE flag), (b) market-calendar holiday / half-day / the session before or after one (server/services/marketCalendar.js), (c) sensitivity: the day's range so far below its trailing time-of-day median. Primary = (a) OR (b).
- Trigger: realized (closed) B0 session P&L reaches a data-derived trigger (trailing distribution of B0 daily peaks, hr-003; candidates frozen before the run), then STOP NEW ENTRIES for the session (open trades run to their own exits) - and a second arm that also flattens open trades.
- Compare on the combined B0 replay (all live gates in place): slow-day lock vs no lock vs the same lock on all days (the known failure) vs random-time stops on slow days (same count). Report P&L, drawdown, prop pass-race (scripts/lib/pass_race.py), trades removed and their overlap with other gates (DLL, off-for-the-day, switch).

## B: per-trade profit lock for long-hold setups
- Population: setups whose designed hold is long (OVERNIGHT_ORDERFLOW_*, other Globex holds >= 60 min, timeout-exited trades), on fire_sim history (J119 reconstructed 65 qualifying OVN nights for OVN; B0 2026-07-09..11-25 for the rest), never the sealed window.
- History size (user 2026-11-27: 'there might be more than that'): the J119 non-sealed reconstruction has only N=17 qualifying nights in 2023-03..2025-05 vs N=48 in 2026-06..11, although NQ order-flow (ask/bid volume) exists from 2022-12-14 (740 days pre-seal). Likely cause: the qualifying gate counts FIXED 65-pt rotation legs (about 0.5% of price in 2023 vs 0.25% now), so far fewer older nights qualify (hr-003). Add a SECONDARY population: the same rule with the leg size scaled to price (65 pt at the current level = 0.25%; or ATR-scaled, per docs/ROTATION_GATE_SCALE_REGIME_PREREG_20261020.md if it already defines one), reported separately from the live-identical primary. The sealed window 2025-05-17..2026-06-14 stays unread.
- Rules (levels from a DIFFERENT population or from R multiples of the trade's own planned risk, never from this population's MFE, cv-022): (B1) once open profit >= k x planned risk, move the stop to lock f of the peak (trailing giveback; floor-preserving, cv-035); (B2) close at the J113-style landmark when >= +0.5R (Globex). k, f from a small frozen grid with a resolution floor (hr-044).
- Controls: hold as designed; random-time exit with the same count (J112: shortening holds on a losing book wins by itself); entry-price-only arm (hr-042); a placebo with randomized direction (cv-029, asymmetric long-horizon exits).
- Combined B0 replay with cascades (hr-073), AMT_TELL exempt, cv-030 market fills on a triggered stop.

## Next-step tree
A passes -> shadow flag on Sim1 (logs the would-stop time daily), forward read at 20 slow days, user go before it acts. A fails -> park (co-025); the every-day version stays dead.
B passes on history -> shadow tag on live long-hold trades, forward read at 30 tagged trades; live only with the user's go after the combined replay. B fails -> state the MDE; park.
