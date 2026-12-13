# DeepSeek's calendar leads on the untouched years: expiry-Friday short and Monday long, NQ and ES (register row 484)

**Status: FROZEN 2026-12-13 11:15 ET, before any 2010-2015 result was computed.**

## 1. Why (the user's words)
- 2026-12-13, after the DeepSeek pattern review (claim `deepseek_pattern_review_nq_es_20261213`): "Can you backtest this data as opposed to waiting years?"
- Claude had offered the pre-2016 vault as the independent check, because judging these on new trading days would take about 5 years (expiry Fridays) and 8 years (Mondays). Claude takes this message as the user's go to open the vault for THIS test only.

## 2. Where the leads came from (all on 2016-01-04..2025-05-16, mined)
- DeepSeek made about 350 comparisons on NQ + ES RTH days, so nothing it found survives a multiple-testing adjustment there. Claude re-derived these with independent code.
- **NQ expiry Friday** (third Friday, day 15-21), open to close: -0.141 ADR20 (n 110, t -2.87), negative in 9 of 10 years; other Fridays +0.050.
- **ES expiry Friday:** -0.069 (t -1.40). Not a lead in the mining, so it is DESCRIBED here, not counted.
- **NQ Monday**, open to close: +0.074 ADR20 (n 424, t 2.73), up in 7 of 10 years.
- **ES Monday:** +0.053 (t 2.05).
- **Not tested on the vault:** 2010-2015 has never been used for these questions. Rows 272 and 274 (calendar tests) left the vault closed. The stat book (row 475) used 2010+ only for level-touch and size questions, never day-of-week or expiry direction.

## 3. Mechanism (who is forced to trade)
- **Expiry Friday:** monthly index options expire at the open and the close. Dealers unwind the stock and futures hedges against expiring positions, and pinning pressure fades into the close.
- **Monday:** weekend news and positioning are absorbed overnight, then new-week inflows (retail, 401k, systematic rebalancing) arrive at the cash open.
- Neither is proven. The test asks only whether the pattern exists in years nobody has looked at.

## 4. The trades (frozen)
- **Day table:** the exact function DeepSeek's numbers came from, `scripts/mining/deepseek_pack.py` `day_table()` (hr-022), with its window moved to 2010-01-01..2015-12-31.
  - Sessions with a valid ADR20: 2010-04-09..2015-12-31, 1,381 NQ / 1,386 ES.
  - `open_to_close_adr` = (15:59 bar close - 09:30 bar open) / ADR20.
- **Expiry Friday:** `opex_day` exactly as in the pack: a Friday dated 15-21. When that Friday is a holiday (Good Friday 2014-04-18), the month has no event, the same as in the mining.
  - 68 events per market.
- **Monday:** `dow == 0`. 260 events per market.
- **Trade:** 1 contract, enter at the 09:30 open, exit at the 15:59 close. No stop, no target.
  - Expiry Friday = short.
  - Monday = long.
- **Unit:** the trade's result in ADR20 of its own day, net of TODAY's cost ratio.
  - NQ: 1.5 pts / 628 = 0.00239 ADR20.
  - ES: 0.9 pts / 95 = 0.00947 ADR20.
  - (628 / 95 = the 2026-06-15..12-11 mean ADR20 in points, the pack's recent window.)
  - **Why today's ratio:** in 2010-2015 one round trip was ~4% of NQ's day range (ADR20 ~35-50 pts), against ~0.2% now. Charging the old ratio would test 2010 costs, not whether the pattern pays today.
  - The net at the era's own cost is DESCRIBED.

## 5. The counted tests (3, Holm 0.05, one-sided)
- **T1** NQ expiry-Friday short. **T2** NQ Monday long. **T3** ES Monday long.
- p-value: `scripts/quant/validate.py` `stationary_boot_p` on each trade series (mean > 0). The t-stat is reported beside it.
- **CONFIRMED** (each test separately) needs all three of:
  1. Holm-adjusted p < 0.05;
  2. both halves (2010-04..2012-12 and 2013-01..2015-12) with mean > 0;
  3. the calendar contrast in the right direction: expiry Fridays below other Fridays, or Mondays above Tuesday-Friday, both on the raw open-to-close. This keeps a bull-market drift from passing as a Monday effect.
- **LEAN:** raw p < 0.10 and the right sign in both halves, without the Holm pass. Reported as a lean, not a pass.
- **NOT SHOWN:** anything else.
- **Power** (from the 2016-2025 sd: 0.517 expiry Fridays, 0.557 / 0.533 Mondays; one-sided 5%):

| Test | Power at the mined effect | Power at half of it |
|---|---|---|
| T1 NQ expiry Friday | ~0.71 (~0.53 at Holm's first step) | ~0.30 |
| T2 NQ Monday | ~0.67 | ~0.27 |
| T3 ES Monday | ~0.37 | about 0.15 |

  - A NOT SHOWN therefore cannot rule out a smaller real effect. Mined effects usually shrink (the winner's curse).

## 6. Described beside the tests (never instead of them)
- ES expiry-Friday short (uncounted), each test by year, win share, median, worst day.
- Points and dollars on one micro at today's ADR20 (MNQ $2/pt, MES $5/pt, server/config/instruments.js).
- The all-days mean (the era's drift) and the era-cost net.
- Each test's MDE (80% power) on the vault's own sd.

## 7. Before the vault is read
- **Code check:** the same script runs end-to-end on the already-read years (2016-01-04..2025-05-16). It must reproduce the mined numbers (NQ expiry Friday -0.141 on 110, NQ Monday +0.074 on 424, ES Monday +0.053 on 424) before the vault run. This is logged as its own look with tests = 0.
- **The vault run is ONE look,** logged before any result is computed.

## 8. What happens next (written before the run)
- **CONFIRMED (any test):**
  - register it in the 2027-Q1 mining registry (prior class B: a mechanism, mined, then replicated on untouched years);
  - start a forward paper log (no money);
  - offer the user a Sim1 trial, which runs only on their word.
- **LEAN:** park it with its numbers and offer the paper log only.
- **NOT SHOWN:** parked with its MDE. The MDE will be far above 0.015 ADR20, so this does not count toward retirement (co-025). No registry entry.
- **Either way:** the claim is recorded, and register row 484 gets the result and the next step.
