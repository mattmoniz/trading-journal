// Unit tests for server/services/vxTermStructure.js (no server, no DB writes).
// Run: node scripts/test_vx_term_structure.mjs

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  SCID_EPOCH_MS,
  SCID_HEADER_SIZE,
  SCID_RECORD_SIZE,
  VxTermStructureStore,
  computeCfeExpiryDate,
  getRollCutoffDate,
  parseVxSymbol,
  readScidTail,
  getVxStateAt,
  resetVxCacheForTests,
  refreshVxCache,
} from '../server/services/vxTermStructure.js';
import { etNaiveTimestampToMs } from '../server/services/acdShared.js';
import { shiftDays } from '../server/lib/dateMath.js';

let passed = 0;
let failed = 0;

async function test(name, fn) {
  try {
    await fn();
    passed++;
    console.log(`PASS  ${name}`);
  } catch (err) {
    failed++;
    console.error(`FAIL  ${name}: ${err.message}`);
    console.error(err.stack);
  }
}

// Helper: populate synthetic 1-min closes & RTH volumes across sessions
function makeSessionBars(sessions, {
  baseMinuteMod = 0,
  stepMinutes = 5,
  barsPerSession = 20,
  priceFn,
  rthVolFn,
} = {}) {
  const minuteCloses = new Map();
  const rthVolumeByDate = new Map();
  for (let sIdx = 0; sIdx < sessions.length; sIdx++) {
    const d = sessions[sIdx];
    const rthStartMs = etNaiveTimestampToMs(`${d} 09:30:00`);
    for (let j = 0; j < barsPerSession; j++) {
      const utcMs = rthStartMs + (baseMinuteMod + j * stepMinutes) * 60000;
      const px = priceFn(d, sIdx, j, utcMs);
      if (px != null) minuteCloses.set(utcMs, px);
    }
    if (rthVolFn) {
      const vol = rthVolFn(d, sIdx);
      if (vol != null) rthVolumeByDate.set(d, vol);
    }
  }
  return { minuteCloses, rthVolumeByDate };
}

function makeWeekdays(startDate, count) {
  const out = [];
  let d = startDate;
  while (out.length < count) {
    const dow = new Date(`${d}T12:00:00Z`).getUTCDay();
    if (dow !== 0 && dow !== 6) out.push(d);
    d = shiftDays(d, 1);
  }
  return out;
}

// Helper: write synthetic .scid binary file
function writeSyntheticScid(filePath, records) {
  const buf = Buffer.alloc(SCID_HEADER_SIZE + records.length * SCID_RECORD_SIZE);
  buf.write('SCID', 0, 4, 'ascii');
  buf.writeUInt32LE(SCID_HEADER_SIZE, 4);
  buf.writeUInt32LE(SCID_RECORD_SIZE, 8);
  for (let i = 0; i < records.length; i++) {
    const off = SCID_HEADER_SIZE + i * SCID_RECORD_SIZE;
    const { utcMs, close, vol = 1 } = records[i];
    const us = BigInt(Math.round((utcMs - SCID_EPOCH_MS) * 1000));
    buf.writeBigInt64LE(us, off);
    buf.writeFloatLE(0, off + 8);
    buf.writeFloatLE(close, off + 12);
    buf.writeFloatLE(close, off + 16);
    buf.writeFloatLE(close, off + 20);
    buf.writeUInt32LE(1, off + 24);
    buf.writeUInt32LE(vol, off + 28);
    buf.writeUInt32LE(0, off + 32);
    buf.writeUInt32LE(vol, off + 36);
  }
  fs.writeFileSync(filePath, buf);
}

await test('1. CFE expiry calendar & contract parsing match real 2026-2027 schedule', () => {
  // Exact match to scratch/build_vx_1m_cache_20261119.py EXPIRY_CUTOFF (Friday before Wednesday expiry)
  assert.equal(computeCfeExpiryDate(2026, 7), '2026-07-22');  // VXN26
  assert.equal(getRollCutoffDate(2026, 7), '2026-07-17');
  assert.equal(computeCfeExpiryDate(2026, 8), '2026-08-19');  // VXQ26
  assert.equal(getRollCutoffDate(2026, 8), '2026-08-14');
  assert.equal(computeCfeExpiryDate(2026, 9), '2026-09-16');  // VXU26
  assert.equal(getRollCutoffDate(2026, 9), '2026-09-11');
  assert.equal(computeCfeExpiryDate(2026, 10), '2026-10-21'); // VXV26
  assert.equal(getRollCutoffDate(2026, 10), '2026-10-16');
  assert.equal(computeCfeExpiryDate(2026, 11), '2026-11-18'); // VXX26
  assert.equal(getRollCutoffDate(2026, 11), '2026-11-13');
  assert.equal(computeCfeExpiryDate(2026, 12), '2026-12-16'); // VXZ26
  assert.equal(getRollCutoffDate(2026, 12), '2026-12-11');
  assert.equal(computeCfeExpiryDate(2027, 1), '2027-01-20');  // VXF27
  assert.equal(computeCfeExpiryDate(2024, 6), '2024-06-18');  // VXM24: Wed 06-19 Juneteenth -> Tue (Hydrogen J34, real data)
  assert.equal(computeCfeExpiryDate(2026, 5), '2026-05-19');  // VXK26: 3rd Fri 2026-06-19 Juneteenth -> Thu 06-18 - 30 (J34)
  assert.equal(computeCfeExpiryDate(2021, 6), '2021-06-16');  // pre-2022: Juneteenth not yet a CFE holiday, plain rule
  assert.equal(computeCfeExpiryDate(2025, 6), '2025-06-18');  // VXM25: normal Wednesday
  assert.equal(getRollCutoffDate(2027, 1), '2027-01-15');

  const p = parseVxSymbol('VXF27_FUT_CFE.scid');
  assert.equal(p.symbol, 'VXF27');
  assert.equal(p.year, 2027);
  assert.equal(p.month, 1);
  assert.equal(parseVxSymbol('NQU26.CME.scid'), null);
});

await test('2. Forward-only roll on volume cross, CFE expiry week, and Dec->Jan boundary', () => {
  // Dates spanning Nov 2026 expiry week (VXX26 expires 2026-11-18; cutoff 2026-11-13)
  // AND Dec 2026 expiry week (VXZ26 expires 2026-12-16; cutoff 2026-12-11)
  const days = ['2026-11-11', '2026-11-12', '2026-11-13', '2026-11-16', '2026-12-10', '2026-12-11', '2026-12-14'];
  // Scenario A: VXX26 volume stays higher than VXZ26 even on Nov 12, then hits CFE expiry cutoff on Fri 2026-11-13 -> rolls at 18:00 ET
  // Also even if VXZ26 volume dips back below VXX26 on 2026-11-16, roll is forward-only and NEVER reverts.
  // Scenario B: VXZ26 -> VXF27 volume crosses on Thu 2026-12-10 (before Fri 12-11 cutoff), then VXZ26 has higher volume on 12-14 -> never reverts.
  const store = new VxTermStructureStore([
    {
      symbol: 'VXX26',
      ...makeSessionBars(days.slice(0, 4), {
        priceFn: () => 20,
        rthVolFn: (d) => ({ '2026-11-11': 5000, '2026-11-12': 5000, '2026-11-13': 5000, '2026-11-16': 9000 }[d]),
      }),
    },
    {
      symbol: 'VXZ26',
      ...makeSessionBars(days, {
        priceFn: () => 21,
        rthVolFn: (d) => ({
          '2026-11-11': 2000, '2026-11-12': 2000, '2026-11-13': 2000, '2026-11-16': 1000,
          '2026-12-10': 3000, '2026-12-11': 4000, '2026-12-14': 5000,
        }[d]),
      }),
    },
    {
      symbol: 'VXF27',
      ...makeSessionBars(days, {
        priceFn: () => 22,
        rthVolFn: (d) => ({
          '2026-11-11': 500, '2026-11-12': 500, '2026-11-13': 500, '2026-11-16': 500,
          '2026-12-10': 3500, '2026-12-11': 3000, '2026-12-14': 1000,
        }[d]),
      }),
    },
    {
      symbol: 'VXG27',
      ...makeSessionBars(['2026-12-14'], {
        priceFn: () => 22.5,
        rthVolFn: () => 100,
      }),
    },
  ]);

  // Before 2026-11-13 18:00 ET: front = VXX26, next = VXZ26
  let c = store.getContractsAt(etNaiveTimestampToMs('2026-11-13 15:00:00'));
  assert.equal(c.front.symbol, 'VXX26');
  assert.equal(c.next.symbol, 'VXZ26');

  // At/after 2026-11-13 18:00 ET (entering CFE expiry week): rolled to VXZ26 / VXF27
  c = store.getContractsAt(etNaiveTimestampToMs('2026-11-13 18:00:00'));
  assert.equal(c.front.symbol, 'VXZ26');
  assert.equal(c.next.symbol, 'VXF27');

  // Forward-only check: on 2026-11-17 (during expiry week, even if VXX26 volume spiked), never rolls backward
  c = store.getContractsAt(etNaiveTimestampToMs('2026-11-17 10:00:00'));
  assert.equal(c.front.symbol, 'VXZ26');

  // Dec -> Jan year boundary: VXZ26 -> VXF27 rolled at 2026-12-10 18:00 ET on volume cross
  c = store.getContractsAt(etNaiveTimestampToMs('2026-12-10 17:59:00'));
  assert.equal(c.front.symbol, 'VXZ26');
  c = store.getContractsAt(etNaiveTimestampToMs('2026-12-10 18:00:00'));
  assert.equal(c.front.symbol, 'VXF27');
  assert.equal(c.next.symbol, 'VXG27');

  // Expired contract safety bound even with NO RTH volume records:
  const sparseStore = new VxTermStructureStore([
    { symbol: 'VXX26', minuteCloses: new Map([[etNaiveTimestampToMs('2026-11-18 08:30:00'), 20]]), rthVolumeByDate: new Map() },
    { symbol: 'VXZ26', minuteCloses: new Map([[etNaiveTimestampToMs('2026-11-18 10:00:00'), 21]]), rthVolumeByDate: new Map() },
    { symbol: 'VXF27', minuteCloses: new Map([[etNaiveTimestampToMs('2026-11-18 10:00:00'), 22]]), rthVolumeByDate: new Map() },
  ]);
  assert.equal(sparseStore.getContractsAt(etNaiveTimestampToMs('2026-11-18 08:45:00')).front.symbol, 'VXX26');
  assert.equal(sparseStore.getContractsAt(etNaiveTimestampToMs('2026-11-18 09:05:00')).front.symbol, 'VXZ26');
});

await test('3. Causal 15-min delay (< floor(t) - 15 min) & poisoned future bars never leak', () => {
  const days = makeWeekdays('2026-10-20', 22); // 21 prior + 1 test day
  const testDay = days[days.length - 1];
  const priorDays = days.slice(0, -1);

  const m1 = makeSessionBars(priorDays, { barsPerSession: 10, priceFn: (_, s) => 18 + (s % 5) * 0.2 });
  const m2 = makeSessionBars(priorDays, { barsPerSession: 10, priceFn: (_, s) => 19 + (s % 5) * 0.4 });

  // On testDay: place exact bars at 10:14 (usable at 10:30), 10:15 (NOT usable at 10:30!), and poisoned 10:25
  const t1014 = etNaiveTimestampToMs(`${testDay} 10:14:00`);
  const t1015 = etNaiveTimestampToMs(`${testDay} 10:15:00`);
  const t1025 = etNaiveTimestampToMs(`${testDay} 10:25:00`);

  m1.minuteCloses.set(t1014, 20.0);
  m2.minuteCloses.set(t1014, 21.0);
  // Poisoned bars at exact cutoff 10:15 and future 10:25 (would be extreme outliers if leaked)
  m1.minuteCloses.set(t1015, 99.0);
  m2.minuteCloses.set(t1015, 50.0);
  m1.minuteCloses.set(t1025, 150.0);
  m2.minuteCloses.set(t1025, 40.0);

  const poisonedStore = new VxTermStructureStore([
    { symbol: 'VXZ26', ...m1 },
    { symbol: 'VXF27', ...m2 },
  ]);

  // Clean store without 10:15 or 10:25
  const cleanM1 = new Map([...m1.minuteCloses].filter(([ts]) => ts <= t1014));
  const cleanM2 = new Map([...m2.minuteCloses].filter(([ts]) => ts <= t1014));
  const cleanStore = new VxTermStructureStore([
    { symbol: 'VXZ26', minuteCloses: cleanM1, rthVolumeByDate: m1.rthVolumeByDate },
    { symbol: 'VXF27', minuteCloses: cleanM2, rthVolumeByDate: m2.rthVolumeByDate },
  ]);

  // Query at t = 10:30:45 -> floor(t) - 15m = 10:15:00 -> strict < 10:15:00 must pick 10:14:00!
  const tagPoisoned = poisonedStore.getAt(`${testDay} 10:30:45`);
  const tagClean = cleanStore.getAt(`${testDay} 10:30:45`);
  assert.deepEqual(tagPoisoned, tagClean);
  assert.equal(tagPoisoned.vx1, 20.0);
  assert.equal(tagPoisoned.vx2, 21.0);
  assert.equal(tagPoisoned.spread, 1.0);
  assert.equal(tagPoisoned.vx_bar_ts, `${testDay} 10:14:00`);

  // One minute later (t = 10:31:00 -> cutoff 10:16:00), 10:15:00 becomes visible
  const tag1031 = poisonedStore.getAt(`${testDay} 10:31:00`);
  assert.equal(tag1031.vx1, 99.0);
  assert.equal(tag1031.vx_bar_ts, `${testDay} 10:15:00`);
});

await test('4. P33/P67 use strictly prior 20 sessions (current-session & >20-session isolation)', () => {
  const days = makeWeekdays('2026-10-15', 25); // 24 prior + 1 test day
  const testDay = days[days.length - 1];
  const oldDays = days.slice(0, 4);        // outside 20-session window!
  const active20Days = days.slice(4, 24);  // exact prior 20 sessions

  const m1 = new Map();
  const m2 = new Map();
  // Put extreme outliers in oldDays (outside 20 sessions) — must be ignored
  for (const d of oldDays) {
    const t0 = etNaiveTimestampToMs(`${d} 09:30:00`);
    for (let j = 0; j < 5; j++) {
      m1.set(t0 + j * 300000, 100);
      m2.set(t0 + j * 300000, 10);
    }
  }
  // In active20Days: 5 samples per session * 20 sessions = 100 samples
  // Spread progresses 0.1..2.0 evenly across the 20 sessions
  for (let s = 0; s < active20Days.length; s++) {
    const d = active20Days[s];
    const t0 = etNaiveTimestampToMs(`${d} 09:30:00`);
    for (let j = 0; j < 5; j++) {
      const vx1 = 15 + s * 0.5;
      const sp = 0.1 + s * 0.1;
      m1.set(t0 + j * 300000, vx1);
      m2.set(t0 + j * 300000, vx1 + sp);
    }
  }

  // Put extreme bars EARLIER in testDay (e.g. 09:30..10:14) AND future day — must NOT alter P33/P67 for testDay!
  const m1WithTodayOutliers = new Map(m1);
  const m2WithTodayOutliers = new Map(m2);
  const tTestOpen = etNaiveTimestampToMs(`${testDay} 09:30:00`);
  for (let j = 0; j < 10; j++) {
    m1WithTodayOutliers.set(tTestOpen + j * 300000, 80);
    m2WithTodayOutliers.set(tTestOpen + j * 300000, 10); // spread = -70
  }
  const tEvalBar = etNaiveTimestampToMs(`${testDay} 10:40:00`);
  m1.set(tEvalBar, 20);
  m2.set(tEvalBar, 21);
  m1WithTodayOutliers.set(tEvalBar, 20);
  m2WithTodayOutliers.set(tEvalBar, 21);

  const sBase = new VxTermStructureStore([{ symbol: 'VXZ26', minuteCloses: m1 }, { symbol: 'VXF27', minuteCloses: m2 }]);
  const sOutliers = new VxTermStructureStore([{ symbol: 'VXZ26', minuteCloses: m1WithTodayOutliers }, { symbol: 'VXF27', minuteCloses: m2WithTodayOutliers }]);

  const tagBase = sBase.getAt(`${testDay} 11:00:00`);
  const tagOutliers = sOutliers.getAt(`${testDay} 11:00:00`);

  assert.equal(tagBase.vx1_p33, tagOutliers.vx1_p33);
  assert.equal(tagBase.vx1_p67, tagOutliers.vx1_p67);
  assert.equal(tagBase.spread_p33, tagOutliers.spread_p33);
  assert.equal(tagBase.spread_p67, tagOutliers.spread_p67);
  // Ensure oldDays outliers (vx1=100, spread=-90) were excluded by the 20-session window
  assert.ok(tagBase.vx1_p67 < 26, `expected vx1_p67 < 26, got ${tagBase.vx1_p67}`);
  assert.ok(tagBase.spread_p33 > 0, `expected spread_p33 > 0, got ${tagBase.spread_p33}`);
});

await test('5. Null + reason on VX2 missing, VX2 stale (>120m), VX1 stale, and insufficient history', () => {
  const days = makeWeekdays('2026-10-20', 22);
  const testDay = days[days.length - 1];
  const priorDays = days.slice(0, -1);

  const m1 = makeSessionBars(priorDays, { barsPerSession: 5, priceFn: () => 20 });
  const m2 = makeSessionBars(priorDays, { barsPerSession: 5, priceFn: () => 21 });

  // Boundary: query at 12:00:00 -> availCutoffUtc = 11:45:00
  const t0945 = etNaiveTimestampToMs(`${testDay} 09:45:00`); // exactly 120 min before 11:45 -> VALID
  const t0944 = etNaiveTimestampToMs(`${testDay} 09:44:00`); // 121 min before 11:45 -> STALE
  const t1140 = etNaiveTimestampToMs(`${testDay} 11:40:00`); // 5 min before 11:45 -> FRESH

  // VX2 missing completely
  const noVx2Map = new Map(m1.minuteCloses);
  noVx2Map.set(t1140, 20.5);
  const storeNoVx2 = new VxTermStructureStore([{ symbol: 'VXZ26', minuteCloses: noVx2Map }]);
  const tagNoVx2 = storeNoVx2.getAt(`${testDay} 12:00:00`);
  assert.equal(tagNoVx2.vx2, null);
  assert.equal(tagNoVx2.spread, null);
  assert.equal(tagNoVx2.regime, 'UNKNOWN');
  assert.match(tagNoVx2.reason, /VX2_MISSING/);

  // VX2 stale (121 min) vs exactly 120 min (fresh)
  const m1Fresh = new Map(m1.minuteCloses);
  m1Fresh.set(t1140, 20.5);
  const m2Stale = new Map(m2.minuteCloses);
  m2Stale.set(t0944, 21.5);
  const storeStale2 = new VxTermStructureStore([
    { symbol: 'VXZ26', minuteCloses: m1Fresh },
    { symbol: 'VXF27', minuteCloses: m2Stale },
  ]);
  const tagStale2 = storeStale2.getAt(`${testDay} 12:00:00`);
  assert.equal(tagStale2.vx2, null);
  assert.equal(tagStale2.spread, null);
  assert.equal(tagStale2.regime, 'UNKNOWN');
  assert.match(tagStale2.reason, /VX2_STALE/);

  const m2Exact120 = new Map(m2.minuteCloses);
  m2Exact120.set(t0945, 21.5);
  const storeExact120 = new VxTermStructureStore([
    { symbol: 'VXZ26', minuteCloses: m1Fresh },
    { symbol: 'VXF27', minuteCloses: m2Exact120 },
  ]);
  const tagExact120 = storeExact120.getAt(`${testDay} 12:00:00`);
  assert.equal(tagExact120.vx2, 21.5);
  assert.equal(tagExact120.spread, 1.0);
  assert.notEqual(tagExact120.regime, 'UNKNOWN');
  assert.equal(tagExact120.reason, null);

  // VX1 stale
  const m1Stale = new Map(m1.minuteCloses);
  m1Stale.set(t0944, 20.5);
  const storeStale1 = new VxTermStructureStore([
    { symbol: 'VXZ26', minuteCloses: m1Stale },
    { symbol: 'VXF27', minuteCloses: m2Exact120 },
  ]);
  const tagStale1 = storeStale1.getAt(`${testDay} 12:00:00`);
  assert.equal(tagStale1.vx1, null);
  assert.equal(tagStale1.vx2, null);
  assert.equal(tagStale1.regime, 'UNKNOWN');
  assert.match(tagStale1.reason, /VX1_STALE/);

  // Insufficient prior history (< 60 samples)
  const tinyStore = new VxTermStructureStore([
    { symbol: 'VXZ26', minuteCloses: new Map([[etNaiveTimestampToMs('2026-11-19 10:00:00'), 20], [t1140, 20.5]]) },
    { symbol: 'VXF27', minuteCloses: new Map([[etNaiveTimestampToMs('2026-11-19 10:00:00'), 21], [t1140, 21.5]]) },
  ]);
  const tagTiny = tinyStore.getAt(`${testDay} 12:00:00`);
  assert.equal(tagTiny.regime, 'UNKNOWN');
  assert.match(tagTiny.reason, /INSUFFICIENT_HISTORY/);
});

await test('6. Regime mapping (STRESS / NEUTRAL / CONTANGO / UNKNOWN) and VARCHAR(10) fit', () => {
  const days = makeWeekdays('2026-10-20', 22);
  const testDay = days[days.length - 1];
  const priorDays = days.slice(0, -1);

  // Spread distribution over prior 20 sessions: 0.0, 1.0, 2.0, 3.0 equally -> P33=1.0, P67=2.0
  const m1 = makeSessionBars(priorDays, { barsPerSession: 8, priceFn: () => 20 });
  const m2 = makeSessionBars(priorDays, { barsPerSession: 8, priceFn: (_, __, j) => 20 + (j % 4) });

  const tStress = etNaiveTimestampToMs(`${testDay} 10:00:00`);
  const tNeutral = etNaiveTimestampToMs(`${testDay} 11:00:00`);
  const tContango = etNaiveTimestampToMs(`${testDay} 12:00:00`);

  m1.minuteCloses.set(tStress, 20); m2.minuteCloses.set(tStress, 20.5);   // spread 0.5 <= P33(1.0) -> STRESS
  m1.minuteCloses.set(tNeutral, 20); m2.minuteCloses.set(tNeutral, 21.5); // spread 1.5 in (1.0, 2.0) -> NEUTRAL
  m1.minuteCloses.set(tContango, 20); m2.minuteCloses.set(tContango, 22.5); // spread 2.5 >= P67(2.0) -> CONTANGO

  const store = new VxTermStructureStore([
    { symbol: 'VXZ26', ...m1 },
    { symbol: 'VXF27', ...m2 },
  ]);

  const rStress = store.getAt(`${testDay} 10:20:00`);
  const rNeutral = store.getAt(`${testDay} 11:20:00`);
  const rContango = store.getAt(`${testDay} 12:20:00`);

  assert.equal(rStress.regime, 'STRESS');
  assert.equal(rNeutral.regime, 'NEUTRAL');
  assert.equal(rContango.regime, 'CONTANGO');

  for (const reg of ['STRESS', 'CONTANGO', 'NEUTRAL', 'UNKNOWN']) {
    assert.ok(reg.length <= 10, `${reg} exceeds VARCHAR(10)`);
  }
});

await test('7. Synthetic .scid tail reader (seek, incremental tail, shrink recovery, fail-soft)', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vx-scid-test-'));
  try {
    const scidPath = path.join(tmpDir, 'VXZ26_FUT_CFE.scid');
    const t0 = etNaiveTimestampToMs('2026-11-01 10:00:00');
    const recs = [];
    for (let i = 0; i < 500; i++) {
      recs.push({ utcMs: t0 + i * 60000, close: 20 + i * 0.01, vol: 5 });
    }
    writeSyntheticScid(scidPath, recs);

    // Tail read starting at record 400 (must skip earlier records cleanly)
    const minUtcMs = t0 + 400 * 60000;
    const t1 = readScidTail(scidPath, { minUtcMs });
    assert.equal(t1.minuteCloses.size, 100);
    assert.equal(roundTo2(t1.minuteCloses.get(t0 + 499 * 60000)), 24.99);

    // Incremental append read: reads ONLY newly appended records
    const extra = [{ utcMs: t0 + 500 * 60000, close: 25.5, vol: 12 }];
    writeSyntheticScid(scidPath, [...recs, ...extra]);
    const t2 = readScidTail(scidPath, { minUtcMs, fromOffset: t1.nextOffset, hdrSig: t1.hdrSig });
    assert.equal(t2.recordsRead, 1);
    assert.equal(t2.reset, false);
    assert.equal(t2.minuteCloses.get(t0 + 500 * 60000), 25.5);

    // File compaction/shrink detection: resets cleanly
    writeSyntheticScid(scidPath, recs.slice(-20));
    const t3 = readScidTail(scidPath, { minUtcMs, fromOffset: t2.nextOffset, hdrSig: t2.hdrSig });
    assert.equal(t3.reset, true);
    assert.equal(t3.minuteCloses.size, 20);

    // Fail-soft on missing directory: never throws
    resetVxCacheForTests();
    const missingState = await getVxStateAt(Date.now(), { dataDir: path.join(tmpDir, 'nonexistent'), force: true });
    assert.equal(missingState.regime, 'UNKNOWN');
    assert.match(missingState.reason, /READ_ERROR/);
  } finally {
    resetVxCacheForTests();
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

await test('8. Repeated refreshes in ONE process pick up appended bars (2026-11-23 freeze regression: _refreshInFlight ordering)', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vx-refresh-test-'));
  try {
    resetVxCacheForTests();
    const t0 = Math.floor((Date.now() - 3 * 3600000) / 60000) * 60000;   // inside the 35-day lookback
    const mk = (n, base) => Array.from({ length: n }, (_, i) => ({ utcMs: t0 + i * 60000, close: base + i * 0.001, vol: 3 }));
    writeSyntheticScid(path.join(tmpDir, 'VXZ26_FUT_CFE.scid'), mk(60, 20));
    writeSyntheticScid(path.join(tmpDir, 'VXF27_FUT_CFE.scid'), mk(60, 21));
    const r1 = await refreshVxCache({ dataDir: tmpDir, force: true });
    assert.equal(r1.ok, true);
    writeSyntheticScid(path.join(tmpDir, 'VXZ26_FUT_CFE.scid'), mk(90, 20));   // 30 more minutes appended
    writeSyntheticScid(path.join(tmpDir, 'VXF27_FUT_CFE.scid'), mk(90, 21));
    const r2 = await refreshVxCache({ dataDir: tmpDir, force: true });
    assert.equal(r2.ok, true);
    assert.notEqual(r2, r1, 'second refresh returned the FIRST result object (stale in-flight promise)');
    if (r1.status?.latestSampleTs && r2.status?.latestSampleTs) assert.ok(r2.status.latestSampleTs > r1.status.latestSampleTs, `latest did not advance: ${r1.status.latestSampleTs} -> ${r2.status.latestSampleTs}`);
  } finally {
    resetVxCacheForTests();
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

function roundTo2(x) { return Math.round(x * 100) / 100; }

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed > 0 ? 1 : 0);
