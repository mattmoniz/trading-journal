// nqBackAdjust.mjs (2026-12-14). Puts every NQ bar a level computation reads on ONE contract's price basis (the target date's contract).
//
// Why: price_bars_primary switches contract at the calendar stitch (price_bars_contract_calendar). At a quarterly roll the new contract trades
// ~277 points above the old one (Z26 -> H27, 2026-12), so any level built from bars older than the stitch (prior day on the roll day, prior week for
// the whole roll week, monthly / quarterly / yearly across every roll) sat on the wrong basis. Levels for date D must be on D's contract.
//
// Offset for a pair of adjacent contracts (old -> new) = median of (new.close - old.close) over minutes where BOTH have a raw bar, taken from the last
// N_DATES trade dates before the stitch where both exist. Rounded to the tick (levels live on the tick grid). Chained: offset(c -> target) =
// cum[target] - cum[c], so contracts older AND newer than the target both work. Volume is never adjusted.
//
// Data-derived constants only (hr-003):
//   TICK 0.25                   = NQ price resolution (server/config/instruments.js). It is the floor for precision, not a trading threshold.
//   N_DATES 5                   = how many pre-stitch dates feed the median (brief). A date counts only if its common-minute count is at least
//                                 half the window's median day count (drops the thin Sunday-evening stub dates).
//   precision floor             = SE of the median (1.2533 * 1.4826 * MAD / sqrt(n)) must be <= 1 tick, i.e. the offset is known to the data's own
//                                 resolution. Below that (too few common minutes or too noisy) the pair falls back to the stitch price step.
//   fallback                    = open-minus-previous-close at the labelled switch (scanNqStitches semantics, nqRollStitch.mjs), logged loudly.
//   second fallback             = 0 (no adjustment), logged loudly as ASSUMED_ZERO.
import { scanNqStitches, loadNqStitches, touchesBadDate } from './nqRollStitch.mjs';

export const TICK = 0.25;
export const N_DATES = 5;
const LOOKBACK_DAYS = 40;      // calendar days before the stitch searched for common dates
const REACH_BACK_DAYS = 800;   // widest lookback any level reads: PY (prior calendar year) + margin
const REACH_FWD_DAYS = 8;      // WEEKLY_OPEN reads through the week's Friday

const median = (a) => { const v = [...a].sort((x, y) => x - y); const n = v.length; return n % 2 ? v[(n - 1) / 2] : (v[n / 2 - 1] + v[n / 2]) / 2; };
const dayShift = (d, n) => { const x = new Date(d + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const roundTick = (x) => Math.round(x / TICK) * TICK;

export function makeBackAdjuster(query, { log = console.log } = {}) {
  let contracts = null;            // [{contract, first, last}] in chronological order
  const calendar = new Map();      // trade_date -> contract
  const pairCache = new Map();     // 'OLD>NEW' -> result
  let stitchJson; // lazily loaded bad-date list (may be absent)

  async function loadCalendar() {
    if (contracts) return;
    if (process.env.BACKADJUST_FORCE_ERROR === '1') throw new Error('forced test error (BACKADJUST_FORCE_ERROR=1)');
    const r = await query(`SELECT trade_date::text d, contract FROM price_bars_contract_calendar WHERE symbol = 'NQ' ORDER BY trade_date`);
    const byC = new Map();
    for (const x of r.rows) {
      calendar.set(x.d, x.contract);
      const e = byC.get(x.contract) || { contract: x.contract, first: x.d, last: x.d };
      e.last = x.d; if (x.d < e.first) e.first = x.d; byC.set(x.contract, e);
    }
    // ordered by LAST date: the calendar's first dates are not monotone for the oldest contract (NQH24 starts 2022-12-14, before NQM23)
    contracts = [...byC.values()].sort((a, b) => (a.last < b.last ? -1 : 1));
  }

  // Contract of a calendar date: the row for that date, else the latest row before it (weekend / not-yet-written), else null.
  function contractOfDate(d) {
    if (calendar.has(d)) return calendar.get(d);
    let best = null;
    for (const [k, v] of calendar) if (k <= d && (best == null || k > best[0])) best = [k, v];
    return best ? best[1] : null;
  }

  // after=false: the last N dates BEFORE the stitch (the brief's rule). after=true: the first N dates AFTER it, used only when the pre-stitch window has no
  // common minutes (raw price_bars sometimes starts the new contract at the stitch while the old one keeps trading a few days, e.g. NQH26 / NQM26 2026-03).
  async function viaCommonMinutes(oldC, newC, stitchDate, after = false) {
    const from = after ? stitchDate : dayShift(stitchDate, -LOOKBACK_DAYS), to = after ? dayShift(stitchDate, LOOKBACK_DAYS) : stitchDate;
    const r = await query(`
      WITH a AS (SELECT date_trunc('minute', ts) m, (array_agg(close ORDER BY ts DESC))[1] c FROM price_bars
                  WHERE symbol = 'NQ' AND contract = $1 AND ts >= $3::date AND ts < $4::date GROUP BY 1),
           b AS (SELECT date_trunc('minute', ts) m, (array_agg(close ORDER BY ts DESC))[1] c FROM price_bars
                  WHERE symbol = 'NQ' AND contract = $2 AND ts >= $3::date AND ts < $4::date GROUP BY 1)
      SELECT a.m::date::text d, (b.c - a.c)::float diff FROM a JOIN b ON a.m = b.m`, [oldC, newC, from, to]);
    if (!r.rows.length) return { ok: false, why: 'no common minutes in raw price_bars' };
    const byDate = new Map();
    for (const x of r.rows) { if (!byDate.has(x.d)) byDate.set(x.d, []); byDate.get(x.d).push(x.diff); }
    const counts = [...byDate.values()].map(v => v.length);
    const floor = median(counts) / 2;
    const sorted = [...byDate.keys()].filter(d => byDate.get(d).length >= floor).sort(); const dates = after ? sorted.slice(0, N_DATES) : sorted.slice(-N_DATES);
    const diffs = dates.flatMap(d => byDate.get(d));
    const n = diffs.length, med = median(diffs);
    const mad = median(diffs.map(x => Math.abs(x - med)));
    const se = 1.2533 * 1.4826 * mad / Math.sqrt(n);
    // The offset is only usable when it is pinned to the data's own resolution: SE of the median within one tick.
    if (!(n >= 2) || !(se <= TICK)) return { ok: false, why: `too imprecise (n=${n}, SE=${se.toFixed(3)} > tick ${TICK})`, n, se, med, dates };
    return { ok: true, method: after ? 'COMMON_MIN_AFTER' : 'COMMON_MINUTES', raw: med, offset: roundTick(med), n, se, dates };
  }

  async function viaStitchStep(oldC, newC, stitchDate) {
    const s = await scanNqStitches(query, { from: dayShift(stitchDate, -3), to: dayShift(stitchDate, 4) });
    const hit = s.stitches.filter(x => x.from === oldC && x.to === newC);
    if (!hit.length) return { ok: false, why: 'no labelled stitch found in price_bars_primary' };
    const x = hit[hit.length - 1];
    return { ok: true, method: 'STITCH_STEP', raw: x.step_pts, offset: roundTick(x.step_pts), n: 1, se: null, stitchTs: x.ts, hole_min: x.hole_min };
  }

  // Known data defect (nqRollStitch.mjs header, docs/NQ_RAW_BAR_REPAIR_20261110.md): rows labelled NQU25 for these dates hold NQM25 prices, so an offset
  // measured over them reads ~0. Windows that overlap it are not trusted. (A documented dated defect, not a trading threshold.)
  const KNOWN_BAD_WINDOWS = [{ from: '2025-05-29', to: '2025-06-13' }];
  function windowIsBad(dates) {
    if (!dates || !dates.length) return false;
    const a = dates[0], b = dates[dates.length - 1];
    if (KNOWN_BAD_WINDOWS.some(w => a <= w.to && b >= w.from)) return true;
    if (stitchJson === undefined) { try { stitchJson = loadNqStitches(); } catch { stitchJson = null; } }
    try { return !!(stitchJson && touchesBadDate(stitchJson, a, b)); } catch { return false; }
  }
  // usable = measured, finite, not exactly 0 (a real roll spread is never 0), and its window is not a known bad-bar window
  const usable = (r) => r && r.ok && Number.isFinite(r.offset) && r.offset !== 0 && !windowIsBad(r.dates);
  const ZERO = { ok: false, method: 'ASSUMED_ZERO', raw: 0, offset: 0, n: 0, se: null };

  // Offset (new - old) for one adjacent pair. The three candidate measurements are cached; the choice depends on asOf (the target date):
  // pre-stitch common minutes, else post-stitch common minutes ONLY when asOf is after that window's last date (no use of bars the run could not have),
  // else the stitch price step, else 0. Always returns an object with a finite .offset.
  async function pairOffset(oldC, newC, stitchDate, asOf = '9999-12-31') {
    const key = `${oldC}>${newC}`;
    let c = pairCache.get(key);
    if (!c) { c = {}; pairCache.set(key, c); }
    let res;
    try {
      if (c.pre === undefined) c.pre = await viaCommonMinutes(oldC, newC, stitchDate);
      res = c.pre;
      if (!usable(res)) {
        const why = res.ok ? (res.offset === 0 ? 'offset exactly 0' : windowIsBad(res.dates) ? 'window touches bad-bar dates' : 'non-finite') : res.why;
        if (c.post === undefined) c.post = await viaCommonMinutes(oldC, newC, stitchDate, true);
        const post = c.post;
        if (usable(post) && asOf > post.dates[post.dates.length - 1]) { log(`  [back-adjust] NOTE ${key}: pre-stitch overlap unusable (${why}); used the first ${N_DATES} dates AFTER the stitch (${post.dates[0]}..${post.dates[post.dates.length - 1]}, n=${post.n})`); res = post; }
        else {
          log(`  [back-adjust] WARNING ${key}: common-minute offset unusable (${why}${usable(post) ? '; post-stitch window not yet available for ' + asOf : ''}); FALLING BACK to the stitch price step`);
          if (c.step === undefined) c.step = await viaStitchStep(oldC, newC, stitchDate);
          res = c.step;
          if (!(res.ok && Number.isFinite(res.offset))) { log(`  [back-adjust] WARNING ${key}: stitch step also unusable (${res.why || 'non-finite'}); ASSUMED_ZERO (levels from ${oldC} bars stay on their own basis)`); res = ZERO; }
        }
      }
    } catch (e) {
      log(`  [back-adjust] WARNING ${key}: offset lookup threw (${e.message}); ASSUMED_ZERO`);
      res = ZERO;
    }
    if (!Number.isFinite(res.offset)) { log(`  [back-adjust] WARNING ${key}: non-finite offset; ASSUMED_ZERO`); res = ZERO; }
    return { ...res, pair: key, stitchDate, badDates: windowIsBad(res.dates) || undefined };
  }

  // Everything compute_levels needs for target date D: { target, offsets: Map(contract -> offset onto target), pairs: [...] }.
  async function forDate(date) {
    await loadCalendar();
    const target = contractOfDate(date);
    if (!target || !contracts.length) {
      log(`  [back-adjust] WARNING no contract known for ${date} (before the calendar or empty); NO adjustment applied`);
      return { target: null, offsets: new Map(), pairs: [] };
    }
    const lo = dayShift(date, -REACH_BACK_DAYS), hi = dayShift(date, REACH_FWD_DAYS);
    const idx = contracts.findIndex(c => c.contract === target);
    // contracts that can appear in the bars this run reads: last date >= lo and first date <= hi
    const inReach = contracts.map((c, i) => ({ ...c, i })).filter(c => c.last >= lo && c.first <= hi);
    const iLo = Math.min(idx, ...inReach.map(c => c.i)), iHi = Math.max(idx, ...inReach.map(c => c.i));
    const pairs = [];
    for (let i = iLo; i < iHi; i++) pairs.push(await pairOffset(contracts[i].contract, contracts[i + 1].contract, dayShift(contracts[i].last, 1), date));
    // cum[i] = position of contract i on the first-contract basis (contract i+1 sits pairs[i].offset above contract i)
    const cum = new Map(); let acc = 0; cum.set(iLo, 0);
    for (let i = iLo; i < iHi; i++) { acc += pairs[i - iLo].offset; cum.set(i + 1, acc); }
    const offsets = new Map();
    for (let i = iLo; i <= iHi; i++) if (i !== idx) offsets.set(contracts[i].contract, cum.get(idx) - cum.get(i)); // price on target basis = price + (cum[target] - cum[c])
    return { target, offsets, pairs };
  }

  // SQL table expression equal to price_bars_primary with open/high/low/close shifted onto the target basis. When no contract needs a shift it is the
  // bare view name, so a normal run issues exactly today's SQL.
  function sourceSql(offsets) {
    const nz = [...offsets].filter(([, o]) => Number.isFinite(o) && o !== 0);
    if (!nz.length) return 'price_bars_primary';
    const vals = nz.map(([c, o]) => `('${String(c).replace(/[^A-Za-z0-9]/g, '')}'::text, ${Number(o)}::numeric)`).join(', ');
    return `(SELECT p.id, p.symbol, p.contract, p.ts, p.open + COALESCE(o.off, 0) AS open, p.high + COALESCE(o.off, 0) AS high, p.low + COALESCE(o.off, 0) AS low, `
      + `p.close + COALESCE(o.off, 0) AS close, p.volume, p.num_trades, p.bid_volume, p.ask_volume FROM price_bars_primary p LEFT JOIN (VALUES ${vals}) AS o(contract, off) ON o.contract = p.contract)`;
  }

  // Offset of one calendar date's own contract onto the target basis (for values stored per day: developing_value_log, acd_daily_log).
  function offsetOfDate(d, offsets) { const c = contractOfDate(d); return (c && offsets.get(c)) || 0; }

  return { forDate, sourceSql, offsetOfDate, pairOffset, loadCalendar, contractOfDate, get contracts() { return contracts; } };
}
