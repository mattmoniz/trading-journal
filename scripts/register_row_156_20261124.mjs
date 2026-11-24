// Row 156: weekly walk-forward setup selector, offline (prereg docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md, look 508). Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'setup_selector_wf_20261124', sourceFile: 'docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md', sourceDate: '2026-11-24', sampleSize: 8804, rigorStatus: 'day_blocked',
  claimText: 'NOT SHOWN. Weekly walk-forward model deciding which setup fires, 17 scored weeks (2026-08-03..11-23), 8,804 real cluster-primary fires, net = actual_pnl - $2 slippage (actual_pnl already nets the $2 commission in every bet class). ' +
    'Take-all -$3.91/fire (independently re-derived). Arm A (empirical-Bayes shrunk setup x session base rate toward -$4) took 35% at -$4.49/fire, no better than a random gate (p 0.61) or take-all (p 0.66); Arm B (+ ridge context: 60m efficiency, vol expansion, POC escape, compaction) took 6% at -$12.98 (p 0.88 / 0.97). ' +
    'Calibration is flat: the predicted-value deciles do not order realized results, i.e. a setup type past weeks do not predict its next week in this ledger. ' +
    'The hand-set Sim1 list made +$8.41/fire on 924 fires BEFORE it was picked (11-12/13, chosen from these same results) and -$5.93/fire on 209 fires in the 9 days AFTER (day-block CI -30.8..+7.1): the same non-persistence.',
  status: 'PROVISIONAL', unblockCondition: 'about 12 more weeks of fires, or a new feature family with a pre-registered reason to persist; the per-setup history alone does not carry forward',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 156 |')) {
  const row = '| 156 | WEEKLY WALK-FORWARD SETUP SELECTOR (user 2026-11-24 "i want the model to determine what fires"; prereg `docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md`; look 508; claim `setup_selector_wf_20261124`; code `scripts/setup_selector/`) | NOT SHOWN: neither arm beats take-all (-$3.91/fire) or a random gate; calibration flat (past setup results do not predict next week); the hand-set Sim1 list was +$8.41/fire before it was picked and -$5.93/fire after (9 days) | Whether a model can pick which setups fire better than taking all or picking at random | Re-run the same frozen script after about 12 more weeks; any new feature needs its own prereg | One powered null parks; a second retires the per-setup-history selector (co-025) | PARKED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
