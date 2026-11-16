// SWING10 FORWARD READ (register row 119, docs/SWING10_REGIME_PREREG_20261115.md Amendment A7). Reads swing10_fade_tags (frozen, append-only labels) joined with the fires' recorded pnl for forward opening-hour
// fires (is_forward, open_window; from 2026-11-16). COUNTS ONLY until a checkpoint (40 or 100 forward opening-hour trading days with a resolved fire); at a checkpoint it logs ONE look and reads once.
// Day 40 = FUTILITY ONLY (no efficacy alpha spent): STOP if beta <= 0 or the day-block 95% CI upper bound < 10 dollars, else CONTINUE. Day 100 = final: PASS only if beta >= 5, CI above 0, p < 0.05,
// top-5 DAY share <= 0.5, behind-wall placebo below beta with a CI that includes 0, and the tight arm's mean pnl > 0 (pnl is net of the 2 dollar commission). Model: A5 without the setup-type dummies (Hydrogen High
// review: 16 parameters give the same answer, 161 overfit at small N). Usage: ulimit -v 6000000; node scripts/swing10_forward_read.mjs [--rehearse-from=YYYY-MM-DD] (rehearsal = historical rows, no look, never a verdict)
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { mean, f2 } from './lib/swing10Features.mjs';
import { model, top5Days, CATS } from './lib/regressionOls.mjs';
const CHECK = [40, 100], FROM = '2026-11-16', reh = (process.argv.find((a) => a.startsWith('--rehearse-from=')) || '').split('=')[1] || null;
const rows = (await query(`SELECT t.setup_id, t.trade_date::text d, t.fired_at::text fa, t.setup_type, t.origin_status, t.tight, t.tight_behind, t.in_pd, t.in_on, t.lv_t, t.imp_t, t.atr15_t, a.actual_pnl::float pnl
  FROM swing10_fade_tags t JOIN active_setups a ON a.id = t.setup_id WHERE t.open_window AND a.actual_pnl IS NOT NULL AND t.trade_date >= $1::date AND ${reh ? 'TRUE' : 't.is_forward'} ORDER BY t.fired_at`, [reh || FROM])).rows
  .map((r) => ({ d: r.d, pnl: r.pnl, m: +r.fa.slice(11, 13) * 60 + +r.fa.slice(14, 16), tight: r.tight, tightB: r.tight_behind, inPd: r.in_pd, inOn: r.in_on, lvT: r.lv_t, impT: r.imp_t, aT: r.atr15_t, origin_status: r.origin_status, setup_type: r.setup_type }));
const days = new Set(rows.map((r) => r.d)).size, next = CHECK.find((c) => days < c);
console.log(`swing10 forward tags: ${rows.length} resolved opening-hour fades on ${days} trading days (tight ${rows.filter((r) => r.tight).length}, wide ${rows.filter((r) => !r.tight).length}); next checkpoint ${next ?? 'none left'} days${reh ? `  [REHEARSAL from ${reh}: no look logged, not a verdict]` : ''}`);
if (!reh) {   // counts for the research board (public/forward_shadow_counts.json, same file as the Gemini forward logs)
  const fs = await import('node:fs'), f = new URL('../public/forward_shadow_counts.json', import.meta.url); let o = {}; try { o = JSON.parse(fs.readFileSync(f, 'utf8')); } catch { o = {}; }
  o.swing10Tag = { days, fires: rows.length, tight: rows.filter((r) => r.tight).length, checkpoints: CHECK, since: FROM, updated: new Date().toISOString() }; fs.writeFileSync(f, JSON.stringify(o, null, 1)); }
const cp = reh ? 100 : [...CHECK].reverse().find((c) => days >= c);
if (!cp) process.exit(0);
const ref = `swing10_forward_read_${cp}`;
if (!reh) {
  const done = (await query(`SELECT 1 FROM research_looks WHERE ref = $1 LIMIT 1`, [ref])).rows.length;
  if (done) { console.log(`checkpoint ${cp} was already read (look ref ${ref}); each checkpoint is read once, no re-reads.`); process.exit(0); }
  console.log('look logged:', await logLook({ family: 'swing10_forward_20261115', dataWindow: `forward tags ${FROM}..today (${days} days)`, kind: 'FORWARD', tests: 1, label: `Swing10 forward read at ${cp} days`, script: 'scripts/swing10_forward_read.mjs', prereg: 'docs/SWING10_REGIME_PREREG_20261115.md#A7', ref }));
}
const cats = CATS(false), M = model(rows, 'tight', false), P = model(rows, 'tightB', false), top5 = top5Days(rows), tightMean = mean(rows.filter((r) => r.tight).map((r) => r.pnl));
console.log(`beta(tight) ${f2(M.beta)}  day-block CI [${f2(M.lo)}, ${f2(M.hi)}]  p ${M.p.toFixed(4)}   placebo ${f2(P.beta)} CI [${f2(P.lo)}, ${f2(P.hi)}]   top-5 DAY share ${f2(top5)}   tight arm mean ${f2(tightMean)}  (${M.params} parameters: ${cats.join(', ')})`);
if (reh) { console.log('REHEARSAL ONLY: the mechanics ran on historical tags; the real verdict waits for forward days.'); process.exit(0); }
const verdict = cp >= 100
  ? (M.beta >= 5 && M.lo > 0 && M.p < 0.05 && top5 <= 0.5 && P.beta < M.beta && P.lo <= 0 && P.hi >= 0 && tightMean > 0 ? 'PASS' : 'FAIL (no further swing10 engineering; parked, co-025)')
  : (M.beta <= 0 || M.hi < 10 ? 'STOP (futility)' : 'CONTINUE to 100 days (this interim is a futility check only, never a pass)');
console.log(`VERDICT at ${cp} days: ${verdict}`);
process.exit(0);
