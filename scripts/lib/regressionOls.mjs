// OLS with categorical dummies and a day-blocked bootstrap (extracted from scripts/swing10_regression.mjs so the forward read shares it, cv-079). Rows need: d (trading date), pnl, m (minute of day),
// the label ('tight' / 'tightB') and the categorical fields used by CATS. Sparse accumulation: every row has about a dozen active columns, so a 3,000-resample refit is cheap.
import { rnd } from './swing10Features.mjs';
export const BOOT = 3000, RIDGE = 1e-6;
export const CATS = (full) => ['setup_type', 'inPd', 'inOn', 'lvT', 'aT', 'impT'].filter((k) => full || k !== 'setup_type').concat(['b30']);
const b30 = (r) => String(Math.floor((r.m - 570) / 30)), val = (r, k) => (k === 'b30' ? b30(r) : String(r[k] ?? 'na'));
// design: column 0 = intercept, 1 = label, then one dummy per level (first level of each category is the baseline)
export function design(rows, label, cats) {
  const levels = new Map(); for (const k of cats) levels.set(k, [...new Set(rows.map((r) => val(r, k)))].sort());
  const col = new Map(); let n = 2; for (const k of cats) for (const lv of levels.get(k).slice(1)) col.set(`${k}=${lv}`, n++);
  const act = rows.map((r) => { const a = [0]; if (r[label]) a.push(1); for (const k of cats) { const c = col.get(`${k}=${val(r, k)}`); if (c != null) a.push(c); } return a; });
  return { p: n, act };
}
function solve(A, b) {   // Cholesky solve of (A + ridge I) x = b, A symmetric positive definite
  const n = b.length, L = Array.from({ length: n }, () => new Float64Array(n));
  for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) { let s = A[i][j] + (i === j ? RIDGE : 0); for (let k = 0; k < j; k++) s -= L[i][k] * L[j][k]; if (i === j) L[i][i] = Math.sqrt(Math.max(s, 1e-12)); else L[i][j] = s / L[j][j]; }
  const y = new Float64Array(n); for (let i = 0; i < n; i++) { let s = b[i]; for (let k = 0; k < i; k++) s -= L[i][k] * y[k]; y[i] = s / L[i][i]; }
  const x = new Float64Array(n); for (let i = n - 1; i >= 0; i--) { let s = y[i]; for (let k = i + 1; k < n; k++) s -= L[k][i] * x[k]; x[i] = s / L[i][i]; } return x;
}
function fitBeta(act, y, p, idx) {   // beta on column 1 using the rows listed in idx (with repeats allowed)
  const A = Array.from({ length: p }, () => new Float64Array(p)), b = new Float64Array(p);
  for (const i of idx) { const a = act[i]; for (let u = 0; u < a.length; u++) { b[a[u]] += y[i]; for (let v = 0; v < a.length; v++) A[a[u]][a[v]] += 1; } }
  return solve(A, b)[1];
}
export function model(rows, label, full = true) {
  const { p, act } = design(rows, label, CATS(full)), y = rows.map((r) => r.pnl), all = rows.map((_, i) => i), beta = fitBeta(act, y, p, all);
  const byDay = new Map(); rows.forEach((r, i) => { if (!byDay.has(r.d)) byDay.set(r.d, []); byDay.get(r.d).push(i); }); const days = [...byDay.values()], xs = [];
  for (let it = 0; it < BOOT; it++) { const idx = []; for (let k = 0; k < days.length; k++) idx.push(...days[Math.floor(rnd() * days.length)]); try { xs.push(fitBeta(act, y, p, idx)); } catch { /* singular resample: skipped */ } }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length;
  return { beta, lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), params: p, n: rows.length, boots: xs.length };
}

export const top5Days = (rows) => { const dp = new Map(); for (const r of rows.filter((x) => x.tight)) dp.set(r.d, (dp.get(r.d) || 0) + r.pnl); const v = [...dp.values()].sort((a, b) => b - a), pos = v.filter((x) => x > 0).reduce((a, x) => a + x, 0); return pos > 0 ? v.slice(0, 5).filter((x) => x > 0).reduce((a, x) => a + x, 0) / pos : NaN; };
