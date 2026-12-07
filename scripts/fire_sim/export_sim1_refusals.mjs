#!/usr/bin/env node
/**
 * Export live Sim1 type-level order refusals to scratch/fire_sim/sim1_refusals.json.
 *
 * Reuses the real live eligibility definitions from:
 *   - server/services/setupEligibility.js (MARKET_MECHANICS_SIM1_EXCLUDED, CAPITAL_EXPOSURE_OVERRIDE, SIM_FORWARD_TEST, SIM1_STEPDOWN, computeSuppressionSets)
 *   - server/services/sierraChart/sim1SwitchGate.js (isSim1SwitchActive, isSim1SwitchExempt)
 *   - server/services/amtTellOrders.js (AMT_TELL_ORDERS.longOrdersPaused)
 *   - server/config/setupTypes.js (isGrindUpType, isAmtTellType, isOdteOrbType, isVacuumExpType)
 *
 * Read-only DB SELECTs only. Writes scratch/fire_sim/sim1_refusals.json.
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pool, { query } from '../../server/db.js';
import {
  CAPITAL_EXPOSURE_OVERRIDE,
  MARKET_MECHANICS_SIM1_EXCLUDED,
  SIM1_FADE_LOG_ONLY,
  SIM1_TRADE_ROSTER,
  SIM_FORWARD_TEST,
  computeSuppressionSets,
  isSim1FadeLogOnly,
  isSim1RosterLogOnly,
  getSim1StepdownState,
  refreshSim1StepdownCache,
} from '../../server/services/setupEligibility.js';
import { isSim1SwitchActive, isSim1SwitchExempt } from '../../server/services/sierraChart/sim1SwitchGate.js';
import { AMT_TELL_ORDERS } from '../../server/services/amtTellOrders.js';
import { isAmtTellType, isGrindUpType, isQuietWakeupType, isOdteOrbType, isVacuumExpType } from '../../server/config/setupTypes.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_OUT = path.join(ROOT, 'scratch', 'fire_sim', 'sim1_refusals.json');

function parseArgs(argv) {
  let out = DEFAULT_OUT;
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--out' && argv[i + 1]) out = path.resolve(argv[++i]);
  }
  return { out };
}

function todayEtDowInt() {
  return new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' })).getDay();
}

function isCardAlreadyDemoted(setupType) {
  const st = String(setupType || '');
  return (
    st.startsWith('VACUUM_EXP_')
    || st.startsWith('OVERNIGHT_ORDERFLOW_LONG')
    || st.startsWith('AMT_TELL_LONG')
    || st.startsWith('GRIND_UP_')
    || st.startsWith('QUIET_WAKEUP_')
  );
}

async function main() {
  const { out } = parseArgs(process.argv);
  // Evaluate under Sim1 profile (DTC_AUTO_REARM_SAFE=true)
  process.env.DTC_AUTO_REARM_SAFE = 'true';

  await refreshSim1StepdownCache({ force: true });
  const stepdownDemoted = getSim1StepdownState().demoted;
  const switchActive = isSim1SwitchActive();
  // 2026-12-05 Sim1 trade roster: the main model's OWN refusals are computed with the roster off. The roster removes two exemptions at row creation (isSimForwardTest /
  // isMarketMechanicsSimExempt), which would otherwise show here as NOT_ON_LIVE_ROSTER with no date and drop those types from the main line's whole history. It is layered last, below.
  const rosterWas = SIM1_TRADE_ROSTER.enabled;
  SIM1_TRADE_ROSTER.enabled = false;
  let suppressedSetups, dowSuppressToday, rosterBlocked;
  try { ({ suppressedSetups, dowSuppressToday, rosterBlocked } = await computeSuppressionSets(todayEtDowInt())); } finally { SIM1_TRADE_ROSTER.enabled = rosterWas; }

  // Read-only SELECT: all SIM1_STEPDOWN history (for as-of effectiveDate and timeline) + all known setup types
  const [stepHistRes, knownTypesRes] = await Promise.all([
    query(`
      SELECT signal_name, recommendation, run_date::text AS run_date, id
      FROM performance_audit
      WHERE signal_type = 'SIM1_STEPDOWN'
      ORDER BY signal_name, run_date ASC, id ASC
    `),
    query(`
      SELECT DISTINCT setup_type FROM active_setups WHERE setup_type IS NOT NULL
      UNION
      SELECT DISTINCT signal_name AS setup_type FROM performance_audit
      WHERE signal_type IN ('SIM1_STEPDOWN', 'SETUP_STATUS') AND signal_name IS NOT NULL
    `),
  ]);

  const stepdownTimeline = {};
  for (const r of stepHistRes.rows) {
    if (!stepdownTimeline[r.signal_name]) stepdownTimeline[r.signal_name] = [];
    stepdownTimeline[r.signal_name].push({
      runDate: r.run_date,
      recommendation: r.recommendation,
    });
  }

  // Compute start run_date of current DEMOTED streak for each type
  const stepdownStreakStart = {};
  for (const [st, hist] of Object.entries(stepdownTimeline)) {
    if (!stepdownDemoted.has(st)) continue;
    let start = hist[hist.length - 1]?.runDate || null;
    for (let i = hist.length - 1; i >= 0; i--) {
      if (hist[i].recommendation === 'DEMOTED') start = hist[i].runDate;
      else break;
    }
    stepdownStreakStart[st] = start;
  }

  const allTypes = new Set([
    ...knownTypesRes.rows.map((r) => r.setup_type),
    ...stepdownDemoted,
    ...CAPITAL_EXPOSURE_OVERRIDE.keys(),
    ...SIM_FORWARD_TEST.keys(),
  ]);

  const mmExcludedPrefixes = [...MARKET_MECHANICS_SIM1_EXCLUDED.entries()].map(([prefix, meta]) => ({
    prefix,
    addedDate: meta.addedDate || null,
    reason: 'MARKET_MECHANICS_SIM1_EXCLUDED',
    detail: meta.reason || null,
  }));

  const capitalExposure = [...CAPITAL_EXPOSURE_OVERRIDE.entries()].map(([setupType, meta]) => ({
    setupType,
    addedDate: meta.addedDate || null,
    reason: `CAPITAL_EXPOSURE_OVERRIDE:${meta.reason}`,
  }));

  const types = {};
  for (const st of [...allTypes].sort()) {
    let refused = false;
    let reason = null;
    let effectiveDate = null;

    const mmMatch = mmExcludedPrefixes.find((p) => st.startsWith(p.prefix));
    if (isGrindUpType(st)) {
      refused = true;
      reason = 'GRIND_UP_SHADOW_ONLY';
      effectiveDate = '2026-11-30';
    } else if (isQuietWakeupType(st)) {
      refused = true;
      reason = 'QUIET_WAKEUP_SHADOW_ONLY';
      effectiveDate = '2026-12-04';
    } else if (isAmtTellType(st)) {
      if (st.startsWith('AMT_TELL_LONG') && AMT_TELL_ORDERS.longOrdersPaused?.enabled) {
        refused = true;
        reason = 'AMT_TELL_LONG_PAUSED';
        effectiveDate = AMT_TELL_ORDERS.longOrdersPaused.addedDate || '2026-11-22';
      } else if (stepdownDemoted.has(st)) {
        refused = true;
        reason = 'SIM1_STEPDOWN';
        effectiveDate = stepdownStreakStart[st] || null;
      }
    } else if (isVacuumExpType(st)) {
      refused = true;
      reason = stepdownDemoted.has(st) ? 'SIM1_STEPDOWN' : 'VACUUM_EXP_DEMOTED';
      effectiveDate = stepdownStreakStart[st] || '2026-11-24';
    } else if (switchActive && !isSim1SwitchExempt(st)) {
      if (isSim1FadeLogOnly(st)) {
        refused = true;
        reason = SIM1_FADE_LOG_ONLY.reason;
        effectiveDate = SIM1_TRADE_ROSTER.left?.get(st)?.fromSession || SIM1_FADE_LOG_ONLY.addedDate;   // a type that left the roster is refused from its first session off it
      } else if (mmMatch) {
        refused = true;
        reason = 'MARKET_MECHANICS_SIM1_EXCLUDED';
        effectiveDate = mmMatch.addedDate;
      } else if (CAPITAL_EXPOSURE_OVERRIDE.has(st)) {
        const meta = CAPITAL_EXPOSURE_OVERRIDE.get(st);
        refused = true;
        reason = `CAPITAL_EXPOSURE_OVERRIDE:${meta.reason}`;
        effectiveDate = meta.addedDate || null;
      } else if (stepdownDemoted.has(st)) {
        refused = true;
        reason = 'SIM1_STEPDOWN';
        effectiveDate = stepdownStreakStart[st] || null;
      }
    } else {
      // Exempt from Sim1 switch (SIM_FORWARD_TEST, ODTE_ORB_*): check SIM_FORWARD_TEST sim1:false / roster / stepdown
      if (SIM_FORWARD_TEST.has(st) && SIM_FORWARD_TEST.get(st).sim1 === false) {
        refused = true;
        reason = 'SIM_FORWARD_TEST_DISABLED';
        effectiveDate = SIM_FORWARD_TEST.get(st).addedDate || null;
      } else if (isOdteOrbType(st) && stepdownDemoted.has(st)) {
        refused = true;
        reason = 'SIM1_STEPDOWN';
        effectiveDate = stepdownStreakStart[st] || null;
      } else if (rosterBlocked?.has(st)) {
        refused = true;
        reason = 'NOT_ON_LIVE_ROSTER';
      } else if (suppressedSetups.has(st)) {
        refused = true;
        reason = 'SETUP_STATUS_SUPPRESSED';
      } else if (dowSuppressToday.has(st)) {
        refused = true;
        reason = 'SETUP_STATUS_DOW_SUPPRESSED';
      }
    }

    // 2026-12-05 Sim1 trade roster (register row 319): LAST, only for a type no other refusal holds, so every older refusal keeps its own reason and date. The replay uses this
    // reason in the as-of line only (what Sim1 was allowed to trade, from the roster's date); the main line stays the main model on paper (unified_account.compute_sim1_refused_mask).
    if (!refused && isSim1RosterLogOnly(st)) {
      refused = true;
      reason = SIM1_TRADE_ROSTER.reason;
      effectiveDate = SIM1_TRADE_ROSTER.left?.get(st)?.fromSession || SIM1_TRADE_ROSTER.addedDate;
    }

    types[st] = {
      refused,
      reason,
      effectiveDate,
      alreadyModeledByCard: isCardAlreadyDemoted(st),
    };
  }

  const payload = {
    generatedAt: new Date().toISOString(),
    switchActive,
    tradeRoster: { enabled: SIM1_TRADE_ROSTER.enabled, addedDate: SIM1_TRADE_ROSTER.addedDate, reason: SIM1_TRADE_ROSTER.reason, types: [...SIM1_TRADE_ROSTER.types.keys()] },
    counts: {
      totalTypes: Object.keys(types).length,
      refusedToday: Object.values(types).filter((v) => v.refused).length,
      rosterLogOnly: Object.values(types).filter((v) => v.reason === SIM1_TRADE_ROSTER.reason).length,
      refusedNotYetModeledByCard: Object.values(types).filter((v) => v.refused && !v.alreadyModeledByCard).length,
      stepdownDemoted: stepdownDemoted.size,
      mmExcludedPrefixes: mmExcludedPrefixes.length,
      capitalExposureOverrides: capitalExposure.length,
    },
    prefixes: mmExcludedPrefixes,
    capitalExposureOverrides: capitalExposure,
    stepdownTimeline,
    types,
  };

  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, JSON.stringify(payload, null, 2));
  console.log(`export_sim1_refusals: wrote ${out} (${payload.counts.refusedToday}/${payload.counts.totalTypes} refused, ${payload.counts.refusedNotYetModeledByCard} new to card)`);
  await pool.end();
}

main().catch(async (err) => {
  console.error('export_sim1_refusals failed:', err);
  try { await pool.end(); } catch (_) {}
  process.exit(1);
});
