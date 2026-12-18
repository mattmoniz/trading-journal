#!/usr/bin/env node
// Edge machine build item 2 (docs/EDGE_MACHINE_DESIGN_20261217.md sections 8, 11, 12): the ONE weekly page + the machine's heartbeat check.
//   A. Heartbeat: every edge-machine nightly check (live_attestations rows named edge_machine_%) must have a row for each of the last trading sessions; a missing
//      row = the job did not run (a silent monitor is worse than none, hr-001). Status words per day.
//   B. Seat health: layer B's latest page (reports/edge_machine/plumbing_latest.json): open faults, warnings, acknowledged items, silent / switched-off seats.
//   C. Pipeline (the supply side, section 8): Sim1 roster seats ordering vs paper-only vs silent; forward paper logs; watch-list verdicts; mining registry stages;
//      looks and claims logged this week (search activity, by kind / status).
//   D. Decisions waiting on the user (OPEN_DECISION, PENDING), edge-machine ones first.
//   E. The 1 to 3 month range outlook (build item 2c, reports/edge_machine/outlook_latest.json; printed before D so the decisions stay last).
// Reads NO result of any blind seat or paper log (counts, words and statuses only). Writes reports/edge_machine/weekly_<date>.txt + live_attestations 'edge_machine_weekly'.
// Usage: node scripts/edge_machine/weekly_page.mjs [--dry] [--force]   (without --force it writes only on Fridays, ET; the nightly job calls it every weekday)
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const dry = process.argv.includes('--dry'), force = process.argv.includes('--force');
const readJson = (p) => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, p), 'utf8')); } catch { return null; } };

/** Pure: heartbeat table -> per check, the sessions on or after the check's first night with no row (missing) and the status counts. `rows` = [{ check_name, trade_date, status }]. */
export function heartbeat(rows, sessions, checks) {
  return checks.map(({ name: c, since }) => {
    const mine = rows.filter((r) => r.check_name === c); const have = new Set(mine.map((r) => r.trade_date));
    const missing = sessions.filter((d) => d >= since && !have.has(d)); const st = {}; for (const r of mine) st[r.status] = (st[r.status] || 0) + 1;
    return { check: c, since, sessions: sessions.filter((d) => d >= since).length, missing, statuses: st };
  });
}

/** Pure: seats from a layer-B page -> { ordering, paperOnly, silent } lists. */
export function seatBuckets(pl) {
  const seats = pl?.seats || [];
  return { ordering: seats.filter((s) => s.orders > 0).map((s) => s.type), paperOnly: seats.filter((s) => s.fires > 0 && s.orders === 0).map((s) => s.type),
    silent: seats.filter((s) => s.fires === 0).map((s) => s.type) };
}

async function main() {
  const now = (await query(`SELECT CURRENT_DATE::text AS d, EXTRACT(ISODOW FROM CURRENT_DATE)::int AS dow`)).rows[0];
  if (!force && now.dow !== 5) { console.log(`[weekly_page] ${now.d}: not Friday, nothing written (use --force)`); return; }
  const sessions = (await query(`SELECT DISTINCT to_char(ts, 'YYYY-MM-DD') AS d FROM price_bars_primary WHERE ts >= (CURRENT_DATE - interval '14 days') AND ts < (CURRENT_DATE + 1)
     AND ts::time >= '09:30' AND ts::time < '16:00' ORDER BY 1 DESC LIMIT 5`)).rows.map((x) => x.d).reverse();
  const hbRows = (await query(`SELECT check_name, trade_date::text AS trade_date, status FROM live_attestations WHERE check_name LIKE 'edge\\_machine\\_%' AND trade_date >= $1::date`, [sessions[0]])).rows;
  const checks = [{ name: 'edge_machine_plumbing', since: '2026-12-17' }, { name: 'edge_machine_outlook', since: '2026-12-18' }, { name: 'edge_machine_book_alarm', since: '2026-12-18' }, { name: 'edge_machine_seat_alarm', since: '2026-12-18' }, { name: 'edge_machine_miner', since: '2026-12-18' }, { name: 'edge_machine_scoreboard', since: '2026-12-18' }];   // add each new edge-machine nightly check here when it ships (since = its first night)
  const hb = heartbeat(hbRows, sessions, checks);
  const pl = readJson('reports/edge_machine/plumbing_latest.json'); const sb = seatBuckets(pl);
  const fsc = readJson('public/forward_shadow_counts.json'); const wl = [readJson('public/watch_list.json'), readJson('public/watch_list_c2.json')].filter(Boolean);
  const wlVerdicts = {}; for (const w of wl) for (const m of w.members || []) wlVerdicts[m.verdict] = (wlVerdicts[m.verdict] || 0) + 1;
  const mining = (await query(`SELECT stage, COUNT(*)::int AS n FROM mining_candidates GROUP BY 1 ORDER BY 1`)).rows;
  const looks = (await query(`SELECT window_kind AS k, COUNT(*)::int AS n FROM research_looks WHERE logged_at >= CURRENT_DATE - 7 GROUP BY 1 ORDER BY 2 DESC`)).rows;
  const claims = (await query(`SELECT x.st, COUNT(*)::int AS n FROM (SELECT DISTINCT ON (signal_name) signal_name, notes::jsonb->>'status' AS st FROM performance_audit
     WHERE signal_type = 'RESEARCH_CLAIM' ORDER BY signal_name, run_date DESC, id DESC) x
     JOIN (SELECT signal_name, MIN(created_at) AS first_at FROM performance_audit WHERE signal_type = 'RESEARCH_CLAIM' GROUP BY 1) f USING (signal_name)
     WHERE f.first_at >= CURRENT_DATE - 7 GROUP BY 1 ORDER BY 2 DESC`)).rows;   // hr-009: dedup first, filter after; 'new this week' = first recorded this week (re-checks excluded)
  const dec = (await query(`SELECT signal_name AS slug, notes::jsonb->>'priority' AS pr, notes::jsonb->>'source_file' AS src FROM (SELECT DISTINCT ON (signal_name) signal_name, notes FROM performance_audit
     WHERE signal_type = 'OPEN_DECISION' ORDER BY signal_name, run_date DESC, id DESC) x WHERE notes::jsonb->>'status' = 'PENDING'`)).rows;
  const emDec = dec.filter((d) => /edge_machine|plumbing/.test(String(d.src) + d.slug));
  const L = [`EDGE MACHINE WEEKLY PAGE, week to ${now.d}. Counts, words and statuses only: no result of any blind seat or paper log is read.`, ''];
  L.push('A. The machine\'s own heartbeat (last 5 sessions)');
  for (const h of hb) L.push(`  ${h.check} (since ${h.since}, ${h.sessions} session${h.sessions === 1 ? '' : 's'}): ${h.missing.length ? `MISSING on ${h.missing.join(', ')}` : 'ran every session'}; statuses ${JSON.stringify(h.statuses)}`);
  L.push('', 'B. Seat health (layer B, last 10 sessions)');
  if (!pl) L.push('  no layer-B page found (reports/edge_machine/plumbing_latest.json): the nightly step did not run');
  else {
    L.push(`  window ${pl.from}..${pl.to}: fires ${pl.counts.fires}, orders ${pl.counts.orders}, filled ${pl.counts.filled}; open faults ${pl.counts.faults}, warnings ${pl.counts.warns}, acknowledged ${pl.counts.acked ?? 0}`);
    for (const i of pl.issues.filter((x) => x.level === 'FAULT' || x.level === 'WARN')) L.push(`  [${i.level}] ${i.text}`);
    L.push(`  seats ordering: ${sb.ordering.length}; fired but paper only: ${sb.paperOnly.length} (${sb.paperOnly.join(', ') || '-'}); silent: ${sb.silent.length}`);
  }
  L.push('', 'C. Pipeline (supply side)');
  L.push(`  Sim1 roster seats: ${pl?.seats?.length ?? '?'} (ordering ${sb.ordering.length}, paper only ${sb.paperOnly.length}, silent ${sb.silent.length})`);
  L.push(`  forward paper logs: ${fsc ? Object.keys(fsc).length : '?'}; watch list verdicts: ${JSON.stringify(wlVerdicts)}`);
  const mn = readJson('reports/edge_machine/miner_latest.json');
  L.push(`  mining registry: ${mining.length ? mining.map((m) => `${m.stage} ${m.n}`).join(', ') : 'empty'}; conveyor ${mn ? `${mn.status}: slots ${mn.slots ? `${mn.slots.used} of ${mn.slots.cap} (${mn.slots.free} free)` : '?'}, waiting ${mn.waiting.length}, parked tonight ${mn.parked.length}, ready to fill ${mn.ready_to_fill}${mn.notes.length ? `; ${mn.notes.join('; ')}` : ''}` : 'did not run'}`);
  L.push(`  looks logged this week: ${looks.map((x) => `${x.k} ${x.n}`).join(', ') || 'none'}; NEW claims this week: ${claims.map((x) => `${x.st} ${x.n}`).join(', ') || 'none'}`);
  const ba = readJson('reports/edge_machine/book_alarm_latest.json');   // build item 4: layer C, report-only (row 687)
  L.push('', 'F. Book alarm (layer C, report only: it cuts nothing; row 687 found it cannot act inside an evaluation)');
  L.push(ba ? `  ${ba.word} (S ${ba.S == null ? '-' : ba.S.toFixed(1)} vs ${ba.h1} / ${ba.h2}; ${ba.sessions} sessions, ${ba.trade_days} with trades, ${ba.trades} real trades since ${ba.since}). Pooled only: no seat's result is shown.`
    : '  no book alarm found (reports/edge_machine/book_alarm_latest.json): the nightly step did not run');
  const sa = readJson('reports/edge_machine/seat_alarm_latest.json');   // build item 6: layer D, report-only harm words
  L.push('', 'G. Seat alarm (layer D, report only: HARM = losing clearly more than a zero-edge seat after costs; words and counts only)');
  if (!sa) L.push('  no seat alarm found (reports/edge_machine/seat_alarm_latest.json): the nightly step did not run');
  else {
    const ws = Object.entries(sa.seats || {}); const cnt = (w) => ws.filter(([, v]) => v.word === w).length;
    L.push(`  HARM ${cnt('HARM')}${sa.harm?.length ? ` (${sa.harm.join(', ')})` : ''}, OK ${cnt('OK')}, THIN ${cnt('THIN')} (under ${ws[0]?.[1]?.needs ?? '?'} real trades) of ${ws.length} seats with real trades since ${sa.since}`);
  }
  const scb = readJson('reports/edge_machine/scoreboard_latest.json');   // plan section 1b scoreboard (scoreboard.py): words only, every live seat is blind
  L.push('', 'H. Scoreboard: the pooled live book against what it should do (words only; docs/EDGE_MACHINE_SCOREBOARD_PREREG_20261218.md)');
  if (!scb) L.push('  no scoreboard found (reports/edge_machine/scoreboard_latest.json): the nightly step did not run');
  else {
    L.push(`  ${scb.n_sessions} sessions since ${scb.since}: ${scb.word}; drawdown ${scb.drawdown}; live up weeks: ${scb.live_up_weeks}`);
    const ex = scb.expected || {}; for (const [k, v] of Object.entries(ex)) L.push(`  expected (${k.replace('_', ' ')} book, 2016-25 described): average day / daily swing ${v.avg_day_over_swing}, up weeks ${Math.round(v.up_weeks * 100)}%, up months ${Math.round(v.up_months * 100)}%`);
  }
  const ol = readJson('reports/edge_machine/outlook_latest.json');   // build item 2c (range_outlook_monthly.py)
  L.push('', 'E. The 1 to 3 month range outlook (size only, never direction; gates nothing)');
  if (!ol) L.push('  no outlook found (reports/edge_machine/outlook_latest.json): the nightly step did not run');
  else for (const ln of String(ol.text).split('\n').slice(1)) L.push(ln);
  L.push('', `D. Decisions waiting on the user: ${dec.length} pending (${dec.filter((d) => d.pr === 'HIGH').length} HIGH). Edge machine ones:`);
  for (const d of emDec) L.push(`  [${d.pr}] ${d.slug}`); if (!emDec.length) L.push('  none');
  const text = L.join('\n'); console.log(text);
  if (dry) return;
  const dir = path.join(ROOT, 'reports', 'edge_machine'); fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `weekly_${now.d}.txt`), text + '\n');
  const missing = hb.some((h) => h.missing.length), status = missing || !pl ? 'DIVERGENCE' : 'OK';
  await query(`INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES ($1::date, 'edge_machine_weekly', $2, $3::jsonb)
    ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()`,
  [now.d, status, JSON.stringify({ heartbeat: hb, faults: pl?.counts?.faults ?? null, pending: dec.length })]);
}

if (process.argv[1] && process.argv[1].endsWith('weekly_page.mjs')) {
  main().then(() => process.exit(0)).catch((e) => { console.error('[weekly_page] failed:', e.message); process.exit(0); });
}
