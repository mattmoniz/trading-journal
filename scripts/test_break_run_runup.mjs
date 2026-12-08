import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import pool, { query } from '../server/db.js';
import { computeRunupReading, sessionBars } from '../server/services/breakRunOrders.js';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PARQUET = '/home/mmoniz/trading-journal/scratch/edge_plan/trade_path_map/map_factors.parquet';
const OUT_JSON = '/tmp/j261_map_20.json';

const pyCode = `
import pandas as pd
df = pd.read_parquet(${JSON.stringify(PARQUET)}, columns=['trade_date','cell','side','ns','adr','pre30_range_adr'])
df = df[(df['trade_date'].astype(str) <= '2025-05-16') & df['pre30_range_adr'].notna()]
sub = pd.concat([
    df[(df['cell']=='ON_BO') & (df['side']==1)].tail(5),
    df[(df['cell']=='ON_BO') & (df['side']==-1)].tail(5),
    df[(df['cell']=='IB_BO') & (df['side']==1)].tail(5),
    df[(df['cell']=='IB_BO') & (df['side']==-1)].tail(5),
]).sort_values('ns')
sub['trade_date'] = sub['trade_date'].astype(str)
sub['break_ts_et'] = pd.to_datetime(sub['ns'], unit='ns', utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d %H:%M:%S')
sub[['trade_date','cell','side','break_ts_et','adr','pre30_range_adr']].to_json(${JSON.stringify(OUT_JSON)}, orient='records', indent=2)
`;

execFileSync(
  '/home/mmoniz/trading-journal/scripts/msm/guard.sh',
  ['1500', '/home/mmoniz/trading-journal/scratch/.venv/bin/python', '-W', 'ignore', '-c', pyCode],
  { cwd: REPO, stdio: 'inherit' }
);

const rows = JSON.parse(fs.readFileSync(OUT_JSON, 'utf8'));
assert.equal(rows.length, 20, `expected 20 rows, got ${rows.length}`);

let maxDiff = 0;
console.log('trade_date | cell  | side | break_ts_et         | parquet_pre30 | js_reading   | diff');
for (const r of rows) {
  const bars = await sessionBars(r.trade_date, query);
  const jsVal = computeRunupReading(bars, r.break_ts_et, r.adr);
  assert.ok(jsVal != null && Number.isFinite(jsVal), `null reading for ${r.trade_date} ${r.cell}`);
  const diff = Math.abs(jsVal - r.pre30_range_adr);
  if (diff > maxDiff) maxDiff = diff;
  console.log(`${r.trade_date} | ${r.cell.padEnd(5)} | ${String(r.side).padStart(4)} | ${r.break_ts_et} | ${r.pre30_range_adr.toFixed(10)} | ${jsVal.toFixed(10)} | ${diff.toExponential(2)}`);
  assert.ok(diff < 1e-9, `parity mismatch on ${r.trade_date} ${r.cell}: diff=${diff}`);
}
console.log(`\n20/20 run-up parity pairs match within 1e-9 (maxDiff=${maxDiff.toExponential(2)})`);
await pool.end();
