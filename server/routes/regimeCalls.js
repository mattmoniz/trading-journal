// The user's one-tap regime call log (docs/REGIME_CALL_LOG_PREREG_20261116.md). Append-only evidence: POST writes one immutable row, GET lists recent calls. No order path reads this; it is a pre-registered research log
// whose only job is to be written BEFORE the outcome. The server stamps the time and the last closed 1-minute bar; the client cannot set either.
import express from 'express';
import { query } from '../db.js';
import { validateCall, sessionFor, WORDS } from '../services/regimeCalls.js';
const router = express.Router();
async function nowEt() {   // the DB runs in America/New_York (cv-073); never the JS clock
  const r = (await query(`SELECT to_char(NOW(), 'YYYY-MM-DD') d, (EXTRACT(HOUR FROM NOW())::int * 60 + EXTRACT(MINUTE FROM NOW())::int) m, EXTRACT(DOW FROM NOW())::int w, to_char(NOW(), 'YYYY-MM-DD HH24:MI:SS') s`)).rows[0];
  return { date: r.d, mod: r.m, dow: r.w, stamp: r.s };
}
router.get('/regime-calls', async (req, res) => {
  try {
    const days = Math.min(Math.max(parseInt(req.query.days, 10) || 14, 1), 120), now = await nowEt();
    const rows = (await query(`SELECT id, session_kind, session_key::text session_key, window_type, to_char(logged_at AT TIME ZONE 'America/New_York', 'YYYY-MM-DD HH24:MI:SS') logged_et, call, side, word, confidence, note FROM user_regime_calls WHERE session_key >= (NOW()::date - $1::int) ORDER BY logged_at DESC, id DESC LIMIT 400`, [days])).rows;
    const pre = sessionFor('PRE_OPEN', now), mid = sessionFor('INTRADAY_SHIFT', now);
    res.json({ now: now.stamp, words: WORDS, preOpenOpen: pre.ok, preOpenFor: pre.ok ? `${pre.session_kind} ${pre.session_key}` : null, midOpen: mid.ok, rows });
  } catch (e) { console.error('[regime-calls GET]', e.message); res.status(500).json({ error: e.message }); }
});
router.post('/regime-calls', async (req, res) => {
  try {
    const now = await nowEt(), v = validateCall(req.body, now); if (!v.ok) return res.status(400).json({ error: v.error });
    const r = v.row, bar = (await query(`SELECT to_char(MAX(ts), 'YYYY-MM-DD HH24:MI:SS') t FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW() - interval '3 hours' AND ts <= NOW()`)).rows[0]?.t || null;
    const g = (await query(`SELECT (notes::jsonb ->> 'scale')::float s, run_date::text rd FROM performance_audit WHERE signal_type = 'GARCH_VOL_SCALE' AND signal_name = 'LATEST' ORDER BY run_date DESC, created_at DESC LIMIT 1`)).rows[0];
    const ctx = { garch_scale: g ? g.s : null, garch_posted_for: g ? g.rd : null, last_bar_age_note: bar ? 'last closed 1m bar stamp at logging' : 'no recent bar' };
    const ins = await query(`INSERT INTO user_regime_calls (session_kind, session_key, window_type, last_bar_ts, call, side, word, confidence, note, context) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10) RETURNING id, to_char(logged_at AT TIME ZONE 'America/New_York', 'YYYY-MM-DD HH24:MI:SS') logged_et`, [r.session_kind, r.session_key, r.window_type, bar, r.call, r.side, r.word, r.confidence, r.note, JSON.stringify(ctx)]);
    res.json({ ok: true, id: ins.rows[0].id, logged_et: ins.rows[0].logged_et, session_kind: r.session_kind, session_key: r.session_key, window_type: r.window_type });
  } catch (e) {
    if (e.code === '23505') return res.status(409).json({ error: 'A PRE_OPEN call for that session is already logged (calls are never edited). Use INTRADAY_SHIFT for a change of mind.' });
    console.error('[regime-calls POST]', e.message); res.status(500).json({ error: e.message });
  }
});
export default router;
