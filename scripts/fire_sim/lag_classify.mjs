/**
 * Pure setup_type -> { family, source } classifier for live submit-lag attribution.
 * Zero npm/DB dependencies so Python scripts can call it via `node` in any worktree.
 * Reuses MARKET_MECHANICS_PREFIXES (server/config/setupTypes.js) and
 * stripToBaseLevel (server/config/setupDefinitions.js).
 */
import { pathToFileURL } from 'node:url';
import { MARKET_MECHANICS_PREFIXES } from '../../server/config/setupTypes.js';
import { stripToBaseLevel } from '../../server/config/setupDefinitions.js';

export const SIDECAR_PREFIXES = Object.freeze([
  'VACUUM_EXP_',
  'AMT_TELL_',
  'STACK_VOL_BREAK_LIVE_',
  'ODTE_ORB_',
  'GRIND_UP_',   // 2026-11-30: scripts/grind_up/grind_live.py sidecar -> grindUpShadow.js
  'QUIET_WAKEUP_',   // 2026-12-04: scripts/edge_plan/quiet_wakeup_live.py sidecar -> quietWakeupShadow.js
]);

// Setups whose primary live insert stamps fired_at with NOW() rather than bar start:
//   - GLOBEX_VWAP_FADE_ and GLOBEX_VWAP_MAGNET_ via detectGlobexSetup() (server/routes/acd.js:985-993);
//     their RTH-hours sibling detections (acd.js:3378-3417) persist via shadowPersister.js:183-195 (firedAtTs).
//   - RTH_VWAP_FADE_ primary winner uses firedAtTs (acd.js:6247-6268); only cluster siblings
//     (acd.js:4270-4276) and suppressed-audit rows (acd.js:4790-4798) use NOW().
//   - VWAP_MAGNET_ uses firedAtTs via shadowPersister.js:183-195 (never NOW()).
export const NOW_STAMPED_PREFIXES = Object.freeze([
  'GLOBEX_VWAP_FADE_',
  'GLOBEX_VWAP_MAGNET_',
]);

export function classifyLagSource(setupType, { isNowStamped = null } = {}) {
  const st = String(setupType || '');
  if (SIDECAR_PREFIXES.some((p) => st.startsWith(p))) return 'sidecar';
  if (isNowStamped === true) return 'now_stamped';
  if (isNowStamped === false) return 'acd';
  return NOW_STAMPED_PREFIXES.some((p) => st.startsWith(p)) ? 'now_stamped' : 'acd';
}

export function classifyLagFamily(setupType) {
  const st = String(setupType || '');
  if (!st) return 'UNKNOWN';
  const mmPrefix = MARKET_MECHANICS_PREFIXES.find((p) => st.startsWith(p));
  if (mmPrefix) return mmPrefix.slice(0, -1);
  if (st.includes('_SWEEP_REVERSAL_')) return 'SWEEP_REVERSAL_OVERNIGHT';
  if (st.startsWith('TRT_')) return 'TRT';
  if (st.startsWith('C_PAIRED_')) return 'C_PAIRED';
  if (st.startsWith('C_REVERSAL_')) return 'C_REVERSAL';
  if (st.startsWith('C_STANDALONE_')) return 'C_STANDALONE';
  if (st.startsWith('GLOBEX_VWAP_MAGNET_')) return 'GLOBEX_VWAP_MAGNET';
  if (st.startsWith('VWAP_MAGNET_')) return 'VWAP_MAGNET';
  if (st.includes('_FADE')) return stripToBaseLevel(st);
  return st.replace(/_(LONG|SHORT)$/, '');
}

export function classifyLagSetup(setupType, opts = {}) {
  return {
    family: classifyLagFamily(setupType),
    source: classifyLagSource(setupType, opts),
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const idx = process.argv.indexOf('--classify');
  if (idx !== -1) {
    const types = JSON.parse(process.argv[idx + 1] || '[]');
    const out = Object.fromEntries(types.map((t) => [t, classifyLagSetup(t)]));
    console.log(JSON.stringify(out));
  }
}
