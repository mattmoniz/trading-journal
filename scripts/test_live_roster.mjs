// Tests for the LIVE_ROSTER gate (2026-10-21): pure roster-building logic + the gate against the real DB row + fail-closed paths.
import { oppositeOf, evaluateType, buildRoster, MIN_DAYS, excludeMonitorOnly, MONITOR_ONLY_BET_CLASSES } from './calibrate_live_roster.mjs';
import { computeSuppressionSets, isLiveEligible, getCanonicalLiveStatus, checkLiveRoster, getLiveRoster, __setLiveRosterForTest, LIVE_ROSTER_GATE } from '../server/services/setupEligibility.js';
import { checkStandardLiveGates } from '../server/services/detectorLiveGates.js';
import { SIM1_TRADE_ROSTER as _TRADE_ROSTER } from '../server/services/setupEligibility.js';
// 2026-12-05 Sim1 trade roster (register row 319): this suite tests the mechanics UNDER the roster, so it runs with the roster off; scripts/test_sim1_trade_roster.mjs tests the roster.
_TRADE_ROSTER.enabled = false;
let fails = 0; const ok = (c, m) => { console.log(`${c ? 'ok  ' : 'FAIL'} ${m}`); if (!c) fails++; };
ok(oppositeOf('IB_HIGH_FADE_SHORT') === 'IB_HIGH_FADE_LONG', 'oppositeOf SHORT->LONG');
ok(oppositeOf('PW_VAL_FADE_LONG_OVERNIGHT') === 'PW_VAL_FADE_SHORT_OVERNIGHT', 'oppositeOf keeps _OVERNIGHT suffix');
ok(oppositeOf('MOMENTUM_CHASE_MEDIUM') === null, 'oppositeOf no direction => null');
const ev = (pass, lobd) => ({ pass, passLeaveBestDayOut: lobd });
const known = new Set(['A_FADE_LONG', 'A_FADE_SHORT', 'B_FADE_LONG', 'B_FADE_SHORT']);
let r = buildRoster(new Map([['A_FADE_LONG', ev(true, false)]]), null, known, true);
ok(r.has('A_FADE_LONG') && r.has('A_FADE_SHORT') && r.get('A_FADE_SHORT').role === 'sibling', 'first run seeds without hysteresis; sibling added when siblings are on');
r = buildRoster(new Map([['A_FADE_LONG', ev(true, false)]]), null, known, false);
ok(r.has('A_FADE_LONG') && !r.has('A_FADE_SHORT'), 'siblings off: passing type only');
r = buildRoster(new Map([['A_FADE_LONG', ev(true, false)]]), null, known);
ok(!r.has('A_FADE_SHORT'), 'default is siblings off (3-setup start)');
r = buildRoster(new Map([['A_FADE_LONG', ev(true, false)], ['B_FADE_LONG', ev(true, true)]]), new Set(['A_FADE_LONG']), known, true);
ok(r.has('A_FADE_LONG') && r.has('B_FADE_LONG'), 'previous member stays on base rule; new member passing leave-best-day-out is promoted');
r = buildRoster(new Map([['B_FADE_LONG', ev(true, false)]]), new Set(['A_FADE_LONG']), known);
ok(r.size === 0, 'new promotion failing leave-best-day-out is held back; previous member that no longer passes is demoted instantly');
{ const roles = new Map([['LEVEL_X_FADE_LONG', { role: 'passing' }], ['MKT_Y', { role: 'passing' }]]); const bc = (x) => (x === 'LEVEL_X_FADE_LONG' ? 'VALUE_FADE' : 'UNCLASSIFIED'); const { kept, dropped } = excludeMonitorOnly(roles, bc);
  ok(!kept.has('LEVEL_X_FADE_LONG') && kept.has('MKT_Y') && dropped.length === 1 && dropped[0] === 'LEVEL_X_FADE_LONG', 'level-based (VALUE_FADE) roster member is dropped to monitor-only, a market setup stays');
  ok(MONITOR_ONLY_BET_CLASSES.has('GLOBEX_LEVEL') && MONITOR_ONLY_BET_CLASSES.has('VALUE_FADE') && !MONITOR_ONLY_BET_CLASSES.has('CONTINUATION_LEGACY'), 'monitor-only classes are the two level-based classes only'); }
const t = (d, p) => ({ date: d, pnl: p, cluster_touch_id: null });
ok(evaluateType([t('2026-08-01', 5)], 'x').thin === true, 'evaluateType: too few days => thin');
const mk = (n, f) => Array.from({ length: n }, (_, i) => t('2026-08-' + String(i + 1).padStart(2, '0'), f(i)));
ok(evaluateType(mk(MIN_DAYS - 1, () => 10), 'x').thin === true, 'evaluateType: MIN_DAYS-1 days => thin');
const atFloor = evaluateType(mk(MIN_DAYS, (i) => 10 + (i % 3)), 'x');
ok(atFloor.thin === false && atFloor.pass === true && atFloor.passLeaveBestDayOut === false, 'evaluateType: exactly MIN_DAYS days can pass the base rule but cannot be promoted fresh (leave-best-day-out needs one more day)');
const aboveFloor = evaluateType(mk(MIN_DAYS + 3, (i) => 10 + (i % 3)), 'x');
ok(aboveFloor.pass === true && aboveFloor.passLeaveBestDayOut === true, 'evaluateType: a clearly positive, steady type with MIN_DAYS+3 days passes both tests');
// live DB row
const roster = await getLiveRoster();
// Since 2026-11-09 level-based families are monitor-only, so a FRESH real roster may legitimately be EMPTY (no level fade fires). The row must still load fresh; if it has no member, inject a synthetic one so the gate paths below are still exercised.
ok(roster.state === 'OK' || (roster.state === 'EMPTY' && roster.ageDays <= 1), `real roster row loads fresh (state ${roster.state}, ${roster.types.size} types, run ${roster.runDate})`);
const sets0 = await computeSuppressionSets(1);
let live = roster;
if (roster.types.size === 0) { live = { state: 'OK', types: new Set([[...sets0.knownTypes][0]]), runDate: roster.runDate, ageDays: roster.ageDays }; __setLiveRosterForTest(live); }
const sets = await computeSuppressionSets(1);
const on = [...live.types][0], offType = [...sets.knownTypes].find((x) => !live.types.has(x));
ok(sets.rosterBlocked.has(offType) && sets.suppressedSetups.has(offType), `off-roster known type ${offType} lands in suppressedSetups + rosterBlocked`);
ok(!sets.rosterBlocked.has(on), `roster type ${on} is not roster-blocked`);
ok(!sets.rosterBlocked.size || !sets.knownTypes.size ? false : [...sets.rosterBlocked].every((x) => sets.knownTypes.has(x)), 'rosterBlocked only contains known types');
ok(isLiveEligible(offType, sets) === false, 'isLiveEligible false for an off-roster type');
const gs = await getCanonicalLiveStatus(offType);
ok(gs.status === 'SHADOW' && gs.reason === 'NOT_ON_LIVE_ROSTER', `getCanonicalLiveStatus SHADOW/NOT_ON_LIVE_ROSTER for ${offType}`);
const g1 = await checkStandardLiveGates({ direction: 'LONG', setupType: offType });
ok(g1.forceShadow && g1.reason === 'NOT_ON_LIVE_ROSTER', 'detector checkpoint force-shadows an off-roster type');
const gOn = await checkLiveRoster(on); ok(!gOn.blocked, 'roster member passes the roster check');
// fail-closed paths
for (const state of ['MISSING', 'STALE', 'EMPTY']) {
  __setLiveRosterForTest({ state, types: new Set([on]), runDate: null });
  const c = await checkLiveRoster(on);
  ok(c.blocked && c.reason === 'LIVE_ROSTER_UNAVAILABLE', `state ${state} blocks even a roster member (fail closed)`);
  ok(isLiveEligible(on, { suppressedSetups: new Set(), dowSuppressToday: new Set(), knownTypes: new Set([on]) }) === false, `isLiveEligible false in state ${state}`);
}
LIVE_ROSTER_GATE.enabled = false;
ok(!(await checkLiveRoster(offType)).blocked, 'gate disabled => no roster blocking (explicit human flag)');
LIVE_ROSTER_GATE.enabled = true;
// A30 Sim1 forward-test exemption (2026-11-12): the three types pass the ROSTER gate even with an EMPTY roster, other types do not; SETUP_STATUS suppression still blocks them
{
  const { isSimForwardTest, SIM_FORWARD_TEST } = await import('../server/services/setupEligibility.js');
  __setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: null });
  // 2026-12-05: the list is read from the live map (the typed copy had kept FLOOR_PIVOT_FADE_SHORT_OVERNIGHT after it was set sim1:false on 2026-11-23, failing since).
  const onSim1 = [...SIM_FORWARD_TEST.entries()].filter(([, m]) => m.sim1 !== false).map(([t]) => t), offSim1 = [...SIM_FORWARD_TEST.entries()].filter(([, m]) => m.sim1 === false).map(([t]) => t);
  ok(onSim1.includes('STOP_SWEEP_LONG') && !onSim1.includes('GLOBEX_VWAP_FADE_SHORT') && offSim1.length > 0 && !offSim1.includes('FLOOR_PIVOT_FADE_SHORT_OVERNIGHT'), 'A30: the live map has both kinds (the checks below are not vacuous)');
  for (const t of offSim1) ok(!isSimForwardTest(t) && (await checkLiveRoster(t)).blocked, `A30: ${t} (sim1:false) is NOT roster-exempt`);
  for (const t of onSim1) {
    ok(isSimForwardTest(t) && !(await checkLiveRoster(t)).blocked, `A30: ${t} is roster-exempt with an EMPTY roster`);
    ok(isLiveEligible(t, { suppressedSetups: new Set(), dowSuppressToday: new Set(), knownTypes: new Set([t]) }) === true, `A30: ${t} live-eligible when SETUP_STATUS allows it`);
    ok(isLiveEligible(t, { suppressedSetups: new Set([t]), dowSuppressToday: new Set(), knownTypes: new Set([t]) }) === false, `A30: ${t} still blocked by a SETUP_STATUS suppression`);
  }
  ok((await checkLiveRoster('PD_VAH_FADE_SHORT')).blocked, 'A30: a non-exempt type stays roster-blocked with an EMPTY roster');
  ok((await checkLiveRoster('GLOBEX_VWAP_FADE_LONG')).blocked, 'A30b: the LONG side of the Globex VWAP fade is NOT exempt');
}
// SIM1_STEPDOWN + MARKET_MECHANICS_SIM1 (2026-11-22, JOB J16): demoted MM type loses exemption and falls back to SHADOW; excluded prefix stays excluded
{
  const { isMarketMechanicsSimExempt, __setSim1StepdownForTest, __resetSim1StepdownForTest } = await import('../server/services/setupEligibility.js');
  const savedRe = process.env.DTC_AUTO_REARM_SAFE;
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  __setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: '2026-11-22', ageDays: 0 });
  __setSim1StepdownForTest([]);
  ok(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT') === true, 'MM_SIM1: non-demoted, non-excluded MM type is exempt');
  ok(isMarketMechanicsSimExempt('BRACKET_BREAKOUT_LONG') === false, 'MM_SIM1: MARKET_MECHANICS_SIM1_EXCLUDED stays excluded');
  __setSim1StepdownForTest(['OPEN_DRIVE_SHORT']);
  ok(isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT') === false, 'SIM1_STEPDOWN: DEMOTED type loses MM Sim1 exemption');
  ok((await checkLiveRoster('OPEN_DRIVE_SHORT')).blocked === true, 'SIM1_STEPDOWN: DEMOTED type blocked by EMPTY roster');
  ok(isLiveEligible('OPEN_DRIVE_SHORT', { suppressedSetups: new Set(), dowSuppressToday: new Set(), knownTypes: new Set(['OPEN_DRIVE_SHORT']) }) === false, 'SIM1_STEPDOWN: DEMOTED type falls back to SHADOW');
  __resetSim1StepdownForTest();
  if (savedRe === undefined) delete process.env.DTC_AUTO_REARM_SAFE;
  else process.env.DTC_AUTO_REARM_SAFE = savedRe;
}
console.log(fails ? `${fails} FAILED` : 'all passed'); process.exit(fails ? 1 : 0);
