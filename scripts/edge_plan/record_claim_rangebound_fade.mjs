// Claim at registration (co-023), 2026-12-06: register row 357 (docs/RANGEBOUND_FADE_PREREG_20261206.md). No outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-06', slug: 'rangebound_fade_20261206', sourceFile: 'scripts/edge_plan/rangebound_fade.py',
  claimText: 'REGISTERED, NOT RUN (register row 357). User 2026-12-06: "What about if its breaking out or not? Does it help knowing if its rangebound". Fade a fresh test of the cash session high or low (stop a quarter of the range beyond, target the middle of the range, out after 120 minutes) and sort by the Brk reading made 30 to 90 minutes before. NQ 2019-12-16..2025-05-16, EXPLORE, tests 2, Holm: T1 fades in the most rangebound third above zero; T2 that third minus the break-likely third. Odds stated before the run: T1 SHOWN about 1 in 10.',
  unblockCondition: 'Run the look after the self-test and the counts-only step; write the result into the prereg.' });
console.log('claim recorded'); process.exit(0);
