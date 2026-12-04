// QUIET_WAKEUP_LONG / _SHORT SHADOW rows (2026-12-04, user: "Yea and add it to tournament"; register row 284, docs/QUIET_WAKEUP_PREREG_20261204.md section 12).
// scripts/edge_plan/quiet_wakeup_live.py logs each live wake-up (a 15-minute move in units of the market's own current noise in its top 1 percent, straightness in
// its top 10 percent, vs the prior 20 sessions; the frozen research rule of looks 841 / 842: explore LEAD, sealed year CONTRADICTED, parked -> judged forward only)
// to quiet_wakeup_events. This service turns each event into ONE active_setups row so the event joins the candidate set every model judges
// (scripts/fire_sim/extract_fires.mjs reads ACTIVE + SHADOW origins). SHADOW ONLY, never an order (cv-131, same four guards as grindUpShadow.js):
//   - status 'SHADOW' + origin_status 'SHADOW': orderSweep's entry sweep takes origin ACTIVE + status ACTIVE rows only;
//   - suppression_reason 'GUARD_SHADOW_ONLY': the Sim1 switch gate's SHADOW -> ACTIVE promotion skips GUARD_% rows, and the partial unique index exempts them;
//   - isQuietWakeupType() is refused FIRST by isOrderEligible (sierraChart/orderEligibility.js);
//   - demoted in the tournament / B0 parity (tournament.py is_demoted_setup): B0 keeps mirroring Sim1; only tournament slot B8 (B0 + QUIET_WAKEUP_) takes them,
//     under B0's own S2 day switch per unit (the "is it working lately" on/off switch the user asked for).
// Trade (the tested ride): market entry at the next bar's open (fired_at = the trigger bar's close = the entry bar's start; MARKET_ENTRY_PREFIXES), stop / target =
// trigger close -/+ 0.25 x ADR20 in the burst direction, TIMEOUT_EXIT at expires_at = fired_at + 120 min (capped at 16:55 ET, Lucid flat by 16:59). The resolver
// (resolveSetups.js bar-walk branch, bars bounded at expires_at) walks stop, target and timeout; fire_sim simulates the same geometry (STOP_TARGET_EXPIRY).
// LATE events (more than maxAgeSec after fired_at, e.g. after a sleep or a restart) get NO row (link_status SKIPPED_LATE): fire_sim would treat them as on time.
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { getBetClass, QUIET_WAKEUP_PREFIX } from '../config/setupTypes.js';

export const QUIET_WAKEUP_SHADOW = { enabled: true, pollMs: 5000, maxAgeSec: 150, maxPriceGapFrac: 0.1 };
export const QUIET_SUPPRESSION = 'GUARD_SHADOW_ONLY';
export const setupTypeOf = (dir) => `${QUIET_WAKEUP_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const hhmm = (ts) => Number(String(ts).slice(11, 13)) * 60 + Number(String(ts).slice(14, 16));
/** Pure: fireTags session + its minute convention (RTH: ET minute of day; GLOBEX: minutes since the 18:00 open, as the Globex detectors pass it). */
export function fireTagArgs(e) {
  if (e.part === 'RTH') return ['RTH', hhmm(e.fired_at)];
  const m = hhmm(e.fired_at);
  return ['GLOBEX', m >= 18 * 60 ? m - 18 * 60 : m + 6 * 60];
}

/** Pure: the active_setups INSERT (exported so scripts/test_quiet_wakeup_shadow.mjs can dry-run it against the real schema in a rolled-back transaction). */
export function buildInsert(e, fireTags = null) {
  const entry = Number(e.px_t), stop = Number(e.stop_px), t1 = Number(e.target_px), dir = Number(e.dir);
  if (e.px_t == null || e.stop_px == null || e.target_px == null || !(entry > 0) || !(dir === 1 || dir === -1)) return null;
  if (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry)) return null;     // geometry must match the burst direction
  const setupType = setupTypeOf(dir);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'SHADOW','SHADOW',$5,$5,$6,$7,$8,$5,$9, ${FIRE_TAG_COLS.map((_, i) => `$${10 + i}`).join(', ')}, $${10 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, 'RIDE +0.25 ADR20 / 120 min (quietWakeupShadow.js)', QUIET_SUPPRESSION,
    ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, entry, stop, t1, setupType };
}

/** Pure: an event at or after its own exit has no trade to simulate. */
export function isAfterExit(e) { return e.expires_at == null || String(e.fired_at).slice(0, 19) >= String(e.expires_at).slice(0, 19); }

/** Pure: the detector's trigger close must agree with price_bars_primary's close of the bar ending at fired_at, within maxPriceGapFrac of the barrier distance
 * (a wrong-contract price on a roll day would otherwise put a spread error into the row). null close = cannot verify = skip. */
export function priceMismatch(e, barClose, cfg = QUIET_WAKEUP_SHADOW) {
  if (barClose == null || !Number.isFinite(Number(barClose))) return true;
  return Math.abs(Number(e.px_t) - Number(barClose)) > cfg.maxPriceGapFrac * Math.abs(Number(e.target_px) - Number(e.px_t));
}

/** Pure: an event detected, or reaching this service, more than maxAgeSec after its bar closed was not available live in time. */
export function isLate(e, cfg = QUIET_WAKEUP_SHADOW) {
  if (e.late_sec == null || e.age_sec == null) return true;
  return !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec);
}

const state = { lastRunAt: null, lastError: null, runs: 0, linked: 0, skipped: 0 };
let timer = null, running = false;

export async function runQuietWakeupShadowOnce() {
  if (running || !QUIET_WAKEUP_SHADOW.enabled) return state;
  running = true;
  try {
    const rows = (await query(`SELECT id, trade_date::text AS trade_date, part, fired_at::text AS fired_at, expires_at::text AS expires_at, dir, px_t::float AS px_t,
             stop_px::float AS stop_px, target_px::float AS target_px,
             (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
      FROM quiet_wakeup_events WHERE setup_id IS NULL AND link_status IS NULL AND trade_date >= CURRENT_DATE - 1 ORDER BY fired_at, id`)).rows;
    await query(`UPDATE quiet_wakeup_events SET link_status = 'SKIPPED_LATE' WHERE setup_id IS NULL AND link_status IS NULL AND trade_date < CURRENT_DATE - 1`);
    for (const e of rows) {
      const setupType = setupTypeOf(e.dir);
      const existing = (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0];
      if (existing) { await query(`UPDATE quiet_wakeup_events SET setup_id = $2, link_status = 'LINKED', linked_at = NOW() WHERE id = $1 AND setup_id IS NULL`, [e.id, existing.id]); state.linked++; continue; }
      if (isLate(e)) { await query(`UPDATE quiet_wakeup_events SET link_status = 'SKIPPED_LATE' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      if (isAfterExit(e)) { await query(`UPDATE quiet_wakeup_events SET link_status = 'SKIPPED_AFTER_EXIT' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      const bar = (await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp - interval '1 minute' AND ts < $1::timestamp ORDER BY ts DESC LIMIT 1`, [e.fired_at])).rows[0];
      if (priceMismatch(e, bar?.c)) { await query(`UPDATE quiet_wakeup_events SET link_status = 'SKIPPED_PRICE_CHECK' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; console.warn(`[quietWakeupShadow] event #${e.id} px_t ${e.px_t} vs bar close ${bar?.c}: SKIPPED_PRICE_CHECK`); continue; }
      const fireTags = await computeFireTags(e.trade_date, ...fireTagArgs(e));
      const ins = buildInsert(e, fireTags);
      if (!ins) { await query(`UPDATE quiet_wakeup_events SET link_status = 'SKIPPED_GEOMETRY' WHERE id = $1 AND link_status IS NULL`, [e.id]); state.skipped++; continue; }
      const r = await query(ins.sql, ins.params);
      const id = r.rows[0]?.id ?? (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id;
      await query(`UPDATE quiet_wakeup_events SET setup_id = $2, link_status = $3, linked_at = NOW() WHERE id = $1 AND setup_id IS NULL`, [e.id, id ?? null, id ? 'LINKED' : 'SKIPPED_DUP']);
      if (id) { state.linked++; console.log(`[quietWakeupShadow] ${setupType} SHADOW row setup_id=${id} (event #${e.id}, entry ${ins.entry}, stop ${ins.stop}, target ${ins.t1})`); }
    }
    state.lastError = null;
  } catch (err) {
    state.lastError = String(err?.message || err).slice(0, 300);
    console.error('[quietWakeupShadow] run failed:', state.lastError);
  } finally {
    state.lastRunAt = new Date().toISOString(); state.runs++; running = false;
  }
  return state;
}

export function startQuietWakeupShadow() {
  if (timer) return;
  timer = setInterval(() => { runQuietWakeupShadowOnce(); }, QUIET_WAKEUP_SHADOW.pollMs);
  console.log(`[quietWakeupShadow] started (poll ${QUIET_WAKEUP_SHADOW.pollMs} ms; SHADOW rows only, never orders)`);
}
export function stopQuietWakeupShadow() { if (timer) clearInterval(timer); timer = null; }
export function getQuietWakeupShadowStatus() { return { enabled: QUIET_WAKEUP_SHADOW.enabled, ...state }; }
