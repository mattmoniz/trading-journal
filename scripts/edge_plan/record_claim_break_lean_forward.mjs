// Register row 376 (docs/BREAK_LEAN_VAULT_PREREG_20261207.md section 11), 2026-12-07: the forward check of row 375's 'with the break' lean, pooled.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'break_lean_forward_20261207', sourceFile: 'scripts/edge_plan/break_lean_forward.py',
  claimText: "REGISTERED 2026-12-07, LOGGING (counts only). Forward entries from 2026-12-08 of the 'with the break' lean (rows 366 / 83 from the live watch flag's log, row 369 rebuilt from stitched bars), one entry once; ONE pooled read at 930 entries (about 2.4 years). History: 2016-25 +$18.77 (clear), 2010-16 +$10.48 (not clear). Replaces row 367's 670-test read, withdrawn before any entry was scored.",
  unblockCondition: '930 pooled entries (research board fwd_break_lean flags at 520 logged); then break_lean_forward.py read with a FORWARD look first. A Sim1 slot before then is the user\'s call (Saturday roster review 2026-12-12).' });
console.log('claim recorded'); process.exit(0);
