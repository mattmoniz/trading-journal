// Bridge so the Python msm scripts log ledger looks through the ONE canonical implementation (scripts/lib/look_ledger.mjs), never a hand-written INSERT.
// Usage: node scripts/msm/log_look.mjs '<json: {family, dataWindow, kind, tests, label, script, prereg}>'   prints {"id": <look id>} and exits 0; exits 1 on any failure (the caller must stop).
import { logLook, spendSealedLook } from '../lib/look_ledger.mjs';
try {
  const o = JSON.parse(process.argv[2]);
  const id = o.kind === 'SEALED' ? await spendSealedLook(o) : await logLook(o);
  console.log(JSON.stringify({ id })); process.exit(0);
} catch (e) { console.error('log_look failed:', e.message); process.exit(1); }
