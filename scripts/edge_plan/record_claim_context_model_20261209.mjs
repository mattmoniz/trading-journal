// 2026-12-09: register row 432, the multi-market context model (prereg docs/CONTEXT_MODEL_MULTIMARKET_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'context_model_20261209', sourceFile: 'scripts/edge_plan/context_model.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 432): context model trained on all markets (NQ ES RTY ZN 6E CL GC VX), 64 bars + levels + volatility state + HTF trend + cumulative flow + other markets + clock; +1 ATR vs -1 ATR in 12 bars, 1h / 4h, walk-forward 2017-2020; traded NQ / ES / RTY; LightGBM and sequence net; 12 tests Holm 0.10.',
  unblockCondition: res ? res.next : 'Build context_model.py reusing row 429; one explore look; fold-2020 NQ models enter the tracking tournament as T6 regardless.' });
console.log('claim recorded'); process.exit(0);
