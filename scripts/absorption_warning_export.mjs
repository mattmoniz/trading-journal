// Export for docs/ABSORPTION_WARNING_LONG_FADE_SKIP_PREREG_20261124.md. Logs BOTH looks (explore screen, forward confirmation) BEFORE reading any outcome (hr-023).
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { writeFileSync } from 'node:fs';
const fam = 'absorption_warning_long_fade_skip_20261124', prereg = 'docs/ABSORPTION_WARNING_LONG_FADE_SKIP_PREREG_20261124.md', script = 'scripts/absorption_warning_skip.py';
const ex = await logLook({ family: fam, dataWindow: '2023-04-12..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'screen on BACKFILL long fades', script, prereg, claimSlug: fam, ref: fam + '_explore' });
const fw = await logLook({ family: fam, dataWindow: '2026-06-15..2026-11-13', kind: 'FORWARD', tests: 1, label: 'confirmation on real long fades', script, prereg, claimSlug: fam, ref: fam + '_forward' });
const BF = REAL_TRADE_FILTER.replace("origin_status IN ('ACTIVE','SHADOW')", "origin_status = 'BACKFILL'");
if (BF === REAL_TRADE_FILTER) throw new Error('filter substitution failed');
const cols = `id, trade_date::text AS d, to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS') AS fired, setup_type, origin_status, actual_pnl::float AS pnl`;
const base = `setup_type ~ '_FADE_LONG' AND is_rth AND is_cluster_primary AND actual_pnl IS NOT NULL`;
const explore = (await query(`SELECT ${cols} FROM active_setups WHERE ${base} AND ${BF} AND fired_at >= '2023-04-12' AND fired_at < '2025-05-17' ORDER BY fired_at, id`)).rows;
const forward = (await query(`SELECT ${cols} FROM active_setups WHERE ${base} AND ${REAL_TRADE_FILTER} AND fired_at >= '2026-06-15' AND fired_at < '2026-11-14' ORDER BY fired_at, id`)).rows;
writeFileSync('scratch/delta_absorption_20261124/absorption_warning_rows.json', JSON.stringify({ looks: { explore: ex, forward: fw }, explore, forward }));
console.log({ looks: [ex, fw], explore: explore.length, forward: forward.length });
process.exit(0);
