#!/usr/bin/env node
/**
 * Refresh ONLY the `edgeSearch` key of public/learning_monitor.json via
 * scripts/lib/monitorFileMerge.mjs (cv-130). Outcome-blind: counts, slots,
 * next read dates, and plain next-step tree only.
 *
 * Usage:
 *   node scripts/mining/refresh_monitor.mjs [--file public/learning_monitor.json] [--dry]
 */
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';
import { mergeIntoMonitorFile } from '../lib/monitorFileMerge.mjs';
import { computeSlotState } from './slot_count.mjs';
import { STAGES } from './registry.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DEFAULT_FILE = path.join(ROOT, 'public', 'learning_monitor.json');

export const DEFAULT_NEXT_STEP_TREE = {
  confirm: 'e >= cohort bar AND placebo twin e >= 5 -> Review + full B0 replay before Sim1',
  fail: 'n_max_sessions reached without crossing bar -> PARKED ("no edge of $MDE or more")',
  continue: 'Between bars -> stay blind; nightly scorekeeper updates counts only',
};

export async function buildEdgeSearchSummary({ schema = 'public' } = {}) {
  const slotState = computeSlotState();

  const stageCounts = {};
  for (const s of STAGES) stageCounts[s] = 0;

  let tableReady = false;
  let tableError = null;
  let candidateNextReads = [];
  let candidateTrees = [];
  try {
    const chk = await query(`SELECT to_regclass($1) AS reg`, [`${schema}.mining_candidates`]);
    if (chk.rows[0]?.reg) {
      tableReady = true;
      const cnt = await query(
        `SELECT stage, COUNT(*)::int AS n FROM ${schema}.mining_candidates GROUP BY stage`,
      );
      for (const r of cnt.rows) {
        stageCounts[r.stage] = r.n;
      }
      const active = await query(
        `SELECT slug, cohort, stage, n_max_sessions, next_step_tree
         FROM ${schema}.mining_candidates
         WHERE stage IN ('FROZEN', 'SCREEN', 'FORWARD')
         ORDER BY created_at ASC`,
      );
      candidateTrees = active.rows.map((r) => ({
        slug: r.slug,
        cohort: r.cohort,
        stage: r.stage,
        n_max_sessions: r.n_max_sessions,
        next_step_tree: r.next_step_tree || null,
      }));
    }
  } catch (e) {
    tableReady = false;
    tableError = String(e && e.message || e).slice(0, 200); // surfaced, never a silent '0 candidates' (hr-001)
    console.error('edgeSearch registry query failed:', tableError);
  }

  const nextReadMap = new Map();
  for (const a of slotState.arms || []) {
    if (a.next_read_date) {
      const k = `${a.next_read_date}|${a.source}`;
      if (!nextReadMap.has(k)) {
        nextReadMap.set(k, {
          date: a.next_read_date,
          label: a.name,
          source: a.source,
          status: a.status,
        });
      }
    }
  }
  const nextReads = [...nextReadMap.values(), ...candidateNextReads].sort((a, b) =>
    a.date.localeCompare(b.date),
  );

  return {
    state: 'OK',
    generatedAt: new Date().toISOString(),
    tableReady,
    tableError,
    slots: {
      used: slotState.used,
      cap: slotState.cap,
      free: slotState.free,
      over_cap: slotState.over_cap,
      arms: (slotState.arms || []).map((a) => ({
        id: a.id,
        name: a.name,
        status: a.status,
        next_read_date: a.next_read_date || null,
      })),
    },
    stages: stageCounts,
    nextReads,
    nextStepTree: DEFAULT_NEXT_STEP_TREE,
    candidateTrees,
  };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const args = process.argv.slice(2);
  const dry = args.includes('--dry');
  const fileIdx = args.indexOf('--file');
  const targetFile = fileIdx >= 0 && args[fileIdx + 1] ? path.resolve(args[fileIdx + 1]) : DEFAULT_FILE;

  const edgeSearch = await buildEdgeSearchSummary();
  if (dry) {
    console.log(JSON.stringify(edgeSearch, null, 2));
  } else {
    const res = await mergeIntoMonitorFile(targetFile, { edgeSearch }, 'edgesearch');
    if (!res) {
      console.error(`Failed to merge into ${targetFile}`);
      process.exit(1);
    }
    console.log(`Merged edgeSearch into ${targetFile} (slots ${edgeSearch.slots.used}/${edgeSearch.slots.cap})`);
  }
  process.exit(0);
}
