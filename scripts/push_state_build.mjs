// Builds the push-v1 state for one chain and prints the OUTCOME-BLIND prevalence / coverage / correlation report (docs/PUSH_STATE_GATE_DESIGN_20261116.md F6 steps 2-3 and A2.1 item 7).
// Usage: ulimit -v 6000000; node scripts/push_state_build.mjs forward|explore   (writes scratch/push_state_v1/<chain>.events.tsv with valid events only). Reads NO outcome: fire coverage uses fired_at and is_rth only.
import fs from 'node:fs';
import { query } from '../server/db.js';
import { buildChain } from './lib/pushStateChain.mjs';
import { loadBars, epochMin } from './lib/swing10Features.mjs';
import { FEATS, VERSION } from './lib/pushStateV1.mjs';
const chain = process.argv[2]; if (!['forward', 'explore'].includes(chain)) { console.error('usage: forward|explore'); process.exit(1); }
const ROOT = new URL('..', import.meta.url).pathname, DIR = chain === 'forward' ? ROOT + 'scratch/volbars500_forward_20261116/' : ROOT + 'scratch/volbars500_full_20261028/';
const dates = fs.readdirSync(DIR).filter((f) => f.endsWith('.bars.tsv')).map((f) => f.slice(0, 10)).sort().filter((d) => (chain === 'forward' ? d >= '2026-06-15' && d <= '2026-11-13' : d >= '2023-03-07' && d <= '2025-05-16'));
const cal = JSON.parse(fs.readFileSync(ROOT + 'scratch/contract_by_date_20261020.json', 'utf8'));
const D = await loadBars(chain === 'forward' ? ['2026-06-15', '2026-11-14'] : ['2023-02-01', '2025-05-17']);
console.log(`${VERSION} ${chain}: ${dates.length} session files ${dates[0]}..${dates[dates.length - 1]}, 1-minute bars for the walls ${D.T.length}`);
const S = buildChain({ dir: DIR, dates, cal, D });
fs.mkdirSync(ROOT + 'scratch/push_state_v1', { recursive: true });
const out = fs.createWriteStream(ROOT + `scratch/push_state_v1/${chain}.events.tsv`); out.write(['d', 'kind', 'en', 'm', 'n', 'state', 'reason', 'score', 'A', 'B', 'C', ...FEATS].join('\t') + '\n');
const r4 = (x) => (Number.isFinite(x) ? x.toFixed(4) : '');
const tally = {}; const inc = (k, f) => { tally[k] = tally[k] || {}; tally[k][f] = (tally[k][f] || 0) + 1; };
for (const kind of ['GLOBEX', 'RTH']) for (const ses of S[kind]) for (const e of ses.ev) {
  inc(kind, 'events'); if (!e.valid) { inc(kind, e.reason); continue; } inc(kind, 'valid'); if (e.reason === 'WARMUP') inc(kind, 'WARMUP'); else { inc(kind, 'warm'); inc(kind, e.state === 'NONE' ? e.reason : e.state); }
  out.write([ses.key, kind, e.en.toFixed(1), e.m.toFixed(2), e.n, e.state, e.reason || '', r4(e.score), r4(e.A), r4(e.B), r4(e.C), ...Array.from(e.raw, r4)].join('\t') + '\n'); }
await new Promise((r) => out.end(r));
console.log('\n=== PREVALENCE (events = every complete 500V bar close of the session kind) ===');
for (const kind of ['GLOBEX', 'RTH']) { const t = tally[kind], w = t.warm || 0, pc = (x) => (100 * (x || 0) / Math.max(w, 1)).toFixed(1) + '%'; console.log(`${kind}: events ${t.events}, valid windows ${t.valid} (THIN ${t.THIN || 0}, ZERO_MOVE ${t.ZERO_MOVE || 0}), WARMUP ${t.WARMUP || 0}, warm ${w}: UP_STRONG ${t.UP_STRONG || 0} (${pc(t.UP_STRONG)}), DOWN_STRONG ${t.DOWN_STRONG || 0} (${pc(t.DOWN_STRONG)}), WEAK ${t.WEAK || 0} (${pc(t.WEAK)}), AXIS_DISAGREE ${t.AXIS_DISAGREE || 0} (${pc(t.AXIS_DISAGREE)}), ZERO_SCORE ${t.ZERO_SCORE || 0}`); }
console.log('\nSTRONG share of warm bars by hour of day (ET, event close):');
for (const kind of ['RTH', 'GLOBEX']) { const h = {}; for (const ses of S[kind]) for (const e of ses.ev) { if (!e.valid || e.reason === 'WARMUP') continue; const hr = Math.floor((((64800 + e.en) % 86400)) / 3600); h[hr] = h[hr] || [0, 0]; h[hr][0]++; if (e.state !== 'NONE') h[hr][1]++; } console.log(`  ${kind}: ` + Object.keys(h).sort((a, b) => a - b).map((k) => `${String(k).padStart(2, '0')}h ${(100 * h[k][1] / h[k][0]).toFixed(0)}% (${h[k][0]})`).join('  ')); }
for (const kind of ['RTH', 'GLOBEX']) { const dec = Array(10).fill(0); let n = 0; for (const ses of S[kind]) for (const e of ses.ev) if (Number.isFinite(e.rank)) { dec[Math.min(9, Math.floor(e.rank * 10))]++; n++; } console.log(`|Score| midrank deciles ${kind} (uniform would be 10% each; STRONG is the top 3.33 deciles): ` + dec.map((x) => (100 * x / n).toFixed(1)).join(' ')); }
// first valid state per kind (warmup length)
for (const kind of ['RTH', 'GLOBEX']) { const first = S[kind].find((s) => s.ev.some((e) => e.valid && e.reason !== 'WARMUP')); console.log(`first session with a warm state, ${kind}: ${first ? first.key : 'none'} (session ${first ? S[kind].indexOf(first) + 1 : '-'} of ${S[kind].length})`); }
// correlation matrix of the raw features on warm valid events (Spearman on a 1-in-5 sample), A2.1 7c
{ const rows = []; let c = 0; for (const kind of ['RTH', 'GLOBEX']) for (const ses of S[kind]) for (const e of ses.ev) if (e.valid && e.reason !== 'WARMUP' && (c++ % 5 === 0)) rows.push(e.std);
  const rank = (a) => { const o = a.map((v, i) => [v, i]).sort((x, y) => x[0] - y[0]), r = Array(a.length); o.forEach(([, i], k) => { r[i] = k; }); return r; };
  const cols = FEATS.map((_, k) => rows.map((r) => (Number.isFinite(r[k]) ? r[k] : NaN))), rho = (a, b) => { const idx = a.map((_, i) => i).filter((i) => Number.isFinite(a[i]) && Number.isFinite(b[i])), ra = rank(idx.map((i) => a[i])), rb = rank(idx.map((i) => b[i])), n = idx.length, mx = (n - 1) / 2; let sxy = 0, sxx = 0, syy = 0; for (let i = 0; i < n; i++) { sxy += (ra[i] - mx) * (rb[i] - mx); sxx += (ra[i] - mx) ** 2; syy += (rb[i] - mx) ** 2; } return sxy / Math.sqrt(sxx * syy); };
  console.log(`\nSpearman correlation of the STANDARDISED features (${rows.length} warm events, 1 in 5):\n       ` + FEATS.map((f) => f.padStart(6)).join(''));
  const big = []; for (let a = 0; a < 9; a++) { const line = []; for (let b = 0; b < 9; b++) { const r = a === b ? 1 : rho(cols[a], cols[b]); line.push(r.toFixed(2).padStart(6)); if (b > a && Math.abs(r) > 0.85) big.push(`${FEATS[a]}-${FEATS[b]} ${r.toFixed(2)}`); } console.log(`  ${FEATS[a].padEnd(4)} ${line.join('')}`); }
  console.log(`pairs with |rho| > 0.85: ${big.length ? big.join(', ') : 'none'}`); }
// fire coverage (forward chain only): share of Read 1 fires with a valid, warm state at the fire minute, by reason; the fire time and is_rth only, no outcome column is selected
if (chain === 'forward') {
  const fires = (await query(`SELECT trade_date::text d, to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS') f, is_rth FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15' AND trade_date <= '2026-11-13' AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00')`)).rows;
  const idx = { RTH: new Map(S.RTH.map((s) => [s.key, s])), GLOBEX: new Map(S.GLOBEX.map((s) => [s.key, s])) }, cov = { RTH: {}, GLOBEX: {} };
  const prevDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); };
  for (const f of fires) { const kind = f.is_rth ? 'RTH' : 'GLOBEX', hh = +f.f.slice(11, 13), cmeDate = hh >= 18 ? (() => { const t = new Date(f.f.slice(0, 10) + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() + 1); return t.toISOString().slice(0, 10); })() : f.f.slice(0, 10);
    const ses = idx[kind].get(cmeDate); let key = 'NO_SESSION_FILE'; if (ses) { const sec = (epochMin(f.f.slice(0, 16)) - epochMin(prevDay(cmeDate) + ' 18:00')) * 60 + +f.f.slice(17, 19) - 60; let pick = null; for (const e of ses.ev) { if (e.en <= sec) pick = e; else break; } key = !pick ? 'NO_BAR' : (!pick.valid ? pick.reason : (pick.reason === 'WARMUP' ? 'WARMUP' : (pick.state === 'NONE' ? 'valid_' + pick.reason : pick.state))); }
    cov[kind][key] = (cov[kind][key] || 0) + 1; }
  console.log('\n=== FIRE COVERAGE (Read 1 rows, state at the last bar closed >= 60 s before the fire) ==='); for (const kind of ['RTH', 'GLOBEX']) { const n = Object.values(cov[kind]).reduce((a, b) => a + b, 0); console.log(`${kind} fires ${n}: ` + Object.entries(cov[kind]).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v} (${(100 * v / n).toFixed(1)}%)`).join(', ')); }
}
process.exit(0);
