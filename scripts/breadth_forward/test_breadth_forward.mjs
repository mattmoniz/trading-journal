import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  isValidRthFire,
  mergeFiresAppendOnly,
  buildCountsSummary,
  validateReadGuards,
} from './breadth_forward.mjs';
import { etStrToUtcMs } from '../backtest_multi_feed_ablation_20261119.mjs';

const FROZEN_PREREG = '# Prereg\nStatus: FROZEN 2026-12-03\n';
const DRAFT_PREREG = '# Prereg\nStatus: DRAFT 2026-12-02\n';

const FULL_SUMMARY = {
  tests: {
    T1_ABV_OR5_FADE: { abvCalm: 65, abvExtreme: 80, sessions: 50 },
    T2_NISS_LIQ_RTH_STRESS: { nissExtreme: 62, nissBalanced: 60, sessions: 45 },
  },
};

test('--read refuses before 2027-06-03', () => {
  const g = validateReadGuards({ todayEt: '2027-06-02', preregText: FROZEN_PREREG, summary: FULL_SUMMARY });
  assert.equal(g.ok, false);
  assert.ok(g.reasons.some(r => r.includes('2027-06-03')));
});

test('--read refuses when any group has < 60 trades', () => {
  const thinSummary = {
    tests: {
      T1_ABV_OR5_FADE: { abvCalm: 65, abvExtreme: 80, sessions: 50 },
      T2_NISS_LIQ_RTH_STRESS: { nissExtreme: 59, nissBalanced: 60, sessions: 45 },
    },
  };
  const g = validateReadGuards({ todayEt: '2027-06-03', preregText: FROZEN_PREREG, summary: thinSummary });
  assert.equal(g.ok, false);
  assert.ok(g.reasons.some(r => r.includes('nissExtreme=59 < 60')));
});

test('--read refuses while prereg is DRAFT (not Status: FROZEN)', () => {
  const g = validateReadGuards({ todayEt: '2027-06-03', preregText: DRAFT_PREREG, summary: FULL_SUMMARY });
  assert.equal(g.ok, false);
  assert.ok(g.reasons.some(r => r.includes('FROZEN')));
});

test('--read allows only when date >= 2027-06-03, Status: FROZEN, and all groups >= 60', () => {
  const g = validateReadGuards({ todayEt: '2027-06-03', preregText: FROZEN_PREREG, summary: FULL_SUMMARY, t3Summary: { top: 60, bottom: 75 } });
  assert.equal(g.ok, true);
  assert.equal(g.reasons.length, 0);
});

test('--read refuses when T3 is missing or any T3 group has < 60 (J205 fix 1)', () => {
  const miss = validateReadGuards({ todayEt: '2027-06-03', preregText: FROZEN_PREREG, summary: FULL_SUMMARY });
  assert.equal(miss.ok, false);
  assert.ok(miss.reasons.some(r => r.includes('T3 summary missing')));
  const thin = validateReadGuards({ todayEt: '2027-06-03', preregText: FROZEN_PREREG, summary: FULL_SUMMARY, t3Summary: { top: 59, bottom: 200 } });
  assert.equal(thin.ok, false);
  assert.ok(thin.reasons.some(r => r.includes('T3 top=59 < 60')));
});

test('Globex-time fire is never included; RTH fire is included', () => {
  const gbxMorning = { fam: 'OR5_FADE', entryUtc: etStrToUtcMs('2026-12-03 08:30:00'), isRth: false };
  const gbxEvening = { fam: 'LIQ_RTH', entryUtc: etStrToUtcMs('2026-12-03 18:30:00'), isRth: false };
  const gbxClose = { fam: 'OR5_FADE', entryUtc: etStrToUtcMs('2026-12-03 16:00:00'), isRth: true };
  const rthValid = { fam: 'OR5_FADE', entryUtc: etStrToUtcMs('2026-12-03 09:35:00'), isRth: true };

  assert.equal(isValidRthFire(gbxMorning), false);
  assert.equal(isValidRthFire(gbxEvening), false);
  assert.equal(isValidRthFire(gbxClose), false);
  assert.equal(isValidRthFire(rthValid), true);
});

test('dedupe on rerun and summary has strictly no P&L fields', () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'bf-test-'));
  const firesPath = path.join(tmpDir, 'fires.jsonl');
  const sampleFires = [
    {
      fam: 'OR5_FADE',
      date: '2026-12-03',
      entryUtc: etStrToUtcMs('2026-12-03 09:40:00'),
      setupType: 'OR5_HIGH_FADE_SHORT',
      isRth: true,
      v: { spStress: false },
      ms: { abvCalm: true, abvExtreme: false, nissBalanced: null, nissExtreme: null },
      netDollars: 999.99, // must NEVER leak into fires.jsonl or summary.json
    },
    {
      fam: 'LIQ_RTH',
      date: '2026-12-03',
      entryUtc: etStrToUtcMs('2026-12-03 10:15:00'),
      setupType: 'LIQ_RTH',
      isRth: true,
      v: { spStress: true },
      ms: { abvCalm: null, abvExtreme: null, nissBalanced: false, nissExtreme: true },
      netDollars: -500.0,
    },
    {
      // Globex fire must be dropped
      fam: 'OR5_FADE',
      date: '2026-12-03',
      entryUtc: etStrToUtcMs('2026-12-03 03:00:00'),
      setupType: 'OR5_LOW_FADE_LONG',
      isRth: false,
      v: { spStress: false },
      ms: { abvCalm: true, abvExtreme: false },
    },
  ];

  const r1 = mergeFiresAppendOnly(firesPath, sampleFires);
  assert.equal(r1.appended, 2);
  assert.equal(r1.total, 2);

  // Rerun with same fires -> 0 appended, total stays 2
  const r2 = mergeFiresAppendOnly(firesPath, sampleFires);
  assert.equal(r2.appended, 0);
  assert.equal(r2.total, 2);

  const summary = buildCountsSummary(firesPath, '2026-12-03..2026-12-03', 1);
  assert.equal(summary.tests.T1_ABV_OR5_FADE.abvCalm, 1);
  assert.equal(summary.tests.T2_NISS_LIQ_RTH_STRESS.nissExtreme, 1);

  const forbidden = /pnl|mean|netDollars|diff|dollars|rawP|holmP/i;
  assert.equal(forbidden.test(JSON.stringify(summary)), false);
  assert.equal(forbidden.test(fs.readFileSync(firesPath, 'utf8')), false);

  fs.rmSync(tmpDir, { recursive: true, force: true });
});
