// Long-running detector / sidecar heartbeats for the Monitor & Learning health strip (2026-11-18). Why: the liquidity-pull (vacuum) and Argon
// shadow detectors are started by hand (scripts/*/run.sh, setsid nohup), not by systemd, and BOTH died on 2026-11-16 ~23:10 ET; nothing showed it
// for ~32 hours. Read-only: HTTP GET of each daemon's own /health on localhost plus file timestamps; never starts, stops or changes anything.
import fs from 'fs';
import path from 'path';
import { getMarketStatus } from './marketCalendar.js';
import { query } from '../db.js';
import { getGrindUpShadowStatus } from './grindUpShadow.js';
import { getQuietWakeupShadowStatus } from './quietWakeupShadow.js';
import { getOpenHalfHourOrdersStatus } from './openHalfHourOrders.js';
import { getVolControlCloseOrdersStatus } from './volControlCloseOrders.js';
import { getOobOrbOrdersStatus } from './oobOrbOrders.js';
import { getGoldMonthOrdersStatus } from './goldMonthOrders.js';
import { getExpiryWeekOrdersStatus } from './expiryWeekOrders.js';
import { getPropCushionState, getVolRegimeState, PROP_CUSHION_SIZING } from './sierraChart/propCushionSizing.js';
import { getBreakRunOrdersStatus } from './breakRunOrders.js';

const ROOT = process.cwd();
const ET = 'America/New_York';
const etParts = (d = new Date()) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: ET, hour12: false, weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    .formatToParts(d).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, wd: p.weekday, mins: (Number(p.hour) % 24) * 60 + Number(p.minute) };
};

async function getJson(url, ms = 1500) {
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), ms);
  try { const r = await fetch(url, { signal: ctl.signal }); return r.ok ? await r.json() : null; } catch { return null; } finally { clearTimeout(t); }
}

/** Pure: classify one daemon's /health payload (exported for the unit test). */
export function classifyDaemon(h, { expectRunning = true } = {}) {
  if (!h) return { state: expectRunning ? 'DOWN' : 'IDLE', detail: expectRunning ? 'no answer on its health port' : 'off hours' };
  if (h.ok === false || (h.errors ?? 0) > 0 && h.lastError) return { state: 'WARN', detail: `errors ${h.errors}: ${String(h.lastError).slice(0, 80)}` };
  if (h.tickStale) return { state: 'WARN', detail: 'running but its tick feed is stale' };
  return { state: 'OK', detail: `${h.state || 'running'}${h.session ? ` · session ${h.session}` : ''}` };
}

/** Pure: classify vol_clock_live heartbeat (missing/stale > 3 min during an active session = DOWN/RED). */
export function classifyVolClockHeartbeat(hb, ageMin, { duringSession = true, maxAgeMin = 3 } = {}) {
  if (!duringSession) {
    if (hb && ageMin != null && ageMin <= maxAgeMin) {
      return { state: 'IDLE', detail: `idle (${hb.state || 'off hours'})` };
    }
    return { state: 'IDLE', detail: 'off hours' };
  }
  if (!hb || ageMin == null || !Number.isFinite(ageMin) || ageMin > maxAgeMin) {
    const why = ageMin == null || !Number.isFinite(ageMin)
      ? 'heartbeat missing'
      : `heartbeat stale ${ageMin.toFixed(1)} min (> ${maxAgeMin} min)`;
    return { state: 'DOWN', detail: why };
  }
  if (hb.ok === false || (hb.consecutiveErrors ?? 0) > 0) {
    const errCount = hb.errors ?? hb.consecutiveErrors ?? 1;
    const at = hb.lastErrorTs ? ` @ ${String(hb.lastErrorTs).slice(11, 19)}` : '';
    return { state: 'WARN', detail: `errors ${errCount}${at}: ${String(hb.lastError || 'cycle error').slice(0, 80)}` };
  }
  if (hb.state === 'STALE') {
    return { state: 'WARN', detail: `bars stale (${hb.barAgeMin ?? '?'} min)` };
  }
  const recentErr = (hb.errors ?? 0) > 0 ? ` · ${hb.errors} err (10m)` : '';
  return { state: 'OK', detail: `${hb.state || 'LIVE'} · ${hb.openWatched ?? 0} open · ${hb.wouldClose ?? 0} would-close${recentErr}` };
}

const fileAgeMin = (p) => { try { return (Date.now() - fs.statSync(p).mtimeMs) / 60000; } catch { return null; } };
const readJsonFile = (p) => { try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return null; } };

let cache = null;
export async function getDetectorHealth({ nowMs = Date.now(), rootDir = ROOT } = {}) {
  const useCache = rootDir === ROOT && nowMs >= Date.now() - 1000;
  if (useCache && cache && Date.now() - cache.at < 30000) return cache.value;
  const now = etParts(new Date(nowMs)); const weekday = !['Sat', 'Sun'].includes(now.wd);
  const marketWeek = !(now.wd === 'Sat' || (now.wd === 'Fri' && now.mins >= 17 * 60) || (now.wd === 'Sun' && now.mins < 18 * 60));
  const dailyGap = now.mins >= 17 * 60 && now.mins < 18 * 60;
  const holiday = now.mins < 18 * 60 && getMarketStatus(now.date)?.type === 'HOLIDAY';
  const volClockSession = marketWeek && !dailyGap && !holiday;
  const rthWindow = weekday && now.mins >= 9 * 60 + 31 && now.mins <= 15 * 60;
  const [vac, argon, tell, grind, quiet] = await Promise.all([getJson('http://127.0.0.1:8906/health'), getJson('http://127.0.0.1:8905/health'), getJson('http://127.0.0.1:8898/health'), getJson('http://127.0.0.1:8908/health'), getJson('http://127.0.0.1:8911/health')]);
  const items = [
    { key: 'vacuum', name: 'Liquidity pull detector', ...classifyDaemon(vac, { expectRunning: marketWeek }), fix: 'scripts/vacuum_live/run.sh start' },
    { key: 'argon', name: 'Argon pullback detector', ...classifyDaemon(argon, { expectRunning: marketWeek }), fix: 'scripts/argon_vacuum_live/run.sh start' },
    { key: 'tell', name: 'AMT tell sidecar', ...classifyDaemon(tell, { expectRunning: marketWeek }), fix: 'restarts with the server' },
    { key: 'grindUp', name: 'Grind-up detector (shadow)', ...classifyDaemon(grind, { expectRunning: marketWeek }), fix: 'systemctl --user start grind-live.service' },   // 2026-11-30, scripts/grind_up/grind_live.py
    { key: 'quietWakeup', name: 'Quiet wake-up logger (shadow)', ...classifyDaemon(quiet, { expectRunning: marketWeek }), fix: 'systemctl --user start quiet-wakeup-live.service' },   // 2026-12-04, scripts/edge_plan/quiet_wakeup_live.py (row 284, tournament B8)
  ];
  // Vol-clock shadow watcher (J117): heartbeat file written every 60s; missing > 3 min during a session = DOWN (RED).
  const vcPath = path.join(rootDir, 'scratch', 'vol_clock_live', 'heartbeat.json');
  const vcHb = readJsonFile(vcPath);
  const vcAgeMin = vcHb?.epochMs != null ? (nowMs - Number(vcHb.epochMs)) / 60000 : fileAgeMin(vcPath);
  items.push({
    key: 'volClock',
    name: 'Vol-clock watcher (shadow)',
    ...classifyVolClockHeartbeat(vcHb, vcAgeMin, { duringSession: volClockSession }),
    fix: 'systemctl --user start vol-clock-watcher.service',
  });
  // MSM Head 1 live sidecar: systemd timer 09:31-15:00; judged by its own log for today.
  // judged by its per-minute output file (scratch/msm/live/<date>.jsonl); under systemd its text log goes to the journal, not sidecar_<date>.log
  // (FIX 2026-11-18 11:00 ET: the old check read sidecar_<date>.log and showed a false DOWN while the sidecar wrote every minute)
  const sc = path.join(rootDir, 'scratch', 'msm', 'live', `${now.date}.jsonl`); const scAge = fileAgeMin(sc);
  items.push({ key: 'msmSidecar', name: 'Market-state sidecar', fix: 'systemctl --user start msm-sidecar.service',
    ...(rthWindow ? (scAge != null && scAge < 10 ? { state: 'OK', detail: `forecast written ${Math.round(scAge)} min ago` } : { state: 'DOWN', detail: scAge == null ? 'no forecast file for today' : `no forecast for ${Math.round(scAge)} min` })
      : { state: 'IDLE', detail: 'runs 09:31-15:00 ET on weekdays' }) });
  // MSM nightly: last_done should be the latest weekday whose 17:15 run has passed.
  let lastDone = null; try { lastDone = fs.readFileSync(path.join(rootDir, 'scratch', 'msm', 'nightly', 'last_done'), 'utf8').trim(); } catch { /* missing */ }
  const expect = (() => { const d = new Date(`${now.date}T12:00:00Z`); const ok = weekday && now.mins >= 17 * 60 + 45; if (!ok) d.setUTCDate(d.getUTCDate() - 1);
    while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); })();
  items.push({ key: 'msmNightly', name: 'Nightly market-state update', fix: 'scripts/msm/nightly.sh (systemd msm-nightly.timer 17:15 ET)',
    ...(lastDone && lastDone >= expect ? { state: 'OK', detail: `last done ${lastDone}` } : { state: 'DOWN', detail: `last done ${lastDone || 'never'}, expected ${expect}` }) });
  // Grind-up SHADOW (2026-11-30, final review): (1) the nightly audit (live decisions = a replay of the stored ticks) must be FRESH and OK; (2) the server service must turn
  // each live event into its SHADOW row within a minute (a failing INSERT would otherwise silently become SKIPPED_LATE).
  const ga = readJsonFile(path.join(rootDir, 'scratch', 'grind_up', 'audit_latest.json'));
  items.push({ key: 'grindAudit', name: 'Grind-up live = replay (nightly audit)', fix: 'scripts/grind_up/grind_live.py --audit <date>; see grind_live_days.audit_detail',
    ...(ga == null ? { state: 'IDLE', detail: 'no audit yet' }
      : !ga.audit_ok ? { state: 'WARN', detail: `${ga.date}: live ${ga.live_events} vs replay ${ga.replay_events} (mismatch)` }
      : ga.date < expect ? { state: 'WARN', detail: `last audit ${ga.date}, expected ${expect} (did the nightly audit run?)` }
      : { state: 'OK', detail: `${ga.date}: ${ga.live_events ?? 0} live = ${ga.replay_events ?? 0} replay` }) });
  if (rootDir === ROOT) {
    let stuck = null;
    try { stuck = (await query(`SELECT count(*)::int AS n FROM grind_live_events WHERE trade_date = CURRENT_DATE AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0; } catch { stuck = null; }
    const gs = getGrindUpShadowStatus();
    // 2026-12-06 (register row 336): the same service also sends the Sim1 TRIAL order for the day's first on-time event; a self-pause of its orders must be visible here.
    items.push({ key: 'grindShadow', name: 'Grind-up rows and Sim1 trial orders (server)', fix: 'server log [grindUpShadow]; restarts with the server',
      ...(stuck == null ? { state: 'WARN', detail: 'cannot read grind_live_events' }
        : stuck > 0 ? { state: 'WARN', detail: `${stuck} event(s) today not turned into rows after 60 s` }
        : gs.problem ? { state: 'WARN', detail: String(gs.problem).slice(0, 100) }
        : gs.lastError ? { state: 'WARN', detail: `last run failed: ${String(gs.lastError).slice(0, 80)}` }
        : { state: 'OK', detail: `runs ${gs.runs}, linked ${gs.linked}, skipped ${gs.skipped}, trial orders ${gs.orders ? `on (${gs.ordered} sent)` : 'off'}` }) });
  }
  if (rootDir === ROOT) {   // 2026-12-04: QUIET_WAKEUP_ SHADOW rows must appear within a minute of each fresh event (same check as the grind-up one)
    let stuckQ = null;
    try { stuckQ = (await query(`SELECT count(*)::int AS n FROM quiet_wakeup_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0; } catch { stuckQ = null; }
    const qs = getQuietWakeupShadowStatus();
    items.push({ key: 'quietShadow', name: 'Quiet wake-up shadow rows (server)', fix: 'server log [quietWakeupShadow]; restarts with the server',
      ...(stuckQ == null ? { state: 'WARN', detail: 'cannot read quiet_wakeup_events' }
        : stuckQ > 0 ? { state: 'WARN', detail: `${stuckQ} event(s) not turned into SHADOW rows after 60 s` }
        : qs.lastError ? { state: 'WARN', detail: `last run failed: ${String(qs.lastError).slice(0, 80)}` }
        : { state: 'OK', detail: `runs ${qs.runs}, linked ${qs.linked}, skipped ${qs.skipped}` }) });
  }
  if (rootDir === ROOT) {   // 2026-12-05: STRONG_OPEN_ (register row 304): every event the reader writes must be handled within a minute, and a self-pause or a reader failure must be visible
    let stuckH = null, todayH = null;
    try {
      stuckH = (await query(`SELECT count(*)::int AS n FROM open_half_hour_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
      todayH = (await query(`SELECT action, link_status FROM open_half_hour_events WHERE root = 'NQ' AND trade_date = CURRENT_DATE LIMIT 1`)).rows[0] ?? null;
    } catch { stuckH = null; }
    const hs = getOpenHalfHourOrdersStatus();
    items.push({ key: 'openHalfHour', name: 'Opening half hour on Sim1 (09:59 rule)', fix: 'server log [openHalfHourOrders]; restarts with the server',
      ...(stuckH == null ? { state: 'WARN', detail: 'cannot read open_half_hour_events' }
        : stuckH > 0 ? { state: 'WARN', detail: `${stuckH} event(s) not handled after 60 s` }
        : hs.problem ? { state: 'WARN', detail: String(hs.problem).slice(0, 100) }
        : (hs.reader?.lastExit && hs.reader.lastExit !== 'code 0') ? { state: 'WARN', detail: `the 09:59 reader ended with ${String(hs.reader.lastExit).slice(0, 60)}` }
        : { state: 'OK', detail: todayH ? `today: ${todayH.action} (${todayH.link_status ?? 'pending'})` : `no event today yet; ordered ${hs.linked}, skipped ${hs.skipped}` }) });
  }
  if (rootDir === ROOT) {   // 2026-12-08: VOL_CONTROL_CLOSE_ (register row 400, NQ + MES): every event the reader writes must be handled within a minute, and a self-pause or a reader failure must be visible
    let stuckV = null, todayV = [];
    try {
      stuckV = (await query(`SELECT count(*)::int AS n FROM vol_control_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
      todayV = (await query(`SELECT root, action, state, link_status FROM vol_control_events WHERE root IN ('NQ', 'ES') AND trade_date = CURRENT_DATE ORDER BY root DESC`)).rows;
    } catch { stuckV = null; }
    const vs = getVolControlCloseOrdersStatus();
    const readerErr = Object.entries(vs.readers || { NQ: vs.reader }).find(([, r]) => r?.lastExit && r.lastExit !== 'code 0');
    items.push({ key: 'volControlClose', name: 'Vol-control close on Sim1 (15:50 rule, NQ + MES)', fix: 'server log [volControlCloseOrders]; restarts with the server',
      ...(stuckV == null ? { state: 'WARN', detail: 'cannot read vol_control_events' }
        : stuckV > 0 ? { state: 'WARN', detail: `${stuckV} event(s) not handled after 60 s` }
        : vs.problem ? { state: 'WARN', detail: String(vs.problem).slice(0, 100) }
        : readerErr ? { state: 'WARN', detail: `the 15:50 reader (${readerErr[0]}) ended with ${String(readerErr[1].lastExit).slice(0, 60)}` }
        : { state: 'OK', detail: todayV.length ? todayV.map((r) => `${r.root}: ${r.action} (${r.state}/${r.link_status ?? 'pending'})`).join(', ') : `no event today yet; ordered ${vs.linked}, skipped ${vs.skipped}` }) });
  }
  if (rootDir === ROOT) {   // 2026-12-05: BREAK_RUN_ (register row 328): every break event must be handled within a minute, and a self-pause or a failing scan must be visible
    let stuckB = null, todayB = [];
    try {
      stuckB = (await query(`SELECT count(*)::int AS n FROM break_run_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
      todayB = (await query(`SELECT range_kind, action, state, link_status FROM break_run_events WHERE root = 'NQ' AND trade_date = CURRENT_DATE ORDER BY range_kind DESC`)).rows;
    } catch { stuckB = null; }
    const bs = getBreakRunOrdersStatus();
    items.push({ key: 'breakRun', name: 'Break and run on Sim1 (overnight range + first hour)', fix: 'server log [breakRunOrders]; restarts with the server',
      ...(stuckB == null ? { state: 'WARN', detail: 'cannot read break_run_events' }
        : stuckB > 0 ? { state: 'WARN', detail: `${stuckB} event(s) not handled after 60 s` }
        : bs.problem ? { state: 'WARN', detail: String(bs.problem).slice(0, 100) }
        : bs.watch?.lastError ? { state: 'WARN', detail: `the break scan failed: ${String(bs.watch.lastError).slice(0, 80)}` }
        : { state: 'OK', detail: todayB.length ? todayB.map((r) => `${r.range_kind}: ${r.action === 'NONE' ? r.state : r.action} (${r.link_status ?? 'pending'})`).join(', ') : `no break recorded today yet; ordered ${bs.linked}, skipped ${bs.skipped}` }) });
  }
  if (rootDir === ROOT) {   // 2026-12-12: OOB_ORB_ (MNQ/MES Risk-Switch): every event must be handled within a minute, and a self-pause or scan failure must be visible
    let stuckO = null, todayO = [];
    try {
      stuckO = (await query(`SELECT count(*)::int AS n FROM oob_orb_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
      todayO = (await query(`SELECT root, action, state, link_status FROM oob_orb_events WHERE trade_date = CURRENT_DATE ORDER BY id`)).rows;
    } catch { stuckO = null; }
    const os = getOobOrbOrdersStatus();
    items.push({ key: 'oobOrb', name: 'Out-of-Balance ORB 30m on Sim1 (MNQ/MES risk-switch)', fix: 'server log [oobOrbOrders]; restarts with the server',
      ...(stuckO == null ? { state: 'WARN', detail: 'cannot read oob_orb_events' }
        : stuckO > 0 ? { state: 'WARN', detail: `${stuckO} event(s) not handled after 60 s` }
        : os.problem ? { state: 'WARN', detail: String(os.problem).slice(0, 100) }
        : os.scan?.lastError ? { state: 'WARN', detail: `scan failed: ${String(os.scan.lastError).slice(0, 80)}` }
        : { state: 'OK', detail: todayO.length ? todayO.map((r) => `${r.root}: ${r.action} (${r.state}/${r.link_status ?? 'pending'})`).join(', ') : `no event today yet (${os.scan?.lastStatus || 'idle'}); ordered ${os.linked}, skipped ${os.skipped}` }) });
    {   // 2026-12-13: GOLD_MONTH_ (gold month-level rule, MGC, shipped OFF): events must be handled within a minute; a reader problem (stale GC feed, no prep, scan error) must be visible
      let stuckG = null, todayG = [];
      try {
        stuckG = (await query(`SELECT count(*)::int AS n FROM gold_month_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
        todayG = (await query(`SELECT level_name, action, state, link_status FROM gold_month_events WHERE trade_date = CURRENT_DATE ORDER BY id`)).rows;
      } catch { stuckG = null; }
      const gs = getGoldMonthOrdersStatus();
      items.push({ key: 'goldMonth', name: 'Gold month levels on Sim1 (MGC; shipped off = rehearsal only)', fix: 'server log [goldMonthOrders]; restarts with the server',
        ...(stuckG == null ? { state: 'WARN', detail: 'cannot read gold_month_events' }
          : stuckG > 0 ? { state: 'WARN', detail: `${stuckG} event(s) not handled after 60 s` }
          : gs.problem ? { state: 'WARN', detail: String(gs.problem).slice(0, 100) }
          : gs.scan?.lastIssue ? { state: 'WARN', detail: `reader: ${String(gs.scan.lastIssue).slice(0, 80)}` }
          : gs.prep?.lastError ? { state: 'WARN', detail: `prep failed: ${String(gs.prep.lastError).slice(0, 80)}` }
          : { state: 'OK', detail: todayG.length ? todayG.map((r) => `${r.level_name}: ${r.action} (${r.state}/${r.link_status ?? 'pending'})`).join(', ') : `${gs.configuredEnabled ? 'on' : 'off (rehearsal)'}; no event today yet (${gs.scan?.lastStatus || 'idle'}); ordered ${gs.linked}, skipped ${gs.skipped}` }) });
    }
    {   // 2026-12-13: EXPIRY_WEEK_AM_ / EXPIRY_FRIDAY_ (register row 487, MNQ + MES seats, shipped OFF): events must be handled within a minute; a reader problem (crash, stale feed, no scid, ADR stale) must be visible
      let stuckE = null, todayE = [];
      try {
        stuckE = (await query(`SELECT count(*)::int AS n FROM expiry_week_events WHERE trade_date >= CURRENT_DATE - 1 AND setup_id IS NULL AND link_status IS NULL AND detected_at < NOW()::timestamp - interval '60 seconds'`)).rows[0]?.n ?? 0;
        todayE = (await query(`SELECT root, action, state, link_status FROM expiry_week_events WHERE trade_date = CURRENT_DATE ORDER BY id`)).rows;
      } catch { stuckE = null; }
      const es = getExpiryWeekOrdersStatus();
      const readerErrE = Object.entries(es.readers || {}).find(([, r]) => r?.lastExit && r.lastExit !== 'code 0');
      items.push({ key: 'expiryWeek', name: 'Expiry-week trades on Sim1 (MNQ + MES seats; shipped off = rehearsal only)', fix: 'server log [expiryWeekOrders]; restarts with the server',
        ...(stuckE == null ? { state: 'WARN', detail: 'cannot read expiry_week_events' }
          : stuckE > 0 ? { state: 'WARN', detail: `${stuckE} event(s) not handled after 60 s` }
          : es.problem ? { state: 'WARN', detail: String(es.problem).slice(0, 100) }
          : readerErrE ? { state: 'WARN', detail: `the 10:00 reader (${readerErrE[0]}) ended with ${String(readerErrE[1].lastExit).slice(0, 60)}` }
          : { state: 'OK', detail: todayE.length ? todayE.map((r) => `${r.root}: ${r.action === 'FLAT' ? r.state : r.action} (${r.state}/${r.link_status ?? 'pending'})`).join(', ') : `${es.configuredEnabled ? 'a seat is on' : 'all seats off (rehearsal)'}; no event today (a non-expiry day writes none); ordered ${es.linked}, skipped ${es.skipped}` }) });
    }
    let pc = null, vol = null;
    try { [pc, vol] = await Promise.all([getPropCushionState(), getVolRegimeState()]); } catch { pc = null; }
    const effQty = (pc && vol && pc.qty > PROP_CUSHION_SIZING.baseQty && PROP_CUSHION_SIZING.highVolGuardEnabled && (!vol.known || vol.highVol))
      ? PROP_CUSHION_SIZING.baseQty : pc?.qty;
    const volDesc = !vol ? 'vol=err'
      : `vol=${vol.regime}${vol.adr20Pct != null ? ` (ADR20 ${vol.adr20Pct.toFixed(2)}%${vol.vx1 != null ? `, VX1 ${vol.vx1.toFixed(1)}` : ''})` : ''}`;
    items.push({ key: 'propCushion', name: 'Sim1 prop-mirror cushion sizing (1->2 @ +$1200, HV cap=1)', fix: 'server/services/sierraChart/propCushionSizing.js',
      ...(pc == null ? { state: 'WARN', detail: 'cannot read prop cushion equity' }
        : { state: 'OK', detail: `qty=${effQty} (eq $${pc.equityUsd >= 0 ? '+' : ''}${pc.equityUsd.toFixed(0)} over ${pc.trades} trades since ${PROP_CUSHION_SIZING.sinceDate}; ${pc.scaledUp ? `drop <+$${PROP_CUSHION_SIZING.dropBelowUsd}` : `boost >=+$${PROP_CUSHION_SIZING.scaleUpAtUsd}`}; ${volDesc})` }) });
  }
  const value = { state: 'OK', checkedAt: new Date(nowMs).toISOString(), down: items.filter((i) => i.state === 'DOWN').length, warn: items.filter((i) => i.state === 'WARN').length, items };
  if (useCache) cache = { at: Date.now(), value };
  return value;
}
