// Row 228: Statistical Edge Model v2 (Globex only, one wide shape, skill confirmed on ES first). Registered at START (co-023), before any v2 label is read. Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'stat_edge_model_v2_registered_20261130', sourceFile: 'docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md', sourceDate: '2026-11-30', sampleSize: 0, rigorStatus: 'not_checked',
  claimText: 'REGISTERED, NOTHING READ. v2 of row 226 after its NOT PASSED read and the Opus xhigh build review: Globex only, one shape (0.40 ADR, 120 min, bracket from the fill), fixes M1-M6 / S1-S11, ADR = 250-session median, firing-rate threshold (~150 trades/yr), burn-in (first test 2019-12-14). Skill judged on ES Globex (never read) in ONE look: PASS = beats hour-matched random timing AND the flipped trade, one-sided day-block p < 0.05. NQ forward shadow only if ES passes.',
  status: 'PROVISIONAL', unblockCondition: 'the ES skill look replaces this with the verdict',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 228 |')) {
  const row = '| 228 | STATISTICAL EDGE MODEL v2: GLOBEX, ONE WIDE SHAPE, SKILL ON ES FIRST (after row 226 NOT PASSED + the Opus xhigh build review; user asleep: "keep going until it\'s done"; prereg `docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md`; family `stat_edge_model_v2_20261130`; code `scripts/stat_model/labels_v2.py`, `train_v2.py`) | REGISTERED 2026-11-30, nothing read | Tests whether the Globex direction skill seen on NQ (beats random and flipped, ~0 R after cost) is real (ES replication) and can clear cost with a wide bracket | DRY on shuffled NQ labels with a planted edge, then ONE ES skill look | ES PASS -> NQ forward shadow (no orders; kill at 100 trades, read at 300); ES FAIL -> park the lead as NQ-specific (co-025) | REGISTERED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
