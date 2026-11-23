// VX regime tags summary for the Monitor & Learning page (J17, cv-110 / cv-112).
// Read-only SELECT over fire_vx_tags joined to active_setups.setup_type / fired_at (since 2026-11-22 18:00 ET).
// COUNTS ONLY: counts by regime, by setup kind, latest tag time, and UNKNOWN share with reasons. Never joins or displays P&L by regime.
import { query } from '../../server/db.js';
import { setupKind } from '../../server/config/setupTypes.js';

export const VX_TAGS_SINCE = '2026-11-22 18:00:00';
const REGIMES = ['STRESS', 'CONTANGO', 'NEUTRAL', 'UNKNOWN'];
const KINDS = ['MARKET_MECHANICS', 'LEVEL', 'STRUCTURE', 'OTHER'];

export const VX_TAGS_NEXT = {
  review: 'Outcome-blind tag logger from 2026-11-22 18:00 ET (15-min delayed VX1/VX2 vs prior 20-session P33/P67). Counts only here; regime P&L splits stay sealed until a separate pre-registered test.',
  ifConfirmed: 'Forward prereg (e.g. Model G / VX regime overlay) confirms separation with low UNKNOWN share: propose skip-only or context gate to the user.',
  ifFailed: 'High UNKNOWN share or future prereg null: check Sierra VX1/VX2 .scid feed and roll calendar, or retire the VX regime overlay.',
};

const BASE = {
  since: '2026-11-22 18:00',
  rule: 'Outcome-blind prospective tagging of real ACTIVE/SHADOW fires using 15-min delayed VX1/VX2 term structure and prior 20-session P33/P67 thresholds.',
  next: VX_TAGS_NEXT,
  notes: [
    'Counts only: never P&L by regime (that requires a separate frozen pre-registered test).',
    'UNKNOWN tags record the explicit reason (e.g. VX2_MISSING, VX2_STALE, VX1_STALE, INSUFFICIENT_HISTORY).',
  ],
};

const VX_SQL = `
  SELECT f.regime, f.reason, f.tagged_at, a.setup_type, a.fired_at::text AS fired_at
  FROM fire_vx_tags f
  JOIN active_setups a ON a.id = f.setup_id
  WHERE a.fired_at >= $1::timestamp
`;

export async function vxRegimeTagsSummary(queryFn = query) {
  let rows;
  try {
    rows = (await queryFn(VX_SQL, [VX_TAGS_SINCE])).rows;
  } catch (e) {
    if (e && e.code === '42P01') {
      return { state: 'NO_DATA', ...BASE };
    }
    throw e;
  }

  const byRegime = Object.fromEntries(REGIMES.map((r) => [r, 0]));
  const byKind = Object.fromEntries(KINDS.map((k) => [k, 0]));
  const byKindRegime = Object.fromEntries(
    KINDS.map((k) => [k, { total: 0, ...Object.fromEntries(REGIMES.map((r) => [r, 0])) }])
  );
  const unknownReasonMap = new Map();

  let latestTagMs = -Infinity;
  let latestTagAt = null;
  let latestFiredAt = null;

  for (const r of rows) {
    const reg = REGIMES.includes(r.regime) ? r.regime : 'UNKNOWN';
    const kindRaw = setupKind(r.setup_type);
    const kind = KINDS.includes(kindRaw) ? kindRaw : 'OTHER';

    byRegime[reg] = (byRegime[reg] || 0) + 1;
    byKind[kind] = (byKind[kind] || 0) + 1;
    byKindRegime[kind].total += 1;
    byKindRegime[kind][reg] = (byKindRegime[kind][reg] || 0) + 1;

    if (reg === 'UNKNOWN') {
      const rsn = r.reason ? String(r.reason) : 'unspecified';
      unknownReasonMap.set(rsn, (unknownReasonMap.get(rsn) || 0) + 1);
    }

    if (r.tagged_at) {
      const ms = new Date(r.tagged_at).getTime();
      if (Number.isFinite(ms) && ms > latestTagMs) {
        latestTagMs = ms;
        latestTagAt = new Date(ms).toISOString();
      }
    }
    if (r.fired_at && (!latestFiredAt || String(r.fired_at) > latestFiredAt)) {
      latestFiredAt = String(r.fired_at);
    }
  }

  const total = rows.length;
  const unknownCount = byRegime.UNKNOWN || 0;
  const unknownShare = total > 0 ? Math.round((1000 * unknownCount) / total) / 1000 : 0;
  const unknownReasons = [...unknownReasonMap.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([reason, count]) => ({ reason, count }));

  return {
    state: 'OK',
    generatedAt: new Date().toISOString(),
    total,
    latestTagAt,
    latestFiredAt,
    byRegime,
    byKind,
    byKindRegime,
    unknownCount,
    unknownShare,
    unknownReasons,
    ...BASE,
  };
}
