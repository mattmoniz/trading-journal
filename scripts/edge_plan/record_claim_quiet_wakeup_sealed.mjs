// Sealed result claim, quiet market wakes up (row 284), 2026-12-04, sealed look 842.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'quiet_wakeup_20261204', sampleSize: 92, evPerTrade: -13.67, rigorStatus: 'sealed_contradicted', status: 'NOT_SHOWN', sourceFile: 'scripts/edge_plan/quiet_wakeup.py', sourceDate: '2026-12-04',
  claimText: 'NOT CONFIRMED, PARKED (row 284). The explore LEAD (look 841: bursts out of quiet carry on, RTH +0.086 / +$8.46, Globex +0.128 / +$13.53) was CONTRADICTED on the sealed year 2025-05-17..2026-06-14 (sealed look 842, frozen rule, user go): RTH 67 QUIET wake-ups ride +0.060 [-0.062, +0.188] but -$13.67 per MNQ trade (the 43 no-barrier time exits lost -$37.5 each); Globex 25 at 0.000 (+$0.34); ES similar; QUIET was the worst origin in the sealed year. Not a powered null (SE 0.11 / 0.17).',
  unblockCondition: 'Sealed spent for this family; any new version (CUSUM early detector, surrogate null, warning signs, depth) is judged forward only, on the user word.' });
console.log('claim recorded'); process.exit(0);
