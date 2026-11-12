// Nightly: raise one OPEN_DECISION per research-board item whose read (or first step) is due, so it shows in every session start and in
// `node scripts/flag_decision.mjs --list` until it is done (user 2026-11-12: "How do I not lose sight of this?"). Reads the board already written to
// public/learning_monitor.json by scripts/learning_monitor_build.mjs (runs right after it in scripts/run_daily_calibration.sh). Writes only OPEN_DECISION rows;
// re-flagging the same slug keeps its first-flagged date (flagDecision). Never reads an outcome.
//   node scripts/research_board_due.mjs [--dry]
import fs from 'fs';
import { flagDecision, listDecisions } from './flag_decision.mjs';

const FILE = new URL('../public/learning_monitor.json', import.meta.url).pathname;
// the slug carries the target, so a decision resolved once (step done) is never raised again for the same read, while a later read at a new target gets its own slug
export const dueSlug = (i) => (i.slugKey ? `read_due_${i.slugKey}` : `read_due_${i.row != null ? `row${i.row}` : i.name.toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 30)}_t${[...new Set((i.parts || []).map((p) => p.target))].join('_')}`).slice(0, 60);   // slugKey: two items on one register row

async function main() {
  const dry = process.argv.includes('--dry');
  const board = JSON.parse(fs.readFileSync(FILE, 'utf8')).researchBoard;
  if (!board || board.state !== 'OK') { console.log('research board absent or not OK; nothing flagged'); return; }
  const due = (board.items || []).filter((i) => i.due);
  const seen = new Map((await listDecisions({ includeResolved: true })).map((d) => [d.slug, d.notes.status]));   // pending OR already resolved: never raise twice
  for (const i of due) {
    const slug = dueSlug(i), counts = (i.parts || []).map((p) => `${p.label ? `${p.label} ` : ''}${p.count}/${p.target}`).join(', ');
    const text = `${i.dueText || 'READ DUE'}: ${i.name} (register row ${i.row ?? 'n/a'}; ${counts} ${i.unit || ''}). Do the pre-registered step or read once, record the claim, update the register row; resolve this decision when done.`;
    if (seen.has(slug)) { console.log(`already ${String(seen.get(slug)).toLowerCase()}: ${slug}`); continue; }
    if (dry) { console.log(`[DRY] would flag ${slug}: ${text}`); continue; }
    await flagDecision({ slug, decisionText: text, sourceFile: 'scripts/research_board_due.mjs', priority: 'MEDIUM' });   // MEDIUM: the HIGH queue has a cap of 8
    console.log(`flagged ${slug}`);
  }
  console.log(`research board: ${due.length} due item(s)`);
}
if (import.meta.url === `file://${process.argv[1]}`) main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
