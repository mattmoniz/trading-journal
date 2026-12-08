// 2026-12-08 truth audit: the ODTE "only in expansion" claim carried status CONFIRMED while its own text
// (J162 review, look 630, re-derived by Claude) says the sealed read was the same direction and NOT significant
// (gap +106.45, z about 1.24, one-sided p about 0.11; the frozen point rule passes 38 % of the time with no effect).
// The status word is brought in line with the text: PROVISIONAL (a lead). Nothing else changes; no data is read.
import { query } from '../../server/db.js';
import { recordClaim } from '../record_claim.mjs';

const SLUG = 'odte_expansion_only_20261129';
const { rows } = await query(
  `SELECT sample_size, win_rate, ev_per_trade, notes FROM performance_audit
    WHERE signal_type = 'RESEARCH_CLAIM' AND signal_name = $1 ORDER BY run_date DESC, id DESC LIMIT 1`, [SLUG]);
if (!rows.length) { console.error('claim not found'); process.exit(1); }
const r = rows[0];
const n = typeof r.notes === 'string' ? JSON.parse(r.notes) : r.notes;
if (n.status !== 'CONFIRMED') { console.log(`status already ${n.status}: nothing to do`); process.exit(0); }
const FIXED = new Set(['claim_text', 'source_file', 'source_date', 'rigor_status', 'status', 'last_verified_date', 'next_recheck_due', 'unblock_condition']);
const extra = Object.fromEntries(Object.entries(n).filter(([k]) => !FIXED.has(k)));
const prefix = 'STATUS CORRECTED 2026-12-08 (truth audit): was CONFIRMED, now PROVISIONAL = a LEAD. The sealed read (look 628) passed its frozen point rule '
  + 'but is NOT significant (see the J162 review below: z about 1.24, p about 0.11, the rule passes 38 % of the time with no effect). || ';
await recordClaim({
  slug: SLUG, claimText: prefix + n.claim_text, sourceFile: n.source_file, sourceDate: n.source_date,
  sampleSize: r.sample_size, winRate: r.win_rate, evPerTrade: r.ev_per_trade,
  rigorStatus: n.rigor_status, status: 'PROVISIONAL', unblockCondition: n.unblock_condition, extra: Object.keys(extra).length ? extra : null,
});
console.log('claim status corrected'); process.exit(0);
