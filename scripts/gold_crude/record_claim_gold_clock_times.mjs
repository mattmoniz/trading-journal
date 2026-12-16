// Claim at registration (co-023), 2026-12-13: register row 497 (docs/GOLD_CLOCK_TIMES_PREREG_20261213.md). No signed outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'gold_clock_times_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/gold_crude/gold_clock_times.py',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_clock_times.py run; then update this claim with the result.',
  claimText: 'REGISTERED, NOT RUN (register row 497; frozen prereg docs/GOLD_CLOCK_TIMES_PREREG_20261213.md). Gold (GC 1-minute bars, discovery years 2011-03..2018-12 only) around its written clock times: London auctions 10:30 and 15:00 London time, COMEX settlement 13:30 New York. Nine counted descriptions (drift 30 minutes before, drift 30 minutes after, the 15 minutes after against the 15 minutes before), two control clocks. Unsigned counts: about 2,020 days per clock; cost of one micro gold round trip 3.60 USD = 0.021 ADR20 against a typical 15-minute move of 0.03 to 0.06 ADR20.' });
console.log('claim recorded'); process.exit(0);
