// READ-ONLY check of the fade log-only gate (register row 316; SIM1_FADE_LOG_ONLY in server/services/setupEligibility.js) over a time window.
// Counts only: it never reads a P&L column. It asks three things of every _FADE row fired in the window:
//   1. did a log-only fade get an ENTRY order?            (must be 0 once the gate is live -> FAIL otherwise)
//   2. is any log-only fade row left origin ACTIVE with no order?   (a WARN to look at)
//      NOTE (review 2026-12-05): with the live roster empty a fade is inserted SHADOW and used to reach Sim1 only by PROMOTION. The gate refuses that
//      promotion silently (sim1SwitchGate.isPromotableShadowRow), so the row keeps its old reason and 'converted by this gate' normally reads 0.
//      Working = fade rows are still written AND none has an ENTRY order. Which fades the gate removed: scripts/fire_sim/fade_log_only_replay.py.
//   3. do the forward-test fades (exempt on purpose) still get rows and orders?   (printed; 0 rows is not an error on a quiet day)
// Usage: node scripts/handoff/check_fade_gate_live.mjs '<since: YYYY-MM-DD HH:MM, New York>' ['<until>']
import { query } from '../../server/db.js';
import { isSim1FadeLogOnly, SIM1_FADE_LOG_ONLY, SIM_FORWARD_TEST } from '../../server/services/setupEligibility.js';

const [, , since, until = '2999-01-01'] = process.argv;
if (!since) { console.error("usage: node scripts/handoff/check_fade_gate_live.mjs '<since>' ['<until>']"); process.exit(2); }
const rows = (await query(`
  SELECT a.id, a.setup_type, a.status, a.origin_status, a.suppression_reason,
         (SELECT count(*) FROM order_placements op WHERE op.setup_id = a.id AND op.purpose = 'ENTRY')::int AS entries
  FROM active_setups a
  WHERE a.fired_at >= $1::timestamp AND a.fired_at < $2::timestamp AND a.setup_type LIKE '%FADE%' AND a.origin_status IN ('ACTIVE', 'SHADOW')`, [since, until])).rows;
const tally = (list, key) => Object.entries(list.reduce((m, r) => { const k = key(r); m[k] = (m[k] || 0) + 1; return m; }, {})).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k}: ${n}`).join(' | ') || 'none';
const logOnly = rows.filter((r) => isSim1FadeLogOnly(r.setup_type)), exempt = rows.filter((r) => r.setup_type.includes('_FADE') && SIM_FORWARD_TEST.has(r.setup_type));
const other = rows.filter((r) => !logOnly.includes(r) && !exempt.includes(r));
const leaks = logOnly.filter((r) => r.entries > 0), stuck = logOnly.filter((r) => r.entries === 0 && r.origin_status === 'ACTIVE');   // a native SHADOW row with no reason is ordinary; an ACTIVE fade row that neither traded nor was converted is not
console.log(`window ${since} .. ${until === '2999-01-01' ? 'now' : until} | gate enabled in this checkout: ${SIM1_FADE_LOG_ONLY.enabled} | fade rows ${rows.length}`);
console.log(`LOG-ONLY fades: rows ${logOnly.length} | with an ENTRY order ${leaks.length} | by reason: ${tally(logOnly, (r) => r.suppression_reason || '(no reason)')}`);
console.log(`   by origin_status: ${tally(logOnly, (r) => r.origin_status)}`);
if (leaks.length) console.log(`   LEAKS (setup id, type): ${leaks.slice(0, 20).map((r) => `${r.id} ${r.setup_type}`).join(', ')}`);
console.log(`   relabelled by this gate (reason ${SIM1_FADE_LOG_ONLY.reason}): ${logOnly.filter((r) => r.suppression_reason === SIM1_FADE_LOG_ONLY.reason).length}   (normally 0: the gate refuses the promotion of a SHADOW fade without relabelling it)`);
if (!logOnly.length) console.log('   NOTE: no log-only fade row in this window. After a full session that would mean fades stopped LOGGING (a defect); before one it means nothing.');
if (stuck.length) console.log(`   TO LOOK AT, origin ACTIVE with no entry order (${stuck.length}): ${stuck.slice(0, 20).map((r) => `${r.id} ${r.setup_type} ${r.origin_status}/${r.suppression_reason || '-'}`).join(', ')}`);
console.log(`FORWARD-TEST fades (exempt): rows ${exempt.length} | with an ENTRY order ${exempt.filter((r) => r.entries > 0).length} | types: ${tally(exempt, (r) => r.setup_type)}`);
if (other.length) console.log(`OTHER rows matching FADE but not _FADE (${other.length}): ${tally(other, (r) => r.setup_type)}`);
console.log(leaks.length ? 'RESULT: FAIL (a log-only fade got an order)' : stuck.length ? 'RESULT: PASS on orders, WARN (see TO LOOK AT)' : 'RESULT: PASS');
process.exit(leaks.length ? 1 : 0);
