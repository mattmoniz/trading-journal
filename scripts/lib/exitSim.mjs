// One shared bar-by-bar exit simulator on 1-minute bars (docs/PAYOFF_SHAPE_EXITS_PREREG_20261116.md). Pure. Entry fixed at `e`; dollars = points x 2 - 2 (1 MNQ, $2 round trip).
// D = { O, H, L, C } arrays; bars i0 .. iEnd-1 are walked. FIXED: stop distance `stop`, target distance `target` (null = none). RUNNER: R = stop distance; at +1R the stop moves to breakeven, then trails R behind the best price (the new stop applies to the NEXT bar).
// Stop is checked before target inside a bar; a stop that is already beyond the open fills at the open (gap); a target fills at the target price; the clock exit is the last bar's close.
export function simExit(D, i0, iEnd, e, dir, spec) {
  if (!(iEnd > i0) || !Number.isFinite(e)) return null;
  const R = spec.kind === 'RUNNER' ? spec.R : spec.stop; if (!(R > 0)) return null;
  let stopPx = e - dir * R, best = e; const tgtPx = spec.kind === 'FIXED' && spec.target != null ? e + dir * spec.target : null;
  for (let i = i0; i < iEnd; i++) {
    const o = D.O[i], h = D.H[i], l = D.L[i];
    if (dir > 0 ? l <= stopPx : h >= stopPx) { const fill = dir > 0 ? Math.min(stopPx, o) : Math.max(stopPx, o); return dir * (fill - e) * 2 - 2; }
    if (tgtPx != null && (dir > 0 ? h >= tgtPx : l <= tgtPx)) return spec.target * 2 - 2;
    if (spec.kind === 'RUNNER') { best = dir > 0 ? Math.max(best, h) : Math.min(best, l); if (dir * (best - e) >= R) stopPx = dir > 0 ? Math.max(stopPx, e, best - R) : Math.min(stopPx, e, best + R); }
  }
  return dir * (D.C[iEnd - 1] - e) * 2 - 2;
}
