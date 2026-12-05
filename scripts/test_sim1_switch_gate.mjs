/**
 * Tests & historical parity verification for the Sim1 Switch Gate (JOB J89, 2026-11-25):
 *   1. Python vs JS unit_dir + dist_pool parity across ALL fires in fires.parquet / fire_sim_outcomes.parquet (>=99.5% required)
 *   2. Python vs JS off-for-the-day replay parity vs first_two_tell.simulate_unit_session_arms BASE_PLUS_RO1
 *   3. Calendar/holiday expectedSwitchSessionDate checks (incl. Sunday 18:00 ET & Thanksgiving Eve)
 *   4. Profile guard (DTC_AUTO_REARM_SAFE unset vs 'true'), kill switch (enabled=false), exemptions
 *   5. Fail-closed paths (missing/stale/unparsable decisions, missing/stale thresholds, unmapped unit) + once-per-session SERVER_ERROR
 *   6. ON / BENCHED / OFF_DAY (RUN_OVER, BIG_LOSS, 2 losses, WORKED/NEUTRAL, causal open trade excluded)
 *   7. SHADOW promotability & hard safety gate preservation
 */
import assert from 'node:assert/strict';
import { SIM1_FADE_LOG_ONLY as _FADE_GATE } from '../server/services/setupEligibility.js';
import { SIM1_TRADE_ROSTER as _TRADE_ROSTER } from '../server/services/setupEligibility.js';
// 2026-12-05: this suite tests the switch / regime mechanics with level-fade rows as fixtures. The Sim1 fade log-only gate (register row 316) would refuse them all,
// so it is switched off here; it has its own suite (scripts/test_fade_log_only_gate.mjs). Passing with it off also shows the kill switch restores the old behaviour.
_FADE_GATE.enabled = false;
// 2026-12-05 Sim1 trade roster (register row 319): this suite tests the mechanics UNDER the roster, so it runs with the roster off; scripts/test_sim1_trade_roster.mjs tests the roster.
_TRADE_ROSTER.enabled = false;
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  SIM1_SWITCH_GATE,
  __resetSim1SwitchForTest,
  __setSim1SwitchConfigForTest,
  classifyClosedTrade,
  deriveDistPool,
  deriveSwitchUnit,
  evaluateOffForDay,
  evaluateSwitchDecision,
  expectedSwitchSessionDate,
  sessionWindowStartEt,
  isPromotableShadowRow,
  isSim1Profile,
  isSim1SwitchActive,
  isSim1SwitchExempt,
  loadSwitchState,
  passesSwitchHardSafetyGates,
} from '../server/services/sierraChart/sim1SwitchGate.js';
import {
  SIM_FORWARD_TEST,
  __resetSim1StepdownForTest,
  __setSim1StepdownForTest,
} from '../server/services/setupEligibility.js';
import { etNaiveTimestampToMs } from '../server/services/acdShared.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const MAIN_ROOT = '/home/mmoniz/trading-journal';

function findPython() {
  const candidates = [
    path.join(ROOT, 'scratch/.venv/bin/python'),
    path.join(MAIN_ROOT, 'scratch/.venv/bin/python'),
  ];
  return candidates.find((p) => fs.existsSync(p)) || 'python3';
}

function findParquet(rel) {
  const p1 = path.join(ROOT, rel);
  if (fs.existsSync(p1)) return p1;
  return path.join(MAIN_ROOT, rel);
}

let passed = 0;
async function check(name, fn) {
  await fn();
  passed++;
  console.log(`ok  ${name}`);
}

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'sim1-switch-test-'));
const savedEnv = {
  DTC_AUTO_REARM_SAFE: process.env.DTC_AUTO_REARM_SAFE,
};

try {
  // ---- 1 & 2: Python ground-truth parity export (all fires in parquet + per-session thresholds) ----
  const pyBin = findPython();
  const parityJsonPath = path.join(tmpDir, 'py_parity.json');
  const firesPath = findParquet('scratch/fire_sim/fires.parquet');
  const simPath = findParquet('scratch/fire_sim/fire_sim_outcomes.parquet');
  assert.ok(fs.existsSync(firesPath) && fs.existsSync(simPath), `missing fire_sim parquets: ${firesPath}`);

  const pyCode = `
import json, sys
import numpy as np
import pandas as pd
sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'scripts', 'fire_sim'))})
import switch_day_replay as SD
import first_two_tell as FT
import engine_b_ml as EB
import unified_account as UA
import onoff_shadow_journal as OSJ

SD.WINDOW_END = '2099-01-01'
FT.WINDOW_END = '2099-01-01'

all_f = EB.prepare_all_fires(window_end='2099-01-01')
unit_rows = [
    {
        'id': int(r.id),
        'setup_type': str(r.setup_type),
        'is_rth': bool(str(r.sess) == 'RTH'),
        'unit_dir': str(r.unit_dir),
    }
    for r in all_f.itertuples()
]

e = FT.classify_signals_causally(FT.load_enriched_fires(sim_path=${JSON.stringify(simPath)}, fires_path=${JSON.stringify(firesPath)}))
e['dir'] = np.where(e['setup_type'].astype(str).str.contains('_LONG'), 'LONG', np.where(e['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'))
e['unit_dir'] = e['switching_family'].astype(str) + '|' + e['dir'] + '|' + e['sess'].astype(str)
e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
big = np.zeros(len(e), dtype=bool)
for pool, g in e.groupby('dist_pool'):
    for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
        prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
        if len(prior) < 15:
            continue
        thr = np.quantile(-prior.values, 0.90)
        idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
        big[idx] = True
e['big_loss'] = big
e['sig_class_mix'] = np.where(e['big_loss'], 'RUN_OVER', e['sig_class_2d'])
e['unit_session_dir'] = e['unit_dir'] + '|' + e['eff_session_date'].astype(str)
sim = FT.simulate_unit_session_arms(e, 'unit_session_dir', sig_class_col='sig_class_mix')

# Export per-session thresholds using the exact production export function in onoff_shadow_journal.py
by_sess_thr = {}
for sd_ in sorted(e['eff_session_date'].astype(str).unique()):
    by_sess_thr[sd_] = OSJ.compute_switch_thresholds(e, sd_)['pools']

enriched_rows = []
for r in sim.itertuples():
    enriched_rows.append({
        'id': int(r.id),
        'setup_type': str(r.setup_type),
        'is_rth': bool(str(r.sess) == 'RTH'),
        'eff_session_date': str(r.eff_session_date),
        'fired_at': str(r.fired_at),
        'resolved_at': r.exit_abs.strftime('%Y-%m-%d %H:%M:%S') if pd.notna(r.exit_abs) else str(r.fired_at),
        'unit_dir': str(r.unit_dir),
        'dist_pool': str(r.dist_pool),
        'resolution': str(r.outcome_LIVE) if bool(r.filled_LIVE) else 'NOT_FILLED',
        'filled': bool(r.filled_LIVE),
        'pnl': float(r.y) if np.isfinite(r.y) else None,
        'mfe_R': float(r.mfe_R) if np.isfinite(r.mfe_R) else None,
        'pnl_R': float(r.pnl_R) if np.isfinite(r.pnl_R) else None,
        'dt_sec': float(r.dt_sec) if np.isfinite(r.dt_sec) else None,
        'price_at_detection': float(r.price_at_detection) if np.isfinite(r.price_at_detection) else None,
        'stop_level': float(r.stop_level) if np.isfinite(r.stop_level) else None,
        'entry_zone_low': float(r.entry_zone_low) if np.isfinite(r.entry_zone_low) else None,
        'entry_zone_high': float(r.entry_zone_high) if np.isfinite(r.entry_zone_high) else None,
        'blocked_BASE_PLUS_RO1': bool(r.blocked_BASE_PLUS_RO1),
        'sig_class_mix': str(r.sig_class_mix),
    })

with open(${JSON.stringify(parityJsonPath)}, 'w') as fh:
    json.dump({'unit_rows': unit_rows, 'enriched_rows': enriched_rows, 'by_session_pools': by_sess_thr}, fh)
`;

  execFileSync(pyBin, ['-W', 'ignore', '-c', pyCode], { cwd: ROOT, stdio: 'inherit', timeout: 60_000 });
  const pyData = JSON.parse(fs.readFileSync(parityJsonPath, 'utf8'));

  await check(`unit mapping parity vs Python on ALL ${pyData.unit_rows.length} fires (>=99.5%)`, () => {
    let matched = 0;
    const mismatches = [];
    for (const r of pyData.unit_rows) {
      const jsUnit = deriveSwitchUnit(r.setup_type, r.is_rth);
      if (jsUnit === r.unit_dir) matched++;
      else mismatches.push({ id: r.id, setup_type: r.setup_type, is_rth: r.is_rth, py: r.unit_dir, js: jsUnit });
    }
    const pct = (matched / pyData.unit_rows.length) * 100;
    console.log(`    unit_dir parity: ${matched}/${pyData.unit_rows.length} (${pct.toFixed(3)}%) mismatches=${mismatches.length}`);
    if (mismatches.length) console.log('    sample mismatches:', mismatches.slice(0, 10));
    assert.ok(pct >= 99.5, `unit mapping parity ${pct.toFixed(3)}% < 99.5%`);
  });

  await check(`dist_pool mapping parity vs Python on ALL ${pyData.enriched_rows.length} enriched fires (100%)`, () => {
    let matched = 0;
    const mismatches = [];
    for (const r of pyData.enriched_rows) {
      const jsPool = deriveDistPool(r.setup_type, r.is_rth);
      if (jsPool === r.dist_pool) matched++;
      else mismatches.push({ id: r.id, setup_type: r.setup_type, is_rth: r.is_rth, py: r.dist_pool, js: jsPool });
    }
    const pct = (matched / pyData.enriched_rows.length) * 100;
    console.log(`    dist_pool parity: ${matched}/${pyData.enriched_rows.length} (${pct.toFixed(3)}%)`);
    assert.equal(mismatches.length, 0, `dist_pool mismatches: ${JSON.stringify(mismatches.slice(0, 5))}`);
  });

  await check(`off-for-the-day replay parity vs Python blocked_BASE_PLUS_RO1 on ${pyData.enriched_rows.length} fires`, () => {
    const groups = new Map();
    for (const r of pyData.enriched_rows) {
      const key = `${r.unit_dir}|${r.eff_session_date}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(r);
    }

    let agreed = 0;
    let total = 0;
    const deltas = [];
    for (const [, list] of groups) {
      list.sort((a, b) => {
        const ta = etNaiveTimestampToMs(a.fired_at);
        const tb = etNaiveTimestampToMs(b.fired_at);
        if (ta !== tb) return ta - tb;
        return a.id - b.id;
      });
      const takenPending = [];
      for (const fire of list) {
        const firedMs = etNaiveTimestampToMs(fire.fired_at);
        const closedBefore = takenPending.filter((t) => etNaiveTimestampToMs(t.resolved_at) < firedMs);
        const res = evaluateOffForDay(closedBefore, pyData.by_session_pools[fire.eff_session_date]);
        total++;
        if (res.blocked === fire.blocked_BASE_PLUS_RO1) agreed++;
        else deltas.push({ id: fire.id, unit: fire.unit_dir, sd: fire.eff_session_date, js: res.blocked, py: fire.blocked_BASE_PLUS_RO1 });
        if (!res.blocked) takenPending.push(fire);
      }
    }
    const pct = (agreed / total) * 100;
    console.log(`    off-for-the-day agreement: ${agreed}/${total} (${pct.toFixed(3)}%), diffs=${deltas.length}`);
    assert.ok(pct >= 99.0, `off-for-the-day parity ${pct.toFixed(3)}% unexpectedly low`);
  });

  // ---- 3: Calendar / session date checks ----
  await check('expectedSwitchSessionDate handles intraday, 18:00 Globex rollover, weekends, and Thanksgiving holiday', () => {
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-24T15:30:00Z')), '2026-11-24'); // Tue 10:30 ET -> Tue
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-24T23:10:00Z')), '2026-11-25'); // Tue 18:10 ET -> Wed
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-23T00:10:00Z')), '2026-11-23'); // Sun 19:10 ET -> Mon
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-25T23:30:00Z')), '2026-11-26'); // Wed 18:30 ET -> Thanksgiving halt session is its own day (half-day policy 2026-11-27)
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-26T15:00:00Z')), '2026-11-26'); // Thu 10:00 ET inside the holiday session
    assert.equal(expectedSwitchSessionDate(new Date('2026-11-26T23:30:00Z')), '2026-11-27'); // Thu 18:30 ET reopen -> Fri
    assert.equal(expectedSwitchSessionDate(new Date('2026-12-24T23:30:00Z')), '2026-12-28'); // Thu 18:30 ET before Christmas (closed) -> Mon
    assert.equal(sessionWindowStartEt('2026-11-27', false), '2026-11-26 18:00:00');
    assert.equal(sessionWindowStartEt('2026-11-26', false), '2026-11-25 18:00:00');
    assert.equal(sessionWindowStartEt('2026-09-08', false), '2026-09-07 18:00:00');
  });

  // ---- 4: Profile guard, kill switch, exemptions ----
  await check('profile guard + kill switch + exemptions behave strictly', () => {
    delete process.env.DTC_AUTO_REARM_SAFE;
    assert.equal(isSim1Profile(), false);
    assert.equal(isSim1SwitchActive(), false);

    process.env.DTC_AUTO_REARM_SAFE = 'false';
    assert.equal(isSim1Profile(), false);
    assert.equal(isSim1SwitchActive(), false);

    process.env.DTC_AUTO_REARM_SAFE = 'true';
    assert.equal(isSim1Profile(), true);
    assert.equal(isSim1SwitchActive(), true);

    SIM1_SWITCH_GATE.enabled = false;
    assert.equal(isSim1SwitchActive(), false);
    SIM1_SWITCH_GATE.enabled = true;
    assert.equal(isSim1SwitchActive(), true);

    // Every A30* entry (including sim1:false blind streams), ODTE_ORB, AMT_TELL, VACUUM_EXP are exempt
    for (const t of SIM_FORWARD_TEST.keys()) {
      assert.equal(isSim1SwitchExempt(t), true, `${t} must be exempt`);
    }
    for (const t of ['ODTE_ORB_LONG', 'ODTE_ORB_SHORT', 'AMT_TELL_LONG', 'AMT_TELL_SHORT', 'VACUUM_EXP_LONG', 'VACUUM_EXP_TURN_SHORT']) {
      assert.equal(isSim1SwitchExempt(t), true, `${t} must be exempt`);
    }
    for (const t of ['OPEN_DRIVE_SHORT', 'RTH_FLUSH_LONG', 'PD_VAH_FADE_SHORT', 'IB_BULLISH', 'POC_ROTATION_JOIN_LONG', 'BRACKET_BREAKOUT_LONG']) {
      assert.equal(isSim1SwitchExempt(t), false, `${t} must NOT be exempt`);
    }
  });

  // ---- 5: Fail-closed paths & once-per-session alarm ----
  await check('fail-closed on missing/stale/unparsable decisions, missing thresholds, and unmapped unit with 1 alarm/session', async () => {
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    const sessionDate = '2026-11-25';
    const now = new Date('2026-11-25T15:30:00Z'); // 10:30 ET
    const dPath = path.join(tmpDir, 'decisions_by_direction.jsonl');
    const tPath = path.join(tmpDir, 'sim1_switch_thresholds.json');
    const ePath = path.join(tmpDir, 'server_errors.jsonl');

    const countErrors = () => (fs.existsSync(ePath) ? fs.readFileSync(ePath, 'utf8').trim().split('\n').filter(Boolean).length : 0);

    // 5a: missing decisions file -> fail closed, 1 alarm across repeated calls
    __resetSim1SwitchForTest();
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    let r = await evaluateSwitchDecision({ setup_type: 'PD_VAH_FADE_SHORT', is_rth: true }, { now });
    assert.equal(r.allow, false);
    assert.equal(r.suppressionReason, 'GUARD_SWITCH_UNAVAILABLE');
    r = await evaluateSwitchDecision({ setup_type: 'PD_VAH_FADE_SHORT', is_rth: true }, { now });
    assert.equal(r.allow, false);
    assert.equal(countErrors(), 1, 'repeated calls in same session emit only ONE alarm');

    // 5b: stale decisions (wrong session date) -> fail closed
    __resetSim1SwitchForTest();
    fs.rmSync(ePath, { force: true });
    fs.writeFileSync(dPath, `${JSON.stringify({ session_date: '2026-11-24', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON' })}\n`);
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sessionDate, pools: { 'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    r = await evaluateSwitchDecision({ setup_type: 'PD_VAH_FADE_SHORT', is_rth: true }, { now });
    assert.equal(r.allow, false);
    assert.equal(r.suppressionReason, 'GUARD_SWITCH_UNAVAILABLE');
    assert.equal(countErrors(), 1);

    // 5c: unparsable decisions JSONL -> fail closed
    __resetSim1SwitchForTest();
    fs.rmSync(ePath, { force: true });
    fs.writeFileSync(dPath, `{bad json\n`);
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    assert.equal(loadSwitchState({ now }).ok, false);
    assert.equal(countErrors(), 1);

    // 5d: missing thresholds OR missing targetSession -> fail closed
    __resetSim1SwitchForTest();
    fs.rmSync(ePath, { force: true });
    fs.writeFileSync(dPath, `${JSON.stringify({ session_date: sessionDate, unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON' })}\n`);
    fs.rmSync(tPath, { force: true });
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    r = await evaluateSwitchDecision({ setup_type: 'PD_VAH_FADE_SHORT', is_rth: true }, { now });
    assert.equal(r.allow, false);
    assert.equal(r.suppressionReason, 'GUARD_SWITCH_UNAVAILABLE');
    assert.equal(countErrors(), 1);
    __resetSim1SwitchForTest();
    fs.rmSync(ePath, { force: true });
    fs.writeFileSync(tPath, JSON.stringify({ pools: { 'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    assert.equal(loadSwitchState({ now }).ok, false);
    assert.equal(countErrors(), 1);

    // 5e: valid decisions/thresholds, but unit missing from today's decisions OR completely unmapped setup -> fail closed
    __resetSim1SwitchForTest();
    fs.rmSync(ePath, { force: true });
    fs.writeFileSync(dPath, `${JSON.stringify({ session_date: sessionDate, unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON' })}\n`);
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sessionDate, pools: { 'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    r = await evaluateSwitchDecision({ setup_type: 'RTH_FLUSH_LONG', is_rth: true }, { now });
    assert.equal(r.allow, false);
    assert.equal(r.suppressionReason, 'GUARD_SWITCH_UNAVAILABLE');
    const rUnmapped = await evaluateSwitchDecision({ setup_type: '', is_rth: true }, { now });
    assert.equal(rUnmapped.allow, false);
    assert.equal(rUnmapped.suppressionReason, 'GUARD_SWITCH_UNAVAILABLE');
    assert.equal(countErrors(), 2); // 1 for missing unit + 1 for empty setup_type
  });

  // ---- 6: Off-for-the-day rules (RUN_OVER, BIG_LOSS, 2 losses, WORKED/NEUTRAL, causal resolved_at) ----
  await check('evaluateOffForDay / classifyClosedTrade enforce RUN_OVER, BIG_LOSS, 2-loss rule causally', () => {
    const thr = { ro_p50_mfe_r: 0.5, ro_p33_dt_sec: 300, big_loss_usd: 100 };
    const pools = { 'LEVEL|VALUE_FADE|RTH': thr };
    const mk = (id, overrides = {}) => ({
      id,
      setup_type: 'PD_VAH_FADE_SHORT',
      is_rth: true,
      fired_at: '2026-11-25 10:00:00',
      resolved_at: '2026-11-25 10:02:00',
      entry_submitted_at: '2026-11-25 10:00:05',
      resolution: 'STOP_HIT',
      entry_zone_low: 25000,
      entry_zone_high: 25000,
      stop_level: 25030, // R=30pt
      price_at_detection: 25000,
      mfe_points: 20, // mfe_R=0.67 >= 0.50 -> FAIR-FIGHT (unless big loss)
      pnl: -62,
      ...overrides,
    });

    // 1 FAIR-FIGHT loss stays ON
    const ff1 = mk(1, { resolved_at: '2026-11-25 10:03:00' });
    assert.equal(classifyClosedTrade(ff1, thr).sigClass, 'FAIR-FIGHT');
    assert.equal(evaluateOffForDay([ff1], pools).blocked, false);

    // WORKED + NEUTRAL + 1 FAIR-FIGHT stays ON
    const worked = mk(2, { resolution: 'TARGET_HIT', pnl: 88, mfe_points: 45, resolved_at: '2026-11-25 10:01:00' });
    const neutral = mk(3, { resolution: 'TIME_EXPIRED', pnl: -4, mfe_points: 5, resolved_at: '2026-11-25 10:01:30' });
    assert.equal(classifyClosedTrade(worked, thr).sigClass, 'WORKED');
    assert.equal(classifyClosedTrade(neutral, thr).sigClass, 'NEUTRAL');
    assert.equal(evaluateOffForDay([worked, neutral, ff1], pools).blocked, false);

    // 2 FAIR-FIGHT losses -> blocked (TWO_LOSSES)
    const ff2 = mk(4, { resolved_at: '2026-11-25 10:08:00' });
    const rTwo = evaluateOffForDay([ff1, ff2], pools);
    assert.equal(rTwo.blocked, true);
    assert.equal(rTwo.reason, 'TWO_LOSSES');

    // 1 RUN_OVER (mfe_R < 0.50 and dt_sec <= 300) in first 2 non-NEUTRAL -> blocked (RUN_OVER)
    const ro = mk(5, { mfe_points: 5, resolved_at: '2026-11-25 10:02:00' }); // mfe_R=0.167, dt=115s
    assert.equal(classifyClosedTrade(ro, thr).sigClass, 'RUN_OVER');
    const rRo = evaluateOffForDay([ro], pools);
    assert.equal(rRo.blocked, true);
    assert.equal(rRo.reason, 'RUN_OVER');

    // 1 BIG_LOSS (-pnl > 100) even with high MFE/slow stop -> blocked (BIG_LOSS)
    const bigL = mk(6, { mfe_points: 22, pnl: -120, resolved_at: '2026-11-25 10:25:00' });
    const clsBig = classifyClosedTrade(bigL, thr);
    assert.equal(clsBig.bigLoss, true);
    assert.equal(clsBig.sigClass, 'RUN_OVER');
    const rBig = evaluateOffForDay([bigL], pools);
    assert.equal(rBig.blocked, true);
    assert.equal(rBig.reason, 'BIG_LOSS');
  });

  // ---- 7: SHADOW promotability & hard safety gate checks ----
  await check('isPromotableShadowRow & passesSwitchHardSafetyGates enforce safety boundaries', async () => {
    assert.equal(isPromotableShadowRow({ suppression_reason: 'NOT_LIVE_ELIGIBLE', is_cluster_primary: true }), true);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'NOT_ON_LIVE_ROSTER', is_cluster_primary: true }), true);
    assert.equal(isPromotableShadowRow({ suppression_reason: null, shadow_cause: 'setup_id=10 NO_ACTIVE_SLOT_PERSIST (F06)', is_cluster_primary: true }), true);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'OPPOSITE_DIRECTION_OPEN', is_cluster_primary: true }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'ML_VETO_GATE', is_cluster_primary: true }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'NO_LIVE_PATH_HARDWIRED_SHADOW', is_cluster_primary: true }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'GUARD_SWITCH_BENCH', is_cluster_primary: true }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'GUARD_SIM1_DEMOTED', is_cluster_primary: true }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: 'NOT_LIVE_ELIGIBLE', is_cluster_primary: false }), false);
    assert.equal(isPromotableShadowRow({ suppression_reason: null, shadow_cause: null, is_cluster_primary: true }), false);

    __setSim1StepdownForTest([]);
    const okRow = {
      setup_type: 'PD_VAH_FADE_SHORT',
      entry_zone_low: 25000,
      entry_zone_high: 25000,
      stop_level: 25030,
      t1_level: 24970,
      is_cluster_primary: true,
      status: 'SHADOW',
      resolved_at: null,
      fired_at: '2026-11-25 10:15:00',
    };
    assert.equal((await passesSwitchHardSafetyGates(okRow, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, true);
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, setup_type: 'PD_VAL_FADE_LONG', stop_level: 24970, t1_level: 25030 }, { now: new Date('2026-11-25T19:00:00Z'), refreshStepdown: false })).passed, false); // LIVE_TIME_WINDOW (13:00-16:00 ET)
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, setup_type: 'PD_VAL_FADE_LONG', stop_level: 24970, t1_level: 25030 }, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, true);
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, setup_type: 'BRACKET_BREAKOUT_LONG', stop_level: 24970, t1_level: 25030 }, { refreshStepdown: false })).passed, false);
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, setup_type: 'GLOBEX_VWAP_FADE_LONG', stop_level: 24970, t1_level: 25030 }, { refreshStepdown: false })).passed, false);
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, fired_at: '2026-11-25 09:32:00' }, { refreshStepdown: false })).passed, false); // RTH open dead zone
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, fired_at: '2026-11-25 16:30:00' }, { refreshStepdown: false })).passed, false); // post-RTH dead zone
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, expires_at: '2026-11-25 10:15:30' }, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, false); // expired
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, expires_at: '2026-11-25 16:00:00' }, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, true); // unexpired
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, origin_status: 'BACKFILL' }, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, false);
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, stop_level: 24995 }, { now: new Date('2026-11-25T15:16:00Z'), refreshStepdown: false })).passed, false); // stop on wrong side of entry
    assert.equal((await passesSwitchHardSafetyGates({ ...okRow, setup_type: 'PD_VAL_FADE_LONG', stop_level: 24970, t1_level: 25030, fired_at: '2026-11-25 15:59:00' }, { now: new Date('2026-11-25T21:00:30Z'), refreshStepdown: false })).passed, false); // fired_at in LIVE_TIME_WINDOW even if sweep at 16:00:30

    __setSim1StepdownForTest(['PD_VAH_FADE_SHORT']);
    assert.equal((await passesSwitchHardSafetyGates(okRow, { refreshStepdown: false })).passed, false);
    __resetSim1StepdownForTest();
  });

  // ---- 8: S2 rate-scaled switch parity & slow-unit unbench + rule label ----
  await check('S2 rate-scaled switch parity (switch_day_replay vs adaptive_switch) + slow-unit unbench + S2 rule label', async () => {
    const s2Py = `
import json, sys
import pandas as pd
sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'scripts', 'fire_sim'))})
import switch_day_replay as SD
import adaptive_switch as AS
import engine_b_ml as EB

all_f = EB.prepare_all_fires(window_end='2099-01-01')
all_days = sorted(all_f['eff_session_date'].astype(str).unique())
m_sd = pd.Series(False, index=all_f.index)
for _, g in all_f.groupby('unit_dir', sort=False):
    _, mask = SD.simulate_day_switch(
        g.reset_index(drop=True), w_down=5, c_min=5, w_up=7, all_trading_days=all_days,
        rate_scaled=True, k_scale=0.75, cap_at_s1=True,
    )
    m_sd.loc[g.index] = mask
m_as = AS.run_s2_day_switch(all_f, all_days, k_scale=0.75, cap_at_s1=True)
agree = int((m_sd.values == m_as).sum())
print(json.dumps({'total': int(len(all_f)), 'agree': agree, 's2_on': int(m_as.sum())}))
`;
    const out = execFileSync(pyBin, ['-W', 'ignore', '-c', s2Py], { cwd: ROOT, encoding: 'utf8', timeout: 60_000 });
    const res = JSON.parse(out.trim().split('\n').at(-1));
    console.log(`    S2 switch parity (switch_day_replay vs adaptive_switch): ${res.agree}/${res.total} (ON=${res.s2_on})`);
    assert.equal(res.agree, res.total, 'switch_day_replay S2 must match adaptive_switch S2 100%');

    process.env.DTC_AUTO_REARM_SAFE = 'true';
    const sessionDate = '2026-11-25';
    const now = new Date('2026-11-25T15:30:00Z');
    const dPath = path.join(tmpDir, 'decisions_s2.jsonl');
    const tPath = path.join(tmpDir, 'thresholds_s2.json');
    const ePath = path.join(tmpDir, 'errors_s2.jsonl');
    fs.writeFileSync(
      dPath,
      [
        JSON.stringify({ session_date: sessionDate, unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'day_hys_scaled W5 C5 U7 k0.75 by direction' }),
        JSON.stringify({ session_date: sessionDate, unit: 'POC_ROTATION_JOIN|SHORT|GLX', state: 'ON', rule: 'day_hys_scaled W5 C5 U7 k0.75 by direction' }),
      ].join('\n') + '\n'
    );
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sessionDate, pools: { 'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __resetSim1SwitchForTest();
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    const rBench = await evaluateSwitchDecision({ setup_type: 'PD_VAH_FADE_SHORT', is_rth: true }, { now });
    assert.equal(rBench.allow, false);
    assert.equal(rBench.suppressionReason, 'GUARD_SWITCH_BENCH');
    assert.ok(rBench.detail.includes('day_hys_scaled W5 C5 U7 k0.75 by direction'), `unexpected detail: ${rBench.detail}`);
    const rOn = await evaluateSwitchDecision({ setup_type: 'POC_ROTATION_JOIN_SHORT', is_rth: false }, { now, closedTradesByUnitSession: new Map([['2026-11-25|false', []]]) });
    assert.equal(rOn.allow, true);
    assert.equal(rOn.decision, 'ON');
  });

  console.log(`\nALL SIM1 SWITCH GATE TESTS PASSED (${passed} checks)`);
} finally {
  __resetSim1SwitchForTest();
  __resetSim1StepdownForTest();
  if (savedEnv.DTC_AUTO_REARM_SAFE === undefined) delete process.env.DTC_AUTO_REARM_SAFE;
  else process.env.DTC_AUTO_REARM_SAFE = savedEnv.DTC_AUTO_REARM_SAFE;
  fs.rmSync(tmpDir, { recursive: true, force: true });
}
