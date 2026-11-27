// Real-SQL test of dllGate DLL_ROW_SQL (J127 findings 1e/1f/1g, 2026-11-26). Runs the production SQL text in PostgreSQL against
// TEMP copies of active_setups / order_placements (pg_temp shadows public in search_path) inside a transaction that is always
// ROLLED BACK: no production row is read or written. The J127 repro's JS fake re-implemented the old SQL, so it could not see a fix.
import assert from 'node:assert/strict';
import { getClient } from '../server/db.js';
import { DLL_ROW_SQL } from '../server/services/sierraChart/dllGate.js';

const c = await getClient();
const W = '2026-11-26 18:00:00';
const run = async () => (await c.query(DLL_ROW_SQL, ['TESTACCT', 2, W])).rows[0];
let id = 900000;
async function trade({ submitted, resolved = null, pnl = null, setupStatus = 'RESOLVED', entryStatus = 'FILLED', filledQty = 1, posOpen = false, stop = 20990, entry = 21000 }) {
  const sid = ++id;
  await c.query(`INSERT INTO active_setups (id, setup_type, origin_status, status, broker_pnl, resolved_at, stop_level, entry_zone_low, fired_at, trade_date)
                 VALUES ($1, 'TEST_FADE_LONG', 'ACTIVE', $2, $3, $4, $5, $6, $7::timestamp, ($7::timestamp)::date)`, [sid, setupStatus, pnl, resolved, stop, entry, submitted]);
  await c.query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, environment_service, side, order_type, quantity, price1, trade_account, status, filled_quantity, avg_fill_price, position_open, submitted_at, created_at)
                 VALUES ($1::int, 'ENTRY', 'T' || $1::text, 'MNQZ6', 'CME', 'SIM', 'BUY', 'LIMIT', 1, $2, 'TESTACCT', $3, $4, $2, $5, $6, $6)`, [sid, entry, entryStatus, filledQty, posOpen, submitted]);
}
try {
  await c.query('BEGIN');
  await c.query('CREATE TEMP TABLE active_setups (LIKE public.active_setups INCLUDING DEFAULTS) ON COMMIT DROP');
  await c.query('CREATE TEMP TABLE order_placements (LIKE public.order_placements INCLUDING DEFAULTS) ON COMMIT DROP');
  // prior session, closed in prior session: excluded
  await trade({ submitted: '2026-11-26 10:00:00', resolved: '2026-11-26 11:00:00', pnl: -500 });
  let r = await run(); assert.equal(r.realized, 0, 'prior-session trade closed in prior session is excluded');
  // 1e: entered 16:48 prior session, stopped 19:30 this session -> counts here
  await trade({ submitted: '2026-11-26 16:48:00', resolved: '2026-11-26 19:30:00', pnl: -1100 });
  r = await run(); assert.equal(r.realized, -1100, '1e: closed in this session counts');
  // very old row resolved now (beyond 4-day bound) stays out
  await trade({ submitted: '2026-11-10 10:00:00', resolved: '2026-11-26 20:00:00', pnl: -300 });
  r = await run(); assert.equal(r.realized, -1100, 'entry older than 4 days excluded');
  // in-session trade
  await trade({ submitted: '2026-11-26 19:00:00', resolved: '2026-11-26 19:10:00', pnl: -41 });
  r = await run(); assert.equal(r.realized, -1141, 'in-session trade counts');
  // 1f: partial fill then CANCELED
  await trade({ submitted: '2026-11-26 19:20:00', resolved: '2026-11-26 19:40:00', pnl: -60, entryStatus: 'CANCELED', filledQty: 1 });
  r = await run(); assert.equal(r.realized, -1201, '1f: partial fill counts');
  // never-filled CANCELED entry stays out
  await trade({ submitted: '2026-11-26 19:25:00', pnl: -999, entryStatus: 'CANCELED', filledQty: 0 });
  r = await run(); assert.equal(r.realized, -1201, 'unfilled canceled entry excluded');
  // 1g: broker-flat, no broker_pnl, setup still ACTIVE -> unknown at worst case (10 pt x $2 = $20)
  await trade({ submitted: '2026-11-26 20:00:00', setupStatus: 'ACTIVE', posOpen: false, pnl: null });
  r = await run(); assert.equal(r.unknown, 1, '1g: broker-flat ACTIVE row counts as unknown'); assert.equal(r.unknown_worst, 20);
  // genuinely open position (position_open TRUE, ACTIVE) is NOT unknown
  await trade({ submitted: '2026-11-26 20:30:00', setupStatus: 'ACTIVE', posOpen: true, pnl: null });
  r = await run(); assert.equal(r.unknown, 1, 'an open position is not an unknown');
  console.log('DLL real-SQL tests ok', JSON.stringify(r));
} finally {
  await c.query('ROLLBACK').catch(() => {});
  c.release();
}
process.exit(0);
