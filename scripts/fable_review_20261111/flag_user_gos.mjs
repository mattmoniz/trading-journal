// Flags the user decisions raised by the 2026-11-11 strategy review (one umbrella row, hr-036).
import { flagDecision } from '../flag_decision.mjs';
await flagDecision({
  slug: 'strategy_review_v31_user_gos_20261111',
  priority: 'MEDIUM',
  sourceFile: 'docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md',
  sourceDate: '2026-11-11',
  decisionText: [
    'UMBRELLA: user decisions from the strategy review answer to brief v3.1 (section "What needs your go").',
    '(1) restart for the execution ledger, the log-only drift guard and the sweep shadow arms (disarms the switch; F26/F32 on disk would go live with it, wait for their replay check);',
    '(2) enforce the drift guard after 30 log-only market entries;',
    '(3) the number of book levels in the original vacuum Ratio (Q4-5 real-depth arm);',
    '(4) retire or keep parked the overnight ROC-thrust entry (rows 36-41, co-025);',
    '(5) may the fixed-family boundary audit (work plan step 7) read rows after 2026-10-12;',
    '(6) keep the original STOP_SWEEP rule logging instead of retiring it when the merged sweep has rows (see stop_sweep_retire_after_merged_rows_20261021);',
    '(7) evaluation account: recommendation is not yet (guard built + one stream at +4 USD/trade forward at real fills);',
    '(8) commit of the 2026-11-11 work (nothing committed).',
  ].join(' '),
});
console.log('flagged');
process.exit(0);
