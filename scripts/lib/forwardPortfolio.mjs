// Forward-test portfolio summary (docs/FORWARD_TEST_PORTFOLIO_POLICY_20261126.md, user go 2026-11-26).
// Counts the forward tests on the research board and applies Benjamini-Hochberg (q from the results file) to the reads
// recorded in the current calendar quarter. Counts only; reads no outcome data itself. Tolerates missing inputs (cv-112).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { etToday } from '../../server/lib/dateMath.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const RESULTS = path.join(ROOT, 'docs', 'forward_portfolio_results.json');

export function quarterOf(dateStr) {
  const d = String(dateStr || '').slice(0, 10);
  const m = Number(d.slice(5, 7));
  return d ? `${d.slice(0, 4)}-Q${Math.floor((m - 1) / 3) + 1}` : null;
}

// Benjamini-Hochberg: returns the set of ids that survive at level q.
export function bhSurvivors(reads, q) {
  const rows = reads.filter((r) => Number.isFinite(Number(r.p))).map((r) => ({ id: r.id, p: Number(r.p) })).sort((a, b) => a.p - b.p);
  const m = rows.length;
  let k = 0;
  rows.forEach((r, i) => { if (r.p <= ((i + 1) / m) * q) k = i + 1; });
  return new Set(rows.slice(0, k).map((r) => r.id));
}

export function forwardPortfolio(researchBoard, { today = etToday(), resultsPath = RESULTS } = {}) {
  let res = { q: 0.10, reads: [] };
  try { res = JSON.parse(fs.readFileSync(resultsPath, 'utf8')); } catch { /* empty portfolio */ }
  const q = Number(res.q) || 0.10;
  const items = Array.isArray(researchBoard?.items) ? researchBoard.items : [];
  const active = items.filter((i) => i.color === 'green' || i.color === 'yellow');
  const withTarget = active.filter((i) => Number(i.target) > 0);
  const ready = withTarget.filter((i) => Number(i.count) >= Number(i.target));
  const quarter = quarterOf(today);
  const reads = (res.reads || []).filter((r) => (r.quarter || quarterOf(r.read_date)) === quarter);
  const surv = bhSurvivors(reads, q);
  const ownPass = reads.filter((r) => String(r.own_verdict || '').toUpperCase().startsWith('PASS'));
  return {
    state: 'OK',
    policy: 'docs/FORWARD_TEST_PORTFOLIO_POLICY_20261126.md',
    q,
    quarter,
    active: active.length,
    withTarget: withTarget.length,
    readyForRead: ready.length,
    luckyPassesAt10pct: Math.round(active.length * 0.10 * 10) / 10,
    readsThisQuarter: reads.length,
    ownPassesThisQuarter: ownPass.length,
    promotable: ownPass.filter((r) => surv.has(r.id)).map((r) => ({ id: r.id, name: r.name })),
    failedPortfolioCheck: ownPass.filter((r) => !surv.has(r.id)).map((r) => ({ id: r.id, name: r.name })),
  };
}

if (process.argv[1] && process.argv[1].endsWith('forwardPortfolio.mjs') && process.argv[2] === '--test') {
  const assert = (await import('node:assert')).default;
  const s = bhSurvivors([{ id: 'a', p: 0.001 }, { id: 'b', p: 0.02 }, { id: 'c', p: 0.04 }, { id: 'd', p: 0.30 }], 0.10);
  assert.deepEqual([...s].sort(), ['a', 'b', 'c']);   // 0.04 <= 3/4*0.10 = 0.075
  const s2 = bhSurvivors([{ id: 'a', p: 0.06 }, { id: 'b', p: 0.5 }], 0.10);
  assert.equal(s2.size, 0);                            // 0.06 > 1/2*0.10 = 0.05 and 0.5 > 0.10
  assert.equal(quarterOf('2026-11-26'), '2026-Q4');
  const tmp = path.join(ROOT, 'scratch', 'fp_test.json');
  fs.writeFileSync(tmp, JSON.stringify({ q: 0.10, reads: [{ id: 'x', name: 'X', read_date: '2026-12-01', p: 0.01, own_verdict: 'PASS' }, { id: 'y', name: 'Y', read_date: '2026-12-02', p: 0.15, own_verdict: 'PASS' }] }));
  const fp = forwardPortfolio({ items: [{ color: 'green', count: 5, target: 5 }, { color: 'yellow', count: 1, target: 60 }, { color: 'red' }] }, { today: '2026-12-15', resultsPath: tmp });
  fs.unlinkSync(tmp);
  assert.equal(fp.active, 2); assert.equal(fp.readyForRead, 1); assert.equal(fp.readsThisQuarter, 2);
  assert.deepEqual(fp.promotable.map((r) => r.id), ['x']);         // 0.01 <= 1/2*0.10; 0.15 > 2/2*0.10
  assert.deepEqual(fp.failedPortfolioCheck.map((r) => r.id), ['y']); // passed its own read, failed the portfolio check
  console.log('forwardPortfolio tests ok', JSON.stringify(fp));
}
