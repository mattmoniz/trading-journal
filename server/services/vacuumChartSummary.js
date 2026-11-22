// Read-only summary + 1-minute NQ session bars for quick-check.html's Liq Pull session chart:
// GET /api/setups/vacuum-chart?date=YYYY-MM-DD. Mirrors amtTellSummary.js's pattern strictly read-only.
import { query } from '../db.js';
import { cacheGet, cacheSet } from '../lib/cache.js';

async function sessionBars(date) {
  if (!date) return [];
  const key = `vacChart:bars:${date}`, hit = cacheGet(key); if (hit) return hit;
  const r = await query(
    `SELECT to_char(ts, 'YYYY-MM-DD HH24:MI') AS t, close::float AS c, high::float AS h, low::float AS l
     FROM price_bars_primary
     WHERE symbol = 'NQ' AND ts >= ($1::date - 1) + time '18:00' AND ts < $1::date + time '17:00'
     ORDER BY ts`,
    [date]
  );
  const live = date >= new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' });
  return cacheSet(key, r.rows, live ? 60_000 : 6 * 3600_000);
}

function summarizeEvents(events) {
  const out = {};
  for (const track of ['RTH', 'GBX']) {
    const rows = events.filter(e => e.track === track);
    const takenRows = rows.filter(e => e.taken);
    const closed = takenRows.filter(e => e.exit_at != null && e.net_stop25 != null);
    const netStop25Pts = closed.reduce((s, e) => s + Number(e.net_stop25 || 0), 0);
    const wins = closed.filter(e => Number(e.net_stop25) > 0).length;
    const losses = closed.filter(e => Number(e.net_stop25) < 0).length;
    out[track] = {
      n: rows.length,
      taken: takenRows.length,
      skipped: rows.length - takenRows.length,
      linked: takenRows.filter(e => e.active_setup_id != null).length,
      open: takenRows.filter(e => e.exit_at == null).length,
      closed: closed.length,
      wins,
      losses,
      netStop25Pts: Math.round(netStop25Pts * 10) / 10,
    };
  }
  return out;
}

export async function getVacuumChartSummary(date) {
  const dates = (await query(
    `SELECT DISTINCT trade_date::text AS d FROM vacuum_live_events ORDER BY d DESC LIMIT 25`
  )).rows.map(r => r.d);
  const useDate = date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : (dates[0] || null);
  let events = [];
  if (useDate) {
    events = (await query(
      `SELECT e.id, e.trade_date::text AS trade_date, e.track, e.direction,
              to_char(e.fired_at, 'YYYY-MM-DD HH24:MI:SS') AS fired_at,
              to_char(e.outcome_at, 'YYYY-MM-DD HH24:MI:SS') AS outcome_at,
              e.signal_close::float, e.entry_open::float, e.etr::float, e.zroc::float, e.roc10::float,
              e.taken, e.active_setup_id, e.order_state,
              e.net_nostop::float, e.net_stop25::float, e.exit_note,
              a.status AS setup_status, a.resolution AS setup_resolution,
              a.actual_pnl::float AS setup_pnl, a.broker_pnl::float AS setup_broker_pnl,
              a.stop_level::float AS setup_stop_level,
              a.price_at_resolution::float AS setup_exit_price,
              to_char(a.resolved_at, 'YYYY-MM-DD HH24:MI:SS') AS setup_resolved_at
       FROM vacuum_live_events e
       LEFT JOIN active_setups a ON a.id = e.active_setup_id
       WHERE e.trade_date = $1
       ORDER BY e.fired_at ASC`,
      [useDate]
    )).rows.map((r) => {
      const stopPrice = r.setup_stop_level != null
        ? r.setup_stop_level
        : (r.signal_close != null && r.etr != null ? Number((r.signal_close - r.direction * 2.5 * r.etr).toFixed(2)) : null);
      const exitAt = r.setup_resolved_at || r.outcome_at || null;
      const exitPrice = r.setup_exit_price != null
        ? r.setup_exit_price
        : (r.net_stop25 != null && r.entry_open != null ? Number((r.entry_open + r.direction * (r.net_stop25 + 1.0)).toFixed(2)) : null);
      return { ...r, stop_price: stopPrice, exit_at: exitAt, exit_price: exitPrice };
    });
  }
  const bars = await sessionBars(useDate);
  return {
    generatedAt: new Date().toISOString(),
    date: useDate,
    dates,
    bars,
    events,
    summary: summarizeEvents(events),
  };
}
