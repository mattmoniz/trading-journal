# Size up only when ahead: account state, and adding only onto a winning trade (2026-12-17, register row 655; described, 0 counted tests)

**Asked:** the user 12-17, after row 654: 'Maybe you dont increase size if the account is down and the probabilities arent on your side / Or maybe it doesnt fire if the open trade is negative'.

**Book and race:** row 651's Q1 book (live config, one position, stacking off), plain FRESH haircuts; the 50K race exactly as `noise_band_prop.race` (4,000 paths of 63 sessions from 20-session blocks, seed 50013, +$3,000 target, -$2,000 trailing floor), rebuilt here so size can depend on the account; gate: the rebuilt race with no extra size equals `CB.run_race` on BASE, and with the extra always on equals it on BASE + extra.

**Idea 1, account state (the extra contract on, before each session, only when):**
- ALWAYS: every session (row 654's arm).
- UP: the account is above its starting balance.
- CUSHION: the account is within $500 of its high-water mark (at least $1,500 above the trailing floor).
Run for two extras: the noise band's second contract (NB2), and the four with-the-move seats' second contract (FOUR2, row 653's DBL).
Reading: a state rule HELPS if, against ALWAYS, fail drops >= 1.0 point and pass drops <= 0.5 point, or pass rises >= 1.0 point with fail not higher.

**Idea 2, add onto a winning trade (noise band):** a second MNQ at the NEXT half-hour check after the entry, at that check's price, out with the first (same exit, same stop), only:
- P_ANY: always (control: same timing, no filter);
- P0: if the first is ahead at that check;
- P10: if the first is ahead by >= 0.10 of the session's ADR20.
The add-on is haircut like noise band (FRESH 0.19). Reading: P0 / P10 HELP if pass >= BASE + 1.0, fail <= BASE, and pass beats P_ANY by >= 1.0 point. Add-on dollars a trade with a block-bootstrap 90% range printed for each.

Explore, in-sample (2016-10..2025-05); the sealed window is never loaded. Nothing goes live from this; a rule worth having is offered to the user with its risk numbers.
