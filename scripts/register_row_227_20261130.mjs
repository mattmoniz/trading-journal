// Row 227: calm grind-up short stand-down + balance-day defended IB edge filter on the combined B0 book (hr-073). Registered at START (co-023), before the counted look. Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'calm_grind_balance_gate_registered_20261130', sourceFile: 'docs/CALM_GRIND_BALANCE_EDGE_GATE_PREREG_20261130.md', sourceDate: '2026-11-30', sampleSize: 0, rigorStatus: 'not_checked',
  claimText: 'REGISTERED, NOTHING READ. User-approved gate test #3 (2026-11-30): G1 = no RTH shorts while a calm NQ grind-up (k >= 2 higher lows, quiet, unbroken) runs on a VIX-trend-down day; G2 = on a BALANCE day after 10:30 no shorts within 0.05 ADR20 above a defended IB low / no longs within 0.05 ADR20 below a defended IB high. Judged on the combined B0 live-like book 2026-07-09..11-27 (DRY: G stands down 116 fires on 33 of 102 days). PASS = delta > 0, both halves >= 0, 80% day-block CI lower bound > 0.',
  status: 'PROVISIONAL', unblockCondition: 'the one counted look (scripts/fire_sim/calm_grind_balance_gate_replay.py) replaces this with the verdict',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 227 |')) {
  const row = '| 227 | NO SHORTS INTO A CALM GRIND-UP + BALANCE-DAY DEFENDED IB EDGE SIDE FILTER (user 2026-11-30 gate test #3, after a balance day with both IB edges defended then a grind up, Sim1 12 of 12 RTH orders short; prereg `docs/CALM_GRIND_BALANCE_EDGE_GATE_PREREG_20261130.md`; family `calm_grind_balance_gate_20261130`; script `scripts/fire_sim/calm_grind_balance_gate_replay.py`) | REGISTERED 2026-11-30, DRY only (116 stand-downs on 33 of 102 days) | Stops the book shorting into a quiet grind-up and fading the wrong side of a defended IB edge on balance days | One counted look on the combined B0 live-like book (hr-073) | PASS -> ask the user for a live go behind its own flag + TRADE_PREVENTION_REGISTER row; NOT PASSED -> park each part with a next step (co-025): G1 forward watch-only log, G2 retest at the 150-trade read | REGISTERED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
