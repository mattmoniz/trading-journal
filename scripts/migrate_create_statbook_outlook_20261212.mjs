#!/usr/bin/env node
// One-time (idempotent) creation of the stat book DAY OUTLOOK record (register row 476, prereg docs/STATBOOK_OUTLOOK_PREREG_20261212.md section 4).
// Checked per docs/DB_MIGRATION_PROTOCOL.md: a NEW table only (CREATE IF NOT EXISTS), no existing table touched, so no backup table is needed.
// One row per (root, trade_date, checkpoint): the outlook as first written live (frozen: scripts/statbook/outlook.py inserts ON CONFLICT DO NOTHING),
// graded nightly by `outlook.py nightly` (outcome + brier filled once the session is over). Informational: nothing reads it for a decision.
import { query } from '../server/db.js';
await query(`CREATE TABLE IF NOT EXISTS statbook_outlook (
  id serial PRIMARY KEY,
  root varchar(6) NOT NULL,
  trade_date date NOT NULL,
  checkpoint varchar(8) NOT NULL,          -- 'open' (09:30) | 'ib' (10:30)
  made_at timestamp NOT NULL,              -- ET wall clock of the first live write
  codes jsonb NOT NULL,                    -- today's matched readings (feature -> code)
  matched_on text[] NOT NULL,
  dropped text[] NOT NULL,
  n_match int NOT NULL,
  n_base int NOT NULL,
  probs jsonb NOT NULL,                    -- outcome -> outlook probability / class shares
  base jsonb NOT NULL,                     -- outcome -> all-prior-days probability / class shares
  outcome jsonb,                           -- filled by the nightly grade
  brier jsonb,                             -- outcome -> {out, base}
  graded_at timestamp,
  UNIQUE (root, trade_date, checkpoint)
)`);
const c = await query(`SELECT COUNT(*)::int n FROM statbook_outlook`); console.log('statbook_outlook rows', c.rows[0].n); process.exit(0);
