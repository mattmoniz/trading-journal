#!/bin/bash
# (Re)creates the scratch schema `harness` inside trading_journal for the order-path tests (scripts/test_order_path_harness.mjs).
# READS the live schema with pg_dump (schema only, no rows), rewrites public. -> harness., and loads it. Never writes to `public`.
# The tests run with search_path=harness (scripts/lib/orderPathHarnessEnv.mjs). Drop it any time: DROP SCHEMA harness CASCADE;
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export PGPASSWORD="$DB_PASSWORD"
P="psql -h ${DB_HOST:-localhost} -U $DB_USER -d $DB_NAME -q -v ON_ERROR_STOP=1"
pg_dump -h "${DB_HOST:-localhost}" -U "$DB_USER" -d "$DB_NAME" -s \
  -t order_placements -t active_setups -t gated_candidates -t order_placements_updates -t sierra_chart_reconciliation_log -t order_placements_invariant_baseline -t entry_drift_guard_log -t amt_tell_alarms \
  | sed 's/public\./harness./g' > /tmp/order_path_harness_schema.sql
$P -c "DROP SCHEMA IF EXISTS harness CASCADE; CREATE SCHEMA harness;"
$P -f /tmp/order_path_harness_schema.sql > /dev/null
$P -c "SET search_path = harness; CREATE TABLE IF NOT EXISTS ovn_profit_lock_state (setup_id integer PRIMARY KEY, peak_fav_pts numeric NOT NULL DEFAULT 0, triggered_at timestamp without time zone, lock_stop_price numeric, last_bar_ts timestamp without time zone, updated_at timestamp without time zone NOT NULL DEFAULT now()); CREATE TABLE IF NOT EXISTS ovn_profit_lock_events (id serial PRIMARY KEY, setup_id integer NOT NULL, event_type varchar(40) NOT NULL, peak_fav_pts numeric, lock_stop_price numeric, prev_stop_price numeric, bar_ts timestamp without time zone, live_price numeric, reason text, created_at timestamp without time zone NOT NULL DEFAULT now()); CREATE INDEX IF NOT EXISTS idx_ovn_profit_lock_events_setup ON ovn_profit_lock_events (setup_id, id);" > /dev/null
echo "harness schema ready: $($P -Atc "select count(*) from information_schema.tables where table_schema='harness'") tables"
