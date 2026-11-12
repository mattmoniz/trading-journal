// A39F (2026-11-12): adds the overnight value area (shared computeProfile over 18:00-09:29 ET 1-minute bars, hr-021) and the RTH open's side of it
// (1 above VAH, -1 below VAL, 0 inside) to day_regime_log rows that lack it. Nightly after scripts/day_regime_log.py. Reads no P&L.  Usage: node scripts/day_regime_onva.mjs
import { query } from '../server/db.js';
import { computeProfile } from '../server/services/developingValueService.js';
export const sideOf = (open, vah, val) => (open > vah ? 1 : open < val ? -1 : 0);
async function main() {
  const rows = (await query(`SELECT trade_date::text d, rth_open::float o FROM day_regime_log WHERE onva_side IS NULL ORDER BY trade_date`)).rows; let n = 0;
  for (const r of rows) {
    const bars = (await query(`SELECT high::float AS high, low::float AS low, COALESCE(volume,0)::float AS volume FROM price_bars_primary WHERE symbol='NQ'
      AND ts >= ($1::date - 1) + interval '18 hours' AND ts < $1::date + interval '9 hours 30 minutes' ORDER BY ts`, [r.d])).rows;
    if (bars.length < 300) continue;
    const p = computeProfile(bars); if (!p) continue;
    await query(`UPDATE day_regime_log SET on_vah = $2, on_val = $3, onva_side = $4 WHERE trade_date = $1`, [r.d, p.vah, p.val, sideOf(r.o, p.vah, p.val)]); n++;
  }
  const s = (await query(`SELECT count(*) FILTER (WHERE onva_side <> 0)::int o, count(*) FILTER (WHERE onva_side = 0)::int i FROM day_regime_log`)).rows[0];
  console.log(`day_regime_onva: ${n} dates updated; outside ${s.o}, inside ${s.i}`);
}
if (import.meta.url === `file://${process.argv[1]}`) main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
