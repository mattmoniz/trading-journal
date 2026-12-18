// Weekly review of the Sim1 trade roster (user 2026-12-05: "review them weekly to make sure positive ev setups are firing in sim1"; design + frozen rules in
// docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 6, register row 319). COUNTS, execution facts (entry time, fill gap) and status words only: no result of any setup is read
// here, so the hidden-result tests stay hidden (the queries below never select a resolution, a P&L or an exit). The roster itself is read from the live constant
// (setupEligibility.SIM1_TRADE_ROSTER, hr-022); this module reports and flags, it never changes the roster. Used by scripts/sim1_roster_weekly_review.mjs (the dated weekly
// report + pending-decision flags) and by scripts/learning_monitor_build.mjs (the "Sim1 roster" card in Models, week to date). Every part fails soft.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';
import { SIM1_TRADE_ROSTER } from '../../server/services/setupEligibility.js';
import { fullClosedDates } from '../../server/services/marketCalendar.js';
import { simForwardTestSummary } from './simForwardTestSummary.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const readJson = (rel) => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, rel), 'utf8')); } catch { return null; } };
export const CLEAN_TARGET = 10, CAP_DATE = '2027-01-04', FORWARD_STREAM = 'Globex VWAP fade short';
// The bar to PAY for an evaluation (user 2026-12-06, after the outside review J218): 40 live Sim1 strong open trades (reviewed at 40, again at 60 if a condition is unmet) with the
// real cost per trade measured on those fills, the paper log not WEAKER and the push not GONE. The 10 clean trades in a row stay as the plumbing check only.
export const LIVE_TARGET = 40, LIVE_CAP = 60;
// The fade short's ONE read (scripts/handoff/sim_forward_read.mjs writes this file when it runs; scripts/handoff/fade_short_read_when_due.mjs starts it by itself once 60 entries
// have filled: user's go 2026-12-05). Only the verdict WORD is used here. Pure, so it is tested without files.
export const FORWARD_READ_FILE = 'reports/sim_forward_reads/GLOBEX_VWAP_FADE_SHORT.json';
export function forwardReadMonitor({ toRead, onRoster, read }) {
  if (read?.verdict) {
    const back = /SHADOW/i.test(read.verdict);
    return { status: String(read.verdict).toUpperCase(), due: false, flag: back && onRoster ? { level: 'DUE', key: 'gvfs_back_to_shadow',
      text: 'Globex VWAP fade short: its one read says BACK TO SHADOW and it is still on the roster. The user\'s go to take it off is on file (2026-12-05): do it at a flat restart (steps: docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 12).' } : null };
  }
  if (toRead === 0) {
    return { status: 'READ DUE', due: true, flag: onRoster ? { level: 'DUE', key: 'due_gvfs',
      text: 'Globex VWAP fade short has its 60 filled entries and no read on file. The go was given 2026-12-05 and a 15-minute job runs the read once: check scratch/fade_short_read_when_due.log; if it never started, run scripts/handoff/sim_forward_read.mjs once.' } : null };
  }
  return { status: 'COUNTING', due: false, flag: null };
}
const STRONG = (t) => String(t).startsWith('STRONG_OPEN_');
const dirOf = (t) => (/_LONG/.test(t) ? 1 : /_SHORT/.test(t) ? -1 : 0);

// One review week = Sunday 18:00 ET to Friday 17:00 ET. `at` (naive ET text) picks the week that contains it; null = now. A Saturday or Sunday-morning run reads the week just ended.
export async function weekWindow(at = null, queryFn = query) {
  const r = (await queryFn(`WITH t AS (SELECT COALESCE($1::timestamp, LOCALTIMESTAMP) AS ts)
    SELECT (date_trunc('week', ts + interval '6 hours') - interval '6 hours')::text AS start, (date_trunc('week', ts + interval '6 hours') - interval '6 hours' + interval '4 days 23 hours')::text AS end,
           LEAST(ts, date_trunc('week', ts + interval '6 hours') - interval '6 hours' + interval '4 days 23 hours')::text AS through, ts::text AS at FROM t`, [at])).rows[0];
  return { start: r.start.slice(0, 19), end: r.end.slice(0, 19), through: r.through.slice(0, 19), at: r.at.slice(0, 19), complete: r.at >= r.end };
}

const ROSTER_ROWS_SQL = `
  SELECT a.id, a.setup_type, a.origin_status, a.suppression_reason, a.fired_at::text AS fired_at, a.trade_date::text AS trade_date, a.entry_zone_low::float AS ref_px,
         e.status AS entry_status, e.order_type, e.avg_fill_price::float AS fill_px, e.submitted_at::text AS submitted_at, e.client_order_id,
         CASE WHEN e.latest_transaction_time > 1e9 THEN (to_timestamp(e.latest_transaction_time) AT TIME ZONE 'America/New_York')::text END AS broker_time,
         (SELECT COUNT(*)::int FROM order_placements s WHERE s.setup_id = a.id AND s.purpose = 'STOP') AS stops,
         (SELECT gc.gate_reason FROM gated_candidates gc WHERE gc.gate_name IN ('SIERRA_ENTRY_SKIP', 'SHADOW_CAUSE') AND gc.setup_type = a.setup_type AND gc.gate_reason LIKE 'setup_id=' || a.id || ' %' ORDER BY gc.id DESC LIMIT 1) AS skip_reason   -- SHADOW_CAUSE: why a row was written log-only (e.g. the RTH-hours copy of the Globex VWAP fade)
  FROM active_setups a LEFT JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY'
  WHERE a.setup_type = ANY($3) AND a.fired_at >= $1::timestamp AND a.fired_at < $2::timestamp AND a.origin_status IN ('ACTIVE', 'SHADOW')
    AND COALESCE(a.is_cluster_primary, true) AND COALESCE(a.resolution_method, '') <> 'BACKFILL'
  ORDER BY a.fired_at, a.id`;

// One strong-open row -> its execution facts (never its result). clean = a market entry that filled before 10:00:00 and has a stop.
export function strongOpenExecution(r) {
  const filled = r.entry_status === 'FILLED' && Number.isFinite(r.fill_px), when = r.broker_time || r.submitted_at || null, hhmmss = when ? String(when).slice(11, 19) : null;
  const before10 = hhmmss != null && hhmmss < '10:00:00', market = /MARKET|^1$/.test(String(r.order_type || '')), d = dirOf(r.setup_type);
  const gapPts = filled && Number.isFinite(r.ref_px) && d ? Math.round((r.fill_px - r.ref_px) * d * 100) / 100 : null;   // + = filled worse than the 09:58 close
  const traded = r.entry_status != null;
  return { date: r.trade_date, side: d > 0 ? 'LONG' : 'SHORT', traded, filled, entryAt: hhmmss, before10, market, stops: r.stops || 0, gapPts,
    clean: traded && filled && before10 && market && (r.stops || 0) >= 1, skipped: !traded ? (r.suppression_reason || (r.skip_reason ? String(r.skip_reason).replace(/^setup_id=\d+\s+/, '').slice(0, 90) : null)) : null };
}
// Clean trades in a row, counted back from the latest TRADE; an event that was skipped for a recorded reason is not a trade and does not break the run.
// The long retest add-on's go-live (the 2026-12-08 10:54 ET flat restart, commit b0ba36fc): breaks detected before it have no BREAK_RETEST_ row by design.
export const RETEST_LIVE_AT = '2026-12-08 10:55:00';
export function cleanStreak(execs) {
  let n = 0;
  for (const e of [...execs].reverse()) { if (!e.traded) continue; if (!e.clean) break; n++; }
  return n;
}

// From when an entry order of `type` counts as a leak: the roster's start, or, for a type that was on the roster and left it, the moment it left (its orders before that
// were the roster's own). Pure.
export function leakFrom(type, liveFrom, left = SIM1_TRADE_ROSTER.left) {
  const u = left?.get?.(type)?.until;
  return u && u > liveFrom ? u : liveFrom;
}

export async function sim1RosterReview({ at = null, queryFn = query } = {}) {
  const roster = [...SIM1_TRADE_ROSTER.types.entries()].map(([type, m]) => ({ type, ...m })), types = roster.map((r) => r.type);
  const win = await weekWindow(at, queryFn), liveFrom = `${SIM1_TRADE_ROSTER.addedDate} 00:00:00`, flags = [];
  const flag = (level, key, text) => flags.push({ level, key, text });
  if (!SIM1_TRADE_ROSTER.enabled) flag('FAIL', 'roster_off', 'The roster switch is OFF in the code: Sim1 is back on the main model.');

  // 1. Only the roster traded: every Sim1 entry order of the week by setup; an order from a type off the roster (sent after the roster went live) is a leak. A type that was on
  // the roster and left it (SIM1_TRADE_ROSTER.left) leaks only from the moment it left.
  const leftTypes = [...(SIM1_TRADE_ROSTER.left?.keys?.() || [])];
  const ord = (await queryFn(`SELECT a.setup_type, COUNT(*)::int AS orders, COUNT(*) FILTER (WHERE o.status = 'FILLED' OR COALESCE(o.filled_quantity, 0) > 0)::int AS filled,
      COUNT(*) FILTER (WHERE o.submitted_at >= COALESCE(lf.until, $3::timestamp))::int AS after_live
    FROM order_placements o JOIN active_setups a ON a.id = o.setup_id
      LEFT JOIN unnest($4::text[], $5::timestamp[]) AS lf(t, until) ON lf.t = a.setup_type
    WHERE o.purpose = 'ENTRY' AND o.submitted_at >= $1::timestamp AND o.submitted_at < $2::timestamp GROUP BY 1 ORDER BY 2 DESC`, [win.start, win.end, liveFrom, leftTypes, leftTypes.map((t) => leakFrom(t, liveFrom))])).rows;
  const leaks = ord.filter((o) => !types.includes(o.setup_type) && o.after_live > 0).map((o) => ({ type: o.setup_type, orders: o.after_live }));
  for (const l of leaks) flag('FAIL', 'leak', `LEAK: ${l.orders} Sim1 entry order${l.orders === 1 ? '' : 's'} from ${l.type}, which is not on the roster.`);

  // 2. The roster did trade: triggers, orders, fills, and each miss with its recorded reason.
  const rows = (await queryFn(ROSTER_ROWS_SQL, [win.start, win.end, types])).rows;
  const perType = roster.map((r) => {
    const mine = rows.filter((x) => x.setup_type === r.type), ordered = mine.filter((x) => x.entry_status != null), misses = {};
    for (const x of mine.filter((y) => y.entry_status == null)) {
      const why = x.suppression_reason || (x.skip_reason ? String(x.skip_reason).replace(/^setup_id=\d+\s+/, '').split(/\s+\(/)[0].slice(0, 70) : null) || 'NO RECORDED REASON';
      misses[why] = (misses[why] || 0) + 1;
    }
    if (misses['NO RECORDED REASON']) flag('FAIL', 'missed', `${r.type}: ${misses['NO RECORDED REASON']} trigger${misses['NO RECORDED REASON'] === 1 ? '' : 's'} with no order and no recorded reason.`);
    return { type: r.type, name: r.name, why: r.why, leaves: r.leaves, row: r.row, triggers: mine.length, orders: ordered.length, fills: ordered.filter((x) => x.entry_status === 'FILLED').length,
      misses: Object.entries(misses).map(([reason, count]) => ({ reason, count })) };
  });

  // 3. The strong open: did the 09:58:30 reader run every session, and how did each entry execute (all rows since the roster went live, for the clean run).
  const closed = new Set(fullClosedDates());
  const ev = (await queryFn(`SELECT trade_date::text AS d, action, state, link_status FROM open_half_hour_events WHERE fired_at >= $1::timestamp AND fired_at < $2::timestamp ORDER BY fired_at`, [win.start, win.end]).catch(() => ({ rows: [] }))).rows;
  const days = (await queryFn(`SELECT d::date::text AS d FROM generate_series($1::timestamp + interval '1 day', $2::timestamp, interval '1 day') d WHERE EXTRACT(dow FROM d) BETWEEN 1 AND 5 AND d::date <= $3::timestamp::date
      AND ($3::timestamp::date > d::date OR $3::timestamp::time >= time '10:05')`, [win.start, win.end, win.through])).rows.map((r) => r.d).filter((d) => !closed.has(d) && d >= SIM1_TRADE_ROSTER.addedDate);
  const evDays = new Set(ev.map((e) => e.d)), noReader = days.filter((d) => !evDays.has(d));
  if (noReader.length) flag('FAIL', 'reader', `The strong open's 09:58:30 reader left no record on ${noReader.join(', ')} (it writes one row every session, trade or not).`);
  const allSo = (await queryFn(ROSTER_ROWS_SQL, [liveFrom, win.end, types.filter(STRONG)])).rows.map(strongOpenExecution);
  const weekSo = allSo.filter((e) => e.date >= win.start.slice(0, 10)), notClean = weekSo.filter((e) => e.traded && !e.clean);
  for (const e of notClean) flag('FAIL', 'so_exec', `Strong open ${e.date} ${e.side}: not a clean trade (${!e.filled ? 'entry not filled' : !e.before10 ? `filled at ${e.entryAt}, after 10:00:00` : !e.market ? 'entry was not a market order' : 'no stop on record'}).`);
  const gaps = allSo.filter((e) => e.gapPts != null).map((e) => e.gapPts);
  const strongOpen = { sessions: days.length, readerRows: ev.length, signals: ev.filter((e) => e.action === 'LONG' || e.action === 'SHORT').length, noTrade: ev.filter((e) => e.action !== 'LONG' && e.action !== 'SHORT').length,
    entries: weekSo, cleanStreak: cleanStreak(allSo), cleanTarget: CLEAN_TARGET, liveTarget: LIVE_TARGET, liveCap: LIVE_CAP, tradesSinceLive: allSo.filter((e) => e.traded).length,
    gapMedianPts: gaps.length ? [...gaps].sort((a, b) => a - b)[Math.floor(gaps.length / 2)] : null, gapWorstPts: gaps.length ? Math.max(...gaps) : null };

  // 3b. Break and run (register row 328): the service writes ONE reading per range per session whatever the state, and a break to trade (OK) must have its row
  // (ACTIVE, or a SHADOW twin with the recorded reason; cv-127). Counts and states only: no result is read.
  const brSince = SIM1_TRADE_ROSTER.types.get('BREAK_RUN_ON_LONG')?.since || null;
  let breakRun = null;
  if (brSince) {
    const bre = (await queryFn(`SELECT trade_date::text AS d, range_kind, state, link_status, (setup_id IS NOT NULL) AS has_row, dir,
          (detected_at >= $3::timestamp) AS retest_due,   -- the long retest add-on (BREAK_RETEST_, register row 387) writes its own row beside every LONG break that has one
          EXISTS (SELECT 1 FROM active_setups a WHERE a.trade_date = break_run_events.trade_date AND a.fired_at = break_run_events.fired_at AND a.setup_type = 'BREAK_RETEST_' || break_run_events.range_kind || '_LONG') AS has_retest
        FROM break_run_events
        WHERE trade_date >= $1::timestamp::date AND trade_date <= $2::timestamp::date ORDER BY trade_date, range_kind`, [win.start, win.through, RETEST_LIVE_AT]).catch(() => ({ rows: [] }))).rows;
    const brDays = (await queryFn(`SELECT d::date::text AS d FROM generate_series($1::timestamp + interval '1 day', $2::timestamp, interval '1 day') d WHERE EXTRACT(dow FROM d) BETWEEN 1 AND 5 AND d::date <= $3::timestamp::date
        AND ($3::timestamp::date > d::date OR $3::timestamp::time >= time '15:10')`, [win.start, win.end, win.through]).catch(() => ({ rows: [] }))).rows.map((r) => r.d).filter((d) => !closed.has(d) && d >= brSince);
    const perDay = new Map(); for (const e of bre) perDay.set(e.d, (perDay.get(e.d) || 0) + 1);
    const thin = brDays.filter((d) => (perDay.get(d) || 0) < 2);
    if (thin.length) flag('FAIL', 'br_reader', `Break and run left fewer than two readings on ${thin.join(', ')} (it writes one per range every session, trade or not).`);
    const okRows = bre.filter((e) => e.state === 'OK'), unlinked = okRows.filter((e) => !e.has_row);
    if (unlinked.length) flag('FAIL', 'br_unlinked', `Break and run: ${unlinked.length} break${unlinked.length === 1 ? '' : 's'} with no row on record (${unlinked.map((e) => `${e.d} ${e.range_kind} ${e.link_status || 'not linked'}`).join(', ')}).`);
    // cv-127 for the add-on: a LONG break that has its own row (ACTIVE or a SHADOW twin) and was detected after the add-on went live must also have its BREAK_RETEST_ row.
    const noRetest = okRows.filter((e) => Number(e.dir) === 1 && e.has_row && e.retest_due && !e.has_retest);
    if (noRetest.length) flag('FAIL', 'br_retest_missing', `Break and run: ${noRetest.length} long break${noRetest.length === 1 ? '' : 's'} with no retest add-on row (${noRetest.map((e) => `${e.d} ${e.range_kind}`).join(', ')}).`);
    const tally = (xs, f) => Object.entries(xs.reduce((a, x) => { const k = f(x); a[k] = (a[k] || 0) + 1; return a; }, {})).map(([k, n]) => ({ k, n }));
    const longDue = okRows.filter((e) => Number(e.dir) === 1 && e.has_row && e.retest_due);
    breakRun = { retest: { liveAt: RETEST_LIVE_AT, longBreaks: longDue.length, withRow: longDue.filter((e) => e.has_retest).length }, since: brSince, sessions: brDays.length, readings: bre.length, states: tally(bre, (e) => e.state), breaks: okRows.length, ordered: okRows.filter((e) => e.link_status === 'LINKED').length,
      notOrdered: tally(okRows.filter((e) => e.link_status !== 'LINKED'), (e) => e.link_status || 'not linked') };
  }

  // 4. Is each roster setup still worth trading: its own frozen monitor's status word (counts files written by the nightly runners; no result field is read).
  const fsc = readJson('public/forward_shadow_counts.json') || {}, pl = fsc.openHalfHour || null, pp = fsc.openHalfHourPush || null, vc = fsc.volControlPaper || null;
  const lastRead = (x) => (x && Array.isArray(x.reads_done) && x.reads_done.length ? x.reads_done[x.reads_done.length - 1] : null);
  const word = (x) => { const r = lastRead(x); return r ? String(r.zone || r.status || r.verdict || 'READ').toUpperCase() : null; };
  const monitors = [
    { key: 'paper_log', name: 'Strong open: paper log', count: pl?.n ?? null, target: pl?.target ?? null, status: word(pl) || (pl ? 'NO READ YET' : 'NO DATA'), due: Boolean(pl?.ready_for_read) },
    { key: 'push', name: 'Strong open: 10:00 push count', count: pp?.days ?? null, target: pp?.target ?? null, status: word(pp) || (pp ? 'NO READ YET' : 'NO DATA'), due: Boolean(pp?.ready_for_read) },
    // 2026-12-16: the vol-control close trial (row 400) is judged by its paper log's one read at 60 NQ trades; its count was on no surface before.
    { key: 'vol_control', name: 'Vol-control close: paper log (NQ trades)', count: vc?.n ?? null, target: vc?.target ?? null, status: vc?.read_done ? 'READ DONE' : (vc ? 'NO READ YET' : 'NO DATA'), due: Boolean(vc?.ready_for_read) },
  ];
  for (const m of monitors) {
    if (m.due) flag('DUE', `due_${m.key}`, `${m.name}: its read is due (${m.count} of ${m.target}). One read, by its frozen rule.`);
    if (/WEAKER|NEGATIVE|GONE/.test(m.status)) flag('FAIL', `status_${m.key}`, `${m.name} reads ${m.status}: by its frozen rule the strong open comes off the roster. Tell the user.`);
  }
  let forward = null;
  try {
    const s = await simForwardTestSummary(queryFn), g = s.streams.find((x) => x.name === FORWARD_STREAM);
    forward = { streams: s.streams.map((x) => ({ name: x.name, filled: x.resolved_filled ?? 0, readAt: x.readAt || s.readAt, toRead: x.toRead, onRoster: x.types.some((t) => types.includes(t)), left: x.types.some((t) => leftTypes.includes(t)) })), capDate: CAP_DATE };
    if (g) {
      const fr = forwardReadMonitor({ toRead: g.toRead, onRoster: types.includes('GLOBEX_VWAP_FADE_SHORT'), read: readJson(FORWARD_READ_FILE) });
      monitors.push({ key: 'gvfs', name: 'Globex VWAP fade short: fills toward its one read', count: g.resolved_filled ?? 0, target: g.readAt || s.readAt, status: fr.status, due: fr.due });
      if (fr.flag) flag(fr.flag.level, fr.flag.key, fr.flag.text);
    }
  } catch (e) { forward = { error: e.message }; }

  // 5. The bench: everything that fired and only logged.
  const bench = (await queryFn(`SELECT setup_type, COUNT(*)::int AS n FROM active_setups WHERE fired_at >= $1::timestamp AND fired_at < $2::timestamp AND origin_status IN ('ACTIVE', 'SHADOW')
      AND COALESCE(is_cluster_primary, true) AND COALESCE(resolution_method, '') <> 'BACKFILL' AND NOT (setup_type = ANY($3))
      AND NOT EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = active_setups.id AND o.purpose = 'ENTRY') GROUP BY 1 ORDER BY 2 DESC`, [win.start, win.end, types])).rows;   // a row that ordered (a type before it left the roster) did not 'only log'

  // Can the roster trade right now (a disarmed switch or a dead order link stops everything, whatever the roster says).
  const ks = readJson('scratch/sierra_chart_kill_switch.json');
  const armed = ks ? ks.armed === true : null;
  if (armed === false) flag('WATCH', 'disarmed', `Sim1 is DISARMED now (${ks.haltedReason || 'no reason recorded'}): no roster setup can trade until the Sierra order link is back and it re-arms.`);

  const fails = flags.filter((f) => f.level === 'FAIL').length, due = flags.filter((f) => f.level === 'DUE').length;
  return { state: 'OK', generatedAt: new Date().toISOString(), week: win, rosterEnabled: SIM1_TRADE_ROSTER.enabled, rosterSince: SIM1_TRADE_ROSTER.addedDate, roster: perType,
    orders: ord.map((o) => ({ type: o.setup_type, orders: o.orders, filled: o.filled, onRoster: types.includes(o.setup_type), afterLeft: o.after_live,
      leftAt: SIM1_TRADE_ROSTER.left?.get?.(o.setup_type)?.until || null })), leaks, strongOpen, breakRun, monitors, forward,
    bench: { types: bench.length, fires: bench.reduce((a, b) => a + b.n, 0), top: bench.slice(0, 8).map((b) => ({ type: b.setup_type, fires: b.n })) }, armed, flags,
    tree: ['All clear: no action; nothing joins or leaves the roster from this review.', 'A leak (an order from a setup off the roster): find the path and close it the same day.',
      'A trigger with no order and no recorded reason, or a session with no reader record: fix the cause before the next session.', 'READ DUE: the strong open monitors need the user\'s go for their one read; the fade short\'s go is on file and its read starts by itself. BACK TO SHADOW: taking it off the roster needs the user\'s go and a flat restart.',
      'A monitor reads WEAKER, NEGATIVE or GONE: that setup comes off the roster by its own rule and the user is told.', 'Six weeks with no roster trigger at all: check the reader and the Sierra link, then the trigger rate against history.',
      'A setup joins only by a pre-registered test that holds on a period it was not chosen on, or by passing its own registered forward read; never from a good week on the bench.'],
    verdict: fails ? `${fails} FAIL` : due ? `${due} DUE` : 'ALL CLEAR',
    next: fails ? 'Fix each FAIL before the next session (a leak: find the path and close it; a missed trigger: fix its cause).' : due ? 'See each DUE line: a read that is due, or a verdict that needs the user\'s go to act on.' : 'No action. Nothing joins or leaves the roster from this report (rules: docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 5).' };
}

export function renderReview(r) {
  const L = [], w = r.week;
  L.push(`SIM1 ROSTER REVIEW, week ${w.start.slice(0, 16)} to ${w.end.slice(0, 16)} ET${w.complete ? '' : ` (to date, through ${w.through.slice(0, 16)})`}`, `Verdict: ${r.verdict}. ${r.next}`, '');
  if (r.flags.length) { L.push('FLAGS'); for (const f of r.flags) L.push(`  [${f.level}] ${f.text}`); L.push(''); }
  L.push('1. WHAT TRADED (Sim1 entry orders this week)');
  if (!r.orders.length) L.push('  none'); for (const o of r.orders) L.push(`  ${o.type}: ${o.orders} order${o.orders === 1 ? '' : 's'}, ${o.filled} filled${o.onRoster ? '' : o.leftAt && !o.afterLeft ? `   (left the roster ${o.leftAt.slice(0, 16)}; all sent before it left)` : '   <-- NOT ON THE ROSTER'}`);
  L.push('', '2. THE ROSTER');
  for (const t of r.roster) L.push(`  ${t.type}: ${t.triggers} trigger${t.triggers === 1 ? '' : 's'}, ${t.orders} order${t.orders === 1 ? '' : 's'}, ${t.fills} filled${t.misses.length ? '; not traded: ' + t.misses.map((m) => `${m.count} x ${m.reason}`).join(', ') : ''}`,
    `      trades because: ${t.why}. Leaves when: ${t.leaves}.`);
  const s = r.strongOpen;
  L.push('', '3. THE STRONG OPEN, EXECUTION', `  sessions ${s.sessions}, reader records ${s.readerRows} (${s.signals} signal${s.signals === 1 ? '' : 's'}, ${s.noTrade} no-trade); clean trades in a row ${s.cleanStreak} of ${s.cleanTarget} (the plumbing check only)`,
    `  live trades toward the evaluation bar: ${s.tradesSinceLive} of ${s.liveTarget} (bar: ${s.liveTarget} to ${s.liveCap} live trades with measured costs, paper log not WEAKER, push not GONE)`);
  for (const e of s.entries) L.push(e.traded ? `  ${e.date} ${e.side}: ${e.filled ? `filled ${e.entryAt}${e.before10 ? '' : ' (AFTER 10:00:00)'}, gap ${e.gapPts == null ? 'n/a' : (e.gapPts >= 0 ? '+' : '') + e.gapPts + ' pt vs the 09:58 close'}` : 'NOT FILLED'}, stops ${e.stops}: ${e.clean ? 'clean' : 'NOT CLEAN'}` : `  ${e.date} ${e.side}: not traded (${e.skipped || 'no recorded reason'})`);
  if (s.gapMedianPts != null) L.push(`  fill gap since it went live: middle ${s.gapMedianPts} pt, worst ${s.gapWorstPts} pt (plain market order, no collar)`);
  const b = r.breakRun;
  if (b) L.push('', '3b. BREAK AND RUN, THE SERVICE\'S RECORD (counts only; judged by its paper log, one read)', `  sessions ${b.sessions}, readings ${b.readings} (${b.states.map((x) => `${x.n} x ${x.k}`).join(', ') || 'none yet'}); breaks to trade ${b.breaks}: ${b.ordered} ordered${b.notOrdered.length ? ', not ordered: ' + b.notOrdered.map((x) => `${x.n} x ${x.k}`).join(', ') : ''}${b.retest ? `; long breaks since the retest add-on ${b.retest.longBreaks}, with their retest row ${b.retest.withRow}` : ''}`);
  L.push('', '4. STILL WORTH TRADING? (each setup\'s own frozen monitor; no result is read here)');
  for (const m of r.monitors) L.push(`  ${m.name}: ${m.count ?? 'n/a'}${m.target ? ' of ' + m.target : ''}, ${m.status}`);
  L.push('', `5. THE BENCH: ${r.bench.fires} log-only fires from ${r.bench.types} setups` + (r.bench.top.length ? ' (most: ' + r.bench.top.map((b) => `${b.type} ${b.fires}`).join(', ') + ')' : ''));
  if (r.forward?.streams) L.push(`  hidden-result tests off the roster (counts frozen, sorted on ${r.forward.capDate}): ` + r.forward.streams.filter((x) => !x.onRoster && !x.left).map((x) => `${x.name} ${x.filled}`).join(', '));
  L.push('', '6. THE ACCOUNT: no total is printed. With one or two hidden-result setups trading, the week\'s total would be their own result; the balance is in Sierra.', '',
    `Sim1 armed now: ${r.armed == null ? 'unknown' : r.armed ? 'yes' : 'NO'}. Roster: ${r.rosterEnabled ? 'on' : 'OFF'} since ${r.rosterSince}.`);
  return L.join('\n') + '\n';
}
