// Research Lab P2: nightly rollup of lab_trials into the look ledger (design v2 section 5.2; hr-023). One research_looks row per
// (ET day, domain, window) for days BEFORE today: family research_lab_<domain> (in scripts/quant/domain_groups.json), tests = distinct configs
// that day, each charged its k_choices; ref lab:<day>:<domain>:<window> makes it idempotent. Then marks those trials with the look id.
// Usage: node scripts/lab/rollup_trials.mjs   (nightly in run_daily_calibration.sh; safe to rerun)
import { query } from '../../server/db.js';
import { logLook } from '../lib/look_ledger.mjs';

const r = await query(`
  WITH t AS (
    SELECT (logged_at AT TIME ZONE 'America/New_York')::date AS d, domain, data_window, config_hash, k_choices FROM lab_trials
    WHERE look_id IS NULL AND (logged_at AT TIME ZONE 'America/New_York')::date < (now() AT TIME ZONE 'America/New_York')::date),
  c AS (SELECT d, domain, data_window, config_hash, MAX(k_choices) AS k, COUNT(*) AS runs FROM t GROUP BY 1, 2, 3, 4)
  SELECT d::text AS day, domain, data_window, COUNT(*)::int AS configs, SUM(k)::int AS tests, SUM(runs)::int AS runs
  FROM c GROUP BY 1, 2, 3 ORDER BY 1`);
let n = 0;
for (const g of r.rows) {
  const ref = `lab:${g.day}:${g.domain}:${g.data_window}`;
  let id = await logLook({ family: `research_lab_${g.domain}`, dataWindow: `lab_${g.data_window.toLowerCase()}`, kind: 'EXPLORE', tests: g.tests,
    label: `Research Lab exploration ${g.day}: ${g.configs} distinct configs (${g.runs} runs), ${g.domain} / ${g.data_window}`,
    script: 'scripts/lab/rollup_trials.mjs', ref, loggedAt: `${g.day}T23:59:00-05:00`, notes: { configs: g.configs, runs: g.runs } });
  if (id == null) id = (await query('SELECT id FROM research_looks WHERE ref = $1', [ref])).rows[0]?.id;
  await query(`UPDATE lab_trials SET look_id = $1 WHERE look_id IS NULL AND domain = $2 AND data_window = $3
               AND (logged_at AT TIME ZONE 'America/New_York')::date = $4::date`, [id, g.domain, g.data_window, g.day]);
  n += 1;
}
console.log(`[lab rollup] ${n} day-domain group(s) rolled into research_looks`);
process.exit(0);
