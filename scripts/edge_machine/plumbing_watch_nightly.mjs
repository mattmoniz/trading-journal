#!/usr/bin/env node
// Nightly runner for edge machine layer B (scripts/edge_machine/plumbingWatch.mjs). Writes:
//   reports/edge_machine/plumbing_<to>.txt + .json   (the page and the data)
//   live_attestations (trade_date = last session, check_name 'edge_machine_plumbing'): OK / DIVERGENCE / ERROR = the machine's own heartbeat (design section 11).
// A DIVERGENCE also appends one line to scratch/server_errors.jsonl (the existing alert path). Never fails the nightly job (exit 0 on error after writing ERROR).
// Usage: node scripts/edge_machine/plumbing_watch_nightly.mjs [--to YYYY-MM-DD] [--sessions N] [--dry]
//   --to: window end, exclusive (default: tomorrow ET, so today counts). --dry: print only, write nothing.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';
import { SIM1_TRADE_ROSTER } from '../../server/services/setupEligibility.js';
import { plumbingWatch, render, applyAcks } from './plumbingWatch.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const dry = process.argv.includes('--dry');

async function main() {
  const to = arg('--to', null) || (await query(`SELECT (CURRENT_DATE + 1)::text AS d`)).rows[0].d;   // DB is America/New_York (cv-073)
  const sessions = Number(arg('--sessions', 10));
  const types = [...SIM1_TRADE_ROSTER.types.keys()];
  let r;
  try {
    r = await plumbingWatch({ types, to, sessions });
    const ackFile = path.join(ROOT, 'reports', 'edge_machine', 'plumbing_acks.json');
    const today = (await query(`SELECT CURRENT_DATE::text AS d`)).rows[0].d;
    if (fs.existsSync(ackFile)) r = applyAcks(r, JSON.parse(fs.readFileSync(ackFile, 'utf8')).acks || [], today);
  } catch (err) {
    console.error('[plumbing_watch] failed:', err.message);
    if (!dry) await query(`INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES ((CURRENT_DATE)::date, 'edge_machine_plumbing', 'ERROR', $1::jsonb)
      ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()`, [JSON.stringify({ error: err.message })]).catch(() => {});
    return;
  }
  const text = render(r); console.log(text);
  if (dry) return;
  const lastDay = (await query(`SELECT ($1::date - 1)::text AS d`, [to])).rows[0].d;
  const dir = path.join(ROOT, 'reports', 'edge_machine'); fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `plumbing_${lastDay}.txt`), text + '\n');
  fs.writeFileSync(path.join(dir, `plumbing_${lastDay}.json`), JSON.stringify(r, null, 1));
  fs.writeFileSync(path.join(dir, 'plumbing_latest.json'), JSON.stringify(r, null, 1));
  const detail = { from: r.from, to: r.to, sessions: r.sessions, counts: r.counts, issues: r.issues.slice(0, 40) };
  await query(`INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES ($1::date, 'edge_machine_plumbing', $2, $3::jsonb)
    ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()`, [lastDay, r.status, JSON.stringify(detail)]);
  if (r.status === 'DIVERGENCE') {
    const line = { ts: new Date().toISOString(), source: 'edge_machine_plumbing', date: lastDay, faults: r.issues.filter((i) => i.level === 'FAULT').map((i) => i.text).slice(0, 10) };
    fs.appendFileSync(path.join(ROOT, 'scratch', 'server_errors.jsonl'), JSON.stringify(line) + '\n');
  }
}

main().then(() => process.exit(0)).catch((e) => { console.error('[plumbing_watch] unexpected:', e); process.exit(0); });
