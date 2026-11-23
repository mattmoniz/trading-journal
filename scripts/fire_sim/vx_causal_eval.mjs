/**
 * Outcome-blind causal 15-min-delayed CFE VX term-structure evaluator for J26.
 * Reuses server/services/vxTermStructure.js (readScidTail, VxTermStructureStore,
 * parseVxSymbol, parseTimestampToUtcMs, utcMsToEtParts) directly on the Sierra .scid files.
 *
 * Strictly clamps loaded VX bars and RTH volume dates to [2026-06-15, 2026-11-20]
 * (never touches sealed window 2025-05-17..2026-06-14).
 *
 * Usage:
 *   node scripts/fire_sim/vx_causal_eval.mjs [--data-dir <dir>] [--min-date 2026-06-15] [--max-date 2026-11-20]
 *   Reads JSON array [{ id, ts }, ...] from stdin and prints JSON { meta, rows } to stdout.
 */
import fs from 'fs';
import path from 'path';
import { pathToFileURL } from 'url';

const HERE = path.dirname(new URL(import.meta.url).pathname);
const WORKTREE_ROOT = path.resolve(HERE, '..', '..');
const MAIN_ROOT = fs.existsSync(path.join(WORKTREE_ROOT, 'node_modules'))
  ? WORKTREE_ROOT
  : '/home/mmoniz/trading-journal';

const {
  DEFAULT_SIERRA_DATA_DIR,
  readScidTail,
  VxTermStructureStore,
  parseVxSymbol,
  parseTimestampToUtcMs,
  utcMsToEtParts,
} = await import(pathToFileURL(path.join(MAIN_ROOT, 'server/services/vxTermStructure.js')).href);

const SEALED_START = '2025-05-17';
const SEALED_END = '2026-06-14';
const VX_FILE_RE = /^VX([FGHJKMNQUVXZ])(\d{1,2})_FUT_CFE\.scid$/i;

function getArg(flag, fallback) {
  const idx = process.argv.indexOf(flag);
  return idx >= 0 && idx + 1 < process.argv.length ? process.argv[idx + 1] : fallback;
}

export function buildClampedVxStore({
  dataDir = process.env.SIERRA_DATA_PATH || DEFAULT_SIERRA_DATA_DIR,
  minDate = '2026-06-15',
  maxDate = '2026-11-20',
} = {}) {
  if (minDate <= SEALED_END) {
    throw new Error(`Sealed window violation: minDate=${minDate} <= ${SEALED_END}`);
  }
  const minUtcMs = parseTimestampToUtcMs(`${minDate} 00:00:00`);
  // Include through end of maxDate (17:00 ET close; 23:59:59 ET is safe upper bound)
  const maxUtcMs = parseTimestampToUtcMs(`${maxDate} 23:59:59`);

  const entries = fs.readdirSync(dataDir).filter((f) => VX_FILE_RE.test(f)).sort();
  const contracts = [];
  let totalBars = 0;

  for (const fname of entries) {
    const meta = parseVxSymbol(fname);
    if (!meta) continue;
    const tail = readScidTail(path.join(dataDir, fname), { minUtcMs });
    const minuteCloses = new Map();
    for (const [utcMs, close] of tail.minuteCloses.entries()) {
      if (utcMs < minUtcMs || utcMs > maxUtcMs) continue;
      const d = utcMsToEtParts(utcMs).dateStr;
      if (d >= SEALED_START && d <= SEALED_END) {
        throw new Error(`Sealed window bar leaked into VX store: ${fname} ${d}`);
      }
      minuteCloses.set(utcMs, close);
      totalBars++;
    }
    const rthVolumeByDate = new Map();
    for (const [d, vol] of tail.rthVolumeByDate.entries()) {
      if (d >= SEALED_START && d <= SEALED_END) {
        throw new Error(`Sealed window RTH volume leaked into VX store: ${fname} ${d}`);
      }
      if (d >= minDate && d <= maxDate) {
        rthVolumeByDate.set(d, vol);
      }
    }
    if (minuteCloses.size > 0) {
      contracts.push({ symbol: meta.symbol, minuteCloses, rthVolumeByDate });
    }
  }

  const store = new VxTermStructureStore(contracts);
  return {
    store,
    meta: {
      dataDir,
      minDate,
      maxDate,
      contractsLoaded: store.chain.map((c) => c.symbol),
      totalMinuteBars: totalBars,
      quantileSampleCount: store.samples.length,
      rollSchedule: store.getRollSchedule().map((r) => ({
        date: r.date,
        from: r.from,
        to: r.to,
        reason: r.reason,
        vCur: r.vCur,
        vNxt: r.vNxt,
      })),
    },
  };
}

async function main() {
  const dataDir = getArg('--data-dir', process.env.SIERRA_DATA_PATH || DEFAULT_SIERRA_DATA_DIR);
  const minDate = getArg('--min-date', '2026-06-15');
  const maxDate = getArg('--max-date', '2026-11-20');

  const rawStdin = fs.readFileSync(0, 'utf8').trim();
  const requests = rawStdin ? JSON.parse(rawStdin) : [];
  if (!Array.isArray(requests)) {
    throw new Error('Expected JSON array [{ id, ts }, ...] on stdin');
  }

  const { store, meta } = buildClampedVxStore({ dataDir, minDate, maxDate });
  const rows = requests.map((req) => {
    const st = store.getAt(req.ts);
    return {
      id: req.id,
      ts: req.ts,
      ...st,
    };
  });

  process.stdout.write(JSON.stringify({ meta, rows }));
}

const isCli = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);
if (isCli) {
  main().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
