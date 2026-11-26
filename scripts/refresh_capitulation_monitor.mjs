// Refresh ONLY the `capitulationShadow` and `levelConfluence` keys of public/learning_monitor.json (atomic rewrite), so the Monitor & Learning card shows the overlay without waiting for the nightly build. No file => nothing written.
import fs from 'fs';
import { capitulationShadowSummary } from './lib/capitulationShadowSummary.mjs';
import { levelConfluenceSummary } from './lib/levelConfluenceSummary.mjs';
import { mergeIntoMonitorFile } from './lib/monitorFileMerge.mjs';
const FILE = new URL('../public/learning_monitor.json', import.meta.url).pathname;
if (!fs.existsSync(FILE)) { console.error('no learning_monitor.json yet'); process.exit(0); }
// 2026-11-26: compute first, then merge into the CURRENT file so a concurrent nightly build is never overwritten.
const cur = await mergeIntoMonitorFile(FILE, { capitulationShadow: await capitulationShadowSummary(), levelConfluence: await levelConfluenceSummary() }, 'cap');
if (!cur) process.exit(0);
console.log('capitulationShadow refreshed', cur.capitulationShadow.state, JSON.stringify(cur.capitulationShadow.totals || cur.capitulationShadow.error).slice(0, 200)); process.exit(0);
