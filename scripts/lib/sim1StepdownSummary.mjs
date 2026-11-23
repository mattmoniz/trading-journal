// Sim1 automatic step-down status summary for the Monitor & Learning page (J17, reads J16 performance_audit rows).
// Read-only SELECT over performance_audit WHERE signal_type = 'SIM1_STEPDOWN'.
// Returns demotion status and fill counts only (no P&L or CI dollar figures). Absent rows -> state: 'NO_DATA' ("not started").
import { query } from '../../server/db.js';

const STEPDOWN_SQL = `
  SELECT DISTINCT ON (signal_name)
    signal_name,
    run_date::text AS run_date,
    recommendation,
    notes
  FROM performance_audit
  WHERE signal_type = 'SIM1_STEPDOWN'
  ORDER BY signal_name, run_date DESC, id DESC
`;

const parse = (n) => {
  if (!n) return {};
  if (typeof n === 'string') {
    try { return JSON.parse(n); } catch { return {}; }
  }
  return n;
};

export async function sim1StepdownSummary(queryFn = query) {
  const rows = (await queryFn(STEPDOWN_SQL)).rows;
  if (!rows.length) {
    return {
      state: 'NO_DATA',
      evaluated: 0,
      demoted: [],
      ok: 0,
      insufficient: 0,
      suppressed: 0,
      wouldDemoteEvCount: 0,
      latestRunDate: null,
    };
  }

  const demoted = [];
  let ok = 0;
  let insufficient = 0;
  let suppressed = 0;
  let wouldDemoteEvCount = 0;
  let latestRunDate = null;

  for (const r of rows) {
    const n = parse(r.notes);
    const status = String(r.recommendation || n.status || 'INSUFFICIENT');   // 2026-11-23: `recommendation` is the column the live eligibility check reads (manual demotions only set it)
    if (status === 'DEMOTED') demoted.push(r.signal_name);
    else if (status === 'OK') ok += 1;
    else insufficient += 1;

    if (n.setup_status === 'SUPPRESS') suppressed += 1;
    if (n.would_demote_ev) wouldDemoteEvCount += 1;
    if (r.run_date && (!latestRunDate || r.run_date > latestRunDate)) latestRunDate = r.run_date;
  }

  return {
    state: 'OK',
    generatedAt: new Date().toISOString(),
    evaluated: rows.length,
    demoted: demoted.sort(),
    ok,
    insufficient,
    suppressed,
    wouldDemoteEvCount,
    latestRunDate,
  };
}
