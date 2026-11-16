// Additive, idempotent: adds the side of a TRADE call (LONG | SHORT | EITHER) to user_regime_calls (docs/REGIME_CALL_LOG_PREREG_20261116.md A1). The table is empty and unused at this point; the append-only trigger does not block a column add.
import { query } from '../server/db.js';
await query(`ALTER TABLE user_regime_calls ADD COLUMN IF NOT EXISTS side TEXT`);
await query(`ALTER TABLE user_regime_calls DROP CONSTRAINT IF EXISTS user_regime_calls_side_check`);
await query(`ALTER TABLE user_regime_calls ADD CONSTRAINT user_regime_calls_side_check CHECK ((call = 'SIT_OUT' AND side IN ('NONE')) OR (call = 'TRADE' AND side IN ('LONG','SHORT','EITHER')) OR side IS NULL)`);
const r = await query(`SELECT count(*)::int n FROM user_regime_calls`); console.log('side column ready, rows', r.rows[0].n); process.exit(0);
