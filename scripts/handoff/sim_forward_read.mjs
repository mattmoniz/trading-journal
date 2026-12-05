// THE ONE READ of a hidden-result Sim1 stream, by its frozen rule (prereg A30 / A30b in docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md,
// family fable_review_sim1_forward_20261112). Written 2026-12-05 BEFORE any P&L of the stream was seen; implemented for GLOBEX_VWAP_FADE_SHORT only.
// RULE (A30, same for A30b): read ONCE at 60 resolved live rows with a broker fill: mean actual_pnl > 0 with the 90 percent day-block interval above
// zero AND positive without the 5 best days = KEEP on Sim1 (a Q1 2027 candidate); otherwise BACK TO SHADOW (exemption removed), parked.
// POPULATION = exactly the rows the app's counter counts (scripts/lib/simForwardTestSummary.mjs): origin ACTIVE, an ENTRY order FILLED, status RESOLVED or
// EXPIRED, fired from the stream's start, cluster primaries (hr-007). The read refuses below the target, refuses a second run, needs the user's words,
// and logs its ledger look BEFORE it selects any P&L (hr-023). It changes nothing live: a BACK TO SHADOW verdict is carried out separately, on the user's go.
// Usage: node scripts/handoff/sim_forward_read.mjs GLOBEX_VWAP_FADE_SHORT --user-go "<the user's words>"      (add --dry to see the gate without reading)
import fs from 'fs';
import { query } from '../../server/db.js';
import { START, READ_AT } from '../lib/simForwardTestSummary.mjs';
import { SIM_FORWARD_TEST } from '../../server/services/setupEligibility.js';
import { dayBlockedBootstrapCI } from '../../server/services/rigorDiagnostics.js';
import { logLook } from '../lib/look_ledger.mjs';
import { recordClaim } from '../record_claim.mjs';
import { etToday } from '../../server/lib/dateMath.js';

const args = process.argv.slice(2), type = args[0], dry = args.includes('--dry'), go = args.includes('--user-go') ? args[args.indexOf('--user-go') + 1] : '';
if (type !== 'GLOBEX_VWAP_FADE_SHORT') { console.error('implemented for GLOBEX_VWAP_FADE_SHORT only (each stream needs its own start and rule checked against its prereg first)'); process.exit(2); }
const target = SIM_FORWARD_TEST.get(type)?.readAt || READ_AT, out = `reports/sim_forward_reads/${type}.json`;
const WHERE = `a.setup_type = $1 AND a.fired_at >= $2::timestamp AND COALESCE(a.is_cluster_primary, true) AND a.origin_status = 'ACTIVE' AND a.status IN ('RESOLVED', 'EXPIRED')
  AND EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY' AND o.status = 'FILLED')`;
const n = (await query(`SELECT count(*)::int AS n FROM active_setups a WHERE ${WHERE}`, [type, START])).rows[0].n;
console.log(`${type}: resolved live rows with a broker fill ${n} of ${target} (counted from ${START})`);
if (fs.existsSync(out)) { console.error(`refused: this stream was already read (${out}); the rule allows one read`); process.exit(1); }
if (n < target) { console.error(`refused: ${target - n} short of the read ("No look before ${target}")`); process.exit(1); }
if (dry) { console.log('DRY: the read is due; nothing was read'); process.exit(0); }
if (!go) { console.error("refused: needs --user-go with the user's words"); process.exit(1); }
const look = await logLook({ family: 'fable_review_sim1_forward_20261112', dataWindow: `Sim1 real fills of ${type}, ${START} .. now (${n} resolved live rows)`, kind: 'FORWARD', tests: 1,
  label: `A30b: the one read of ${type} at ${target} resolved live rows with a broker fill`, script: 'scripts/handoff/sim_forward_read.mjs', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md',
  claimSlug: `sim1_forward_read_${type.toLowerCase()}`, ref: `sim1_forward_read_${type.toLowerCase()}_1`, notes: { user_go: go, n } });
console.log('look', look);
const rows = (await query(`SELECT a.trade_date::text AS date, a.actual_pnl::float AS pnl FROM active_setups a WHERE ${WHERE} AND a.actual_pnl IS NOT NULL ORDER BY a.fired_at`, [type, START])).rows;
const sum = rows.reduce((s, r) => s + r.pnl, 0), mean = sum / rows.length, ci = dayBlockedBootstrapCI(rows, `sim1_forward_read|${type}`, { level: 0.90 });
const byDay = {}; for (const r of rows) byDay[r.date] = (byDay[r.date] || 0) + r.pnl;
const best5 = Object.values(byDay).sort((a, b) => b - a).slice(0, 5).reduce((s, v) => s + v, 0), without5 = sum - best5, half = Math.floor(rows.length / 2);
const keep = mean > 0 && ci.lo > 0 && without5 > 0, verdict = keep ? 'KEEP ON SIM1' : 'BACK TO SHADOW';
const res = { type, look, readAt: new Date().toISOString(), userGo: go, n: rows.length, rowsWithoutPnl: n - rows.length, days: Object.keys(byDay).length, total: sum, mean, ci90: [ci.lo, ci.hi], withoutBest5Days: without5,
  wins: rows.filter((r) => r.pnl > 0).length, firstHalfMean: rows.slice(0, half).reduce((s, r) => s + r.pnl, 0) / Math.max(half, 1), secondHalfMean: rows.slice(half).reduce((s, r) => s + r.pnl, 0) / Math.max(rows.length - half, 1), verdict };
fs.mkdirSync('reports/sim_forward_reads', { recursive: true }); fs.writeFileSync(out, JSON.stringify(res, null, 1));
console.log(`${type}: n ${res.n} on ${res.days} days | per trade ${mean.toFixed(2)} [90% day-block ${ci.lo.toFixed(2)}, ${ci.hi.toFixed(2)}] | total ${sum.toFixed(1)} | without the 5 best days ${without5.toFixed(1)} | wins ${res.wins} | halves ${res.firstHalfMean.toFixed(2)} / ${res.secondHalfMean.toFixed(2)}`);
console.log(`VERDICT by the frozen rule: ${verdict}`);
await recordClaim({ slug: `sim1_forward_read_${type.toLowerCase()}`, rigorStatus: 'checked', status: keep ? 'CONFIRMED' : 'NOT_SHOWN', sourceFile: 'scripts/handoff/sim_forward_read.mjs', sourceDate: etToday(),
  claimText: `THE ONE READ (prereg A30b, look ${look}): ${type} on Sim1 real fills from ${START}: ${res.n} resolved live rows with a broker fill on ${res.days} days, mean actual_pnl ${mean.toFixed(2)} a trade [90 pct day-block ${ci.lo.toFixed(2)}, ${ci.hi.toFixed(2)}], total ${sum.toFixed(1)}, without the 5 best days ${without5.toFixed(1)}, halves ${res.firstHalfMean.toFixed(2)} / ${res.secondHalfMean.toFixed(2)}. Verdict by the frozen rule: ${verdict}.`,
  unblockCondition: keep ? 'Stays on Sim1; a Q1 2027 candidate (docs/CANDIDATE_QUEUE.md). Real money still needs the promotion ladder and the user.' : 'Back to SHADOW: remove it from SIM_FORWARD_TEST (it then falls under the fade log-only gate), on the user go, at a flat restart.' });
console.log('claim recorded; result saved to', out);
process.exit(0);
