// GRIND_UP_LONG SHADOW rows (2026-11-30, user: "Yea create a shaddow setup"; design docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md, register row 221).
// scripts/grind_up/grind_live.py logs each live grind entry (2nd+ strict higher low in a quiet tape, 10:00-15:00 ET; the frozen research rule, looks 651 / 656:
// +0.226 / +0.201 U rest-of-day excess, NOT passed at the CI bar) to grind_live_events. This service turns each event into ONE active_setups row so the event joins
// the candidate set every model judges (scripts/fire_sim/extract_fires.mjs reads ACTIVE + SHADOW origins). SHADOW ONLY, never an order:
//   - status 'SHADOW' + origin_status 'SHADOW': orderSweep's entry sweep takes origin ACTIVE + status ACTIVE rows only;
//   - suppression_reason 'GUARD_SHADOW_ONLY': the Sim1 switch gate's SHADOW -> ACTIVE promotion query skips GUARD_% rows (orderSweep.js convertShadowToActive feed);
//   - isGrindUpType() is refused FIRST by isOrderEligible (sierraChart/orderEligibility.js) and demoted in the tournament / B0 parity (tournament.py is_demoted_setup), so B0 keeps
//     mirroring what Sim1 trades; the model can only use it through a tournament challenger (B0 + GRIND_UP_LONG) under the promote rule and the user's go.
// Trade (fixed before any forward data; design review 2026-11-30): the TESTED rule = long at the close at T (fired_at = T = the entry bar's start, market entry in fire_sim),
// held to the close. The row carries only a CATASTROPHIC stop at entry - 4 U (U = the event's u_t; a driftless random walk touches it before 15:55 on ~4 percent of the
// research entries' clocks, outcome-blind), because a stop at the swing low's wick (median 0.63 U) would stop most rows out and score an untested trade. The wick-stop
// variant is logged by grind_live.py (min_low_to_close / wick_stop_hit) for the forward read. No target (t1 = unreachable placeholder); TIMEOUT_EXIT at 15:55 ET (13:10
// on early closes). The generic resolver (resolveSetups.js bar-walk branch, bars bounded at expires_at) walks the stop and the timeout.
// LATE events (more than maxAgeSec after T, e.g. after a sleep or a restart) get NO row (link_status SKIPPED_LATE): fire_sim would treat them as on time (hr-013 / hr-016).
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { getBetClass, GRIND_UP_PREFIX } from '../config/setupTypes.js';
import { getEarlyCloseMinute } from './marketCalendar.js';

export const GRIND_UP_SHADOW = { enabled: true, pollMs: 5000, t1PlaceholderDist: 5000, tick: 0.25, catStopU: 4, maxAgeSec: 150, maxPriceGapU: 0.5 };
export const GRIND_SETUP_TYPE = `${GRIND_UP_PREFIX}LONG`;
export const GRIND_SUPPRESSION = 'GUARD_SHADOW_ONLY';
const etMinOf = (ts) => Number(String(ts).slice(11, 13)) * 60 + Number(String(ts).slice(14, 16));

/** Pure: the hard exit (naive ET string). */
export function expiresAtOf(e) {
  return `${e.trade_date} ${getEarlyCloseMinute(e.trade_date) != null ? '13:10:00' : '15:55:00'}`;
}

/** Pure: the active_setups INSERT (exported so scripts/test_grind_up_shadow.mjs can dry-run it against the real schema in a rolled-back transaction). */
export function buildInsert(e, fireTags = null, cfg = GRIND_UP_SHADOW) {
  const entry = Number(e.px_t), u = Number(e.u_t);
  if (e.px_t == null || e.u_t == null || !(entry > 0) || !(u > 0)) return null;               // no price or no volatility unit (Number(null) is 0): not a valid row
  const stop = Math.round(Math.floor((entry - cfg.catStopU * u) / cfg.tick) * cfg.tick * 100) / 100, t1 = entry + cfg.t1PlaceholderDist, expiresAt = expiresAtOf(e);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'SHADOW','SHADOW',$5,$5,$6,$7,$8,$5,$9, ${FIRE_TAG_COLS.map((_, i) => `$${10 + i}`).join(', ')}, $${10 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, GRIND_SETUP_TYPE, e.fired_at, expiresAt, entry, stop, t1, 'NO_TARGET (hold to 15:55, catastrophic 4 U stop; grindUpShadow.js)', GRIND_SUPPRESSION,
    ...fireTagValues(fireTags || {}), getBetClass(GRIND_SETUP_TYPE)];
  return { sql, params, entry, stop, t1, expiresAt };
}

/** Pure: an event at or after the hard exit (a 13:10-13:15 event on an early close) has no trade to simulate (final review should-fix 9). */
export function isAfterExit(e) { return String(e.fired_at).slice(0, 19) >= expiresAtOf(e); }

/** Pure: the detector's price at T must agree with the bar series the resolver walks (price_bars_primary close of the bar ending at T) within maxPriceGapU x U:
 * a wrong-contract price on a roll day would otherwise put a calendar-spread error into the row (final review must-fix 2 backstop). null close = cannot verify = skip. */
export function priceMismatch(e, barClose, cfg = GRIND_UP_SHADOW) {
  if (barClose == null || !Number.isFinite(Number(barClose))) return true;
  return Math.abs(Number(e.px_t) - Number(barClose)) > cfg.maxPriceGapU * Number(e.u_t);
}

/** Pure: an event detected, or reaching this service, more than maxAgeSec after its bar closed was not available live in time. */
export function isLate(e, cfg = GRIND_UP_SHADOW) {
  if (e.late_sec == null || e.age_sec == null) return true;                                   // unknown timing: treat as late (fail closed)
  return !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec);
}

const state = { lastRunAt: null, lastError: null, runs: 0, linked: 0, skipped: 0 };
let timer = null, running = false;

export async function runGrindUpShadowOnce() {
  if (running || !GRIND_UP_SHADOW.enabled) return state;
  running = true;
  try {
    const rows = (await query(`SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, px_t::float AS px_t, swing_wick::float AS swing_wick, u_t::float AS u_t,
             (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
      FROM grind_live_events WHERE setup_id IS NULL AND link_status IS NULL AND trade_date >= CURRENT_DATE - 1 ORDER BY fired_at, id`)).rows;
    // events the service never reached in time (older than yesterday, e.g. the server was down) keep a trace instead of a silent NULL (final review note)
    await query(`UPDATE grind_live_events SET link_status = 'SKIPPED_LATE' WHERE setup_id IS NULL AND link_status IS NULL AND trade_date < CURRENT_DATE - 1`);
    for (const e of rows) {
      const existing = (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, GRIND_SETUP_TYPE])).rows[0];
      if (existing) { await query(`UPDATE grind_live_events SET setup_id = $2, link_status = 'LINKED', linked_at = NOW() WHERE id = $1 AND setup_id IS NULL`, [e.id, existing.id]); state.linked++; continue; }
      if (isLate(e)) { await query(`UPDATE grind_live_events SET link_status = 'SKIPPED_LATE' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      if (isAfterExit(e)) { await query(`UPDATE grind_live_events SET link_status = 'SKIPPED_AFTER_EXIT' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      const bar = (await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp - interval '1 minute' AND ts < $1::timestamp ORDER BY ts DESC LIMIT 1`, [e.fired_at])).rows[0];
      if (priceMismatch(e, bar?.c)) { await query(`UPDATE grind_live_events SET link_status = 'SKIPPED_PRICE_CHECK' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; console.warn(`[grindUpShadow] event #${e.id} px_t ${e.px_t} vs bar close ${bar?.c}: SKIPPED_PRICE_CHECK`); continue; }
      const fireTags = await computeFireTags(e.trade_date, 'RTH', etMinOf(e.fired_at));
      const ins = buildInsert(e, fireTags);
      if (!ins) { await query(`UPDATE grind_live_events SET link_status = 'SKIPPED_GEOMETRY' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      const r = await query(ins.sql, ins.params);
      const id = r.rows[0]?.id ?? (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, GRIND_SETUP_TYPE])).rows[0]?.id;
      await query(`UPDATE grind_live_events SET setup_id = $2, link_status = $3, linked_at = NOW() WHERE id = $1 AND setup_id IS NULL`, [e.id, id ?? null, id ? 'LINKED' : 'SKIPPED_DUP']);
      if (id) { state.linked++; console.log(`[grindUpShadow] ${GRIND_SETUP_TYPE} SHADOW row setup_id=${id} (event #${e.id}, entry ${ins.entry}, stop ${ins.stop})`); }
    }
    state.lastError = null;
  } catch (err) {
    state.lastError = String(err?.message || err).slice(0, 300);
    console.error('[grindUpShadow] run failed:', state.lastError);
  } finally {
    state.lastRunAt = new Date().toISOString(); state.runs++; running = false;
  }
  return state;
}

export function startGrindUpShadow() {
  if (timer) return;
  timer = setInterval(() => { runGrindUpShadowOnce(); }, GRIND_UP_SHADOW.pollMs);
  console.log(`[grindUpShadow] started (poll ${GRIND_UP_SHADOW.pollMs} ms; SHADOW rows only, never orders)`);
}
export function stopGrindUpShadow() { if (timer) clearInterval(timer); timer = null; }
export function getGrindUpShadowStatus() { return { enabled: GRIND_UP_SHADOW.enabled, ...state }; }
