// OUTCOME-BLIND cell counts for push-v1 Layer B (docs/PUSH_STATE_GATE_DESIGN_20261116.md A2 F5 and A3): per counted cell, how many Read 1 fires have a state and how many are AGAINST / WITH / NONE at the fire. Selects fire time, setup type, bet class and is_rth only
// (actual_pnl appears only as an IS NOT NULL existence test). Usage: node scripts/push_state_cells.mjs (needs scratch/push_state_v1/forward.events.tsv from push_state_build.mjs forward)
import fs from 'node:fs';
import { query } from '../server/db.js';
import { inferDirection } from '../server/config/setupTypes.js';
import { epochMin } from './lib/swing10Features.mjs';
const ROOT = new URL('..', import.meta.url).pathname, FIRST_WARM = process.argv[2] || '2026-08-10';
const lines = fs.readFileSync(ROOT + 'scratch/push_state_v1/forward.events.tsv', 'utf8').trim().split('\n'), H = lines[0].split('\t'), ix = Object.fromEntries(H.map((h, i) => [h, i]));
const ev = { RTH: new Map(), GLOBEX: new Map() };
for (const l of lines.slice(1)) { const c = l.split('\t'), m = ev[c[ix.kind]]; if (!m.has(c[ix.d])) m.set(c[ix.d], []); m.get(c[ix.d]).push({ en: +c[ix.en], state: c[ix.state], reason: c[ix.reason] }); }
const prevDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); }, nextDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() + 1); return t.toISOString().slice(0, 10); };
const fires = (await query(`SELECT setup_type st, COALESCE(bet_class, 'NULL') bc, is_rth, trade_date::text d, to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS') f FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= $1 AND trade_date <= '2026-11-13' AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00')`, [FIRST_WARM])).rows;
const cells = { 'VALUE_FADE, RTH': (r) => r.bc === 'VALUE_FADE' && r.is_rth, 'GLOBEX_LEVEL, Globex': (r) => r.bc === 'GLOBEX_LEVEL' && !r.is_rth, 'all directed fades, RTH': (r) => ['VALUE_FADE', 'GLOBEX_LEVEL'].includes(r.bc) && r.is_rth, 'all directed fades, Globex': (r) => ['VALUE_FADE', 'GLOBEX_LEVEL'].includes(r.bc) && !r.is_rth };
const tal = Object.fromEntries(Object.keys(cells).map((k) => [k, { n: 0, undirected: 0, nostate: 0, AGAINST: 0, WITH: 0, NONE: 0, dAgainst: new Set(), dAll: new Set() }]));
for (const r of fires) {
  const dirName = inferDirection(r.st), dir = dirName === 'SHORT' ? -1 : dirName === 'LONG' ? 1 : 0, kind = r.is_rth ? 'RTH' : 'GLOBEX', hh = +r.f.slice(11, 13), cme = hh >= 18 ? nextDay(r.f.slice(0, 10)) : r.f.slice(0, 10), list = ev[kind].get(cme);
  let state = null; if (list) { const sec = (epochMin(r.f.slice(0, 16)) - epochMin(prevDay(cme) + ' 18:00')) * 60 + +r.f.slice(17, 19) - 60; let pick = null; for (const e of list) { if (e.en <= sec) pick = e; else break; } if (pick && pick.reason !== 'WARMUP') state = pick.state; }
  for (const [name, fn] of Object.entries(cells)) { if (!fn(r)) continue; const t = tal[name]; t.n++; t.dAll.add(r.d); if (dir === 0) { t.undirected++; continue; } if (!state) { t.nostate++; continue; }
    const rel = state === 'NONE' ? 'NONE' : ((state === 'UP_STRONG' ? 1 : -1) === dir ? 'WITH' : 'AGAINST'); t[rel]++; if (rel === 'AGAINST') t.dAgainst.add(r.d); } }
console.log(`Read 1 fires from ${FIRST_WARM} to 2026-11-13 (real basis, cluster primary); state at the last bar closed >= 60 s before the fire; 'AGAINST' = trade direction opposite to a STRONG state`);
for (const [k, t] of Object.entries(tal)) { const used = t.AGAINST + t.WITH + t.NONE; console.log(`${k.padEnd(28)} fires ${String(t.n).padStart(5)} on ${String(t.dAll.size).padStart(3)} dates | undirected ${t.undirected}, no state ${t.nostate} | usable ${used}: AGAINST ${t.AGAINST} (${(100 * t.AGAINST / Math.max(used, 1)).toFixed(1)}%, ${t.dAgainst.size} dates), WITH ${t.WITH} (${(100 * t.WITH / Math.max(used, 1)).toFixed(1)}%), NONE ${t.NONE}`); }
process.exit(0);
