// Refresh ONLY the `onoffShadow` key (unified B0 paper account card, tournament, on/off switch) of public/learning_monitor.json,
// so the phone + app card show a fresh scratch/onoff_journal/unified_account.json without waiting for the weekday 20:20 nightly build.
// Called by scripts/fire_sim/unified_account.py after it writes its default output (2026-11-29: the card showed a stale -4,918
// for a weekend because only the nightly copied the file in). Merge-into-current (cv-130); no file => nothing written.
import fs from 'fs';
import { onoffShadowSummary } from './lib/onoffShadowSummary.mjs';
import { mergeIntoMonitorFile } from './lib/monitorFileMerge.mjs';
const FILE = new URL('../public/learning_monitor.json', import.meta.url).pathname;
if (!fs.existsSync(FILE)) { console.error('no learning_monitor.json yet'); process.exit(0); }
const cur = await mergeIntoMonitorFile(FILE, { onoffShadow: await onoffShadowSummary() }, 'onoff');
if (!cur) process.exit(0);
const u = cur.onoffShadow && cur.onoffShadow.unified;
console.log('onoffShadow refreshed', cur.onoffShadow?.state, u ? JSON.stringify({ window: u.window, replay: u.replay, forward: u.forward }).slice(0, 300) : 'no unified');
process.exit(0);
