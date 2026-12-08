// 2026-12-08: N contracts, N-1 banked at 0.2R, one runner (look 1077, description).
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'descriptive', status: 'NOT_SHOWN', sourceDate: '2026-12-08', slug: 'break_run_scale_out_runner_20261208', sourceFile: 'scripts/edge_plan/break_run_small_target.py', sampleSize: 4063,
  claimText: "DESCRIPTION ONLY (look 1077 runner stage; NQ 2016-10-07..2025-05-16, the 4,063 saved break and run trades; the user: 'Then 1 runner'). N contracts, N-1 banked at 0.2R, one runner to today's 4R target; dollars a trade at ADR 941.4, cost 3 a contract. Runner stop unchanged: 1 / 2 / 3 / 4 contracts +24.95 / +23.08 / +21.22 / +19.35 (2019 on +22.31 / +22.89 / +23.47 / +24.05), worst 20 days -6,718 / -7,946 / -11,408 / -14,870, a full stop-out -235 a contract. Runner to breakeven after the first bar closing beyond +0.2R: one contract +12.37, four +6.76: the early breakeven halves the runner. The banked contracts add about zero (0.2R is break-even on its own) while multiplying the stop-out risk; the runner carries all of the money.",
  unblockCondition: 'None: a description.' });
console.log('claim recorded'); process.exit(0);
