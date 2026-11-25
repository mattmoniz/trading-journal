// Unit tests for J30 Model Lineup registry & glossary sync (hr-001, hr-019, cv-112, blind rules).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  MODEL_LINEUP,
  MODEL_LINEUP_GROUPS,
  GLOSSARY_NON_LINEUP_NAMES,
  buildModelLineup,
} from './lib/modelLineup.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const GLOSSARY_PATH = path.join(ROOT, 'docs', 'MODEL_NAMES_GLOSSARY.md');

function parseGlossaryTables(md) {
  const entries = [];
  for (const line of md.split('\n')) {
    if (!line.startsWith('|')) continue;
    const cells = line.split('|').slice(1, -1).map((c) => c.trim());
    if (cells.length < 3) continue;
    if (cells[0] === 'Plain name' || /^-+$/.test(cells[0])) continue;
    const plainName = cells[0].replace(/^\*\*|\*\*$/g, '').trim();
    const oldName = cells[1].trim();
    const what = cells[2].trim();
    if (plainName) entries.push({ plainName, oldName, what });
  }
  return entries;
}

const glossaryMd = fs.readFileSync(GLOSSARY_PATH, 'utf8');
const glossaryEntries = parseGlossaryTables(glossaryMd);
const glossaryByPlain = new Map(glossaryEntries.map((e) => [e.plainName, e]));

// 1. Glossary sync: every registry row must match docs/MODEL_NAMES_GLOSSARY.md exact plainName + oldName,
//    and every glossary table entry must be accounted for by MODEL_LINEUP or GLOSSARY_NON_LINEUP_NAMES.
assert.equal(MODEL_LINEUP.length, 18, 'expected 18 lineup rows');
const lineupNames = new Set(MODEL_LINEUP.map((r) => r.plainName));
assert.equal(lineupNames.size, MODEL_LINEUP.length, 'lineup plainNames must be unique');

for (const row of MODEL_LINEUP) {
  const g = glossaryByPlain.get(row.plainName);
  assert.ok(g, `registry plainName "${row.plainName}" missing from docs/MODEL_NAMES_GLOSSARY.md`);
  assert.equal(row.oldName, g.oldName, `oldName mismatch for "${row.plainName}"`);
  assert.ok(MODEL_LINEUP_GROUPS.includes(row.group), `invalid group "${row.group}" on ${row.id}`);
  assert.ok(row.what && row.what.length <= 60, `what line > 60 chars on ${row.id}: "${row.what}" (${row.what?.length})`);
  assert.ok(['LIVE', 'SHADOW', 'FAILED', 'PARKED'].includes(row.lifecycle), `invalid lifecycle on ${row.id}`);
  assert.match(row.asOf, /^\d{4}-\d{2}-\d{2}$/, `invalid asOf date on ${row.id}`);
  assert.ok(row.glossaryLine && row.glossaryLine.length > 10, `missing glossaryLine on ${row.id}`);
  assert.ok(row.next?.review && row.next?.ifConfirmed && row.next?.ifFailed, `incomplete next-step tree on ${row.id}`);
}

const nonLineupSet = new Set(GLOSSARY_NON_LINEUP_NAMES);
for (const name of nonLineupSet) {
  assert.ok(glossaryByPlain.has(name), `GLOSSARY_NON_LINEUP_NAMES entry "${name}" missing from glossary`);
  assert.ok(!lineupNames.has(name), `entry "${name}" cannot be in both lineup and non-lineup sets`);
}
for (const g of glossaryEntries) {
  assert.ok(
    lineupNames.has(g.plainName) || nonLineupSet.has(g.plainName),
    `glossary table entry "${g.plainName}" is missing from scripts/lib/modelLineup.mjs`
  );
}

// 2. Absent keys (cv-112): never throws, statusFrom-backed rows say "not started".
const emptyEmpty = buildModelLineup({});
assert.equal(emptyEmpty.state, 'OK');
assert.equal(emptyEmpty.rows.length, 18);
for (const r of emptyEmpty.rows) {
  if (r.statusFrom) {
    assert.equal(r.countText, 'not started', `expected "not started" when ${r.statusFrom} absent on ${r.id}`);
  }
}
const nullRes = buildModelLineup(null);
assert.equal(nullRes.state, 'OK');
assert.equal(nullRes.rows.length, 18);

// 3. Throwing getters / malformed sub-objects -> handled by try/catch without throwing
const throwingOut = {
  get modelRShadow() { throw new Error('boom'); },
  forwardVariants: { state: 'OK', trun: null, laterEntry: 'bad' },
  researchBoard: { items: 'not-an-array' },
};
const safeRes = buildModelLineup(throwingOut);
assert.equal(safeRes.state, 'OK');
assert.equal(safeRes.rows.find((r) => r.id === 'model_r').countText, 'not started');

// 4. Populated blind fixture -> counts only, zero P&L / CI leaks
const pop = buildModelLineup({
  modelRShadow: { state: 'OK', summary: { fires: 14, halts: 1, breaches: 0, cushion_before: 1850 } },
  structureModel: { state: 'OK', era: { forwardDays: 11 }, daily: new Array(356).fill({}) },
  modelHistory: { charts: [{ title: 'Head 3 take / skip', verdict: 'NOT PASSED' }] },
  msmH60Watch: { state: 'OK', sessions: 3, fires: 71 },
  msmHead2Forward: { state: 'OK', sessions: 8, targetSessions: 60, predictions: 36360, refitGen: 1, learningCurveStatus: 'gen 1 (refit @5d, next @10d)' },
  forwardVariants: {
    state: 'OK',
    trun: { activatedRunners: 4, targetActivatedRunners: 60, days: 2, fires: 15 },
    laterEntry: { amtTell: { fires: 12 }, vacuumExp: { fires: 18 }, tradingSessions: 2, targetFallbackSessions: 60 },
    tightStop: { globex: { fires: 7, targetFires: 60, nights: 3 } },
    fsrContango: { fires: 9, targetFires: 150, days: 4 },
    noiseBandHold: { fires: 6, targetFires: 60, days: 8 },
  },
  researchBoard: {
    items: [{ slugKey: 'fwd_swing10_tag', row: 119, parts: [{ label: 'futility check', count: 5, target: 40 }, { label: 'final read', count: 5, target: 100 }] }],
  },
  simForwardTest: {
    state: 'OK',
    streams: [
      { name: 's1', resolved_filled: 4, fires: 9 },
      { name: 's2', resolved_filled: 8, fires: 14 },
    ],
  },
  sim1Stepdown: { state: 'OK', evaluated: 24, demoted: ['FAILED_AUCTION_LONG'] },
  vxRegimeTags: { state: 'OK', total: 6, unknownCount: 3 },
  modelRForecastSizing: { state: 'OK', sessions: 5, targetSessions: 60, fires: 410 },
});

const byId = Object.fromEntries(pop.rows.map((r) => [r.id, r]));
assert.equal(byId.model_r.countText, '14 fires · 1 halts');
assert.equal(byId.head_1.chipLabel, 'TESTING 11/60');
assert.equal(byId.head_1.countText, '11/60 fwd d · 356d total');
assert.equal(byId.h60.chipLabel, 'SHADOW');   // 2026-11-23: still counting nightly (watch-only), so SHADOW
assert.equal(byId.h60.countText, '3d · 71 fires');
assert.equal(byId.head_2_forward.chipLabel, 'TESTING 8/60');
assert.equal(byId.head_2_forward.countText, '8/60d · gen 1 · 36360 pts');
assert.equal(byId.trun.chipLabel, 'TESTING 4/60');
assert.equal(byId.trun.countText, '4/60 runners · 2d');
assert.equal(byId.later_entry.chipLabel, 'TESTING 2/60');
assert.equal(byId.later_entry.countText, '12 tell · 18 pull · 2/60d');
assert.equal(byId.vacuum_tight_stop.chipLabel, 'TESTING 7/60');
assert.equal(byId.vacuum_tight_stop.countText, '7/60 paired · 3n');
assert.equal(byId.fsr_contango_skip.chipLabel, 'TESTING 9/150');
assert.equal(byId.fsr_contango_skip.countText, '9/150 fires · 4d');
assert.equal(byId.noise_band_hold.chipLabel, 'TESTING 6/60');
assert.equal(byId.noise_band_hold.countText, '6/60 fires · 8d');
assert.equal(byId.swing10.chipLabel, 'TESTING 5/100');
assert.equal(byId.swing10.countText, '5/100d (chk @40d)');
assert.equal(byId.sim_forward_test.chipLabel, 'LIVE');
assert.equal(byId.sim_forward_test.countText, '12 filled · 23 fires');
assert.equal(byId.sim1_stepdown.countText, '24 types · 1 demoted');
assert.equal(byId.vx_regime_tags.countText, '6 tagged · 3 unk');
assert.equal(byId.volatility_forecast_sizing.chipLabel, 'TESTING 5/60');
assert.equal(byId.volatility_forecast_sizing.countText, '5/60d · 410 fires');

const serialized = JSON.stringify(pop);
for (const forbidden of ['actual_pnl', 'cushion_before', 'ci80', 'ci90', 'grandMean', '$']) {
  assert.ok(!serialized.includes(forbidden), `lineup JSON must not contain ${forbidden}`);
}

console.log('ALL J30 MODEL LINEUP TESTS PASSED (18 rows matched glossary + blind checks green)');
