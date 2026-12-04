// Result claim (hr-024), 2026-12-04: row 285 look 844.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'wakeup_science_20261204', rigorStatus: 'checked', status: 'NOT_CONFIRMED', sourceFile: 'scripts/edge_plan/wakeup_science.py', sourceDate: '2026-12-04',
  claimText: 'Look 844. C NOT PASSED: stillness warning signs (lag-1 memory + trend, coiling, eff60, absz5, volume acceleration, ES stir, NQ-ES corr) on top of activity + clock make the 15-45 min break forecast worse out of sample (AUC NQ RTH 0.619 -> 0.609, Globex 0.718 -> 0.716; every era; ES too; each alone <= +0.00002). D NOT PASSED: Bayes on/off switch on row 284 QUIET rides took less than all events (RTH $2,223 vs $5,032, Globex $489 vs $3,477; placebo p 0.79 / 0.95; worse in 2023-25). A2: month-block p equals day-block p (RTH 0.0006, Globex 0.0005); Globex QUIET ride +0.12 / +0.15 / +0.12 by era.',
  unblockCondition: 'C: order-book depth version (prereg needed). D: none (B8 forward read decides the Globex ride). A1 done (look 845): false-lead rate 7.5 percent RTH / 3.0 percent Globex inside the 2.0-8.5 band; real effects beat all 200 fakes.' });
console.log('claim recorded'); process.exit(0);
