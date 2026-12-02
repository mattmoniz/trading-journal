#!/usr/bin/env node
/**
 * Nightly B0 card vs live Sim1 ENTRY order parity check (hr-001, cv-103, cv-121).
 *
 * Compares the B0 card's TAKEN fires on forward days (>= forwardStart) against Sim1's actual
 * order_placements (purpose='ENTRY') joined to active_setups by setup_id.
 *
 * Read-only DB SELECTs only. Writes scratch/fire_sim/b0_sim1_parity.json.
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pool, { query } from '../../server/db.js';
import { SIM_FORWARD_TEST } from '../../server/services/setupEligibility.js';
import { isOdteOrbType } from '../../server/config/setupTypes.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_OUT = path.join(ROOT, 'scratch', 'fire_sim', 'b0_sim1_parity.json');

function parseArgs(argv) {
  let firesJson = null;
  let out = DEFAULT_OUT;
  let forwardStart = '2026-11-25';
  let windowEnd = null;
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--fires-json' && argv[i + 1]) firesJson = path.resolve(argv[++i]);
    else if (argv[i] === '--out' && argv[i + 1]) out = path.resolve(argv[++i]);
    else if (argv[i] === '--forward-start' && argv[i + 1]) forwardStart = argv[++i];
    else if (argv[i] === '--window-end' && argv[i + 1]) windowEnd = argv[++i];
  }
  return { firesJson, out, forwardStart, windowEnd };
}

function isBlindType(setupType, dateStr) {
  if (isOdteOrbType(setupType) && String(dateStr || '') >= '2026-11-25') return true;
  const meta = SIM_FORWARD_TEST.get(setupType);
  if (meta && meta.addedDate && String(dateStr || '') >= String(meta.addedDate).slice(0, 10)) return true;
  return false;
}

function classifyCardOnlyReason(row) {
  if (!row) return 'ACTIVE_SETUP_NOT_FOUND';
  const sup = row.suppression_reason || '';
  if (sup) return `LIVE_SUPPRESSED:${sup}`;
  if (row.status === 'SHADOW') return `LIVE_SHADOW_UNPROMOTED:${row.origin_status || 'SHADOW'}`;
  if (row.resolution === 'NOT_FILLED') return 'LIVE_NOT_FILLED_NO_ORDER';
  return `LIVE_NO_ORDER:${row.status || 'UNKNOWN'}`;
}

async function main() {
  const { firesJson, out, forwardStart, windowEnd } = parseArgs(process.argv);
  if (!firesJson || !fs.existsSync(firesJson)) {
    throw new Error('--fires-json <path> is required');
  }
  const cardFires = JSON.parse(fs.readFileSync(firesJson, 'utf8'));
  const cardById = new Map();
  const cardTakenByDate = new Map();
  const allDates = new Set();

  for (const f of cardFires) {
    const d = String(f.eff_session_date || '').slice(0, 10);
    if (!d || d < forwardStart || (windowEnd && d >= windowEnd)) continue;
    allDates.add(d);
    cardById.set(Number(f.id), f);
    if (f.taken) {
      if (!cardTakenByDate.has(d)) cardTakenByDate.set(d, []);
      cardTakenByDate.get(d).push(f);
    }
  }

  const maxCardDate = [...allDates].sort().pop() || forwardStart;
  // Query Sim1 ENTRY orders joined to active_setups by setup_id (cv-121)
  // Match effective session date: Globex fires (>= 18:00 ET) belong to the next session if trade_date matches,
  // or directly join by setup_id to cardById first, and use trade_date for unmapped blind/extra orders.
  const ordersRes = await query(`
    SELECT
      op.setup_id::int AS setup_id,
      op.id AS order_placement_id,
      op.status AS order_status,
      op.client_order_id,
      op.created_at::text AS placed_at,
      a.trade_date::text AS trade_date,
      a.setup_type,
      a.fired_at::text AS fired_at,
      a.is_rth,
      a.origin_status,
      a.status AS setup_status,
      a.suppression_reason,
      a.resolution
    FROM order_placements op
    JOIN active_setups a ON a.id = op.setup_id
    WHERE op.purpose = 'ENTRY'
      AND a.trade_date >= ($1::date - INTERVAL '1 day')::date
      AND a.trade_date <= ($2::date + INTERVAL '1 day')::date
    ORDER BY a.fired_at ASC, op.setup_id ASC
  `, [forwardStart, maxCardDate]);

  const sim1ById = new Map();
  for (const o of ordersRes.rows) {
    const cf = cardById.get(o.setup_id);
    const effDate = cf ? String(cf.eff_session_date).slice(0, 10) : String(o.trade_date).slice(0, 10);
    if (effDate < forwardStart || effDate > maxCardDate) continue;
    // Exclude blind-masked streams from Sim1-only mismatches only after tagging them explicitly
    sim1ById.set(o.setup_id, { ...o, eff_session_date: effDate });
    allDates.add(effDate);
  }

  // Fetch active_setups details for card-only taken fires
  const cardOnlyIds = [];
  for (const [id, cf] of cardById.entries()) {
    if (cf.taken && !sim1ById.has(id)) cardOnlyIds.push(id);
  }
  const activeDetails = new Map();
  if (cardOnlyIds.length > 0) {
    const detRes = await query(`
      SELECT id::int AS id, status, origin_status, suppression_reason, resolution
      FROM active_setups
      WHERE id = ANY($1::int[])
    `, [cardOnlyIds]);
    for (const r of detRes.rows) activeDetails.set(r.id, r);
  }

  const datesSorted = [...allDates].filter((d) => d >= forwardStart && d <= maxCardDate).sort();
  const byDay = [];
  let totalMatched = 0;
  let totalCardOnly = 0;
  let totalSim1Only = 0;
  let totalSim1Blind = 0;
  const reasonCounts = {};
  const bumpReason = (r) => { reasonCounts[r] = (reasonCounts[r] || 0) + 1; };

  for (const d of datesSorted) {
    const dayCardTaken = (cardTakenByDate.get(d) || []);
    const daySim1 = [...sim1ById.values()].filter((o) => o.eff_session_date === d);

    const matched = [];
    const cardOnly = [];
    const sim1Only = [];
    const sim1Blind = [];

    for (const cf of dayCardTaken) {
      const o = sim1ById.get(Number(cf.id));
      if (o) {
        matched.push({
          setup_id: Number(cf.id),
          setup_type: cf.setup_type,
          fired_at: cf.fired_at,
          order_status: o.order_status,
          reason: 'MATCHED',
        });
      } else {
        const det = activeDetails.get(Number(cf.id));
        const reason = classifyCardOnlyReason(det);
        bumpReason(reason);
        cardOnly.push({
          setup_id: Number(cf.id),
          setup_type: cf.setup_type,
          fired_at: cf.fired_at,
          b0_reason: cf.b0_reason,
          reason,
        });
      }
    }

    for (const o of daySim1) {
      const cf = cardById.get(o.setup_id);
      if (cf && cf.taken) continue;
      if (isBlindType(o.setup_type, d)) {
        const reason = 'BLIND_MASKED_UPSTREAM';
        bumpReason(reason);
        sim1Blind.push({
          setup_id: o.setup_id,
          setup_type: o.setup_type,
          fired_at: o.fired_at,
          order_status: o.order_status,
          reason,
        });
        continue;
      }
      const reason = cf ? `B0_BLOCKED:${cf.b0_reason}` : 'NOT_IN_CLEAN_FIRES_UNIVERSE';
      bumpReason(reason);
      sim1Only.push({
        setup_id: o.setup_id,
        setup_type: o.setup_type,
        fired_at: o.fired_at,
        b0_reason: cf ? cf.b0_reason : null,
        order_status: o.order_status,
        reason,
      });
    }

    totalMatched += matched.length;
    totalCardOnly += cardOnly.length;
    totalSim1Only += sim1Only.length;
    totalSim1Blind += sim1Blind.length;

    byDay.push({
      date: d,
      cardTaken: dayCardTaken.length,
      sim1Orders: daySim1.length,
      sim1OrdersNonBlind: daySim1.length - sim1Blind.length,
      matched: matched.length,
      cardOnly: cardOnly.length,
      sim1Only: sim1Only.length,
      sim1Blind: sim1Blind.length,
      items: { matched, cardOnly, sim1Only, sim1Blind },
    });
  }

  const nMismatches = totalCardOnly + totalSim1Only;
  const status = nMismatches === 0 ? 'PARITY_OK' : 'MISMATCH';
  const payload = {
    generatedAt: new Date().toISOString(),
    forwardStart,
    window: `${datesSorted[0] || forwardStart}..${datesSorted[datesSorted.length - 1] || forwardStart}`,
    status,
    summary: {
      days: datesSorted.length,
      matched: totalMatched,
      cardOnly: totalCardOnly,
      sim1Only: totalSim1Only,
      sim1Blind: totalSim1Blind,
      mismatches: nMismatches,
      reasonCounts,
    },
    byDay,
  };

  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, JSON.stringify(payload, null, 2));
  console.log(`check_b0_sim1_parity: ${payload.window} status=${status} matched=${totalMatched} cardOnly=${totalCardOnly} sim1Only=${totalSim1Only} blind=${totalSim1Blind} -> ${out}`);
  await pool.end();
}

main().catch(async (err) => {
  console.error('check_b0_sim1_parity failed:', err);
  try { await pool.end(); } catch (_) {}
  process.exit(1);
});
