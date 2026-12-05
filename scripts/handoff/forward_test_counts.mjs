// COUNTS ONLY: how far each hidden-result Sim1 stream is from its one read (the app's own counter, scripts/lib/simForwardTestSummary.mjs; no P&L is read).
// Usage: node scripts/handoff/forward_test_counts.mjs
import { simForwardTestSummary } from '../lib/simForwardTestSummary.mjs';
const s = await simForwardTestSummary();
for (const x of s.streams) console.log(`${x.name}: resolved with a broker fill ${x.resolved_filled} of ${x.readAt || s.readAt} | to its read ${x.toRead}${x.toRead === 0 ? '  <-- READ DUE' : ''} | still on Sim1 ${x.active} | last fire ${x.last_fire || '-'}`);
process.exit(0);
