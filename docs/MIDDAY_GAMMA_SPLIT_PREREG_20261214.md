# Row 522's midday trade on high dealer-gamma days (register row 526)

**Frozen 2026-12-14 09:27 ET, before any split outcome.** Family / claim `midday_gamma_split_20261214`. Script `scripts/edge_plan/midday_gamma_split.py` (sha256 prefix f9adf5ed164ff671, self-test 3/3). Uses row 522's saved trades (its own rule; hr-022).

## 1. Why

Row 522 (midday, inside the noise band, back toward the open) was NOT SHOWN pooled: gross zero. A pooled null is split by its natural structural variable before it is parked (cv-033). For a pull-back trade that variable is dealer gamma: dealers long gamma hedge by selling rallies and buying dips, a forced pull back; short gamma they push the move along. The split variable is chosen by the mechanism, before any split was seen; row 522's pooled number IS known, so this is a second look at its trades (logged as such).

## 2. Rule

Gamma for day D = the latest SqueezeMetrics GEX dated before D (published after the close; causal), as its percentile rank within the previous 250 values (at least 120). High-gamma sessions: rank >= 2/3. Trades and session results: row 522's files (1 MNQ / 1 MES, a no-trade session = 0).

## 3. Counted

Two one-sided tests, mean net dollars a session on high-gamma sessions, Newey-West, Holm 0.10: NQ, ES. PASS = Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0; LEAN = raw p <= 0.10 with the same two; else NOT SHOWN. Beside: the middle and bottom thirds, top minus bottom.

## 4. Counts and odds

NQ / ES: 887 high-gamma sessions of 2,148 (rank is against the trailing year, and GEX grew over the years); finds 10.22 / 6.13 a session. Cost is 11.25 / 19.67 a day, so the high-gamma days must earn about a full cost more than the pooled trade. Claude's odds before the look: about 15 in 100.

## 5. Next

PASS / LEAN: a gamma-gated midday paper log, then the pass-odds check. NOT SHOWN: row 522 is parked with both readings (null 1).

## 6. RESULT (look 1437, run 2026-12-14 09:27 ET, exit 0): NOT SHOWN on both

High-gamma sessions: NQ -10.73 net a session (n 887, t -3.64; halves -10.75 / -10.70), ES -21.03. Middle third NQ -7.27, bottom -18.13: top minus bottom +7.41 (NQ), +2.73 (ES). The direction is the mechanism's (high gamma pulls back a little more) but about a full day's cost short. Row 522 parked with both readings (null 1).
