/**
 * Read-only Node helper exposing canonical level definitions and setup classification
 * from server/config/setupDefinitions.js and server/config/setupTypes.js.
 *
 * Usage:
 *   node scripts/fire_sim/level_defs_helper.mjs --defs
 *   node scripts/fire_sim/level_defs_helper.mjs --classify <json array of setup_types>
 */
import {
  LEVEL_FADE_DEFINITIONS,
  WINDOW_RULES,
  OTHER_SETUP_DEFINITIONS,
  getLevelFadeDefinition,
  stripToBaseLevel,
} from '../../server/config/setupDefinitions.js';
import {
  MARKET_MECHANICS_PREFIXES,
  classifyLevelFormation,
  setupKind,
} from '../../server/config/setupTypes.js';

function mmFamily(setupType) {
  const p = MARKET_MECHANICS_PREFIXES.find((x) => setupType.startsWith(x));
  if (p) return p.slice(0, -1);
  if (setupType.includes('_SWEEP_REVERSAL_')) return 'SWEEP_REVERSAL_OVERNIGHT';
  return null;
}

function buildDefs() {
  const levels = {};
  for (const [name, def] of Object.entries(LEVEL_FADE_DEFINITIONS)) {
    const full = getLevelFadeDefinition(name);
    levels[name] = {
      rule: def.rule,
      formationGate: full?.formationGate ?? null,
      formationClass: classifyLevelFormation(`${name}_FADE_LONG`),
      displayName: def.displayName,
    };
  }
  // level_prices also stores IB_MID (whose LEVEL_FADE_DEFINITIONS key is IB_MID_SCALP)
  // and PW_MID (prior-week midpoint, compute_levels.js:427)
  levels.IB_MID = {
    rule: 'SAME_DAY_FORMING',
    formationGate: 630,
    formationClass: 'SAME_DAY_FORMING',
    displayName: 'Initial Balance Mid',
  };
  levels.PW_MID = {
    rule: 'PRIOR_PERIOD',
    formationGate: 570,
    formationClass: 'PRIOR_DAY_OR_DEVELOPING',
    displayName: 'Prior Week Mid',
  };
  // Running VWAP levels (computed causally from bars up to fired_at, never from full-day level_prices.RTH_VWAP)
  levels.RTH_VWAP = {
    rule: 'RUNNING_RTH',
    formationGate: 570,
    formationClass: 'PRIOR_DAY_OR_DEVELOPING',
    displayName: 'Developing RTH VWAP',
  };
  levels.GLOBEX_VWAP = {
    rule: 'RUNNING_GLOBEX',
    formationGate: null,
    formationClass: 'PRIOR_DAY_OR_DEVELOPING',
    displayName: 'Developing 24hr/Globex VWAP',
  };

  return {
    sources: {
      setupTypes: 'server/config/setupTypes.js:classifyLevelFormation,setupKind,MARKET_MECHANICS_PREFIXES',
      setupDefinitions: 'server/config/setupDefinitions.js:LEVEL_FADE_DEFINITIONS,WINDOW_RULES,getLevelFadeDefinition,stripToBaseLevel',
      computeLevels: 'scripts/compute_levels.js:computeLevelsForDate',
      detectionInputs: 'server/services/detectionInputs.js:loadLevelInputs',
      globexFlush: 'server/services/globexFlushDetector.js:findDeparture',
      levelProximity: 'server/services/levelProximityService.js:getRollingATR',
    },
    windowRules: WINDOW_RULES,
    levels,
  };
}

const mode = process.argv[2];
if (mode === '--defs') {
  console.log(JSON.stringify(buildDefs()));
} else if (mode === '--classify') {
  const ts = JSON.parse(process.argv[3] || '[]');
  const out = Object.fromEntries(
    ts.map((t) => [
      t,
      {
        kind: setupKind(t),
        mm_family: mmFamily(t),
        base_level: stripToBaseLevel(t),
        formation: classifyLevelFormation(t),
      },
    ]),
  );
  console.log(JSON.stringify(out));
} else {
  console.error('Usage: --defs | --classify <json>');
  process.exit(1);
}
