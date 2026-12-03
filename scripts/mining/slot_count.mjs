#!/usr/bin/env node
/**
 * Outcome-blind forward slot counter (Build 2b, J204).
 * Counts CURRENT forward arms sharing the 8-slot cap across:
 *   - Tournament challengers (scripts/fire_sim/tournament_queue.json -> default_slots)
 *   - Row 251 (ORDERFLOW_TIMING_SHADOW_FORWARD_PREREG_20261202.md: 4 arms)
 *   - Row 252 (BREADTH_LEADS_FORWARD_PREREG_20261202.md: 2 tests)
 *   - Other open FORWARD preregs in docs/*PREREG*.md (Status: FROZEN or DRAFT, future read date)
 *
 * Output: scratch/mining/slot_state.json { used, cap: 8, free, over_cap, arms, other_open_preregs }
 * Usage:  node scripts/mining/slot_count.mjs [--out scratch/mining/slot_state.json] [--as-of YYYY-MM-DD]
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DEFAULT_OUT = path.join(ROOT, 'scratch', 'mining', 'slot_state.json');
const TOURN_PATH = path.join(ROOT, 'scripts', 'fire_sim', 'tournament_queue.json');
const DOCS_DIR = path.join(ROOT, 'docs');

const CAP = 8;

function extractPreregMeta(filePath, asOf) {
  const txt = fs.readFileSync(filePath, 'utf8');
  const statusMatch = txt.match(/^(?:\*\*)?Status:(?:\*\*)?\s*(.+)$/m);
  const rawStatus = statusMatch ? statusMatch[1].trim() : '';
  let status = 'UNKNOWN';
  if (/\bFROZEN\b/i.test(rawStatus)) status = 'FROZEN';
  else if (/\bDRAFT\b/i.test(rawStatus)) status = 'DRAFT';
  else if (/\b(CLOSED|RETIRED|DONE|PASSED|FAILED|PARKED|SUPERSEDED)\b/i.test(rawStatus)) status = 'CLOSED';

  const dates = [...txt.matchAll(/\b(202[6-9]-[01][0-9]-[0-3][0-9])\b/g)].map((m) => m[1]);
  const futureDates = [...new Set(dates.filter((d) => d > asOf))].sort();
  const isForward =
    /FORWARD/i.test(path.basename(filePath)) ||
    /forward[- ]only|forward window|shadow test|sim forward/i.test(txt.slice(0, 2000));

  return {
    file: `docs/${path.basename(filePath)}`,
    status,
    rawStatus: rawStatus.slice(0, 120),
    isForward,
    futureDates,
    nextReadDate: futureDates.length ? futureDates[futureDates.length - 1] : null,
  };
}

function etToday() {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());
}

export function computeSlotState({ asOf = etToday() } = {}) {
  const arms = [];

  // 1. Tournament active default_slots (scripts/fire_sim/tournament_queue.json)
  if (fs.existsSync(TOURN_PATH)) {
    const tq = JSON.parse(fs.readFileSync(TOURN_PATH, 'utf8'));
    const slots = tq.default_slots || {};
    for (const [slotKey, slotVal] of Object.entries(slots)) {
      arms.push({
        id: `tournament_${slotKey}_${slotVal.id}`,
        name: slotVal.name || slotVal.id,
        source: 'tournament_queue.json',
        slot: slotKey,
        status: 'ACTIVE',
        clock: slotVal.clock || null,
        start_date: slotVal.slot_start_date || null,
        next_read_date: null,
        counted: true,
        reason: 'Active Shadow Tournament v2 challenger slot',
      });
    }
  }

  // 2. Scan docs/*PREREG*.md for open FORWARD preregs (FROZEN or DRAFT with future read date)
  const preregFiles = fs
    .readdirSync(DOCS_DIR)
    .filter((f) => /PREREG.*\.md$/i.test(f))
    .sort();

  const otherOpenPreregs = [];
  for (const f of preregFiles) {
    const meta = extractPreregMeta(path.join(DOCS_DIR, f), asOf);
    if (!['FROZEN', 'DRAFT'].includes(meta.status)) continue;
    if (!meta.isForward && meta.futureDates.length === 0) continue;

    if (f === 'ORDERFLOW_TIMING_SHADOW_FORWARD_PREREG_20261202.md') {
      const r251Arms = ['F1_RIDE_L5', 'F1_RIDE_L10', 'F3_TAPE_M2', 'F1_ZERO'];
      for (const a of r251Arms) {
        arms.push({
          id: `row251_${a}`,
          name: `Row 251: ${a}`,
          source: meta.file,
          status: meta.status,
          start_date: '2026-12-03',
          next_read_date: meta.nextReadDate || '2027-06-03',
          counted: true,
          reason: 'Row 251 FROZEN order-flow timing forward arm',
        });
      }
      continue;
    }

    if (f === 'BREADTH_LEADS_FORWARD_PREREG_20261202.md') {
      const r252Tests = [
        { id: 'row252_abvdiff_or5', name: 'Row 252: ABVDIFF calm/extreme on OR5_FADE' },
        { id: 'row252_niss_liq', name: 'Row 252: NISS extreme/balanced on LIQ_RTH' },
        { id: 'row252_abvdiff_t5a', name: 'Row 252: ABVDIFF speed -> T5A 2h move residual (T3)' },
      ];
      // NOTE: per-prereg arm lists are hand-kept here until these preregs are entered in mining_candidates; then count from the table.
      for (const t of r252Tests) {
        arms.push({
          id: t.id,
          name: t.name,
          source: meta.file,
          status: meta.status,
          start_date: '2026-12-03',
          next_read_date: meta.nextReadDate || '2027-06-03',
          counted: true,
          reason: 'Row 252 NASDAQ breadth forward test (FROZEN 2026-12-02)',
        });
      }
      continue;
    }

    if (f === 'STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md') {
      arms.push({
        id: 'row239_v3_size_gate',
        name: 'Row 239: v3 gated by T5A size forecast',
        source: meta.file,
        status: meta.status,
        start_date: '2026-12-02',
        next_read_date: meta.nextReadDate || '2027-06-01',
        counted: true,
        reason: 'FROZEN forward-only paper line (2026-12-02..2027-06-01)',
      });
      continue;
    }

    // Other open preregs: list transparently with reason why not in the 8-slot cap
    let reason = 'Pre-existing Sim1/setup shadow stream tracked outside the 8-slot pool';
    if (meta.status === 'DRAFT') {
      reason = 'DRAFT awaiting critique/freeze; not yet running forward';
    } else if (meta.futureDates.length === 0) {
      reason = 'No future read date found in prereg';
    }
    otherOpenPreregs.push({
      file: meta.file,
      status: meta.status,
      future_dates: meta.futureDates,
      counted: false,
      reason,
    });
  }

  // User decision 2026-12-02 (option B, decision mining_8_slot_cap_overfull_20261202): ONE slot per frozen test plan (prereg family);
  // arms / tests inside one prereg share its slot because that prereg already controls its own multiplicity (Holm). Each tournament
  // challenger is its own plan. slot_key = the prereg file, or the arm id when it has no prereg (tournament).
  for (const a of arms) a.slot_key = (a.source && a.source.endsWith('.md')) ? a.source : a.id;
  const slotKeys = [...new Set(arms.filter((a) => a.counted).map((a) => a.slot_key))];
  const used = slotKeys.length;
  const free = Math.max(0, CAP - used);
  const over_cap = Math.max(0, used - CAP);

  return {
    generated_at: new Date().toISOString(),
    as_of: asOf,
    used,
    counting: 'one slot per test plan (prereg family); user option B 2026-12-02',
    slots: slotKeys,
    arms_counted: arms.filter((a) => a.counted).length,
    cap: CAP,
    free,
    over_cap,
    arms,
    other_open_preregs: otherOpenPreregs,
  };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const args = process.argv.slice(2);
  const outIdx = args.indexOf('--out');
  const outPath = outIdx >= 0 && args[outIdx + 1] ? path.resolve(args[outIdx + 1]) : DEFAULT_OUT;
  const asOfIdx = args.indexOf('--as-of');
  const asOf = asOfIdx >= 0 && args[asOfIdx + 1] ? args[asOfIdx + 1] : etToday();

  const state = computeSlotState({ asOf });
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, JSON.stringify(state, null, 2) + '\n', 'utf8');

  console.log(`Slot state: ${state.used}/${state.cap} used (free=${state.free}, over_cap=${state.over_cap})`);
  console.log('Counted arms:');
  for (const a of state.arms) {
    console.log(`  - ${a.id} [${a.status}] (${a.source}) -> ${a.reason}`);
  }
  console.log('Other open FORWARD preregs (listed, not counted):');
  for (const p of state.other_open_preregs) {
    console.log(`  - ${p.file} [${p.status}] future=${p.future_dates.join(',') || 'none'} -> ${p.reason}`);
  }
  console.log(`Wrote ${outPath}`);
}
