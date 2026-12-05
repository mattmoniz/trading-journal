/**
 * Tests for Sim1 Automatic Step-Down (JOB J16):
 *   1. Criterion (a): CI90 upper < $0 demotes; CI90 upper >= $0 does not; < 20 fills -> INSUFFICIENT (no decision).
 *   2. A30* exclusion: none of the 12 SIM_FORWARD_TEST types are ever evaluated or touched by any SQL query.
 *   3. Criterion (c): would_demote_ev is log-only and NEVER enforces a demotion.
 *   4. Sticky demotion: once DEMOTED, never auto-re-promotes on subsequent runs.
 *   5. DB persistence: writes SIM1_STEPDOWN rows (fits VARCHAR(30) / VARCHAR(20)) without deleting rows.
 *   6. setupEligibility.js cache: DEMOTED types drop isMarketMechanicsSimExempt to false (fall back to SHADOW),
 *      read failures retain the last good demoted list and log an alarm (never auto-promote on error),
 *      and live read-only preload works against the real DB schema.
 */
import assert from 'node:assert/strict';
import { SIM1_TRADE_ROSTER as _TRADE_ROSTER } from '../server/services/setupEligibility.js';
// 2026-12-05 Sim1 trade roster (register row 319): this suite tests the mechanics UNDER the roster, so it runs with the roster off; scripts/test_sim1_trade_roster.mjs tests the roster.
_TRADE_ROSTER.enabled = false;
import pool from '../server/db.js';
import {
  SIGNAL_TYPE,
  computeStepdownDecisions,
  evaluateCriterionA,
  runSim1Stepdown,
} from './sim1_stepdown.mjs';
import {
  SIM_FORWARD_TEST,
  MARKET_MECHANICS_SIM1_EXCLUDED,
  isMarketMechanicsSimExempt,
  isLiveEligible,
  checkLiveRoster,
  preloadSim1Stepdown,
  refreshSim1StepdownCache,
  getSim1StepdownState,
  __setLiveRosterForTest,
  __setSim1StepdownForTest,
  __resetSim1StepdownForTest,
} from '../server/services/setupEligibility.js';

let passed = 0;
async function check(name, fn) {
  await fn();
  passed++;
  console.log('ok', name);
}

function mkFills(pnls, startDay = 1) {
  return pnls.map((pnl, i) => ({
    id: i + 1,
    trade_date: `2026-11-${String(startDay + (i % 10)).padStart(2, '0')}`,
    fired_at: `2026-11-${String(startDay + (i % 10)).padStart(2, '0')} 10:${String(i).padStart(2, '0')}:00`,
    pnl,
  }));
}

// 1. Criterion (a) CI90 upper < 0 demotes
await check('criterion (a): 20 fills with CI90 upper < $0 -> DEMOTED', () => {
  const fills = mkFills(Array.from({ length: 20 }, (_, i) => -40 - (i % 5)));
  const res = evaluateCriterionA(fills, 'OPEN_DRIVE_SHORT', { iters: 2000 });
  assert.equal(res.n, 20);
  assert.ok(res.ci90 && res.ci90[1] < 0, `expected ci90 upper < 0, got ${JSON.stringify(res.ci90)}`);
  assert.equal(res.demote, true);
  assert.equal(res.status, 'DEMOTED');
  assert.equal(res.reason, 'CI90_UPPER_BELOW_ZERO');
});

// 2. Criterion (a) CI90 upper >= 0 does not demote
await check('criterion (a): 20 fills with CI90 upper >= $0 -> OK (not demoted)', () => {
  // Alternating -10 and +12 across days: CI90 upper is clearly >= 0
  const fills = mkFills(Array.from({ length: 20 }, (_, i) => (i % 2 === 0 ? -10 : 12)));
  const res = evaluateCriterionA(fills, 'RTH_FLUSH_LONG', { iters: 2000 });
  assert.equal(res.n, 20);
  assert.ok(res.ci90 && res.ci90[1] >= 0, `expected ci90 upper >= 0, got ${JSON.stringify(res.ci90)}`);
  assert.equal(res.demote, false);
  assert.equal(res.status, 'OK');
});

// 2b. Edge case: slightly negative mean whose CI90 upper still spans >= 0 does not demote
await check('criterion (a): negative mean with CI90 upper >= $0 -> OK (no false demotion)', () => {
  const pnls = Array.from({ length: 20 }, (_, i) => (i % 4 === 0 ? 45 : -20)); // mean = -3.75, high variance spans 0
  const fills = mkFills(pnls);
  const res = evaluateCriterionA(fills, 'FAILED_AUCTION_LONG', { iters: 2000 });
  assert.equal(res.n, 20);
  assert.ok(res.ci90[1] >= 0, `expected ci90 upper >= 0, got ${JSON.stringify(res.ci90)}`);
  assert.equal(res.demote, false);
  assert.equal(res.status, 'OK');
});

// 3. < 20 fills -> no decision (INSUFFICIENT)
await check('criterion (a): < 20 fills -> INSUFFICIENT (no decision even if all negative)', () => {
  const fills = mkFills(Array.from({ length: 19 }, () => -100));
  const res = evaluateCriterionA(fills, 'GLOBEX_FLUSH_LONG', { iters: 2000 });
  assert.equal(res.n, 19);
  assert.equal(res.ci90, null);
  assert.equal(res.demote, false);
  assert.equal(res.status, 'INSUFFICIENT');
  assert.equal(res.reason, 'INSUFFICIENT_FILLS');
});

// 4. A30* types never evaluated and no query touches them
await check('A30* exclusion: none of the 12 SIM_FORWARD_TEST types appear in any SQL query or output', async () => {
  const queries = [];
  const a30List = [...SIM_FORWARD_TEST.keys()];
  const mockQuery = async (sql, params = []) => {
    queries.push({ sql, params });
    if (sql.includes('SELECT DISTINCT setup_type FROM active_setups')) {
      return { rows: [{ setup_type: 'OPEN_DRIVE_SHORT' }, { setup_type: 'BRACKET_BREAKOUT_LONG' }, ...a30List.map((t) => ({ setup_type: t }))] };
    }
    if (sql.includes("signal_type = 'SETUP_STATUS'") && sql.includes('DISTINCT signal_name')) {
      return { rows: [{ setup_type: 'RTH_FLUSH_LONG' }] };
    }
    if (sql.includes('SELECT DISTINCT signal_name')) {
      return { rows: [] };
    }
    return { rows: [] };
  };

  const out = await runSim1Stepdown({
    queryFn: mockQuery,
    dryRun: true,
    leaderboard: {
      market_mechanics: {
        grand_mean: 5,
        families: [],
        setups: [
          { setup_type: 'STOP_SWEEP_LONG', shrunk_mean: -99 },
          { setup_type: 'OPEN_DRIVE_LONG', shrunk_mean: -99 },
          { setup_type: 'OPEN_DRIVE_SHORT', shrunk_mean: 40 },
        ],
      },
    },
    modelRShadow: { rows: [] },
    iters: 500,
  });

  // Output must exclude all A30 types and BRACKET_BREAKOUT_
  for (const t of a30List) {
    assert.ok(!out.types.includes(t), `A30 type ${t} leaked into discovered types`);
    assert.ok(!out.results.some((r) => r.setup_type === t), `A30 type ${t} leaked into results`);
  }
  assert.ok(!out.types.includes('BRACKET_BREAKOUT_LONG'), 'MARKET_MECHANICS_SIM1_EXCLUDED must remain excluded');

  // Every query fetching fills / stepdown / setup_status must NOT pass any A30 type in its target list,
  // and discovery queries must explicitly exclude all 12 A30 types via != ALL($...).
  for (const q of queries) {
    if (q.sql.includes('FROM active_setups a')) {
      const targetTypes = q.params[0] || [];
      for (const t of a30List) {
        assert.ok(!targetTypes.includes(t), `A30 type ${t} passed to active_setups fills query!`);
      }
      assert.ok(q.sql.includes("a.fired_at >= $2::timestamp"), 'post-freeze fired_at filter required');
      assert.ok(q.sql.includes("a.is_cluster_primary IS TRUE"), 'cluster primary filter required');
      assert.ok(q.sql.includes("a.origin_status = 'ACTIVE'"), 'ACTIVE origin filter required');
    } else if (q.sql.includes('DISTINCT ON (signal_name)')) {
      const targetTypes = q.params.find((p) => Array.isArray(p)) || [];
      for (const t of a30List) {
        assert.ok(!targetTypes.includes(t), `A30 type ${t} passed to performance_audit query!`);
      }
    } else {
      // Discovery query must pass all 12 A30 types in the exclusion parameter
      const excl = q.params.find((p) => Array.isArray(p)) || [];
      for (const t of a30List) {
        assert.ok(excl.includes(t), `discovery query missing A30 exclusion for ${t}`);
      }
    }
  }
});

// 5. Criterion (c) never enforced + sticky demotion + criterion (b) reported
await check('criterion (c) is LOG-ONLY (never demotes); sticky demotion never auto-re-promotes', () => {
  const fillsByType = new Map([
    ['VWAP_RECLAIM_SHORT', mkFills(Array.from({ length: 20 }, (_, i) => (i % 2 === 0 ? -5 : 15)))],
    ['STACK_VOL_BREAK_LIVE_SHORT', mkFills(Array.from({ length: 5 }, () => 10))],
    ['RTH_FLUSH_SHORT', mkFills(Array.from({ length: 5 }, () => 50))],
  ]);
  const prevStepdownMap = new Map([
    ['RTH_FLUSH_SHORT', { status: 'DEMOTED', reason: 'CI90_UPPER_BELOW_ZERO' }],
  ]);
  const setupStatusMap = new Map([
    ['VWAP_RECLAIM_SHORT', 'SUPPRESS'],
  ]);
  const leaderboard = {
    market_mechanics: {
      grand_mean: 5,
      families: [],
      setups: [
        { setup_type: 'VWAP_RECLAIM_SHORT', shrunk_mean: -0.53 },
        { setup_type: 'STACK_VOL_BREAK_LIVE_SHORT', shrunk_mean: -2.91 },
      ],
    },
  };
  const modelRShadow = {
    rows: [{ setup_type: 'STACK_VOL_BREAK_LIVE_SHORT', decision: 'VAR_VETO', reason: 'ev_non_positive' }],
  };

  const rows = computeStepdownDecisions({
    types: ['VWAP_RECLAIM_SHORT', 'STACK_VOL_BREAK_LIVE_SHORT', 'RTH_FLUSH_SHORT'],
    fillsByType,
    prevStepdownMap,
    setupStatusMap,
    leaderboard,
    modelRShadow,
    iters: 1000,
  });

  const vwap = rows.find((r) => r.setup_type === 'VWAP_RECLAIM_SHORT');
  assert.equal(vwap.would_demote_ev, true);
  assert.equal(vwap.suppressed_by_setup_status, true);
  assert.equal(vwap.status, 'OK', 'criterion (c) and (b) must not demote SIM1_STEPDOWN when criterion (a) passes');

  const stack = rows.find((r) => r.setup_type === 'STACK_VOL_BREAK_LIVE_SHORT');
  assert.equal(stack.would_demote_ev, true);
  assert.equal(stack.status, 'INSUFFICIENT', 'criterion (c) must not override INSUFFICIENT');

  const sticky = rows.find((r) => r.setup_type === 'RTH_FLUSH_SHORT');
  assert.equal(sticky.status, 'DEMOTED', 'prior DEMOTED type must stay DEMOTED (never auto-re-promote)');
  assert.equal(sticky.sticky_demoted, true);
});

// 6. Persistence fits VARCHAR limits and never deletes rows
await check('persistence writes SIM1_STEPDOWN rows without DELETEs and fits VARCHAR limits', async () => {
  const executed = [];
  const mockQuery = async (sql, params = []) => {
    executed.push({ sql, params });
    assert.ok(!/^\s*DELETE\b/i.test(sql), 'must never DELETE rows');
    if (sql.includes('SELECT DISTINCT setup_type')) return { rows: [{ setup_type: 'OPEN_DRIVE_SHORT' }] };
    if (sql.includes('SELECT DISTINCT signal_name')) return { rows: [] };
    if (sql.includes('FROM active_setups a')) {
      return {
        rows: Array.from({ length: 20 }, (_, i) => ({
          id: i + 1,
          setup_type: 'OPEN_DRIVE_SHORT',
          trade_date: `2026-11-${String(10 + (i % 5)).padStart(2, '0')}`,
          fired_at: `2026-11-${String(10 + (i % 5)).padStart(2, '0')} 10:${String(i).padStart(2, '0')}:00`,
          broker_pnl: -30,
          actual_pnl: -30,
          pnl_source: 'BROKER',
          resolution: 'STOP_HIT',
          entry_side: 'SELL',
          entry_avg: 25000,
          exit_avg: 25014,
          filled_quantity: 1,
        })),
      };
    }
    return { rows: [] };
  };

  const out = await runSim1Stepdown({ queryFn: mockQuery, dryRun: false, leaderboard: null, modelRShadow: null, iters: 500 });
  const inserts = executed.filter((q) => /INSERT INTO performance_audit/i.test(q.sql));
  assert.ok(inserts.length >= 1, 'expected at least 1 performance_audit INSERT');
  assert.ok(SIGNAL_TYPE.length <= 30, 'signal_type fits VARCHAR(30)');
  const openDriveIns = inserts.find((q) => q.params[2] === 'OPEN_DRIVE_SHORT');
  assert.ok(openDriveIns, 'expected SIM1_STEPDOWN row for OPEN_DRIVE_SHORT');
  assert.equal(openDriveIns.params[1], 'SIM1_STEPDOWN');
  assert.equal(openDriveIns.params[5], 'DEMOTED');
  assert.ok(openDriveIns.params[5].length <= 20, 'recommendation fits VARCHAR(20)');
  assert.ok(out.demoted.includes('OPEN_DRIVE_SHORT'));
});

// 7. setupEligibility.js cache: DEMOTED falls back to SHADOW, read failure retains last list + logs alarm
await check('setupEligibility: DEMOTED drops MM exemption -> SHADOW; read failure keeps last list + logs alarm', async () => {
  const savedEnv = process.env.DTC_AUTO_REARM_SAFE;
  try {
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    __resetSim1StepdownForTest();
    __setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: '2026-11-22', ageDays: 0 });

    // Load clean empty stepdown list
    await refreshSim1StepdownCache({
      force: true,
      queryFn: async () => ({ rows: [] }),
      onAlarm: () => { throw new Error('should not alarm on success'); },
    });
    assert.equal(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT'), true);
    assert.equal(MARKET_MECHANICS_SIM1_EXCLUDED.has('BRACKET_BREAKOUT_'), true);
    assert.equal(isMarketMechanicsSimExempt('BRACKET_BREAKOUT_LONG'), false);

    // Load DEMOTED state for OPEN_DRIVE_SHORT
    await refreshSim1StepdownCache({
      force: true,
      queryFn: async () => ({
        rows: [
          { signal_name: 'OPEN_DRIVE_SHORT', recommendation: 'DEMOTED' },
          { signal_name: 'RTH_FLUSH_LONG', recommendation: 'OK' },
        ],
      }),
      onAlarm: () => { throw new Error('should not alarm on success'); },
    });

    assert.equal(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT'), false, 'demoted type loses MM Sim1 exemption');
    assert.equal(isMarketMechanicsSimExempt('RTH_FLUSH_LONG'), true, 'OK type keeps MM Sim1 exemption');

    // Verify falls back to SHADOW through checkLiveRoster and isLiveEligible
    __setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: '2026-11-22', ageDays: 0 });
    const lr = await checkLiveRoster('OPEN_DRIVE_SHORT');
    assert.equal(lr.blocked, true, 'demoted type blocked by empty LIVE_ROSTER');
    assert.equal(
      isLiveEligible('OPEN_DRIVE_SHORT', {
        suppressedSetups: new Set(),
        dowSuppressToday: new Set(),
        knownTypes: new Set(['OPEN_DRIVE_SHORT']),
      }),
      false,
      'demoted type falls back to SHADOW in isLiveEligible'
    );

    // Read failure must keep the last good demoted list AND log an alarm (never auto-promote on error!)
    let alarmed = 0;
    let alarmMsg = null;
    await refreshSim1StepdownCache({
      force: true,
      queryFn: async () => { throw new Error('simulated DB outage'); },
      onAlarm: (err) => { alarmed++; alarmMsg = err.message; },
    });
    assert.equal(alarmed, 1, 'alarm must be logged on SIM1_STEPDOWN read failure');
    assert.match(alarmMsg, /simulated DB outage/);
    assert.equal(getSim1StepdownState().demoted.has('OPEN_DRIVE_SHORT'), true, 'last good demoted list kept on error');
    assert.equal(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT'), false, 'demoted type must NOT auto-promote on error');
  } finally {
    __resetSim1StepdownForTest();
    if (savedEnv === undefined) delete process.env.DTC_AUTO_REARM_SAFE;
    else process.env.DTC_AUTO_REARM_SAFE = savedEnv;
  }
});

// 8. Real DB read-only preload check (verifies SQL syntax/schema against live PostgreSQL)
await check('live DB read-only preloadSim1Stepdown runs against real schema', async () => {
  __resetSim1StepdownForTest();
  await preloadSim1Stepdown({ onAlarm: (e) => { throw e; } });
  const st = getSim1StepdownState();
  assert.equal(st.loaded, true);
  assert.equal(st.lastError, null);
  __setSim1StepdownForTest([]);
});

console.log(`all ${passed} checks passed`);
await pool.end();
process.exit(0);
