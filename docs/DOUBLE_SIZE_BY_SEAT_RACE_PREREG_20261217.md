# Double size on ONE seat / time slot at a time: 50K race (2026-12-17, register row 654; described, 0 counted tests)

**Asked:** the user 12-17 'Wonder if doubling size helps for certain setups or certain times of days', after row 653 (doubling the four with-the-move seats every week lifted the race 31.9 -> 34.9% pass).

**Book:** row 651's Q1 book (live config: five seats + down-week break and run, one position, stacking off), row 653's own build; race `CB.run_race` with plain FRESH shares (nb 0.19, so 0, vcc / oob / gap / brk 0.25). Sizing never changes which trades are taken.

**Arms:** BASE; 2 MNQ on exactly one of: `gap` (09:30-10:00), `so` (strong open, ~10:00), `oob` (opening-range breakout, morning), `brk` (break and run, down weeks), `nb_am` (noise band trades entered before 12:00), `nb_pm` (noise band entered 12:00 or later), `vcc` (close rule, 15:50); plus `nb` (all noise band).

**Variance control per arm:** the same arm with that seat's edge fully removed (FRESH share 0 for the doubled seat): what doubling does through swing alone. Strong open's FRESH share is already 0, so its arm IS a variance-only arm.

**Frozen reading (described, in-sample):** an arm is WORTH OFFERING if pass >= BASE + 1.0 point, fail <= BASE, AND it beats its own variance-only control by >= 1.0 point of pass. Report the worst session and the worst 20-session fall for every arm. No arm goes live from this; anything worth offering gets its own forward check and the user's word on risk.
