// Starts the Globex VWAP fade short's ONE registered read by itself, once 60 entries have filled and resolved.
// User 2026-12-05 17:34: "Go" (the go for that one read) and about 17:42: "Ok do your suggestions" (I had offered to run the read on a schedule
// instead of waiting for a session). Cron runs this every 15 minutes; see docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 12.
//
// It reads NO result itself. It only asks the frozen read script for its count gate (--dry: a count, nothing else) and, when the gate is open,
// starts scripts/handoff/sim_forward_read.mjs ONCE. One attempt, ever: the attempt marker is written BEFORE the read starts, so a crash can never
// log a second look or read the stream twice. Whatever happens, a pending decision is raised so it shows on the phone page.
// It changes nothing live: a BACK TO SHADOW verdict still needs the user's go and a flat restart.
// Usage: node scripts/handoff/fade_short_read_when_due.mjs            (silent until the read is due)
import fs from 'fs';
import path from 'path';
import { spawnSync } from 'child_process';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const TYPE = 'GLOBEX_VWAP_FADE_SHORT', RESULT = `reports/sim_forward_reads/${TYPE}.json`, MARKER = 'scratch/fade_short_read_attempt.json';
export const USER_GO = 'Go (2026-12-05 17:34 ET, quoting: Your go for the Globex VWAP fade short\'s one read when it reaches 60 fills); run on a schedule: Ok do your suggestions (about 17:42)';
const READ = 'scripts/handoff/sim_forward_read.mjs';

// Pure: what to do from the three facts. 'done' = a result or an earlier attempt exists; 'wait' = the count gate is closed; 'read' = start the one read.
export function nextStep({ hasResult, hasMarker, gateStatus }) {
  if (hasResult || hasMarker) return 'done';
  return gateStatus === 0 ? 'read' : 'wait';
}

// Pure: the pending decision to raise after the attempt.
export function decisionFor({ status, verdict }) {
  const base = { slug: 'gvfs_forward_read_result', sourceFile: RESULT, priority: 'HIGH' };
  if (status === 0 && /KEEP/i.test(verdict || '')) return { ...base, priority: 'MEDIUM', decisionText: `The Globex VWAP fade short's one read ran by itself: ${verdict} by its frozen rule. It stays on the Sim1 roster; nothing to change. Result: ${RESULT}.` };
  if (status === 0 && /SHADOW/i.test(verdict || '')) return { ...base, decisionText: `The Globex VWAP fade short's one read ran by itself: ${verdict} by its frozen rule. It keeps trading on Sim1 until it is taken off the roster; your go for that is on file (2026-12-05) and it is done in the next session, at a flat restart (steps: docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 12). Result: ${RESULT}.` };
  return { ...base, sourceFile: 'scratch/fade_short_read_when_due.log', decisionText: `The Globex VWAP fade short's one read was started by the schedule and did not finish cleanly (exit ${status}). Its ledger look may already be logged: do NOT run it again before checking research_looks and scratch/fade_short_read_when_due.log. The schedule will not retry (marker ${MARKER}).` };
}

async function main() {
  const at = (p) => path.join(ROOT, p), run = (args) => spawnSync(process.execPath, [READ, TYPE, ...args], { cwd: ROOT, encoding: 'utf8', timeout: 5 * 60 * 1000 });
  if (fs.existsSync(at(RESULT)) || fs.existsSync(at(MARKER))) return;                       // read already, or tried already: nothing to do, say nothing
  const gate = run(['--dry']);
  const step = nextStep({ hasResult: false, hasMarker: false, gateStatus: gate.status });
  if (step === 'wait') {
    if (!/short of the read/.test(gate.stderr || '')) console.log(new Date().toISOString(), 'gate check did not answer as expected:', (gate.stdout || '').trim().slice(-200), (gate.stderr || '').trim().slice(-300));
    return;
  }
  fs.writeFileSync(at(MARKER), JSON.stringify({ startedAt: new Date().toISOString(), gate: (gate.stdout || '').trim() }, null, 1));
  console.log(new Date().toISOString(), 'READ DUE: starting the one read.', (gate.stdout || '').trim());
  const r = run(['--user-go', USER_GO]);
  console.log((r.stdout || '').trim()); if (r.stderr) console.log('stderr:', r.stderr.trim().slice(-2000));
  let verdict = null;
  try { verdict = JSON.parse(fs.readFileSync(at(RESULT), 'utf8')).verdict; } catch { /* no result file: reported below as not finished */ }
  const d = decisionFor({ status: verdict ? r.status : (r.status || 1), verdict });
  fs.writeFileSync(at(MARKER), JSON.stringify({ ...JSON.parse(fs.readFileSync(at(MARKER), 'utf8')), finishedAt: new Date().toISOString(), exit: r.status, verdict }, null, 1));
  const { flagDecision } = await import('../flag_decision.mjs'), { etToday } = await import('../../server/lib/dateMath.js');
  await flagDecision({ ...d, sourceDate: etToday() });
  console.log(new Date().toISOString(), 'pending decision raised:', d.slug, '|', verdict || 'NOT FINISHED');
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(() => process.exit(0)).catch((e) => { console.log(new Date().toISOString(), 'fade_short_read_when_due failed:', e.message); process.exit(1); });
}
