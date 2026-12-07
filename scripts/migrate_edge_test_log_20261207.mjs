#!/usr/bin/env node
// One-time idempotent migration: the live watch flag's two tables (register row 367; docs/TPO_VALUE_EDGE_PREREG_20261207.md section 13). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). LOG ONLY: nothing live reads these tables to decide anything.
// edge_test_log: one row a numbered test of one of the day's known edges (event TEST: the edge was traded through from inside and a bar closed back within 30 minutes), or
//   an edge that gave way (event GAVE_WAY; num = the tests that had held before). Written by scripts/edge_plan/edge_test_watch.py through register row 366's own
//   functions; a row is frozen at its first insert. NO outcome column: the one registered read computes outcomes from the bars. side +1 = a floor, -1 = a ceiling.
//   late_min = minutes from the moment the event could first be known to the pass that logged it (over 3 = late: a restart, an outage; excluded from the read).
// edge_test_days: one row a day the logger ran: the day's edges, ADR20 (points), the runs; on a later day's first pass the day is rebuilt from the stitched minute file
//   and the count of numbered tests that differ from the live rows is stored (n_mismatch).
// Timestamps are naive New York time, like the bars they come from.
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS edge_test_log (
    id bigserial PRIMARY KEY, root varchar(4) NOT NULL, trade_date date NOT NULL, kind varchar(4) NOT NULL, side smallint NOT NULL, event varchar(10) NOT NULL, num integer NOT NULL,
    level double precision NOT NULL, poke_ts timestamp NOT NULL, reclaim_ts timestamp, entry_ts timestamp, entry_open double precision, away_adr double precision, adr_pts double precision,
    logged_at timestamp NOT NULL, late_min double precision, source varchar(10), rule_sha varchar(16),
    UNIQUE (root, trade_date, kind, side, event, num)
  )`);
await query(`
  CREATE TABLE IF NOT EXISTS edge_test_days (
    root varchar(4) NOT NULL, trade_date date NOT NULL, state varchar(24) NOT NULL, adr_pts double precision, edges jsonb NOT NULL DEFAULT '[]'::jsonb, runs integer NOT NULL DEFAULT 1,
    first_run_at timestamp, last_run_at timestamp, bars_through timestamp, source varchar(10), rule_sha varchar(16), rebuilt_at timestamp, n_live integer, n_rebuilt integer, n_mismatch integer,
    PRIMARY KEY (root, trade_date)
  )`);
// cash_bars: the day's cash-hours minutes in the stitched file, filled at the rebuild. The research sessions need 300; a half day stays in the log and is dropped at the read.
await query(`ALTER TABLE edge_test_days ADD COLUMN IF NOT EXISTS cash_bars integer`);
// contract (review J230): the feed's contract at the day's first pass. The feed can re-choose a day's contract during the session; a later pass that sees another one marks the day ROLL_DAY for good.
await query(`ALTER TABLE edge_test_days ADD COLUMN IF NOT EXISTS contract varchar(12)`);
for (const t of ['edge_test_log', 'edge_test_days']) {
  const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=$1 ORDER BY ordinal_position`, [t]);
  console.log(t, r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
}
process.exit(0);
