// Row 154: POC-escape ratio (user's range-to-liquidity ratio with a POC-escape numerator), explore run look 506. Prereg docs/POC_ESCAPE_RATIO_PREREG_20261124.md. Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'poc_escape_ratio_20261124', sourceFile: 'docs/POC_ESCAPE_RATIO_PREREG_20261124.md', sourceDate: '2026-11-24', sampleSize: 3618 + 3667 + 9214 + 9132, rigorStatus: 'day_blocked',
  claimText: 'NOT SHOWN, powered. V = POC-escape per executed aggressor volume, 5-minute tick bars with true per-bar POC, rolling 80/20 percentile cutoffs, 15-minute hold, cost 2.0 pts, explore 2023-04-10..2025-05-16, 8 counted tests Holm 0.10 (look 506). ' +
    'Net per trade: RTH long -1.41 pts (N 3618, CI [-2.38,-0.42]), RTH short -1.00 (N 3667), Globex long -1.88 (N 9214), Globex short -2.07 (N 9132); MDE 0.4-1.3 pts, all powered. ' +
    'GROSS before cost: RTH long +0.59, RTH short +1.00, Globex +0.12 / -0.07 pts: a real but tiny RTH lean, about half the 2-point round trip. ' +
    'V minus the ClosePos control is positive in all 4 cells but not significant (p 0.12-0.22); V also edges the open-anchored and delta controls on gross in 3 of 4 cells. Uncounted: RTH net turns slightly positive at 12 bars (60 min).',
  status: 'PROVISIONAL', unblockCondition: 'only as an input to a slower or larger-target setup (gross lean ~1 pt cannot pay 2 pts as a standalone 15-minute trade); a 60-minute horizon or the resting-depth version needs its own prereg',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 154 |')) {
  const row = '| 154 | POC-ESCAPE RATIO (user 2026-11-24: change the numerator of the bid/ask depth ratio to lean a direction, with bar POC; prereg `docs/POC_ESCAPE_RATIO_PREREG_20261124.md`; look 506; claim `poc_escape_ratio_20261124`; tick-built 5-minute bars with true per-bar POC) | NOT SHOWN, POWERED (N 3.6k-9.2k per cell, MDE about 1 pt): net -1.0 to -2.1 pts per trade; gross RTH +0.6 / +1.0 pts, Globex about 0; beats the ClosePos control in all 4 cells but not significantly | Whether escape from the bar POC per unit of aggressor volume gives a direction worth trading | Optional: V as a context input to a slower setup, or a pre-registered 60-minute horizon / resting-depth (Stage 2) read; neither scheduled | One powered null parks; a second powered pre-registered null retires (co-025) | PARKED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
