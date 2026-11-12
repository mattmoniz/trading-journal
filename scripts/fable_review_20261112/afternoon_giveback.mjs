// Prereg amendment A40 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "the live account tends to hurt itself on a good day going into the
// afternoon" and "check if its one huge bad trade or several bad trades firing simultaneously or perpetually or something else"). Family giveback_afternoon_20261112, 1 counted test.
// Library rows by the roster scoreboard's ROW_FILTER (one copy of the filter); live account fills by virtualEvalAccount's LIVE_FILLS_SQL (one copy of the pairing).
// Stages: test | count (no P&L read) | run (logs the look first).   Usage: node scripts/fable_review_20261112/afternoon_giveback.mjs <stage>
import assert from 'node:assert/strict';
import { query } from '../../server/db.js';
import { ROW_FILTER } from '../roster_scoreboard.mjs';
import { LIVE_FILLS_SQL, tradeDollars } from '../lib/virtualEvalAccount.mjs';

const FROM = '2026-07-09', TO = '2026-11-11', W1_END = '2026-10-09', W2_FROM = '2026-10-12', SEED = 20261112, DRAWS = 10000, WARM = 20, PCT = 0.70, BURST_S = 900;
const NOON = 12 * 3600, OPEN = 9 * 3600 + 1800, CLOSE = 16 * 3600;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN);
const sum = (a) => a.reduce((x, y) => x + y, 0);
const q = (a, p) => { const v = [...a].sort((x, y) => x - y), k = (v.length - 1) * p, lo = Math.floor(k), hi = Math.ceil(k); return v[lo] + (v[hi] - v[lo]) * (k - lo); };
const f2 = (x) => (Number.isFinite(x) ? (x >= 0 ? '+' : '') + x.toFixed(2) : 'n/a');
const f0 = (x) => (Number.isFinite(x) ? (x >= 0 ? '+' : '') + Math.round(x) : 'n/a');

export const tod = (ts) => +ts.slice(11, 13) * 3600 + +ts.slice(14, 16) * 60 + +ts.slice(17, 19);   // naive ET text, no Date parsing (cv-074)
export function dirOf(entry, stop, name) {
  if (Number.isFinite(entry) && Number.isFinite(stop) && entry !== stop) return entry > stop ? 1 : -1;
  if (/(LONG|BULL|_UP)/.test(name)) return 1; if (/(SHORT|BEAR|_DOWN)/.test(name)) return -1; return 0;
}
export const family = (t) => t.replace(/_(LONG|SHORT|BULLISH|BEARISH|BULL|BEAR|UP|DOWN)(?=_|$)/g, '').replace(/_OVERNIGHT$/, '');
// rolling good-morning flags: M > 0 and above the PCT quantile of the previous `warm` mornings; null during warm-up
export function goodMornings(ms, warm = WARM, pct = PCT) { return ms.map((m, i) => (i < warm ? null : m > 0 && m > q(ms.slice(i - warm, i), pct))); }
// most trades open at the same moment: [{s, e}] in seconds
export function maxConcurrent(tr) { const ev = tr.flatMap((t) => [[t.s, 1], [Math.max(t.e, t.s), -1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]); let c = 0, m = 0; for (const [, d] of ev) { c += d; m = Math.max(m, c); } return m; }
// a losing afternoon: ONE_TRADE if the worst loser is >= half the gross loss; BURST if >= half the gross loss sits in losers entered within BURST_S of another loser; else DRIP
export function classify(losers, burst = BURST_S) {
  const gross = -sum(losers.map((t) => t.pnl)); if (!(gross > 0)) return null;
  if (-Math.min(...losers.map((t) => t.pnl)) >= gross / 2) return 'ONE_TRADE';
  const s = [...losers].sort((a, b) => a.s - b.s); const near = s.filter((t, i) => (i > 0 && t.s - s[i - 1].s <= burst) || (i < s.length - 1 && s[i + 1].s - t.s <= burst));
  return -sum(near.map((t) => t.pnl)) >= gross / 2 ? 'BURST' : 'DRIP';
}
export function onePosition(rows) { const out = []; let free = -1; for (const r of [...rows].sort((a, b) => a.s - b.s)) if (r.s >= free) { out.push(r); free = r.e; } return out; }
function bootDiff(a, b, draws = DRAWS, seed = SEED) {      // day-block: resample days within each group
  let sd = seed >>> 0; const rnd = () => { sd = (Math.imul(sd, 1664525) + 1013904223) >>> 0; return sd / 4294967296; };
  const out = new Float64Array(draws);
  for (let k = 0; k < draws; k++) { let x = 0, y = 0; for (let i = 0; i < a.length; i++) x += a[Math.floor(rnd() * a.length)]; for (let i = 0; i < b.length; i++) y += b[Math.floor(rnd() * b.length)]; out[k] = x / a.length - y / b.length; }
  return [...out];
}

function tests() {
  assert.equal(tod('2026-11-12 12:00:05.123'), NOON + 5); assert.equal(dirOf(100, 90, 'X'), 1); assert.equal(dirOf(100, 110, 'X_LONG'), -1, 'geometry wins'); assert.equal(dirOf(NaN, NaN, 'PD_VAH_FADE_SHORT'), -1);
  assert.equal(family('PD_VAH_FADE_SHORT_OVERNIGHT'), 'PD_VAH_FADE'); assert.equal(family('IB_BULLISH'), 'IB'); assert.equal(family('STOP_SWEEP_LONG'), 'STOP_SWEEP');
  const ms = [...Array(20).fill(0).map((_, i) => i - 5), 100, -3, 5]; const g = goodMornings(ms); assert.equal(g[19], null); assert.equal(g[20], true); assert.equal(g[21], false, 'negative never good'); assert.equal(g[22], false, '5 is below the 70th pct of the prior 20 (about 9.3)');
  assert.equal(maxConcurrent([{ s: 0, e: 10 }, { s: 5, e: 20 }, { s: 10, e: 30 }]), 2, 'an exit at the same second frees the slot first');
  assert.equal(classify([{ s: 0, pnl: -100 }, { s: 5000, pnl: -20 }, { s: 9000, pnl: -30 }]), 'ONE_TRADE');
  assert.equal(classify([{ s: 0, pnl: -40 }, { s: 300, pnl: -40 }, { s: 9000, pnl: -30 }]), 'BURST');
  assert.equal(classify([{ s: 0, pnl: -40 }, { s: 3000, pnl: -40 }, { s: 9000, pnl: -30 }]), 'DRIP'); assert.equal(classify([{ s: 0, pnl: 5 }]), null);
  assert.deepEqual(onePosition([{ s: 0, e: 100 }, { s: 50, e: 60 }, { s: 100, e: 200 }]).map((r) => r.s), [0, 100]);
  console.log('unit tests: all pass');
}

async function loadLibrary() {
  const { rows } = await query(`SELECT id, trade_date::text d, fired_at::text fired, COALESCE(resolved_at, fired_at)::text res, setup_type, origin_status, actual_pnl::float pnl, entry_zone_low::float entry, stop_level::float stop,
      COALESCE(resolution_method, resolution) exit_kind FROM active_setups WHERE ${ROW_FILTER} AND COALESCE(is_cluster_primary, true) AND is_rth AND trade_date BETWEEN $1 AND $2`, [FROM, TO]);
  const abs = (ts) => Date.parse(`${ts.slice(0, 10)}T00:00:00Z`) / 1000 + tod(ts);   // seconds on one continuous clock (calendar date + time of day, both from the naive ET text)
  return rows.map((r) => ({ ...r, s: tod(r.fired), e: r.res.slice(0, 10) === r.fired.slice(0, 10) ? tod(r.res) : 86400, resolvedDate: r.res.slice(0, 10), as: abs(r.fired), ae: Math.max(Math.min(abs(r.res), abs(`${r.fired.slice(0, 10)} 16:00:00`)), abs(r.fired)),   // A40-1: hold capped at 16:00 of the fire date for the one-position lens
      dir: dirOf(r.entry, r.stop, r.setup_type) }));
}
async function morningMoves() {
  const { rows } = await query(`SELECT ts::date::text d, (array_agg(open::float ORDER BY ts))[1] o, (array_agg(close::float ORDER BY ts DESC))[1] c FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::date AND ts < ($2::date + 1) AND ts::time >= '09:30' AND ts::time < '12:00' GROUP BY 1`, [FROM, TO]);
  return new Map(rows.map((r) => [r.d, Math.sign(r.c - r.o)]));
}
function days(rows) {
  const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); }
  return [...by.keys()].sort().map((d) => { const t = by.get(d); const morn = t.filter((r) => r.s >= OPEN && r.s < NOON && r.resolvedDate === d && r.e <= NOON); const aft = t.filter((r) => r.s >= NOON && r.s < CLOSE);
    return { d, M: sum(morn.map((r) => r.pnl)), A: sum(aft.map((r) => r.pnl)), aft, nA: aft.length }; });
}
function decompose(label, ds, move) {
  const lose = ds.filter((x) => x.A < 0); const cls = { ONE_TRADE: 0, BURST: 0, DRIP: 0 }; const hours = {}; let withL = 0, agL = 0, withN = 0, agN = 0; const fam = new Map(), ek = new Map(); const worstShare = [], nLos = [], conc = [];
  for (const x of lose) {
    const L = x.aft.filter((t) => t.pnl < 0), gross = -sum(L.map((t) => t.pnl)); const c = classify(L); if (c) cls[c]++;
    worstShare.push(-Math.min(...L.map((t) => t.pnl)) / gross); nLos.push(L.length); conc.push(maxConcurrent(x.aft));
    for (const t of L) { const h = Math.floor(t.s / 3600); hours[h] = (hours[h] || 0) + t.pnl; fam.set(family(t.setup_type), (fam.get(family(t.setup_type)) || 0) + t.pnl); ek.set(t.exit_kind, (ek.get(t.exit_kind) || 0) + t.pnl); }
    for (const t of x.aft) { const m = move.get(x.d) || 0; if (!m || !t.dir) continue; if (t.dir === m) { withN++; if (t.pnl < 0) withL += t.pnl; } else { agN++; if (t.pnl < 0) agL += t.pnl; } }
  }
  const top = (m) => [...m.entries()].sort((a, b) => a[1] - b[1]).slice(0, 5).map(([k, v]) => `${k} ${f0(v)}`).join(', ');
  console.log(`  ${label}: losing afternoons ${lose.length} of ${ds.length} | classes ONE_TRADE ${cls.ONE_TRADE}, BURST ${cls.BURST}, DRIP ${cls.DRIP} | worst trade's share of the loss median ${lose.length ? q(worstShare, 0.5).toFixed(2) : 'n/a'} | losing trades median ${lose.length ? q(nLos, 0.5) : 'n/a'} (max ${lose.length ? Math.max(...nLos) : 'n/a'}) | most open at once median ${lose.length ? q(conc, 0.5) : 'n/a'} (max ${lose.length ? Math.max(...conc) : 'n/a'})`);
  console.log(`     losses by hour ${Object.entries(hours).map(([h, v]) => `${h}:00 ${f0(v)}`).join(', ')} | WITH the morning move ${withN} trades, losses ${f0(withL)}; AGAINST ${agN} trades, losses ${f0(agL)}`);
  console.log(`     worst families ${top(fam)} | by exit ${top(ek)}`);
}

async function library(stage) {
  const rows = await loadLibrary();
  for (const [tag, a, b] of [['W1', FROM, W1_END], ['W2', W2_FROM, TO]]) {
    const ds = days(rows.filter((r) => r.d >= a && r.d <= b));
    console.log(`${tag} ${a}..${b}: ${ds.length} RTH days, scored after warm-up ${Math.max(0, ds.length - WARM)}, rows ${rows.filter((r) => r.d >= a && r.d <= b).length}, afternoon rows ${sum(ds.map((x) => x.nA))}`);
  }
  if (stage !== 'run') return;
  const move = await morningMoves();
  for (const [tag, a, b, counted] of [['W1', FROM, W1_END, true], ['W2', W2_FROM, TO, false]]) {
    const sub = rows.filter((r) => r.d >= a && r.d <= b);
    for (const lens of ['all rows', 'one position']) {
      const keep = new Set(onePosition(sub.map((r) => ({ id: r.id, s: r.as, e: r.ae }))).map((r) => r.id));
      const ds = days(lens === 'all rows' ? sub : sub.filter((r) => keep.has(r.id)));
      const gm = goodMornings(ds.map((x) => x.M)); ds.forEach((x, i) => { x.G = gm[i]; });
      const sc = ds.filter((x) => x.G !== null), G = sc.filter((x) => x.G), N = sc.filter((x) => !x.G);
      const diff = mean(G.map((x) => x.A)) - mean(N.map((x) => x.A)); const bs = bootDiff(G.map((x) => x.A), N.map((x) => x.A)); const p = bs.filter((v) => v >= 0).length / bs.length;
      const pt = (xs) => { const t = xs.flatMap((x) => x.aft); return t.length ? sum(t.map((r) => r.pnl)) / t.length : NaN; };
      console.log(`\n${tag} ${lens}: scored days ${sc.length}, good mornings ${G.length} | afternoon dollars/day: after a good morning ${f0(mean(G.map((x) => x.A)))}, other days ${f0(mean(N.map((x) => x.A)))} | difference ${f0(diff)} [90%: ${f0(q(bs, 0.05))}, ${f0(q(bs, 0.95))}] one-sided p ${p.toFixed(3)}`);
      console.log(`   per afternoon trade ${f2(pt(G))} vs ${f2(pt(N))} | afternoon trades per day ${mean(G.map((x) => x.nA)).toFixed(1)} vs ${mean(N.map((x) => x.nA)).toFixed(1)} | morning dollars/day ${f0(mean(G.map((x) => x.M)))} vs ${f0(mean(N.map((x) => x.M)))}`);
      if (counted && lens === 'all rows') {
        const h = sc[Math.floor(sc.length / 2)].d; const half = (f) => mean(G.filter(f).map((x) => x.A)) - mean(N.filter(f).map((x) => x.A));
        const h1 = half((x) => x.d < h), h2 = half((x) => x.d >= h); const worst5 = new Set([...G].sort((x, y) => x.A - y.A).slice(0, 5).map((x) => x.d));
        const nb = mean(G.filter((x) => !worst5.has(x.d)).map((x) => x.A)) - mean(N.map((x) => x.A)); const sdv = Math.sqrt(mean(bs.map((v) => (v - mean(bs)) ** 2)));
        console.log(`   COUNTED T31: halves ${f0(h1)} / ${f0(h2)} | without the 5 worst good-morning afternoons ${f0(nb)} | MDE ${f0(2.12 * sdv)} | LEAD ${p < 0.10 && h1 < 0 && h2 < 0 && nb < 0}`);
      }
      decompose('after a good morning', G, move); decompose('other days', N, move);
    }
  }
}

async function live() {
  const abs = (ts) => Date.parse(`${ts.slice(0, 10)}T00:00:00Z`) / 1000 + tod(ts);
  const { rows } = await query(LIVE_FILLS_SQL); const tr = rows.map((r) => ({ ...r, net: tradeDollars(r.side, r.entry_px, r.exit_px), s: tod(r.entry_at), dir: r.side === 'BUY' ? 1 : -1, pnl: tradeDollars(r.side, r.entry_px, r.exit_px), as: abs(r.entry_at), ae: Math.max(abs(r.exit_at || r.entry_at), abs(r.entry_at)) }));   // A40-1 concurrency from fill times
  console.log(`\nLIVE ACCOUNT (Sim1 broker fills, descriptive only): ${tr.length} trades on ${new Set(tr.map((t) => t.d)).size} days`);
  const by = new Map(); for (const t of tr) { if (!by.has(t.d)) by.set(t.d, []); by.get(t.d).push(t); }
  const cls = { ONE_TRADE: 0, BURST: 0, DRIP: 0 }, post = { ONE_TRADE: 0, BURST: 0, DRIP: 0 };
  for (const [d, t] of [...by.entries()].sort()) {
    const ovn = t.filter((x) => x.s < OPEN || x.s >= CLOSE), mor = t.filter((x) => x.s >= OPEN && x.s < NOON), aft = t.filter((x) => x.s >= NOON && x.s < CLOSE);
    let bal = 0, peak = 0, peakAt = -1; t.forEach((x, i) => { bal += x.net; if (bal > peak) { peak = bal; peakAt = i; } });
    const after = t.slice(peakAt + 1), L = after.filter((x) => x.net < 0), c = L.length ? classify(L) : null; if (c) post[c]++;
    const La = aft.filter((x) => x.net < 0), ca = La.length && sum(aft.map((x) => x.net)) < 0 ? classify(La) : null; if (ca) cls[ca]++;
    console.log(`  ${d}: overnight ${f0(sum(ovn.map((x) => x.net)))} (${ovn.length}) | morning ${f0(sum(mor.map((x) => x.net)))} (${mor.length}) | afternoon ${f0(sum(aft.map((x) => x.net)))} (${aft.length}) | peak ${f0(peak)} close ${f0(bal)} given back ${f0(peak - bal)} over ${after.length} trades | most open at once: day ${maxConcurrent(t.map((x) => ({ s: x.as, e: x.ae })))}, after the peak ${after.length ? maxConcurrent(after.map((x) => ({ s: x.as, e: x.ae }))) : 0}${c ? ` [${c}; worst ${f0(Math.min(...L.map((x) => x.net)))} ${L.find((x) => x.net === Math.min(...L.map((y) => y.net))).setup_type}]` : ''}`);
  }
  console.log(`  losing afternoons by class: ${JSON.stringify(cls)} | give-back after the day's peak by class: ${JSON.stringify(post)}`);
  const fam = new Map(); for (const t of tr.filter((x) => x.s >= NOON && x.s < CLOSE)) fam.set(family(t.setup_type), (fam.get(family(t.setup_type)) || [0, 0]).map((v, i) => v + (i ? 1 : t.net)));
  console.log(`  afternoon by family (dollars, trades): ${[...fam.entries()].sort((a, b) => a[1][0] - b[1][0]).map(([k, v]) => `${k} ${f0(v[0])} (${v[1]})`).join(', ')}`);
}

async function main() {
  const stage = process.argv[2] || 'test'; tests(); if (stage === 'test') return;
  if (stage === 'run') {
    const { logLook } = await import('../lib/look_ledger.mjs');
    const id = await logLook({ family: 'giveback_afternoon_20261112', dataWindow: `${FROM}..${TO}+live`, kind: 'EXPLORE', tests: 0, label: 'A40-1 rerun: one-position lens fix + live concurrency (T31 unchanged, 0 new tests)', script: 'scripts/fable_review_20261112/afternoon_giveback.mjs', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A40', claimSlug: 'fable_afternoon_giveback_20261112', ref: 'giveback_afternoon_20261112_run2', notes: { amendment: 'A40-1', rerun_of: 'giveback_afternoon_20261112_run1', counted_test_unchanged: true } });
    console.log(`look logged: ${id ?? 'already logged (ref exists)'}`);
  }
  await library(stage); if (stage === 'run') await live();
}
main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
