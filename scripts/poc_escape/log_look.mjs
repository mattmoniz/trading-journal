// Ledger look writer for the Python POC-escape test (hr-023): node scripts/poc_escape/log_look.mjs '<json logLook args>'. Prints the new look id.
import { logLook } from '../lib/look_ledger.mjs';
const args = JSON.parse(process.argv[2]);
const id = await logLook(args);
if (id == null) { console.error('look not inserted (ref already exists?)'); process.exit(1); }
console.log(id);
process.exit(0);
