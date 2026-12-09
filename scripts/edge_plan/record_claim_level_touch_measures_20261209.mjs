// 2026-12-09: register row 428, do Neon's level-touch measures predict a rejection (prereg docs/LEVEL_TOUCH_MEASURES_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'level_touch_measures_20261209', sourceFile: 'scripts/edge_plan/level_touch_measures.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 428): on every NQ level-touch episode 2016-10..2020-12, do six Neon measures (absorption ratio, acceptance, variance ratio, large-print skew, delta-into z, prior episodes today) predict a 1-ATR rejection beyond controls? Logistic, day-clustered, Holm 0.10, explore only.',
  unblockCondition: res ? res.next : 'Build level_touch_measures.py after the row 427 scan job; one explore look; a pass needs a sealed or forward check before any app use.' });
console.log('claim recorded'); process.exit(0);
