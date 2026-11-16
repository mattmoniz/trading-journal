# Is there edge after scheduled releases? Pre-registration (2026-11-15, user: "is there edge around announcements", "have hydrogen medium run it")

Executed by Gemini Hydrogen (Medium) from scratch/claude_request.md; every number audited by Claude (hr-034) before anything is reported. Register row 115.

**Question.** After a CPI / NFP / FOMC_DECISION release, does NQ's early move continue (FOLLOW) or reverse (FADE), after a 1-point round-trip cost ($2 on MNQ, hr-005)?

**Data.** `price_bars_primary` NQ 1-minute bars; events from `event_calendar` (CPI, NFP 08:30 ET; FOMC_DECISION 14:00 ET). Two periods, reported SEPARATELY and never pooled for the verdict: EXPLORE 2023-03-07..2025-05-16, FORWARD-ERA 2026-06-15..2026-11-13. **The sealed window 2025-05-17..2026-06-14 is never read.** Bars are stamped at their START (cv-118): the release-minute bar covers t0:00-t0:59, so its close is known at t0+1 min.

**Rule (one family, 12 counted cells).** Signal = sign of (close of bar t0+N-1 minus open of bar t0), N in {1, 3, 5} minutes after the release. Entry = open of bar t0+N (earliest causal fill). Exit = open of bar t0+N+H, H in {5, 15, 30, 60} minutes, no stop. FOLLOW return = sign x (exit - entry) - 1.0 pt. FADE return = -sign x (exit - entry) - 1.0 pt. Zero-move events skipped and counted. FOMC extends to H = 60 within the session only.

**Controls (cv-029, cv-094).** (a) random-direction placebo: 5,000 sign shuffles per cell on the same events; (b) same-clock-minute NON-event days (same weekday, 08:30 and 14:00, events excluded) with the identical rule, to separate "post-release" from generic 08:30/14:00 momentum; an effect counts only if it beats both.

**Statistics.** Per cell: N, mean points, median, win %, bootstrap 95% CI over events (one event per day, so day-blocking is automatic), mean in each half of the period (chronological sign stability), mean without the 5 largest absolute moves. Counted tests = the 12 pooled-event cells per direction per period; Holm at 0.10. Splits by event type are descriptive and not counted. Verdict language (hr-008): N < 20 per cell is not decisive.

**Pass.** A cell passes only if: CI above zero in BOTH periods, beats both controls, positive without the 5 largest moves, and the same sign in both halves. Otherwise NOT SHOWN with the MDE printed (co-025: one null never retires the idea).
