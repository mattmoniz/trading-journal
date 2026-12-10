// 2026-12-09: register row 429, can a sequence model find predictable next-move moments (prereg docs/NEXT_MOVE_SEQUENCE_MODEL_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'next_move_sequence_20261209', sourceFile: 'scripts/edge_plan/next_move_seq.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 429): NQ all hours, 5 timeframes (4h / 1h / 15m / 1m / 500V) x 2 learners (LightGBM, small sequence net) on the last 64 bars: does the top-5%-confidence moment of +1 ATR vs -1 ATR first (12 bars) pay after $4 with honest calibration? Train 2016-10..2019-06, calibrate 2019-H2, explore test 2020; Holm 0.10 over 10.',
  unblockCondition: res ? res.next : 'Build next_move_seq.py (learner A) then the sequence net; one explore look per learner on 2020; a pass gets one 2021-01..2025-05-16 look with the user\'s go.' });
console.log('claim recorded'); process.exit(0);
