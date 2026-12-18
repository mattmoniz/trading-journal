// Outcome-blind replay of the OPEN_DRIVE and BRACKET_BREAKOUT candidates (register row 664, prereg
// docs/ACD_CANDIDATES_DOWN_WEEK_REPLAY_PREREG_20261217.md, brief scratch/claude_brief_acd_replay_20261217.md).
//
// For each NQ RTH session it steps bar by bar (one poll per completed 1-min bar; bar i is the poll's "latest bar", cv-118),
// rebuilds as of that bar every ctx field the two branches read, calls the REAL buildAllCandidates() (hr-022, no rule copy),
// then applies the live candidate-to-row path (server/services/shadowPersister.js): riskOk, 9:30-9:34 / 16-18 dead zones on the
// fired bar's own minute, target direction guard, and the one-open-row-per-type rule (idx_as_unique_setup).
//
// HARD LIMITS: READ-ONLY (session forced read-only below), no P&L / MFE / win rate anywhere, never reads 2025-05-17..2026-06-30.
// The only use of future bars is to learn WHEN a written row closes (stop/target touch or 16:00 expiry), solely to decide whether
// a later candidate minute may write a new row; which side closed it is never kept and nothing about it is reported.
//
//   node --max-old-space-size=4096 scripts/edge_plan/acd_candidates_replay.mjs --mode parity|explore [--from D --to D] [--out DIR]
process.env.PGOPTIONS = '-c default_transaction_read_only=on';   // every connection of the shared pool refuses writes (logGatedCandidate etc. fail silently)
import fs from 'fs';
import path from 'path';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const MODE = arg('mode', 'parity');
const FORBID_LO = '2025-05-17', FORBID_HI = '2026-06-30';
const inForbidden = (d) => d >= FORBID_LO && d <= FORBID_HI;
const FROM = arg('from', MODE === 'explore' ? '2023-03-06' : '2026-07-01');
const TO = arg('to', MODE === 'explore' ? '2025-05-16' : '2026-12-16');
if (inForbidden(FROM) || inForbidden(TO) || (FROM < FORBID_LO && TO > FORBID_HI)) throw new Error(`refusing window ${FROM}..${TO}: touches the held-back range ${FORBID_LO}..${FORBID_HI}`);
if (MODE === 'explore' && TO > '2025-05-16') throw new Error('explore window ends 2025-05-16');
// Lowest date any read may touch in this run (parity cannot look before 2026-07-01; explore never reaches the forbidden range).
const FLOOR = FROM > FORBID_HI ? '2026-07-01' : '2000-01-01';
const OUT = arg('out', path.join('scratch/edge_plan/acd_candidates_replay'));
fs.mkdirSync(OUT, { recursive: true });

const { query, setQueryInterceptor } = await import('../../server/db.js');
// Speed only: buildAllCandidates also builds ~20 other candidates whose own live-clock reads (today's wall-clock volatility regime bars, today's RTH hi/lo)
// cost ~250 ms per call and feed NOTHING the OPEN_DRIVE / BRACKET_BREAKOUT branches read (checked: those branches read only ctx + the levelFadeStats cache).
// Those two statements are answered empty; every other statement runs for real.
const SKIP_SIG = [/SELECT DISTINCT ON \(ts\)\s+\(EXTRACT\(hour FROM ts\)\*60 \+ EXTRACT\(minute FROM ts\)\)::int as et_min,\s+open::float/, /SELECT MIN\(low\)::float AS rth_low, MAX\(high\)::float AS rth_high FROM price_bars_primary/, /SELECT d, rth_low, rth_high FROM \(SELECT ts::date::text AS d, MIN/, /SELECT AVG\(range\)::float AS atr/];
let skipped = 0;
setQueryInterceptor((text, params, real) => (SKIP_SIG.some((r) => r.test(text)) ? (skipped++, Promise.resolve({ rows: [], rowCount: 0 })) : real(text, params)));
const ro = await query('SHOW default_transaction_read_only');
if (ro.rows[0].default_transaction_read_only !== 'on') throw new Error('session is not read-only; refusing to run');
const { buildAllCandidates } = await import('../../server/services/acdCandidateBuilder.js');
const { classifyOpeningCallType } = await import('../../server/services/queries.js');
const { computeVolumeProfileForRange } = await import('../../server/services/developingValueService.js');
const { setCached } = await import('../../server/services/acdShared.js');
const { isInNewEntryDeadZone, isInRthOpenDeadZone } = await import('../../server/services/acdShared.js');
const { shiftDays } = await import('../../server/lib/dateMath.js');

const origWarn = console.warn; console.warn = () => {};            // builder logs 'dropped ...' per poll; noise only
const origErr = console.error; console.error = () => {};

const pad = (n) => String(n).padStart(2, '0');
const hhmm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
const lowerBound = (d, back) => { const x = shiftDays(d, -back); return x < FLOOR ? FLOOR : x; };

// ---- ACD risk_settings (acd_or_minutes / a_multiplier / sustain), the same read getBestACDParams() does at server/services/acdService.js:109
const rs = (await query('SELECT acd_or_minutes, acd_a_multiplier, acd_sustain_minutes FROM risk_settings ORDER BY id LIMIT 1')).rows[0];
const ACD = { orMins: parseInt(rs?.acd_or_minutes) || 5, aMult: parseFloat(rs?.acd_a_multiplier) || 0.25, sustain: parseInt(rs?.acd_sustain_minutes) || 5 };

// ---- score of today's ACD row as of bar i. Mirrors server/services/acdService.js computeACDFromBars (lines 14-100) restricted to bars <= i,
// because the live job server/index.js autoComputeTodayACD (hour >= 11) rewrites today's daily_score every ingest, and nl30 (fetchDetectionInputs,
// server/services/detectionInputs.js:337) then includes today's row. Parity is what proves this mirror.
function scoreAsOf(bars, i) {
  const orEnd = 570 + ACD.orMins;
  const ob = bars.slice(0, i + 1).filter((b) => b.et_min < orEnd);
  if (!ob.length) return null;
  const orHigh = Math.max(...ob.map((b) => b.high)), orLow = Math.min(...ob.map((b) => b.low)), orRange = orHigh - orLow;
  if (orRange === 0) return null;
  const aUp = orHigh + orRange * ACD.aMult, aDown = orLow - orRange * ACD.aMult;
  let upR = null, dnR = null, aUpFired = false, aDownFired = false;
  for (const b of bars.slice(0, i + 1)) {
    if (b.et_min < orEnd || b.et_min >= 660) continue;
    if (!dnR) {
      if (upR === null && b.high >= aUp) upR = b.et_min;
      if (upR !== null) { if (b.low < orHigh) upR = null; else if (b.et_min - upR >= ACD.sustain) { aUpFired = true; break; } }
    }
    if (!upR) {
      if (dnR === null && b.low <= aDown) dnR = b.et_min;
      if (dnR !== null) { if (b.high > orLow) dnR = null; else if (b.et_min - dnR >= ACD.sustain) { aDownFired = true; break; } }
    }
  }
  let cUp = false, cDn = false;
  for (const b of bars.slice(0, i + 1)) {
    if (b.et_min < 600) continue;
    if (aUpFired && b.close > orHigh) { cUp = true; break; }
    if (aDownFired && b.close < orLow) { cDn = true; break; }
  }
  const score = aUpFired && cUp ? 4 : aUpFired ? 1 : aDownFired && cDn ? -4 : aDownFired ? -1 : 0;
  return { score, aUpFired, aDownFired, cUp, cDn, aUpLevel: Math.round(aUp * 100) / 100, aDownLevel: Math.round(aDown * 100) / 100 };
}

// ---- per-day loaders (every query carries BOTH ts bounds, cv-009; one day at a time, hr-028)
async function loadBars(D) {
  const r = await query(`
    SELECT ts::text AS ts, (EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts))::int AS et_min,
           open::float, high::float, low::float, close::float, COALESCE(volume,0)::int AS volume,
           COALESCE(ask_volume,0)::int AS ask_vol, COALESCE(bid_volume,0)::int AS bid_vol
    FROM price_bars_primary
    WHERE symbol='NQ' AND ts >= $1::date + time '09:30' AND ts < $1::date + time '16:00'
    ORDER BY ts`, [D]);   // mirrors the allRthBarsRow read, server/services/detectionInputs.js:~281 (BETWEEN 570 AND 959)
  return r.rows;
}
// ltRow: server/services/detectionInputs.js getPriorFiveBracketRows (:226-246): the 5 latest DISTINCT calendar dates with ANY bar before D
// (a Sunday-evening Globex date counts as one of the 5 and then has no RTH bars, so live normally sees 4 sessions), RTH (570..960) high/low each.
async function loadPriorDays(D) {
  const lo = lowerBound(D, 14);
  const r = await query(`
    SELECT d::text AS d, MAX(high) FILTER (WHERE m BETWEEN 570 AND 960)::float AS hi, MIN(low) FILTER (WHERE m BETWEEN 570 AND 960)::float AS lo,
           BOOL_OR(h BETWEEN 9 AND 16) AS has916
    FROM (SELECT ts::date AS d, EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) AS m, EXTRACT(hour FROM ts) AS h, high, low
          FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $2::date) x
    GROUP BY d ORDER BY d DESC`, [lo, D]);
  const all = r.rows;
  const five = all.slice(0, 5);
  const ltRows = five.filter((x) => x.hi != null).map((x) => ({ trade_date: x.d, or_high: x.hi, or_low: x.lo }));
  const priorDay = (all.find((x) => x.has916) || {}).d || null;   // detectionInputs.js:~321 MAX(ts::date) with hour 9..16
  const clipped = lo > shiftDays(D, -14);                           // the floor cut the look-back: fewer than the live 5 dates may be visible
  return { ltRows, priorDay, ltValid: !(clipped && five.length < 5) && !(priorDay && inForbidden(priorDay)) };
}
async function loadPdVA(D, priorDay) {
  if (!priorDay || priorDay < FLOOR || inForbidden(priorDay)) return { pdVAH: null, pdVAL: null, pdPOC: null, ok: false };
  const v = await query('SELECT poc::float AS poc, vah::float AS vah, val::float AS val FROM developing_value_log WHERE trade_date=$1', [priorDay]);   // detectionInputs.js:~325
  if (v.rows[0]) return { pdVAH: v.rows[0].vah, pdVAL: v.rows[0].val, pdPOC: v.rows[0].poc, ok: true, src: 'developing_value_log' };
  const fb = await computeVolumeProfileForRange(query, { startDate: priorDay, endDate: priorDay });                                                 // detectionInputs.js:~340 fallback
  return fb ? { pdVAH: fb.vah, pdVAL: fb.val, pdPOC: fb.poc, ok: true, src: 'computeVolumeProfileForRange' } : { pdVAH: null, pdVAL: null, pdPOC: null, ok: false };
}
async function loadPd2(D) {   // detectionInputs.js:~357 (text-only use in descriptions via nearPD2VA)
  const r = await query(`SELECT vah::float, val::float FROM developing_value_log WHERE trade_date >= $2 AND trade_date < (SELECT MAX(trade_date) FROM developing_value_log WHERE trade_date >= $2 AND trade_date < $1) ORDER BY trade_date DESC LIMIT 1`, [D, FLOOR]);
  return r.rows[0] ? { pd2VAH: r.rows[0].vah, pd2VAL: r.rows[0].val } : { pd2VAH: null, pd2VAL: null };
}
async function loadPriorScores(D) {   // the 29/30 prior acd_daily_log scores of the live nl30 query (detectionInputs.js:~389)
  const r = await query(`SELECT trade_date::text AS d, daily_score FROM acd_daily_log WHERE daily_score IS NOT NULL AND trade_date < $1 AND trade_date >= $2 ORDER BY trade_date DESC LIMIT 30`, [D, FLOOR]);
  return r.rows.map((x) => Number(x.daily_score));
}
// live optimal stop/target source: loadLevelFadeStatsInputs() optStopQ (detectionInputs.js:~165), latest OPTIMAL_STOP row per type, read once per day
// by the day cache; empirically only rows with run_date < the trading date are seen (checked against live rows, see report). Only these four types, stop/target columns only.
async function loadOptAsOf(D) {
  const r = await query(`SELECT DISTINCT ON (signal_name) signal_name, COALESCE(optimal_stop,p75_mae)::float AS s, COALESCE(optimal_target,p50_mfe)::float AS t
    FROM performance_audit WHERE signal_type='OPTIMAL_STOP' AND run_date < $1 AND run_date >= $2
      AND signal_name IN ('OPEN_DRIVE_LONG','OPEN_DRIVE_SHORT','BRACKET_BREAKOUT_LONG','BRACKET_BREAKOUT_SHORT')
    ORDER BY signal_name, run_date DESC, id DESC`, [D, FLOOR]);
  const o = {}; for (const x of r.rows) o[x.signal_name] = { stop: Math.round(x.s ?? 65), target: Math.round(x.t ?? 35) };
  return o;
}

// ---- one session
const LAG = parseInt(arg('lag', '0'));           // admission lag in polls after the closing bar (0 = resolver then detection in the SAME poll)
const OPT_MODE = arg('opt', MODE === 'parity' ? 'asof' : 'defaults');   // asof = OPTIMAL_STOP rows with run_date < D (what live read); defaults = builder fallbacks (cache empty)
const TYPES = ['OPEN_DRIVE_LONG', 'OPEN_DRIVE_SHORT', 'BRACKET_BREAKOUT_LONG', 'BRACKET_BREAKOUT_SHORT'];
const toDate = (s) => new Date(s.replace(' ', 'T') + 'Z');   // same naive-ET-digits-as-UTC shape getLatestBars hands the live path

async function replayDay(D) {
  const bars = await loadBars(D);
  if (bars.length < 30 || bars[0].et_min !== 570) return { D, skipped: `bars=${bars.length} first=${bars[0]?.et_min}` };
  const prior = await loadPriorDays(D);
  const pd = await loadPdVA(D, prior.priorDay);
  const pd2 = await loadPd2(D);
  const priorScores = await loadPriorScores(D);
  const opt = OPT_MODE === 'asof' ? await loadOptAsOf(D) : null;
  if (opt) setCached(D, 'levelFadeStats', { _opt: opt, _setupStats: {}, _edgeText: () => 'n/a' });   // else the cache stays empty and the branches use their own fallbacks
  const nl30Rows = priorScores.length;
  const events = [], candMin = [], trace = {};
  const openUntil = {}, writtenToday = {};
  const orBars = bars.filter((b) => b.et_min <= 574);
  const orH = orBars.length === 5 ? Math.max(...orBars.map((b) => b.high)) : null;       // computeORLevelsOnly, acdService.js:361 (bars 570..574)
  const orL = orBars.length === 5 ? Math.min(...orBars.map((b) => b.low)) : null;
  const orRange = orH != null && orH !== orL ? orH - orL : null;
  const bracketTop = prior.ltRows.length ? Math.max(...prior.ltRows.map((r) => r.or_high)) : null;
  const bracketBot = prior.ltRows.length ? Math.min(...prior.ltRows.map((r) => r.or_low)) : null;
  for (let i = 4; i < bars.length; i++) {
    const bar = bars[i];
    const sc = bar.et_min >= 659 ? scoreAsOf(bars, i) : null;   // job runs from clock 11:00 (autoComputeTodayACD hourET>=11)
    let nl30, rowsUsed;
    if (sc) { const w = [sc.score, ...priorScores.slice(0, 29)]; nl30 = w.reduce((a, b) => a + b, 0); rowsUsed = w.length; }
    else { nl30 = priorScores.reduce((a, b) => a + b, 0); rowsUsed = priorScores.length; }
    const nl30State = nl30 > 9 ? 'BULLISH' : nl30 < -9 ? 'BEARISH' : 'RANGING';   // detectionInputs.js:~392
    const upTo = bars.slice(0, i + 1);
    const allRth = upTo.map((b) => ({ et_min: b.et_min, high: b.high, low: b.low, close: b.close, open: b.open, volume: b.volume, ask_vol: b.ask_vol, bid_vol: b.bid_vol }));
    const ibBars = allRth.filter((b) => b.et_min <= 629);
    const first15 = allRth.filter((b) => b.et_min <= 585);
    const cur = bar.close;
    const call = classifyOpeningCallType(first15, orH, orL);       // acd.js:1155 extractSessionState
    const orMid = orH != null && orL != null ? (orH + orL) / 2 : null;
    const openVsPrior = orMid != null && pd.pdVAH != null && pd.pdVAL != null ? (orMid > pd.pdVAH ? 'ABOVE_VALUE' : orMid < pd.pdVAL ? 'BELOW_VALUE' : 'INSIDE_VALUE') : null;   // acd.js:1162
    const nearPD2VA = cur && ((pd2.pd2VAH && Math.abs(cur - pd2.pd2VAH) <= 25) || (pd2.pd2VAL && Math.abs(cur - pd2.pd2VAL) <= 25));   // acd.js:1135
    const last20 = allRth.filter((b) => b.et_min >= 575).slice(-20);
    const avgVol = last20.length ? last20.reduce((a, b) => a + b.volume, 0) / last20.length : 0;
    const ctx = {
      todayET: D, getHistory: async () => null, hasCFiredToday: false, etMin: bar.et_min + 1,
      orH, orL, orRange, currentPrice: cur, nearPD2VA, avgVol, ibBars, timelineEvents: [],
      liveOpeningCallType: call, liveOpenVsPrior: openVsPrior,
      aUpFired: !!sc?.aUpFired, aUpLevel: orH != null && orRange ? Math.round((orH + orRange * ACD.aMult) * 100) / 100 : null, cUpConf: !!sc?.cUp,
      aDownFired: !!sc?.aDownFired, aDownLevel: orL != null && orRange ? Math.round((orL - orRange * ACD.aMult) * 100) / 100 : null, cDownConf: !!sc?.cDn,
      sessionHigh: Math.max(...upTo.map((b) => b.high)), sessionLow: Math.min(...upTo.map((b) => b.low)),
      ltRow: { rows: prior.ltRows }, ibBarsRow: { rows: ibBars }, latestBarRow: { rows: [{ close: cur, volume: bar.volume, ts: toDate(bar.ts) }] }, allRthBarsRow: { rows: allRth },
      pdVAH: pd.pdVAH, pdVAL: pd.pdVAL, pdPOC: pd.pdPOC, nl30, nl30State, isMahBull: false, isMahBear: false,
    };
    const out = await buildAllCandidates(ctx);
    if (MODE === 'parity') trace[bar.et_min] = { c: cur, k: call, n: nl30, s: nl30State, r: rowsUsed };
    for (const c of [out.openDrive, out.bracketBreakout]) {
      if (!c) continue;
      const rec = { t: bar.et_min, type: c.type, entry: c.entry, stop: c.stop, target: c.target };
      candMin.push(rec);
      if (isInRthOpenDeadZone(bar.et_min) || isInNewEntryDeadZone(bar.et_min)) { rec.blocked = 'DEAD_ZONE'; continue; }          // shadowPersister.js:~92 (firedEtMin = the bar's own minute)
      const longC = c.direction === 'LONG';
      if (!(c.stop == null || (longC ? c.stop < c.entry : c.stop > c.entry))) { rec.blocked = 'RISK_CHECK'; continue; }            // shadowPersister.js:~76
      if (openUntil[c.type] !== undefined && i < openUntil[c.type] + LAG) { rec.blocked = 'OPEN_ROW'; continue; }                 // idx_as_unique_setup: one open row per type per day
      let sT1 = c.target;                                                                                                         // shadowPersister.js:~101 target direction guard
      if (sT1 != null && ((longC && sT1 <= c.entry) || (!longC && sT1 >= c.entry))) sT1 = null;
      // lifecycle only: when does this row close (stop touch / target touch / 16:00 expiry). Which one is discarded on purpose.
      let closeIdx = Infinity;
      for (let k = i + 1; k < bars.length; k++) {
        const b = bars[k];
        const hitStop = c.stop != null && (longC ? b.low <= c.stop : b.high >= c.stop);
        const hitTgt = sT1 != null && (longC ? b.high >= sT1 : b.low <= sT1);
        if (hitStop || hitTgt) { closeIdx = k; break; }
      }
      openUntil[c.type] = closeIdx;
      const refire = (writtenToday[c.type] ?? 0) > 0; writtenToday[c.type] = (writtenToday[c.type] ?? 0) + 1;
      rec.written = true;
      events.push({
        trade_date: D, fired_at: `${D} ${hhmm(bar.et_min)}:00`, setup_type: c.type, direction: c.direction, entry: c.entry, stop: c.stop, target: sT1,
        expires_at: `${D} 16:00:00`,   // acd.js:5921 computeExpiry: BRACKET_BREAKOUT_* = 16:00 same day; OPEN_DRIVE_* has EXPIRY_WINDOW null = session end 16:00
        key_level: c.keyLevel, refire_after_prior_row: refire, row_no_today_for_type: writtenToday[c.type],
        inputs: { orH, orL, orRange, opening_call: call, nl30, nl30_state: nl30State, nl30_rows: rowsUsed, pdVAH: pd.pdVAH, pdVAL: pd.pdVAL, bracket_top: bracketTop, bracket_bot: bracketBot, bracket_sessions: prior.ltRows.length, opt_used: opt ? opt[c.type] ?? null : null },
      });
    }
  }
  const valid = { lt: prior.ltValid && prior.ltRows.length >= 3, pdva: pd.ok, nl30_full: nl30Rows >= 30 };
  return { D, events, candMin, trace, valid, orH, orL, nl30Rows, ltSessions: prior.ltRows.length, pdSrc: pd.src ?? null };
}

// ---- main
const dayRows = (await query(`SELECT trade_date::text AS d FROM acd_daily_log WHERE trade_date >= $1 AND trade_date <= $2 ORDER BY trade_date`, [FROM, TO])).rows.map((r) => r.d).filter((d) => !inForbidden(d));
const days = []; const allEvents = [];
const t0 = Date.now();
for (const D of dayRows) {
  let r;
  try { r = await replayDay(D); } catch (e) { r = { D, skipped: 'ERROR ' + e.message }; }
  days.push(r);
  if (r.events) allEvents.push(...r.events);
  if (days.length % 20 === 0) origErr(`[replay] ${days.length}/${dayRows.length} days, ${allEvents.length} events, ${((Date.now() - t0) / 1000).toFixed(0)}s`);
}
console.warn = origWarn; console.error = origErr;
const meta = { mode: MODE, from: FROM, to: TO, lag: LAG, opt_mode: OPT_MODE, acd_params: ACD, floor: FLOOR, generated: new Date().toISOString(), read_only_session: true, intercepted_irrelevant_queries: skipped, days_total: dayRows.length, days_skipped: days.filter((d) => d.skipped).map((d) => [d.D, d.skipped]) };
if (MODE === 'explore') {
  const byYear = {}; for (const e of allEvents) { const y = e.trade_date.slice(0, 4); byYear[y] ??= {}; byYear[y][e.setup_type] = (byYear[y][e.setup_type] ?? 0) + 1; }
  const firstRows = allEvents.filter((e) => !e.refire_after_prior_row).length;
  fs.writeFileSync(path.join(OUT, 'events_explore.json'), JSON.stringify({ meta: { ...meta, events: allEvents.length, first_row_events: firstRows, per_year_type: byYear, nl30_thin_days: days.filter((d) => d.valid && !d.valid.nl30_full).map((d) => d.D).length }, events: allEvents }));
  console.log(JSON.stringify({ meta: { ...meta, days_skipped: meta.days_skipped.length }, events: allEvents.length, first_row_events: firstRows, per_year_type: byYear }, null, 1));
} else {
  fs.writeFileSync(path.join(OUT, 'events_parity_replay.json'), JSON.stringify(allEvents));
  const { runParity } = await import('./acd_candidates_parity.mjs');
  await runParity({ query, days, allEvents, meta, OUT, FROM, TO, inForbidden });
}
process.exit(0);
