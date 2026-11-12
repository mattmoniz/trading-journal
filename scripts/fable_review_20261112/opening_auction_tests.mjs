// Prereg amendments A38 (opening delta vs gap: does a thin-tape gap extend and a flushed one fill?) and A39 (RTH open outside / inside the overnight value area)
// of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md, Argon's follow-up relayed by the user 2026-11-12. Explore 1-minute NQ bars; one observation per day.
// Overnight value area by the shared computeProfile() (hr-021). Stages: test | count | run.   Usage: node scripts/fable_review_20261112/opening_auction_tests.mjs <stage>
import assert from 'node:assert/strict';
import { query } from '../../server/db.js';
import { computeProfile } from '../../server/services/developingValueService.js';

const FROM = '2023-04-04', TO = '2025-05-16', SEED = 20261112, DRAWS = 10000;
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
const median = (a) => { const v = [...a].sort((x, y) => x - y), k = (v.length - 1) / 2; return (v[Math.floor(k)] + v[Math.ceil(k)]) / 2; };
const q = (a, p) => { const v = [...a].sort((x, y) => x - y), k = (v.length - 1) * p, lo = Math.floor(k), hi = Math.ceil(k); return v[lo] + (v[hi] - v[lo]) * (k - lo); };
const mins = (ts) => +ts.slice(11, 13) * 60 + +ts.slice(14, 16);

export function aggression(gap, d5) { return gap === 0 ? null : Math.sign(gap) * d5 / Math.abs(gap); }
export function extension(gap, p935, p1100, adr) { return Math.sign(gap) * (p1100 - p935) / adr; }
export function clusterNearOpen(levels, open, adr) {     // the A34 definition (scripts/day_regime_log.py cluster_metrics, third value)
  const s = [...levels].sort((a, b) => a - b), w = 0.05 * adr; let best = 0;
  for (const x of s) if (Math.abs(x - open) <= 0.5 * adr) best = Math.max(best, s.filter((y) => y >= x && y <= x + w).length);
  return best;
}
function tests() {
  assert.equal(aggression(-10, -500), 50, 'selling (negative delta) into a gap down = positive aggression'); assert.equal(aggression(10, -500), -50); assert.equal(aggression(0, 5), null);
  assert.equal(extension(-10, 100, 95, 50), 0.1, 'gap down, price lower later = the gap extends'); assert.equal(extension(10, 100, 95, 50), -0.1);
  assert.equal(clusterNearOpen([100, 100.5, 101, 130, 131, 131.2, 131.4, 200], 100.2, 100), 4, 'matches the A34 python unit test');
  console.log('unit tests: all pass');
}

async function loadDays() {
  const B = { ts: [], o: [], h: [], l: [], c: [], v: [], dlt: [] };
  let cur = new Date('2023-02-15T00:00:00Z'); const end = new Date('2025-05-18T00:00:00Z');
  while (cur < end) {
    const nx = new Date(cur); nx.setUTCDate(nx.getUTCDate() + 31);
    for (const r of (await query(`SELECT ts::text ts, open::float o, high::float h, low::float l, close::float c, COALESCE(volume,0)::float v, (COALESCE(ask_volume,0) - COALESCE(bid_volume,0))::float dlt
        FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $2::date ORDER BY ts`, [cur.toISOString().slice(0, 10), nx.toISOString().slice(0, 10)])).rows) {
      B.ts.push(r.ts); B.o.push(r.o); B.h.push(r.h); B.l.push(r.l); B.c.push(r.c); B.v.push(r.v); B.dlt.push(r.dlt); }
    cur = nx;
  }
  const byDay = new Map(); B.ts.forEach((t, i) => { const d = t.slice(0, 10); (byDay.get(d) || byDay.set(d, []).get(d)).push(i); });
  const days = [...byDay.keys()].sort().filter((d) => byDay.get(d).filter((i) => { const m = mins(B.ts[i]); return m >= 570 && m < 960; }).length >= 300);
  const lv = new Map(); for (const r of (await query(`SELECT trade_date::text d, price::float p FROM level_prices WHERE trade_date BETWEEN $1 AND $2`, ['2023-02-15', TO])).rows) (lv.get(r.d) || lv.set(r.d, []).get(r.d)).push(r.p);
  const out = [];
  for (let k = 1; k < days.length; k++) {
    const d = days[k], pd = days[k - 1], rth = byDay.get(d).filter((i) => { const m = mins(B.ts[i]); return m >= 570 && m < 960; }), prth = byDay.get(pd).filter((i) => { const m = mins(B.ts[i]); return m >= 570 && m < 960; });
    const on = [...byDay.get(pd).filter((i) => mins(B.ts[i]) >= 1080), ...byDay.get(d).filter((i) => mins(B.ts[i]) < 570)];
    const at = (m) => rth.find((i) => mins(B.ts[i]) === m);
    const i0 = rth[0], iC = rth[rth.length - 1], i934 = at(574), i1059 = at(659);
    if (i934 == null || i1059 == null || on.length < 300 || k < 21) continue;
    const rng = (ix) => Math.max(...ix.map((i) => B.h[i])) - Math.min(...ix.map((i) => B.l[i]));
    const adr = mean(days.slice(k - 20, k).map((x) => rng(byDay.get(x).filter((i) => { const m = mins(B.ts[i]); return m >= 570 && m < 960; }))));
    const gap = B.o[i0] - B.c[prth[prth.length - 1]], d5 = rth.filter((i) => mins(B.ts[i]) <= 574).reduce((s, i) => s + B.dlt[i], 0);
    const prof = computeProfile(on.map((i) => ({ high: B.h[i], low: B.l[i], volume: B.v[i] })));
    const hi = Math.max(...rth.map((i) => B.h[i])), lo = Math.min(...rth.map((i) => B.l[i])), open = B.o[i0], close = B.c[iC];
    const side = prof && open > prof.vah ? 1 : (prof && open < prof.val ? -1 : 0);
    const filled = gap !== 0 && rth.filter((i) => mins(B.ts[i]) >= 575 && mins(B.ts[i]) <= 659).some((i) => B.l[i] <= open - gap && B.h[i] >= open - gap);
    out.push({ d, adr, gap, gapAdr: gap / adr, A: aggression(gap, d5), ext: gap !== 0 ? extension(gap, B.c[i934], B.c[i1059], adr) : null, filled,
      side, eff: (hi - lo) > 0 ? Math.abs(close - open) / (hi - lo) : null, cont: side ? side * (close - open) / adr : null,
      onDelta: on.reduce((s, i) => s + B.dlt[i], 0), cluster: lv.has(d) ? clusterNearOpen(lv.get(d), open, adr) : null });
  }
  return out.filter((r) => r.d >= FROM && r.d <= TO).map((r, i, a) => r);
}

function bootDiff(xs, ys) {
  let s = SEED; const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; }; const out = [];
  for (let b = 0; b < DRAWS; b++) { const px = xs.map(() => xs[Math.floor(rnd() * xs.length)]), py = ys.map(() => ys[Math.floor(rnd() * ys.length)]); out.push(mean(px) - mean(py)); }
  return out;
}
function bootMean(xs) { return bootDiff(xs, [0]); }
function report(tag, x, y, field, days) {   // x, y = groups of day rows
  const v = mean(x.map((r) => r[field])) - (y ? mean(y.map((r) => r[field])) : 0), B = y ? bootDiff(x.map((r) => r[field]), y.map((r) => r[field])) : bootMean(x.map((r) => r[field]));
  const half = days[Math.floor(days.length / 2)], H = (f) => (y ? mean(x.filter(f).map((r) => r[field])) - mean(y.filter(f).map((r) => r[field])) : mean(x.filter(f).map((r) => r[field])));
  const h1 = H((r) => r.d < half), h2 = H((r) => r.d >= half);
  const best = [...x].sort((a, b) => b[field] - a[field]).slice(0, 5).map((r) => r.d), nb = (y ? mean(x.filter((r) => !best.includes(r.d)).map((r) => r[field])) - mean(y.map((r) => r[field])) : mean(x.filter((r) => !best.includes(r.d)).map((r) => r[field])));
  const p = B.filter((b) => b <= 0).length / B.length;
  console.log(`  ${tag.padEnd(58)} ${v.toFixed(3)} [${q(B, 0.05).toFixed(3)}, ${q(B, 0.95).toFixed(3)}] p ${p.toFixed(4)} | halves ${h1.toFixed(3)} / ${h2.toFixed(3)} | without 5 best days ${nb.toFixed(3)} | N ${x.length}${y ? ' vs ' + y.length : ''}`);
  return { p, h: [h1, h2], nb, v };
}

async function main() {
  const st = process.argv[2] || 'test'; tests(); if (st === 'test') return;
  const R = await loadDays(), days = R.map((r) => r.d);
  // THIN / FLUSH by the rolling median of A over the previous 60 sessions
  for (let i = 0; i < R.length; i++) { const prev = R.slice(Math.max(0, i - 60), i).map((r) => r.A).filter((a) => a != null); R[i].grp = R[i].A == null || prev.length < 20 ? null : (R[i].A < median(prev) ? 'THIN' : 'FLUSH'); }
  for (let i = 0; i < R.length; i++) { const prev = R.slice(Math.max(0, i - 60), i).map((r) => r.cluster).filter((c) => c != null); R[i].dense = R[i].cluster == null || prev.length < 20 ? null : R[i].cluster > median(prev); }
  const thin = R.filter((r) => r.grp === 'THIN'), flush = R.filter((r) => r.grp === 'FLUSH'), out = R.filter((r) => r.side !== 0 && r.eff != null), ins = R.filter((r) => r.side === 0 && r.eff != null);
  console.log(`days ${R.length} (${R[0].d}..${R[R.length - 1].d}) | A38 THIN ${thin.length} FLUSH ${flush.length} | A39 open OUTSIDE overnight value ${out.length} (above ${out.filter((r) => r.side === 1).length}, below ${out.filter((r) => r.side === -1).length}) INSIDE ${ins.length}`);
  if (st !== 'run') return;
  console.log('\nA38 COUNTED T29 (gap extension 09:35 -> 11:00, ADR20 units):');
  const a = report('THIN minus FLUSH', thin, flush, 'ext', days); console.log(`  LEAD: ${a.p < 0.10 && Math.min(...a.h) > 0 && a.nb > 0}`);
  console.log(`  descriptive: gap fill by 11:00 THIN ${(thin.filter((r) => r.filled).length / thin.length).toFixed(2)} FLUSH ${(flush.filter((r) => r.filled).length / flush.length).toFixed(2)} | gap down: THIN ${mean(thin.filter((r) => r.gap < 0).map((r) => r.ext)).toFixed(3)} FLUSH ${mean(flush.filter((r) => r.gap < 0).map((r) => r.ext)).toFixed(3)} | gap up: THIN ${mean(thin.filter((r) => r.gap > 0).map((r) => r.ext)).toFixed(3)} FLUSH ${mean(flush.filter((r) => r.gap > 0).map((r) => r.ext)).toFixed(3)}`);
  console.log('\nA39 COUNTED (Holm over 2):');
  const b1 = report('T30a OUTSIDE minus INSIDE trend efficiency', out, ins, 'eff', days), b2 = report('T30b OUTSIDE days, continuation away from value', out, null, 'cont', days);
  const ps = [b1.p, b2.p], o = [0, 1].sort((x, y) => ps[x] - ps[y]), adj = [0, 0]; let mx = 0; o.forEach((i, r) => { mx = Math.max(mx, Math.min(1, ps[i] * (2 - r))); adj[i] = mx; });
  console.log(`  Holm p ${adj.map((x) => x.toFixed(4))}; LEAD T30a ${adj[0] < 0.10 && Math.min(...b1.h) > 0 && b1.nb > 0}, T30b ${adj[1] < 0.10 && Math.min(...b2.h) > 0 && b2.nb > 0}`);
  const cell = (f) => { const x = R.filter(f); return x.length ? `N ${x.length} eff ${mean(x.map((r) => r.eff)).toFixed(3)}` : 'N 0'; };
  console.log(`  descriptive: outside+sparse ${cell((r) => r.side !== 0 && r.dense === false)} | outside+dense ${cell((r) => r.side !== 0 && r.dense === true)} | inside+sparse ${cell((r) => r.side === 0 && r.dense === false)} | inside+dense ${cell((r) => r.side === 0 && r.dense === true)}`);
  console.log(`  descriptive: outside days whose overnight delta agrees with the side ${out.filter((r) => Math.sign(r.onDelta) === r.side).length} of ${out.length}; continuation when it agrees ${mean(out.filter((r) => Math.sign(r.onDelta) === r.side).map((r) => r.cont)).toFixed(3)} vs not ${mean(out.filter((r) => Math.sign(r.onDelta) !== r.side).map((r) => r.cont)).toFixed(3)}`);
}
main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
