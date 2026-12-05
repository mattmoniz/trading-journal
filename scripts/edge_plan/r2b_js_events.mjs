// Round 2 batch B2 (register row 318): run the LIVE signal functions over history (hr-022: the real function, not a copy).
//   poc  <in.jsonl> <out.jsonl> : detectSignalEvents (pocRotationService.js) per session; one line per session in, one per event out.
//   fsr  <in.json>  <out.json>  : evaluateSweepReversal (sweepReversalMerged.js) on the cases given (the Python port's parity check).
import fs from 'fs';
import readline from 'readline';

const [, , mode, inPath, outPath] = process.argv;
if (mode === 'poc') {
  const { detectSignalEvents } = await import('../../server/services/pocRotationService.js');
  const out = fs.createWriteStream(outPath); let n = 0;
  for await (const line of readline.createInterface({ input: fs.createReadStream(inPath), crlfDelay: Infinity })) {
    if (!line) continue;
    const s = JSON.parse(line);
    const bars = s.o.map((o, i) => ({ ts: String(i), open: o, high: s.h[i], low: s.l[i], close: s.c[i], volume: s.v[i] }));
    const { all_signal } = detectSignalEvents(s.R, 'standard', s.theta, [{ t: s.t, bars }], s.mode);
    for (const e of all_signal) if (e.entry_idx != null) { out.write(`${JSON.stringify({ t: s.t, i: e.trigger_idx, d: e.direction })}\n`); n++; }
  }
  await new Promise((r) => out.end(r)); console.log(`poc events ${n}`); process.exit(0);
} else if (mode === 'fsr') {
  const { evaluateSweepReversal } = await import('../../server/services/sweepReversalMerged.js');
  const cases = JSON.parse(fs.readFileSync(inPath, 'utf8'));
  const res = cases.map((c) => { const r = evaluateSweepReversal({ levels: c.levels, bars: c.bars, price: c.price, atr20: c.atr20, etMin: c.etMin, blockedDirs: new Set(c.blocked), cutoff: c.cutoff, requireTight: c.tight }); return r ? [r.name, r.dir, r.drive] : null; });
  fs.writeFileSync(outPath, JSON.stringify(res)); process.exit(0);
} else { console.error('mode poc | fsr'); process.exit(2); }
