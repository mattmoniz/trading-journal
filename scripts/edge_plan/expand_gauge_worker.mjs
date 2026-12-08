// Register row 386 step 0: the live EXPAND measures (touchQuality.computeVolumeBuildingMeasures, hr-022) at every bar of every session in bars.csv -> composite.csv.
// No trade result is read. Usage: node scripts/edge_plan/expand_gauge_worker.mjs
import fs from 'node:fs';
import readline from 'node:readline';
import { computeVolumeBuildingMeasures } from '../../server/services/touchQuality.js';

const DIR = new URL('../../scratch/edge_plan/expand_gauge/', import.meta.url).pathname;
const out = fs.createWriteStream(DIR + 'composite.csv'); out.write('sid,ns,cs\n');
let sid = null, bars = [], base = new Map(), nS = 0, nB = 0, nR = 0;
function flush() {
  if (!bars.length) return;
  const lines = [];
  for (let i = 0; i < bars.length; i++) {
    const m = computeVolumeBuildingMeasures(bars, i, base);
    const ok = [m.avgVolZ, m.volZTrend, m.avgDayVolZ, m.dayVolZTrend].every((v) => v != null);
    const cs = ok ? m.avgVolZ + m.volZTrend + m.avgDayVolZ + m.dayVolZTrend : null;          // computeLiveVolumeBuildingSignal's compositeStrength
    if (cs != null) nR++;
    lines.push(`${sid},${bars[i].ns},${cs == null ? '' : cs.toFixed(6)}`);
  }
  out.write(lines.join('\n') + '\n'); nS++; nB += bars.length;
}
const rl = readline.createInterface({ input: fs.createReadStream(DIR + 'bars.csv') });
let head = true;
for await (const line of rl) {
  if (head) { head = false; continue; }
  const [s, ns, mod, vol, avg, sd] = line.split(',');
  if (s !== sid) { flush(); sid = s; bars = []; base = new Map(); }
  const m = Number(mod);
  bars.push({ ns, mod: m, volume: Number(vol) });
  if (avg !== '' && sd !== '' && avg !== 'nan' && sd !== 'nan') base.set(m, { avg_vol: Number(avg), std_vol: Number(sd) });
}
flush();
await new Promise((r) => out.end(r));
console.log(`sessions ${nS} bars ${nB} readings ${nR}`);
process.exit(0);
