// Logs one research look from a JSON argument (avoids shell-quoting money signs, cv-032). Usage: node scripts/log_look_generic_20261124.mjs '<json for logLook>'
import { logLook } from './lib/look_ledger.mjs';
console.log(await logLook(JSON.parse(process.argv[2]))); process.exit(0);
