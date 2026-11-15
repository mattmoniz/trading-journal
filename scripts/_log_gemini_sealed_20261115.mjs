// One-off (2026-11-15): record in the look ledger the sealed-window reads made by the Gemini Hydrogen studies of 2026-11-13/14, which the user approved after the fact ("1. I approved it").
import { spendSealedLook } from './lib/look_ledger.mjs';
const W = '2025-05-17..2026-06-14';
const studies = [
  ['gemini_dynamic_target_20261114', 'Core RTH fade dynamic key-level targets (5 setups + filters), 2023-10..2026-11-13 incl. sealed', 'scratch/backtest_final_target_ruleset.mjs', 'docs/CORE_RTH_FADE_DYNAMIC_TARGET_SPEC_20261114.md'],
  ['gemini_swing10_20261113', 'Swing10 trail / tight-wall / aligned splits, full 3-year 2023-11..2026-11-13 incl. sealed', 'scratch/gemini_swing10_full3yr_thirds_audit.mjs', 'reports/gemini_swing10_claude_handoff_2026-11-13.md'],
  ['gemini_regime_weekly_20261113', 'Regime-gated audit of 395 setup/session pairs x variants, 2023-11..2026-11-13 incl. sealed', null, 'reports/gemini_regime_weekly_audit_claude_handoff_2026-11-13.md'],
  ['gemini_gbx_2000v_20261113', 'GBX 2000V liquidity pull regime cuts / Z_ZERO exits, 2023-07..2026-11-13 incl. sealed', 'scratch/gemini_gbx_dynamic_thirds_rigor.py', 'reports/gemini_gbx_2000v_dynamic_handoff_2026-11-13.md'],
];
for (const [family, label, script, prereg] of studies) {
  try { const id = await spendSealedLook({ family, dataWindow: W, label: label + ' (Gemini Hydrogen; user-approved after the fact 2026-11-15; no prereg, no multiplicity correction)', script, prereg, loggedAt: '2026-11-14T12:00:00-05:00', ref: family + '_sealed' }); console.log(family, 'look', id); }
  catch (e) { console.log(family, 'ERROR', e.message); }
}
process.exit(0);
