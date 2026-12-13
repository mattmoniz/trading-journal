# Prereg (EXPLORE stage): LONG lulls, the break out of them, and whether the book tells the side (register row 442, 2026-12-10)

The user picked this ("2") after row 441. It is modelled on their screenshot (19:33 ET): two long quiet stretches (about 25-30 short Activity bars, price boxed sideways), each followed by a fast move out of the range. Written before any outcome was read.

## Mechanism (who is forced, and when)
In a long lull almost nobody is trading aggressively, so price sits still. When someone finally has to trade (a stop, a scheduled order, a re-hedge), the book is what they hit. While the tape is quiet the resting orders still move: one side quietly thinning means less in the way on that side. So the book should matter most exactly here, when trades are scarce. This is new relative to row 255 (book lean -> direction at any time, a powered null), which never looked inside a quiet compression.

## Events (NQ 500-volume bars, `scripts/tape_state/states.py`)
- **Long lull:** the mean Activity of the last 15 closed bars is at or below 25 (the dotted 25 line). The event is the bar where this first becomes true. The next event cannot come until the mean has gone back above 25.
- **Lull range:** the high and low of those 15 bars.
- **Sessions:** RTH (event bars 09:35-15:30 ET) and Globex (18:00-09:25), reported separately.
- **Nearby settings, all reported:**
  - Window: 10, 15 and 20 bars.
  - Cutoff: 25 and 30.
  - The main cell is 15 bars at 25.

## Q1: is the move after a long lull bigger? (the "tall bars after")
- **Clock windows:** 30 and 60 minutes from the next bar's open, so slow bars do not stretch the window.
- **Measure:** the full high-to-low range traded in the window, in points, minus the same measure from every other bar of the same session on the same day. Per-day differences, day-blocked 90% CI (`block_ci`).
- Activity runs in streaks, so a quiet spell is usually followed by quiet. A bigger-than-normal range after a lull would therefore go against that pull, which is why it is worth seeing.

## Q2: does Book Fuel during the lull tell the break side?
- **Book read over the 15 lull bars:**
  - **Primary:** the sum of the Book Fuel flow bars. Positive means bids were added and/or asks pulled, so the book leans up and the predicted break is up.
  - **Secondary:** the change in (bid size minus ask size) on 10 levels, first lull bar to last.
- **Break side:** within 60 minutes, which comes first: a trade above the lull high, or below the lull low.
- **Scored:**
  - The share of breaks on the predicted side (50% = nothing), with a day-blocked CI.
  - The 60-minute move in the predicted direction, from the next open, in points.
- **Competitor, reported alongside:** the prior 60-minute run's direction (the user's boxes both broke the trend's way).

## What a result means
- **A lean:**
  - Q1: lull minus baseline with t of at least 2 at 60 minutes, the same sign at 30, and on the neighbouring windows.
  - Q2: break-side hit rate with t of at least 2, and the same sign in both halves.
- **The data limit:** these 97 days are the only recorded book days, and all of them are now read, so there is no unread book history left. A Q2 lean is therefore confirmed on NEW days only (a nightly forward log from the depth recordings, judged after 40 new days). A Q1 lean needs no book, so it can get one frozen confirm on unread tick-store days.
- **Nothing:** parked, with the numbers.
- **My odds:** Q1 about 1 in 3 (activity streaks work against it). Q2 about 1 in 5.
