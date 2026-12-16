// Round 2 batch B2 (register row 318): run the LIVE signal functions over history (hr-022: the real function, not a copy).
//   poc  <in.jsonl> <out.jsonl> : detectSignalEvents (pocRotationService.js) per session; one line per session in, one per event out.
//   fsr  <in.json>  <out.json>  : evaluateSweepReversal (sweepReversalMerged.js) on the cases given (the Python port's parity check).
//   mpdb <in.jsonl> <out.jsonl> <atr.json> : major pivot defended breaks AS OF each 5-minute bar (one line per ET calendar day in, one per break out).
//   mpdb-parity <from> <to>     : the mirrored machine in hindsight mode against the live computeDefendedBreaks on the app's own bars.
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
    const { all_signal } = detectSignalEvents(s.R, 'standard', s.theta, [{ t: s.t, bars }], s.mode, s.tick ?? 0.25);
    for (const e of all_signal) if (e.entry_idx != null) { out.write(`${JSON.stringify({ t: s.t, i: e.trigger_idx, d: e.direction })}\n`); n++; }
  }
  await new Promise((r) => out.end(r)); console.log(`poc events ${n}`); process.exit(0);
} else if (mode === 'fsr') {
  const { evaluateSweepReversal } = await import('../../server/services/sweepReversalMerged.js');
  const cases = JSON.parse(fs.readFileSync(inPath, 'utf8'));
  const res = cases.map((c) => { const r = evaluateSweepReversal({ levels: c.levels, bars: c.bars, price: c.price, atr20: c.atr20, etMin: c.etMin, blockedDirs: new Set(c.blocked), cutoff: c.cutoff, requireTight: c.tight }); return r ? [r.name, r.dir, r.drive] : null; });
  fs.writeFileSync(outPath, JSON.stringify(res)); process.exit(0);
} else if (mode === 'mpdb' || mode === 'mpdb-parity') {
  // Major pivot defended break. The live pieces are imported (bucketing, swing points, the zig-zag walk, roll weeks, dead zones, the session boundary);
  // the touch / denial / break machine is inline in the live computeDefendedBreaks (a database function), so it is mirrored here line by line and
  // checked: `mpdb-parity <from> <to>` compares this file's hindsight run with the live function on the app's own bars (triggers only).
  const { bucketTo5mBars, buildRollWeekDateSet, walkZigZagAcceptance, isInNewEntryDeadZone, isInRthOpenDeadZone } = await import('../../server/services/acdShared.js');
  const { findSwingPoints } = await import('../../server/services/swingPivots.js');
  const { majorPivotIsGlobexMod, computeDefendedBreaks, MAJOR_PIVOT_CONFIG } = await import('../../server/services/majorPivotDefendedBreakDetector.js');
  const W = 5, TH = 1.5, BAND = 0.02, LOOKBACK = 120;
  const machine = (pivot, atr) => ({ pivot, atr, band: atr * BAND, top: pivot.price + atr * BAND, bot: pivot.price - atr * BAND, approach: pivot.type === 'HIGH' ? 1 : -1, state: 'IDLE', streak: 0, ext: null, held: 0, side: null, dead: !atr });
  const done = (m, bar, direction) => { m.dead = true; return { pivotPrice: m.pivot.price, entryTsStr: bar.tsStr, entryPrice: bar.close, direction, stopPrice: direction === 'SHORT' ? m.ext + m.band : m.ext - m.band, streak: m.streak, atr: m.atr }; };
  function step(m, bars, i, roll) {                      // one bar of one pivot's machine; returns a completed break or null
    if (m.dead) return null;
    const bar = bars[i];
    if (roll.has(bar.dateStr)) { m.dead = true; return null; }
    if (m.state === 'IDLE') {
      if (bar.high >= m.bot && bar.low <= m.top) {
        const prevClose = i > 0 ? bars[i - 1].close : bar.open;
        m.state = 'TOUCHING';
        if (prevClose > m.top) { m.side = 1; m.ext = bar.high; } else if (prevClose < m.bot) { m.side = -1; m.ext = bar.low; } else { m.side = m.approach; m.ext = m.side === 1 ? bar.high : bar.low; }
      }
    } else if (m.state === 'TOUCHING') {
      if (m.side === 1) m.ext = Math.max(m.ext, bar.high); else m.ext = Math.min(m.ext, bar.low);
      if (m.side === 1) {
        if (bar.close > m.top) { m.streak++; m.state = 'IDLE'; } else if (bar.close < m.bot) { m.state = 'BREAKING'; m.held = 0; }
      } else if (bar.close < m.bot) { m.streak++; m.state = 'IDLE'; } else if (bar.close > m.top) { m.state = 'BREAKING'; m.held = 0; }
    } else if (m.state === 'BREAKING') {
      if (m.side === 1) {
        if (bar.close < m.bot) { m.held++; if (m.held === 2) return done(m, bar, 'SHORT'); } else if (bar.close > m.top) { m.streak++; m.state = 'IDLE'; } else { m.state = 'TOUCHING'; }
      } else if (bar.close > m.top) { m.held++; if (m.held === 2) return done(m, bar, 'LONG'); } else if (bar.close < m.bot) { m.streak++; m.state = 'IDLE'; } else { m.state = 'TOUCHING'; }
    }
    return null;
  }
  const swings = (bars) => { const { highs, lows } = findSwingPoints(bars, W); return [...highs.map((p) => ({ ...p, type: 'HIGH' })), ...lows.map((p) => ({ ...p, type: 'LOW' }))].sort((a, b) => a.idx - b.idx); };
  if (mode === 'mpdb-parity') {
    const { query } = await import('../../server/db.js'); const { getRollingATR } = await import('../../server/services/levelProximityService.js');
    const live = await computeDefendedBreaks(TH, LOOKBACK, { from: inPath, to: outPath });
    const rows = (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') as tc, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::date AND ts < $2::date ORDER BY ts ASC`, [inPath, outPath])).rows;
    const bars = bucketTo5mBars(rows, { trackOpen: true }); const roll = buildRollWeekDateSet(bars); const atr = new Map();
    for (const d of new Set(bars.map((b) => b.dateStr))) atr.set(d, await getRollingATR(d));
    const accepted = await walkZigZagAcceptance(swings(bars), bars, roll, TH, async (idx) => atr.get(bars[idx].dateStr)); const mine = [];
    for (const p of accepted) { const m = machine(p, atr.get(bars[p.idx].dateStr)); for (let i = p.idx + W; i < bars.length && !m.dead; i++) { const b = step(m, bars, i, roll); if (b && b.streak >= 1) mine.push(b); } }
    const key = (b) => `${b.entryTsStr}|${b.direction}|${b.pivotPrice}|${b.entryPrice}|${b.stopPrice.toFixed(4)}|${b.streak}`; const A = new Set(live.map(key)), M = new Set(mine.map(key));
    const same = A.size === M.size && [...A].every((k) => M.has(k));
    console.log(`mpdb parity ${inPath}..${outPath}: 5-minute bars ${bars.length}, accepted pivots ${accepted.length}, live breaks ${live.length}, mirror breaks ${mine.length} -> ${same ? 'EQUAL' : 'DIFFERENT'}`);
    process.exit(same && live.length > 0 ? 0 : 1);
  }
  const atrMap = JSON.parse(fs.readFileSync(process.argv[5], 'utf8')); const atrOf = (d) => (atrMap[d] == null ? null : atrMap[d]);
  // 'clean' (Amendment B2): a pivot's machine dies at the first bar of a different contract (the live roll-week list misses the quarters whose month starts on a Friday).
  const clean = process.argv[6] === 'clean';
  const ALL = [], END = [], KON = [], days = [], dayStart = []; const p2 = (x) => String(x).padStart(2, '0');
  for await (const line of readline.createInterface({ input: fs.createReadStream(inPath), crlfDelay: Infinity })) {
    if (!line) continue;
    const s = JSON.parse(line); const rows = s.m.map((mm, i) => ({ tc: `${s.d} ${p2(Math.floor(mm / 60))}:${p2(mm % 60)}:00`, open: s.o[i], high: s.h[i], low: s.l[i], close: s.c[i] }));
    const { bars5m, map5mEnd1mIdx } = bucketTo5mBars(rows, { trackOpen: true, trackEndIdx: true }); days.push(s.d); dayStart.push(ALL.length);
    for (let k = 0; k < bars5m.length; k++) { ALL.push(bars5m[k]); END.push(s.a + map5mEnd1mIdx[k]); KON.push(s.k ? s.k[map5mEnd1mIdx[k]] : 0); }
  }
  dayStart.push(ALL.length);
  const roll = buildRollWeekDateSet(ALL); const out = fs.createWriteStream(outPath); let n = 0, nDead = 0, walkBad = 0, lod = 0, pivots = 0, nCross = 0;
  const minus = (d, k) => new Date(Date.parse(`${d}T00:00:00Z`) - k * 86400000).toISOString().slice(0, 10);
  for (let di = 0; di < days.length; di++) {
    const from = minus(days[di], LOOKBACK); while (days[lod] < from) lod++;
    const lo = dayStart[lod], bars = ALL.slice(lo, dayStart[di + 1]); if (bars.length < W * 2 + 5) continue;
    const merged = swings(bars), acc = [], first = dayStart[di] - lo; let last = null, k = 0;
    const mk = (p, atr) => { const m = machine(p, atr); m.k = KON[lo + p.idx]; return m; };
    for (let t = 0; t < bars.length; t++) {
      while (k < merged.length && merged[k].idx + W <= t) {              // a swing point is known W bars after it prints: the walk as of bar t
        const p = merged[k++];
        if (roll.has(bars[p.idx].dateStr)) continue;
        if (!last) { last = p; acc.push(mk(p, atrOf(bars[p.idx].dateStr))); continue; }
        const atr = atrOf(bars[p.idx].dateStr); if (atr == null) continue;
        if (p.type === last.type) { if ((p.type === 'HIGH' && p.price > last.price) || (p.type === 'LOW' && p.price < last.price)) { last = p; acc[acc.length - 1] = mk(p, atr); } continue; }
        if (Math.abs(p.price - last.price) >= TH * atr) { acc.push(mk(p, atr)); last = p; }
      }
      for (const m of acc) {
        if (m.dead) continue;
        if (clean && KON[lo + t] !== m.k) { m.dead = true; nCross++; continue; }
        const b = step(m, bars, t, roll); if (!b || b.streak < 1 || t < first) continue;
        const bar = bars[t], sm = parseInt(bar.tsStr.slice(11, 13), 10) * 60 + parseInt(bar.tsStr.slice(14, 16), 10), glx = majorPivotIsGlobexMod(sm), em = (sm + 5) % 1440;
        if (!glx && (isInNewEntryDeadZone(em) || isInRthOpenDeadZone(em))) { nDead++; continue; }
        out.write(`${JSON.stringify({ e: END[lo + t], t: bar.tsStr, d: b.direction, glx: glx ? 1 : 0, stop: Math.abs(b.entryPrice - b.stopPrice), atr: b.atr, streak: b.streak, piv: b.pivotPrice, cfg: MAJOR_PIVOT_CONFIG[glx ? 'GLOBEX' : 'RTH'] })}\n`); n++;
      }
    }
    const real = await walkZigZagAcceptance(merged, bars, roll, TH, async (idx) => atrOf(bars[idx].dateStr)); pivots = real.length;
    if (real.length !== acc.length || real.some((p, j) => p.idx !== acc[j].pivot.idx || p.type !== acc[j].pivot.type)) walkBad++;
  }
  await new Promise((r) => out.end(r));
  console.log(`mpdb days ${days.length}, 5-minute bars ${ALL.length}, breaks ${n}, in a live dead zone ${nDead}, days where the as-of walk differs from the live walk ${walkBad}, pivots in the last window ${pivots}${clean ? `, clean: machine-days ended at a contract switch ${nCross}` : ''}`);
  process.exit(walkBad ? 1 : 0);
} else { console.error('mode poc | fsr | mpdb | mpdb-parity'); process.exit(2); }
