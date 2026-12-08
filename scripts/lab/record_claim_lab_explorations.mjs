// Standing claim for the Research Lab's charged explorations (2026-12-08). scripts/lab/rollup_trials.mjs charges each day's Lab use to the look ledger
// (family research_lab_<domain>); these are the user's own exploration in the Lab, not tests of a claim. This claim says so once, for every such look.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_applicable', status: 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'research_lab_explorations_charged_not_findings', sourceFile: 'scripts/lab/rollup_trials.mjs',
  claimText: "Research Lab explorations (families research_lab_<domain>, rolled into research_looks nightly by scripts/lab/rollup_trials.mjs, e.g. looks 1048 market_explore and 1049 setups_recent of 2026-12-04) are charged to the ledger so their multiplicity counts, but they are exploration: no finding is claimed from them. Anything seen in the Lab needs its own registered test before it is called a result.",
  unblockCondition: 'None: a standing description. A Lab observation worth keeping gets its own prereg, look and claim.' });
console.log('claim recorded'); process.exit(0);
