// Row 155: POC escape x RESTING depth, tail events (prereg docs/POC_ESCAPE_DEPTH_PREREG_20261124.md, look 507). Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'poc_escape_depth_20261124', sourceFile: 'docs/POC_ESCAPE_DEPTH_PREREG_20261124.md', sourceDate: '2026-11-24', sampleSize: 57 + 41 + 35 + 23 + 82 + 77, rigorStatus: 'day_blocked',
  claimText: 'NOT SHOWN, UNDERPOWERED (MDE 15-65 pts). S = (C - bar POC)/TR_ref x median opposing top-10 resting depth / time-weighted opposing depth during the bar; 97.5/2.5 rolling tail + compaction gate; 94 depth sessions 2026-07-10..2026-11-20 (forward window, look 507). ' +
    'Net per trade: RTH 15m long -5.7 pts (N 57), short +5.9 (N 41); RTH 60m long -9.9 (N 35), short +22.4 (N 23); Globex 60m long +3.6 (N 82), short -5.5 (N 77); no cell near significance, halves flip sign, ex-3-best-days negative in all 6. ' +
    'The book term adds nothing consistent over POC escape alone (S minus S0 CIs all span zero, sign mixed). Executed-volume and bar-start-snapshot variants equally mixed. This is all the depth data; a re-read needs about 60 more depth sessions.',
  status: 'PROVISIONAL', unblockCondition: 'about 60 more depth sessions (nightly depth backup keeps them); then one pre-registered re-read on the new sessions only',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 155 |')) {
  const row = '| 155 | POC ESCAPE x RESTING BOOK DEPTH, TAIL EVENTS (user depth idea with a directional numerator, after Argon critique of row 154; prereg `docs/POC_ESCAPE_DEPTH_PREREG_20261124.md`; look 507; claim `poc_escape_depth_20261124`; time-weighted top-10 depth from the .depth replay) | NOT SHOWN, UNDERPOWERED: 6 cells, N 23-82, MDE 15-65 pts, no cell near significance, signs mixed and unstable across halves; the book term adds nothing consistent over POC escape alone | Whether a thin resting book during a POC escape gives a tradeable direction | Re-read on about 60 NEW depth sessions only (around 2027-02) | Underpowered null cannot retire (co-025) | PARKED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
