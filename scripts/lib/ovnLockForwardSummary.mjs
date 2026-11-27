// Summary for J140: nightly log-only forward tracker for the overnight order-flow profit lock.
// Reads scratch/onoff_journal/ovn_lock_forward.json (cv-112 tolerant of missing file).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_PATH = path.join(ROOT, 'scratch', 'onoff_journal', 'ovn_lock_forward.json');

export const OVN_LOCK_NEXT = {
  rule: 'Immediate trail on OVERNIGHT_ORDERFLOW_* (ACTIVE + SHADOW, primary cluster, fired >= 2026-11-28): trigger when open profit >= 1.5 x planned risk (floor 10 pt), lock 75% of peak open profit, floor-preserving ratchet (cv-035), causal 1-min checkpoints (cv-118), cv-030 gap fills.',
  review: 'Log-only forward shadow (register row 207, J140). Interim check at 10 triggered trades; final read at 20 triggered trades.',
  ifConfirmed: 'If at 20 triggered trades cumulative delta is positive and beats the post-trigger random-exit placebo (p <= 0.10), request user go before any live stop-lock wiring.',
  ifFailed: 'If at 20 triggered trades cumulative delta is <= 0 or fails placebo (p > 0.10), park the profit lock (co-025).',
};

export async function ovnLockForwardSummary(filePath = DEFAULT_PATH) {
  if (!fs.existsSync(filePath)) {
    return {
      state: 'NO_DATA',
      forwardStart: '2026-11-28',
      nFires: 0,
      nTriggered: 0,
      cumDeltaDollars: 0,
      interimTarget: 10,
      finalTarget: 20,
      interimReadReady: false,
      finalReadReady: false,
      updatedAt: null,
      trades: [],
      next: OVN_LOCK_NEXT,
    };
  }
  const raw = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  return {
    state: 'OK',
    forwardStart: raw.forward_start || '2026-11-28',
    nFires: Number(raw.n_fires ?? 0),
    nTriggered: Number(raw.n_triggered ?? 0),
    cumDeltaDollars: Number(raw.cum_delta_dollars ?? 0),
    interimTarget: Number(raw.interim_target ?? 10),
    finalTarget: Number(raw.final_target ?? 20),
    interimReadReady: Boolean(raw.interim_read_ready),
    finalReadReady: Boolean(raw.final_read_ready),
    updatedAt: raw.updated_at || null,
    trades: Array.isArray(raw.trades) ? raw.trades.slice(-10).reverse() : [],
    next: OVN_LOCK_NEXT,
  };
}
