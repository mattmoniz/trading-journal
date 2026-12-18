// One fail-closed list of BLIND / counts-only forward streams (Research Lab design v2 section 2; Neon J216 C3). The Lab must show counts only
// for every stream here, everywhere (no P&L, win rate or outcome before the stream's own pre-registered read).
// Sources, unioned:
//   1. SIM_FORWARD_TEST (server/services/setupEligibility.js): the Sim1 frozen forward tests (cv-129 / tournament.compute_blind_mask).
//   2. ODTE_ORB_LONG / SHORT from 2026-11-25 (tournament.compute_blind_mask).
//   3. Tournament blind slots (scratch/onoff_journal/tournament.json `blindSlots`, else tournament_queue.json params.blind_until).
//   4. public/forward_shadow_counts.json keys (every key is a forward stream; a key not in STREAM_ROWS is still blind, rows unknown).
//   5. The non-setup forward shadows below (CURATED), each with its register rows.
// A stream leaves the list only when READ_DONE names it (its read is in the register). Unknown = blind.
import fs from 'fs';

const ROOT = new URL('../../', import.meta.url).pathname;

// forward_shadow_counts.json key -> register rows (narrative join only).
export const STREAM_ROWS = {
  swing10Tag: [117, 118, 119], msmH60Forward: [130], msmHead2Forward: [188], tellBarSpeed: [190], volClockLive: [194, 198],
  earlyDirection: [114], gbx2000v: [], coreFadeTargets: [114], openHalfHour: [297], openHalfHourPush: [309], breakRun: [328], noiseBandPaper: [500, 501],
  orb5Paper: [503, 504], atrBandPaper: [503, 504],
  weeklyVolResetPaper: [494, 507], monthEndEuroPaper: [498, 507], monthEndZnPaper: [492, 507], volControlPaper: [400],
};
// Forward streams whose pre-registered read is done (their result is public in the register): no longer blind.
export const READ_DONE = { coreFadeTargets: 'row 114 A, look 782 (2026-12-02)' };

const CURATED = [
  { key: 'htf_daily_lean_forward', label: 'Daily lean forward shadow (NQ + ES)', rows: [238, 279], since: '2026-12-02', read: '4-year horizon (row 238 prereg)' },
  { key: 'grind_up_shadow', label: 'Grind-up long (shadow setup)', setupType: 'GRIND_UP_LONG', rows: [221, 225, 247], since: '2026-11-30', read: 'forward decides (row 247)' },
  { key: 'trade_flow_cue', label: 'Trade-flow cue (forward)', rows: [223], since: '2026-11-30', read: 'per its prereg' },
  { key: 'setup_capture_regime_forward', label: 'Setup capture / big-day arms (public/regime_forward.json)', rows: [209], since: '2026-11-27', read: 'docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md' },
];

function readJson(rel) {
  try { return JSON.parse(fs.readFileSync(ROOT + rel, 'utf8')); } catch { return null; }
}

// Pure core (unit-tested): inputs are plain objects.
export function buildBlindRegistry({ simForward = [], tournament = null, queue = null, fsc = null } = {}) {
  const out = [];
  for (const [type, meta] of simForward) {
    out.push({ key: `sim_forward:${type}`, label: `${type} (Sim1 forward test)`, kind: 'setup', setupType: type, rows: [85],
      since: meta?.addedDate || null, read: meta?.readAt ? `${meta.readAt} closed trades (prereg ${meta.prereg || 'A30'})` : 'per prereg', source: 'SIM_FORWARD_TEST' });
  }
  for (const side of ['LONG', 'SHORT']) {
    out.push({ key: `odte:${side}`, label: `ODTE_ORB_${side} (expansion-only, Sim1)`, kind: 'setup', setupType: `ODTE_ORB_${side}`, rows: [211],
      since: '2026-11-25', read: 'six-week cap read 2027-01-04', source: 'tournament.compute_blind_mask' });
  }
  // Sim1 roster trades judged by their own paper logs (tournament.compute_blind_mask from 2026-12-05): counts, entry time and fill gap only until each one's read.
  for (const [type, rows, read] of [['STRONG_OPEN_LONG', [297, 304], 'the paper log\'s registered reads (row 297)'], ['STRONG_OPEN_SHORT', [297, 304], 'the paper log\'s registered reads (row 297)'],
    ...['LONG', 'SHORT'].map((s) => [`VOL_CONTROL_CLOSE_${s}`, [400], 'the paper log\'s one read at 60 NQ trades']),
    ...['LONG', 'SHORT'].map((s) => [`VOL_CONTROL_CLOSE_MES_${s}`, [400], 'the paper log\'s one read at 60 NQ trades']),
    ...['ON_LONG', 'ON_SHORT', 'IB_LONG', 'IB_SHORT'].map((x) => [`BREAK_RUN_${x}`, [328], 'one read of the paper log: 60 trades or 2027-01-18']),
    ...['LONG', 'SHORT'].map((s) => [`GOLD_MONTH_${s}`, [392], 'its own paper log (row 392 stage E forward judge)']),
    ...['EXPIRY_WEEK_AM_LONG', 'EXPIRY_WEEK_AM_MES_LONG', 'EXPIRY_FRIDAY_SHORT', 'EXPIRY_FRIDAY_MES_SHORT'].map((t) => [t, [485, 487], 'its own paper log (row 485 K1A_S / K1B_S)']),
    ...['NOISE_BAND_LONG', 'NOISE_BAND_SHORT'].map((t) => [t, [500, 501, 505], 'its own paper log (row 501 forward read at 60 NQ trades or 2027-03-31)']),
    ...['GAP_REVERSAL_LONG', 'GAP_REVERSAL_SHORT'].map((t) => [t, [519, 520, 521], 'its own paper log (row 520 forward read at 30 T3 trades or 2027-12-31)']),
    ...['CRUDE_API_LONG', 'CRUDE_API_SHORT'].map((t) => [t, [542], 'its own paper log (row 542 forward read at 84 counted trades or 2029-01-31)']),
    ...['NQ', 'MES', 'M2K'].flatMap((m) => ['LONG', 'SHORT'].map((s) => [`PAYROLLS_AM_${m}_${s}`, [593], 'its own paper log (row 593, release_book_forward.py) and the Sim1 trial read; six-week cap']))   // 2026-12-15: the payrolls-morning trial (MNQ / MES / M2K), results hidden
    ,...['RETAIL_EVE_NQ_LONG', 'RETAIL_EVE_MES_LONG'].map((t) => [t, [595, 597, 598], 'its own read (register row 595 cells RETAIL/NQ and RETAIL/ES DAY_BEFORE, tracked forward in the rolling matrix row 597) and the Sim1 trial read; six-week cap'])   // 2026-12-15: the retail-sales eve trial (MES by default, MNQ off), results hidden
    ,['GOLD_AUCTION_SHORT', [514, 536], 'its own paper log (row 514 forward read at 250 trades or 2027-12-17)']]) {
    out.push({ key: `sim_roster:${type}`, label: `${type} (Sim1, judged by its paper log)`, kind: 'setup', setupType: type, rows, since: type.startsWith('EXPIRY_') || type.startsWith('NOISE_BAND_') || type.startsWith('GAP_REVERSAL_') || type.startsWith('GOLD_AUCTION_') || type.startsWith('CRUDE_API_') ? '2026-12-14' : (type.startsWith('PAYROLLS_AM_') || type.startsWith('RETAIL_EVE_')) ? '2026-12-15' : type.startsWith('GOLD_MONTH_') ? '2026-12-13' : type.startsWith('VOL_CONTROL_CLOSE_') ? '2026-12-09' : '2026-12-05', read, source: 'tournament.compute_blind_mask' });
  }
  const slots = tournament?.blindSlots;
  if (slots && typeof slots === 'object' && Object.keys(slots).length) {
    for (const [slot, info] of Object.entries(slots)) {
      out.push({ key: `tournament:${slot}`, label: `Tournament ${slot}${info?.name ? ` (${info.name})` : ''}`, kind: 'tournament', rows: slot === 'B7' ? [281] : [],
        since: info?.start || null, read: info?.blindUntil ? JSON.stringify(info.blindUntil) : 'blind until its unblind rule', source: 'tournament.json blindSlots' });
    }
  } else if (queue?.default_slots) {
    for (const [slot, cfg] of Object.entries(queue.default_slots)) {
      const bu = cfg?.params?.blind_until; if (!bu) continue;
      out.push({ key: `tournament:${slot}`, label: `Tournament ${slot} (${cfg.model || cfg.name || 'challenger'})`, kind: 'tournament', rows: slot === 'B7' ? [281] : [],
        since: cfg?.slot_start_date || cfg?.params?.start || null, read: `${bu.key}.${bu.field} >= ${bu.min}`, source: 'tournament_queue.json default_slots' });
    }
  }
  for (const [k, v] of Object.entries(fsc || {})) {
    if (READ_DONE[k]) continue;
    out.push({ key: `fsc:${k}`, label: k, kind: 'forward', rows: STREAM_ROWS[k] || [], since: v?.since || null, read: v?.prereg || 'per prereg',
      source: 'forward_shadow_counts.json', rowsKnown: Boolean(STREAM_ROWS[k]) });
  }
  for (const c of CURATED) out.push({ ...c, kind: 'forward', source: 'curated' });
  return out;
}

export async function loadBlindRegistry() {
  const { SIM_FORWARD_TEST } = await import('../../server/services/setupEligibility.js');
  return buildBlindRegistry({
    simForward: [...SIM_FORWARD_TEST.entries()],
    tournament: readJson('scratch/onoff_journal/tournament.json'),
    queue: readJson('scripts/fire_sim/tournament_queue.json'),
    fsc: readJson('public/forward_shadow_counts.json'),
  });
}

// Register row ids touched by any blind stream (the catalog stamps them BLIND).
export function blindRows(reg) {
  const m = new Map();
  for (const s of reg) for (const r of s.rows || []) { if (!m.has(r)) m.set(r, []); m.get(r).push(s); }
  return m;
}
