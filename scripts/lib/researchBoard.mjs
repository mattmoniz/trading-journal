// Research status board (2026-11-12, user: "There is a lot to follow on the monitor and learning page to scroll... 3 sections, green yellow red, to help me know what is
// showing promise" and "How do I not lose sight of this?"). Key `researchBoard` of public/learning_monitor.json; the phone Monitor tab (server/public/quick-check.html
// researchBoardBox) and the app (src/components/dashboard/ResearchBoardSection.jsx) render it at the top with All / Green / Yellow / Red filters that also hide the detail cards.
//   GREEN  = showed something on history (a LEAD or a near-miss) and is being checked on new trades now.
//   YELLOW = logging or trading forward with no result yet in either direction.
//   RED    = tested and not shown (parsed from docs/IMPROVEMENT_REGISTER_20261104.md, the register is the source of truth); listed for the record, nothing to watch.
// Counts come from the other summaries already in the monitor JSON (never typed in). No P&L, win rate or result is shown before a read (each test's own prereg).
// A curated GREEN/YELLOW item whose register row now says NOT SHOWN (and no LEAD) is moved to RED automatically, so the board cannot stay rosier than the register.
import fs from 'fs';
import { query } from '../../server/db.js';

const REGISTER = new URL('../../docs/IMPROVEMENT_REGISTER_20261104.md', import.meta.url).pathname;
const RED_PAT = /NOT SHOWN|PARKED|RETIRED|CLOSED|^NULL|NOTHING RECOMMENDED/;
const ACRONYMS = ['ES', 'NQ', 'RTH', 'IB', 'VWAP', 'ETH', 'DIVR', 'ROC3', 'ROC10', 'ROC', 'ML', 'AMT', 'ETR', 'MFE', 'POC', 'TPO', 'DOM', 'ADR20', 'ADR', 'EOD', 'HAR-X', 'C1', 'T1', 'T2', 'V2', 'V1', 'B/D', 'Sim1'];
const RED_LIMIT = 40;

// Register rows -> { row, title, status, text }: status = the last non-empty cell (the register's Status column), text = the whole row. Pure (takes the markdown) so it is unit-testable.
// { withSuffix: true } (Research Lab catalog, 12-04) also returns lettered rows such as 9a..9j with `id` = '9a' and `row` = 9; default unchanged.
export function parseRegister(md, { withSuffix = false } = {}) {
  const out = [];
  for (const line of md.split('\n')) {
    const m = line.match(withSuffix ? /^\|\s*(\d+)([a-z]?)\s*\|/ : /^\|\s*(\d+)()\s*\|/); if (!m) continue;
    const cells = line.split('|').slice(1, -1).map((c) => c.trim()); const filled = cells.filter(Boolean);
    const rec = { row: Number(m[1]), title: cells[1] || '', status: filled.length > 2 ? filled[filled.length - 1] : '', text: line };
    if (withSuffix) { rec.id = `${m[1]}${m[2]}`; rec.cells = cells; }
    out.push(rec);
  }
  return out;
}
// Red = the Status column says the idea was tested and is not being watched (NOT SHOWN, PARKED, RETIRED, CLOSED, NULL); a status naming a LEAD stays out of red.
export function isRedStatus(status) { return RED_PAT.test(status) && !/\bLEAD\b|\(lead\)/i.test(status); }
export const isCandidate = (status) => /^CANDIDATE/.test(status);
// "LIQUIDITY PULL: HOLD LONGER WHEN THE TRADE STARTS FAST (user ...)" -> "Liquidity pull: hold longer when the trade starts fast"
export function plainTitle(t) {
  let s = t.replace(/\s*\((user|Argon|strategy review|work plan|outside review|found as|lead from|memory|C1 from|the user|same note|blueprint|rows? \d)[^)]*\)?.*$/i, '').replace(/`/g, '').trim();
  const keep = new Set(ACRONYMS);                                         // shouting register words -> lower case, acronyms and single letters kept, first letter capital
  s = s.split(' ').map((w) => { const core = w.replace(/[^A-Za-z0-9/-]/g, ''); return (core.length >= 2 || core === 'A') && /[A-Z]/.test(core) && core === core.toUpperCase() && !keep.has(core) ? w.toLowerCase() : w; }).join(' ');
  s = s.charAt(0).toUpperCase() + s.slice(1);
  return s.length > 110 ? `${s.slice(0, 107)}...` : s;
}
// Rough calendar date a read is reached at the pace seen so far (null before any count); the pace is per calendar day, so weekends are already in it.
export function estimateDate(count, target, sinceIso, nowMs = Date.now()) {
  if (!(count > 0) || !sinceIso || count >= target) return null;
  const days = Math.max(1, (nowMs - new Date(`${sinceIso.slice(0, 10)}T12:00:00Z`).getTime()) / 86400000);
  const perDay = count / days; const left = (target - count) / perDay;
  return new Date(nowMs + left * 86400000).toISOString().slice(0, 10);
}

function item(o) {
  const parts = (o.parts || [{ count: o.count, target: o.target }]).map((p) => ({ ...p, count: Number.isFinite(p.count) ? p.count : null }));
  const known = parts.filter((p) => p.count != null);
  const due = !o.readDone && parts.length > 0 && (o.dueWhen === 'any' ? known.some((p) => p.count >= p.target) : known.length === parts.length && parts.every((p) => p.count >= p.target));
  const lagging = known.length ? known.reduce((a, b) => (a.count / a.target <= b.count / b.target ? a : b)) : null;
  const noData = parts.length > 0 && known.length > 0 && known.every((p) => p.count === 0);   // 2026-11-12 user: green items at 0/60 looked positive with no data
  return { ...o, what: o.readDone ? `${o.readDone} ${o.what || ''}`.trim() : o.what, parts, due, noData, estDate: o.estDate ?? (lagging ? estimateDate(lagging.count, lagging.target, o.since) : null) };
}

// out = the learning_monitor.json object built so far (vacuumLive, simForwardTest, capitulationShadow, levelConfluence ...). Missing keys give null counts (cv-112).
export async function researchBoard(out, { queryFn = query, registerText = null, fwdCountsOverride = null } = {}) {
  const fl = out?.vacuumLive?.forwardLabels || {}, sl = out?.vacuumLive?.structureLog || {}, sft = out?.simForwardTest || {}, cap = out?.capitulationShadow || {}, lc = out?.levelConfluence || {};
  const streams = sft.streams || [], g = sft.guard || {}, dr = sft.dayRegime || {};
  const FROZEN_A3 = new Set(['VACUUM|GBX', 'VACUUM|RTH', 'TURN|GBX']);   // docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md amendment A3 (2026-11-24)
  let onva = null; const lct = { tell: null, days: [] };
  try {   // level-confluence tags only (no outcome); the tell cutoff is the frozen amendment A2 value of docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md, not a tunable threshold
    const cl = `(ahead_dist_adr > 0.3784 OR behind_cross_min <= 3)`;
    lct.tell = (await queryFn(`SELECT count(*) FILTER (WHERE ${cl})::int clear_n, count(DISTINCT trade_date) FILTER (WHERE ${cl})::int clear_days, count(*) FILTER (WHERE NOT COALESCE(${cl}, false))::int other_n,
      count(DISTINCT trade_date) FILTER (WHERE NOT COALESCE(${cl}, false))::int other_days FROM level_confluence_tags WHERE setup = 'TELL'`)).rows[0] || null;
    lct.days = (await queryFn(`SELECT setup, track, count(DISTINCT trade_date)::int days FROM level_confluence_tags WHERE setup IN ('VACUUM', 'TURN') GROUP BY 1, 2 ORDER BY 1, 2`)).rows;
  } catch { /* table absent: counts stay null (cv-112) */ }
  try { onva = (await queryFn(`SELECT count(*) FILTER (WHERE forward AND onva_side IS NOT NULL)::int n FROM day_regime_log`)).rows[0].n; } catch { onva = null; }
  let fwdc = {};   // forward shadow logs A / B / C (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md) + tellBarSpeed + volClockLive: counts only, blind
  if (fwdCountsOverride != null) { fwdc = fwdCountsOverride; }
  else { try { fwdc = JSON.parse((await import('node:fs')).readFileSync(new URL('../../public/forward_shadow_counts.json', import.meta.url), 'utf8')); } catch { fwdc = {}; } }
  let gin = null;   // row 108 (row 34 A2 forward read, 2026-11-12): taken Globex liquidity pull fires with a final outcome since the freeze, split by whether a same-direction Globex level setup was open (counts only, blind)
  try {
    gin = (await queryFn(`SELECT count(*) FILTER (WHERE inn)::int in_n, count(*) FILTER (WHERE NOT inn)::int other_n FROM (SELECT EXISTS (SELECT 1 FROM active_setups a WHERE a.bet_class IN ('GLOBEX_LEVEL', 'VALUE_FADE')
      AND a.origin_status IN ('ACTIVE', 'SHADOW') AND a.is_cluster_primary AND a.setup_type !~ '^VACUUM_EXP' AND a.trade_date >= '2026-11-12' AND NOT (a.fired_at::time >= '09:30' AND a.fired_at::time < '16:00')
      AND (CASE WHEN a.setup_type ~ '_SHORT' THEN -1 ELSE 1 END) = e.direction AND a.fired_at < e.fired_at AND (a.resolved_at IS NULL OR a.resolved_at > e.fired_at)) inn
      FROM vacuum_live_events e WHERE e.track = 'GBX' AND e.taken AND e.outcome_at IS NOT NULL AND e.fired_at >= '2026-11-12 20:14:00') x`)).rows[0] || null;
  } catch { gin = null; }
  let lsh = null;   // row 109 (row 34 A3F forward shadow, 2026-11-12): live VALUE_FADE RTH setups a same-direction liquidity pull fired into while open (approximate, counts only; the exact read is scripts/vacuum_live/level_shape_forward.py)
  try {
    lsh = (await queryFn(`SELECT count(*)::int n FROM active_setups a WHERE a.fired_at >= '2026-11-12 20:36:00' AND a.bet_class = 'VALUE_FADE' AND a.origin_status IN ('ACTIVE', 'SHADOW') AND a.is_cluster_primary
      AND a.resolved_at IS NOT NULL AND a.fired_at::time >= '09:30' AND a.fired_at::time < '16:00' AND EXISTS (SELECT 1 FROM vacuum_live_events e WHERE e.taken AND e.fired_at > a.fired_at AND e.fired_at < a.resolved_at
      AND e.direction = (CASE WHEN a.setup_type ~ '_SHORT' THEN -1 ELSE 1 END))`)).rows[0]?.n ?? null;
  } catch { lsh = null; }
  let gated = null;   // Globex liquidity pull fires taken since the level gate (row 108) and gap gate (row 111) were both live (restart 2026-11-12 21:17 ET); counts only
  try { gated = (await queryFn(`SELECT count(*)::int n FROM vacuum_live_events WHERE track = 'GBX' AND taken AND fired_at >= '2026-11-12 21:17:00'`)).rows[0]?.n ?? null; } catch { gated = null; }
  let rel = null;   // scheduled releases that have happened since the 2026-11-14 freeze of the forward count (register row 115); counts only
  try { rel = (await queryFn(`SELECT count(*)::int n FROM event_calendar WHERE event_type IN ('CPI','NFP','FOMC_DECISION') AND event_date > '2026-11-13' AND event_date < CURRENT_DATE`)).rows[0]?.n ?? null; } catch { rel = null; }
  // regime call log RETIRED 2026-11-18 (user: 'I feel like the call logging should go'; 0 calls were ever logged; the user's calls are not the yardstick)
  let dbt = null;   // register row 150: defended-break context tags on Globex setup fires (counts only, no outcome); progress = the family closest to 20 WITH and 20 AGAINST
  try {
    const fam = (await queryFn(`SELECT regexp_replace(setup_type, '_(LONG|SHORT)(_OVERNIGHT)?$', '') fam, count(*) FILTER (WHERE relation = 'WITH')::int w, count(*) FILTER (WHERE relation = 'AGAINST')::int ag
      FROM defended_break_tags GROUP BY 1`)).rows;
    dbt = fam.length ? fam.reduce((b, f) => (Math.min(f.w, f.ag) > Math.min(b.w, b.ag) ? f : b)) : { fam: null, w: 0, ag: 0 };
  } catch { dbt = null; }
  let gapCell = null;   // register row 123: Globex vacuum events whose gap state was logged passively (vacuum_live_events.gap_*) and was FAILED_NOW; counts only
  try { gapCell = (await queryFn(`SELECT count(*)::int n FROM vacuum_live_events WHERE track = 'GBX' AND gap_logged_at IS NOT NULL AND gap_failed_now`)).rows[0] || null; } catch { gapCell = null; }
  let pwNights = null, flushN = null;   // register row 121: PW_POC_FADE_SHORT_OVERNIGHT nights and GLOBEX_FLUSH_REVERSAL_SHORT trades since the 2026-06-15 forward start (counts only)
  try { pwNights = (await queryFn(`SELECT count(DISTINCT trade_date)::int nights FROM active_setups WHERE setup_type = 'PW_POC_FADE_SHORT_OVERNIGHT' AND is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15'`)).rows[0] || null; } catch { pwNights = null; }
  try { flushN = (await queryFn(`SELECT count(*)::int n FROM active_setups WHERE setup_type = 'GLOBEX_FLUSH_REVERSAL_SHORT' AND is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15'`)).rows[0] || null; } catch { flushN = null; }
  let blf = null;   // register row 376: the pooled 'with the break' lean, forward (rows 366 / 83 from the live watch flag's log; on time, good days, one entry bar and side once). Counts only, no outcome; row 369's single-print entries are rebuilt only at the read
  try {
    blf = (await queryFn(`SELECT count(DISTINCT (l.trade_date, l.side, l.entry_ts))::int n FROM edge_test_log l JOIN edge_test_days d ON d.root = l.root AND d.trade_date = l.trade_date
      WHERE l.root = 'NQ' AND l.event = 'TEST' AND l.trade_date >= '2026-12-08' AND l.late_min <= 3 AND d.state = 'OK' AND COALESCE(d.n_mismatch, 0) = 0 AND COALESCE(d.cash_bars, 390) >= 300
      AND (l.num >= 4 OR (l.num >= 2 AND EXISTS (SELECT 1 FROM edge_test_log o WHERE o.root = l.root AND o.trade_date = l.trade_date AND o.kind = l.kind AND o.side = -l.side AND o.event = 'TEST' AND o.reclaim_ts < l.poke_ts)))`)).rows[0]?.n ?? null;
  } catch { blf = null; }
  const minN = (a) => (a.length ? Math.min(...a) : null);
  const items = [
    // ---- GREEN: something showed on history; checking it on new trades ----
    ...streams.map((s) => item({ color: 'green', group: 'Sim1 forward test', name: s.name, card: 'sft-box', row: 85, since: (s.start || '2026-11-12').slice(0, 10),
      what: `Close to profitable on history (not proven); now placing real Sim1 orders. ${s.fires || 0} fires so far, ${s.live || 0} sent live.`, count: s.resolved_filled, target: s.readAt || sft.readAt || 60, unit: 'closed trades with a fill' })),
    item({ color: 'yellow', name: 'Dynamic key-level targets on the 5 core RTH fades (shadow, Gemini)', card: null, slugKey: 'fwd_core_fade_targets', since: '2026-11-16', readDone: 'Read done 2026-12-02 (look 782): NOT SHOWN. Dynamic targets -$13.31/trade vs as traded (90% CI -$30.38 to +$6.00, N 71, MDE about $27); parked, live targets unchanged.', what: 'Looked strong only on data that included the sealed window; logged forward, no orders, live targets unchanged. Read once at 60: node scripts/forward/core_fade_target_forward.mjs read', count: fwdc.coreFadeTargets?.n ?? null, target: 60, unit: 'qualified fades' }),
    item({ color: 'yellow', name: 'Globex 2000V liquidity pull on quieter regimes (shadow, Gemini)', card: null, slugKey: 'fwd_gbx_2000v', since: '2026-11-16', what: 'ADR20 at or below its 250-day median, 20-bar hold. In-sample only so far; logged forward, no orders. Read once at 60: ./venv/bin/python3 scripts/forward/gbx_2000v_forward.py read', count: fwdc.gbx2000v?.n ?? null, target: 60, unit: 'trades' }),
    item({ color: 'yellow', name: 'Close a trade that has gone nowhere: 60 minutes vs a volatility clock (your sigma-time idea; forward read, no orders)', card: null, slugKey: 'fwd_time60_no_progress', since: '2026-11-27',
      what: 'Trades with no favourable move lose when held. Two clocks judged on new days: a fixed 60 minutes, and your volatility clock (exit once the market has moved 2 normal trade lifetimes without our trade moving; history +$4,280, beat random). One read at about 40 exits or 2027-05-28. docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md'
        + (fwdc.volClockLive ? ` · Live watcher (counts only): ${fwdc.volClockLive.trades_watched ?? 0} watched (${fwdc.volClockLive.open_watched ?? 0} open), ${fwdc.volClockLive.would_close ?? 0} would-close, ${fwdc.volClockLive.stale_minutes ?? 0} stale min, hb ${fwdc.volClockLive.last_heartbeat || 'none'}` : ''),
      count: fwdc.volClockLive?.would_close ?? null, target: 40, unit: 'forward would-close exits (B_K20_M010)' }),
    item({ color: 'green', name: 'AMT tell: skip when its 500-contract bar is unusually fast and speeding up (shadow log, no orders)', card: null, slugKey: 'fwd_tell_bar_speed', since: '2026-11-27', what: 'Your bar-speed idea: on 2 years of tell trades skipping these fires added about +$2,200 (checked twice). Logging what the skip would do on live tell fires; P&L stays hidden until the read at 40 flagged fires (cap 2027-09-30): scripts/amt_tell_live/bar_speed_shadow_tag.py --read', count: fwdc.tellBarSpeed?.flagged ?? null, target: 40, unit: 'flagged tell fires' }),
    item({ color: 'green', name: 'Strong open at 09:59 (opening half hour, in before 10:00): forward paper log, counts only', card: null, row: 297, slugKey: 'fwd_open_half_hour', since: '2026-12-07',
      what: 'Confirmed on 2011-2016 history (row 296). Every new US session is logged the night after: the 09:59 reading and, if it is a top or bottom fifth, how the two-hour trade went. Results stay hidden until a read. First read at 40 trades (about 4-5 months) can only say tracking / undecided / weaker; it cannot confirm. Read once: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_forward.py read <N>. docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md',
      parts: [{ label: 'paper-log trades (results hidden until a read)', count: fwdc.openHalfHour?.n ?? null, target: fwdc.openHalfHour?.target ?? 40 },
        { label: `10:00 push health count: ${fwdc.openHalfHourPush?.with ?? 0} mornings with the open, ${fwdc.openHalfHourPush?.against ?? 0} against${fwdc.openHalfHourPush?.history_share != null ? ` (history about ${Math.round(fwdc.openHalfHourPush.history_share * 100)} in 100)` : ''}; one reading at`, count: fwdc.openHalfHourPush?.days ?? null, target: fwdc.openHalfHourPush?.target ?? 40 }],
      unit: 'NQ trade days (top / bottom fifth openings)' }),
    item({ color: 'green', name: 'Go WITH the break at a well-tested edge (4th test on / after the other edge held / beside a single print): forward record, no orders', card: null, row: 376, slugKey: 'fwd_break_lean', since: '2026-12-08',
      what: 'Fading an edge that keeps getting tested lost on 2010-2016 and 2016-2025; taking the same entry WITH the break made +$18.77 a trade on 2016-25 and +$10.48 on 2010-16 (positive, not clear). The live watch flag logs every test; results stay hidden. ONE pooled read at 930 entries (about 2.4 years; the single-print part is rebuilt from bars then): scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_lean_forward.py read. This count is the logged part only (about 56 in 100 of the pool), so it flags at 520. docs/BREAK_LEAN_VAULT_PREREG_20261207.md section 11',
      count: blf, target: 520, unit: 'logged entries (4th test on, or after the other edge held)' }),
    item({ color: 'yellow', name: 'Early-session direction (gap accepted) on later RTH setups (shadow, Gemini)', card: null, slugKey: 'fwd_early_direction', since: '2026-11-16', what: 'Do setups that go with the morning gap-acceptance do better? Read once at 60 a side and 10 labelled days: ./venv/bin/python3 scripts/forward/early_direction_forward.py read', parts: [{ label: 'with', count: fwdc.earlyDirection?.n_with ?? null, target: 60 }, { label: 'against', count: fwdc.earlyDirection?.n_against ?? null, target: 60 }, { label: 'labelled days', count: fwdc.earlyDirection?.labelled_days ?? null, target: 10 }] }),
    item({ color: 'yellow', name: 'Globex gap failed-now cell (passive log): against the gap after a gap has failed?', card: null, row: 123, slugKey: 'row123_gap_cell', since: '2026-11-16', what: 'On the older data, after a LARGE opening gap has failed (two closes back through the prior close) trading against the gap was +5 vs -2 with it (+7, uninformative). Every Globex event now records the gap state passively; a powered read needs about 300 such events, so this only counts. Logging only, no gate change.',
      parts: [{ label: 'failed-now events logged', count: gapCell?.n ?? null, target: 75 }, { label: 'for a powered read', count: gapCell?.n ?? null, target: 300 }], unit: 'Globex events with the gap state recorded and failed now' }),
    item({ color: 'yellow', name: 'PW POC overnight fade, short (shadow): payoff shape', card: null, row: 121, slugKey: 'row121_pwpoc', since: '2026-08-27', what: 'About 2:1 payoff (52% wins, +$148 vs -$73), +$40 a trade, ambient overnight shorts about +$2: promising, not yet separable from zero at 16 nights. Winners are INCLUDED (your rule). Re-read ONCE at 30 nights: node scripts/payoff_shape_eval.mjs (mean CI, random-time placebo, paired vs flipped).', count: pwNights?.nights ?? null, target: 30, unit: 'nights with a resolved trade' }),
    item({ color: 'yellow', name: 'Globex flush reversal short (shadow): payoff shape', card: null, row: 121, slugKey: 'row121_flush', since: '2026-09-02', what: '7 of 9 wins, +$214 a trade, but same-night random shorts made +$87 (drift) and its mirror long loses -$248. Too few trades to call (needs 20). Counts trades toward 20.', count: flushN?.n ?? null, target: 20, unit: 'resolved trades' }),
    item({ color: 'yellow', name: 'Swing10 tight-wall tag on opening-hour fades (silent, shadow)', card: null, row: 119, slugKey: 'fwd_swing10_tag', since: '2026-11-16', what: 'Do daytime fades with an unbroken swing close ahead do better in the first 90 minutes? History says yes (+$16.7 a trade in 2026, uninformative on the older replay, uneven by month). Silent tag, no orders. Day 40 = quit-early check only; day 100 = the real read: node scripts/swing10_forward_read.mjs',
      parts: [{ label: 'futility check', count: fwdc.swing10Tag?.days ?? null, target: 40 }, { label: 'final read', count: fwdc.swing10Tag?.days ?? null, target: 100 }], unit: 'forward opening-hour trading days' }),
    item({ color: 'yellow', name: 'Level setups that switch to the liquidity pull exit (shadow)', card: 'vl-box', row: 109, since: '2026-11-12', readDone: 'PARKED 2026-11-27 with the liquidity pull line (user parked it 2026-11-24; reopen only on the user word). Forward rows keep logging; the read stays in the register row.', what: 'History: +$6.57 a trade, not proven (half the data and 5 days carry it). Logged on live level setups, no orders; read once at 60 (node script level_shape_forward.py read).', count: lsh, target: 60, unit: 'RTH level setups a pull fired into (approx.)' }),
    item({ color: 'red', name: 'Globex liquidity pull inside an open Globex level setup', card: 'vl-box', row: 108, since: '2026-11-12', readDone: 'Read done 2026-12-04: NOT SHOWN, parked. Fires inside an open level setup +12.3 pts vs -4.6 for the others (gap +16.9, interval -10 to +39, crosses zero); too few to tell (smallest detectable gap 38 pts).', what: 'Globex fires with a same-direction level setup open were about flat; the others lost badly (-15.9 a trade, Oct-Nov). Not proven; read once at 30.', count: gin ? gin.in_n : null, target: 30, unit: 'taken Globex fires inside an open level setup' }),
    item({ color: 'green', name: 'Fade small liquidity-pull thrusts that ES did not join', card: 'vl-box', row: 79, since: '2026-11-12', readDone: 'PARKED 2026-11-27 with the liquidity pull line (user parked it 2026-11-24; reopen only on the user word). Forward rows keep logging; the read stays in the register row.', what: 'The history lead was a lookahead bug (corrected 11-12: +0.74, not shown). Forward rows still logged and read at 60, no orders.', count: fl.fade_small, target: fl.target || 60, unit: 'forward rows' }),
    item({ color: 'green', name: 'Liquidity pull: ES joined vs NQ-only thrusts', card: 'vl-box', row: 77, since: '2026-11-12', readDone: 'PARKED 2026-11-27 with the liquidity pull line (user parked it 2026-11-24; reopen only on the user word). Forward rows keep logging; the read stays in the register row.', what: 'The history lead was a lookahead bug (corrected 11-12: ES-joined -2.41 vs NQ-only -1.55, not shown). Forward label still logged, no orders.', count: fl.nq_only, target: fl.target || 60, unit: 'NQ-only forward rows' }),
    item({ color: 'green', name: 'RTH open outside overnight value = more directional day', card: 'sft-box', row: 94, since: '2026-11-13', what: 'A lead on history (1 of 2 tests). Logged nightly with the day regime log; read together at 60 days.', count: onva, target: 60, unit: 'forward days' }),
    item({ color: 'green', name: 'Capitulation as an exit for open trades', card: 'cs-box', row: 30, since: '2026-11-09', what: 'Leads on history; the shadow logger marks where a capitulation would have closed each open trade. Needs rare events, so months.',
      parts: [{ label: 'at a session boundary', count: cap.c1?.events, target: cap.c1?.floorEvents || 20 }, { label: 'at a defended pivot', count: cap.c2?.events, target: cap.c2?.floorEvents || 20 }], unit: 'signalled events (and 10 days)' }),
    // ---- YELLOW: logging / trading forward, no result yet ----
    item({ color: 'yellow', name: 'Entry drift guard (log only)', card: 'sft-box', row: 75, readDone: 'Read 1 done 2026-11-15: FAIL, stays log-only (the one large miss was not flagged). Next: per-family history amendment, then read at 60.', since: '2026-11-12', what: 'Would it skip market entries that slip too far? Read decides whether to switch it on.', count: g.filled_entries, target: g.readAt || 30, unit: 'filled entries checked' }),
    item({ color: 'yellow', name: 'Day regime: opening gap and level-map density', card: 'sft-box', row: 89, since: '2026-11-13', what: 'Why some days everything works: gap-down days and sparse level maps looked better in 85 days of history (descriptive only).', count: dr.forwardDays, target: dr.readAt || 60, unit: 'forward days' }),
    item({ color: 'red', name: 'Liquidity pull: grind-day gate (thin-book day state)', card: 'vl-box', row: 73, since: '2026-11-12', readDone: 'Read done 2026-12-04: NOT CONFIRMED, parked. Grind days -0.8 pts vs +3.3 on other days (gap +4.1, interval -2 to +12): the opposite of the history lead, and inside noise.', what: 'Do pulls on slow grind days do worse?',
      parts: [{ label: 'grind days', count: fl.daylow, target: fl.target || 60 }, { label: 'other days', count: fl.not_daylow, target: fl.target || 60 }], unit: 'forward rows each side' }),
    item({ color: 'yellow', name: 'Liquidity pull: day structure and hang-on exit log', card: 'vl-box', row: 70, since: '2026-11-11', readDone: 'Read 1 done 2026-12-15: CONTINUE. Hang-on +1.9 pts a trade better than the 30-bar exit on 60 rows, interval -32 to +34 (far too wide to call). Read 2 at 120.', what: 'Would holding with the day structure beat the 30-bar exit? Outcome hidden until the read.', count: sl.finalWithRth, target: sl.target || 60, unit: 'taken RTH rows' }),
    item({ color: 'yellow', name: 'Level confluence: tell, clear air vs not', card: 'lc-box', row: 33, slugKey: 'row33_tell_contrast', since: '2026-10-28', readDone: 'Read 1 done 2026-11-15: no difference found (+0.07 to +13.80 dollars/event, intervals about +/-60). Tell stays in shadow.',
      what: 'Cutoffs frozen 11-12 (amendment A2): does the tell do better firing into clear air? Read once when both groups have 20 fires on 10 days. Tags only so far, no result read.',
      parts: lct.tell ? [{ label: 'clear air', count: lct.tell.clear_n, target: 20 }, { label: 'days', count: lct.tell.clear_days, target: 10 }, { label: 'not', count: lct.tell.other_n, target: 20 }, { label: 'days', count: lct.tell.other_days, target: 10 }] : [{ count: null, target: 20 }], unit: 'fires / days' }),
    item({ color: 'yellow', name: 'Level confluence: liquidity pull and turn cutoffs', card: 'lc-box', row: 33, slugKey: 'row33_cutoffs_vac_turn', since: '2026-11-09', readDone: 'PARKED 2026-11-27 with the liquidity pull line (user parked it 2026-11-24; reopen only on the user word). Forward rows keep logging; the read stays in the register row.', dueWhen: 'any', dueText: 'STEP DUE: freeze this setup and session cutoffs from the tag distribution (amendment) before any outcome is read',
      what: 'Cutoffs wait for 10 trading days per setup and session (amendment A2). Frozen 2026-11-24 (A3): vacuum Globex + RTH, turn Globex (its read waits for 20 fires per group); only turn RTH is still counting.',
      parts: lct.days.filter((x) => !FROZEN_A3.has(`${x.setup}|${x.track}`)).map((x) => ({ label: `${x.setup.toLowerCase()} ${x.track === 'GBX' ? 'Globex' : 'RTH'}`, count: x.days, target: 10 })), unit: 'trading days' }),
    item({ color: 'yellow', name: 'Globex setups vs a defended prior-day break (tag only)', card: null, row: 150, since: '2026-11-24', what: 'Each Globex setup fire is tagged: did a prior-day high / low that held earlier that night just break, and is the fire with or against it? History disagreed on whether fading these breaks pays (lost 2023-25, won in 2026 on 28 trades), so each setup family is read once at 20 fires on each side.' + (dbt?.fam ? ` Closest family: ${dbt.fam.toLowerCase()}.` : ''),
      parts: dbt ? [{ label: 'with the break', count: dbt.w, target: 20 }, { label: 'against the break', count: dbt.ag, target: 20 }] : [], unit: 'tagged fires' }),
    item({ color: 'yellow', name: 'Level confluence: liquidity pull, clear air vs not', card: 'lc-box', row: 33, slugKey: 'row33_vacuum_contrast', since: '2026-11-09', readDone: 'Read done 2026-11-24 (A3 cutoffs frozen first, look 496): NOT SHOWN in both sessions. Globex clear air +$14.35/event vs not (CI -$9.55 to +$36.92, p 0.22); RTH -$1.67 (CI -$17 to +$18). No gate.', what: 'Does the liquidity pull do better firing into clear air? Read once at the A3 frozen cutoffs.', parts: [] }),
    item({ color: 'yellow', name: 'Fade the first 5 minutes after CPI / NFP / FOMC (no orders)', card: null, row: 115, since: '2026-11-14', what: 'History: fade is positive in both periods but tiny in the 72-event explore (+1 to +5 pts) and not shown. Counts releases since 11-14; read FADE N=5 H30 once at 20 (about 3 a month). Next: NFP 12-04, FOMC 12-09, CPI 12-10.', count: rel, target: 20, unit: 'releases' }),
    item({ color: 'yellow', name: 'Liquidity pull on Sim1 (your original idea)', card: 'vl-box', row: null, since: '2026-11-09', dueWhen: 'any', readDone: 'Globex 30-taken read done 2026-11-16: NOT SHOWN either way (34 taken over 6 nights, -$13 a trade, interval -$93 to +$67; the pre-gate trades lost -$51, the gated version +$66 on only 11 trades). Decision: continue to 30 gated taken; re-read then.', what: 'Trading Sim1 orders on both sessions. The Globex track is judged at 30 taken events; since 11-12 21:17 ET Globex orders also need an open same-direction level setup (row 108) and a fire with the gap (row 111), so the read reports the gated count separately.',
      parts: [{ label: 'Globex taken', count: (out?.vacuumLive?.forward || []).find((f) => f.track === 'GBX')?.taken, target: 30 }, { label: 'taken since both gates', count: gated, target: 30 }], unit: 'taken events' }),
    item({ color: 'yellow', name: 'AMT tell, Sim1 orders paused', card: 'lm-bots', row: null, since: null, what: 'Paused since 11-10 (live book below its history, register row 51); you confirmed on 11-12 to keep it paused. Its count continues virtually toward the 150-trade review.', parts: [] }),
    item({ color: 'yellow', name: 'Turn signal (logging; orders staged)', card: null, row: 32, since: null, needsYou: true, what: 'Logging live; the Sim1 orders are staged and wait for your go.', parts: [] }),
    item({ color: 'green', name: '6-9 pm order flow, midnight trade (fresh nights)', card: 'oa-box', row: 99, since: '2026-11-13', what: 'Lost on 2023-25, but called the direction both ways on the 99 nights since June 2026 (evening volume about doubled). Only fresh nights can say if it lasts; no orders.', count: dr.forwardDays, target: 60, unit: 'fresh nights' }),
    item({ color: 'yellow', name: 'Library entries vs random minutes, direction version', card: null, row: 76, since: null, what: 'One family moved more than random but not in a direction; the directional re-test needs fresh data.', count: null, target: null, estDate: '2027-02-09', unit: 'fresh window' }),
  ];
  // the register can only make a card more cautious: a curated row whose status reads NOT SHOWN moves to red
  let reg = [];
  try { reg = parseRegister(registerText ?? fs.readFileSync(REGISTER, 'utf8')); } catch { reg = []; }
  const byRow = new Map(reg.map((r) => [r.row, r]));
  for (const it of items) { const r = byRow.get(it.row); if (r && isRedStatus(r.status)) { it.color = 'red'; it.demoted = `register row ${r.row} now says ${r.status}`; } }
  const curated = new Set(items.map((i) => i.row));
  const waiting = reg.filter((r) => isCandidate(r.status) && !curated.has(r.row)).map((r) => ({ color: 'yellow', name: plainTitle(r.title), row: r.row, card: null, needsYou: true, what: (r.status.replace(/^CANDIDATE\s*/, '').replace(/[()]/g, '') || 'needs your go').replace(/the user's/g, 'your'), parts: [] }));
  const red = reg.filter((r) => isRedStatus(r.status) && !curated.has(r.row)).sort((a, b) => b.row - a.row).slice(0, RED_LIMIT).map((r) => ({ color: 'red', name: plainTitle(r.title), row: r.row, card: null, status: r.status, parts: [] }));
  const all = [...items, ...waiting, ...red];
  // North star (2026-11-15, user: 'how do we not lose sight of those'): the three conditions for 'automated human', each derived from data, never typed. Shown above the colour board.
  let roster = { state: 'MISSING', n: null };
  try { const r = (await queryFn(`SELECT notes, (CURRENT_DATE - run_date)::int age FROM performance_audit WHERE signal_type = 'LIVE_ROSTER' AND signal_name = 'CURRENT' ORDER BY run_date DESC, id DESC LIMIT 1`)).rows[0];
    if (r) { const n = typeof r.notes === 'string' ? JSON.parse(r.notes) : r.notes; roster = { state: r.age > 10 ? 'STALE' : 'OK', n: (n.roster || []).length }; } } catch { /* stays MISSING */ }
  // One forward read = one distinct register row (or slug / name when an item has no row): the 12 Sim1 streams all point at row 85 and are ONE read here, so one edit cannot pass many items.
  // A status counts as passed only if it starts with PASSED / CONFIRMED and says nothing of failing (Gemini Hydrogen High review, 2026-11-15).
  const readKey = (i) => (i.row != null ? `row${i.row}` : i.slugKey || i.name), isPass = (st) => /^(PASSED|CONFIRMED)/.test(st || '') && !/FAIL|NEGATIVE|NOT |NO EDGE|REFUTED/i.test(st);
  const fwd = new Map(items.filter((i) => i.since && i.parts.length && i.color !== 'red').map((i) => [readKey(i), i]));
  const passed = [...fwd.entries()].filter(([, i]) => i.row != null && isPass(byRow.get(i.row)?.status));
  const northStar = { goals: [
    { n: 1, title: 'A few setups pass their forward reads on real trades', value: `${passed.length} passed of ${fwd.size} forward reads tracked`, detail: `${[...fwd.values()].filter((i) => i.due).length} reached their read target and wait to be read; the closest to a real-trade read is the Globex liquidity pull at 30 taken events`, done: passed.length >= 3 },
    { n: 2, title: 'The roster picks winners forward (better than taking every signal)', value: roster.n == null ? 'roster unavailable' : `${roster.n} setups on the live roster (${roster.state})`, detail: 'Every setup fails the multiplicity correction today, so the roster is empty and Sim1 forward-test types run roster-exempt; the roster scoreboard looks at 14 days, then each later look', done: roster.n >= 1 && roster.state === 'OK' },
    { n: 3, title: "A working don't-trade-today judgment", value: `no day gate built; evidence log ${dr.forwardDays ?? '?'} / ${dr.readAt || 60} forward days`, detail: 'The day regime log (row 89) is the first piece; a day filter is only a candidate after its read, and the Globex gates are the only day-state gating live', done: false },
  ], note: 'Re-judged by the weekly look at this board; a goal turns done only from the data above, never by hand.' };
  const count = (c) => all.filter((i) => i.color === c).length;
  return { state: 'OK', generatedAt: new Date().toISOString(), counts: { green: count('green'), yellow: count('yellow'), red: count('red'), due: all.filter((i) => i.due).length },
    legend: { green: 'looked good on PAST data only, not proven; the new-trade count is what decides', yellow: 'no result yet either way, or waiting on your go', red: 'tested, did not hold up (for the record)' },
    northStar, items: all, redTotal: reg.filter((r) => isRedStatus(r.status)).length, redLimit: RED_LIMIT };
}

// node scripts/lib/researchBoard.mjs --test
if (import.meta.url === `file://${process.argv[1]}` && process.argv.includes('--test')) {
  let bad = 0; const ok = (c, m) => { if (!c) { bad++; console.error('FAIL:', m); } };
  const md = "| 90 | LIQUIDITY PULL: HOLD LONGER WHEN THE TRADE STARTS FAST (user 2026-11-12: x) | RUN (look 308) | a | b | c | NOT SHOWN |\n| 79 | FADE SMALL THRUSTS (found as) | RUN | a | b | c | LEAD (forward shadow live) |\n| 48 | X | RUN | a | b | c | PARKED (lead) |\n| 81 | THE BREAKOUT THAT BUILDS | Not tested | a | b | c | CANDIDATE (waits on the user's definition check) |\n| 33 | LEVEL TAGS | x | a | b | c | TAGGING BUILT |";
  const r = parseRegister(md); ok(r.length === 5 && r[0].row === 90 && r[0].status === 'NOT SHOWN', 'parse');
  ok(isRedStatus(r[0].status) && !isRedStatus(r[1].status) && !isRedStatus(r[2].status) && isCandidate(r[3].status), 'red / candidate status');
  ok(plainTitle(r[0].title) === 'Liquidity pull: hold longer when the trade starts fast', plainTitle(r[0].title));
  ok(plainTitle('RTH OPEN OUTSIDE THE OVERNIGHT VALUE AREA = TREND DAY?') === 'RTH open outside the overnight value area = trend day?', plainTitle('RTH OPEN OUTSIDE THE OVERNIGHT VALUE AREA = TREND DAY?'));
  ok(plainTitle('ACCOUNT RACE POLICIES: risk cap / day stop') === 'Account race policies: risk cap / day stop' && plainTitle('ARGON OPTION B: BOOK IMBALANCE (DIVR)') === 'Argon option B: book imbalance (DIVR)', plainTitle('ARGON OPTION B: BOOK IMBALANCE (DIVR)'));
  ok(plainTitle('DOES A GO-WITH SIGNAL DO BETTER? vacuum and tell, 09:35-11:00 vs later') === 'Does a go-with signal do better? vacuum and tell, 09:35-11:00 vs later', 'mixed case');
  const now = Date.parse('2026-11-22T12:00:00Z'); ok(estimateDate(10, 60, '2026-11-12', now) === '2027-01-11', estimateDate(10, 60, '2026-11-12', now));
  ok(estimateDate(0, 60, '2026-11-12', now) === null && estimateDate(60, 60, '2026-11-12', now) === null, 'est null');
  ok(!item({ parts: [{ count: 60, target: 60 }, { count: 59, target: 60 }] }).due, 'due needs every part'); ok(item({ count: 30, target: 30 }).due, 'due at target');
  ok(!item({ parts: [] }).due, 'no parts is never due');
  ok(item({ dueWhen: 'any', parts: [{ count: 20, target: 20 }, { count: 3, target: 20 }] }).due, 'dueWhen any');
  const fq = async (sql) => ({ rows: /FROM level_confluence_tags WHERE setup IN/.test(sql) ? [{ setup: 'VACUUM', track: 'RTH', days: 10 }, { setup: 'TURN', track: 'RTH', days: 10 }] : /setup = 'TELL'/.test(sql) ? [{ clear_n: 25, clear_days: 9, other_n: 40, other_days: 11 }] : [{ n: 0 }] });
  const b = await researchBoard({ simForwardTest: { streams: [{ name: 's', resolved_filled: 2 }], readAt: 60 } }, { queryFn: fq, registerText: md });
  ok(b.items.find((i) => i.row === 90).color === 'red' && b.items.find((i) => i.row === 79).color === 'green' && b.items.find((i) => i.row === 81).needsYou, 'board colours');
  ok(!b.items.find((i) => i.row === 48), 'a parked lead is neither red nor curated');
  ok(b.items.find((i) => i.slugKey === 'row33_cutoffs_vac_turn').due && !b.items.find((i) => i.slugKey === 'row33_tell_contrast').due && b.counts.due >= 1, 'turn RTH cutoff step due at 10 days (A3 frozen cells excluded); tell read waits for 10 clear-air days');
  console.log(bad ? `researchBoard tests: ${bad} FAILED` : 'researchBoard tests: all pass'); process.exit(bad ? 1 : 0);
}
