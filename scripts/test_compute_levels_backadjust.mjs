// Test: scripts/compute_levels.js (back-adjusted to the target date's contract; swapped in 2026-12-14) against the pre-swap version (old, commit 26d4f7f7), both run as `--dry` children
// (nothing is written to level_prices; the only DB write either can make is the existing self-heal of a MISSING developing_value_log row, none expected here).
// Read-only otherwise. Usage: node scripts/test_compute_levels_backadjust.mjs [--quick]   (--quick = 6 normal dates instead of 30)
//   a  non-roll dates: levels whose source window holds only the target contract are EXACTLY equal old vs new; the long-window ones (PM, 3M, PY ... which always
//      span a stitch) may differ only by a shift bounded by the offsets inside their window (this is the one deliberate departure from "identical everywhere")
//   b  roll day 2026-12-14: PD_HIGH/LOW/CLOSE = 12-11 Z26 values + offset; PW_HIGH/LOW = last week's Z26 values + offset (offset re-derived here independently)
//   c  Sep 2026 roll (first day after the U26->Z26 stitch): old vs new PD levels printed, PD shifted by that pair's offset
//   d  offsets of the last 6 stitches with common-minute counts
//   e  a target date before any data, and a pair with no data: no crash, logged fallback
import { spawn } from 'child_process';
import { query } from '../server/db.js';
import { makeBackAdjuster, TICK } from './lib/nqBackAdjust.mjs';

// 2026-12-14 swap: the back-adjusted script IS scripts/compute_levels.js now; the 'old' side is the pre-swap version pinned at commit 26d4f7f7,
// written to a temp file beside it (its relative imports must resolve) and deleted on exit.
import { execSync as _exec } from 'node:child_process';
import _fs from 'node:fs';
const OLD_SCRIPT = 'scripts/_compute_levels_pre_backadjust_tmp.js';
_fs.writeFileSync(OLD_SCRIPT, _exec('git show 26d4f7f7:scripts/compute_levels.js', { encoding: 'utf8', maxBuffer: 1 << 24 }));
process.on('exit', () => { try { _fs.unlinkSync(OLD_SCRIPT); } catch { /* gone */ } });
const QUICK = process.argv.includes('--quick');
const quiet = () => {};
const adjuster = makeBackAdjuster(query, { log: quiet });
let fails = 0;
const check = (ok, msg) => { if (!ok) fails++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`); };
const dayShift = (d, n) => { const x = new Date(d + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };

function runLevels(script, date) {
  return new Promise((resolve) => {
    const p = spawn('node', [script, date, '--dry'], { cwd: new URL('..', import.meta.url).pathname });
    let out = '', err = '';
    p.stdout.on('data', d => out += d); p.stderr.on('data', d => err += d);
    p.on('close', code => {
      const levels = new Map();
      for (const line of out.split('\n')) { const m = line.match(/^ {2}(\S+)\s+(-?[\d.]+)\s+\[(\w+)\]/); if (m) levels.set(m[1], +m[2]); }
      resolve({ code, levels, out, err });
    });
  });
}
async function pool(items, n, fn) { const res = []; let i = 0; await Promise.all(Array.from({ length: n }, async () => { while (i < items.length) { const k = i++; res[k] = await fn(items[k]); } })); return res; }

// look-back (calendar days) of the bars each level family reads, for the "does its window hold only the target contract" test
const LOOKBACK = (n) => /^(PW_|WPP|WR|WS)/.test(n) ? 16 : /^(PM_|MPP|MR|MS)/.test(n) ? 65 : /^3M_/.test(n) ? 100 : /^PY_/.test(n) ? 800
  : n === '10D_IB_MID' ? 20 : n === '5D_OR_MID' ? 10 : /^(MONTHLY_)/.test(n) ? 32 : /^WEEKLY_/.test(n) ? 9 : 6;
const FWD = (n) => /^(WEEKLY_OPEN|PW_|WPP|WR|WS)/.test(n) ? 7 : 0;

await adjuster.loadCalendar();
const cal = adjuster.contracts;
const stitchDates = cal.slice(1).map(c => c.first);
const tradeDates = (await query(`SELECT DISTINCT ts::date::text d FROM price_bars_primary WHERE symbol='NQ' AND ts >= '2026-01-05' AND ts < '2026-12-12' AND EXTRACT(hour FROM ts)=10 AND EXTRACT(dow FROM ts) BETWEEN 1 AND 5 ORDER BY 1`)).rows.map(r => r.d);
const tradeAll = tradeDates;
const farFromStitch = tradeAll.filter(d => stitchDates.every(s => !(d >= dayShift(s, -2) && d <= dayShift(s, 12)))); // >8 trade dates after, and not just before one either
const want = QUICK ? 6 : 30, step = Math.max(1, Math.floor(farFromStitch.length / want));
const testDates = farFromStitch.filter((_, i) => i % step === 0).slice(0, want);

console.log(`=== a. non-roll days: ${testDates.length} dates (${testDates[0]} .. ${testDates[testDates.length - 1]}), none within 8 trade dates after a stitch ===`);
let exactN = 0, exactBad = 0, shiftedN = 0, shiftedBad = 0, worstShift = 0;
const shiftedByLevel = {};
await pool(testDates, 3, async (d) => {
  const [o, n] = await Promise.all([runLevels(OLD_SCRIPT, d), runLevels('scripts/compute_levels.js', d)]);
  if (o.code !== 0 || n.code !== 0) { check(false, `${d}: child exit codes old ${o.code} new ${n.code} ${n.err.slice(0, 200)}`); return; }
  const same = [...o.levels.keys()].every(k => n.levels.has(k)) && o.levels.size === n.levels.size;
  if (!same) check(false, `${d}: level name sets differ (old ${o.levels.size}, new ${n.levels.size})`);
  const adjd = await adjuster.forDate(d);
  for (const [name, ov] of o.levels) {
    const nv = n.levels.get(name); if (nv == null) continue;
    const lo = dayShift(d, -LOOKBACK(name)), hi = dayShift(d, FWD(name));
    const contractsInWindow = new Set(cal.filter(c => c.last >= lo && c.first <= hi).map(c => c.contract));
    contractsInWindow.delete(adjd.target);
    const offs = [...contractsInWindow].map(c => adjd.offsets.get(c) || 0);
    const diff = nv - ov;
    if (!offs.some(x => x !== 0)) { exactN++; if (Math.abs(diff) > 1e-9) { exactBad++; console.log(`  EXACT-BREAK ${d} ${name} old ${ov} new ${nv}`); } }
    else {
      shiftedN++; // a floor pivot is a combination of H, L, C each shifted by up to the window's largest offset (R2 = PP + (H-L), S1 = 2PP - H ...): up to 3x for those, 1x for plain price levels
      const lim = Math.max(...offs.map(Math.abs)) * (/^(MPP|MR|MS|WPP|WR|WS)/.test(name) ? 3 : 1) + 1e-6;
      (shiftedByLevel[name] ||= []).push(diff);
      worstShift = Math.max(worstShift, Math.abs(diff));
      // a value-area level is a statistic of the whole volume distribution: a window that mixed bases made the OLD profile smeared (PY_VAH 23870 vs PY_VAL 17140),
      // so the shift is not bounded by the offsets; only the new profile's own ordering VAL <= POC <= VAH is checked for those
      const isVa = /_(VAH|VAL|POC)$/.test(name);
      if (isVa) { const pre = name.replace(/_(VAH|VAL|POC)$/, ''); const g = (k) => n.levels.get(`${pre}_${k}`); if (!(g('VAL') <= g('POC') && g('POC') <= g('VAH'))) { shiftedBad++; console.log(`  VA-ORDER-BROKEN ${d} ${pre}`); } }
      else if (Math.abs(diff) > lim) { shiftedBad++; console.log(`  SHIFT-OUT-OF-BOUNDS ${d} ${name} old ${ov} new ${nv} (limit ${lim})`); }
    }
  }
  console.log(`  ${d} done: ${o.levels.size} levels old, ${n.levels.size} new`);
});
check(exactN > 0 && exactBad === 0, `levels with a single-contract window identical old vs new: ${exactN - exactBad}/${exactN}`);
check(shiftedBad === 0, `long-window levels shifted within their window's offsets (VA/POC: new profile ordered VAL<=POC<=VAH): ${shiftedN - shiftedBad}/${shiftedN} (largest shift ${worstShift.toFixed(2)})`);
for (const [k, v] of Object.entries(shiftedByLevel)) console.log(`    ${k.padEnd(12)} dates shifted ${String(v.length).padStart(2)}  median shift ${[...v].sort((a, b) => a - b)[Math.floor(v.length / 2)].toFixed(2)}`);

// ── b. roll day 2026-12-14 ───────────────────────────────────────────────
console.log('\n=== b. roll day 2026-12-14 (target NQH27) ===');
{
  // offset re-derived here with its own SQL (all-minute close diff, last 5 dates with both contracts, median, tick-rounded)
  const r = await query(`WITH a AS (SELECT date_trunc('minute',ts) m, (array_agg(close ORDER BY ts DESC))[1] c FROM price_bars WHERE symbol='NQ' AND contract='NQZ26' AND ts >= '2026-11-01' AND ts < '2026-12-14' GROUP BY 1),
    b AS (SELECT date_trunc('minute',ts) m, (array_agg(close ORDER BY ts DESC))[1] c FROM price_bars WHERE symbol='NQ' AND contract='NQH27' AND ts >= '2026-11-01' AND ts < '2026-12-14' GROUP BY 1)
    SELECT a.m::date::text d, (b.c - a.c)::float x FROM a JOIN b ON a.m=b.m`);
  const byD = {}; for (const x of r.rows) (byD[x.d] ||= []).push(x.x);
  const ds = Object.keys(byD).sort(); const cnt = ds.map(d => byD[d].length).sort((a, b) => a - b); const fl = cnt[Math.floor(cnt.length / 2)] / 2;
  const use = ds.filter(d => byD[d].length >= fl).slice(-5); const all = use.flatMap(d => byD[d]).sort((a, b) => a - b);
  const med = all.length % 2 ? all[(all.length - 1) / 2] : (all[all.length / 2 - 1] + all[all.length / 2]) / 2; const off = Math.round(med / TICK) * TICK;
  const mine = await adjuster.forDate('2026-12-14');
  console.log(`  independent Z26->H27 offset ${off} (median ${med}, ${all.length} common minutes on ${use.join(',')}); adjuster ${mine.offsets.get('NQZ26')}; the brief's all-minutes figure was 277.25`);
  check(mine.offsets.get('NQZ26') === off, 'adjuster offset equals the independently derived one');
  const dv = (await query(`SELECT session_high::float h, session_low::float l, session_close::float c FROM developing_value_log WHERE trade_date='2026-12-11'`)).rows[0];
  const wk = (await query(`SELECT MAX(high)::float h, MIN(low)::float l FROM price_bars_primary WHERE symbol='NQ' AND ts::date BETWEEN '2026-12-07' AND '2026-12-11' AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959`)).rows[0];
  const [o, n] = await Promise.all([runLevels(OLD_SCRIPT, '2026-12-14'), runLevels('scripts/compute_levels.js', '2026-12-14')]);
  const t = (nm, got, exp) => check(Math.abs(got - exp) < 1e-9, `${nm}: new ${got} = old-basis ${exp - off} + offset ${off}  (old code printed ${o.levels.get(nm)})`);
  t('PD_HIGH', n.levels.get('PD_HIGH'), dv.h + off); t('PD_LOW', n.levels.get('PD_LOW'), dv.l + off); t('PD_CLOSE', n.levels.get('PD_CLOSE'), dv.c + off);
  t('PW_HIGH', n.levels.get('PW_HIGH'), wk.h + off); t('PW_LOW', n.levels.get('PW_LOW'), wk.l + off);
  check(o.levels.get('PD_HIGH') === dv.h, 'old code printed the raw Z26 value (confirms the problem existed)');
  check(n.levels.get('ONH') === o.levels.get('ONH'), `ONH unchanged (${n.levels.get('ONH')}: the high is an H27 bar); ONL old ${o.levels.get('ONL')} new ${n.levels.get('ONL')} (Sunday-evening Z26 bars shifted)`);
}

// ── c. Sep 2026 roll ─────────────────────────────────────────────────────
console.log('\n=== c. past roll: first days after the 2026-09-14 U26->Z26 stitch ===');
for (const d of ['2026-09-14', '2026-09-15']) {
  const [o, n] = await Promise.all([runLevels(OLD_SCRIPT, d), runLevels('scripts/compute_levels.js', d)]);
  const a = await adjuster.forDate(d);
  console.log(`  ${d} target ${a.target}; U26 offset ${a.offsets.get('NQU26')}`);
  for (const k of ['PD_HIGH', 'PD_LOW', 'PD_CLOSE', 'PD_VAH', 'PD_POC', 'FLOOR_PIVOT', 'PW_HIGH', 'PW_LOW', 'ONL']) console.log(`    ${k.padEnd(12)} old ${String(o.levels.get(k)).padStart(10)}  new ${String(n.levels.get(k)).padStart(10)}  diff ${(n.levels.get(k) - o.levels.get(k)).toFixed(2)}`);
  if (d === '2026-09-14') {
    const u = a.offsets.get('NQU26');
    for (const k of ['PD_HIGH', 'PD_LOW', 'PD_CLOSE', 'PD_VAH', 'PD_VAL', 'PD_POC']) check(Math.abs(n.levels.get(k) - o.levels.get(k) - u) < 1e-9, `${d} ${k} shifted by exactly the U26->Z26 offset ${u}`);
  }
}

// ── d. offsets of the last 6 stitches ────────────────────────────────────
console.log('\n=== d. offsets, last 6 stitches ===');
{
  const a = await adjuster.forDate('2026-12-14');
  for (const p of a.pairs.slice(-6)) console.log(`  ${p.pair.padEnd(12)} stitch ~${p.stitchDate}  offset ${String(p.offset).padStart(7)}  via ${p.method.padEnd(14)} raw ${p.raw}  common minutes ${p.n}${p.se != null ? `  SE ${p.se.toFixed(3)}` : ''}${p.dates ? `  dates ${p.dates.join(',')}` : ''}${p.badDates ? '  [bad-date window]' : ''}`);
  check(a.pairs.slice(-6).length === 6, 'six stitches reported');
}

// ── e. no data / no pair ─────────────────────────────────────────────────
console.log('\n=== e. fallbacks do not crash ===');
{
  const logs = []; const adj2 = makeBackAdjuster(query, { log: (m) => logs.push(m) });
  const early = await adj2.forDate('2020-01-01');
  check(early.target === null && early.offsets.size === 0, 'target date before any calendar data: no target, no offsets');
  check(adj2.sourceSql(early.offsets) === 'price_bars_primary', '... and the SQL source stays the bare view');
  const bogus = await adj2.pairOffset('NQXX9', 'NQYY9', '2026-01-01');
  check(bogus.offset === 0 && bogus.method === 'ASSUMED_ZERO', 'a pair with no bars at all: ASSUMED_ZERO');
  console.log('  logged:', logs.map(l => l.trim()).join(' | '));
  const c = await runLevels('scripts/compute_levels.js', '2020-01-01');
  check(c.code === 0, `CLI run for 2020-01-01 exits 0 (${c.levels.size} levels; "${(c.out.match(/\[back-adjust\] WARNING[^\n]*/) || [''])[0].trim()}")`);
}
// ── f. review fixes ──────────────────────────────────────────────────────
console.log('\n=== f. review fixes: degrade not abort, non-finite guard, bad-window pairs ===');
{
  // f1 forced DB error inside the adjuster: the level run still produces levels, on the OLD basis (equal to the old code's output)
  const env = { ...process.env, BACKADJUST_FORCE_ERROR: '1' };
  const run = (script, d, e) => new Promise((res) => { const p = spawn('node', [script, d, '--dry'], { cwd: new URL('..', import.meta.url).pathname, env: e }); let out = ''; p.stdout.on('data', x => out += x); p.on('close', code => { const m = new Map(); for (const l of out.split('\n')) { const k = l.match(/^ {2}(\S+)\s+(-?[\d.]+)\s+\[(\w+)\]/); if (k) m.set(k[1], +k[2]); } res({ code, m, out }); }); });
  const [o, n] = await Promise.all([run(OLD_SCRIPT, '2026-12-14', process.env), run('scripts/compute_levels.js', '2026-12-14', env)]);
  const same = o.m.size > 0 && o.m.size === n.m.size && [...o.m].every(([k, v]) => n.m.get(k) === v);
  check(n.code === 0 && same, `forced DB error: exit ${n.code}, ${n.m.size} levels written-to-stdout, identical to the OLD code's ${o.m.size} (old basis); log: "${(n.out.match(/\[back-adjust\] WARNING[^\n]*/) || [''])[0].trim().slice(0, 140)}"`);
  // f2 NaN step fallback -> 0 (fake query: no common minutes anywhere, a labelled stitch whose open is NaN)
  const fake = async (sql) => {
    if (/FROM price_bars_primary WHERE symbol = \$1/.test(sql)) return { rows: [
      { t: '2026-01-01 00:00:00', k: 'NQA', o: 1, h: 1, l: 1, c: 1 }, { t: '2026-01-01 00:01:00', k: 'NQB', o: NaN, h: 1, l: 1, c: 1 }] };
    return { rows: [] };
  };
  const logs2 = []; const a2 = makeBackAdjuster(fake, { log: (m) => logs2.push(m) });
  const nan = await a2.pairOffset('NQA', 'NQB', '2026-01-01');
  check(nan.offset === 0 && nan.method === 'ASSUMED_ZERO' && Number.isFinite(nan.offset), `NaN stitch step -> offset 0 ASSUMED_ZERO (log: ${logs2.filter(l => /WARNING/.test(l)).map(l => l.trim().slice(0, 90)).join(' | ')})`);
  check(!/NaN/.test(a2.sourceSql(new Map([['NQA', NaN], ['NQB', 5]]))), 'sourceSql never emits NaN');
  // f3 M25>U25 (pre window is the mislabel defect, offset 0) and U25>Z25, for a 2026 target and for a live run dated inside the post-stitch window
  const a3 = makeBackAdjuster(query, { log: quiet });
  await a3.loadCalendar();
  const mu = await a3.pairOffset('NQM25', 'NQU25', '2025-06-16', '2026-12-14');
  console.log(`  NQM25>NQU25 for a 2026 target: ${mu.offset} via ${mu.method} dates ${(mu.dates || []).join(',')} (n=${mu.n}, SE ${mu.se?.toFixed?.(3)})`);
  check(mu.method === 'COMMON_MIN_AFTER' && mu.offset >= 210 && mu.offset <= 230, 'M25>U25 lands in the post-stitch window, about +220');
  const muEarly = await a3.pairOffset('NQM25', 'NQU25', '2025-06-16', '2025-06-17');
  console.log(`  NQM25>NQU25 for a target 2025-06-17 (inside the post window): ${muEarly.offset} via ${muEarly.method}`);
  check(muEarly.method === 'STITCH_STEP', 'a target dated inside the post-stitch window falls to the stitch step, not future data');
  const uz = await a3.pairOffset('NQU25', 'NQZ25', '2025-09-20', '2026-12-14');
  console.log(`  NQU25>NQZ25 for a 2026 target: ${uz.offset} via ${uz.method}${uz.hole_min ? ` (hole ${uz.hole_min} min)` : ''}`);
  check(Number.isFinite(uz.offset), 'U25>Z25 finite');
}
console.log(`\n${fails ? `FAILED: ${fails} check(s)` : 'ALL CHECKS PASSED'}`);
process.exit(fails ? 1 : 0);
