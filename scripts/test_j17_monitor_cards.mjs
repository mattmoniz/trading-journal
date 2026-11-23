// Unit tests for J17 Monitor & Learning card summaries (counts-only, cv-112 tolerant, zero P&L).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { modelRShadowSummary } from './lib/modelRShadowSummary.mjs';
import { vxRegimeTagsSummary } from './lib/vxRegimeTagsSummary.mjs';
import { forwardVariantsSummary } from './lib/forwardVariantsSummary.mjs';
import { sim1StepdownSummary } from './lib/sim1StepdownSummary.mjs';

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'j17-test-'));

try {
  // 1. Absent files -> NO_DATA (never throws)
  const mrMiss = await modelRShadowSummary(path.join(tmp, 'missing_r.json'));
  assert.equal(mrMiss.state, 'NO_DATA');
  assert.ok(mrMiss.next?.review && mrMiss.next?.ifConfirmed && mrMiss.next?.ifFailed);

  const fvMiss = await forwardVariantsSummary(path.join(tmp, 'missing_fv.json'));
  assert.equal(fvMiss.state, 'NO_DATA');

  // 2. Populated model_r_shadow.json -> counts only, no P&L
  const rPath = path.join(tmp, 'model_r_shadow.json');
  fs.writeFileSync(rPath, JSON.stringify({
    generatedAt: '2026-11-24T01:00:00Z',
    forward_start: '2026-11-23',
    params: { c_max: 0.1, k_cap: 1, kelly_frac: 0.25, min_var_samples: 20 },
    summary: {
      fires: 14,
      taken: 9,
      K_shadow_dist: { '0': 5, '1': 6, '2': 3 },
      K_taken_dist: { '0': 5, '1': 9 },
      VAR_VETO_by_reason: { cushion: 1, var_missing: 2, ev_non_positive: 1, trade_sd_missing: 0, budget_full: 1 },
      halts: 1,
      intraday_kills: 0,
      breaches: 0,
      halted_final: false,
    },
    rows: [
      { id: 1, session_date: '2026-11-23', cushion_before: 1850 },
      { id: 2, session_date: '2026-11-24', cushion_before: 1900 },
    ],
  }));
  const mrOk = await modelRShadowSummary(rPath);
  assert.equal(mrOk.state, 'OK');
  assert.equal(mrOk.days, 2);
  assert.equal(mrOk.latestSession, '2026-11-24');
  assert.equal(mrOk.summary.fires, 14);
  assert.equal(mrOk.summary.taken, 9);
  assert.equal(mrOk.summary.varVetoTotal, 5);
  assert.equal(mrOk.summary.halts, 1);
  assert.equal(mrOk.summary.intradayKills, 0);
  assert.equal(mrOk.summary.breaches, 0);
  const mrJson = JSON.stringify(mrOk);
  assert.ok(!mrJson.includes('cushion_before') && !mrJson.includes('actual_pnl'), 'no P&L or cushion rows leaked');

  // 3. VX regime tags: empty table -> NO_DATA on 42P01, populated -> counts by regime & setupKind + UNKNOWN reasons
  const vxMissingTbl = await vxRegimeTagsSummary(async () => {
    const err = new Error('relation "fire_vx_tags" does not exist');
    err.code = '42P01';
    throw err;
  });
  assert.equal(vxMissingTbl.state, 'NO_DATA');

  let capturedSql = '';
  const vxOk = await vxRegimeTagsSummary(async (sql) => {
    capturedSql = sql;
    return {
      rows: [
        { regime: 'STRESS', reason: null, tagged_at: '2026-11-23T01:00:00Z', setup_type: 'GLOBEX_FLUSH_REVERSAL_LONG', fired_at: '2026-11-22 18:55:00' },
        { regime: 'CONTANGO', reason: null, tagged_at: '2026-11-23T15:00:00Z', setup_type: 'PD_VAH_FADE_SHORT', fired_at: '2026-11-23 09:45:00' },
        { regime: 'UNKNOWN', reason: 'VX2_STALE', tagged_at: '2026-11-23T16:00:00Z', setup_type: 'IB_BULLISH', fired_at: '2026-11-23 10:35:00' },
        { regime: 'UNKNOWN', reason: 'VX2_STALE', tagged_at: '2026-11-23T16:05:00Z', setup_type: 'UNKNOWN_CUSTOM_TYPE', fired_at: '2026-11-23 10:40:00' },
      ],
    };
  });
  assert.ok(!/actual_pnl|broker_pnl|resolution/i.test(capturedSql), 'VX SQL must be outcome-blind');
  assert.equal(vxOk.state, 'OK');
  assert.equal(vxOk.total, 4);
  assert.equal(vxOk.byRegime.STRESS, 1);
  assert.equal(vxOk.byRegime.CONTANGO, 1);
  assert.equal(vxOk.byRegime.UNKNOWN, 2);
  assert.equal(vxOk.byKind.MARKET_MECHANICS, 1);
  assert.equal(vxOk.byKind.LEVEL, 1);
  assert.equal(vxOk.byKind.STRUCTURE, 1);
  assert.equal(vxOk.byKind.OTHER, 1);
  assert.equal(vxOk.unknownCount, 2);
  assert.equal(vxOk.unknownShare, 0.5);
  assert.deepEqual(vxOk.unknownReasons, [{ reason: 'VX2_STALE', count: 2 }]);
  assert.equal(vxOk.latestFiredAt, '2026-11-23 10:40:00');

  // 4. forward_variants_counts.json -> blind counts only
  const fvPath = path.join(tmp, 'forward_variants_counts.json');
  fs.writeFileSync(fvPath, JSON.stringify({
    generatedAt: '2026-11-24T01:00:00Z',
    forward_start: '2026-11-23',
    watermark: '2026-11-23',
    later_entry: {
      cohorts: {
        AMT_TELL: { progress: { fires: 12, target_fires: 120, days: 2, target_days: 25, primary_met: false, fallback_met: false } },
        VACUUM_EXP: { progress: { fires: 18, target_fires: 200, days: 2, target_days: 25, primary_met: false, fallback_met: false } },
      },
      read_trigger: { earliest_date: '2027-01-08', trading_sessions: 2, target_fallback_sessions: 60, ready_for_read: false },
    },
    trun: {
      read_trigger: { earliest_date: '2027-01-08', fires: 15, days: 2, target_days: 40, t1_touches: 6, activated_runners: 4, target_activated_runners: 60, clean_rth_sessions: 2, target_clean_rth_sessions: 60, ready_for_read: false },
    },
  }));
  const fvOk = await forwardVariantsSummary(fvPath);
  assert.equal(fvOk.state, 'OK');
  assert.equal(fvOk.laterEntry.amtTell.fires, 12);
  assert.equal(fvOk.laterEntry.vacuumExp.fires, 18);
  assert.equal(fvOk.trun.activatedRunners, 4);

  // 5. SIM1_STEPDOWN rows -> NO_DATA when empty, status & counts only when populated
  const sdEmpty = await sim1StepdownSummary(async () => ({ rows: [] }));
  assert.equal(sdEmpty.state, 'NO_DATA');

  const sdOk = await sim1StepdownSummary(async () => ({
    rows: [
      { signal_name: 'FAILED_AUCTION_LONG', run_date: '2026-11-25', notes: JSON.stringify({ status: 'DEMOTED', n: 20, setup_status: 'ACTIVE', would_demote_ev: true, ci90: [-40, -2] }) },
      { signal_name: 'OPEN_DRIVE_SHORT', run_date: '2026-11-25', notes: JSON.stringify({ status: 'OK', n: 22, setup_status: 'ACTIVE', would_demote_ev: false }) },
      { signal_name: 'VWAP_RECLAIM_SHORT', run_date: '2026-11-25', notes: JSON.stringify({ status: 'INSUFFICIENT', n: 3, setup_status: 'SUPPRESS', would_demote_ev: true }) },
    ],
  }));
  assert.equal(sdOk.state, 'OK');
  assert.equal(sdOk.evaluated, 3);
  assert.deepEqual(sdOk.demoted, ['FAILED_AUCTION_LONG']);
  assert.equal(sdOk.ok, 1);
  assert.equal(sdOk.insufficient, 1);
  assert.equal(sdOk.suppressed, 1);
  assert.equal(sdOk.wouldDemoteEvCount, 2);
  assert.ok(!JSON.stringify(sdOk).includes('ci90'), 'no CI dollar values leaked');

  console.log('ALL J17 UNIT TESTS PASSED (5 groups)');
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
