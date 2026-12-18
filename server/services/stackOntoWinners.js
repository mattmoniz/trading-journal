// STACK ONTO WINNERS (2026-12-17, user: "I do think we should turn on same direction trades that are doing well. Maybe we should consider a tight stop if the price has
// moved a lot from the original positive trade" -> "Yes build it"; register row 651, look 1735, scripts/edge_plan/prop_book_brk_stack_winners.py; design
// docs/STACK_ONTO_WINNERS_DESIGN_20261217.md). Sim1 only, MNQ root only, opt-in seats only (cfg.stackOntoWinners on the six seats of the row 579 / 651 book).
//   - The live rule since 12-14 is ONE MNQ position (allowSameDirectionStack false). With this switch on, an opted-in seat may add a SAME-side MNQ position when EVERY
//     open MNQ position is WINNING at a fresh price (open result > 0); any opposite-side row / position, a pending (unfilled) row, a non-entry row holding the position, a position whose row is no longer ACTIVE,
//     a stale price or a missing ADR20 keeps it busy (fail closed: the old one-position answer).
//   - TIGHT STOP: when any open position is up >= triggerAdr x ADR20 (bookAdr20: the noise band reader's own 20-session RTH range), the ADDED trade's stop is moved to tightAdr x ADR20 from its
//     entry level, never loosened (applied in orderSweep just before the entry goes out; protection.js measures it from the fill like any other stop).
//   - Every stacked entry records its decision in active_setups.stack_entry (jsonb): holders, open results, price, ADR20, stop before / after.
// enabled false + a restart: the one-position rule, exactly as before (isBusyAcrossFamilies' own branch). Pure core: decideStack (unit-tested).
import { query } from '../db.js';
import { BUSY_SETUP_SQL, BUSY_ROOT_OF } from './strategyOrderCore.js';
import { symbolIsRootSql } from '../config/instruments.js';
import { rootOfSetupType } from '../config/setupTypes.js';
import { toTickPrice } from './sierraChart/priceMultiplier.js';

// ON 2026-12-17 13:25 ET (user 'Yes' to 'switch stack onto winners on for Sim1 so tonight's restart loads it'); live from the next flat restart.
export const STACK_ONTO_WINNERS = { enabled: true, triggerAdr: 0.10, tightAdr: 0.10, priceMaxAgeMin: 3, adrSessions: 20, adrMinBars: 300, adrLookbackDays: 45 };
// The seats of the row 651 book. A type stacks only when its own service passes stackOntoWinners (cfg) AND it is listed here AND its root is MNQ.
export const STACK_SEAT_PREFIXES = Object.freeze(['NOISE_BAND_', 'STRONG_OPEN_', 'OOB_ORB_', 'VOL_CONTROL_CLOSE_', 'GAP_REVERSAL_', 'BREAK_RUN_']);
export const isStackSeatType = (t) => typeof t === 'string' && STACK_SEAT_PREFIXES.some((p) => t.startsWith(p)) && rootOfSetupType(t) === 'MNQ';
const dirOf = (d) => (d === 1 || d === 'LONG' || d === 'BUY' ? 'LONG' : d === -1 || d === 'SHORT' || d === 'SELL' ? 'SHORT' : null);

/** Pure. rows = open ACTIVE rows on the MNQ busy list ({ id, setup_type }); positions = open order_placements rows on MNQ ({ setup_id, side, purpose, avg_fill_price,
 * filled_quantity }); price / adr may be null. Returns { busy, reason, stacked, holders, maxPnl, tightPts }. excludeId = the row being entered (the sweep's own row). */
export function decideStack({ direction, rows = [], positions = [], price = null, adr = null, excludeId = null, cfg = STACK_ONTO_WINNERS }) {
  const d = dirOf(direction); const out = (busy, reason, extra = {}) => ({ busy, reason, stacked: false, holders: [], maxPnl: null, tightPts: null, ...extra });
  if (!d) return out(true, 'NO_DIRECTION');
  const R = rows.filter((r) => r.id !== excludeId), P = positions.filter((p) => p.setup_id !== excludeId);
  if (R.some((r) => !String(r.setup_type).endsWith(`_${d}`))) return out(true, 'OPPOSITE_ROW');
  const want = d === 'LONG' ? 'BUY' : 'SELL';
  if (P.some((p) => p.purpose !== 'ENTRY' || p.side !== want)) return out(true, 'OPPOSITE_OR_EXIT_POSITION');
  if (!R.length && !P.length) return out(false, 'FLAT');
  const filled = new Set(P.filter((p) => Number(p.filled_quantity) > 0 && p.avg_fill_price != null && p.avg_fill_price !== '' && Number(p.avg_fill_price) > 0).map((p) => p.setup_id));   // review 12-17: Number(null) = 0 would read an unpriced long fill as ~27,000 pts ahead
  if (R.some((r) => !filled.has(r.id)) || P.some((p) => !filled.has(p.setup_id))) return out(true, 'PENDING_ENTRY');
  if (R.some((r) => !isStackSeatType(r.setup_type))) return out(true, 'OTHER_FAMILY_HOLDER');   // review 12-17: the tested book had only the six seats; a vacuum / tell / expiry / payrolls / retail holder keeps the one-position rule
  const live = new Set(R.map((r) => r.id));
  if (P.some((p) => !live.has(p.setup_id))) return out(true, 'EXITING_POSITION');   // a position whose row is no longer ACTIVE (exit in flight) or not on the busy list: never add to it
  if (price == null || price === '' || !Number.isFinite(Number(price)) || !(Number(price) > 0)) return out(true, 'STALE_PRICE');   // Number(null) = 0: a missing price must never read as 0 (a short would look hugely winning)
  if (adr == null || !(Number(adr) > 0)) return out(true, 'NO_ADR');
  const sgn = d === 'LONG' ? 1 : -1;
  const holders = P.map((p) => ({ setup_id: p.setup_id, fill: Number(p.avg_fill_price), pnl_pts: sgn * (Number(price) - Number(p.avg_fill_price)) }));
  const maxPnl = Math.max(...holders.map((h) => h.pnl_pts));
  if (holders.some((h) => !(h.pnl_pts > 0))) return out(true, 'HOLDER_NOT_WINNING', { holders, maxPnl });
  const tightPts = maxPnl >= cfg.triggerAdr * Number(adr) ? cfg.tightAdr * Number(adr) : null;
  return { busy: false, reason: tightPts ? 'STACK_TIGHT' : 'STACK', stacked: true, holders, maxPnl, tightPts };
}

/** Pure. The added trade's stop after the tight-stop rule: tightPts from its entry level, on the tick, never looser than its own stop. */
export function tightenedStop({ direction, entryLevel, stopLevel, tightPts, tick = 0.25 }) {
  const d = dirOf(direction), e = entryLevel == null || entryLevel === '' ? NaN : Number(entryLevel), s = stopLevel == null || stopLevel === '' ? NaN : Number(stopLevel);   // never Number(null) = 0
  if (!tightPts || !d || !Number.isFinite(e)) return Number.isFinite(s) ? s : null;
  const t = toTickPrice(d === 'LONG' ? e - tightPts : e + tightPts, tick);
  if (!Number.isFinite(s)) return t;
  return d === 'LONG' ? Math.max(s, t) : Math.min(s, t);
}

/** RTH ADR20 (09:30-15:59 high - low, the 20 latest sessions before today with >= adrMinBars bars; the book's own range, noise_band_momentum.adr20), cached per day (cv-044). */
const adrCache = { day: null, adr: null };
export async function rthAdr20(q = query, cfg = STACK_ONTO_WINNERS) {
  const day = (await q(`SELECT CURRENT_DATE::text AS d`)).rows[0].d;
  if (adrCache.day === day && adrCache.adr != null) return adrCache.adr;
  const r = await q(`WITH b AS (SELECT ts, high::float AS h, low::float AS l FROM price_bars_primary WHERE symbol = 'NQ'
        AND ts >= (CURRENT_DATE - $1::int)::timestamp AND ts < CURRENT_DATE::timestamp AND ts::time >= time '09:30' AND ts::time < time '16:00'),
      s AS (SELECT ts::date AS d, max(h) - min(l) AS rng, count(*) AS n FROM b WHERE extract(isodow FROM ts) < 6 GROUP BY 1 HAVING count(*) >= $2 ORDER BY 1 DESC LIMIT $3)
    SELECT avg(rng)::float AS adr, count(*)::int AS n FROM s`, [cfg.adrLookbackDays, cfg.adrMinBars, cfg.adrSessions]);
  const { adr, n } = r.rows[0] || {}; const ok = n === cfg.adrSessions && adr > 0 ? adr : null;
  if (ok) { adrCache.day = day; adrCache.adr = ok; }
  return ok;
}

/** The book's ADR20 (hr-022: the real function, not a copy): today's noise band reader value (noise_band_events.adr20, written by noise_band_live.py at each half-hour
 * check from 10:00), else (before the first check) rthAdr20 above, which runs ~0.35% from it (651.53 vs 653.84 on 2026-12-17; the reader keeps its own bar source).
 * Returns { adr, source } (adr null = fail closed). */
export async function bookAdr20(q = query, cfg = STACK_ONTO_WINNERS) {
  const r = (await q(`SELECT adr20::float AS a FROM noise_band_events WHERE trade_date = CURRENT_DATE AND adr20 > 0 ORDER BY id DESC LIMIT 1`)).rows[0];
  if (r && r.a > 0) return { adr: r.a, source: 'NOISE_BAND_READER' };
  const a = await rthAdr20(q, cfg);
  return { adr: a, source: a ? 'RTH_SQL_FALLBACK' : null };
}

/** The latest NQ minute close no older than priceMaxAgeMin (hr-014: never trust a price without a freshness check); null when stale. */
export async function freshNqPrice(q = query, cfg = STACK_ONTO_WINNERS) {
  const r = await q(`SELECT close::float AS c, ts::text AS ts FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`, [cfg.priceMaxAgeMin]);
  return r.rows[0] ? { price: r.rows[0].c, ts: r.rows[0].ts } : { price: null, ts: null };
}

/** Reads the open MNQ rows and positions, the fresh price and ADR20, and decides. Never throws: an error = busy ('ERROR'), the one-position answer. */
export async function stackCheck(direction, { root = 'NQ', excludeId = null, q = query, priceFn = freshNqPrice, adrFn = bookAdr20, cfg = STACK_ONTO_WINNERS } = {}) {
  try {
    if (BUSY_ROOT_OF(root) !== 'MNQ') return { busy: true, reason: 'NOT_MNQ', stacked: false, holders: [], maxPnl: null, tightPts: null };
    const sql = BUSY_SETUP_SQL.MNQ.replace(/^SELECT setup_type FROM/, 'SELECT id, setup_type FROM');
    const [rows, pos] = await Promise.all([q(sql), q(`SELECT setup_id, side, purpose, avg_fill_price::float AS avg_fill_price, filled_quantity FROM order_placements WHERE position_open = TRUE AND ${symbolIsRootSql('MNQ')}`)]);
    const needPx = rows.rows.some((r) => r.id !== excludeId) || pos.rows.some((p) => p.setup_id !== excludeId);
    const px = needPx ? await priceFn(q, cfg) : { price: null, ts: null }, A = needPx ? await adrFn(q, cfg) : null;
    const adr = A != null && typeof A === 'object' ? A.adr : A, adrSource = A != null && typeof A === 'object' ? A.source : null;
    return { ...decideStack({ direction, rows: rows.rows, positions: pos.rows, price: px.price, adr, excludeId, cfg }), price: px.price, priceTs: px.ts, adr, adrSource };
  } catch (err) {
    console.error(`[stackOntoWinners] stack check failed (busy, the one-position answer): ${err.message}`);
    return { busy: true, reason: 'ERROR', stacked: false, holders: [], maxPnl: null, tightPts: null };
  }
}

/** orderSweep hook, right before an entry goes out: for an opted-in MNQ seat that is ADDING to open same-side positions, apply the tight stop (never looser) and record
 * the decision in active_setups.stack_entry. Mutates row.stop_level when it tightens. Returns the decision (null when the switch is off / the type does not stack / flat). */
export async function applyStackTightStop(row, { q = query, checkFn = stackCheck, cfg = STACK_ONTO_WINNERS } = {}) {
  if (!cfg.enabled || !row || !isStackSeatType(row.setup_type)) return null;
  const dir = String(row.setup_type).endsWith('_LONG') ? 'LONG' : String(row.setup_type).endsWith('_SHORT') ? 'SHORT' : null;
  const sc = await checkFn(dir, { root: 'NQ', excludeId: row.id, q, cfg });
  if (sc.reason === 'FLAT') return null;
  // review 12-17: the sweep can retry a row for minutes (ENTRY_LOOKBACK_MINUTES), so a stack the seat approved may no longer qualify here: the caller turns block into a
  // SHADOW GUARD_STACK_RECHECK skip (never the wide-stop add rows 650 / 651 found worse).
  if (!sc.stacked) {
    console.log(`[stackOntoWinners] setup_id=${row.id} ${row.setup_type}: order-time re-check ${sc.reason}: entry refused (GUARD_STACK_RECHECK)`);
    return { mode: 'STACK_ONTO_WINNERS', reason: sc.reason, stacked: false, block: true, holders: sc.holders || [] };
  }
  const before = row.stop_level == null ? null : Number(row.stop_level);
  const after = tightenedStop({ direction: dir, entryLevel: row.entry_zone_low, stopLevel: before, tightPts: sc.tightPts });
  const rec = { mode: 'STACK_ONTO_WINNERS', reason: sc.reason, stacked: !!sc.stacked, holders: sc.holders, price: sc.price ?? null, price_ts: sc.priceTs ?? null, adr20: sc.adr ?? null, adr20_source: sc.adrSource ?? null,
    max_pnl_pts: sc.maxPnl, trigger_pts: sc.adr ? cfg.triggerAdr * sc.adr : null, tight_pts: sc.tightPts, stop_before: before, stop_after: after };
  try {
    const u = await q(`UPDATE active_setups SET stop_level = $2, stack_entry = $3::jsonb WHERE id = $1 AND status = 'ACTIVE' RETURNING id`, [row.id, after, JSON.stringify(rec)]);
    if (!u.rows || !u.rows.length) { console.log(`[stackOntoWinners] setup_id=${row.id}: row no longer ACTIVE, nothing recorded`); return { ...rec, recorded: false }; }
    if (after !== before) row.stop_level = after;
    console.log(`[stackOntoWinners] setup_id=${row.id} ${row.setup_type} ${sc.reason}: holders ${JSON.stringify(sc.holders.map((h) => [h.setup_id, Math.round(h.pnl_pts * 4) / 4]))}, ADR20 ${sc.adr?.toFixed?.(1)}, stop ${before} -> ${after}`);
  } catch (err) { console.error(`[stackOntoWinners] setup_id=${row.id}: could not record / tighten (entry keeps its own stop): ${err.message}`); }
  return rec;
}
