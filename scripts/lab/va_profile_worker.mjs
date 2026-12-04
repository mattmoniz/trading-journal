// Research Lab P3: runs the app's ONE volume-profile function (server/services/developingValueService.js computeProfile, hr-021 / hr-022)
// over blocks streamed by scripts/lab/build_va4h.py. stdin NDJSON {k, h:[], l:[], v:[]} -> stdout NDJSON {k, poc, vah, val, vol} (or {k, none:true}).
import readline from 'readline';
import { computeProfile } from '../../server/services/developingValueService.js';

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
const out = [];
const flush = () => { if (out.length) { process.stdout.write(out.join('\n') + '\n'); out.length = 0; } };
rl.on('line', (line) => {
  if (!line) return;
  const b = JSON.parse(line);
  const bars = b.h.map((h, i) => ({ high: h, low: b.l[i], volume: b.v[i] }));
  const p = computeProfile(bars);
  out.push(JSON.stringify(p ? { k: b.k, poc: p.poc, vah: p.vah, val: p.val, vol: p.totalVol } : { k: b.k, none: true }));
  if (out.length >= 500) flush();
});
rl.on('close', () => { flush(); process.exit(0); });
