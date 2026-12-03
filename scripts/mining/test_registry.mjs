#!/usr/bin/env node
import assert from 'node:assert/strict';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { query } from '../../server/db.js';
import {
  addCandidate,
  amendCandidate,
  freezeCandidate,
  moveStage,
  listCandidates,
  getHistory,
  payoffShapeFromExit,
} from './registry.mjs';

const TEST_SCHEMA = 'j204_test_registry';
const MIGRATION_SQL = fs.readFileSync(
  new URL('../migrations/create_mining_candidates_20261203.sql', import.meta.url),
  'utf8',
);

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'j204-reg-'));
const draftPrereg = path.join(tmpDir, 'DRAFT_PREREG.md');
const frozenPrereg = path.join(tmpDir, 'FROZEN_PREREG.md');
fs.writeFileSync(draftPrereg, '# Test Prereg\nStatus: DRAFT 2026-12-03\n', 'utf8');
fs.writeFileSync(frozenPrereg, '# Test Prereg\nStatus: FROZEN 2026-12-03\n', 'utf8');

async function run() {
  let passed = 0;
  const test = async (name, fn) => {
    await fn();
    passed += 1;
    console.log(`PASS: ${name}`);
  };

  try {
    await query(`DROP SCHEMA IF EXISTS ${TEST_SCHEMA} CASCADE`);
    await query(`CREATE SCHEMA ${TEST_SCHEMA}`);
    await query(`SET search_path TO ${TEST_SCHEMA}`);
    await query(MIGRATION_SQL);
    await query('SET search_path TO public');

    await test('payoffShapeFromExit matches evidence.py', async () => {
      assert.equal(payoffShapeFromExit(10, 30), 'left');
      assert.equal(payoffShapeFromExit(40, 20), 'symmetric_or_right');
      assert.equal(payoffShapeFromExit(20, 20), 'symmetric_or_right');
      assert.equal(payoffShapeFromExit(null, 20), 'left');
      assert.equal(payoffShapeFromExit(0, 20), 'left');
    });

    await test('addCandidate validates fields and derives payoff_shape', async () => {
      await assert.rejects(
        () => addCandidate({ slug: 'bad' }, { schema: TEST_SCHEMA }),
        /Missing or empty required string field/,
      );
      await assert.rejects(
        () =>
          addCandidate(
            {
              slug: 'bad-class',
              cohort: '2027-Q1',
              prior_class: 'Z',
              family: 'f1',
              hypothesis: 'h',
              sign: '+',
              target: 't',
              sessions: 'RTH',
              roots: ['NQ'],
              mde_usd: 10,
              n_max_sessions: 200,
              kill_rule: 'cusum',
            },
            { schema: TEST_SCHEMA },
          ),
        /prior_class/,
      );

      const c1 = await addCandidate(
        {
          slug: 'c1-ovn-drift',
          cohort: '2027-Q1',
          prior_class: 'A',
          family: 'overnight_drift',
          hypothesis: 'European open drift in NQ/ES',
          sign: 'long',
          target: '03:00-08:30 return',
          frozen_exit: { target_pts: 40, stop_pts: 20 },
          sessions: 'GLOBEX',
          roots: ['NQ', 'ES'],
          mde_usd: 10,
          n_max_sessions: 200,
          kill_rule: 'CUSUM vs 0 at h=12',
          next_step_tree: { if_pass: 'review + B0 replay', if_fail: 'park', if_continue: 'keep blind' },
        },
        { by: 'j204-test', schema: TEST_SCHEMA },
      );
      assert.equal(c1.stage, 'INTAKE');
      assert.equal(c1.payoff_shape, 'symmetric_or_right');
      assert.equal(Number(c1.weight), 2.0);   // class A default (opus_design 3.2)

      const c2 = await addCandidate(
        {
          slug: 'c2-left-skew',
          cohort: '2027-Q1',
          prior_class: 'B',
          family: 'close_flow',
          hypothesis: 'Close flow imbalance',
          sign: 'long',
          target: '15:30-16:00',
          frozen_exit: { target_pts: 10, stop_pts: 30 },
          sessions: 'RTH',
          roots: ['NQ'],
          mde_usd: 8,
          n_max_sessions: 240,
          kill_rule: 'CUSUM vs 0',
        },
        { by: 'j204-test', schema: TEST_SCHEMA },
      );
      assert.equal(c2.payoff_shape, 'left');
      assert.equal(Number(c2.weight), 1.0);   // class B default
    });

    await test('amendCandidate: INTAKE only, fixed class/weight, validated, history lists changes', async () => {
      await assert.rejects(() => amendCandidate('c2-left-skew', { prior_class: 'A' }, { schema: TEST_SCHEMA }), /not amendable/);
      await assert.rejects(() => amendCandidate('c2-left-skew', { n_max_sessions: -3 }, { schema: TEST_SCHEMA }), /n_max_sessions/);
      const a = await amendCandidate('c2-left-skew', { hypothesis: 'redesigned after critique', n_max_sessions: 333 }, { by: 'test', schema: TEST_SCHEMA });
      assert.equal(a.hypothesis, 'redesigned after critique');
      assert.equal(a.n_max_sessions, 333);
      assert.equal(Number(a.weight), 1.0);
      const h = await getHistory('c2-left-skew', { schema: TEST_SCHEMA });
      assert.match(h[h.length - 1].note, /changed: hypothesis, n_max_sessions/);
    });

    await test('freezeCandidate enforces DRY_OK and writes sha256 freeze_hash', async () => {
      await assert.rejects(
        () => freezeCandidate('c1-ovn-drift', frozenPrereg, { schema: TEST_SCHEMA }),
        /must be DRY_OK/,
      );
      await moveStage('c1-ovn-drift', 'DRY_OK', { by: 'j204-test', note: 'dry passed', schema: TEST_SCHEMA });
      const frozen = await freezeCandidate('c1-ovn-drift', frozenPrereg, { by: 'j204-test', schema: TEST_SCHEMA });
      assert.equal(frozen.stage, 'FROZEN');
      assert.match(frozen.freeze_hash, /^[0-9a-f]{64}$/);
      await assert.rejects(() => amendCandidate('c1-ovn-drift', { hypothesis: 'x' }, { schema: TEST_SCHEMA }), /INTAKE \/ DRY_OK only/);
    });

    await test('moveStage enforces legal transitions and FORWARD gates', async () => {
      await assert.rejects(
        () => moveStage('c2-left-skew', 'SCREEN', { schema: TEST_SCHEMA }),
        /Illegal stage move/,
      );
      await assert.rejects(
        () => moveStage('c1-ovn-drift', 'FORWARD', { preregPath: frozenPrereg, schema: TEST_SCHEMA }),
        /without a valid look_id/,
      );
      await assert.rejects(
        () => moveStage('c1-ovn-drift', 'FORWARD', { lookId: 801, preregPath: draftPrereg, schema: TEST_SCHEMA }),
        /does not have 'Status: FROZEN'/,
      );

      const fwd = await moveStage('c1-ovn-drift', 'FORWARD', {
        by: 'j204-test',
        note: 'started forward',
        lookId: 801,
        preregPath: frozenPrereg,
        schema: TEST_SCHEMA,
      });
      assert.equal(fwd.stage, 'FORWARD');
      assert.equal(fwd.look_id, 801);

      const parked = await moveStage('c2-left-skew', 'RETIRED', {
        by: 'j204-test',
        note: 'retired in test',
        schema: TEST_SCHEMA,
      });
      assert.equal(parked.stage, 'RETIRED');
      await assert.rejects(
        () => moveStage('c2-left-skew', 'INTAKE', { schema: TEST_SCHEMA }),
        /Illegal stage move/,
      );
    });

    await test('listCandidates and getHistory return expected rows', async () => {
      const all = await listCandidates({ schema: TEST_SCHEMA });
      assert.equal(all.length, 2);
      const fwdOnly = await listCandidates({ stage: 'FORWARD', schema: TEST_SCHEMA });
      assert.equal(fwdOnly.length, 1);
      assert.equal(fwdOnly[0].slug, 'c1-ovn-drift');

      const hist = await getHistory('c1-ovn-drift', { schema: TEST_SCHEMA });
      assert.deepEqual(
        hist.map((h) => `${h.from_stage ?? 'NONE'}->${h.to_stage}`),
        ['NONE->INTAKE', 'INTAKE->DRY_OK', 'DRY_OK->FROZEN', 'FROZEN->FORWARD'],
      );
    });

    console.log(`\nALL ${passed} REGISTRY TESTS PASSED`);
  } finally {
    await query('SET search_path TO public').catch(() => {});
    await query(`DROP SCHEMA IF EXISTS ${TEST_SCHEMA} CASCADE`).catch(() => {});
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

run()
  .then(() => process.exit(0))
  .catch((err) => {
    console.error(err);
    process.exit(1);
  });
