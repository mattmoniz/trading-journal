// Unit tests for the regime-call validation (server/services/regimeCalls.js). Usage: node scripts/test_regime_calls.mjs
import { validateCall, sessionFor } from '../server/services/regimeCalls.js';
let fails = 0; const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const at = (date, hh, mm, dow) => ({ date, mod: hh * 60 + mm, dow });   // 2026-11-16 is a Monday (dow 1)
const body = (o) => ({ window_type: 'PRE_OPEN', call: 'TRADE', side: 'EITHER', word: 'BALANCED', confidence: 2, ...o });
let r = validateCall(body({}), at('2026-11-16', 8, 0, 1)); ok(r.ok && r.row.session_kind === 'RTH' && r.row.session_key === '2026-11-16', 'PRE_OPEN Monday 08:00 -> RTH session of that date');
r = validateCall(body({}), at('2026-11-16', 9, 29, 1)); ok(r.ok, 'PRE_OPEN at 09:29 ET is still before the open');
r = validateCall(body({}), at('2026-11-16', 9, 30, 1)); ok(!r.ok, 'PRE_OPEN at 09:30 ET is closed (a mid-session call must be INTRADAY_SHIFT)');
r = validateCall(body({}), at('2026-11-14', 8, 0, 6)); ok(!r.ok, 'PRE_OPEN on a Saturday is rejected');
r = validateCall(body({}), at('2026-11-15', 17, 30, 0)); ok(r.ok && r.row.session_kind === 'GLOBEX' && r.row.session_key === '2026-11-16', 'PRE_OPEN Sunday 17:30 -> the Globex session keyed to Monday (CME date)');
r = validateCall(body({}), at('2026-11-16', 18, 30, 1)); ok(!r.ok, 'PRE_OPEN Globex window closes at 18:30');
r = validateCall(body({ window_type: 'INTRADAY_SHIFT' }), at('2026-11-16', 10, 0, 1)); ok(r.ok && r.row.session_kind === 'RTH', 'INTRADAY_SHIFT 10:00 -> RTH');
r = validateCall(body({ window_type: 'INTRADAY_SHIFT' }), at('2026-11-16', 20, 0, 1)); ok(r.ok && r.row.session_kind === 'GLOBEX' && r.row.session_key === '2026-11-17', 'INTRADAY_SHIFT Monday 20:00 -> Globex keyed Tuesday');
r = validateCall(body({ window_type: 'INTRADAY_SHIFT' }), at('2026-11-17', 3, 0, 2)); ok(r.ok && r.row.session_kind === 'GLOBEX' && r.row.session_key === '2026-11-17', 'INTRADAY_SHIFT Tuesday 03:00 -> Globex keyed the same date');
r = validateCall(body({ window_type: 'INTRADAY_SHIFT' }), at('2026-11-16', 16, 30, 1)); ok(!r.ok, 'INTRADAY_SHIFT 16:30 (no session) rejected');
r = validateCall(body({ word: 'NOPE' }), at('2026-11-16', 8, 0, 1)); ok(!r.ok, 'unknown word rejected');
r = validateCall(body({ confidence: 4 }), at('2026-11-16', 8, 0, 1)); ok(!r.ok, 'confidence 4 rejected');
r = validateCall(body({ call: 'MAYBE' }), at('2026-11-16', 8, 0, 1)); ok(!r.ok, 'unknown call rejected');
r = validateCall(body({ note: 'x'.repeat(900) }), at('2026-11-16', 8, 0, 1)); ok(r.ok && r.row.note.length === 500, 'note trimmed to 500 characters');
r = validateCall(body({ side: undefined }), at('2026-11-16', 8, 0, 1)); ok(!r.ok, 'a TRADE call without a side is rejected');
r = validateCall(body({ call: 'SIT_OUT', side: undefined }), at('2026-11-16', 8, 0, 1)); ok(r.ok && r.row.side === 'NONE', 'SIT_OUT is stored with side NONE');
r = validateCall(body({ side: 'LONG' }), at('2026-11-16', 8, 0, 1)); ok(r.ok && r.row.side === 'LONG', 'TRADE long only is accepted');
console.log(fails ? `\n${fails} TEST(S) FAILED` : '\nall regime-call validation tests passed'); process.exit(fails ? 1 : 0);
