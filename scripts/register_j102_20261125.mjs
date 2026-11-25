// Register J102 (rows 185 and 186) and recordClaim for both EXPLORE stop tests (looks 552, 553).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';

const cA = await recordClaim({
  slug: 'ovn_orderflow_200pt_stop_20261125',
  sourceFile: 'docs/OVN_ORDERFLOW_200PT_STOP_PREREG_20261125.md',
  sourceDate: '2026-11-25',
  sampleSize: 64,
  winRate: 42.2,
  evPerTrade: 107.52,
  rigorStatus: 'day_blocked',
  status: 'PROVISIONAL',
  claimText: 'EXPLORE (look 552, non-sealed 2023-03-01..2025-05-16 + 2026-06-15..2026-11-24, N=64, 1 MNQ $2/pt $2 RT comm, exit 14:30 ET): ' +
    '200-pt ($400) stop vs calibrated 400-pt ($800) stop. 400pt: net +$12,564 (+$196.31/tr, WR 53.1%, worst -$802, maxDD $2,035.50, stopped 17.2%, H1 +$217.53/H2 +$175.09). ' +
    '200pt: net +$6,881 (+$107.52/tr, WR 42.2%, worst -$402, maxDD $2,082.50, stopped 50.0%, H1 +$126.80/H2 +$88.23). ' +
    'Diff (200pt - 400pt): -$88.80/tr (-$5,683 net), day-block CI90 [-$194.92, +$8.66], H1 -$90.73 / H2 -$86.86. ' +
    'Verdict: CAN\'T TELL YET (CI90 barely crosses 0; leans DOESN\'T WORK — cuts net nearly in half across both halves without reducing max DD).',
});
console.log('claim A:', cA);

const cB = await recordClaim({
  slug: 'odte_orb_wide_stop_20261125',
  sourceFile: 'docs/ODTE_ORB_WIDE_STOP_PREREG_20261125.md',
  sourceDate: '2026-11-25',
  sampleSize: 221,
  winRate: 40.7,
  evPerTrade: -19.61,
  rigorStatus: 'day_blocked',
  status: 'PROVISIONAL',
  claimText: 'EXPLORE (look 553, non-sealed 2023-03-01..2025-05-16 + 2026-06-15..2026-11-24, N=221 flagged days, 1 MNQ $2/pt $2 RT comm, $500 daily cap, max 2 tries): ' +
    'V0 Designed (other side of OR): 190d traded, 63 cap skips, 230 tr, net +$1,485 (+$6.46/tr, +$6.72/day, worst -$494.50, maxDD $3,468, H1 -$8.13/H2 +$21.44). ' +
    'V1 OR Midpoint: 214d traded, 19 cap skips, 332 tr, net -$4,333 (-$13.05/tr, -$19.61/day, maxDD $6,384, H1 -$5.36/H2 -$33.73); V1-V0 -$26.33/day CI90 [-$55.11, +$0.96]. ' +
    'V2 ATR-half (0.5*20d median RTH range): 217d traded, 45 cap skips, 270 tr, net -$5,409.38 (-$20.03/tr, -$24.48/day, maxDD $7,062, H1 -$21.39/H2 -$27.54); V2-V0 -$31.20/day CI90 [-$56.25, -$6.95]. ' +
    'Verdict: DOESN\'T WORK — tighter stops lose money and double max DD; keep live forward test frozen as designed.',
});
console.log('claim B:', cB);

const p = 'docs/IMPROVEMENT_REGISTER_20261104.md';
let t = readFileSync(p, 'utf8');
const row185 = '| 185 | OVERNIGHT_ORDERFLOW_*: 200-PT ($400) VS CALIBRATED 400-PT ($800) STOP (user asked for $400 max loss; prereg `docs/OVN_ORDERFLOW_200PT_STOP_PREREG_20261125.md`; look 552; claim `ovn_orderflow_200pt_stop_20261125`; script `scripts/test_ovn_orderflow_200pt_stop.mjs`; Hydrogen J102) | EXPLORE non-sealed 2023-03..2025-05-16 + 2026-06-15..2026-11-24 (N=64, exit 14:30 ET, 1 MNQ $2/pt $2 RT comm): 400pt +$12,564 (+$196.31/tr, WR 53.1%, worst -$802, maxDD $2,035.50, stopped 17.2%, H1 +$217.53/H2 +$175.09) vs 200pt +$6,881 (+$107.52/tr, WR 42.2%, worst -$402, maxDD $2,082.50, stopped 50.0%, H1 +$126.80/H2 +$88.23); diff -$88.80/tr CI90 [-$194.92, +$8.66], H1 -$90.73 / H2 -$86.86 | Whether capping OVERNIGHT_ORDERFLOW_* at -$400 (200 pt) preserves the edge while cutting risk | Keep 400-pt calibrated stop (200 pt halves net profit without reducing max DD); user decision if $400 single-trade cap is still preferred for prop comfort | Sealed window untouched | CAN\'T TELL YET (leans DOESN\'T WORK) |\n';
const row186 = '| 186 | ODTE_ORB: WIDE-RANGE STOP COMPARISON (OR MIDPOINT & ATR-HALF VS DESIGNED OR STOP) (prereg `docs/ODTE_ORB_WIDE_STOP_PREREG_20261125.md`; look 553; claim `odte_orb_wide_stop_20261125`; script `scripts/vx_flow/odte_orb_stop_test.py`; Hydrogen J102) | EXPLORE non-sealed 2023-03..2025-05-16 + 2026-06-15..2026-11-24 (N=221 flagged days, $500 daily cap, max 2 tries, $2 RT comm): V0 Designed +$1,485 (190d traded, 63 cap skips, 230 tr, +$6.46/tr, +$6.72/day, maxDD $3,468) vs V1 OR Midpoint -$4,333 (214d, 19 skips, 332 tr, -$13.05/tr, -$19.61/day, maxDD $6,384; V1-V0 -$26.33/day CI90 [-$55.11, +$0.96]) vs V2 ATR-half -$5,409.38 (217d, 45 skips, 270 tr, -$20.03/tr, -$24.48/day, maxDD $7,062; V2-V0 -$31.20/day CI90 [-$56.25, -$6.95]) | Whether tightening ODTE_ORB stops avoids $500-cap skips on wide OR days | None — do NOT amend live Sim1 ODTE_ORB; skipping >~249-pt ORs protects the account; live forward test stays frozen | Closed for midpoint / ATR-half stop amendments | DOESN\'T WORK (enough data) |\n';

if (!t.includes('| 185 |')) {
  t = t.replace('Review: when any row', row185 + row186 + '\nReview: when any row');
  writeFileSync(p, t);
  console.log('Updated docs/IMPROVEMENT_REGISTER_20261104.md with rows 185 and 186');
}
process.exit(0);
