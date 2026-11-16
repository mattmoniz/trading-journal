// Scheduled-release awareness (user 2026-11-15: trades minutes before / after an announcement can blow up quickly).
// A NEW real entry is refused inside the window around today's CPI / NFP / FOMC release. The window is NOT typed: scripts/event_window_profile.mjs measures, per event
// type, the contiguous minute offsets where NQ 1-minute range beats a placebo 95th percentile (non-event days, same clock minute) and stores them in event_window_profile;
// this module reads the newest stored row per type. No stored window for a type = no block for it, with a loud log (never a typed fallback, hr-003).
// Calendar = event_calendar (bls.gov / federalreserve.gov, loaded 2026-11-08). Pure decision `blackoutDecision` is unit-tested (scripts/test_event_blackout.mjs).
import { query } from '../db.js';
import { etToday, etDateOf } from '../lib/dateMath.js';

// MODE (2026-11-15, user: 'the volatility is welcome as it provides edge but we need to know how to approach it'): LOG records what the window WOULD have blocked in gated_candidates
// (gate EVENT_WINDOW_LOG) and blocks nothing; BLOCK refuses new entries. Stays LOG until the in-window vs out-of-window result (docs/EVENT_WINDOW_PLAN_20261115.md) says otherwise.
export const EVENT_BLACKOUT = { mode: 'LOG' };
const CACHE_MS = 60_000;
let _cache = { at: 0, key: null, val: null };

// events = [{ type, time: 'HH:MM', fromMin, toMin }]; nowEtMin = ET minutes since midnight. Pure.
export function blackoutDecision(events, nowEtMin) {
  for (const e of events || []) {
    if (e.fromMin == null || e.toMin == null) continue;
    const [h, m] = e.time.split(':').map(Number), t0 = h * 60 + m, rel = nowEtMin - t0;
    if (rel >= e.fromMin && rel <= e.toMin) return { blocked: true, event: e.type, reason: `scheduled ${e.type} release ${e.time} ET: entries blocked from ${e.fromMin} to +${e.toMin} min of it (measured volatility window; now ${rel >= 0 ? '+' : ''}${rel} min)`, relMin: rel };
  }
  return { blocked: false, event: null, reason: null, relMin: null };
}

export async function recordWouldBlock(setupType, reason, queryFn = query) {
  try { await queryFn(`INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason) SELECT CURRENT_DATE, $1::varchar, 'EVENT_WINDOW_LOG', $2::text
      WHERE NOT EXISTS (SELECT 1 FROM gated_candidates WHERE trade_date = CURRENT_DATE AND setup_type = $1::varchar AND gate_name = 'EVENT_WINDOW_LOG' AND gate_reason = $2::text)`, [setupType, String(reason).slice(0, 200)]); } catch (e) { console.error(`[eventBlackout] log row failed: ${e.message}`); }
}
export async function todaysEvents(queryFn = query, date = etToday()) {
  const evs = (await queryFn(`SELECT event_type t, event_time_et tm FROM event_calendar WHERE event_date = $1::date AND event_time_et IS NOT NULL AND event_type IN ('CPI','NFP','FOMC_DECISION')`, [date])).rows;
  const out = [];
  for (const e of evs) {
    const w = (await queryFn(`SELECT from_min, to_min FROM event_window_profile WHERE event_type = $1 ORDER BY computed_at DESC, id DESC LIMIT 1`, [e.t])).rows[0];
    if (!w || w.from_min == null) console.error(`[eventBlackout] ${e.t} today but no stored volatility window (run scripts/event_window_profile.mjs --write): NOT blocking`);
    out.push({ type: e.t, time: e.tm, fromMin: w?.from_min ?? null, toMin: w?.to_min ?? null });
  }
  return out;
}

// Fails OPEN on a DB error (logged): the calendar is cached per minute and a transient error must not silence every strategy; the daily job test covers the table.
export async function eventBlackoutNow({ now = new Date(), queryFn = query } = {}) {
  try {
    const date = etDateOf(now);
    if (!_cache.val || _cache.key !== date || Date.now() - _cache.at > CACHE_MS) _cache = { at: Date.now(), key: date, val: await todaysEvents(queryFn, date) };
    const parts = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' }).formatToParts(now);
    const etMin = Number(parts.find((p) => p.type === 'hour').value) * 60 + Number(parts.find((p) => p.type === 'minute').value);
    const d = blackoutDecision(_cache.val, etMin);
    return EVENT_BLACKOUT.mode === 'BLOCK' ? d : { ...d, blocked: false, wouldBlock: d.blocked };
  } catch (e) { console.error(`[eventBlackout] check failed, not blocking: ${e.message}`); return { blocked: false, event: null, reason: null, relMin: null, error: e.message }; }
}
