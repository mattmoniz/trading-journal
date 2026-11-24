// Exports level_prices PD_HIGH / PD_LOW / ONH / ONL / IB_HIGH / IB_LOW for a date range to JSON {date: {name: price}} (Phase 0 level validation of scripts/crowded_level_breakout.py; no outcomes).
import { writeFileSync } from 'fs';
import { query } from '../server/db.js';
const [out, lo, hi] = process.argv.slice(2);
const r = await query(`SELECT trade_date::text AS d, level_name, price::float AS p FROM level_prices WHERE trade_date BETWEEN $1 AND $2 AND level_name IN ('PD_HIGH','PD_LOW','ONH','ONL','IB_HIGH','IB_LOW')`, [lo, hi]);
const m = {}; for (const x of r.rows) (m[x.d] ||= {})[x.level_name] = x.p;
writeFileSync(out, JSON.stringify(m)); console.log(r.rows.length); process.exit(0);
