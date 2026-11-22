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
]);

export function classifyLagSource(setupType) {
  const st = String(setupType || '');
  return SIDECAR_PREFIXES.some((p) => st.startsWith(p)) ? 'sidecar' : 'acd';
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

export function classifyLagSetup(setupType) {
  return {
    family: classifyLagFamily(setupType),
    source: classifyLagSource(setupType),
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
