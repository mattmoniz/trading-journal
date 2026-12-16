// "Bar feed contract = order contract" alarm (2026-12-14). Why: from 2026-12-10 the stored NQ bars stayed on the December contract (price_bars.contract = 'NQZ26') while every
// simulated order went to March (MNQH7), ~270 points higher; stops priced off the bars were ~270 points off for three sessions and nothing noticed (the roll check only looks for
// vanished days). READ-ONLY and ALARM ONLY: one SELECT, no write, never touches an order path or what trades. Stale / missing bars are NOT this check's alarm (the freshness alert owns them).
import fs from 'node:fs/promises';
import path from 'node:path';
import { query } from '../db.js';
import { cacheGet, cacheSet } from '../lib/cache.js';
import { etToday, etSessionDateOf, shiftDays } from '../lib/dateMath.js';
import { resolveMnqFrontMonthSymbolFromEnv, resolveMesFrontMonthSymbolFromEnv, resolveQuarterlyFrontMonthSymbol } from './sierraChart/contractSymbol.js';

const MONTH_LETTERS = 'FGHJKMNQUVXZ';
const RANK = { ok: 0, idle: 1, warn: 2, bad: 3 };
const worse = (a, b) => (RANK[b] > RANK[a] ? b : a);

/** Pure: 'NQZ26' / 'MNQH7' / 'MESH27' / 'MNQH7.CME' -> { month: 'Z', year1: '6' } (month letter + LAST digit of the year), or null. */
export function contractCode(sym) {
  const s = String(sym ?? '').trim().toUpperCase().replace(/\.[A-Z0-9]+$/, '');
  const m = /^[A-Z0-9]*?([A-Z])(\d{1,2})$/.exec(s);
  if (!m || !MONTH_LETTERS.includes(m[1]) || s.length < 3) return null;
  return { month: m[1], year1: m[2].slice(-1) };
}

/** Pure: compare the contract the bars carry with the contract orders go to. */
export function classifyFeedContract({ root, barContract, barAgeMin, orderSymbol, maxAgeMin = 10 } = {}) {
  const base = { root, barContract: barContract ?? null, orderSymbol: orderSymbol ?? null, barAgeMin: barAgeMin ?? null };
  if (!barContract || barAgeMin == null || !Number.isFinite(Number(barAgeMin)) || Number(barAgeMin) > maxAgeMin) {
    return { ...base, status: 'idle', detail: `${root} no fresh bars to compare (the separate freshness alert owns stale feeds)` };
  }
  const b = contractCode(barContract), o = contractCode(orderSymbol);
  if (!b || !o) {
    const bad = !b ? `bar contract "${barContract}"` : `order symbol "${orderSymbol}"`;
    return { ...base, status: 'warn', detail: `${root} cannot compare: could not read ${bad}` };
  }
  if (b.month === o.month && b.year1 === o.year1) {
    return { ...base, status: 'ok', detail: `${root} bars ${barContract} = order contract ${String(orderSymbol).replace(/\.[A-Z0-9]+$/, '')}` };
  }
  const sym = String(orderSymbol).replace(/\.[A-Z0-9]+$/, '');
  return { ...base, status: 'bad', detail: `${root} bars are ${barContract} but Sim1 orders go to ${sym}: stops and targets priced off the bars are off by the gap between the two contracts. Move the Sierra chart that feeds the bars to the order contract, or halt Sim1 until it is.` };
}

/** ONE bounded SELECT (both sides of ts; price_bars is partitioned with an index on (symbol, ts)). Naive ET timestamps: age computed in SQL.
 *  2026-12-14 review fix: the contract that counts is the one `price_bars_primary` SERVES today (price_bars_contract_calendar, what the detectors, levels
 *  and stops price from), not 'the newest row': with both contracts' charts open both are fresh and DISTINCT ON picked one at random. Pure picker below. */
export function pickServedBar(rows, { calendarContract = null, preferContract = null } = {}) {
  const list = rows || [];
  // Review pass 2 (2026-12-14): a calendar row for today names what the view serves. If that contract has NO fresh bar, report it as stale
  // (ageMin null -> 'idle'; the feed gate owns staleness) instead of silently judging the other, fresh contract.
  if (calendarContract) {
    const hit = list.find((r) => r.contract === calendarContract);
    if (hit) return { contract: hit.contract, ageMin: hit.age_min == null ? null : Number(hit.age_min), served: true, contracts: list.map((r) => r.contract) };
    return { contract: calendarContract, ageMin: null, served: true, staleServed: true, contracts: list.map((r) => r.contract) };
  }
  if (!list.length) return null;
  // No calendar row yet (first minutes of a new date): the order's own contract if it is fresh, else the freshest; never a name-sort tiebreak.
  const want = preferContract ? contractCode(preferContract) : null;
  const pref = want && list.find((r) => { const c = contractCode(r.contract); return c && c.month === want.month && c.year1 === want.year1; });
  const pick = pref || [...list].sort((x, y) => Number(x.age_min) - Number(y.age_min))[0];
  return { contract: pick.contract, ageMin: pick.age_min == null ? null : Number(pick.age_min), served: false, contracts: list.map((r) => r.contract) };
}
export async function readNewestBarContracts(q = query, orders = {}) {
  const r = await q(
    `SELECT symbol, contract, EXTRACT(EPOCH FROM (NOW()::timestamp - MAX(ts))) / 60.0 AS age_min
       FROM price_bars
      WHERE symbol IN ('NQ', 'ES') AND ts >= NOW()::timestamp - interval '30 minutes' AND ts < NOW()::timestamp + interval '5 minutes'
      GROUP BY symbol, contract`);
  const cal = await q(`SELECT symbol, contract FROM price_bars_contract_calendar WHERE symbol IN ('NQ', 'ES') AND trade_date = CURRENT_DATE`);
  const out = { NQ: null, ES: null };
  for (const root of ['NQ', 'ES']) {
    const c = cal.rows.find((x) => x.symbol === root)?.contract ?? null;
    const rows = r.rows.filter((row) => row.symbol === root);
    // ES has no stored bars (its readers use the .scid files): with no fresh row AND no calendar row the .scid fallback in readFeedContracts runs.
    out[root] = rows.length || c ? pickServedBar(rows, { calendarContract: c, preferContract: orders?.[root] ?? null }) : null;
  }
  return out;
}

/** The contract of the newest-written Sierra tick file of a root (e.g. ESZ26.scid): what the .scid readers (ES close rule, trend-rule reader) actually read. price_bars holds NQ only
 *  (checked 2026-12-14: no ES rows), so without this the ES half of the check could never fire. Reads file names and mtimes only; null when the folder or a matching file is missing. */
export async function readNewestScidContract(root, dir = process.env.SIERRA_DATA_PATH, nowMs = Date.now(), prefer = null, maxAgeMin = 10) {
  if (!dir) return null;
  // `prefer` = the order symbol. When BOTH the old and the new contract's files are being written (charts for both open during a roll), 'newest written' flips between
  // them at random; the question is whether the ORDER contract is being fed, so its own file wins while it is fresh.
  const want = prefer ? contractCode(prefer) : null;
  let match = null;
  const re = new RegExp(`^${root}[${MONTH_LETTERS}]\\d{2}\\.scid$`, 'i');
  let best = null;
  for (const name of await fs.readdir(dir).catch(() => [])) {
    if (!re.test(name)) continue;
    const st = await fs.stat(path.join(dir, name)).catch(() => null);
    if (st && (!best || st.mtimeMs > best.mtimeMs)) best = { name, mtimeMs: st.mtimeMs };
    const c = want && st ? contractCode(name.replace(/\.scid$/i, '')) : null;
    if (c && c.month === want.month && c.year1 === want.year1 && (!match || st.mtimeMs > match.mtimeMs)) match = { name, mtimeMs: st.mtimeMs };
  }
  if (match && (nowMs - match.mtimeMs) / 60000 <= maxAgeMin) best = match;
  return best ? { contract: best.name.replace(/\.scid$/i, '').toUpperCase(), ageMin: (nowMs - best.mtimeMs) / 60000, source: 'scid' } : null;
}

/** Stored bars first (what the detectors price from); a root with no stored bars falls back to its newest Sierra tick file. */
export async function readFeedContracts(q = query, dir = process.env.SIERRA_DATA_PATH, orders = {}) {
  const out = await readNewestBarContracts(q, orders);
  for (const root of ['NQ', 'ES']) if (!out[root]) out[root] = await readNewestScidContract(root, dir, Date.now(), orders?.[root] ?? null);
  return out;
}

/** Cached 60 s; the in-flight PROMISE is cached so overlapping callers share one query. Only used with the real `query`. */
function readCached(orders) {
  const hit = cacheGet('feedContractHealth:bars');
  if (hit != null) return hit;
  const p = readFeedContracts(query, process.env.SIERRA_DATA_PATH, orders).catch((e) => { cacheSet('feedContractHealth:bars', null, 0); throw e; });
  cacheSet('feedContractHealth:bars', p, 60_000);
  return p;
}

export async function getFeedContractHealth({ q, nowDateStr, scidDir } = {}) {
  const date = nowDateStr || etSessionDateOf(new Date());   // 2026-12-14: the session date, like the orders (switch at the 18:00 open on roll eve)
  const orders = { NQ: resolveMnqFrontMonthSymbolFromEnv(date).orderSymbol, ES: resolveMesFrontMonthSymbolFromEnv(date).orderSymbol };
  const bars = await (q ? readFeedContracts(q, scidDir ?? null, orders) : readCached(orders));
  const res = {};
  for (const root of ['NQ', 'ES']) {
    res[root] = classifyFeedContract({ root, barContract: bars[root]?.contract, barAgeMin: bars[root]?.ageMin, orderSymbol: orders[root] });
  }
  const status = worse(res.NQ.status, res.ES.status);
  const detail = [res.NQ, res.ES].filter((x) => x.status === status).map((x) => x.detail).join(' | ') || res.NQ.detail;
  return { ...res, status, detail };
}

// ---- Roll readiness (2026-12-14) ----
// Why: Sim1 placed its first order 2026-09-28, so December 2026 was the FIRST quarterly roll with live orders. At the March, June and September rolls the Sierra chart was
// moved on the weekend after roll Thursday and nothing traded on the old contract's bars, so the lag never mattered. This time orders moved to March on Thursday 12-10
// (resolveQuarterlyFrontMonthSymbol: 8 days before expiry) while the bars stayed on December until Monday 12-14 07:42: fills were 255-293 points off the levels.
// feedContract (above) only fires AFTER the mismatch; this item counts down to the next order-contract flip and, inside `warnDays`, checks that Sierra is already
// recording the next contract (NQ and ES .scid written in the last `recordMaxMin`). ALARM ONLY: file names + mtimes, no query, no write. Runbook: docs/ROLL_WEEK_PROCESS.md.

/** Pure: the next date (after `todayStr`) on which the NQ order contract changes, with both contract codes; null if none within `maxDays`. */
export function nextOrderFlip(todayStr, maxDays = 120) {
  const code = (d) => resolveQuarterlyFrontMonthSymbol('NQ', d, 2).contractCode;
  const from = code(todayStr);
  for (let i = 1; i <= maxDays; i++) {
    const d = shiftDays(todayStr, i);
    const to = code(d);
    if (to !== from) return { date: d, fromCode: from, toCode: to };
  }
  return null;
}

const dayDiff = (a, b) => Math.round((Date.parse(`${b}T12:00:00Z`) - Date.parse(`${a}T12:00:00Z`)) / 86400000);

/** Pure. `scidAgeMin` = { NQ, ES }: minutes since the NEXT contract's .scid was last written (null = no file). */
export function classifyRollReadiness({ today, flip, scidAgeMin = {}, warnDays = 7, recordMaxMin = 4 * 1440 } = {}) {
  if (!flip) return { status: 'warn', detail: 'could not work out the next roll date' };
  const days = dayDiff(today, flip.date);
  const eve = shiftDays(flip.date, -1);
  const head = `orders move ${flip.fromCode} -> ${flip.toCode} at the 18:00 ET open on ${eve} (session ${flip.date}, ${days} day${days === 1 ? '' : 's'})`;
  if (days > warnDays) return { status: 'ok', daysToFlip: days, flipDate: flip.date, detail: `next roll: ${head}; checks start ${shiftDays(flip.date, -warnDays)}` };
  const missing = ['NQ', 'ES'].filter((r) => scidAgeMin[r] == null || !(Number(scidAgeMin[r]) <= recordMaxMin)).map((r) => `${r}${flip.toCode}`);
  const steps = `move the NQ bar chart and the ES chart to ${flip.toCode} over the weekend, before the 18:00 ET open on ${eve}; then feedContract must read OK (docs/ROLL_WEEK_PROCESS.md)`;
  if (missing.length) {
    return { status: days <= 2 ? 'bad' : 'warn', daysToFlip: days, flipDate: flip.date, missing,
      detail: `ROLL ${head}: Sierra is NOT recording ${missing.join(', ')} yet; add those charts now, then ${steps}` };
  }
  return { status: 'warn', daysToFlip: days, flipDate: flip.date, missing: [], detail: `ROLL ${head}: Sierra is recording ${flip.toCode}; ${steps}` };
}

export async function getRollReadiness({ nowDateStr, scidDir = process.env.SIERRA_DATA_PATH, nowMs = Date.now() } = {}) {
  const today = nowDateStr || etToday();
  const flip = nextOrderFlip(today);
  const scidAgeMin = {};
  if (flip && scidDir) {
    for (const root of ['NQ', 'ES']) {
      const st = await fs.stat(path.join(scidDir, `${root}${flip.toCode}.scid`)).catch(() => null);
      scidAgeMin[root] = st ? (nowMs - st.mtimeMs) / 60000 : null;
    }
  }
  return withVolumeCheck(classifyRollReadiness({ today, flip, scidAgeMin }), await readRollVolume(), nowMs);
}

// Nightly re-measure of where volume actually crossed (scripts/roll/roll_volume_crossover.py -> scratch/roll_volume/latest.json, 2026-12-14, hr-001).
const ROLL_VOLUME_FILE = path.join(path.dirname(new URL(import.meta.url).pathname), '..', '..', 'scratch', 'roll_volume', 'latest.json');
export async function readRollVolume(file = ROLL_VOLUME_FILE) {
  try { return { ...JSON.parse(await fs.readFile(file, 'utf8')), mtimeMs: (await fs.stat(file)).mtimeMs }; } catch { return null; }
}
/** Pure: a completed roll whose volume crossed BEFORE the order switch Monday means the switch rule is now late -> at least WARN. A missing or
 *  stale (> 4 days) file is reported too (the nightly job owns it). */
export function withVolumeCheck(rr, vol, nowMs = Date.now(), maxAgeDays = 4) {
  if (!vol || !Array.isArray(vol.rolls)) return { ...rr, status: rr.status === 'ok' ? 'warn' : rr.status, detail: `${rr.detail}; roll-volume check missing (scratch/roll_volume/latest.json)` };
  const early = vol.rolls.filter((r) => r.crossed_before_switch === true).map((r) => `${r.pair} crossed ${r.vol_cross} < switch ${r.switch_monday}`);
  const ageDays = vol.mtimeMs ? (nowMs - vol.mtimeMs) / 86400000 : null;
  let out = { ...rr, volumeEarly: early };
  if (early.length) out = { ...out, status: rr.status === 'ok' ? 'warn' : rr.status, detail: `${rr.detail}; VOLUME MOVED BEFORE THE SWITCH DAY: ${early.join(', ')} (review the Monday rule)` };
  if (ageDays != null && ageDays > maxAgeDays) out = { ...out, status: out.status === 'ok' ? 'warn' : out.status, detail: `${out.detail}; roll-volume check stale (${ageDays.toFixed(1)} days)` };
  return out;
}

// ---- Entry block on a confirmed contract mismatch (2026-12-14, the user's go 'Do it'; decision sim1_rearm_hold_keep_and_mismatch_halt_20261214 part 2) ----
// Called by orderSweep.processEntryCandidate for every MNQ / MES entry. BLOCKS only when the bars are FRESH (<= 10 min) and on a different contract than this
// order: the exact December 2026 failure. Stale or missing bars are left to the feed gate (G0); a failed read does NOT block (logged once a minute) so a bug here
// cannot silently stop all trading; the health items still show it. Reads the same 60 s cache as the health item: at most one SELECT a minute.
let lastGateErrLog = 0;
export async function entryContractGate(orderSymbol, { readFn } = {}) {
  const sym = String(orderSymbol || '').toUpperCase();
  const root = sym.startsWith('MNQ') ? 'NQ' : sym.startsWith('MES') ? 'ES' : null;
  if (!root) return { blocked: false, reason: null };
  try {
    // Same `orders` as the health item (both roots, session date): the cache is shared, and the ES .scid fallback prefers the order contract's file.
    const sess = etSessionDateOf(new Date());
    const bars = await (readFn ? readFn() : readCached({ NQ: resolveMnqFrontMonthSymbolFromEnv(sess).orderSymbol, ES: resolveMesFrontMonthSymbolFromEnv(sess).orderSymbol }));
    const c = classifyFeedContract({ root, barContract: bars?.[root]?.contract, barAgeMin: bars?.[root]?.ageMin, orderSymbol });
    if (c.status === 'bad') {
      return { blocked: true, reason: `GUARD_CONTRACT_MISMATCH: ${root} bars ${c.barContract} vs order ${sym.replace(/\.[A-Z0-9]+$/, '')} (move the Sierra chart; docs/ROLL_WEEK_PROCESS.md)`, check: c };
    }
    return { blocked: false, reason: null, check: c };
  } catch (e) {
    if (Date.now() - lastGateErrLog > 60_000) { lastGateErrLog = Date.now(); console.error('[feedContractHealth.entryContractGate] check failed, NOT blocking:', e?.message || e); }
    return { blocked: false, reason: null, error: String(e?.message || e) };
  }
}
