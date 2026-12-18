// Edge machine layer B (docs/EDGE_MACHINE_DESIGN_20261217.md sections 4 and 12, build item 1; the user 2026-12-17 'Ok letsbuild the plan').
// For every Sim1 roster seat: did it fire, did it order, did the order fill, how far from the trigger, how late, and WHY each fire that did not order stayed
// on paper. READS NO RESULT of any seat (no exit, no resolution, no P&L column is selected), so the blind forward tests stay blind and no ledger look is
// needed (hr-023 covers outcome reads only). Report + flags only: it never changes a seat, an order or a switch.
//
// Every skip reason is sorted into ONE kind (classifyReason): DESIGN (a rule or a switch the user chose), CAP (a fixed-dollar cap benching the seat as ranges
// grow, cv-145), PLUMBING (the seat wanted to trade and the machinery failed), or UNKNOWN (a reason this file has never seen: flagged, so the list stays
// complete). Built from every GUARD_ / SKIPPED_ reason in active_setups and server/services on 2026-12-17.
import { query } from '../../server/db.js';

export const DESIGN = new Set(['BUSY', 'ONE_POSITION', 'NOT_FLAT', 'DISABLED', 'SHADOW_ONLY', 'SIM1_DEMOTED', 'DEMOTED', 'SIM1_ROSTER', 'LONG_OFF', 'SHORT_OFF',
  'MES_OFF', 'ROOT_OFF', 'UP_WEEK', 'EARLY_CLOSE', 'DAILY_CAP', 'BOOKDONE', 'WINDOW', 'EVENT', 'ODTE_BALANCE', 'GAP_AGAINST', 'NOLEVEL', 'NOTTAKEN',
  'NEAR_EXPIRY', 'NOT_SIM', 'PRIOR_CLOSE', 'LIQ', 'TRACK', 'DLL']);
export const CAP = new Set(['STOP_CAP']);
export const PLUMBING = new Set(['DISARMED', 'LATE', 'STALE', 'NO_NEXT_BAR', 'PRICE_CHECK', 'PRICE', 'SYMBOL', 'ACCOUNT', 'CLOCK', 'STOP_MULT', 'GEOMETRY',
  'NOSTOP', 'NO_PRIOR_CLOSE', 'NO_WEEK', 'GAP_UNKNOWN', 'LEVEL_UNKNOWN']);

/** Pure: a suppression_reason (or null for an ordering row) -> { kind, code }. kind: ORDERED | DESIGN | CAP | PLUMBING | UNKNOWN. */
export function classifyReason(reason) {
  if (reason == null || reason === '') return { kind: 'ORDERED', code: null };
  const code = String(reason).replace(/^GUARD_/, '').replace(/^SKIPPED_/, '');
  if (DESIGN.has(code)) return { kind: 'DESIGN', code };
  if (CAP.has(code)) return { kind: 'CAP', code };
  if (PLUMBING.has(code) || /_UNKNOWN$/.test(code)) return { kind: 'PLUMBING', code };
  return { kind: 'UNKNOWN', code };
}

/** Pure: median and MAD (scaled to a normal SD) of finite numbers; null when empty. */
export function medMad(xs) {
  const a = xs.filter(Number.isFinite).sort((p, q) => p - q); if (!a.length) return null;
  const mid = (v) => (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2);
  const m = mid(a); const dev = a.map((x) => Math.abs(x - m)).sort((p, q) => p - q);
  return { median: m, mad: 1.4826 * mid(dev), n: a.length };
}

/** Pure: signed entry slippage in points, + = filled WORSE than the trigger price (long paid more, short sold lower). */
export function fillGapPts(side, trigger, fill) {
  const t = Number(trigger), f = Number(fill); if (!(t > 0) || !(f > 0)) return null;   // Number(null) is 0: a missing price is never a 'perfect fill'
  const d = String(side).toUpperCase().startsWith('S') ? -1 : 1; return Math.round((f - t) * d * 100) / 100;
}

/** Pure: contract month code from an order symbol ('MNQH27.CME' -> 'H27') or a bar contract ('NQZ26' -> 'Z26'); null if none. */
export function contractCode(sym) {
  const m = /([FGHJKMNQUVXZ])(\d{1,2})(?:\.|$)/.exec(String(sym || '').toUpperCase()); return m ? m[1] + m[2].slice(-2).padStart(2, '0') : null;
}

/** Pure: does the order's contract match the contract the signal was priced on? null = not checkable (no bar contract stored for that market). */
export function basisMatch(orderSymbol, barContract) {
  const o = contractCode(orderSymbol), b = contractCode(barContract); if (!o || !b) return null; return o === b;
}

/** Pure: a fill farther from its trigger than the trade's own stop distance cannot be ordinary slippage (the stop would be passed on entry): the
 * trigger and the fill sit on different price bases (wrong contract, stale or back-adjusted reference). Uses only the row's own geometry, no typed cutoff. */
export function geometryBroken(gapPts, trigger, stop) {
  const t = Number(trigger), st = Number(stop); if (!Number.isFinite(gapPts) || !(t > 0) || !(st > 0)) return false;
  const dist = Math.abs(t - st); return dist > 0 && Math.abs(gapPts) > dist;
}

/** Pure: is a seat's newest fill gap out of its OWN history? Count floor scales with the seat (hr-072): needs >= minPrior prior fills; bound = median + k MAD. */
export function gapOutlier(priorGaps, latest, { k = 4, minPrior = 8 } = {}) {
  const s = medMad(priorGaps); if (!s || s.n < minPrior || !Number.isFinite(latest)) return { judged: false, n: s?.n ?? 0 };
  const bound = s.median + k * Math.max(s.mad, 0.25);   // 0.25 pt = one NQ / ES tick: a seat whose every fill was exact still gets a 1-tick-wide band (hr-044)
  return { judged: true, n: s.n, median: s.median, bound: Math.round(bound * 100) / 100, out: latest > bound };
}

/** Pure: per-seat summary from its rows (each: { setup_type, day, reason, side, trigger, entry_status, order_type, fill_px, lag_sec }). */
export function summariseSeat(type, rows) {
  const by = { ORDERED: 0, DESIGN: 0, CAP: 0, PLUMBING: 0, UNKNOWN: 0 }; const codes = {}; const issues = [];
  let orders = 0, filled = 0, mktUnfilled = 0, limUnfilled = 0, basisBad = 0, geomBad = 0; const gaps = [], lags = [];
  for (const r of rows) {
    const c = classifyReason(r.reason); by[c.kind] += 1; if (c.code) codes[c.code] = (codes[c.code] || 0) + 1;
    if (c.kind === 'PLUMBING') issues.push({ level: 'FAULT', day: r.day, text: `${type} ${r.day}: skipped for a plumbing reason (${c.code})` });
    if (c.kind === 'UNKNOWN') issues.push({ level: 'FAULT', day: r.day, text: `${type} ${r.day}: skip reason ${r.reason} is not in the layer-B list (add it to plumbingWatch.mjs)` });
    if (r.entry_status == null) continue;
    orders += 1; const isFill = r.entry_status === 'FILLED' || Number(r.filled_qty) > 0;
    const basis = basisMatch(r.order_symbol, r.bar_contract);
    if (basis === false) { basisBad += 1; issues.push({ level: 'FAULT', day: r.day, text: `${type} ${r.day}: order went to ${contractCode(r.order_symbol)} but the signal was priced on ${contractCode(r.bar_contract)} (roll basis mismatch)` }); }
    if (Number.isFinite(r.lag_sec)) lags.push({ day: r.day, v: r.lag_sec });
    if (isFill) {
      filled += 1; const g = basis === false ? null : fillGapPts(r.side, r.trigger, r.fill_px);
      if (g != null && geometryBroken(g, r.trigger, r.stop)) { geomBad += 1; issues.push({ level: 'FAULT', day: r.day, text: `${type} ${r.day}: filled ${Math.abs(g)} pt from its trigger, farther than its own stop (${Math.round(Math.abs(r.trigger - r.stop) * 100) / 100} pt): trigger and fill are not on the same price basis` }); }
      else if (g != null) gaps.push({ day: r.day, g });
    }
    else if (String(r.order_type).toUpperCase() === 'MARKET' && ['CANCELED', 'REJECTED', 'ERROR', 'EXPIRED'].includes(String(r.entry_status).toUpperCase())) {
      mktUnfilled += 1; issues.push({ level: 'FAULT', day: r.day, text: `${type} ${r.day}: a MARKET entry ended ${r.entry_status} without a fill` });
    } else if (!isFill && ['CANCELED', 'EXPIRED'].includes(String(r.entry_status).toUpperCase())) limUnfilled += 1;
  }
  if (gaps.length >= 2) {
    const last = gaps[gaps.length - 1]; const o = gapOutlier(gaps.slice(0, -1).map((x) => x.g), last.g);
    if (o.judged && o.out) issues.push({ level: 'WARN', day: last.day, text: `${type} ${last.day}: filled ${last.g} pt worse than its trigger, past its own band (${o.bound} pt over ${o.n} prior fills)` });
  }
  if (lags.length >= 2) {
    const last = lags[lags.length - 1]; const o = gapOutlier(lags.slice(0, -1).map((x) => x.v), last.v, { k: 4, minPrior: 8 });
    if (o.judged && o.out) issues.push({ level: 'WARN', day: last.day, text: `${type} ${last.day}: order sent ${Math.round(last.v)} s after its fire time, past its own band (${o.bound} s over ${o.n} prior orders)` });
  }
  const gs = medMad(gaps.map((x) => x.g)), ls = medMad(lags.map((x) => x.v));
  return { type, fires: rows.length, by, codes, orders, filled, mktUnfilled, limUnfilled,
    gapMedianPts: gs ? Math.round(gs.median * 100) / 100 : null, gapWorstPts: gaps.length ? Math.max(...gaps.map((x) => x.g)) : null,
    lagMedianSec: ls ? Math.round(ls.median) : null, lagWorstSec: lags.length ? Math.round(Math.max(...lags.map((x) => x.v))) : null, basisBad, geomBad,
    lastDay: rows.length ? rows[rows.length - 1].day : null, lastKind: rows.length ? classifyReason(rows[rows.length - 1].reason).kind : null,
    lastCode: rows.length ? classifyReason(rows[rows.length - 1].reason).code : null, issues };
}

/** Pure: seat-level notes that need the whole window: switched off while on the roster, benched by a cap, silent. */
export function seatNotes(s, { sessions }) {
  const notes = [];
  if (s.fires === 0) notes.push({ level: 'INFO', text: `${s.type}: no fire in the last ${sessions} sessions (silent: check its own log for why it did not qualify)` });
  else if (s.by.ORDERED === 0 && s.by.DESIGN === s.fires && ['DISABLED', 'SHADOW_ONLY', 'SIM1_DEMOTED', 'DEMOTED'].includes(s.lastCode))
    notes.push({ level: 'INFO', text: `${s.type}: on the roster but every fire stayed on paper by a switch (${s.lastCode}): roster text and switch should agree` });
  if (s.by.CAP > 0) notes.push({ level: 'WARN', text: `${s.type}: ${s.by.CAP} of ${s.fires} fires benched by a fixed stop cap (cv-145: the cap does not grow with the range)` });
  return notes;
}

const SQL = `
  SELECT a.id, a.setup_type, to_char(a.fired_at, 'YYYY-MM-DD') AS day, a.suppression_reason AS reason, a.origin_status,
         CASE WHEN a.setup_type ~ '_SHORT$' THEN 'SHORT' ELSE 'LONG' END AS side, a.price_at_detection AS trigger, a.stop_level AS stop,
         e.status AS entry_status, e.order_type, e.filled_quantity AS filled_qty, e.avg_fill_price AS fill_px,
         EXTRACT(EPOCH FROM (e.submitted_at - a.fired_at))::float AS lag_sec, e.symbol AS order_symbol, b.contract AS bar_contract
    FROM active_setups a LEFT JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY'
    LEFT JOIN LATERAL (SELECT p.contract FROM price_bars_primary p WHERE e.id IS NOT NULL AND e.symbol ~ '^M?NQ'
                        AND p.ts >= date_trunc('minute', a.fired_at) - interval '2 minutes' AND p.ts < date_trunc('minute', a.fired_at) + interval '1 minute'
                        ORDER BY p.ts DESC LIMIT 1) b ON true
   WHERE a.setup_type = ANY($1) AND a.fired_at >= $2::date AND a.fired_at < $3::date
     AND a.origin_status IN ('ACTIVE', 'SHADOW')
   ORDER BY a.fired_at, a.id`;
// lag_sec: order submission minus fired_at. Seats stamp fired_at differently (bar start vs decision minute, cv-121), so lag is judged only against the seat's OWN history.
// bar_contract: the stored NQ bar's contract at the fire minute (both bounds on the view, cv-009); MES / MGC / MCL orders are not checkable here (no bars of theirs in the view).
// Selects no exit, resolution or P&L column (blind-safe).

/** DB: the window's rows for the given seat types. */
export async function loadRows(types, from, to, q = query) {
  return (await q(SQL, [types, from, to])).rows.map((r) => ({ ...r, trigger: r.trigger == null ? null : Number(r.trigger), fill_px: r.fill_px == null ? null : Number(r.fill_px),
    lag_sec: r.lag_sec == null ? null : Number(r.lag_sec), stop: r.stop == null ? null : Number(r.stop) }));
}

/** DB: the last N session dates up to `to` (exclusive), from RTH bars themselves (cv-016), both bounds on the view (cv-009). */
export async function lastSessions(n, to, q = query) {
  const r = await q(`SELECT DISTINCT to_char(ts, 'YYYY-MM-DD') AS d FROM price_bars_primary WHERE ts >= ($1::date - interval '60 days') AND ts < $1::date
    AND ts::time >= '09:30' AND ts::time < '16:00' ORDER BY 1 DESC LIMIT $2`, [to, n]);
  return r.rows.map((x) => x.d).reverse();
}

/** The whole check: roster types x window -> report object (no writes). */
export async function plumbingWatch({ types, to, sessions = 10, q = query }) {
  const days = await lastSessions(sessions, to, q); if (!days.length) throw new Error('no RTH sessions found before ' + to);
  const rows = await loadRows(types, days[0], to, q); const seats = [];
  for (const t of types) {
    const s = summariseSeat(t, rows.filter((r) => r.setup_type === t)); s.notes = seatNotes(s, { sessions: days.length }); seats.push(s);
  }
  const issues = seats.flatMap((s) => [...s.issues, ...s.notes]);
  const status = issues.some((i) => i.level === 'FAULT') ? 'DIVERGENCE' : 'OK';
  return { from: days[0], to, sessions: days.length, seats, issues, status,
    counts: { fires: rows.length, orders: seats.reduce((a, s) => a + s.orders, 0), filled: seats.reduce((a, s) => a + s.filled, 0),
      faults: issues.filter((i) => i.level === 'FAULT').length, warns: issues.filter((i) => i.level === 'WARN').length } };
}

/** Pure: mark known, already-handled issues ACKED (kept on the page, not counted in the status). An ack needs a text match, one of its days and today <= until. */
export function applyAcks(r, acks, today) {
  const hit = (i) => acks.find((a) => String(today) <= String(a.until) && i.text.includes(a.match) && (!a.days?.length || a.days.includes(i.day)));
  const issues = r.issues.map((i) => { const a = i.level === 'FAULT' ? hit(i) : null; return a ? { ...i, level: 'ACKED', why: a.why } : i; });
  const faults = issues.filter((i) => i.level === 'FAULT').length;
  return { ...r, issues, status: faults ? 'DIVERGENCE' : 'OK', counts: { ...r.counts, faults, acked: issues.filter((i) => i.level === 'ACKED').length } };
}

/** Pure: plain-text page. */
export function render(r) {
  const L = [`Edge machine layer B: plumbing and fills, ${r.from} .. ${r.to} (exclusive), ${r.sessions} sessions. Status ${r.status}.`,
    `Fires ${r.counts.fires}, orders ${r.counts.orders}, filled ${r.counts.filled}; faults ${r.counts.faults}, warnings ${r.counts.warns}, acknowledged ${r.counts.acked ?? 0}. No result of any seat is read.`, ''];
  L.push('Seat                          fires ordered filled | on paper: design / cap / plumbing / unknown | fill gap mid/worst pt | lag mid/worst s | basis faults');
  for (const s of r.seats) {
    if (!s.fires) continue;
    L.push(`${s.type.padEnd(29)} ${String(s.fires).padStart(5)} ${String(s.orders).padStart(7)} ${String(s.filled).padStart(6)} | ${s.by.DESIGN} / ${s.by.CAP} / ${s.by.PLUMBING} / ${s.by.UNKNOWN}`
      + ` (${Object.entries(s.codes).map(([k, v]) => `${k} ${v}`).join(', ') || '-'}) | ${s.gapMedianPts ?? '-'} / ${s.gapWorstPts ?? '-'} | ${s.lagMedianSec ?? '-'} / ${s.lagWorstSec ?? '-'} | ${(s.basisBad || 0) + (s.geomBad || 0)}`);
  }
  const silent = r.seats.filter((s) => !s.fires).map((s) => s.type); if (silent.length) L.push('', `No fire in the window: ${silent.join(', ')}`);
  L.push('', 'Flags:'); if (!r.issues.length) L.push('  none');
  for (const i of r.issues) L.push(`  [${i.level}] ${i.text}${i.why ? `  (known: ${i.why})` : ''}`);
  return L.join('\n');
}
