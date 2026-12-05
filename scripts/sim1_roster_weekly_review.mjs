#!/usr/bin/env node
// Weekly review of the Sim1 trade roster (register row 319, docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 6). Counts and status words only.
// Usage: node scripts/sim1_roster_weekly_review.mjs [--at 'YYYY-MM-DD HH:MM:SS'] [--no-flags] [--no-file]
//   --at        an ET time inside the week to review (default: now; a Saturday run reads the week just ended)
//   --no-flags  do not raise pending decisions for FAIL / READ DUE findings
//   --no-file   print only, do not write reports/sim1_roster_review_<week end>.md
// Cron (Saturday 08:00 ET): 0 8 * * 6 cd /home/mmoniz/trading-journal && /usr/bin/node scripts/sim1_roster_weekly_review.mjs >> scratch/sim1_roster_weekly_review.log 2>&1
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pool from '../server/db.js';
import { renderReview, sim1RosterReview } from './lib/sim1RosterReview.mjs';
import { flagDecision } from './flag_decision.mjs';
import { mergeIntoMonitorFile } from './lib/monitorFileMerge.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const argv = process.argv.slice(2), has = (f) => argv.includes(f), val = (f) => (argv.includes(f) ? argv[argv.indexOf(f) + 1] : null);

async function main() {
  const r = await sim1RosterReview({ at: val('--at') });
  const text = renderReview(r);
  process.stdout.write(text);
  const weekEnd = r.week.end.slice(0, 10);
  if (!has('--no-file')) {
    const out = path.join(ROOT, 'reports', `sim1_roster_review_${weekEnd}.md`);
    fs.writeFileSync(out, text);
    console.log(`written: reports/sim1_roster_review_${weekEnd}.md`);
    // The card in Models (phone page) shows this review until the next nightly build replaces it with the week to date; only our own key is merged (cv-130).
    const merged = await mergeIntoMonitorFile(path.join(ROOT, 'public', 'learning_monitor.json'), { sim1Roster: r }, 'sim1roster');
    console.log(merged ? 'card updated: learning_monitor.json .sim1Roster' : 'card not updated (no learning_monitor.json yet)');
  }
  if (!has('--no-flags')) {
    const act = r.flags.filter((f) => f.level === 'FAIL' || f.level === 'DUE');
    if (act.length) {
      await flagDecision({ slug: `sim1_roster_review_${weekEnd.replace(/-/g, '')}`, priority: act.some((f) => f.level === 'FAIL') ? 'HIGH' : 'MEDIUM', sourceFile: `reports/sim1_roster_review_${weekEnd}.md`, sourceDate: weekEnd,
        decisionText: `Sim1 roster review, week ending ${weekEnd}: ${r.verdict}. ` + act.map((f) => `[${f.level}] ${f.text}`).join(' ') + ` Next: ${r.next}` });
      console.log(`pending decision raised: sim1_roster_review_${weekEnd.replace(/-/g, '')}`);
    }
  }
}
main().then(async () => { await pool.end(); process.exit(0); }).catch(async (e) => { console.error('sim1_roster_weekly_review failed:', e); try { await pool.end(); } catch (_) {} process.exit(1); });
