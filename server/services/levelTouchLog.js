// Level touch log (2026-12-17, user: "I just want it recorded as a touch if it bounces off the level").
//
// Level fades no longer write trade rows (LEVEL_FADE_ROWS_OFF, setupEligibility.js). The levels themselves are
// kept as a reference: this file records every time price comes to one of the fade levels and what it did there,
// in `level_touches` (one row per touch EPISODE, cv-005), so other setups and the user can ask "did this level hold
// today?". No order, no active_setups row.
//
// Episode definition (pure, `findTouchEpisodes`, replayable on any completed 1-min bars):
//   * a level is ARMED once a completed bar sits fully outside its band (low > L + band, or high < L - band); the
//     side of that bar is the approach side. A level that forms in the middle of the price (OR / IB at formation)
//     or that the session opens on top of is not a touch until price leaves and comes back.
//   * TOUCH = the first armed bar that reaches the band (low <= L + band and high >= L - band). band = the live
//     detectors' own proximity window (15 pt RTH nearLevels, Globex TOUCH).
//   * then walk forward on completed bars: BOUNCED = price gets bounce_pts away from the level on the approach side
//     before it gets break_pts through it; BROKE = the reverse; AMBIGUOUS = both inside the same bar; OPEN = not yet
//     decided; NO_DECISION = session ended undecided. bounce_pts / break_pts = the fade's own calibrated target /
//     stop for that level and side (OPTIMAL_STOP, else the level's mae_p75 / mfe, same as the old sibling rows), so
//     "bounced" means what a fade trade would have needed. "Away" is counted from the bar AFTER the touch bar (the
//     touch bar's own extreme can be pre-touch travel); "through" counts the touch bar too.
//   * max_through_pts is how far price traded beyond the level (negative = it turned that many points short of the level, inside
//     the band): filter on it for "traded right at the level" vs "came near it".
//   * after a resolution the level re-arms only after a completed bar fully outside the band again.
// Moving levels (RTH_VWAP, Globex VWAP) are skipped: replaying bars against today's VWAP would be lookahead.
import { query } from '../db.js';

export const LEVEL_TOUCH_LOG = { enabled: true, addedDate: '2026-12-17' };

const num = (v) => (v == null ? null : Number(v));

/**
 * Pure. bars: ascending completed 1-min bars [{ ts: 'YYYY-MM-DD HH:MM:SS', open, high, low, close }] (bar START stamps).
 * distancesFor(dir) -> { bouncePts, breakPts } with dir 'LONG' (approach from above) | 'SHORT' (from below).
 */
export function findTouchEpisodes(bars, level, { band, distancesFor, sessionClosed = false }) {
  const L = num(level);
  const out = [];
  if (!Number.isFinite(L) || !Array.isArray(bars) || bars.length === 0) return out;
  let armedSide = null; // 'FROM_ABOVE' | 'FROM_BELOW' | null
  let i = 0;
  while (i < bars.length) {
    const b = bars[i];
    const hi = num(b.high), lo = num(b.low);
    if (lo > L + band) { armedSide = 'FROM_ABOVE'; i++; continue; }
    if (hi < L - band) { armedSide = 'FROM_BELOW'; i++; continue; }
    if (!armedSide) { i++; continue; } // in the band without having come from outside it
    const dir = armedSide === 'FROM_ABOVE' ? 'LONG' : 'SHORT';
    const d = distancesFor(dir) || {};
    const bouncePts = num(d.bouncePts), breakPts = num(d.breakPts);
    if (!(bouncePts > 0) || !(breakPts > 0)) { armedSide = null; i++; continue; }
    const ep = { touchedTs: b.ts, approach: armedSide, dir, bouncePts, breakPts, priceAtTouch: num(b.close), outcome: 'OPEN', resolvedTs: null, maxAway: 0, maxThrough: -Infinity };
    let k = i;
    for (; k < bars.length; k++) {
      const h = num(bars[k].high), l = num(bars[k].low);
      const through = dir === 'LONG' ? L - l : h - L;
      const away = k === i ? 0 : (dir === 'LONG' ? h - L : L - l);
      if (through > ep.maxThrough) ep.maxThrough = through;
      if (away > ep.maxAway) ep.maxAway = away;
      const hitAway = away >= bouncePts, hitThrough = through >= breakPts;
      if (hitAway || hitThrough) {
        ep.outcome = hitAway && hitThrough ? 'AMBIGUOUS' : (hitAway ? 'BOUNCED' : 'BROKE');
        ep.resolvedTs = bars[k].ts;
        break;
      }
    }
    if (ep.outcome === 'OPEN' && sessionClosed) ep.outcome = 'NO_DECISION';
    ep.maxAway = Math.round(ep.maxAway * 100) / 100;
    ep.maxThrough = Math.round(ep.maxThrough * 100) / 100;
    out.push(ep);
    if (ep.outcome === 'OPEN' || ep.outcome === 'NO_DECISION') break;
    armedSide = null; // re-arm only from a bar fully outside the band
    i = k + 1;
  }
  return out;
}

/** Same name + same price -> one level; refTypeFor / distancesFor answer per side from the member that owns that side (else the first). */
export function mergeSameLevels(levels) {
  const groups = new Map();
  for (const lv of levels || []) {
    const k = `${lv.name}|${num(lv.level)}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(lv);
  }
  return [...groups.values()].map((g) => {
    if (g.length === 1) return g[0];
    const owner = (d) => g.find((lv) => lv.refTypeFor && lv.refTypeFor(d) != null) || g[0];
    return {
      name: g[0].name, level: g[0].level,
      refTypeFor: (d) => { const o = owner(d); return o.refTypeFor ? o.refTypeFor(d) : null; },
      distancesFor: (d) => owner(d).distancesFor(d),
    };
  });
}

// Write only what changed: key -> signature of the last row written (reset each new trade date).
const _written = new Map();
let _writtenDate = null;
const _lastPass = new Map(); // session -> last completed bar ts processed

/**
 * levels: [{ name, level, refTypeFor(dir) -> setup type, distancesFor(dir) }]. Fire-and-forget safe (never throws).
 */
export async function recordLevelTouches({ tradeDate, session, bars, levels, band, sessionClosed = false }) {
  try {
    if (!LEVEL_TOUCH_LOG.enabled || !tradeDate || !Array.isArray(bars) || bars.length === 0) return 0;
    const lastTs = bars[bars.length - 1].ts;
    const passKey = `${tradeDate}|${lastTs}|${sessionClosed ? 1 : 0}`;
    if (_lastPass.get(session) === passKey) return 0;
    _lastPass.set(session, passKey);
    if (_writtenDate !== tradeDate) { _written.clear(); _writtenDate = tradeDate; }
    // Merge entries that are the same level (same name and price): the Globex list carries some levels once per side (e.g. a _LONG and a _SHORT
    // overnight type under one levelName), which put the same (session, level, touched_at) key twice in one INSERT and failed the whole write
    // (2026-12-17 21:23, 'ON CONFLICT DO UPDATE command cannot affect row a second time'). Each side keeps its own type and calibrated distances.
    const rows = [];
    for (const lv of mergeSameLevels(levels)) {
      const eps = findTouchEpisodes(bars, lv.level, { band, distancesFor: lv.distancesFor, sessionClosed });
      for (const ep of eps) {
        const key = `${session}|${lv.name}|${ep.touchedTs}`;
        const sig = `${num(lv.level)}|${ep.outcome}|${ep.maxAway}|${ep.maxThrough}`;
        if (_written.get(key) === sig) continue;
        rows.push({ key, sig, lv, ep });
      }
    }
    if (rows.length === 0) return 0;
    const byKey = new Map(); for (const r of rows) byKey.set(r.key, r);   // backstop: one row per conflict key per statement
    if (byKey.size !== rows.length) { rows.length = 0; rows.push(...byKey.values()); }
    const vals = [];
    const params = [];
    for (const r of rows) {
      const p = params.length;
      vals.push(`($${p + 1}::date,$${p + 2},$${p + 3},$${p + 4}::numeric,$${p + 5}::timestamp,$${p + 6},$${p + 7}::numeric,$${p + 8}::numeric,$${p + 9},$${p + 10}::timestamp,$${p + 11}::numeric,$${p + 12}::numeric,$${p + 13}::numeric,$${p + 14})`);
      params.push(tradeDate, session, r.lv.name, num(r.lv.level), r.ep.touchedTs, r.ep.approach, r.ep.bouncePts, r.ep.breakPts, r.ep.outcome, r.ep.resolvedTs,
        r.ep.maxAway, r.ep.maxThrough, r.ep.priceAtTouch, r.lv.refTypeFor ? r.lv.refTypeFor(r.ep.dir) : null);
    }
    await query(`
      INSERT INTO level_touches (trade_date, session, level_name, level_price, touched_at, approach, bounce_pts, break_pts, outcome, resolved_at,
                                 max_away_pts, max_through_pts, price_at_touch, ref_setup_type)
      VALUES ${vals.join(',')}
      ON CONFLICT (trade_date, session, level_name, touched_at) DO UPDATE SET
        level_price = EXCLUDED.level_price, approach = EXCLUDED.approach, bounce_pts = EXCLUDED.bounce_pts, break_pts = EXCLUDED.break_pts,
        outcome = EXCLUDED.outcome, resolved_at = EXCLUDED.resolved_at, max_away_pts = EXCLUDED.max_away_pts,
        max_through_pts = EXCLUDED.max_through_pts, ref_setup_type = EXCLUDED.ref_setup_type, updated_at = NOW()`, params);
    for (const r of rows) _written.set(r.key, r.sig);
    return rows.length;
  } catch (e) {
    _lastPass.delete(session); // retry next pass
    console.error('[levelTouchLog] write failed:', e.message);
    return 0;
  }
}

/** Once per trade date (called from the RTH pass, when today's Globex session is over): OPEN touches of a finished session -> NO_DECISION.
 *  The Globex pass never sees its own close (detection switches to RTH at 09:30), and an RTH pass after 16:00 is not guaranteed. */
let _staleSweptFor = null;
export async function closeStaleTouches(todayEt) {
  if (_staleSweptFor === todayEt) return 0;
  _staleSweptFor = todayEt;
  try {
    const r = await query(`UPDATE level_touches SET outcome = 'NO_DECISION', updated_at = NOW()
      WHERE outcome = 'OPEN' AND ((session = 'RTH' AND trade_date < $1::date) OR (session = 'GLOBEX' AND trade_date <= $1::date))`, [todayEt]);
    return r.rowCount;
  } catch (e) {
    _staleSweptFor = null;
    console.error('[levelTouchLog] stale sweep failed:', e.message);
    return 0;
  }
}

/** RTH: allRthBarsRow.rows ({ et_min, open, high, low, close }) -> completed bars with a naive ts. */
export function rthBarsForTouchLog(tradeDate, rows, etMinNow) {
  const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}:00`;
  return (rows || []).filter((b) => b.et_min < etMinNow).map((b) => ({ ts: `${tradeDate} ${hhmm(b.et_min)}`, open: b.open, high: b.high, low: b.low, close: b.close }));
}

/** Globex: completed bars from the CME session start (both bounds, cv-009). Naive ET text timestamps. */
// Fetched at most once per wall-clock minute (the poll runs every 15 s; a new completed bar arrives once a minute); null = skip this pass.
let _globexFetchMinute = null;
export async function globexBarsForTouchLog(sessionStartNaive) {
  const minute = Math.floor(Date.now() / 60000);
  if (_globexFetchMinute === minute) return null;
  _globexFetchMinute = minute;
  const r = await query(`
    SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') AS ts, open::float, high::float, low::float, close::float
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < date_trunc('minute', NOW()::timestamp)
    ORDER BY ts`, [sessionStartNaive]);
  return r.rows;
}
