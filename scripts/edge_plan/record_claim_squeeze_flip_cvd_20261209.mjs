// 2026-12-09: register row 430, Bollinger squeeze / delta flip / CVD divergence on price alone and at levels / setups (prereg docs/SQUEEZE_DELTA_FLIP_CVD_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'squeeze_flip_cvd_20261209', sourceFile: 'scripts/edge_plan/squeeze_flip_cvd.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 430): NQ explore (squeeze 2011-2020, flip / CVD / setups 2016-10..2020): Bollinger-inside-Keltner squeeze breakouts (4h/1h/15m, plain and volume-confirmed), squeeze as a gate on break-and-run / strong open, delta flips (per bar and 20-bar rolling) at level touches and anywhere, CVD divergence at levels and at 60-bar extremes; 1 ATR symmetric exits, $4; 13 tests, Holm 0.10.',
  unblockCondition: res ? res.next : 'Build squeeze_flip_cvd.py reusing rows 428/429 code; one explore look; a pass gets one 2021-01..2025-05-16 look (user go); all parts enter the tracking tournament.' });
console.log('claim recorded'); process.exit(0);
