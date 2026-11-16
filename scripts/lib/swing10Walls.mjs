// Streaming Swing10 wall state (Length 10, strict, lines live until touched) over 1-minute bars: the SAME rule as the inline loop in scripts/lib/swing10Features.mjs features() (pivot at bar i-10 is confirmed only when bar i has closed;
// a swing already re-crossed by the bars after it is never active; roll-week reset). Parity with features() is enforced by scripts/test_push_state.mjs. Used by the push-state build (docs/PUSH_STATE_GATE_DESIGN_20261116.md F2, S).
// D = { T (epoch minutes), H, L, DATE } from loadBars(). advanceTo(i) must be called with non-decreasing i; hi / lo are the CURRENT active walls (do not mutate).
import { isInsideNqRollWeek } from '../../server/services/acdShared.js';
export function makeWallStream(D, LEN = 10) {
  const hi = [], lo = [], rollCache = new Map(); let at = -1;
  const inRoll = (d) => { if (!rollCache.has(d)) rollCache.set(d, isInsideNqRollWeek(d)); return rollCache.get(d); };
  function advanceTo(target) {
    while (at < target) {
      const i = ++at, h = D.H[i], l = D.L[i];
      if (inRoll(D.DATE[i])) { hi.length = 0; lo.length = 0; }
      for (let k = hi.length - 1; k >= 0; k--) if (h >= hi[k]) hi.splice(k, 1);
      for (let k = lo.length - 1; k >= 0; k--) if (l <= lo[k]) lo.splice(k, 1);
      const p = i - LEN;
      if (p >= LEN && !inRoll(D.DATE[p - LEN])) {
        let isH = true, isL = true;
        for (let j = 1; j <= LEN && (isH || isL); j++) { if (!(D.H[p] > D.H[p - j] && D.H[p] > D.H[p + j])) isH = false; if (!(D.L[p] < D.L[p - j] && D.L[p] < D.L[p + j])) isL = false; }
        if (isH && D.H[p] > h) hi.push(D.H[p]); if (isL && D.L[p] < l) lo.push(D.L[p]);
      }
    }
    return { hi, lo };
  }
  return { advanceTo, get index() { return at; }, hi, lo };
}
