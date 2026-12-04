// Register status -> one plain chip for the Research Lab Test Library (docs/RESEARCH_LAB_DESIGN_20261204.md v2 section 3b; Neon J216 I2).
// Reads ONLY the register's last column (the Status cell, feedback 12-03: read a row's LAST column before calling it pending). When the cell
// carries a later "RESULT" / "READ" update, the text after the last such marker decides; otherwise the first 200 characters do.
// Chips (co-025 vocabulary): CONFIRMED, FORWARD, LEANING, OPEN, PARKED, NOT_SHOWN, RETIRED. BLIND is an overlay set by the blind registry.
// Pure functions, unit-tested in scripts/lab/test_catalog.mjs.

export const CHIPS = ['CONFIRMED', 'FORWARD', 'LEANING', 'OPEN', 'PARKED', 'NOT_SHOWN', 'RETIRED'];

const RULES = [
  ['RETIRED', /\bRETIRED\b/],
  ['PARKED', /\bPARKED\b|\bDEMOTED\b/],
  ['NOT_SHOWN', /NOT SHOWN|POWERED NULL|NOT PASSED|NOT CONFIRMED|DO(?:ES)? ?N.?T (?:WORK|BEAT)|\b0\s*\/\s*\d+ (?:PASS|WORK)|\bNULL\b|\bFAILED\b|\bCLOSED\b|\bWEAK\b|NO EDGE|NOTHING RECOMMENDED|<= ?0\b/],
  // NOT PASSED / NOT CONFIRMED never reach this rule: NOT_SHOWN is tested first.
  ['CONFIRMED', /(?<!\d\s*\/\s*\d+ )(?<!CHECKS )(?<!P\()\bPASS(ED)?\b|(?<!BUGS )CONFIRMED|SHOWN ON HISTORY|\bLIVE GATE\b|\bADOPTED\b|REPLICATED/],
  ['FORWARD', /WATCHING|RUNNING|LOGGING|FORWARD|\bSHADOW\b|TAGGING|\bLIVE\b|STARTED/],
  ['LEANING', /\bLEADS?\b|LEANING|INCONCLUSIVE|CAN.?T TELL|\bMIXED\b|UNDERPOWERED/],
];

export function verdictSegment(status) {
  const t = String(status || '').replace(/\*\*/g, '').toUpperCase();
  const re = /\bRESULT\b|\bREAD \d\b|\bA READ\b|\bUPDATE\b/g;
  let last = -1; let m;
  while ((m = re.exec(t)) !== null) last = m.index;
  return last >= 0 ? t.slice(last, last + 260) : t.slice(0, 200);
}

export function classifyStatus(status) {
  const seg = verdictSegment(status);
  if (!seg.trim()) return { chip: 'OPEN', lead: false, basis: '' };
  for (const [chip, re] of RULES) {
    if (re.test(seg)) return { chip, lead: chip !== 'LEANING' && /\bLEADS?\b|\(LEAD\)/.test(seg), basis: seg.slice(0, 120) };
  }
  return { chip: 'OPEN', lead: false, basis: seg.slice(0, 120) };
}

// Topic tags for search / filter: a keyword map over the title + row text (narrative only, never numbers).
const TOPICS = [
  ['vix', /\bVIX|VVIX|VX\b|IMPLIED VOL|0DTE|VOLATILITY/i],
  ['size', /SIZE FORECAST|MOVE-SIZE|\bT5A\b|RANGE FORECAST|WIDTH|BIG DAY|BUSY/i],
  ['direction', /DIRECTION|LEAN\b|LONG OR SHORT|\bDRIFT\b|MOMENTUM|TREND/i],
  ['order book', /ORDER BOOK|\bDEPTH\b|\bDOM\b|ICEBERG|LIQUIDITY PULL|VACUUM/i],
  ['order flow', /ORDER FLOW|ORDERFLOW|\bDELTA\b|AGGRESSOR|ABSORPTION|TRADE-FLOW|\bTELL\b/i],
  ['fades & levels', /\bFADE|\bLEVEL|PIVOT|\bVWAP|\bPOC\b|VALUE AREA|\bVAH\b|\bVAL\b|\bIB\b/i],
  ['exits & stops', /\bEXIT|\bSTOP\b|TARGET|TRAIL|BREAKEVEN|RUNNER|PROFIT LOCK/i],
  ['globex', /GLOBEX|OVERNIGHT|\bETH\b|\bOVN\b/i],
  ['breakouts', /BREAKOUT|\bBREAK\b|\bORB\b|OPEN DRIVE|NOISE BAND/i],
  ['regime', /REGIME|DAY TYPE|BALANCE|CUSUM|SWITCH/i],
  ['models', /\bMODEL\b|\bML\b|LIGHTGBM|META-LAB|\bMSM\b|TOURNAMENT|STAT MODEL/i],
  ['calendar & macro', /CALENDAR|FOMC|HOLIDAY|\bCOT\b|CARRY|SEASONAL|MONTH-END/i],
  ['sim1 & execution', /\bSIM1\b|SLIPPAGE|FILL|DELAY|EXECUTION|\bDTC\b/i],
];
export function topicsOf(text) {
  return TOPICS.filter(([, re]) => re.test(text)).map(([k]) => k);
}

const ROOTS = ['NQ', 'ES', 'RTY', 'ZN', '6E', 'VX', 'FESX'];
export function instrumentsOf(text) {
  return ROOTS.filter((r) => new RegExp(`(^|[^A-Z0-9])M?${r}([^A-Z0-9]|$)`).test(text));
}

// "(user 2026-12-02: 'Lets do 1 design it ...')" -> the user's own words when the row quotes them.
export function userQuote(text) {
  const m = String(text).match(/user[^'"‘“]{0,40}['"‘“]([^'"’”]{8,400})['"’”]/i);
  return m ? m[1].trim() : null;
}

export function datesOf(text) {
  const d = (String(text).match(/20\d\d-\d\d-\d\d/g) || []).sort();
  return { first: d[0] || null, last: d[d.length - 1] || null };
}

// References the catalog joins on: look numbers, docs, backticked tokens (candidate claim slugs).
export function refsOf(text) {
  const s = String(text);
  const looks = new Set();
  for (const m of s.matchAll(/\blooks?\s+((?:\d{2,4}(?:\s*(?:,|\/|and|\+|-)\s*)?)+)/gi)) {
    for (const n of m[1].match(/\d{2,4}/g) || []) looks.add(Number(n));
  }
  const docs = new Set(s.match(/docs\/[A-Za-z0-9_\-./]+\.md/g) || []);
  const ticks = new Set([...s.matchAll(/`([a-z0-9_]{6,120})`/g)].map((m) => m[1]));
  return { looks: [...looks].sort((a, b) => a - b), docs: [...docs], slugs: [...ticks] };
}
