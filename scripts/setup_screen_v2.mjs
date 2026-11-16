// Setup screen v2: empirical-Bayes shrinkage by bet class + BH-FDR candidates, with EV per trade, dollars per active week and 1-contract drawdown: docs/SETUP_SCREEN_PREREG_20261116.md Amendment A2.
// Reads scratch/setup_screen_persetup_20261116.json (written by scripts/setup_screen.mjs) and, for the risk columns only, each setup's forward P&L path. Winners are never excluded. Sealed window untouched.
// Usage: ulimit -v 6000000; node scripts/setup_screen_v2.mjs
import fs from 'node:fs';
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
const FILE = new URL('../scratch/setup_screen_persetup_20261116.json', import.meta.url).pathname, Q = 0.15, MIN_CLASS = 4;
const f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
const all = JSON.parse(fs.readFileSync(FILE, 'utf8')), fam = all.filter((x) => x.inFamily && x.pairedMean != null && x.pairedLo != null && x.p1 != null).map((x) => ({ ...x, se: (x.pairedHi - x.pairedLo) / (2 * 1.96) }));
const Phi = (z) => { const t = 1 / (1 + 0.2316419 * Math.abs(z)), d = 0.3989423 * Math.exp(-z * z / 2), p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return z > 0 ? 1 - p : p; };
function dl(items) {   // DerSimonian-Laird: weighted mean mu and between-setup variance tau2 (floored at 0)
  const w = items.map((x) => 1 / (x.se * x.se)), sw = w.reduce((a, b) => a + b, 0), mu = items.reduce((a, x, i) => a + w[i] * x.pairedMean, 0) / sw, q = items.reduce((a, x, i) => a + w[i] * (x.pairedMean - mu) ** 2, 0), c = sw - w.reduce((a, b) => a + b * b, 0) / sw;
  const tau2 = Math.max(0, (q - (items.length - 1)) / c), wr = items.map((x) => 1 / (x.se * x.se + tau2)), varMu = 1 / wr.reduce((a, b) => a + b, 0);   // varMu = variance of the class mean: needed when tau2 floors at 0 (v1 gave a zero posterior sd and P(>0) = 1.00)
  return { mu, tau2, varMu }; }
const pooled = dl(fam), byBc = new Map(); for (const x of fam) { if (!byBc.has(x.bc)) byBc.set(x.bc, []); byBc.get(x.bc).push(x); }
console.log(`family ${fam.length} setups (placebo-tested, >= 15 nights, sim agreement >= 80%); pooled prior mean ${f2(pooled.mu)} tau ${f2(Math.sqrt(pooled.tau2))}; classes: ${[...byBc.entries()].map(([c, a]) => `${c} ${a.length}`).join(', ')}`);
for (const x of fam) { const grp = byBc.get(x.bc), pr = grp.length >= MIN_CLASS ? dl(grp) : pooled, w = pr.tau2 / (pr.tau2 + x.se * x.se); x.prior = grp.length >= MIN_CLASS ? x.bc : 'pooled'; x.post = pr.mu + w * (x.pairedMean - pr.mu); x.psd = Math.sqrt(w * x.se * x.se + (1 - w) * (1 - w) * pr.varMu); x.pPos = 1 - Phi((0 - x.post) / Math.max(x.psd, 1e-9)); x.w = w; }
// BH-FDR on the one-sided raw p
const ord = [...fam].sort((a, b) => a.p1 - b.p1); let cut = -1; ord.forEach((x, k) => { if (x.p1 <= (Q * (k + 1)) / fam.length) cut = k; }); ord.forEach((x, k) => { x.bh = k <= cut; });
// risk and frequency from each setup's forward P&L path (1 contract)
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const onSim1 = new Set((await import('../server/services/setupEligibility.js')).SIM_FORWARD_TEST.keys());
for (const x of fam) {
  const r = (await query(`SELECT trade_date::text d, actual_pnl::float p FROM active_setups WHERE setup_type = $1 AND is_cluster_primary AND actual_pnl IS NOT NULL AND entry_zone_low IS NOT NULL AND stop_level IS NOT NULL AND t1_level IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15' AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') AND ${BASIS} ORDER BY fired_at, id`, [x.st])).rows;
  let streak = 0, worstStreak = 0; const night = new Map(); for (const t of r) { streak = t.p <= 0 ? streak + 1 : 0; worstStreak = Math.max(worstStreak, streak); night.set(t.d, (night.get(t.d) || 0) + t.p); }
  let cum = 0, peak = 0, dd = 0; for (const [, v] of [...night.entries()].sort()) { cum += v; peak = Math.max(peak, cum); dd = Math.max(dd, peak - cum); }   // END-OF-NIGHT equity path (the trailing limit settles by night; Hydrogen High review)
  const d0 = new Date(r[0].d + 'T00:00:00Z'), d1 = new Date(r[r.length - 1].d + 'T00:00:00Z'), weeks = Math.max(1, ((d1 - d0) / 86400000 + 1) / 7);
  Object.assign(x, { weeks, perWeek: r.length / weeks, dollarsWeek: x.mean * r.length / weeks, dollarsWeekLo: x.ciLo * r.length / weeks, dollarsWeekHi: x.ciHi * r.length / weeks, dd, worstNight: Math.min(...night.values()), worstStreak, onSim1: onSim1.has(x.st) });
}
const hdr = 'setup_type'.padEnd(40) + ' bc'.padEnd(14) + '   N nts  EV/trade [CI]'.padEnd(26) + 'fires/wk   $/wk [EV-CI only]'.padEnd(26) + ' EOD-DD worstNt streak  paired  shrunk  P(>0)  p1     BH  Sim1';
console.log(`\n${hdr}`);
for (const x of [...fam].sort((a, b) => b.dollarsWeek - a.dollarsWeek)) console.log(`${x.st.padEnd(40)} ${String(x.bc).slice(0, 12).padEnd(13)}${String(x.n).padStart(4)}${String(x.nights).padStart(4)} ${f2(x.mean).padStart(7)} [${f2(x.ciLo)}, ${f2(x.ciHi)}]`.padEnd(70) + ` ${f2(x.perWeek).padStart(5)} ${f0(x.dollarsWeek).padStart(6)} [${f0(x.dollarsWeekLo)}, ${f0(x.dollarsWeekHi)}]`.padEnd(30) + ` ${f0(x.dd).padStart(5)} ${f0(x.worstNight).padStart(6)} ${String(x.worstStreak).padStart(4)}  ${f2(x.pairedMean).padStart(7)} ${f2(x.post).padStart(7)} ${x.pPos.toFixed(2)} ${x.p1.toFixed(4)}  ${x.bh ? 'YES' : ' . '}  ${x.onSim1 ? 'Sim1' : ''}`);
console.log(`\n=== CANDIDATES (BH-FDR q ${Q} on the one-sided paired p AND shrunk paired mean > 0 AND mean pnl per trade > 0), ranked by expected dollars per active week ===`);
const cand = fam.filter((x) => x.bh && x.post > 0 && x.mean > 0).sort((a, b) => b.dollarsWeek - a.dollarsWeek);
console.log(cand.length ? cand.map((x) => `${x.st}${x.onSim1 ? ' [already on Sim1]' : ' [NOT on Sim1]'}: EV/trade ${f2(x.mean)} CI [${f2(x.ciLo)}, ${f2(x.ciHi)}], ${f2(x.perWeek)} fires/week, expected $${f0(x.dollarsWeek)}/week [${f0(x.dollarsWeekLo)}, ${f0(x.dollarsWeekHi)}], 1-contract max drawdown $${f0(x.dd)}, worst night $${f0(x.worstNight)}, worst losing streak ${x.worstStreak}; paired ${f2(x.pairedMean)} shrunk ${f2(x.post)} (P>0 ${x.pPos.toFixed(2)}), N ${x.n} / ${x.nights} nights, payoff ${f2(x.payoff)}, explore ${x.exploreN}/${f2(x.exploreMean)}`).join('\n') : '(none)');
console.log(`\n=== EXPLORATORY NOMINEES for the free Sim1 paper queue (post-hoc rule: one-sided paired p < 0.05 AND mean pnl per trade > 0), ranked by expected dollars per active week: HYPOTHESES, to be confirmed ONLY by strict Holm / BH on fills AFTER 2026-11-16 ===`);
const nom = fam.filter((x) => x.p1 < 0.05 && x.mean > 0).sort((a, b) => b.dollarsWeek - a.dollarsWeek);
console.log(nom.length ? nom.map((x) => `${x.st}${x.onSim1 ? ' [already on Sim1]' : ' [NOT on Sim1]'}: EV/trade ${f2(x.mean)} [${f2(x.ciLo)}, ${f2(x.ciHi)}], ${f2(x.perWeek)} fires/wk, $${f0(x.dollarsWeek)}/wk (EV-CI only [${f0(x.dollarsWeekLo)}, ${f0(x.dollarsWeekHi)}]), EOD max drawdown $${f0(x.dd)}, worst night $${f0(x.worstNight)}, paired ${f2(x.pairedMean)} p1 ${x.p1.toFixed(4)}, N ${x.n} / ${x.nights} nights, payoff ${f2(x.payoff)}, explore ${x.exploreN}/${f2(x.exploreMean)}${x.exploreN >= 20 && x.exploreMean < 0 ? ' (EXPLORE DISAGREES)' : ''}`).join('\n') : '(none)');
console.log(`\nBH-selected total ${fam.filter((x) => x.bh).length}; with shrunk mean > 0 and mean > 0: ${cand.length}; already on Sim1: ${cand.filter((x) => x.onSim1).length}; not yet on Sim1: ${cand.filter((x) => !x.onSim1).length}`);
process.exit(0);
