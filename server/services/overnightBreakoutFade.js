// Overnight breakout-fade ("sweep reversal") trigger of detectGlobexSetup() in server/routes/acd.js, moved here VERBATIM on 2026-11-12 (pure: no DB, no clock)
// so the live poller and the explore test (prereg A31) run the SAME rule (hr-022). Golden replay verified. Input: the last 2 hours of 1-minute bars [{high, low, close}]
// ascending, the overnight level list, a {levelName: price} map, the OPTIMAL_STOP map and the flat stop/target. Returns the candidate objects exactly as before.
export function breakoutFadeCandidates({ recentBars, levels, widerLevelPrices, widerOptMap, flatStop, flatTarget }) {
  const sweepReversalCandidates = [];
  if (recentBars.length >= 6) {
    const ranges = recentBars.map(b => b.high - b.low).sort((a, b) => a - b);
    const mid = Math.floor(ranges.length / 2);
    const medianRange = ranges.length % 2 !== 0 ? ranges[mid] : (ranges[mid - 1] + ranges[mid]) / 2;
    const lastBar = recentBars[recentBars.length - 1];
    const prev5 = recentBars.slice(-6, -1);
    const barRange = lastBar.high - lastBar.low;
    if (medianRange > 0 && barRange > 0 && prev5.length === 5) {
      const quartileUp = (lastBar.close - lastBar.low) / barRange >= 0.75;
      const quartileDown = (lastBar.high - lastBar.close) / barRange >= 0.75;
      for (const l of levels) {
        const P = widerLevelPrices[l.levelName];
        if (P == null) continue;
        // Dose-response check (2026-08-25, real trade-level simulation, N=1089): the whole
        // edge concentrates in LARGE breakouts. 1.0-1.5x medianRange beyond the level is
        // net NEGATIVE (-$5.57/trade, N=403); 2.5x+ is where the real effect lives (74.7%
        // WR, +$109.79/trade, N=380, rigor-clean). A flat >=1x threshold (the pretest's own
        // detection definition) would fire on the losing bucket too and dilute the real
        // signal once pooled for calibration. SWEEP_SIZE_MULT=2.5 requires the breakout
        // margin itself (not just >0) to clear this multiple of that night's own
        // medianRange -- still a rolling-distribution-derived cutoff (medianRange is
        // recomputed every poll from real recent bars), the "2.5" is a data-informed
        // multiplier on it, not a static price/point threshold.
        const SWEEP_SIZE_MULT = 2.5;
        const allPrior5Below = prev5.every(b => b.close < P);
        const allPrior5Above = prev5.every(b => b.close > P);
        let breakoutDir = null;
        if (allPrior5Below && lastBar.close > P + medianRange * SWEEP_SIZE_MULT && quartileUp) breakoutDir = 'UP';
        else if (allPrior5Above && lastBar.close < P - medianRange * SWEEP_SIZE_MULT && quartileDown) breakoutDir = 'DOWN';
        if (!breakoutDir) continue;
        const fadeDir = breakoutDir === 'UP' ? 'SHORT' : 'LONG';
        const type = `${l.levelName}_SWEEP_REVERSAL_${fadeDir}_OVERNIGHT`;
        sweepReversalCandidates.push({
          level: lastBar.close, name: `${l.displayName} Sweep Reversal`, type, dir: fadeDir,
          widerWindowNew: true,
          widerStop: widerOptMap[type]?.stop ?? flatStop,
          widerTarget: widerOptMap[type]?.target ?? flatTarget,
          levelBase: `${l.levelName}_SWEEP_REVERSAL`,
        });
      }
    }
  }
  return sweepReversalCandidates;
}
