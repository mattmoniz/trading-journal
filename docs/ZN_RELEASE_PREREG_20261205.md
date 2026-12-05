# Does ZN forecast NQ before or after economic releases? (PREREG, row 315)

**Written 2026-12-05 13:06 ET, before any of its outcomes was read.** Family / claim `zn_release_20261205`. Runner
`scripts/edge_plan/zn_release.py`.

**User, 2026-12-05 ~12:55:** "Does ZN do anything to forecast moves before or after economic announcements at the tick level somehow".

## 1. What is tested

Release times 08:30:00 and 10:00:00 ET. ZN is read from its stitched one-minute bars (signals only; ZN is not tradeable on the prop
plan); NQ is traded and scored from every trade (tick store), the same fills as row 314.

- **A release day** (no calendar on file): ZN's volume in the release minute is at least 3 times the median of that same minute over
  the previous 60 sessions. Direction-free. It is known one minute after the release, so the AFTER tests can use it live; for the
  BEFORE tests it is hindsight, so those are also shown on ALL days (the form that could be traded without a calendar).
- **Which way ZN points for NQ** changes with the regime (bonds and stocks moved opposite ways before 2022 and together after). The
  regime sign = the sign of the correlation of ZN and NQ 30-minute moves, 08:00-16:00, over the previous 60 sessions (no trade when
  it is inside +-0.05). ZN's implied side for NQ = ZN's move x that sign.
- **ZN before** = ZN's move from 31 minutes to 1 minute before the release (known 60 s before; entry 10 s before).
  **ZN after** = ZN's move over the release minute (known 60 s after).

**Four counted tests (one-sided, the side named above; screen 2016-09-09..2021-12-31; Holm 0.10 over four; a survivor also needs both
halves positive and the floor below; survivors once on 2022-01-01..2025-05-16 at Holm 0.05):**
- **Z1 BEFORE -> the jump:** release days, ZN-before side, NQ in at market 10 s before, out 5 s after, average fill with the order
  250 ms late. Floor: dollars > 0 per MNQ at ADR 637.9 after 1.0 pt.
- **Z2 BEFORE -> the next 30 minutes:** same side, NQ from 10 s before the release, +-0.10 ADR20, 30 minutes (targets minus stops).
  Floor 0.05.
- **Z3 AFTER -> the next 30 minutes:** release days, ZN-after side, NQ from 60 s after the release, +-0.10 ADR20, 30 minutes. Floor 0.05.
- **Z4 AFTER, when NQ disagrees:** Z3's trades on the days NQ's own first minute went the other way. Floor 0.05.

**Described, not counted:** each test with NQ's OWN move in place of ZN's (does ZN add anything to what NQ already shows); Z1 / Z2 on
all days; 08:30 and 10:00 apart; the two regimes apart; ZN and NQ pre-release moves disagreeing.

## 2. Power and odds, before the read

About 470 release-day events on the screen years and 300 on the later years. A 30-minute ride has a spread near 0.95, so the screen
sees only an effect of about 0.12 or more (a home-run-sized one); a null here is weak for anything smaller. My odds: Z1 about 1 in 6,
Z2 1 in 6, Z3 1 in 5, Z4 1 in 6. Published work found prices drifting the right way in the half hour before some releases, mostly
before 2015; whether that survives, and whether ZN carries it better than NQ itself, is what this reads.

## 3. What follows

- A test confirms -> a registered release-time rule for Sim1 (ZN as a signal only), sized from its own results, with a forward count;
  the tick-level ZN read (seconds, not the minute) is then worth building from the ZN trade files, which are on the machine.
- Nothing survives -> ZN at one-minute resolution adds nothing usable around releases; the seconds-level ZN store is NOT built on this
  evidence (a faster signal than one minute is a speed game a slow order loses, row 314). Parked (co-025).
- Not read: the held-back period, the sealed year, 2010-2016, 14:00 releases, ES.
