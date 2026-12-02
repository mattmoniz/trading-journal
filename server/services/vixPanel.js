// VIX panel for the phone page's top bar (user 2026-12-02: "Can i see some of these vix metrics on my app with explanations when i
// click on them", replacing the RVWAP / 24H / WK VWAP chips). Display only: no gate, order or sizing reads it.
//
// Three readings, each reusing the live code that already computes it (hr-022):
//   vix   daily VIX close vs the mean of the last 5 closes (iv_daily_history; the same "VIX down-trend" definition as V1 in
//         scripts/grind_up/vix_exit_read.py vix_flags, register row 224: the user's 'falling VIX = calm = up' read, a LEAD).
//   odte  getDayOutlook() (odteOrbOrders.js): prior-close VIX1D / VIX percentile over 60 days, register row 163 CONFIRMED range-only.
//   vx    getVxStateAt() (vxTermStructure.js): 15-minute-delayed front / second VX futures, spread and the rolling 20-session
//         P33 / P67 regime (STRESS / NEUTRAL / CONTANGO), plus the change over the last 60 minutes of delayed data.
// Cached 60 s with an in-flight promise (cv-044 / cv-097); every part fails soft to null with a reason.
import { query } from '../db.js';
import { getVxStateAt, VX_DELAY_MS } from './vxTermStructure.js';
import { getDayOutlook } from './odteOrbOrders.js';

const TTL_MS = 60 * 1000;
const VIX_TREND_CLOSES = 5;                       // V1 definition: prior close vs the mean of the last 5 closes (vix_exit_read.py)
const VX_CHANGE_LOOKBACK_MS = 60 * 60 * 1000;
let _cache = null;
let _cacheAt = 0;
let _inflight = null;

async function vixDaily() {
  const r = await query(
    `SELECT trade_date::text AS d, close::float AS c FROM iv_daily_history
     WHERE symbol = 'VIX' AND close > 0 ORDER BY trade_date DESC LIMIT $1`, [VIX_TREND_CLOSES]);
  const rows = r.rows;
  if (rows.length < VIX_TREND_CLOSES) return { state: 'NO_DATA', reason: `only ${rows.length} VIX closes` };
  const last = rows[0].c;
  const mean5 = rows.reduce((a, x) => a + x.c, 0) / rows.length;
  return {
    state: 'OK', close: last, closeDate: rows[0].d, prevClose: rows[1].c, mean5: Math.round(mean5 * 100) / 100,
    trend: last < mean5 ? 'FALLING' : 'RISING',
    closes: rows.map((x) => ({ date: x.d, close: x.c })),
  };
}

async function vxLive(now) {
  const cur = await getVxStateAt(now);
  const prev = await getVxStateAt(now - VX_CHANGE_LOOKBACK_MS);
  const chg60 = cur.vx1 != null && prev.vx1 != null && cur.front_contract === prev.front_contract
    ? Math.round((cur.vx1 - prev.vx1) * 100) / 100 : null;
  return { ...cur, vx1_chg60: chg60, delayMin: VX_DELAY_MS / 60000 };
}

function safe(p, label) {
  return p.catch((e) => ({ state: 'ERROR', reason: `${label}: ${e.message}` }));
}

export async function getVixPanel(now = Date.now()) {
  if (_cache && now - _cacheAt < TTL_MS) return _cache;
  if (_inflight) return _inflight;
  const p = (async () => {
    const [vix, odte, vx] = await Promise.all([safe(vixDaily(), 'vix'), safe(getDayOutlook(), 'odte'), safe(vxLive(now), 'vx')]);
    const out = { generatedAt: new Date(now).toISOString(), vix, odte, vx };
    _cache = out;
    _cacheAt = now;
    return out;
  })();
  _inflight = p;
  p.finally(() => { if (_inflight === p) _inflight = null; });
  return p;
}

// For the pulse route: never slower than `timeoutMs`, never throws.
export async function getVixPanelSafe(timeoutMs = 2500) {
  try {
    return await Promise.race([getVixPanel(), new Promise((resolve) => setTimeout(() => resolve(null), timeoutMs))]);
  } catch (e) {
    return null;
  }
}
