// Auto re-arm hold for the Sim1 order switch (server/services/sierraChart/rearmHold.js). File only: it does not halt, arm or restart anything.
//   node scripts/sierra_rearm_hold.mjs show
//   node scripts/sierra_rearm_hold.mjs set <until, ISO with offset, e.g. 2026-12-15T09:00:00-05:00> <by> <reason ...>
//   node scripts/sierra_rearm_hold.mjs clear
// While a hold is in force the AUTOMATIC re-arm waits (the manual Arm button still arms). To keep entries off, also halt once (POST /api/sierra-chart/halt):
// the hold only stops the re-arm. The running server reads the file at every reconciliation, so set / clear need no restart.
import fs from 'fs';
import { REARM_HOLD_PATH, readRearmHold, buildRearmHold } from '../server/services/sierraChart/rearmHold.js';

const [cmd, ...rest] = process.argv.slice(2);
if (cmd === 'show') {
  console.log(JSON.stringify({ path: REARM_HOLD_PATH, ...readRearmHold() }, null, 1));
} else if (cmd === 'set') {
  const [until, by, ...reason] = rest;
  const hold = buildRearmHold({ until, by, reason: reason.join(' ') });
  fs.writeFileSync(REARM_HOLD_PATH, JSON.stringify(hold, null, 1) + '\n');
  console.log('hold set:', JSON.stringify(readRearmHold()));
} else if (cmd === 'clear') {
  if (fs.existsSync(REARM_HOLD_PATH)) fs.unlinkSync(REARM_HOLD_PATH);
  console.log('hold cleared:', JSON.stringify(readRearmHold()));
} else {
  console.error('usage: show | set <until ISO with offset> <by> <reason ...> | clear'); process.exit(2);
}
