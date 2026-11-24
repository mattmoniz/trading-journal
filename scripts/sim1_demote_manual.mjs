// Manual Sim1 step-down control (2026-11-22). Writes SIM1_STEPDOWN rows the live cache reads (setupEligibility.js, 60-s refresh; no restart).
//   node scripts/sim1_demote_manual.mjs --demote TYPE[,TYPE...] --reason "<why>"   -> DEMOTED (sticky: the nightly step-down keeps it DEMOTED)
//   node scripts/sim1_demote_manual.mjs --rearm TYPE --reason "<why>"              -> OK (back on Sim1 through MARKET_MECHANICS_SIM1; user go required)
//   node scripts/sim1_demote_manual.mjs --list                                      -> latest status per type
// Never deletes rows (append / same-day upsert only, like scripts/sim1_stepdown.mjs). A30 SIM_FORWARD_TEST types are refused (blind streams).
import { query } from '../server/db.js';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';

const SIGNAL_TYPE = 'SIM1_STEPDOWN', WINDOW_DAYS = 0;
const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };

async function write(types, status, reason) {
  for (const t of types) {
    if (SIM_FORWARD_TEST.has(t) && SIM_FORWARD_TEST.get(t).sim1 !== false) { console.log(`REFUSED ${t}: A30 SIM_FORWARD_TEST stream (blind until its own read)`); continue; }   // a stream switched off Sim1 (sim1: false, 2026-11-23) may be demoted: no P&L is read, it only closes its second route (the market-mechanics exemption)
    const notes = JSON.stringify({ source: 'manual', reason, at: new Date().toISOString() });
    await query(
      `INSERT INTO performance_audit (run_date, window_days, signal_type, signal_name, sample_size, ev_per_trade, recommendation, notes)
       VALUES (CURRENT_DATE, $1, $2, $3, 0, NULL, $4, $5)
       ON CONFLICT (run_date, window_days, signal_type, signal_name)
       DO UPDATE SET recommendation = EXCLUDED.recommendation, notes = EXCLUDED.notes`,
      [WINDOW_DAYS, SIGNAL_TYPE, t, status, notes]);
    console.log(`${status.padEnd(8)} ${t}`);
  }
}

async function list() {
  const { rows } = await query(
    `SELECT DISTINCT ON (signal_name) signal_name, recommendation, run_date::text AS run_date, notes
     FROM performance_audit WHERE signal_type = $1 ORDER BY signal_name, run_date DESC, id DESC`, [SIGNAL_TYPE]);
  for (const r of rows) console.log(`${String(r.recommendation).padEnd(13)} ${r.signal_name.padEnd(45)} ${r.run_date}`);
  console.log(`${rows.filter((r) => r.recommendation === 'DEMOTED').length} DEMOTED of ${rows.length}`);
}

const reason = arg('--reason') || '';
if (process.argv.includes('--list')) await list();
else if (arg('--demote')) { if (!reason) throw new Error('--reason is required'); await write(arg('--demote').split(',').map((s) => s.trim()).filter(Boolean), 'DEMOTED', reason); }
else if (arg('--rearm')) { if (!reason) throw new Error('--reason is required'); await write([arg('--rearm').trim()], 'OK', reason); }
else console.log('usage: --demote T1,T2 --reason "..." | --rearm T --reason "..." | --list');
process.exit(0);
