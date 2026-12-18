#!/usr/bin/env node
// Tests for the Sim1 trade roster (setupEligibility.SIM1_TRADE_ROSTER, register row 319, docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md) and its wiring into row creation
// (isSimForwardTest / isMarketMechanicsSimExempt / checkLiveRoster), sim1SwitchGate (isPromotableShadowRow, passesSwitchHardSafetyGates, evaluateSwitchDecision),
// odteOrbOrders.decideEntry and the order gate's refusal. No DB writes, no network. The order-path harness tests the sweep, the collar exemption and the ODTE service end to end.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  SIM1_FADE_LOG_ONLY, SIM1_TRADE_ROSTER, SIM_FORWARD_TEST, __resetSim1StepdownForTest, __setLiveRosterForTest, __setSim1StepdownForTest, checkLiveRoster, isMarketMechanicsSimExempt,
  isSim1RosterLogOnly, isSimForwardTest,
} from '../server/services/setupEligibility.js';
import {
  __resetSim1SwitchForTest, __setSim1SwitchConfigForTest, deriveSwitchUnit, evaluateSwitchDecision, expectedSwitchSessionDate, isPromotableShadowRow, isSim1SwitchExempt, passesSwitchHardSafetyGates,
} from '../server/services/sierraChart/sim1SwitchGate.js';
import { decideEntry } from '../server/services/odteOrbOrders.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { isOpenHalfHourType } from '../server/config/setupTypes.js';
import { cleanStreak, forwardReadMonitor, leakFrom, renderReview, sim1RosterReview, strongOpenExecution } from './lib/sim1RosterReview.mjs';
import { MARKER, RESULT, decisionFor, nextStep } from './handoff/fade_short_read_when_due.mjs';

let passed = 0;
async function check(name, fn) { await fn(); passed++; console.log(`ok  ${name}`); }
const saved = { prof: process.env.DTC_AUTO_REARM_SAFE, roster: SIM1_TRADE_ROSTER.enabled, fade: SIM1_FADE_LOG_ONLY.enabled };
const ROSTER = [...SIM1_TRADE_ROSTER.types.keys()];
const OFF_FORWARD = ['STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT', 'OPEN_DRIVE_LONG'];
const FADES_LEFT = ['IB_HIGH_FADE_SHORT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'PD_LOW_FADE_SHORT'];   // left the forward test 2026-12-17 (user: level fades off)
const OFF_OTHER = ['ODTE_ORB_LONG', 'ODTE_ORB_SHORT', 'AMT_TELL_SHORT', 'VACUUM_EXP_LONG', 'OPEN_DRIVE_SHORT', 'OPENING_DRIVE_15MIN_SHORT', 'TRT_LONG', 'VWAP_MAGNET_SHORT', 'RTH_FLUSH_LONG', 'FAILED_AUCTION_LONG', 'PD_VAH_FADE_SHORT', 'GLOBEX_VWAP_FADE_LONG'];
const flush = { id: 1, setup_type: 'RTH_FLUSH_LONG', is_rth: true, is_cluster_primary: true, status: 'SHADOW', fired_at: '2026-11-30 10:20:00', price_at_detection: '21000', entry_zone_low: '21000', entry_zone_high: '21000', t1_level: '21030', stop_level: '20980', suppression_reason: 'LIVE_ROSTER_UNAVAILABLE' };
const noL1 = async () => ({ blocked: false, reason: null, detail: 'test: gate off' });

try {
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  __setSim1StepdownForTest([]);
  __setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: '2026-11-30', ageDays: 0 });

  await check('the roster: the strong open (both sides), the break and run (two ranges, both sides) and the grind-up trial seat, nothing else (the Globex VWAP fade short left on 2026-12-06: its read said BACK TO SHADOW); each entry says why it trades and when it leaves, with no figure in it (hr-019)', () => {
    assert.equal(SIM1_TRADE_ROSTER.enabled, true, 'on by default'); assert.equal(SIM1_TRADE_ROSTER.reason, 'GUARD_SIM1_ROSTER'); assert.ok(SIM1_TRADE_ROSTER.reason.startsWith('GUARD_'), 'a GUARD_ reason is never promotable and is excluded from the promotion query');
    assert.deepEqual(ROSTER.slice().sort(), ['BREAK_RETEST_IB_LONG', 'BREAK_RETEST_ON_LONG', 'BREAK_RUN_IB_LONG', 'BREAK_RUN_IB_SHORT', 'BREAK_RUN_ON_LONG', 'BREAK_RUN_ON_SHORT', 'CRUDE_API_LONG', 'CRUDE_API_SHORT', 'EXPIRY_FRIDAY_MES_SHORT', 'EXPIRY_FRIDAY_SHORT', 'EXPIRY_WEEK_AM_LONG', 'EXPIRY_WEEK_AM_MES_LONG', 'GAP_REVERSAL_LONG', 'GAP_REVERSAL_SHORT', 'GOLD_AUCTION_SHORT', 'GOLD_MONTH_LONG', 'GOLD_MONTH_SHORT', 'GRIND_UP_LONG', 'NOISE_BAND_LONG', 'NOISE_BAND_SHORT', 'OOB_ORB_LONG', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT', 'OOB_ORB_SHORT', 'PAYROLLS_AM_M2K_LONG', 'PAYROLLS_AM_M2K_SHORT', 'PAYROLLS_AM_MES_LONG', 'PAYROLLS_AM_MES_SHORT', 'PAYROLLS_AM_NQ_LONG', 'PAYROLLS_AM_NQ_SHORT', 'RETAIL_EVE_MES_LONG', 'RETAIL_EVE_NQ_LONG', 'STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT', 'VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT', 'VOL_CONTROL_CLOSE_SHORT']);   // BREAK_RUN_ joined 2026-12-05 (row 328); GRIND_UP_LONG 2026-12-06 (row 336); VOL_CONTROL_CLOSE_ NQ + MES 2026-12-08 (row 400); OOB_ORB_ NQ + MES 2026-12-12 (Sim1 prop-mirror); GAP_REVERSAL_ x2 2026-12-14 (row 519, gapReversalOrders.js, enabled); GOLD_AUCTION_SHORT 2026-12-14 (rows 514 / 536, goldAuctionOrders.js, enabled); CRUDE_API_ x2 2026-12-14 (row 542, crudeApiOrders.js, enabled); GOLD_MONTH_ 2026-12-13 (row 392, goldMonthOrders.js, shipped enabled:false); EXPIRY_ x4 2026-12-14 (row 487, expiryWeekOrders.js, shipped enabled:false); RETAIL_EVE_ x2 2026-12-15 (row 598, retailEveOrders.js, shipped enabled:false)
    assert.deepEqual([...SIM1_TRADE_ROSTER.types].filter(([, m]) => m.trial === true).map(([t]) => t).sort(), ['BREAK_RETEST_IB_LONG', 'BREAK_RETEST_ON_LONG', 'CRUDE_API_LONG', 'CRUDE_API_SHORT', 'EXPIRY_FRIDAY_MES_SHORT', 'EXPIRY_FRIDAY_SHORT', 'EXPIRY_WEEK_AM_LONG', 'EXPIRY_WEEK_AM_MES_LONG', 'GAP_REVERSAL_LONG', 'GAP_REVERSAL_SHORT', 'GOLD_AUCTION_SHORT', 'GOLD_MONTH_LONG', 'GOLD_MONTH_SHORT', 'GRIND_UP_LONG', 'NOISE_BAND_LONG', 'NOISE_BAND_SHORT', 'OOB_ORB_LONG', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT', 'OOB_ORB_SHORT', 'PAYROLLS_AM_M2K_LONG', 'PAYROLLS_AM_M2K_SHORT', 'PAYROLLS_AM_MES_LONG', 'PAYROLLS_AM_MES_SHORT', 'PAYROLLS_AM_NQ_LONG', 'PAYROLLS_AM_NQ_SHORT', 'RETAIL_EVE_MES_LONG', 'RETAIL_EVE_NQ_LONG', 'VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT', 'VOL_CONTROL_CLOSE_SHORT'], 'the trial seats (grind-up; retest add-on; vol-control close NQ + MES; OOB_ORB NQ + MES; expiry-week x4; payrolls-morning x6; retail-sales eve x2), each marked');   // a trial has not passed a test: the map must say so (roster design section 5)
    assert.match(SIM1_TRADE_ROSTER.types.get('GRIND_UP_LONG').why, /TRIAL/); assert.match(SIM1_TRADE_ROSTER.types.get('GRIND_UP_LONG').name, /trial/i);
    for (const [t, m] of SIM1_TRADE_ROSTER.types) { for (const k of ['name', 'since', 'why', 'leaves']) assert.ok(typeof m[k] === 'string' && m[k].length > 3, `${t}.${k}`); assert.ok(!/[+-]?\d+\.\d+|\d+%|\$\s?\d/.test(m.why), `${t}: no figure in the live map`); }
    for (const t of ROSTER) assert.ok(isSim1SwitchExempt(t), `${t} is switch-exempt, so it needs no promotion to trade`);
    assert.ok(ROSTER.filter(isOpenHalfHourType).length === 2 && !SIM_FORWARD_TEST.has('GLOBEX_VWAP_FADE_SHORT') && !SIM1_TRADE_ROSTER.types.has('GLOBEX_VWAP_FADE_SHORT'), 'the fade short left both maps on its read');
  });

  await check('predicate: every type off the roster, no roster type, no empty value; enabled:false turns it off', () => {
    for (const t of ROSTER) assert.equal(isSim1RosterLogOnly(t), false, t);
    for (const t of [...OFF_FORWARD, ...FADES_LEFT, ...OFF_OTHER]) assert.equal(isSim1RosterLogOnly(t), true, t);
    for (const t of SIM_FORWARD_TEST.keys()) assert.equal(isSim1RosterLogOnly(t), true, `forward-test type ${t}`);
    assert.equal(isSim1RosterLogOnly('GLOBEX_VWAP_FADE_SHORT'), true, 'off the roster since its read');
    for (const t of ['', null, undefined, 7]) assert.equal(isSim1RosterLogOnly(t), false, String(t));
    SIM1_TRADE_ROSTER.enabled = false; for (const t of OFF_OTHER) assert.equal(isSim1RosterLogOnly(t), false); SIM1_TRADE_ROSTER.enabled = true;
  });

  await check('row creation: an off-roster forward-test or market-mechanics type is no longer exempt from the empty live roster (written SHADOW); the roster type still is; the forward-test map is untouched (results stay hidden)', async () => {
    assert.equal(isSimForwardTest('GLOBEX_VWAP_FADE_SHORT'), false); assert.equal((await checkLiveRoster('GLOBEX_VWAP_FADE_SHORT')).blocked, true, 'the fade short is written SHADOW since it left on its read (2026-12-06)');
    for (const t of OFF_FORWARD) { assert.equal(isSimForwardTest(t), false, t); assert.equal(isMarketMechanicsSimExempt(t), false, t); assert.equal((await checkLiveRoster(t)).blocked, true, t); assert.ok(SIM_FORWARD_TEST.has(t), `${t} stays in the map`); }
    for (const t of FADES_LEFT) { assert.equal(SIM_FORWARD_TEST.has(t), false, `${t} left the forward test (2026-12-17)`); assert.equal(isSimForwardTest(t), false, t); assert.equal((await checkLiveRoster(t)).blocked, true, t); }
    for (const t of ['OPEN_DRIVE_SHORT', 'OPENING_DRIVE_15MIN_SHORT', 'RTH_FLUSH_LONG', 'FAILED_AUCTION_LONG']) { assert.equal(isMarketMechanicsSimExempt(t), false, t); assert.equal((await checkLiveRoster(t)).blocked, true, t); }
    SIM1_TRADE_ROSTER.enabled = false;
    try { assert.equal(isSimForwardTest('STOP_SWEEP_LONG'), true, 'kill switch restores the forward test'); assert.equal(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT'), true); assert.equal((await checkLiveRoster('STOP_SWEEP_LONG')).blocked, false); }
    finally { SIM1_TRADE_ROSTER.enabled = true; }
  });

  await check('a SHADOW row of an off-roster type is never promotable; the hard gates refuse it with the roster reason; a fade keeps the fade reason', async () => {
    assert.equal(isPromotableShadowRow(flush), false);
    SIM1_TRADE_ROSTER.enabled = false; assert.equal(isPromotableShadowRow(flush), true, 'kill switch: promotable again'); SIM1_TRADE_ROSTER.enabled = true;
    const now = new Date('2026-11-30T15:20:00Z');
    const r = await passesSwitchHardSafetyGates(flush, { now, refreshStepdown: false }); assert.equal(r.passed, false); assert.equal(r.reason, 'GUARD_SIM1_ROSTER');
    const f = await passesSwitchHardSafetyGates({ ...flush, setup_type: 'PD_VAL_FADE_LONG' }, { now, refreshStepdown: false }); assert.equal(f.reason, 'GUARD_FADE_LOG_ONLY');
  });

  await check('evaluateSwitchDecision: an exempt off-roster type is refused at once; a roster type stays EXEMPT; an ON-unit type gets the roster reason LAST (a benched one keeps the bench, an ON fade keeps the fade reason); kill switch', async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'roster-')), now = new Date('2026-11-30T15:20:00Z'), sd = expectedSwitchSessionDate(now);
    const dPath = path.join(tmp, 'd.jsonl'), tPath = path.join(tmp, 't.json'), ePath = path.join(tmp, 'e.jsonl');
    const U = (t) => deriveSwitchUnit(t, true);
    fs.writeFileSync(dPath, [[U('RTH_FLUSH_LONG'), 'ON'], [U('VWAP_RECLAIM_SHORT'), 'BENCHED'], [U('PD_VAL_FADE_LONG'), 'ON']].map(([unit, state]) => JSON.stringify({ session_date: sd, unit, state })).join('\n') + '\n');
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sd, pools: { 'MARKET_MECHANICS|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 }, 'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __resetSim1SwitchForTest(); __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    const opts = { now, closedTradesByUnitSession: new Map([[`${sd}|true`, []]]), expansionFadeGateFn: noL1 };
    for (const t of [...OFF_FORWARD, 'ODTE_ORB_LONG', 'AMT_TELL_SHORT', 'VACUUM_EXP_LONG']) {
      assert.ok(isSim1SwitchExempt(t), `${t} is switch-exempt`);
      const d = await evaluateSwitchDecision({ ...flush, setup_type: t }, opts); assert.equal(d.allow, false, t); assert.equal(d.decision, 'ROSTER_LOG_ONLY'); assert.equal(d.suppressionReason, 'GUARD_SIM1_ROSTER');
    }
    for (const t of ROSTER) { const d = await evaluateSwitchDecision({ ...flush, setup_type: t }, opts); assert.equal(d.allow, true, t); assert.equal(d.decision, 'EXEMPT'); }
    const on = await evaluateSwitchDecision(flush, opts); assert.equal(on.allow, false); assert.equal(on.decision, 'ROSTER_LOG_ONLY'); assert.equal(on.suppressionReason, 'GUARD_SIM1_ROSTER'); assert.equal(on.unit, U('RTH_FLUSH_LONG'));
    const bench = await evaluateSwitchDecision({ ...flush, setup_type: 'VWAP_RECLAIM_SHORT', stop_level: '21020', t1_level: '20970' }, opts); assert.equal(bench.suppressionReason, 'GUARD_SWITCH_BENCH');
    const fade = await evaluateSwitchDecision({ ...flush, setup_type: 'PD_VAL_FADE_LONG' }, opts); assert.equal(fade.suppressionReason, 'GUARD_FADE_LOG_ONLY');
    SIM1_TRADE_ROSTER.enabled = false;
    try {
      const off = await evaluateSwitchDecision(flush, opts); assert.equal(off.allow, true, 'kill switch: the ON-unit type trades again'); assert.equal(off.decision, 'ON');
      const ex = await evaluateSwitchDecision({ ...flush, setup_type: 'STOP_SWEEP_LONG' }, opts); assert.equal(ex.decision, 'EXEMPT');
    } finally { SIM1_TRADE_ROSTER.enabled = true; }
    __resetSim1SwitchForTest(); fs.rmSync(tmp, { recursive: true, force: true });
  });

  await check('ODTE ORB: a signal that would have traded is written SHADOW with the roster reason, as the LAST check (every other skip, and the regime gate, keeps its own label)', () => {
    const sig = { setupType: 'ODTE_ORB_LONG' }, live = { dayFlag: true, ageSec: 5, capState: { ok: true, capExceeded: false }, simProfile: true, stepdownDemoted: false, busyOpposite: false, regimeBlocked: false, eventBlackout: false, armed: true, disabled: false };
    assert.deepEqual(decideEntry(sig, live), { action: 'ACTIVE', suppressionReason: null });
    assert.deepEqual(decideEntry(sig, { ...live, rosterLogOnly: true }), { action: 'SHADOW', suppressionReason: 'GUARD_SIM1_ROSTER' });
    assert.deepEqual(decideEntry(sig, { ...live, rosterLogOnly: true, regimeBlocked: true }), { action: 'SHADOW', suppressionReason: 'GUARD_ODTE_BALANCE' });
    for (const [k, v, why] of [['dayFlag', false, 'NON_FLAGGED_DAY'], ['stepdownDemoted', true, 'SIM1_STEPDOWN'], ['busyOpposite', true, 'OPPOSITE_POSITION_OPEN'], ['eventBlackout', true, 'SKIPPED_EVENT'], ['armed', false, 'SKIPPED_DISARMED'], ['disabled', true, 'SKIPPED_DISABLED']]) {
      assert.equal(decideEntry(sig, { ...live, rosterLogOnly: true, [k]: v }).suppressionReason, why, k);
    }
  });

  await check('the order gate refuses an off-roster type FIRST on a simulated profile (before the kill switch, with no DB read)', async () => {
    for (const t of [...OFF_FORWARD, ...OFF_OTHER]) { const e = await isOrderEligible(t, null); assert.equal(e.eligible, false, t); assert.match(e.reason, /^GUARD_SIM1_ROSTER: /, `${t}: ${e.reason}`); }
  });

  await check('weekly review, pure parts: a strong-open entry is clean only as a market order filled before 10:00:00 with a stop; the fill gap is signed against the trade; the clean run counts back from the latest trade and skips are not trades', () => {
    const base = { setup_type: 'STRONG_OPEN_LONG', trade_date: '2026-12-07', ref_px: 27500, entry_status: 'FILLED', order_type: 'MARKET', fill_px: 27502.5, submitted_at: '2026-12-07 09:59:05', broker_time: '2026-12-07 09:59:06', stops: 1 };
    const ok = strongOpenExecution(base); assert.equal(ok.clean, true); assert.equal(ok.gapPts, 2.5); assert.equal(ok.entryAt, '09:59:06'); assert.equal(ok.side, 'LONG');
    assert.equal(strongOpenExecution({ ...base, setup_type: 'STRONG_OPEN_SHORT' }).gapPts, -2.5, 'a short filled above the reference got the better price');
    assert.equal(strongOpenExecution({ ...base, broker_time: '2026-12-07 10:00:35' }).clean, false, 'filled after 10:00:00');
    assert.equal(strongOpenExecution({ ...base, order_type: 'LIMIT' }).clean, false, 'a resting limit is not the tested trade');
    assert.equal(strongOpenExecution({ ...base, stops: 0 }).clean, false, 'no stop');
    assert.equal(strongOpenExecution({ ...base, entry_status: 'OPEN', fill_px: null }).clean, false, 'not filled');
    const skip = strongOpenExecution({ ...base, entry_status: null, fill_px: null, suppression_reason: 'GUARD_OPPOSITE_POSITION', stops: 0 }); assert.equal(skip.traded, false); assert.equal(skip.skipped, 'GUARD_OPPOSITE_POSITION');
    const bad = strongOpenExecution({ ...base, stops: 0 });
    assert.equal(cleanStreak([ok, ok, skip, ok]), 3, 'a skip neither counts nor breaks the run'); assert.equal(cleanStreak([ok, bad, ok, ok]), 2, 'a trade that was not clean resets it'); assert.equal(cleanStreak([]), 0);
  });

  await check('a type that LEFT the roster: its orders before the leave time are not a leak, later ones are; every left type is off the roster now; the paper account refuses it from its first session off', async () => {
    const live = `${SIM1_TRADE_ROSTER.addedDate} 00:00:00`, gone = SIM1_TRADE_ROSTER.left.get('GLOBEX_VWAP_FADE_SHORT');
    assert.equal(leakFrom('GLOBEX_VWAP_FADE_SHORT', live), '2026-12-06 22:16:04'); assert.equal(leakFrom('STOP_SWEEP_SHORT', live), live, 'a type that was never on the roster leaks from the roster\'s start');
    assert.equal(leakFrom('X', '2026-12-05 00:00:00', new Map([['X', { until: '2026-12-01 10:00:00' }]])), '2026-12-05 00:00:00', 'a leave time before the roster\'s start never moves the line earlier');
    assert.ok('2026-12-06 21:00:15' < leakFrom('GLOBEX_VWAP_FADE_SHORT', live) && '2026-12-06 22:30:00' >= leakFrom('GLOBEX_VWAP_FADE_SHORT', live), 'Sunday evening\'s three orders are before the line; an order after the restart is past it');
    for (const t of SIM1_TRADE_ROSTER.left.keys()) assert.ok(!SIM1_TRADE_ROSTER.types.has(t) && isSim1RosterLogOnly(t), `${t} is off the roster now`);
    assert.ok(gone.fromSession > gone.until.slice(0, 10), 'refused on paper from the session after the one it left in');
  });

  await check('weekly review on scripted rows: an order from an off-roster type is a LEAK, a trigger with no order and no reason is a FAIL, a session with no reader record is a FAIL, roster orders are not; nothing in the payload or the report carries a result', async () => {
    const q = async (sql) => {
      if (/date_trunc\('week'/.test(sql)) return { rows: [{ start: '2026-12-06 18:00:00', end: '2026-12-11 17:00:00', through: '2026-12-11 17:00:00', at: '2026-12-12 08:00:00' }] };
      if (/GROUP BY 1 ORDER BY 2 DESC/.test(sql) && /order_placements o JOIN/.test(sql)) return { rows: [{ setup_type: 'STRONG_OPEN_LONG', orders: 2, filled: 2, after_live: 2 }, { setup_type: 'STOP_SWEEP_SHORT', orders: 1, filled: 1, after_live: 1 }] };
      if (/LEFT JOIN order_placements e/.test(sql)) return { rows: [
        { id: 1, setup_type: 'STRONG_OPEN_LONG', origin_status: 'ACTIVE', suppression_reason: null, trade_date: '2026-12-07', ref_px: 27500, entry_status: 'FILLED', order_type: 'MARKET', fill_px: 27501, submitted_at: '2026-12-07 09:59:05', broker_time: null, stops: 1, skip_reason: null },
        { id: 2, setup_type: 'STRONG_OPEN_LONG', origin_status: 'ACTIVE', suppression_reason: null, trade_date: '2026-12-09', ref_px: 27600, entry_status: null, order_type: null, fill_px: null, submitted_at: null, broker_time: null, stops: 0, skip_reason: null },
      ] };
      if (/FROM open_half_hour_events/.test(sql)) return { rows: ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10'].map((d) => ({ d, action: d === '2026-12-08' ? 'NO_TRADE' : 'LONG', state: 'x', link_status: 'x' })) };
      if (/FROM break_run_events/.test(sql)) return { rows: [['2026-12-07', 'ON', 'OK', 'LINKED', true, 1, false, false], ['2026-12-07', 'IB', 'OK', 'SKIPPED_BUSY', true, 1, true, true], ['2026-12-08', 'ON', 'NO_BREAK', 'NO_BREAK', false],
        ['2026-12-08', 'IB', 'OK', null, false, 1, true, false], ['2026-12-09', 'ON', 'OK', 'LINKED', true, 1, true, false], ['2026-12-09', 'IB', 'TWO_AT_ONCE', 'TWO_AT_ONCE', false], ['2026-12-10', 'ON', 'SHORT_SESSION', 'SHORT_SESSION', false],
        ['2026-12-10', 'IB', 'SHORT_SESSION', 'SHORT_SESSION', false]].map(([d, range_kind, state, link_status, has_row, dir = -1, retest_due = true, has_retest = false]) => ({ d, range_kind, state, link_status, has_row, dir, retest_due, has_retest })) };
      if (/generate_series/.test(sql)) return { rows: ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11'].map((d) => ({ d })) };
      if (/NOT \(setup_type = ANY/.test(sql)) return { rows: [{ setup_type: 'TRT_LONG', n: 4 }] };
      throw new Error('unscripted query (the forward-test counter fails soft)');
    };
    const r = await sim1RosterReview({ queryFn: q });
    const keys = r.flags.filter((f) => f.level === 'FAIL').map((f) => f.key).sort();
    assert.deepEqual(keys, ['br_reader', 'br_retest_missing', 'br_unlinked', 'leak', 'missed', 'reader'], JSON.stringify(r.flags));
    assert.deepEqual(r.leaks, [{ type: 'STOP_SWEEP_SHORT', orders: 1 }]); assert.match(r.verdict, /6 FAIL/);
    // the retest add-on (2026-12-08): a long break with its own row, detected after the add-on went live, must have its BREAK_RETEST_ row. 12-07 ON predates it (not due),
    // 12-07 IB has one, 12-08 IB has no row of its own (already br_unlinked), 12-09 ON is the one missing.
    assert.match(r.flags.find((f) => f.key === 'br_retest_missing').text, /1 long break with no retest add-on row \(2026-12-09 ON\)/);
    assert.deepEqual([r.breakRun.retest.longBreaks, r.breakRun.retest.withRow], [2, 1]);
    assert.ok(r.flags.find((f) => f.key === 'br_reader').text.includes('2026-12-11'), 'the session with no break-and-run reading is named');
    assert.ok(r.flags.find((f) => f.key === 'br_unlinked').text.includes('2026-12-08 IB'), 'a break with no row on record is named');
    assert.deepEqual([r.breakRun.sessions, r.breakRun.readings, r.breakRun.breaks, r.breakRun.ordered], [5, 8, 4, 2]);
    assert.deepEqual(r.breakRun.notOrdered, [{ k: 'SKIPPED_BUSY', n: 1 }, { k: 'not linked', n: 1 }]);
    assert.ok(r.flags.find((f) => f.key === 'reader').text.includes('2026-12-11'), 'the session with no reader record is named');
    assert.equal(r.strongOpen.cleanStreak, 1); assert.equal(r.bench.fires, 4); assert.equal(r.week.complete, true);
    const text = renderReview(r) + JSON.stringify(r);
    assert.ok(!/pnl|P&L|actual_pnl|broker_pnl|TARGET_HIT|STOP_HIT|win rate/i.test(text), 'no result field anywhere in the review');
  });

  await check('the fade short\'s read on the review: counting below 60; READ DUE with a flag at 60 and no result file; a KEEP verdict shows with no flag; BACK TO SHADOW raises a flag only while the type is still on the roster', () => {
    assert.deepEqual(forwardReadMonitor({ toRead: 2, onRoster: true, read: null }), { status: 'COUNTING', due: false, flag: null });
    const due = forwardReadMonitor({ toRead: 0, onRoster: true, read: null }); assert.equal(due.status, 'READ DUE'); assert.equal(due.due, true); assert.equal(due.flag.key, 'due_gvfs');
    assert.equal(forwardReadMonitor({ toRead: 0, onRoster: false, read: null }).flag, null);
    assert.deepEqual(forwardReadMonitor({ toRead: 0, onRoster: true, read: { verdict: 'KEEP ON SIM1' } }), { status: 'KEEP ON SIM1', due: false, flag: null });
    const back = forwardReadMonitor({ toRead: 0, onRoster: true, read: { verdict: 'BACK TO SHADOW' } }); assert.equal(back.status, 'BACK TO SHADOW'); assert.equal(back.due, false); assert.equal(back.flag.key, 'gvfs_back_to_shadow');
    assert.equal(forwardReadMonitor({ toRead: 0, onRoster: false, read: { verdict: 'BACK TO SHADOW' } }).flag, null);
    assert.ok(!/pnl|mean|total/i.test(JSON.stringify(back)), 'only the verdict word is carried');
  });

  await check('the scheduled starter of the fade short\'s read: waits while the count gate is closed, starts the read once when it opens, never again after a result or an attempt; a clean verdict or an unfinished run each raise their own pending decision', () => {
    assert.equal(nextStep({ hasResult: false, hasMarker: false, gateStatus: 1 }), 'wait'); assert.equal(nextStep({ hasResult: false, hasMarker: false, gateStatus: null }), 'wait');
    assert.equal(nextStep({ hasResult: false, hasMarker: false, gateStatus: 0 }), 'read');
    assert.equal(nextStep({ hasResult: true, hasMarker: false, gateStatus: 0 }), 'done'); assert.equal(nextStep({ hasResult: false, hasMarker: true, gateStatus: 0 }), 'done');
    const keep = decisionFor({ status: 0, verdict: 'KEEP ON SIM1' }); assert.equal(keep.priority, 'MEDIUM'); assert.ok(/stays on the Sim1 roster/.test(keep.decisionText)); assert.equal(keep.sourceFile, RESULT);
    const back = decisionFor({ status: 0, verdict: 'BACK TO SHADOW' }); assert.equal(back.priority, 'HIGH'); assert.ok(/your go|give the go/.test(back.decisionText) && /flat restart/.test(back.decisionText));
    const bad = decisionFor({ status: 1, verdict: null }); assert.equal(bad.priority, 'HIGH'); assert.ok(/do NOT run it again/.test(bad.decisionText) && bad.decisionText.includes(MARKER));
    assert.ok([keep, back, bad].every((d) => d.slug.length <= 60 && d.slug === 'gvfs_forward_read_result'));
  });

  console.log(`\nALL SIM1 TRADE ROSTER TESTS PASSED (${passed} checks)`);
} finally {
  SIM1_TRADE_ROSTER.enabled = saved.roster; SIM1_FADE_LOG_ONLY.enabled = saved.fade; __resetSim1StepdownForTest();
  if (saved.prof === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = saved.prof;
}
process.exit(0);
