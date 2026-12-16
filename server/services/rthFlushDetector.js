// Live detector for RTH_FLUSH_LONG/SHORT -- docs/LIQUIDITY_ZONES_DEFENDED_LEVELS_SPEC.md sec
// 4.4-4.14. Modeled on minuteBarSignalDetector.js's shape (own poller, not the level-touch
// candidates array in acd.js -- this is a whole-session structural-break-then-consolidation
// pattern, not a price touching a fixed level).
//
// Mechanism: whichever fires first each RTH day -- an Initial Balance break (>=10:30 ET) or an
// overnight-high/low break (from 9:30 ET) -- becomes the trigger. The next 30 bars form a
// consolidation ("balance"); the trade enters when price closes 50pt beyond that balance, with a
// STRUCTURAL stop at the opposite balance edge (not a fixed point distance) and a flat,
// calibration-read target. sec 4.14: N=336, WR=66.1%, EV=$34.31/trade, clean+stable+rising --
// the best-supported RTH design found in the whole research thread. UNAFFECTED by the Globex
// session-boundary bug found 2026-08-27 (OPEN_DECISION
// globex_session_boundary_4to5pm_misattribution_bug) -- RTH sessions never cross a date boundary.
//
// No lookahead: trigger/balance/resolution are all computed from bars strictly at-or-before the
// current poll's latest bar. fired_at is set to the RESOLUTION bar's own timestamp (not NOW()),
// so a re-poll that recomputes the same day's already-found resolution harmlessly no-ops against
// active_setups' unique (trade_date, setup_type, fired_at) index rather than needing its own
// dedup logic.
//
// Stop/target: target is read live from OPTIMAL_STOP (never hardcoded, per CLAUDE.md's New Setup
// Type checklist). Stop is STRUCTURAL (opposite balance edge), computed per-instance -- the
// OPTIMAL_STOP row's own `optimal_stop` value is INFORMATIONAL ONLY (avg observed balance width,
// for the Setup Reference page), never read here for the actual live stop.
import { tagRotation65ptGateShadow } from './rotation65ptGateShadow.js';
import { query } from '../db.js';
import { dropToTimeline } from './acdShared.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';  // F33 (2026-11-11): from the defining modules, not the route file (broke a services -> route import cycle)
import { isInRthOpenDeadZone } from './acdShared.js';
import { getBetClass } from '../config/setupTypes.js';
import { computeBalanceAndResolution, RESOLUTION_THRESHOLD } from './flushMechanics.js';
import { checkStandardLiveGates } from './detectorLiveGates.js';

const EVAL_START_ET_MIN = 570; // 9:30 ET
const EVAL_END_ET_MIN = 690;   // 11:30 ET -- morning resolutions only (2026-12-15 10-yr + held-back audit: <11:30 ET carries ~100% of edge; >=11:30 ET is negative/flat)
const THRESH_ADR = 0.08;       // volatility-scaled breakout threshold (0.08 x causal NQ ADR20, matching 10-yr audit)
const MIN_STRUCT_STOP_ADR = 0.30; // skip narrow chop boxes (<=0.30 ADR20 was flat in 9-yr calib & -$24.5/tr, 0% green mos in held-back)
const T1_PLACEHOLDER_DIST = 1000; // unreachable placeholder so resolveSetupsByPrice() lets winners run to EOD (15:55 ET) instead of capping at a fixed point target
const BENCHED_SHADOW_REASON = 'BENCHED_MORNING_ON_EOD_SHADOW';

let _cache = { date: null, adr20: null, firedToday: false };

async function getCausalAdr20(tradeDateStr) {
  const { rows } = await query(`
    SELECT AVG(rng)::float AS adr20, COUNT(*)::int AS days FROM (
      SELECT ts::date AS d, MAX(high::float) - MIN(low::float) AS rng
      FROM price_bars_primary
      WHERE symbol = 'NQ' AND ts::date < $1
        AND EXTRACT(hour FROM ts)*60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      GROUP BY ts::date
      HAVING COUNT(*) >= 180
      ORDER BY d DESC
      LIMIT 20
    ) t
  `, [tradeDateStr]);
  const r = rows[0];
  return (r && r.days >= 10 && Number.isFinite(r.adr20) && r.adr20 > 0) ? r.adr20 : null;
}

export async function detectRthFlush(io) {
  try {
    const nowET = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
    const totalMins = nowET.getHours() * 60 + nowET.getMinutes();
    const tradeDateStr = nowET.toLocaleDateString('en-CA', { timeZone: 'America/New_York' });

    if (_cache.date !== tradeDateStr) _cache = { date: tradeDateStr, adr20: null, firedToday: false };
    if (totalMins < EVAL_START_ET_MIN || totalMins >= EVAL_END_ET_MIN) return;
    if (isInRthOpenDeadZone(totalMins)) return;
    if (_cache.firedToday) return;

    if (_cache.adr20 == null) _cache.adr20 = await getCausalAdr20(tradeDateStr);
    const adr20 = _cache.adr20;
    const resolutionThreshold = adr20 != null ? THRESH_ADR * adr20 : RESOLUTION_THRESHOLD;

    const barsQ = await query(`
      SELECT ts, open::float, high::float, low::float, close::float,
             COALESCE(bid_volume,0)+COALESCE(ask_volume,0) as volume,
             (EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts))::int as mod
      FROM price_bars_primary WHERE symbol='NQ' AND ts::date = $1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      ORDER BY ts ASC
    `, [tradeDateStr]);
    const sessBars = barsQ.rows;
    if (sessBars.length < 32) return; // need trigger + 30-bar balance + at least 1 resolution bar

    // 2026-12-15 audit (Looks 1567-1570): ONH/ONL break trigger only (IB trigger was flat in
    // 9-yr calib and -$42.1/tr in 19-mo held-back). Read ONH/ONL from level_prices (real overnight
    // session 18:00-09:29 ET, computed pre-market by scripts/compute_levels.js).
    const onQ = await query(`
      SELECT DISTINCT ON (level_name) level_name, price::float FROM level_prices
      WHERE trade_date <= $1 AND level_name IN ('ONH','ONL')
      ORDER BY level_name, trade_date DESC
    `, [tradeDateStr]);
    const onh = onQ.rows.find(r => r.level_name === 'ONH')?.price;
    const onl = onQ.rows.find(r => r.level_name === 'ONL')?.price;
    let triggerIdx = null;
    if (onh != null && onl != null) {
      for (let i = 0; i < sessBars.length; i++) {
        if (sessBars[i].close > onh || sessBars[i].close < onl) { triggerIdx = i; break; }
      }
    }
    if (triggerIdx === null) return;
    const triggerSource = 'ON';

    const postBars = sessBars.slice(triggerIdx + 1);
    const res = computeBalanceAndResolution(postBars, resolutionThreshold);
    if (!res) return; // not resolved yet (or never will be today)

    const long = res.resolutionDir === 'UP';
    const setupType = `RTH_FLUSH_${long ? 'LONG' : 'SHORT'}`;
    const entry = res.entryPrice; // the resolution bar's own close -- see flushMechanics.js's F3 comment
    const stop = res.stopPrice;
    // Skip narrow chop boxes (<=0.30 ADR20): flat in 9-yr calib, -$24.5/tr (0% green mos) in held-back.
    if (adr20 != null && Math.abs(entry - stop) <= MIN_STRUCT_STOP_ADR * adr20) {
      _cache.firedToday = true;
      return;
    }
    const target = long ? entry + T1_PLACEHOLDER_DIST : entry - T1_PLACEHOLDER_DIST;
    const resolutionBar = postBars[res.resolutionIdx];
    const firedAt = resolutionBar.ts.toISOString().slice(0, 16).replace('T', ' ') + ':00';
    const resolutionMod = resolutionBar.ts.getUTCHours() * 60 + resolutionBar.ts.getUTCMinutes();
    if (isInRthOpenDeadZone(resolutionMod)) return;
    if (resolutionMod >= EVAL_END_ET_MIN) return; // morning resolutions (<11:30 ET) only

    // Benched (2026-12-15): keep strictly SHADOW (zero live orders / never ACTIVE), firing
    // effectively on the Morning (<11:30 ET) + ON-break + >0.30 ADR20 box + EOD-hold variant.
    const live = { status: 'SHADOW', reason: BENCHED_SHADOW_REASON };
    const gateResult = await checkStandardLiveGates({ direction: long ? 'LONG' : 'SHORT', setupType });
    if (gateResult.forceShadow && gateResult.reason) {
      live.reason = gateResult.reason;
    }
    const expiresAt = `${tradeDateStr} 15:55:00`;
    const fireTags = await computeFireTags(tradeDateStr, 'RTH', totalMins);
    const ins = await query(`
      INSERT INTO active_setups (
        trade_date, setup_type, fired_at, expires_at, status, origin_status,
        entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label,
        price_at_detection, suppression_reason, ${FIRE_TAG_COLS.join(', ')}, bet_class
      ) VALUES ($1,$2,$3,$9,$6,$6,$4,$4,$5,$8,$10,$4,$7,
        ${FIRE_TAG_COLS.map((_, i) => `$${11 + i}`).join(', ')},
        $${11 + FIRE_TAG_COLS.length})
      ON CONFLICT DO NOTHING
      RETURNING id, trade_date, fired_at::text as fired_at, entry_zone_low, stop_level, t1_level, t1_label
    `, [tradeDateStr, setupType, firedAt, entry, stop, live.status, live.reason, target, expiresAt,
        `${triggerSource}-break (<11:30 ET, 0.08 ADR, >0.30 box), EOD hold`, ...fireTagValues(fireTags), getBetClass(setupType)]);

    if (ins.rows[0]) {
      // POC Gate tab (2026-10-25): these standalone detectors never tagged their rows with the 65pt-rotation AGREE/DISAGREE read, so they were invisible there. Observation-only.
      try { await tagRotation65ptGateShadow(ins.rows[0].id, long ? 'LONG' : 'SHORT'); } catch (_) {}
      try { await dropToTimeline(ins.rows[0]); } catch (_) {}
      _cache.firedToday = true;
      if (live.status === 'ACTIVE' && io) {
        io.emit('setup-fired', { setupId: ins.rows[0].id, setupType, entry, stop, target, direction: long ? 'LONG' : 'SHORT' });
      }
    } else {
      // Already inserted on an earlier poll (ON CONFLICT DO NOTHING no-op) -- stop re-querying today.
      _cache.firedToday = true;
    }
  } catch (err) {
    console.error('[rthFlushDetector] error:', err.message);
  }
}
