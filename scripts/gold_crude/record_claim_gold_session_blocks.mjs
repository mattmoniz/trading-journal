// Claim at registration (co-023), 2026-12-13: register row 499 (docs/GOLD_SESSION_BLOCKS_PREREG_20261213.md). No signed outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'gold_session_blocks_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/gold_crude/gold_session_blocks.py',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_session_blocks.py run; then update this claim with the result.',
  claimText: 'REGISTERED, NOT RUN (register row 499; frozen prereg docs/GOLD_SESSION_BLOCKS_PREREG_20261213.md). Gold signed drift by time-of-day block on the discovery years 2011-03..2018-12: Asia 18:02 to 03:00 New York, Europe 03:00 to 08:20, pit 08:20 to 13:30, after the pit 13:30 to 16:55, and between the London auctions. Five counted two-sided tests, Holm 0.10. Unsigned: about 2,000 days a block; finds 0.014 to 0.030 ADR20; cost 0.021 ADR20.' });
console.log('claim recorded'); process.exit(0);
