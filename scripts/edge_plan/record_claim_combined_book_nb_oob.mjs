// Claim at registration (co-023), 2026-12-13: register row 508 (docs/COMBINED_BOOK_NB_OOB_PREREG_20261213.md). No combined figure read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'combined_book_nb_oob_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/combined_book_nb_oob.py',
  unblockCondition: 'Build and audit scripts/edge_plan/combined_book_nb_oob.py (parity of each seat alone first), run it once, update this claim with the described result.',
  claimText: 'REGISTERED, NOT RUN (register row 508; frozen prereg docs/COMBINED_BOOK_NB_OOB_PREREG_20261213.md). A described replay, 0 counted tests: the noise-band trend seat (0.25 x cash-hours ADR20 stop, 2-stop-out cap) and the opening-range break seat on one MNQ account under the house busy rule (opposite side yields, same side stacks), in-sample sessions 2016-10-10..2025-05-05. Reports collisions, trades each seat loses to the other, session dollars alone and together, and the 63-session evaluation race, including the trend seat at a quarter of its in-sample average.' });
console.log('claim recorded'); process.exit(0);
