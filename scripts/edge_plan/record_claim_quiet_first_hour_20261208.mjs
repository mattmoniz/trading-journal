// 2026-12-08: row 402, the quiet-first-hour gate on the current trades (look 1097).
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'day_block_bootstrap', status: 'NOT_SHOWN', sourceDate: '2026-12-08', slug: 'quiet_first_hour_20261208', sourceFile: 'scripts/edge_plan/quiet_first_hour_current.py', sampleSize: 3149,
  claimText: 'Look 1097, NQ 2016-10..2025-05-16, quiet first hour = 09:30-10:29 range < 0.85 x prior-20 median (35 pct of days). Break and run entries from 10:30: quiet +11.89 a trade (854) vs other +21.86 (1,485), diff -9.98 (90% -38.8..+17.8, Holm p 0.56; halves -19.4 / -1.1): NOT SHOWN and still profitable on quiet days. Vol-control close: quiet +35.66 (226) vs other +16.45 (584), diff +19.21 (p 0.22, Holm 0.43): the opposite way. The 2026 losses of the retired setups on quiet days (look 1094) do not carry over to the current trades; a quiet-day stand-down would remove profitable history trades.',
  unblockCondition: 'Forward: the context tags already log first-hour size on live breaks; revisit if live trades on quiet days lose over 40+ trades.' });
console.log('claim recorded'); process.exit(0);
