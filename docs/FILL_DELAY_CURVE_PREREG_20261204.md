# How much of the stat models' direction skill survives a fast entry? Fill-delay curve on the already-scored trades (descriptive). FROZEN 2026-12-04 09:00 ET

Family `stat_fill_delay_20261204`, register row 278. The user (12-04): "Yesdo it", on step 1 of lead A1 in `docs/SECOND_LOOK_REVIEW_20261204.md`.
**Spent data only** (no new window): every trade below was already scored (v2 ES look 665, v3 ES looks 709/710, v3 NQ describe). One look is
logged before any outcome is read; a result here is a LEAD at most and can only license a forward arm (its own prereg), never Sim1.

## 1. Why
The stat models pick direction better than random timing (v2 ES Globex Gate B +0.033 R, p 0.016; v1 SEEN and D-GLX the same sign), but
every money verdict used the STRESS fill (entry 90 s after the decision, 3-4 ticks slippage). At REALISTIC (15 s, 1 tick) v2 ES nets +0.002
R. Resting limit entries were already tested on v3 NQ (J168, look 725) and do WORSE (adverse selection), so the one open lever is entry SPEED:
how fast must a model that fires on its own get in for the skill to clear the cost?

## 2. Method (reuse only, hr-022)
- Fire sets: (P) v2 ES Globex, 1,546 trades 2020-01..2026-11 (`v2_trades_ES_skill.parquet`; the formally passed one, PRIMARY);
  (S1) v3 ES all hours, 4,167 (`v3_trades_ES_skill_full.parquet`); (S2) v3 NQ all hours, 4,150 (`v3_trades_NQ_describe_full.parquet`).
- Each trade re-simulated with `labels_v2.label_session` (the exact label code: W 0.40 x ADR20 symmetric bracket from the fill print,
  120-min time barrier, v2 Globex close / v3 halt caps), only the entry DELAY changed: 2, 5, 15, 30, 60, 90 s after the decision, gross
  (slippage 0, REALISTIC trade-through 1 tick); the trade's own side only.
- Parity first: the 15 s gross with the ORIGINAL REALISTIC cost formula must reproduce the stored R_REALISTIC (max |diff| < 1e-6) in all
  three sets, else STOP.
- Net R at the Lucid cost: fee $1 RT (in the root's points: 0.2 ES / 0.5 NQ) + 1 tick entry + 1 tick exit unless TARGET_HIT, over
  0.40 x the 250-session median ADR20 (the stat model's own convention: cost at today's range).
- Reported per set x delay: n, mean gross R, mean net R, $ per trade (1 MES / 1 MNQ), day-block stationary bootstrap one-sided p(net > 0)
  (mean block 5 days); longs / shorts; by year at 5 s.

## 3. Reading rule (fixed now)
- **ALIVE** (licenses drafting a forward arm with live-speed entries): P net R at 5 s > 0 with bootstrap p <= 0.10, AND S1 and S2 net R at
  5 s both > 0 (point estimates).
- **DEAD** (A1 closed as "the skill is real but no achievable entry speed pays for it"): P net R at 5 s <= 0.
- Otherwise **WEAK** (reported; no forward arm without the user's go).
5 s is the chosen achievable target for a model that fires on its own (bar close -> features -> order); 2 s is reported as a best case,
15 s is today's REALISTIC band, 90 s STRESS's delay.

## 4. Critique (Claude's own)
1. All three sets are spent: the delay curve is descriptive; ALIVE is a lead, never a finding. 2. S2 (NQ) was the development root.
3. Gross at short delays may include bar-close bounce that a real order cannot capture; the 1-tick entry slip is the only allowance.
4. v3 and v2 ES share many nights; they are not independent replications. 5. The cost uses today's ADR (favourable in 2026's wide market).

## 5. Change log
- 09:00 ET: frozen on the user's "Yesdo it" before the script ran.

## 6. Result (post-freeze; nothing above was changed)
- Look 836 (`scratch/stat_model/fill_delay/result.json`): **WEAK** (P positive but p 0.13 > 0.10; S1 negative). Parity at 15 s exact (0.0)
  on all 9,863 trades; every trade re-simulated at every delay.
- **The delay curve is flat: entry speed is not the lever.** Gross R barely moves from 2 s to 90 s (P +0.026 / +0.029 / +0.027 / +0.025 /
  +0.019 / +0.025 at 2 / 5 / 15 / 30 / 60 / 90 s; S1 +0.011..+0.015; S2 +0.007..+0.010). What made STRESS lose was its 3-4 ticks of
  slippage per side, not the 90 s.
- Net at the Lucid cost, 5 s: P (v2 ES Globex) **+0.0095 R, +$1.92 per MES trade** (bootstrap p 0.13), 5 of 7 years positive (2020 -0.042,
  2021 +0.047, 2022 +0.024, 2023 -0.020, 2024 +0.033, 2025 +0.031, 2026 +0.024); S1 (v3 ES) -0.0063 (-$1.87); S2 (v3 NQ) +0.0024 R at today's
  range (-$0.71 per MNQ at each trade's own historical range).
- Sides: P longs +0.038 R, shorts -0.038 R (the money is the long side, which is largely the market's drift even though Gate B's
  skill was measured against same-side random timing); S2 the reverse (shorts +0.009, longs -0.006).
- Plain terms: the stat model's direction skill is real but small; at Lucid's real cost it is about break-even to +$2 a trade on ES Globex,
  about one trade a night, and getting in faster does not help. A1 closes as WEAK: no forward arm without the user's go.
