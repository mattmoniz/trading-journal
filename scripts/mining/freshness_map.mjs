#!/usr/bin/env node
/**
 * Freshness Map generator (Build 2b, J204).
 * Design: scratch/mining_design/opus_design.md section 6 "Build 2" + 12-02 Correction.
 *
 * Queries `research_looks` metadata ONLY (never reads `outcome`) and writes
 * a plain, single-table map to `docs/FRESH_DATA_MAP.md`.
 *
 * Usage:
 *   node scripts/mining/freshness_map.mjs [--out docs/FRESH_DATA_MAP.md] [--dry]
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DEFAULT_OUT = path.join(ROOT, 'docs', 'FRESH_DATA_MAP.md');

export const TOPICS = [
  'Move size',
  'Direction',
  'Order-flow setups',
  'Level fades',
  'Breakouts',
  'Exits',
  'VIX / regime',
  'Other',
];

export const DATASETS = [
  { key: 'nq_2016_2022', label: 'NQ 1-min (2016-2022)' },
  { key: 'es_2016_2022', label: 'ES 1-min (2016-2022)' },
  { key: 'other_roots_2016_2022', label: 'RTY / ZN / 6E / VX 1-min (2016-2022)' },
  { key: 'db_2023_2026', label: 'NQ+ES DB era (2023-2026, excl. sealed)' },
  { key: 'nasdaq_breadth', label: 'NASDAQ breadth (2026-05+)' },
  { key: 'forward_days', label: 'Forward days (accruing)' },
  { key: 'sealed_year', label: 'Sealed year (2025-05-17..2026-06-14, separate)' },
];

export function classifyTopic(family = '', label = '') {
  const s = `${family} ${label}`.toLowerCase();
  if (/stat_edge_model|stat_model|t5a|daytype|garch|vol_clock|move_size|big_day|atr|amplitude|mfe/.test(s)) {
    return 'Move size';
  }
  if (/direction|htf_dir|overnight_drift|ovn_lock|ovn_flow|grind_up|b_d_hold|poc_travel|marks_with_trend/.test(s)) {
    return 'Direction';
  }
  if (/orderflow|amt_tell|\btell_|vacuum|delta|absorption|big_order|bubble|book|trade_flow|bar_rate|bar_duration|liquidity/.test(s)) {
    return 'Order-flow setups';
  }
  if (/fade|roster|counter_level|level_|zone_|vwap|value_area/.test(s)) {
    return 'Level fades';
  }
  if (/breakout|break_inside|join_confirmed|open_drive|odte_expansion|bracket|imbalance_breakout/.test(s)) {
    return 'Breakouts';
  }
  if (/exit|stop|target|trun|capitulation|profit_lock|flip|time_in_trade|trail|time60/.test(s)) {
    return 'Exits';
  }
  if (/vix|\bvx_|iv_|regime|dealer_wall|vol_skew|contango/.test(s)) {
    return 'VIX / regime';
  }
  return 'Other';
}

export function classifyDatasets(row) {
  const f = (row.family || '').toLowerCase();
  const w = (row.data_window || '').toLowerCase();
  const wk = (row.window_kind || '').toUpperCase();
  const out = new Set();

  if (wk === 'SEALED' || /2025-05-17|2025-05-19.*2026-06-14|2025-05-19.*2026-10-19/.test(w)) {
    out.add('sealed_year');
  }
  if (wk === 'FORWARD' || /\bforward\b/.test(w)) {
    out.add('forward_days');
  }
  if (/abvdiff|niss|breadth|multi_feed/.test(`${f} ${w}`)) {
    out.add('nasdaq_breadth');
  }

  // 2016-2022 Sierra 10-year set (note: 2022-12 is DB era start)
  const hasPre2023 = /201[6-9]|2020|2021|2022-(?:0[1-9]|1[01])|\b2016[-_.]2022\b|\b10y\b/.test(w);
  if (hasPre2023) {
    if (/\bes\b/.test(w)) out.add('es_2016_2022');
    if (/\brty\b|\bzn\b|\b6e\b|\bvx\b|\bym\b|\bcl\b|\bgc\b/.test(w)) out.add('other_roots_2016_2022');
    if (/\bnq\b/.test(w) || (!/\bes\b/.test(w) && !/\brty\b|\bzn\b|\b6e\b/.test(w))) {
      out.add('nq_2016_2022');
    }
  }

  // 2023-2026 DB era (explore <= 2025-05-16 or post-sealed >= 2026-06-15)
  const hasDbEra =
    /202[3-6]|2022-12|explore|depth_era|fire_sim|522_sessions|65 ovn/.test(w) &&
    wk !== 'SEALED' &&
    !/abvdiff|niss|breadth/.test(`${f} ${w}`);
  if (hasDbEra || (wk === 'EXPLORE' && out.size === 0)) {
    out.add('db_2023_2026');
  }

  return [...out];
}

export async function buildFreshnessMap() {
  const res = await query(
    'SELECT family, data_window, window_kind, label FROM research_looks ORDER BY id',
  );
  const rows = res.rows;
  const families = new Set(rows.map((r) => r.family));

  const grid = {};
  for (const ds of DATASETS) {
    grid[ds.key] = {};
    for (const t of TOPICS) grid[ds.key][t] = false;
  }

  for (const r of rows) {
    const topic = classifyTopic(r.family, r.label);
    const datasets = classifyDatasets(r);
    for (const dsKey of datasets) {
      if (grid[dsKey]) grid[dsKey][topic] = true;
    }
  }

  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());
  const lines = [
    '# Fresh Data Map',
    '',
    `Generated: ${today} from \`research_looks\` metadata (outcome-blind).`,
    '',
    'Plain guide to what has already been asked (`READ`) vs still fresh (`UNREAD`) across each dataset and question topic.',
    'The sealed year (`2025-05-17..2026-06-14`) is shown separately at the bottom.',
    '',
    `| Dataset | ${TOPICS.join(' | ')} |`,
    `|---|${TOPICS.map(() => '---').join('|')}|`,
  ];

  for (const ds of DATASETS) {
    const cells = TOPICS.map((t) => {
      const read = grid[ds.key][t];
      if (ds.key === 'sealed_year') return read ? 'SPENT' : 'UNREAD';
      return read ? 'READ' : 'UNREAD';
    });
    lines.push(`| ${ds.label} | ${cells.join(' | ')} |`);
  }

  lines.push('');
  lines.push(
    `Footnote: Derived from ${rows.length} rows (${families.size} families) in \`research_looks\` as of ${today}.`,
  );
  lines.push('');

  return { markdown: lines.join('\n'), totalRows: rows.length, totalFamilies: families.size, grid };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const args = process.argv.slice(2);
  const dry = args.includes('--dry');
  const outIdx = args.indexOf('--out');
  const outPath = outIdx >= 0 && args[outIdx + 1] ? path.resolve(args[outIdx + 1]) : DEFAULT_OUT;

  const { markdown, totalRows, totalFamilies } = await buildFreshnessMap();
  if (dry) {
    console.log(markdown);
  } else {
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, markdown, 'utf8');
    console.log(`Wrote ${outPath} (${totalRows} looks, ${totalFamilies} families)`);
  }
  process.exit(0);
}
