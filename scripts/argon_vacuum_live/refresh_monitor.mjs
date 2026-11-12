// Refresh ONLY the `argonShadow` key of public/learning_monitor.json (atomic rewrite) so the Monitor & Learning page shows the live shadow without waiting for the nightly build.
// Called by scripts/argon_vacuum_live/shadow.py after a new setup trigger and every few minutes. The nightly scripts/learning_monitor_build.mjs includes the same key. No file => nothing written.
import fs from 'fs';
import { argonShadowSummary } from '../lib/argonShadowSummary.mjs';
import { vacuumLiveSummary } from '../lib/vacuumLiveSummary.mjs';
import { execLedgerSummary } from '../lib/execLedgerSummary.mjs';
import { virtualEvalSummary } from '../lib/virtualEvalAccount.mjs';
import { simForwardTestSummary } from '../lib/simForwardTestSummary.mjs';
import { researchBoard } from '../lib/researchBoard.mjs';
const FILE = new URL('../../public/learning_monitor.json', import.meta.url).pathname;
let cur; try { cur = JSON.parse(fs.readFileSync(FILE, 'utf8')); } catch (e) { console.error('no learning_monitor.json yet:', e.code || e.message); process.exit(0); }
cur.argonShadow = await argonShadowSummary(); cur.vacuumLive = await vacuumLiveSummary();
try { cur.execLedger = await execLedgerSummary(); } catch (e) { console.error('execLedger refresh skipped:', e.message); }
try { cur.simForwardTest = await simForwardTestSummary(); } catch (e) { console.error('simForwardTest refresh skipped:', e.message); }
try { cur.virtualEval = await virtualEvalSummary(); } catch (e) { console.error('virtualEval refresh skipped:', e.message); }   // 2026-11-12: the virtual evaluation account follows each closed Sim1 trade intraday   // 2026-11-11: keeps the execution ledger current intraday; a failure keeps the last built value
try { cur.researchBoard = await researchBoard(cur); } catch (e) { console.error('researchBoard refresh skipped:', e.message); }   // 2026-11-12: the board's counts follow the keys refreshed above
fs.writeFileSync(FILE + '.argon.tmp', JSON.stringify(cur)); fs.renameSync(FILE + '.argon.tmp', FILE);
console.log('argonShadow refreshed', cur.argonShadow.state); process.exit(0);
