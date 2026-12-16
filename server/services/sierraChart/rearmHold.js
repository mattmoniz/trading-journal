// Auto re-arm hold (2026-12-14). Why: on a sim-safe profile maybeAutoRearmAfterReconcile() (connectionManager.js) clears ANY halt after the next clean
// reconciliation, at most 15 minutes later (user directive 2026-10-13, "permanently armed until otherwise stated"). On 2026-12-14 a halt placed at 01:18 ET
// because the bars were on the December contract and the orders on March (about 270 points apart) was undone at 01:32 by that re-arm, and nothing said so.
// Two things now make the AUTOMATIC re-arm wait. Neither halts anything, neither touches an order, and the manual Arm button still arms:
//   1. a HOLD FILE (scratch/sierra_chart_rearm_hold.json: reason, by, until). In force until its `until` time; a file that cannot be read counts as a hold
//      (fail closed) and says so. Set / clear / show it with scripts/sierra_rearm_hold.mjs; deleting the file releases it, no restart needed.
//   2. a CONFIRMED contract mismatch: the bar-feed check (feedContractHealth.js) reads 'bad' (fresh bars on one contract, orders on another).
//      'idle', 'warn', an error or no reading are NOT a block: only a confirmed mismatch is.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

// Anchored to this file, not to the working directory: the server and the CLI must read the SAME file wherever each was started from.
export const REARM_HOLD_PATH = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'scratch', 'sierra_chart_rearm_hold.json');
export const MAX_HOLD_DAYS = 7; // no hold outlives 7 days from when it was set (refused at set time, capped at read time): a forgotten hold must not become a dead end (hr-001)
const MAX_HOLD_MS = MAX_HOLD_DAYS * 86_400_000;

/** Read the hold file. Never throws. { active, reason, by, until, setAt, malformed?, expired? } */
export function readRearmHold({ filePath = REARM_HOLD_PATH, nowMs = Date.now(), exists = fs.existsSync, readFile = fs.readFileSync } = {}) {
  let present = false;
  try { present = exists(filePath); } catch { present = true; }
  if (!present) return { active: false };
  try {
    const h = JSON.parse(readFile(filePath, 'utf8'));
    const until = Date.parse(h?.until);
    if (!h || typeof h.reason !== 'string' || !h.reason.trim() || typeof h.by !== 'string' || !h.by.trim() || !Number.isFinite(until)) {
      return { active: true, malformed: true, reason: 'the hold file is missing reason, by or until; it is kept as a hold until fixed or deleted', by: String(h?.by || '?'), until: null, setAt: null };
    }
    // Cap at read time too (a hand-edited file skips the CLI's check): never later than setAt + the maximum. With no usable setAt, a far-off `until` is malformed.
    const setAt = Date.parse(h.setAt);
    if (!Number.isFinite(setAt) && until - nowMs > MAX_HOLD_MS) {
      return { active: true, malformed: true, reason: `the hold file has no setAt and its until is more than ${MAX_HOLD_DAYS} days ahead; it is kept as a hold until fixed or deleted`, by: h.by, until: null, setAt: null };
    }
    const eff = Number.isFinite(setAt) ? Math.min(until, setAt + MAX_HOLD_MS) : until;
    const effIso = new Date(eff).toISOString();
    if (nowMs >= eff) return { active: false, expired: true, reason: h.reason, by: h.by, until: effIso, setAt: h.setAt || null };
    return { active: true, reason: h.reason, by: h.by, until: effIso, setAt: h.setAt || null, ...(eff < until ? { capped: true } : {}) };
  } catch (err) {
    return { active: true, malformed: true, reason: `the hold file cannot be read (${err.message}); it is kept as a hold until fixed or deleted`, by: '?', until: null, setAt: null };
  }
}

/** Pure decision for the automatic re-arm. `feed` = the object getFeedContractHealth() returns, or null when it could not be read. */
export function rearmBlockReason({ hold, feed } = {}) {
  if (hold?.active) {
    return { blocked: true, why: 'hold', detail: `held until ${hold.until || 'the hold file is fixed or deleted'}: ${hold.reason} (set by ${hold.by})` };
  }
  if (feed && feed.status === 'bad') {
    return { blocked: true, why: 'feed_contract', detail: String(feed.detail || 'bars and orders are on different contracts').slice(0, 400) };
  }
  return { blocked: false, why: null, detail: null };
}

/** Validate and build the JSON for a new hold. Throws with a readable message; used by scripts/sierra_rearm_hold.mjs. */
export function buildRearmHold({ until, by, reason, nowMs = Date.now() } = {}) {
  const u = Date.parse(until);
  if (!Number.isFinite(u)) throw new Error(`until "${until}" is not a time (use an ISO time with an offset, e.g. 2026-12-15T09:00:00-05:00)`);
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(String(until).trim())) throw new Error('until must carry a UTC offset (e.g. -05:00), so the release time does not depend on the machine clock zone');
  if (u <= nowMs) throw new Error('until is in the past');
  if (u - nowMs > MAX_HOLD_DAYS * 86_400_000) throw new Error(`until is more than ${MAX_HOLD_DAYS} days ahead; set a shorter hold and renew it`);
  if (!by || !String(by).trim() || !reason || !String(reason).trim()) throw new Error('by and reason are required');
  return { reason: String(reason).trim(), by: String(by).trim(), until: new Date(u).toISOString(), setAt: new Date(nowMs).toISOString() };
}
