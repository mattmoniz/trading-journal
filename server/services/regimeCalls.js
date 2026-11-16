// The user's own regime call, logged BEFORE the outcome (docs/REGIME_CALL_LOG_PREREG_20261116.md; Hydrogen High design 2026-11-16). PURE validation here; the route does the DB work.
// A call is immutable (a DB trigger forbids UPDATE / DELETE) and server-stamped. PRE_OPEN = the call about the coming session, logged before it opens; INTRADAY_SHIFT = a later change of mind, scored only on what happens after it is logged.
export const CALLS = Object.freeze(['TRADE', 'SIT_OUT']);
export const WORDS = Object.freeze(['BALANCED', 'PUSH_UP', 'PUSH_DOWN', 'TUSSLE', 'DEFENDED', 'THIN', 'EVENT', 'OTHER']);
export const WINDOWS = Object.freeze(['PRE_OPEN', 'INTRADAY_SHIFT']);
export const SIDES = Object.freeze(['LONG', 'SHORT', 'EITHER']);   // which side(s) the user would let the system take on a TRADE call; SIT_OUT is stored as NONE
const addDays = (d, n) => { const t = new Date(d + 'T12:00:00Z'); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
// nowEt = { date: 'YYYY-MM-DD' (ET), mod: minute of the ET day (0..1439), dow: 0 Sunday .. 6 Saturday }
export function sessionFor(windowType, nowEt) {
  const { date, mod, dow } = nowEt;
  if (windowType === 'PRE_OPEN') {
    if (dow >= 1 && dow <= 5 && mod < 570) return { ok: true, session_kind: 'RTH', session_key: date };                 // the coming RTH session, any time before 09:30:00 ET
    if (dow >= 0 && dow <= 4 && mod >= 1020 && mod < 1110) return { ok: true, session_kind: 'GLOBEX', session_key: addDays(date, 1) };   // the coming Globex session (CME date = next calendar day), 17:00-18:29:59 ET
    return { ok: false, error: 'PRE_OPEN window is closed: RTH calls before 09:30 ET on a weekday, Globex calls 17:00-18:29 ET Sunday to Thursday. Use INTRADAY_SHIFT for a mid-session change.' };
  }
  if (mod >= 570 && mod < 960 && dow >= 1 && dow <= 5) return { ok: true, session_kind: 'RTH', session_key: date };
  if (mod >= 1080 && dow >= 0 && dow <= 4) return { ok: true, session_kind: 'GLOBEX', session_key: addDays(date, 1) };
  if (mod < 570 && dow >= 1 && dow <= 5) return { ok: true, session_kind: 'GLOBEX', session_key: date };
  return { ok: false, error: 'No session is open now (16:00-17:59 ET, or the weekend): INTRADAY_SHIFT needs an open RTH or Globex session.' };
}
export function validateCall(body, nowEt) {
  const b = body || {};
  if (!WINDOWS.includes(b.window_type)) return { ok: false, error: `window_type must be one of ${WINDOWS.join(', ')}` };
  if (!CALLS.includes(b.call)) return { ok: false, error: `call must be one of ${CALLS.join(', ')}` };
  if (!WORDS.includes(b.word)) return { ok: false, error: `word must be one of ${WORDS.join(', ')}` };
  const conf = Number(b.confidence); if (![1, 2, 3].includes(conf)) return { ok: false, error: 'confidence must be 1, 2 or 3' };
  const side = b.call === 'SIT_OUT' ? 'NONE' : b.side; if (b.call === 'TRADE' && !SIDES.includes(side)) return { ok: false, error: `a TRADE call needs side to be one of ${SIDES.join(', ')} (which side(s) you would let the system take)` };
  const note = b.note == null ? null : String(b.note).slice(0, 500), s = sessionFor(b.window_type, nowEt); if (!s.ok) return s;
  return { ok: true, row: { session_kind: s.session_kind, session_key: s.session_key, window_type: b.window_type, call: b.call, word: b.word, confidence: conf, side, note } };
}
