// Ledger entries for prereg amendments A38 (opening delta vs gap) and A39 (open vs the overnight value area). Run once, after the count stage.
import { logLook } from '../lib/look_ledger.mjs';
const P = 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', S = 'scripts/fable_review_20261112/opening_auction_tests.mjs';
const a = await logLook({ family: 'fable_review_opening_delta_gap_20261112', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'A38 T29: gap extension 09:35-11:00, thin-tape (low opening delta per gap point) minus flush days', script: S, prereg: P, notes: "Argon hypothesis 1 relayed 2026-11-12; 260 thin / 247 flush days" });
const b = await logLook({ family: 'fable_review_globex_value_open_20261112', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'A39 T30a-b: RTH open outside the overnight value area: trend efficiency vs inside, continuation away from value', script: S, prereg: P, notes: 'Argon hypothesis 3; 183 outside / 344 inside days' });
console.log(JSON.stringify([a, b])); process.exit(0);
