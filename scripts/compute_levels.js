// compute_levels.js
// Computes all MGI (Market Generated Information) levels for one or more trading dates
// and writes them to the level_prices table.
//
// Levels computed per session:
//   PRIOR_DAY     : PD_VAH, PD_VAL, PD_POC, PD_HIGH, PD_LOW, PD_CLOSE, PD_IB_HIGH, PD_IB_LOW, PD_IB_MID
//   OVERNIGHT     : ONH, ONL  (Globex 18:00 prior ET → 09:29 current ET)
//   CURRENT       : OR5_HIGH, OR5_LOW, OR5_MID, IB_HIGH, IB_LOW, IB_MID, 5D_OR_MID
//   PRIOR_DAY     : ... PD_SESSION_MID (added 2026-07-04)
//   OPENS         : DAILY_OPEN, WEEKLY_OPEN, MONTHLY_OPEN
//   VWAP          : RTH_VWAP, WEEKLY_VWAP, MONTHLY_VWAP  (24hr VWAP computed live in acd.js, not stored here)
//   PIVOT         : FLOOR_PIVOT, R1, R2, R3, S1, S2, S3
//   CAMARILLA     : CAM_R1, CAM_R2, CAM_R3, CAM_R4, CAM_S1, CAM_S2, CAM_S3, CAM_S4 (from PD H/L/C)
//   WEEKLY        : PW_HIGH, PW_LOW, PW_VAH, PW_VAL, PW_POC
//   WEEKLY_PIVOT  : WPP, WR1, WR2, WS1, WS2 (prior-week floor pivots)
//   MONTHLY       : PM_HIGH, PM_LOW, PM_VAH, PM_VAL, PM_POC
//   MONTHLY_PIVOT : MPP, MR1, MR2, MS1, MS2 (prior-month floor pivots)
//   3-MONTH       : 3M_VAH, 3M_VAL, 3M_POC (rolling window ending AT `date`, inclusive —
//                   see OPEN_DECISION 3m_val_poc_same_day_lookahead_risk, unresolved)
//   YEARLY        : PY_VAH, PY_VAL, PY_POC (prior COMPLETE calendar year, added 2026-07-19)
//
// CANONICAL DATA FLOW: compute_levels.js → level_prices table → backtest_unified.js + acd.js
// Adding a new level here is all that's needed to make it fully symmetric across backtest and live detection.
//
// BACK-ADJUSTMENT (2026-12-14): every level for date D is on D's CONTRACT basis. price_bars_primary switches contract at the calendar stitch, and the new
// contract trades a roll-spread away (Z26 -> H27: ~+278 points), so levels built from older bars (prior day on the roll day, prior week all roll week,
// monthly / quarterly / yearly across every roll) were on the wrong basis while the live detectors trade the new contract. Now every bar read here goes
// through ONE adjusted source (SRC below, built by scripts/lib/nqBackAdjust.mjs): open/high/low/close + the offset of the bar's own contract onto D's
// contract; volume untouched (VWAP / pivots / camarilla / value areas are translation-equivariant, so adjusted inputs are enough). Values stored per day
// (developing_value_log for PD_*, acd_daily_log for the OR midpoints) are shifted by the offset of THEIR day's contract. A bar of D's own contract has offset 0,
// so a level whose window holds only D's contract is byte-identical to the old code; when no offset is non-zero SRC is the bare view and the SQL is unchanged.
// Offset per adjacent contract pair = median(new.close - old.close) over minutes where both have a raw bar, last 5 pre-stitch dates, tick-rounded; if that
// is too imprecise it falls back to the stitch price step, then to 0, each logged loudly. Only NQ is read here (no ES). Known remaining mixed bases: see the
// report (WEEKLY_VWAP / WEEKLY_OPEN straddling a mid-week stitch are adjusted per bar, so they ARE on D's basis; the weakness is offset precision, ~1 tick).
//
// Usage:
//   node scripts/compute_levels.js                  → compute today only
//   node scripts/compute_levels.js 2026-06-30       → compute specific date
//   node scripts/compute_levels.js --backfill       → compute all dates in developing_value_log
//   node scripts/compute_levels.js --backfill --from 2024-01-01  → backfill from date

import pg from 'pg';
import dotenv from 'dotenv';
import { computeVolumeProfileForRange, computeAndPersistSession } from '../server/services/developingValueService.js';
import { makeBackAdjuster } from './lib/nqBackAdjust.mjs';
import { shiftMonthsClamped } from '../server/lib/dateMath.js';
dotenv.config();

const pool = new pg.Pool({
  host: process.env.DB_HOST || 'localhost',
  database: process.env.DB_NAME || 'trading_journal',
  user: process.env.DB_USER || 'trader',
  password: process.env.DB_PASSWORD || 'trader123',
  port: parseInt(process.env.DB_PORT || '5432'),
});
const q = (sql, params) => pool.query(sql, params);
const adjuster = makeBackAdjuster(q);

// ─── Volume Profile: 70% value area, spread-volume method ─────────────────
// Reuses developingValueService.js's computeProfile() (the proven-correct
// reference implementation) via computeVolumeProfileForRange — see
// docs/OPEN_THREADS.md's value-area bucketing bug writeup for why this no
// longer buckets by each bar's low price.
async function computeValueArea(startDate, endDate, src = 'price_bars_primary') {
  const profile = await computeVolumeProfileForRange(q, { startDate, endDate, barsSource: src });
  return profile ? { poc: profile.poc, vah: profile.vah, val: profile.val } : null;
}

// ─── Get prior business day ────────────────────────────────────────────────
async function priorBusinessDay(date) {
  const r = await q(`
    SELECT MAX(ts::date)::text AS d
    FROM price_bars_primary
    WHERE symbol = 'NQ'
      AND ts::date < $1
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
  `, [date]);
  return r.rows[0]?.d || null;
}

// ─── Week boundaries (Mon–Fri) containing a date ──────────────────────────
function weekBounds(dateStr) {
  const d = new Date(dateStr + 'T12:00:00Z');
  const dow = d.getUTCDay(); // 0=Sun, 1=Mon ... 6=Sat
  const daysToMon = dow === 0 ? 6 : dow - 1;
  const mon = new Date(d); mon.setUTCDate(d.getUTCDate() - daysToMon);
  const fri = new Date(mon); fri.setUTCDate(mon.getUTCDate() + 4);
  return {
    mon: mon.toISOString().slice(0, 10),
    fri: fri.toISOString().slice(0, 10),
  };
}

// ─── Month boundaries ─────────────────────────────────────────────────────
function monthBounds(dateStr) {
  const d = new Date(dateStr + 'T12:00:00Z');
  const first = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1));
  const last  = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0));
  return {
    first: first.toISOString().slice(0, 10),
    last:  last.toISOString().slice(0, 10),
  };
}

// ─── 3-month start (approx 63 trading days back) ─────────────────────────
function threeMonthStart(dateStr) {
  // Clamped month shift (2026-10-27): setUTCMonth(-3) overflowed on dates like May 31 / Dec 31 / Jul 31 and started the window 1-3 days late.
  return shiftMonthsClamped(dateStr, -3);
}

// ─── Year boundaries (calendar year containing dateStr) ───────────────────
function yearBounds(dateStr) {
  const d = new Date(dateStr + 'T12:00:00Z');
  return {
    first: `${d.getUTCFullYear()}-01-01`,
    last:  `${d.getUTCFullYear()}-12-31`,
  };
}

// PY_VAH/PY_VAL/PY_POC only change once per calendar year (every date within
// the same current year shares the same prior-complete-year value area) —
// memoize by bounds so a --backfill across ~2+ years of dates doesn't re-run
// the same ~98K-row year-long profile query redundantly for every date.
const pyValueAreaCache = {};
async function computePriorYearValueArea(first, last, src) {
  const key = `${first}_${last}_${src}`; // src carries the back-adjustment: the same year on two target contracts is two different profiles
  if (!(key in pyValueAreaCache)) pyValueAreaCache[key] = await computeValueArea(first, last, src);
  return pyValueAreaCache[key];
}

// ─── Core: compute all levels for one trading date ────────────────────────
async function computeLevelsForDate(date) {
  const levels = []; // { level_name, price, category }
  const add = (name, price, category) => {
    if (price != null && !isNaN(price)) levels.push({ name, price: +price, category });
  };

  // Back-adjustment (2026-12-14): offsets of every other contract onto this date's contract; SRC = the one adjusted bar source used by every bar read below.
  // Failure degrades, never aborts (review fix 1): any error here = bare view + unshifted stored values, exactly the old behaviour, loudly logged.
  let adj, SRC;
  try { adj = await adjuster.forDate(date); SRC = adjuster.sourceSql(adj.offsets); }
  catch (e) { console.log(`  [back-adjust] WARNING back-adjustment FAILED for ${date} (${e.message}); NO adjustment applied, levels are on the OLD basis`); adj = { target: null, offsets: new Map(), pairs: [] }; SRC = 'price_bars_primary'; }
  const shiftOf = (d) => { try { const o = adjuster.offsetOfDate(d, adj.offsets); return Number.isFinite(o) ? o : 0; } catch { return 0; } }; // offset for a value stored per calendar day
  console.log(`  [back-adjust] ${date} target contract ${adj.target ?? 'UNKNOWN (no adjustment)'}; bar offsets onto it: ` +
    ([...adj.offsets].filter(([, o]) => o !== 0).slice(-3).map(([c, o]) => `${c} ${o >= 0 ? '+' : ''}${o}`).join(', ') || 'none'));
  for (const p of adj.pairs.slice(-2)) console.log(`  [back-adjust]   pair ${p.pair}: ${p.offset} via ${p.method} (raw ${p.raw}, n=${p.n}${p.se != null ? `, SE ${p.se.toFixed(3)}` : ''})`);

  // ── 1. Prior day value area + session stats ──────────────────────────────
  // Self-heal (2026-09-15, OPEN_DECISION developing_value_log_stale_fallback_20260915):
  // this query used to be the ONLY thing determining PD_VAH/PD_VAL/PD_POC/PD_HIGH/PD_LOW/
  // PD_CLOSE (and everything derived from them -- the Camarilla pivots below) -- "most recent
  // developing_value_log row before date," with no check that the row is actually for the
  // real prior trading day. If computeAndPersistSession() ever silently skipped a day (its own
  // `if (bars.length < 60) return null` guard, e.g. because price_bars_primary's live branch
  // failed to return that day's bars at 4:05pm when it ran), this query would silently fall
  // back to whichever OLDER row still exists -- the exact "closest prior applicable row" trap
  // CLAUDE.md's own level_prices convention entry already warns about, just one table over.
  // Confirmed real via a full systemic scan: 91 real active_setups rows across 9 distinct
  // dates over 2 months had an entry price matching a real historical bar 24+ hours before
  // their own fired_at -- this exact mechanism. priorBusinessDay() below already queries
  // price_bars_primary directly for the REAL most recent trading day with actual RTH bars --
  // use it as ground truth: if developing_value_log has no row for that exact date, compute
  // and persist it now (reusing the real, canonical function, not reimplemented) before
  // falling back to whatever's already there.
  const priorDay = await priorBusinessDay(date);
  if (priorDay) {
    const hasPriorDayRow = await q(`SELECT 1 FROM developing_value_log WHERE trade_date = $1`, [priorDay]);
    if (hasPriorDayRow.rows.length === 0) {
      console.log(`  [self-heal] developing_value_log missing a row for ${priorDay} (the real prior trading day for ${date}) -- computing it now`);
      try { await computeAndPersistSession(priorDay); }
      catch (e) { console.log(`  [self-heal] computeAndPersistSession(${priorDay}) failed: ${e.message} -- falling back to whatever exists`); }
    }
  }

  const pdRow = await q(`
    SELECT trade_date::text AS td, poc::float, vah::float, val::float,
           session_high::float, session_low::float, session_close::float
    FROM developing_value_log
    WHERE trade_date < $1
    ORDER BY trade_date DESC LIMIT 1
  `, [date]);
  const pd = pdRow.rows[0];
  if (pd) {
    // developing_value_log holds each day on its OWN contract basis (written once, never rewritten at a roll): shift onto this date's contract.
    const pdOff = shiftOf(pd.td);
    if (pdOff) for (const k of ['poc', 'vah', 'val', 'session_high', 'session_low', 'session_close']) if (pd[k] != null) pd[k] += pdOff;
    add('PD_VAH',   pd.vah,           'PRIOR_DAY');
    add('PD_VAL',   pd.val,           'PRIOR_DAY');
    add('PD_POC',   pd.poc,           'PRIOR_DAY');
    add('PD_HIGH',        pd.session_high,  'PRIOR_DAY');
    add('PD_LOW',         pd.session_low,   'PRIOR_DAY');
    add('PD_CLOSE',       pd.session_close, 'PRIOR_DAY');
    if (pd.session_high && pd.session_low)
      add('PD_SESSION_MID', (pd.session_high + pd.session_low) / 2, 'PRIOR_DAY');

    // Floor pivots from PD H/L/C
    const h = pd.session_high, l = pd.session_low, c = pd.session_close;
    if (h && l && c) {
      const pivot = (h + l + c) / 3;
      const range = h - l;
      add('FLOOR_PIVOT', Math.round(pivot * 4) / 4, 'PIVOT');
      add('FLOOR_R1', Math.round((2 * pivot - l) * 4) / 4,    'PIVOT');
      add('FLOOR_R2', Math.round((pivot + range) * 4) / 4,    'PIVOT');
      add('FLOOR_R3', Math.round((h + 2 * (pivot - l)) * 4) / 4, 'PIVOT');
      add('FLOOR_S1', Math.round((2 * pivot - h) * 4) / 4,    'PIVOT');
      add('FLOOR_S2', Math.round((pivot - range) * 4) / 4,    'PIVOT');
      add('FLOOR_S3', Math.round((l - 2 * (h - pivot)) * 4) / 4, 'PIVOT');

      // Camarilla pivots from PD H/L/C
      // R3/S3 = primary reversal zones, R4/S4 = breakout levels
      const camRange = (h - l) * 1.1;
      add('CAM_R1', Math.round((c + camRange / 12) * 4) / 4, 'CAMARILLA');
      add('CAM_R2', Math.round((c + camRange / 6)  * 4) / 4, 'CAMARILLA');
      add('CAM_R3', Math.round((c + camRange / 4)  * 4) / 4, 'CAMARILLA');
      add('CAM_R4', Math.round((c + camRange / 2)  * 4) / 4, 'CAMARILLA');
      add('CAM_S1', Math.round((c - camRange / 12) * 4) / 4, 'CAMARILLA');
      add('CAM_S2', Math.round((c - camRange / 6)  * 4) / 4, 'CAMARILLA');
      add('CAM_S3', Math.round((c - camRange / 4)  * 4) / 4, 'CAMARILLA');
      add('CAM_S4', Math.round((c - camRange / 2)  * 4) / 4, 'CAMARILLA');
    }
  }

  // ── 2. Prior day IB ──────────────────────────────────────────────────────
  // Window fixed 2026-07-14: was BETWEEN 570 AND 599 (30min, 9:30-10:00), which didn't match
  // the 60min IB (570-629, 9:30-10:30) live acd.js has used since this codebase's earliest
  // commit (2026-06-01) and docs/daytype_classifier_v2_candidate.md's documented convention
  // ("Initial Balance closes" at 10:30 ET) -- a real definitional mismatch, not just a timing
  // one. See docs/KNOWN_ISSUES.md item 11. (priorDay already computed above, in section 1's
  // self-heal check -- reused here rather than calling priorBusinessDay() a second time.)
  if (priorDay) {
    const pdIbR = await q(`
      SELECT MAX(high)::float AS h, MIN(low)::float AS l
      FROM ${SRC} pbp
      WHERE symbol = 'NQ' AND ts::date = $1
        AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 629
    `, [priorDay]);
    const pib = pdIbR.rows[0];
    if (pib?.h && pib?.l) {
      add('PD_IB_HIGH', pib.h,                  'PRIOR_DAY');
      add('PD_IB_LOW',  pib.l,                   'PRIOR_DAY');
      add('PD_IB_MID',  (pib.h + pib.l) / 2,    'PRIOR_DAY');
    }
  }

  // ── 3. Overnight high/low (ONH/ONL) ─────────────────────────────────────
  // Globex: 18:00 ET prior CALENDAR day through 09:29 ET current day.
  // FIXED 2026-10-25 (OPEN_DECISION onh_onl_levels_monday_sunday_and_0800_snapshot_20261026): the prior evening used to be the prior BUSINESS day's
  // (Friday for a Monday), which left the whole Sunday-evening Globex session out of every Monday's ONH/ONL (up to 440 pts too narrow; verified
  // against the bars). The Globex session that feeds a trade date always opens at 18:00 the previous CALENDAR day (Sunday for Monday, also correct
  // after a holiday). The window is only complete after 09:29, so server/index.js re-runs this with --category=OVERNIGHT at 09:31 ET.
  const onR = await q(`
    SELECT MAX(high)::float AS onh, MIN(low)::float AS onl
    FROM ${SRC} pbp
    WHERE symbol = 'NQ'
      AND (
        -- prior calendar evening: 18:00-23:59
        (ts::date = ($1::date - 1) AND EXTRACT(hour FROM ts) >= 18)
        OR
        -- overnight into current morning: 00:00-09:29
        (ts::date = $1::date AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) < 570)
      )
  `, [date]);
  const on = onR.rows[0];
  add('ONH', on?.onh, 'OVERNIGHT');
  add('ONL', on?.onl, 'OVERNIGHT');

  // ── 4. OR high/low/mid from acd_daily_log ───────────────────────────────
  const orR = await q(`
    SELECT or_high::float AS orh, or_low::float AS orl
    FROM acd_daily_log WHERE trade_date = $1
  `, [date]);
  const or_ = orR.rows[0];
  if (or_?.orh && or_?.orl) { const o = shiftOf(date); or_.orh += o; or_.orl += o; }
  if (or_?.orh && or_?.orl) {
    add('OR5_HIGH', or_.orh,                    'CURRENT');
    add('OR5_LOW',  or_.orl,                    'CURRENT');
    add('OR5_MID',  (or_.orh + or_.orl) / 2,   'CURRENT');
  }

  // 5-session composite OR: MAX(or_high) / MIN(or_low) across prior 5 sessions
  // (each stored day is shifted by ITS contract's offset before the max/min; same rows and ordering as the old SQL MAX/MIN)
  const or5R = await q(`
    SELECT trade_date::text AS td, or_high::float AS orh, or_low::float AS orl
    FROM acd_daily_log WHERE trade_date < $1 AND or_high IS NOT NULL
    ORDER BY trade_date DESC LIMIT 5
  `, [date]);
  if (or5R.rows.length) {
    const hi = Math.max(...or5R.rows.map(r => r.orh + shiftOf(r.td))), lo = Math.min(...or5R.rows.map(r => r.orl + shiftOf(r.td)));
    if (hi && lo) add('5D_OR_MID', (hi + lo) / 2, 'CURRENT');
  }

  // ── 4b. OR10/OR15/OR30 high/low/mid (current day) ────────────────────────
  // Added 2026-08-12 alongside the OR5 rename, per docs/OR_LENGTH_SEASONALITY_SPEC.md
  // Phase 1 (bar-history backtest dispatched same session, results pending). Unlike
  // OR5 (read from acd_daily_log, itself populated by a separate ACD-parameter-driven
  // process), these compute directly from price_bars_primary -- acd_daily_log only
  // ever stores ONE configured OR length, not multiple simultaneously. Same window
  // convention as the IB block below (bars 570..570+N-1, available at 570+N).
  for (const mins of [10, 15, 30]) {
    const endMin = 570 + mins - 1;
    const orNR = await q(`
      SELECT MAX(high)::float AS h, MIN(low)::float AS l
      FROM ${SRC} pbp
      WHERE symbol = 'NQ' AND ts::date = $1
        AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND $2
    `, [date, endMin]);
    const orN = orNR.rows[0];
    if (orN?.h && orN?.l) {
      add(`OR${mins}_HIGH`, orN.h,                  'CURRENT');
      add(`OR${mins}_LOW`,  orN.l,                  'CURRENT');
      add(`OR${mins}_MID`,  (orN.h + orN.l) / 2,   'CURRENT');
    }
  }

  // ── 5. IB high/low/mid (9:30–10:30 current day) ──────────────────────────
  // Window fixed 2026-07-14: was BETWEEN 570 AND 599 (30min, 9:30-10:00) -- see the matching
  // note on the prior-day IB block above for the full explanation.
  const ibR = await q(`
    SELECT MAX(high)::float AS h, MIN(low)::float AS l
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date = $1
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 629
  `, [date]);
  const ib = ibR.rows[0];
  if (ib?.h && ib?.l) {
    add('IB_HIGH', ib.h,               'CURRENT');
    add('IB_LOW',  ib.l,               'CURRENT');
    add('IB_MID',  (ib.h + ib.l) / 2, 'CURRENT');
  }

  // 10-session composite IB midpoint
  const ib10R = await q(`
    SELECT AVG((h + l) / 2) AS mid FROM (
      SELECT MAX(high)::float AS h, MIN(low)::float AS l
      FROM ${SRC} pbp
      WHERE symbol = 'NQ' AND ts::date IN (
        SELECT DISTINCT ts::date FROM ${SRC} pbp
        WHERE symbol = 'NQ' AND ts::date < $1
          AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 599
        ORDER BY ts::date DESC LIMIT 10
      )
        AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 599
      GROUP BY ts::date
    ) t HAVING COUNT(*) >= 5
  `, [date]);
  if (ib10R.rows[0]?.mid) add('10D_IB_MID', parseFloat(ib10R.rows[0].mid), 'CURRENT');

  // Prior day OR midpoint (from acd_daily_log of prior session)
  const pdOrR = await q(`
    SELECT trade_date::text AS td, (or_high::float + or_low::float) / 2 AS mid
    FROM acd_daily_log WHERE trade_date < $1 AND or_high IS NOT NULL
    ORDER BY trade_date DESC LIMIT 1
  `, [date]);
  if (pdOrR.rows[0]?.mid) add('PD_OR_MID', pdOrR.rows[0].mid + shiftOf(pdOrR.rows[0].td), 'PRIOR');

  // ── 6. Session opens ─────────────────────────────────────────────────────
  // Daily open (first RTH bar)
  const dailyOpenR = await q(`
    SELECT open::float AS o FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date = $1
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) = 570
    ORDER BY ts LIMIT 1
  `, [date]);
  add('DAILY_OPEN', dailyOpenR.rows[0]?.o, 'OPENS');

  // Weekly open ("G-Line" convention: first Globex bar at/after Sunday 6PM ET,
  // the moment the trading week actually begins) -- NOT the Monday RTH open
  // this used to compute. Fixed 2026-07-20 per user clarification (they call
  // this "G-Line" -- see scripts/replay_all_setups.js's own gLineQ, same
  // hour>=18 definition) -- confirmed the live value (28747.75, the Sunday
  // 2026-07-19 18:00 ET bar's open) matches what they see live on their own
  // charts as "weekly open." The prior Monday-RTH-open definition here was a
  // genuine mismatch, not a deliberate design choice.
  const wb = weekBounds(date);
  const sunDate = new Date(wb.mon + 'T12:00:00Z');
  sunDate.setUTCDate(sunDate.getUTCDate() - 1);
  const sun = sunDate.toISOString().slice(0, 10);
  const weekOpenR = await q(`
    SELECT open::float AS o FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) >= 18
    ORDER BY ts LIMIT 1
  `, [sun, wb.fri]);
  add('WEEKLY_OPEN', weekOpenR.rows[0]?.o, 'OPENS');

  // Monthly open (first RTH bar of the calendar month)
  const mb = monthBounds(date);
  const monthOpenR = await q(`
    SELECT open::float AS o FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) = 570
    ORDER BY ts LIMIT 1
  `, [mb.first, mb.last]);
  add('MONTHLY_OPEN', monthOpenR.rows[0]?.o, 'OPENS');

  // ── 7. RTH VWAP (9:30 AM → end of RTH, cumulative for the day) ──────────
  const rthVwapR = await q(`
    SELECT SUM(close::numeric * volume::numeric) / NULLIF(SUM(volume::numeric), 0) AS vwap
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date = $1
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      AND volume > 0
  `, [date]);
  add('RTH_VWAP', rthVwapR.rows[0]?.vwap ? parseFloat(rthVwapR.rows[0].vwap) : null, 'VWAP');

  // Weekly VWAP: ALL SESSIONS from the first Globex bar of the week (Sunday 18:00 ET, or the first bar of that week if Sunday has none: a Monday holiday still starts the
  // week Sunday evening, a Good Friday week starts the next Sunday) up to the START of `date`'s own trade session (the prior evening 18:00). Redefined 2026-10-27 (user:
  // "make it start at Sunday night at Globex start"), same first-Globex-bar-of-the-week anchor WEEKLY_OPEN uses. It used to be RTH bars only from Monday 09:30 (median 10.6
  // points, p90 40, different from this). The upper bound is the start of the trade date, the only cutoff with no lookahead for BOTH the RTH session and the overnight session
  // that belongs to the same trade date (a bound at 09:29 would include bars after an evening Globex fire), and it is identical whenever the job runs (08:00 cron or a backfill).
  // Consequences: no row on the first trade date of a week (nothing before it to average yet: Monday, or Tuesday after a Monday-closed week) and none on weekend dates.
  // History: 2026-07-14 fixed a lookahead through the week's Friday; 2026-10-27 first made the bound exclusive of the trade day (RTH-only), then this. RTH_VWAP stays day-of.
  const dayShift = (d, n) => { const x = new Date(d + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
  const dateDow = new Date(date + 'T12:00:00Z').getUTCDay();
  const weekVwapR = (dateDow >= 1 && dateDow <= 5) ? await q(`
    SELECT SUM(close::numeric * volume::numeric) / NULLIF(SUM(volume::numeric), 0) AS vwap
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
      AND volume > 0
  `, [`${dayShift(wb.mon, -1)} 18:00:00`, `${dayShift(date, -1)} 18:00:00`]) : { rows: [] };
  add('WEEKLY_VWAP', weekVwapR.rows[0]?.vwap ? parseFloat(weekVwapR.rows[0].vwap) : null, 'VWAP');

  // Monthly VWAP: ALL SESSIONS from 00:00 ET on the 1st of the month (during Globex; user 2026-10-27: "start at midnight during Globex of the first day of the month") up to the
  // START of `date`'s own trade session (the prior evening 18:00), the same no-lookahead cutoff WEEKLY_VWAP uses and identical whenever the job runs. Before 2026-10-27 this was RTH
  // bars only from the 1st, as of the prior session. The midnight anchor is by calendar date: the Globex evening of the last day of the previous month (18:00-23:59) belongs to the
  // previous month even though it is the next trade date's session. No row on a trade date that has no earlier bar in its month (the 1st, or the first trading day after a weekend
  // 1st) and none on weekend dates. Reuses `mb` (current month bounds) and `dayShift` from above.
  const monthVwapR = (dateDow >= 1 && dateDow <= 5) ? await q(`
    SELECT SUM(close::numeric * volume::numeric) / NULLIF(SUM(volume::numeric), 0) AS vwap
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
      AND volume > 0
  `, [`${mb.first} 00:00:00`, `${dayShift(date, -1)} 18:00:00`]) : { rows: [] };
  add('MONTHLY_VWAP', monthVwapR.rows[0]?.vwap ? parseFloat(monthVwapR.rows[0].vwap) : null, 'VWAP');

  // ── 8. Prior week H/L/VA ─────────────────────────────────────────────────
  // Prior week = the Mon–Fri week before the current week
  const pwMon = new Date(wb.mon + 'T12:00:00Z');
  pwMon.setUTCDate(pwMon.getUTCDate() - 7);
  const pwFri = new Date(wb.fri + 'T12:00:00Z');
  pwFri.setUTCDate(pwFri.getUTCDate() - 7);
  const pwMonStr = pwMon.toISOString().slice(0, 10);
  const pwFriStr = pwFri.toISOString().slice(0, 10);

  const pwHlR = await q(`
    SELECT MAX(high)::float AS h, MIN(low)::float AS l
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
  `, [pwMonStr, pwFriStr]);
  const pwH = pwHlR.rows[0]?.h;
  const pwL = pwHlR.rows[0]?.l;
  add('PW_HIGH', pwH, 'WEEKLY');
  add('PW_LOW',  pwL, 'WEEKLY');
  if (pwH != null && pwL != null) add('PW_MID', (pwH + pwL) / 2, 'WEEKLY');

  const pwVA = await computeValueArea(pwMonStr, pwFriStr, SRC);
  if (pwVA) {
    add('PW_VAH', pwVA.vah, 'WEEKLY');
    add('PW_VAL', pwVA.val, 'WEEKLY');
    add('PW_POC', pwVA.poc, 'WEEKLY');
  }

  // Weekly floor pivots (PP/R1/R2/S1/S2 using prior-week H/L/close)
  const pwCloseR = await q(`
    SELECT close::float AS c FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
    ORDER BY ts DESC LIMIT 1
  `, [pwMonStr, pwFriStr]);
  const pwC = pwCloseR.rows[0]?.c;
  if (pwH && pwL && pwC) {
    const wPP = (pwH + pwL + pwC) / 3;
    const wRange = pwH - pwL;
    add('WPP', Math.round(wPP * 4) / 4,                    'WEEKLY_PIVOT');
    add('WR1', Math.round((2 * wPP - pwL) * 4) / 4,        'WEEKLY_PIVOT');
    add('WR2', Math.round((wPP + wRange) * 4) / 4,         'WEEKLY_PIVOT');
    add('WS1', Math.round((2 * wPP - pwH) * 4) / 4,        'WEEKLY_PIVOT');
    add('WS2', Math.round((wPP - wRange) * 4) / 4,         'WEEKLY_PIVOT');
  }

  // ── 9. Prior month H/L/VA ────────────────────────────────────────────────
  // Prior month via the clamped shift (2026-10-27). The old `setUTCMonth(getUTCMonth() - 1)` turned July 31 into "June 31" = July 1, so on 17 trading dates
  // since 2023-03 (every 31st after a 30-day month, plus March 29-31) "prior month" was the CURRENT month, the day itself included.
  const pmBounds = monthBounds(shiftMonthsClamped(date, -1));

  const pmHlR = await q(`
    SELECT MAX(high)::float AS h, MIN(low)::float AS l
    FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
  `, [pmBounds.first, pmBounds.last]);
  const pmH = pmHlR.rows[0]?.h;
  const pmL = pmHlR.rows[0]?.l;
  add('PM_HIGH', pmH, 'MONTHLY');
  add('PM_LOW',  pmL, 'MONTHLY');

  const pmVA = await computeValueArea(pmBounds.first, pmBounds.last, SRC);
  if (pmVA) {
    add('PM_VAH', pmVA.vah, 'MONTHLY');
    add('PM_VAL', pmVA.val, 'MONTHLY');
    add('PM_POC', pmVA.poc, 'MONTHLY');
  }

  // Monthly floor pivots (PP/R1/R2/S1/S2 using prior-month H/L/close)
  const pmCloseR = await q(`
    SELECT close::float AS c FROM ${SRC} pbp
    WHERE symbol = 'NQ' AND ts::date BETWEEN $1 AND $2
      AND EXTRACT(hour FROM ts) * 60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
    ORDER BY ts DESC LIMIT 1
  `, [pmBounds.first, pmBounds.last]);
  const pmC = pmCloseR.rows[0]?.c;
  if (pmH && pmL && pmC) {
    const mPP = (pmH + pmL + pmC) / 3;
    const mRange = pmH - pmL;
    add('MPP', Math.round(mPP * 4) / 4,                    'MONTHLY_PIVOT');
    add('MR1', Math.round((2 * mPP - pmL) * 4) / 4,        'MONTHLY_PIVOT');
    add('MR2', Math.round((mPP + mRange) * 4) / 4,         'MONTHLY_PIVOT');
    add('MS1', Math.round((2 * mPP - pmH) * 4) / 4,        'MONTHLY_PIVOT');
    add('MS2', Math.round((mPP - mRange) * 4) / 4,         'MONTHLY_PIVOT');
  }

  // ── 10. 3-month VA ───────────────────────────────────────────────────────
  // Resolved 2026-07-19 (was OPEN_DECISION 3m_val_poc_same_day_lookahead_risk): this used
  // to end at `date` inclusive, the only VA/POC level in this file that did — every sibling
  // (PW, PM, PY above/below) bounds to a period fully BEFORE the current one starts, and
  // VA/POC is a completed-prior-period structural reference everywhere else in this
  // codebase, never a live-accumulating running stat the way VWAP legitimately is (that's
  // WEEKLY_VWAP/MONTHLY_VWAP's own explicitly-documented, deliberate exception, immediately
  // below the prior comment block that used to sit here). Confirmed via git log -S: this is
  // the original 2026-07-01 code (commit 53ccf6f), never modified since, and that commit's
  // own message frames it as "prior week/month/3M value areas" — grouped with PW/PM's
  // completed-prior-period convention, not the VWAP one. Zero SETUP_STATUS/active_setups
  // history existed for 3M_VAL_FADE/3M_POC_FADE at fix time (never fired), so this closes
  // cleanly with no live calibration to reconcile. Bounds the trailing-3-month window at
  // `date - 1` (yesterday) instead of `date` — same rolling-lookback length, just point-in-
  // time-safe like every other VA/POC level.
  const m3Start = threeMonthStart(date);
  const m3EndD = new Date(date + 'T12:00:00Z');
  m3EndD.setUTCDate(m3EndD.getUTCDate() - 1);
  const m3End = m3EndD.toISOString().slice(0, 10);
  const m3VA = await computeValueArea(m3Start, m3End, SRC);
  if (m3VA) {
    add('3M_VAH', m3VA.vah, 'QUARTERLY');
    add('3M_VAL', m3VA.val, 'QUARTERLY');
    add('3M_POC', m3VA.poc, 'QUARTERLY');
  }

  // ── 11. Prior year VA ────────────────────────────────────────────────────
  // Prior COMPLETE calendar year (Jan 1 - Dec 31 of year-1) — same "prior period,
  // fully before the current one starts" convention as PW/PM above, deliberately NOT
  // the 3M block's date-inclusive rolling-window pattern (that one has an open,
  // unresolved lookahead-risk question — see OPEN_DECISION 3m_val_poc_same_day_lookahead_risk
  // — this file's prior-year block should not inherit the same ambiguity). Added 2026-07-19.
  const pyD = new Date(date + 'T12:00:00Z');
  pyD.setUTCFullYear(pyD.getUTCFullYear() - 1);
  const pyBounds = yearBounds(pyD.toISOString().slice(0, 10));
  const pyVA = await computePriorYearValueArea(pyBounds.first, pyBounds.last, SRC);
  if (pyVA) {
    add('PY_VAH', pyVA.vah, 'YEARLY');
    add('PY_VAL', pyVA.val, 'YEARLY');
    add('PY_POC', pyVA.poc, 'YEARLY');
  }

  return levels;
}

// ─── Write levels to DB ────────────────────────────────────────────────────
async function writeLevels(date, levels) {
  if (!levels.length) return;
  const values = levels.map((l, i) =>
    `($1, $${i * 3 + 2}, $${i * 3 + 3}, $${i * 3 + 4}, NOW())`
  ).join(', ');
  const params = [date, ...levels.flatMap(l => [l.name, l.price, l.category])];
  await q(`
    INSERT INTO level_prices (trade_date, level_name, price, category, computed_at)
    VALUES ${values}
    ON CONFLICT (trade_date, level_name) DO UPDATE
      SET price = EXCLUDED.price, category = EXCLUDED.category, computed_at = NOW()
  `, params);
}

// ─── Main ──────────────────────────────────────────────────────────────────
const args = process.argv.slice(2);
const isBackfill = args.includes('--backfill');
const fromIdx = args.indexOf('--from');
const fromDate = fromIdx >= 0 ? args[fromIdx + 1] : null;
// --category=X (2026-08-31, OPEN_DECISION compute_levels_11am_cron_overwrites_full_session_levels):
// still computes every category exactly as before (no change to any query above), only
// filters what actually gets upserted -- lets the 11am-ET post-IB cron (server/index.js)
// re-run JUST the same-day-forming CURRENT levels (OR/IB) without also re-writing RTH_VWAP
// with a partial-session (9:30-11:00) average into the same column a full-session read
// would use. Omitted entirely (the normal case, every other caller) = writes everything,
// unchanged behavior.
const categoryArg = args.find(a => a.startsWith('--category='));
const categoryFilter = categoryArg ? categoryArg.split('=')[1] : null;
// --categories=A,B,C (2026-10-26): a LIST version of --category, used by the pre-open "ensure the next session's level row exists" cron in server/index.js (the
// categories that depend only on already-completed sessions: PRIOR_DAY, CAMARILLA, PIVOT, WEEKLY*, MONTHLY*, QUARTERLY, YEARLY, PRIOR). --dry prints what would be
// written without touching level_prices (used to verify the early set equals what the full run writes).
const categoriesArg = args.find(a => a.startsWith('--categories='));
const categoriesFilter = categoriesArg ? new Set(categoriesArg.split('=')[1].split(',').filter(Boolean)) : null;
const isDry = args.includes('--dry');

if (isBackfill) {
  // Get all trading dates from developing_value_log
  const datesR = await q(`
    SELECT trade_date::text AS d FROM developing_value_log
    WHERE ($1::date IS NULL OR trade_date >= $1::date)
    ORDER BY trade_date
  `, [fromDate]);
  const dates = datesR.rows.map(r => r.d.slice(0, 10));
  console.log(`Backfilling ${dates.length} dates from ${dates[0]} to ${dates[dates.length - 1]}`);

  let done = 0;
  for (const date of dates) {
    try {
      const levels = await computeLevelsForDate(date);
      await writeLevels(date, levels);
      done++;
      if (done % 50 === 0) console.log(`  ${done}/${dates.length} (${date})`);
    } catch (e) {
      console.error(`  ERROR ${date}: ${e.message}`);
    }
  }
  console.log(`Done. ${done} dates processed.`);
} else {
  // Single date -- args[0] is the date positional, so skip anything starting with '--'
  // (a flag like --category=X) when looking for it.
  const date = args.find(a => !a.startsWith('--')) || new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' });
  console.log(`Computing levels for ${date}${categoryFilter ? ` (category=${categoryFilter} only)` : ''}...`);
  const allLevels = await computeLevelsForDate(date);
  const levels = categoriesFilter ? allLevels.filter(l => categoriesFilter.has(l.category)) : categoryFilter ? allLevels.filter(l => l.category === categoryFilter) : allLevels;
  if (!isDry) await writeLevels(date, levels);
  console.log(`${isDry ? 'DRY RUN, wrote nothing; would write' : 'Wrote'} ${levels.length} levels:`);
  levels.forEach(l => console.log(`  ${l.name.padEnd(16)} ${l.price}  [${l.category}]`));
}

await pool.end();
