// "What's working now" card (2026-11-25, user: "How do i track it"; cv-110 / cv-112). Reads the forward SHADOW journal written nightly by
// scripts/fire_sim/onoff_shadow_journal.py (register rows 177 / 179). COUNTS AND STATES ONLY: today's ON / BENCHED call per setup family with a
// count-based reason, level-lock and run-over tag counts, and progress toward the reads. Never shows forward P&L before the read (blind rule).
import { readFile } from 'fs/promises';
import { fileURLToPath } from 'url';
import { getSim1SwitchTodaySummary } from '../../server/services/sierraChart/sim1SwitchGate.js';
const DIR = fileURLToPath(new URL('../../scratch/onoff_journal/', import.meta.url));
const readJsonl = async (f) => { try { return (await readFile(DIR + f, 'utf8')).split('\n').filter(Boolean).map((l) => JSON.parse(l)); } catch (e) { if (e.code === 'ENOENT') return []; throw e; } };
const pretty = (u) => String(u).replace('LEVEL|VALUE_FADE|', 'Level fades ').replace('LEVEL|GLOBEX_LEVEL|', 'Globex level fades ').replace('STRUCTURE|CONTINUATION_LEGACY|', 'Continuation ').replace('STRUCTURE|VALUE_FADE|', 'Structure fades ').replace(/\|/g, ' ').replace(/_/g, ' ').replace(/\bGLX\b/, 'Globex');

export const ONOFF_NEXT = {
  review: 'Forward shadow record from 2026-11-25: each family, and each family x direction, gets an ON / BENCHED call per session (day rule S2 rate-scaled W5/C5/U7, k=0.75, cap 15/20); the in-day rule (1 run-over OR 2 losses OR 1 big loss -> off for the session) is tagged on every setup; every signal gets level-lock and run-over tags with a random-skip comparison. Read at 30 sessions (~2027-01-08) and 60.',
  ifConfirmed: 'A family (or family x direction) whose ON days beat its BENCHED days AND a random switch in both halves -> the switch controls its live Sim1 orders (user go); the run-over rule for RTH level fades needs >= 20 run-over sessions per half.',
  ifFailed: 'A family whose switch does not beat random at 60 sessions stays always-on (only the step-down benches it); the rule is parked, not retired.',
};

export async function onoffShadowSummary() {
  // Unified paper account (2026-11-25, user asked to see the models together on one account with a P&L chart; explicit
  // user request overrides the blind rule for THIS view only; the switch's read still happens at its preset date).
  let unified = null;
  try { const u = JSON.parse(await readFile(DIR + 'unified_account.json', 'utf8')); unified = { ...u, lastSession: { ...u.lastSession, rows: (u.lastSession.rows || []).map((r) => ({ ...r, name: pretty(r.unit) })) }, byFamily: (u.byFamily || []).map((r) => ({ ...r, name: pretty(r.unit) })) }; } catch (e) { if (e.code !== 'ENOENT') unified = { error: String(e.message || e) }; }
  // Shadow-only Tournament v2 (J103 + J106, docs/SHADOW_TOURNAMENT_PREREG_20261125.md): tolerates file being absent (cv-112).
  let tournament = null;
  try {
    const t = JSON.parse(await readFile(DIR + 'tournament.json', 'utf8'));
    tournament = {
      ...t,
      dicts: t.dicts ? { ...t.dicts, prettyUnits: Array.isArray(t.dicts.units) ? t.dicts.units.map(pretty) : [] } : null,
      tiers: t.tiers ? { ...t.tiers, units: (t.tiers.units || []).map((r) => ({ ...r, name: pretty(r.unit) })) } : null,
    };
  } catch (e) {
    if (e.code !== 'ENOENT') tournament = { error: String(e.message || e) };
  }
  const [dec, lock, ft, dd, ib, ml] = await Promise.all([readJsonl('decisions.jsonl'), readJsonl('level_lock_tags.jsonl'), readJsonl('first_two_tags.jsonl'), readJsonl('decisions_by_direction.jsonl'), readJsonl('inday_rule_tags.jsonl'), readJsonl('ml_decisions.jsonl')]);
  if (!dec.length) return { state: 'NO_DATA', next: ONOFF_NEXT, unified, tournament };
  const sessions = [...new Set(dec.map((r) => r.session_date))].sort();
  const latest = sessions[sessions.length - 1];
  const today = dec.filter((r) => r.session_date === latest).map((r) => {
    const p = r.inputs_last7_day_pnl || [];
    return { unit: r.unit, name: pretty(r.unit), state: r.state, losingDays: p.filter((x) => x < 0).length, daysSeen: p.length };
  }).sort((a, b) => (a.state === b.state ? a.name.localeCompare(b.name) : a.state === 'ON' ? -1 : 1));
  // flips vs the previous session
  const prev = sessions.length > 1 ? Object.fromEntries(dec.filter((r) => r.session_date === sessions[sessions.length - 2]).map((r) => [r.unit, r.state])) : {};
  for (const t of today) t.flipped = prev[t.unit] != null && prev[t.unit] !== t.state;
  const lockLast = lock.length ? lock.reduce((m, r) => (r.session_date > m ? r.session_date : m), '') : null;
  const ll = lock.filter((r) => r.session_date === lockLast);
  const ftLast = ft.length ? ft.reduce((m, r) => (r.session_date > m ? r.session_date : m), '') : null;
  const fl = ft.filter((r) => r.session_date === ftLast);
  const roSessions = [...new Set(ft.filter((r) => r.sig_class === 'RUN_OVER').map((r) => r.session_date))].length;
  // Addition 2 (2026-11-25): per-direction day calls + the user's in-day rule (1 run-over OR 2 losses OR 1 big loss -> off for the session)
  const ddLast = dd.length ? dd.reduce((m, r) => (r.session_date > m ? r.session_date : m), '') : null;
  const byDir = dd.filter((r) => r.session_date === ddLast).map((r) => {
    const p = r.inputs_last7_day_pnl || [];
    return { unit: r.unit, name: pretty(r.unit), state: r.state, losingDays: p.filter((x) => x < 0).length, daysSeen: p.length };
  }).sort((a, b) => (a.state === b.state ? a.name.localeCompare(b.name) : a.state === 'ON' ? -1 : 1));
  const ibLast = ib.length ? ib.reduce((m, r) => (r.session_date > m ? r.session_date : m), '') : null;
  const il = ib.filter((r) => r.session_date === ibLast);
  const mlLast = ml.length ? ml.reduce((m, r) => (r.session_date > m ? r.session_date : m), '') : null;
  const mll = ml.filter((r) => r.session_date === mlLast);
  let sim1Switch = null;
  try { sim1Switch = await getSim1SwitchTodaySummary(); } catch (_) { sim1Switch = null; }
  return {
    ml: mlLast ? { decisionsFor: mlLast, units: mll.length, logisticOn: mll.filter((r) => r.ml_state === 'ON').length, gbmOn: mll.filter((r) => r.gbm_state === 'ON').length, agreeWithRule: mll.filter((r) => r.agrees_with_rule === true).length, sessionsCollected: new Set(ml.map((r) => r.session_date)).size, sessionsNeeded: 40 } : null,
    sim1Switch,
    byDirection: ddLast ? { decisionsFor: ddLast, onCount: byDir.filter((t) => t.state === 'ON').length, benchedCount: byDir.filter((t) => t.state === 'BENCHED').length, units: byDir } : null,
    inDay: ibLast ? { session: ibLast, signals: il.length, wouldTurnOff: il.filter((r) => r.would_turn_off).length, bigLoss: il.filter((r) => r.big_loss).length, randomSkip: il.filter((r) => r.random_skip).length, units: new Set(il.filter((r) => r.would_turn_off).map((r) => r.unit)).size } : null,
    unified,
    tournament,
    state: 'OK', next: ONOFF_NEXT, decisionsFor: latest, sessionsCollected: sessions.length, sessionsNeeded: 30,
    onCount: today.filter((t) => t.state === 'ON').length, benchedCount: today.filter((t) => t.state === 'BENCHED').length, families: today,
    levelLock: { session: lockLast, signals: ll.length, wouldLock: ll.filter((r) => r.would_lock).length, randomSkip: ll.filter((r) => r.random_skip).length, totalTagged: lock.length },
    runOver: { session: ftLast, signals: fl.length, runOver: fl.filter((r) => r.sig_class === 'RUN_OVER').length, wouldBench: fl.filter((r) => r.block_base_plus_ro1).length, runOverSessions: roSessions, runOverSessionsNeeded: 40 },
    rule: 'Shadow only: no orders change. Live Sim1 control comes after the build / review steps and the user go. Exempt from live control until their reads: A30 tests, 0DTE breakout, tell, liquidity pull.',
  };
}
