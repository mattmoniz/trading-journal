#!/usr/bin/env node
// DEFENDED-BREAK CONTEXT TAG (register row 150; docs/DEFENDED_BREAK_CONTEXT_TAG_PREREG_20261124.md). Tags every Globex setup fire in active_setups (fired 18:00-09:29 ET, from the frozen
// start 2026-11-24 18:00 ET) with: did a prior-day high / low break in this Globex session within 45 minutes before the fire, was it defended first, and is the fire WITH or AGAINST the break.
// Computation: scripts/defended_break_tags.py (the looks 498 / 499 level code). Append-only; writes only defended_break_tags; places no order, gates nothing, reads no outcome.
// Usage: node scripts/defended_break_tags.mjs [--dry] [--from 'YYYY-MM-DD HH:MM'] (--from only with --dry, for a check on past fires)
import { writeFileSync } from 'fs';
import { execFileSync } from 'child_process';
import { query } from '../server/db.js';
const START = '2026-11-24 18:00:00';   // frozen with the prereg; never moved earlier
const a = process.argv.slice(2); const DRY = a.includes('--dry'); const fi = a.indexOf('--from'); const from = fi >= 0 ? a[fi + 1] : START;
if (from !== START && !DRY) throw new Error('--from is only for a dry check');
const dirOf = (t) => (/_SHORT(_|$)/.test(t) ? -1 : /_LONG(_|$)/.test(t) ? 1 : 0);
async function main() {
  await query(`CREATE TABLE IF NOT EXISTS defended_break_tags (source_id integer PRIMARY KEY, setup_type text NOT NULL, origin_status text, trade_date date NOT NULL, fired_at timestamp NOT NULL,
    direction smallint NOT NULL, status text NOT NULL, relation text NOT NULL, break_level text, break_dir smallint, break_age_min real, defended_count integer, code_version text NOT NULL, tagged_at timestamptz NOT NULL DEFAULT now())`);
  const rows = (await query(`SELECT a.id, a.setup_type, a.origin_status, (CASE WHEN a.fired_at::time >= '18:00' THEN a.fired_at::date + 1 ELSE a.fired_at::date END)::text AS trade_date,   -- the Globex SESSION date from fired_at (some setups store the calendar date in trade_date for evening fires)
    to_char(a.fired_at, 'YYYY-MM-DD HH24:MI:SS') AS fired_at
    FROM active_setups a WHERE a.fired_at >= $1 AND a.fired_at < now()::timestamp - interval '2 minutes' AND (a.fired_at::time >= '18:00' OR a.fired_at::time < '09:30')
      AND NOT EXISTS (SELECT 1 FROM defended_break_tags t WHERE t.source_id = a.id) ORDER BY a.fired_at, a.id`, [from])).rows
    .map((r) => ({ ...r, direction: dirOf(r.setup_type) })).filter((r) => r.direction !== 0);
  console.log(`Globex fires to tag: ${rows.length}${DRY ? ' (dry run)' : ''}`);
  if (!rows.length) return;
  const tmp = `/tmp/defended_break_fires_${process.pid}.json`; writeFileSync(tmp, JSON.stringify(rows));
  const out = JSON.parse(execFileSync('scratch/.venv/bin/python', ['-W', 'ignore', 'scripts/defended_break_tags.py', tmp], { encoding: 'utf8', maxBuffer: 64 << 20, timeout: 600000 }));
  const byId = new Map(rows.map((r) => [r.id, r])); const cnt = {};
  for (const t of out) cnt[t.relation] = (cnt[t.relation] || 0) + 1;
  console.log('relations', cnt);
  if (DRY) { console.log(out.slice(0, 8)); return; }
  for (const t of out) {
    const r = byId.get(t.id);
    await query(`INSERT INTO defended_break_tags (source_id, setup_type, origin_status, trade_date, fired_at, direction, status, relation, break_level, break_dir, break_age_min, defended_count, code_version)
      VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,'dbt-v1') ON CONFLICT (source_id) DO NOTHING`,
      [t.id, r.setup_type, r.origin_status, r.trade_date, r.fired_at, r.direction, t.status, t.relation, t.break_level, t.break_dir, t.break_age_min, t.defended_count]);
  }
  console.log(`inserted ${out.length}`);
}
main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
