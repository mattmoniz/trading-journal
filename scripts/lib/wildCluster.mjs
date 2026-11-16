// Day-clustered OLS (CR1) and a wild cluster bootstrap with Rademacher weights under a restricted null (Hydrogen High review 2026-11-16: replaces a label-flip placebo that did not preserve cell sizes).
// X: array of regressor rows INCLUDING the intercept column; y: outcomes; cl: cluster ids (trade_date). Pure; no I/O.
import { rnd } from './payoffSim.mjs';
function solve(A, b) { const n = b.length, M = A.map((r, i) => [...r, b[i]]); for (let c = 0; c < n; c++) { let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r; [M[c], M[p]] = [M[p], M[c]]; if (Math.abs(M[c][c]) < 1e-12) return null; for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c] / M[c][c]; for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k]; } } return M.map((r, i) => r[n] / r[i]); }
function inv(A) { const n = A.length, out = []; for (let j = 0; j < n; j++) { const e = Array(n).fill(0); e[j] = 1; const c = solve(A, e); if (!c) return null; out.push(c); } return out[0].map((_, i) => out.map((c) => c[i])); }
export function olsCluster(X, y, cl) {
  const n = y.length, k = X[0].length, XtX = Array.from({ length: k }, () => Array(k).fill(0)), Xty = Array(k).fill(0);
  for (let i = 0; i < n; i++) for (let a = 0; a < k; a++) { Xty[a] += X[i][a] * y[i]; for (let b = 0; b < k; b++) XtX[a][b] += X[i][a] * X[i][b]; }
  const bread = inv(XtX); if (!bread) return null; const beta = bread.map((r) => r.reduce((s, v, j) => s + v * Xty[j], 0)), u = y.map((v, i) => v - X[i].reduce((s, x, j) => s + x * beta[j], 0));
  const g = new Map(); for (let i = 0; i < n; i++) { if (!g.has(cl[i])) g.set(cl[i], Array(k).fill(0)); const s = g.get(cl[i]); for (let a = 0; a < k; a++) s[a] += X[i][a] * u[i]; }
  const G = g.size, meat = Array.from({ length: k }, () => Array(k).fill(0)); for (const s of g.values()) for (let a = 0; a < k; a++) for (let b = 0; b < k; b++) meat[a][b] += s[a] * s[b];
  const adj = (G / (G - 1)) * ((n - 1) / (n - k)), V = Array.from({ length: k }, (_, a) => Array.from({ length: k }, (_, b) => { let s = 0; for (let p = 0; p < k; p++) for (let q = 0; q < k; q++) s += bread[a][p] * meat[p][q] * bread[q][b]; return s * adj; }));
  return { beta, se: V.map((r, i) => Math.sqrt(Math.max(r[i], 0))), u, G };
}
// One-sided wild cluster bootstrap p for coefficient `j` against 0: restricted model drops column j, Rademacher weight per cluster on the restricted residuals; dir +1 tests beta_j > 0, -1 tests beta_j < 0.
export function wildClusterP(X, y, cl, j, dir, B = 20000) {
  const full = olsCluster(X, y, cl); if (!full || !(full.se[j] > 0)) return { p: NaN, t: NaN, beta: full ? full.beta[j] : NaN };
  const tObs = full.beta[j] / full.se[j], Xr = X.map((r) => r.filter((_, c) => c !== j)), res = olsCluster(Xr, y, cl); if (!res) return { p: NaN, t: tObs, beta: full.beta[j] };
  const fit = y.map((v, i) => v - res.u[i]), ids = [...new Set(cl)]; let hit = 0, used = 0;
  for (let b = 0; b < B; b++) { const w = new Map(ids.map((id) => [id, rnd() < 0.5 ? -1 : 1])), ys = y.map((_, i) => fit[i] + w.get(cl[i]) * res.u[i]), o = olsCluster(X, ys, cl); if (!o || !(o.se[j] > 0)) continue; used++; const t = o.beta[j] / o.se[j]; if (dir > 0 ? t >= tObs : t <= tObs) hit++; }
  return { p: (hit + 1) / (used + 1), t: tObs, beta: full.beta[j], used };
}
