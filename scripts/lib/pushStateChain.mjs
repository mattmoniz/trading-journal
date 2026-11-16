// Builds the push-v1 state for one chain of 500V session files (explore or forward), in chronological order, priming the baselines INSIDE the chain (docs/PUSH_STATE_GATE_DESIGN_20261116.md A2.1 item 3).
// buildChain({ dir, dates, cal, D, mirror }): D = 1-minute bars { T, H, L, DATE } for the Swing10 walls (null = no walls, used by the mirror test); mirror = true reflects every price (bars, volume-at-price, bid / ask swapped).
import { kindOf, loadSessionFiles, rawEvents, PARAMS } from './pushStateV1.mjs';
import { standardise } from './pushStateV1Std.mjs';
import { makeWallStream } from './swing10Walls.mjs';
import { epochMin, lastLe } from './swing10Features.mjs';
const C0 = 100000;
export function mirrorBars(bars) { return bars.map((b) => ({ ...b, o: C0 - b.o, h: C0 - b.l, l: C0 - b.h, c: C0 - b.c, bid: b.ask, ask: b.bid, vp: b.vp.map(([px, v]) => [C0 - px, v]) })); }
const hl = (bs) => (bs.length ? { hi: Math.max(...bs.map((b) => b.h)), lo: Math.min(...bs.map((b) => b.l)) } : null);
const prevDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); };
export function buildChain({ dir, dates, cal = {}, D = null, mirror = false, onSession = null }) {
  const sessions = { RTH: [], GLOBEX: [] }, stream = D ? makeWallStream(D) : null; let prev = null, prevContract = null;
  for (const d of dates) {
    let bars = loadSessionFiles(dir, d); if (!bars) continue; if (mirror) bars = mirrorBars(bars);
    const base = epochMin(prevDay(d) + ' 18:00'), rth = bars.filter((b) => kindOf(b.en) === 'RTH'), glx = bars.filter((b) => kindOf(b.en) === 'GLOBEX');
    const sameContract = !cal[d] || !prevContract || cal[d] === prevContract;   // a contract change (roll) makes the prior day's levels incomparable
    const walls = stream ? (t0) => { const idx = lastLe(D.T, base + Math.floor(t0 / 60) - 1); if (idx < 0) return null; if (idx > stream.index) stream.advanceTo(idx); return { hi: stream.hi, lo: stream.lo }; } : null;
    const priorDay = prev && sameContract ? prev.rthHL : null, globexHL = hl(glx), or5 = hl(rth.filter((b) => b.en <= PARAMS.OR5_END));
    for (const kind of ['GLOBEX', 'RTH']) { const ev = rawEvents(bars, kind, { priorDay, globexHL: kind === 'RTH' ? globexHL : null, or5: kind === 'RTH' ? or5 : null, walls }); sessions[kind].push({ key: d, ev }); }
    prev = { rthHL: hl(rth) }; prevContract = cal[d] || prevContract; if (onSession) onSession(d);
  }
  for (const kind of ['GLOBEX', 'RTH']) standardise(sessions[kind]);
  return sessions;
}
