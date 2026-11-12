// Virtual evaluation account on REAL Sim1 broker fills (strategy review work plan step 9 "then" and A3 item 8; 2026-11-12). Monitor & Learning page key `virtualEval`
// of public/learning_monitor.json (cv-110). The account rules the user stated (memory reference_prop_account_rules_20261102): start 0, PASS at +3,000, floor = best END-OF-DAY
// balance so far (from 0) minus 2,000, fixed during the day, ANY intraday touch is a breach. Here the balance is the realized balance after each closed Sim1 trade, in exit
// order; open P&L inside a trade is NOT seen (so this is optimistic by the intraday excursion of open trades; stated on the card). A PASS or BUST is logged and the account
// restarts at 0 from the next trade, so the record keeps going. Trade dollars = direction x (exit fill - entry fill) x dollars per point - round-trip commission
// (server/config/instruments.js LIVE_INSTRUMENT, hr-005). Display only: reads broker fills, places NO orders. Sim1 is NOT an evaluation account (user, 2026-11-02).
import { query } from '../../server/db.js';
import { LIVE_INSTRUMENT } from '../../server/config/instruments.js';

// The account starts at 2026-10-12: before it the broker record cannot be paired per setup (week of 09-28: exits filled a week later at a cleanup price 1,000+ points away,
// exits on setups whose entry was cancelled, a 2-lot exit; checked 2026-11-12), and 10-12 is the hr-061 boundary. From that week on: no late exit, no exit without an entry.
export const START = '2026-10-12';
export const PASS_TARGET = 3000;   // account rule as stated by the user, not a tunable threshold
export const TRAIL_LOSS = 2000;    // account rule as stated by the user, not a tunable threshold
export const NEXT = [
  'Each PASS or BUST is one attempt; read the attempts, not the open balance: a bust says which day and which trades did it.',
  'A risk cap, day stop or same-side cap is shown here only after the race simulator (work plan step 9, prereg A25) adopts it on the de-meaned stream.',
  'An evaluation account is opened only on the user\'s decision (strategy review A3): one stream at +4 dollars a trade or better on forward rows at real fills first.',
];

const AT = `COALESCE(CASE WHEN (raw_last_order_update->>'LastFillDateTime')::numeric > 0 THEN to_timestamp((raw_last_order_update->>'LastFillDateTime')::numeric) AT TIME ZONE 'America/New_York' END, last_update_at, submitted_at)`;   // a 0 stamp (1970) or a missing one falls back
const SQL = `
  WITH o AS (SELECT setup_id, purpose, side, avg_fill_price::float AS px, ${AT} AS at FROM order_placements WHERE status = 'FILLED' AND filled_quantity > 0 AND avg_fill_price IS NOT NULL),
       e AS (SELECT DISTINCT ON (setup_id) * FROM o WHERE purpose = 'ENTRY' ORDER BY setup_id, at NULLS LAST),
       x AS (SELECT DISTINCT ON (setup_id) * FROM o WHERE purpose IN ('STOP', 'EXIT', 'TARGET') ORDER BY setup_id, at NULLS LAST)
  SELECT e.setup_id::int AS id, a.setup_type, a.trade_date::text AS d, e.side, e.px AS entry_px, x.px AS exit_px, x.purpose AS exit_kind,
         to_char(e.at, 'YYYY-MM-DD HH24:MI:SS') AS entry_at, to_char(COALESCE(x.at, a.resolved_at), 'YYYY-MM-DD HH24:MI:SS') AS exit_at
  FROM e JOIN x USING (setup_id) JOIN active_setups a ON a.id = e.setup_id WHERE a.trade_date >= '${START}'
  ORDER BY a.trade_date, COALESCE(x.at, a.resolved_at) NULLS LAST, e.setup_id`;   // trade date first: a trade never moves to another day because of a bad stamp

export const LIVE_FILLS_SQL = SQL;   // the paired Sim1 entry/exit fills, shared with scripts/fable_review_20261112/afternoon_giveback.mjs (one copy of the pairing rule)

export function tradeDollars(side, entryPx, exitPx, inst = LIVE_INSTRUMENT) {
  const d = side === 'BUY' ? 1 : -1;
  return Math.round((d * (exitPx - entryPx) * inst.dollarsPerPoint - inst.commissionPerRoundTrip) * 100) / 100;
}

/** trades: [{d (trade date), net, ...}] in exit order. Returns { attempts, open } with the intraday breach on the realized balance after each trade. */
export function walkAccount(trades, target = PASS_TARGET, trail = TRAIL_LOSS) {
  const attempts = []; let bal = 0, bestEod = 0, day = null, start = null, n = 0, days = new Set(), ep = 1;
  const reset = () => { bal = 0; bestEod = 0; start = null; n = 0; days = new Set(); ep++; };
  for (const t of trades) {
    if (day !== null && t.d !== day) bestEod = Math.max(bestEod, bal);   // the previous day closed: its end-of-day balance moves the floor
    day = t.d; if (start === null) start = t.d; days.add(t.d); n++;
    bal = Math.round((bal + t.net) * 100) / 100; const floor = bestEod - trail;
    const end = bal <= floor ? 'BUST' : (bal >= target ? 'PASS' : null);
    if (end) { attempts.push({ episode: ep, result: end, start, end: t.d, days: days.size, trades: n, balance: bal, floor }); reset(); day = null; }
  }
  const floor = bestEod - trail;
  return { attempts, open: { episode: ep, start, balance: bal, bestEod, floor, cushion: Math.round((bal - floor) * 100) / 100, toTarget: Math.round((target - bal) * 100) / 100, days: days.size, trades: n } };
}

const MULTI_SQL = `SELECT count(*)::int AS n FROM (SELECT o.setup_id FROM order_placements o JOIN active_setups a ON a.id = o.setup_id WHERE a.trade_date >= '${START}'
  AND o.purpose IN ('STOP', 'EXIT', 'TARGET') AND o.status = 'FILLED' GROUP BY o.setup_id HAVING count(*) > 1) z`;   // a setup closed twice at the broker: only its first close is counted here

export async function virtualEvalSummary(queryFn = query) {
  const rows = (await queryFn(SQL)).rows.map((r) => ({ ...r, net: tradeDollars(r.side, r.entry_px, r.exit_px) }));
  const multiClose = (await queryFn(MULTI_SQL)).rows[0]?.n ?? null;
  const w = walkAccount(rows);
  const total = Math.round(rows.reduce((s, r) => s + r.net, 0) * 100) / 100;
  return { state: rows.length ? 'OK' : 'NO_TRADES', generatedAt: new Date().toISOString(), passTarget: PASS_TARGET, trailLoss: TRAIL_LOSS, firstDate: rows[0]?.d ?? null, lastDate: rows.at(-1)?.d ?? null,
    start: START, multiClose, trades: rows.length, total, perTrade: rows.length ? Math.round((total / rows.length) * 100) / 100 : null, attempts: w.attempts, open: w.open,
    last10: rows.slice(-10).reverse().map((r) => ({ id: r.id, type: r.setup_type, exitAt: r.exit_at, side: r.side, net: r.net, exitKind: r.exit_kind })),
    limits: 'Realized balance after each closed trade; open P&L inside a trade is not seen, so a real account could breach earlier. Sim1 fills, not an evaluation account.', next: NEXT };
}
