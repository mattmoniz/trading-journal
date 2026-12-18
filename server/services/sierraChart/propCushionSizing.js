// Sim1 Prop-Portfolio Cushion Sizing + High-Vol Guard (2026-12-12, user go:
//   - Portfolio: OOB_ORB + VOL_CONTROL_CLOSE MNQ <=$200 + STRONG_OPEN MNQ <=$200
//   - Cushion hysteresis: 1 -> 2 micros at +$1,200 cumulative realized equity, drop back to 1 below +$900
//   - High-Vol Guard: cap qty = 1 micro (never size up to 2x) whenever causal NQ prior-20-session
//     ADR20/close >= 2.0% OR live CFE VX1 >= 22.0 (12-year OOB_ORB audit: >=2.0% ADR days lost -$10.53/tr
//     in 2015-2022 and carry 3x lower edge/trade than low-vol days; fails closed to qty = 1 if unreadable).
// Strictly Sim1-only (DTC_AUTO_REARM_SAFE=true). Off a simulated profile, for non-prop setup types, or on any DB error -> fails closed to quantity = 1.
import { query } from '../../db.js';
import { isNoiseBandType, isOobOrbType, isOpenHalfHourType, isVolControlCloseMesType, isVolControlCloseType } from '../../config/setupTypes.js';
import { getVxStateAt } from '../vxTermStructure.js';
import { isSim1Profile } from './sim1SwitchGate.js';

export const PROP_CUSHION_SIZING = {
  enabled: true,
  sinceDate: '2026-12-14',   // Monday fresh prop-mirror start
  baseQty: 1,
  boostQty: 2,
  scaleUpAtUsd: 1200,
  dropBelowUsd: 900,
  highVolGuardEnabled: true,
  highVolAdrPct: 2.0,        // causal prior-20 full-session NQ ADR20 / prev_close >= 2.0%
  highVolVx1: 22.0,          // live 15m-delayed CFE VX1 >= 22.0 (immediate vol-shock tripwire when fresh)
  adrSessions: 20,
  adrMinSessions: 10,
  adrMinBarsPerSession: 300, // exclude short holiday half-days (e.g. Thanksgiving 210/225 bars)
};

// Fixed per-seat Sim1 size (2026-12-17, register row 654, user 'Yes' 13:25 ET to 'noise band 2 MNQ on Sim1'): the noise band seat trades
// a fixed 2 MNQ, as row 654 raced it (plain doubling: no cushion, no high-vol cap; today's ADR20 is ~2.4% of price, so the 2.0% cap
// would hold it at 1 every day, which is not the rule that was tested). Sim1 only: off a simulated profile it falls through to 1.
// Off again = enabled false + a restart. Decision noise_band_2mnq_sim1_20261217.
export const SEAT_FIXED_QTY = { enabled: true, rules: [{ test: isNoiseBandType, qty: 2, why: 'noise_band_2mnq_row654' }] };

/** Pure: the fixed Sim1 size for a seat, or null when no rule applies. */
export function seatFixedQty(setupType, cfg = SEAT_FIXED_QTY) {
  if (!cfg || !cfg.enabled || typeof setupType !== 'string') return null;
  const r = (cfg.rules || []).find((x) => x.test(setupType));
  return r && Number.isInteger(r.qty) && r.qty >= 1 ? { qty: r.qty, reason: `seat_fixed_${r.qty}_${r.why}` } : null;
}

/** Pure: setups belonging to the 3-setup LucidPro-mirror Sim1 portfolio. */
export function isPropPortfolioSetup(setupType) {
  if (typeof setupType !== 'string' || !setupType) return false;
  if (isOobOrbType(setupType)) return true;
  if (isOpenHalfHourType(setupType)) return true;
  if (isVolControlCloseType(setupType) && !isVolControlCloseMesType(setupType)) return true;
  return false;
}

/** Pure: classify whether current volatility is in the High-Vol regime (cap qty = 1). */
export function classifyVolRegime({ adr20Pct = null, vx1 = null } = {}, cfg = PROP_CUSHION_SIZING) {
  const adrOk = adr20Pct != null && Number.isFinite(Number(adr20Pct));
  const vxOk = vx1 != null && Number.isFinite(Number(vx1));
  const adrNum = adrOk ? Math.round(Number(adr20Pct) * 1000) / 1000 : null;
  const vxNum = vxOk ? Math.round(Number(vx1) * 100) / 100 : null;
  const adrHigh = adrOk && adrNum >= cfg.highVolAdrPct;
  const vxHigh = vxOk && vxNum >= cfg.highVolVx1;
  const known = adrOk || vxOk;
  const highVol = adrHigh || vxHigh;
  const triggers = [];
  if (adrHigh) triggers.push(`ADR20=${adrNum.toFixed(2)}%>=${cfg.highVolAdrPct}%`);
  if (vxHigh) triggers.push(`VX1=${vxNum.toFixed(2)}>=${cfg.highVolVx1}`);
  return {
    known,
    highVol,
    regime: !known ? 'UNKNOWN' : (highVol ? 'HIGH_VOL' : 'NORMAL'),
    adr20Pct: adrNum,
    vx1: vxNum,
    triggers,
  };
}

/**
 * Causal volatility state: prior-20 full RTH sessions NQ ADR20/prev_close from price_bars_primary
 * (strictly < CURRENT_DATE, zero lookahead) plus fail-soft live CFE VX1 from vxTermStructure.js.
 */
export async function getVolRegimeState({ q = query, vxFn = getVxStateAt, nowMs = Date.now(), cfg = PROP_CUSHION_SIZING } = {}) {
  let adr20Pts = null, adr20Pct = null, adrSessions = 0, latestDate = null, latestClose = null;
  try {
    const r = await q(
      `WITH daily AS (
         SELECT ts::date AS d,
                MAX(high)::float AS h,
                MIN(low)::float AS l,
                (ARRAY_AGG(close::float ORDER BY ts DESC))[1] AS c
         FROM price_bars_primary
         WHERE symbol = 'NQ'
           AND ts >= (CURRENT_DATE - INTERVAL '50 days')
           AND ts::date < CURRENT_DATE
           AND ts::time >= TIME '09:30:00' AND ts::time < TIME '16:00:00'
         GROUP BY 1
         HAVING COUNT(*) >= $1
         ORDER BY 1 DESC
         LIMIT $2
       )
       SELECT COUNT(*)::int AS sessions,
              AVG(h - l)::float AS adr_pts,
              (ARRAY_AGG(c ORDER BY d DESC))[1]::float AS latest_c,
              MAX(d)::text AS latest_d
       FROM daily`,
      [cfg.adrMinBarsPerSession, cfg.adrSessions]
    );
    const row = r.rows[0];
    if (row && Number(row.sessions) >= cfg.adrMinSessions && Number(row.latest_c) > 0 && Number.isFinite(Number(row.adr_pts))) {
      adrSessions = Number(row.sessions);
      adr20Pts = Math.round(Number(row.adr_pts) * 100) / 100;
      latestClose = Number(row.latest_c);
      latestDate = row.latest_d;
      adr20Pct = (adr20Pts / latestClose) * 100;
    }
  } catch (err) {
    console.error('[propCushionSizing] failed to read NQ ADR20:', err.message);
  }

  let vx1 = null, vxBarTs = null, vxReason = null;
  if (vxFn) {
    try {
      const vx = await vxFn(nowMs);
      if (vx && vx.vx1 != null && Number.isFinite(Number(vx.vx1))) {
        vx1 = Number(vx.vx1);
        vxBarTs = vx.vx_bar_ts || null;
      } else if (vx) {
        vxReason = vx.reason || null;
      }
    } catch (err) {
      vxReason = err.message;
    }
  }

  const cls = classifyVolRegime({ adr20Pct, vx1 }, cfg);
  return { ...cls, adr20Pts, adrSessions, latestDate, latestClose, vxBarTs, vxReason };
}

/**
 * Pure hysteresis state machine over chronologically ordered realized trade P&L numbers.
 * Starts at baseQty (1); steps to boostQty (2) once equity >= scaleUpAtUsd (+$1,200);
 * drops back to baseQty (1) only if equity falls strictly below dropBelowUsd (+$900).
 */
export function computeCushionState(pnls, cfg = PROP_CUSHION_SIZING) {
  let eq = 0;
  let qty = cfg.baseQty;
  let trades = 0;
  for (const raw of pnls || []) {
    const v = Number(raw);
    if (!Number.isFinite(v)) continue;
    eq += v;
    trades++;
    if (qty === cfg.baseQty && eq >= cfg.scaleUpAtUsd) {
      qty = cfg.boostQty;
    } else if (qty === cfg.boostQty && eq < cfg.dropBelowUsd) {
      qty = cfg.baseQty;
    }
  }
  return {
    qty,
    equityUsd: Math.round(eq * 100) / 100,
    trades,
    scaledUp: qty === cfg.boostQty,
  };
}

/** Read chronological realized Sim1 P&L for the 3 prop-portfolio setups since cfg.sinceDate. */
export async function getPropCushionState({ q = query, cfg = PROP_CUSHION_SIZING } = {}) {
  const r = await q(
    `SELECT COALESCE(broker_pnl, actual_pnl)::float AS pnl
     FROM active_setups
     WHERE trade_date >= $1::date
       AND origin_status = 'ACTIVE'
       AND status IN ('RESOLVED', 'EXPIRED')
       AND (
         setup_type LIKE 'OOB\\_ORB\\_%'
         OR setup_type LIKE 'STRONG\\_OPEN\\_%'
         OR (setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_%' AND setup_type NOT LIKE 'VOL\\_CONTROL\\_CLOSE\\_MES\\_%')
       )
       AND COALESCE(broker_pnl, actual_pnl) IS NOT NULL
     ORDER BY COALESCE(resolved_at, fired_at), id`,
    [cfg.sinceDate]
  );
  return computeCushionState(r.rows.map((x) => x.pnl), cfg);
}

/** Fail-closed entry quantity resolver called by orderSweep.js right before order placement. */
export async function resolveEntryQuantity(
  setupType,
  { q = query, simFn = isSim1Profile, volFn = null, vxFn = getVxStateAt, cfg = PROP_CUSHION_SIZING, fixedCfg = SEAT_FIXED_QTY } = {}
) {
  const fixed = seatFixedQty(setupType, fixedCfg);
  if (fixed && simFn()) return { qty: fixed.qty, reason: fixed.reason, equityUsd: null };
  if (!cfg.enabled || !simFn() || !isPropPortfolioSetup(setupType)) {
    return { qty: cfg.baseQty, reason: 'default_1', equityUsd: null };
  }
  try {
    const st = await getPropCushionState({ q, cfg });
    if (st.qty > cfg.baseQty && cfg.highVolGuardEnabled) {
      const vol = volFn ? await volFn() : await getVolRegimeState({ q, vxFn, cfg });
      if (!vol || !vol.known) {
        return {
          qty: cfg.baseQty,
          reason: `vol_unknown_cap_1_eq_${st.equityUsd}`,
          equityUsd: st.equityUsd,
          trades: st.trades,
          volRegime: 'UNKNOWN',
        };
      }
      if (vol.highVol) {
        return {
          qty: cfg.baseQty,
          reason: `high_vol_cap_1_${vol.triggers.join('_')}_eq_${st.equityUsd}`,
          equityUsd: st.equityUsd,
          trades: st.trades,
          volRegime: 'HIGH_VOL',
          adr20Pct: vol.adr20Pct,
          vx1: vol.vx1,
        };
      }
      return {
        qty: st.qty,
        reason: `cushion_${st.qty}_eq_${st.equityUsd}_vol_normal`,
        equityUsd: st.equityUsd,
        trades: st.trades,
        volRegime: 'NORMAL',
        adr20Pct: vol.adr20Pct,
        vx1: vol.vx1,
      };
    }
    return {
      qty: st.qty,
      reason: st.scaledUp ? `cushion_${st.qty}_eq_${st.equityUsd}` : `base_${st.qty}_eq_${st.equityUsd}`,
      equityUsd: st.equityUsd,
      trades: st.trades,
    };
  } catch (err) {
    console.error('[propCushionSizing] failed to compute equity cushion; failing closed to qty=1:', err.message);
    return { qty: cfg.baseQty, reason: 'error_fallback_1', equityUsd: null };
  }
}
