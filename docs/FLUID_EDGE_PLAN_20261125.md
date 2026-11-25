# Fluid, trader-like on/off plan (2026-11-25)

Source: user feedback 2026-11-25 (verbatim in scripts/hydrogen_queue/job_J78_debrief_fluid_edge.md) + Hydrogen High debrief J78 (scratch/hydrogen_queue_reports/J78.md), Claude agrees. User decisions (AskUserQuestion, 2026-11-25):
- Daily profit lock style: TRAILING GIVEBACK (once realized session P&L passes a data-derived trigger, lock ~60-70% of the peak; stop new entries if it falls below).
- Lock amounts: DATA-DERIVED (e.g. trailing-60-session P75 of positive session P&L), recalculated, no fixed literal (hr-003).
- Come-and-go switch: AUTOMATIC on Sim1 (bench after 20 bad live fills, CI80 upper < 0; return after >= 10 trading days + 30 good SHADOW fires on the fire_sim LIVE band, shrunk mean > 0 and CI80 lower > 0); real / evaluation accounts always need the user's go. Unit = setup family / bet class; A30 streams and ODTE_ORB excluded until their reads.
- Morning readout: YES ('Calm / Normal / Wide-range day expected' from prior-close VIX1D / VIX, display only).

## Build order (J78 section 4)
1. Offline fire_sim test of the user's intraday habits (setup stop after K = 2 / 3 losses; failed-level lock after 2 losses with paid-level preference; daily-reset loss limit + trailing-giveback profit lock; VIX1D / VIX top-tercile K 3 -> 2), vs always-on and random-skip; explore only (prereg to write: docs/INTRADAY_BRAKES_PREREG_20261125.md).
2. Wire the brakes that cut drawdown without hurting net $ on Sim1 (+ dllGate.js session-day / open-risk fix), hr-031 three phases, user go.
3. Come-and-go Sim1 rotation + 'working now / not now' board + 3-arm forward scoreboard (switched vs always-on vs random-bench, 60 trading days, counts only until the read).
4. Morning range readout card (uses the 08:45 CBOE ingest built for ODTE_ORB).

## Reporting rules (from now on)
Every result: one bucket (WORKS / DOESN'T WORK (ENOUGH DATA) / CAN'T TELL YET with the date it can be told) + a 'working now / not now / paused' status + one next action; no mid-run P&L on running forward tests; results only after the check.
