#!/usr/bin/env node
// Export MAJOR_PIVOT_DEFENDED_BREAK events using the REAL computeDefendedBreaks()
// across 2023-04..2026-11-25 EXCLUDING the sealed window 2025-05-17..2026-06-14.
// Outcome-blind: reads only price_bars_primary via computeDefendedBreaks() and
// checks event/entry parity against active_setups (2026-09-22..2026-11-25).

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';
import {
  computeDefendedBreaks,
  MAJOR_PIVOT_CONFIG,
  majorPivotIsGlobexMod,
} from '../../server/services/majorPivotDefendedBreakDetector.js';
import { isInNewEntryDeadZone, isInRthOpenDeadZone } from '../../server/services/acdShared.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '../..');
const OUT_PATH = path.join(ROOT, 'reports', 'major_pivot_j142_events.json');

const SEALED_START = '2025-05-17';
const SEALED_END = '2026-06-14';
const WINDOWS = [
  { era: 'PRE_SEAL', from: '2023-04-01', to: '2025-05-17' },
  { era: 'POST_SEAL', from: '2026-06-15', to: '2026-11-26' },
];

function modOf(tsStr) {
  const [, hms] = tsStr.split(' ');
  const [h, m] = hms.split(':').map(Number);
  return h * 60 + m;
}

function assertNonSealed(dateStr, label) {
  if (dateStr >= SEALED_START && dateStr <= SEALED_END) {
    throw new Error(`SEALED WINDOW VIOLATION in ${label}: ${dateStr}`);
  }
  if (dateStr >= '2026-11-26') {
    throw new Error(`POST-CUTOFF VIOLATION in ${label}: ${dateStr}`);
  }
}

async function main() {
  const events = [];
  for (const w of WINDOWS) {
    console.log(`Running computeDefendedBreaks(1.5, null, { from: '${w.from}', to: '${w.to}' }) [${w.era}]...`);
    const t0 = Date.now();
    const breaks = await computeDefendedBreaks(1.5, null, { from: w.from, to: w.to });
    console.log(`  done in ${((Date.now() - t0) / 1000).toFixed(1)}s: ${breaks.length} breaks`);

    for (const b of breaks) {
      const dateStr = b.entryTsStr.slice(0, 10);
      const closeDateStr = b.closeTsStr.slice(0, 10);
      assertNonSealed(dateStr, `entryTsStr (${w.era})`);
      assertNonSealed(closeDateStr, `closeTsStr (${w.era})`);

      const session = majorPivotIsGlobexMod(modOf(b.entryTsStr)) ? 'GLOBEX' : 'RTH';
      const cfg = MAJOR_PIVOT_CONFIG[session];
      const sign = b.direction === 'LONG' ? 1 : -1;
      const structDist = Math.abs(b.entryPrice - b.stopPrice);
      const stopDist = structDist * cfg.stopMult;
      const stop = b.entryPrice - sign * stopDist;
      const target = b.entryPrice + sign * cfg.targetMult * b.atr;
      const entryMod = modOf(b.closeTsStr);
      const deadZoneRth = session === 'RTH' && (isInNewEntryDeadZone(entryMod) || isInRthOpenDeadZone(entryMod));

      events.push({
        era: w.era,
        date: dateStr,
        entry_bucket_start: b.entryTsStr,
        entry_time: b.closeTsStr,
        side: sign,
        direction: b.direction,
        entry_price: b.entryPrice,
        stop,
        target,
        live_hold_min: cfg.holdMin,
        session,
        atr: b.atr,
        struct_dist: structDist,
        risk_pts: stopDist,
        streak: b.streak,
        pivot_price: b.pivotPrice,
        dead_zone_rth: deadZoneRth,
      });
    }
  }

  events.sort((a, b) => a.entry_time.localeCompare(b.entry_time));

  // Print N by year and session BEFORE any outcome
  const byYearSession = {};
  for (const e of events) {
    const yr = e.date.slice(0, 4);
    byYearSession[yr] ??= { RTH: 0, GLOBEX: 0, RTH_DZ: 0, TOTAL: 0 };
    byYearSession[yr][e.session] += 1;
    if (e.dead_zone_rth) byYearSession[yr].RTH_DZ += 1;
    byYearSession[yr].TOTAL += 1;
  }
  console.log('\n=== N by Year and Session (Outcome-Blind) ===');
  for (const yr of Object.keys(byYearSession).sort()) {
    const c = byYearSession[yr];
    console.log(`  ${yr}: TOTAL=${c.TOTAL} | RTH=${c.RTH} (dead_zone=${c.RTH_DZ}) | GLOBEX=${c.GLOBEX}`);
  }
  const totRth = events.filter(e => e.session === 'RTH').length;
  const totGlx = events.filter(e => e.session === 'GLOBEX').length;
  const totDz = events.filter(e => e.dead_zone_rth).length;
  console.log(`  ALL : TOTAL=${events.length} | RTH=${totRth} (dead_zone=${totDz}) | GLOBEX=${totGlx}`);

  // Parity check vs live active_setups (2026-09-22..2026-11-25)
  const liveRes = await query(`
    SELECT id, trade_date::text AS trade_date, setup_type, fired_at::text AS fired_at,
           expires_at::text AS expires_at, entry_zone_low::float AS entry_price,
           stop_level::float AS stop, t1_level::float AS target
    FROM active_setups
    WHERE setup_type LIKE 'MAJOR_PIVOT_DEFENDED_BREAK_%'
      AND trade_date >= '2026-09-22' AND trade_date <= '2026-11-25'
    ORDER BY fired_at, setup_type
  `);
  const liveRows = liveRes.rows;
  const overlapEvents = events.filter(e => e.date >= '2026-09-22' && e.date <= '2026-11-25' && !e.dead_zone_rth);
  const keyFn = (dt, dir) => `${dt}|${dir}`;
  const evMap = new Map(overlapEvents.map(e => [keyFn(e.entry_time, e.direction), e]));
  const liveMap = new Map(liveRows.map(r => [keyFn(r.fired_at, r.setup_type.endsWith('_LONG') ? 'LONG' : 'SHORT'), r]));

  const inLiveOnly = [];
  const inReplayOnly = [];
  const matched = [];
  let entryDiffs = 0, stopDiffs = 0, targetDiffs = 0;

  for (const [k, r] of liveMap.entries()) {
    const ev = evMap.get(k);
    if (!ev) {
      inLiveOnly.push({ key: k, id: r.id, entry: r.entry_price });
    } else {
      const ed = Math.abs(ev.entry_price - r.entry_price);
      const sd = Math.abs(ev.stop - r.stop);
      const td = Math.abs(ev.target - r.target);
      if (ed > 1e-6) entryDiffs++;
      if (sd > 1e-3) stopDiffs++;
      if (td > 1e-3) targetDiffs++;
      matched.push({ key: k, entry_diff: ed, stop_diff: sd, target_diff: td });
    }
  }
  for (const [k, ev] of evMap.entries()) {
    if (!liveMap.has(k)) {
      inReplayOnly.push({ key: k, session: ev.session, entry: ev.entry_price });
    }
  }

  const parity = {
    window: '2026-09-22..2026-11-25',
    live_rows: liveRows.length,
    replay_non_dz_rows: overlapEvents.length,
    matched: matched.length,
    in_live_only: inLiveOnly,
    in_replay_only: inReplayOnly,
    entry_diffs: entryDiffs,
    stop_diffs: stopDiffs,
    target_diffs: targetDiffs,
  };
  console.log('\n=== Parity vs live active_setups (2026-09-22..2026-11-25) ===');
  console.log(JSON.stringify(parity, null, 2));

  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.writeFileSync(OUT_PATH, JSON.stringify({
    generated_at: new Date().toISOString(),
    windows: WINDOWS,
    by_year_session: byYearSession,
    parity_vs_active_setups: parity,
    events,
  }, null, 2));
  console.log(`\nWrote ${events.length} events to ${OUT_PATH}`);
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
