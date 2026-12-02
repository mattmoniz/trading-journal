// Bridge so Python scorers read the ONE market calendar (server/services/marketCalendar.js) instead of a copy (hr-022).
// Usage: node scripts/stat_model/session_close_info.mjs YYYY-MM-DD  ->  {"rthCloseEtMin":960,"cmeCloseEtMin":1020,"kind":"NORMAL"}
import { getSessionCloseInfo } from '../../server/services/marketCalendar.js';
const d = process.argv[2];
if (!/^\d{4}-\d{2}-\d{2}$/.test(d || '')) { console.error('usage: session_close_info.mjs YYYY-MM-DD'); process.exit(1); }
console.log(JSON.stringify(getSessionCloseInfo(d)));
