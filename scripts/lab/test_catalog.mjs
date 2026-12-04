// Unit tests for the Research Lab catalog (P1): status chips, refs, blind registry, blind claim hiding, ordering. No DB.
// Usage: node scripts/lab/test_catalog.mjs
import assert from 'assert';
import { classifyStatus, refsOf, userQuote, instrumentsOf, verdictSegment } from '../lib/registerStatus.mjs';
import { buildBlindRegistry, blindRows } from '../lib/blindRegistry.mjs';
import { parseRegister } from '../lib/researchBoard.mjs';
import { buildRows } from './build_catalog.mjs';

let n = 0;
const t = (name, fn) => { fn(); n += 1; console.log(`ok ${n} ${name}`); };

t('chips from plain statuses', () => {
  assert.equal(classifyStatus('NOT SHOWN 2026-12-03').chip, 'NOT_SHOWN');
  assert.equal(classifyStatus('PARKED (lead)').chip, 'PARKED');
  assert.equal(classifyStatus('RETIRED').chip, 'RETIRED');
  assert.equal(classifyStatus('WATCHING (forward) from 2026-11-16').chip, 'FORWARD');
  assert.equal(classifyStatus("CAN'T TELL YET").chip, 'LEANING');
  assert.equal(classifyStatus('REGISTERED').chip, 'OPEN');
  assert.equal(classifyStatus('').chip, 'OPEN');
  assert.equal(classifyStatus('PASS 2026-12-04 (look 837)').chip, 'CONFIRMED');
});
t('negations and counts never read as a pass', () => {
  assert.equal(classifyStatus('NOT PASSED').chip, 'NOT_SHOWN');
  assert.equal(classifyStatus('NOT CONFIRMED, stays a lead').chip, 'NOT_SHOWN');
  assert.equal(classifyStatus('EXPLORE DONE: 0/3 pass confirmed by the audit').chip, 'NOT_SHOWN');
  assert.equal(classifyStatus('LOGGING LIVE; orders STAGED (39 checks pass)').chip, 'FORWARD');
  assert.equal(classifyStatus("RULES DON'T WORK (0 WORKS)").chip, 'NOT_SHOWN');
  assert.equal(classifyStatus("DOESN'T BEAT THE SIMPLE RULE").chip, 'NOT_SHOWN');
  assert.equal(classifyStatus('FROZEN 2026-12-02 (P(PASS) objective)').chip, 'OPEN');
  assert.equal(classifyStatus('PLAN AMENDED (KIT BUGS CONFIRMED)').chip, 'OPEN');
});
t('a later RESULT decides over the opening label', () => {
  const s = 'FROZEN 2026-12-02 (design) **RESULT 2026-12-02 (look 767): NOT SHOWN, POWERED NULL #1';
  assert.ok(verdictSegment(s).startsWith('RESULT'));
  assert.equal(classifyStatus(s).chip, 'NOT_SHOWN');
});
t('refs: looks, docs, backticked slugs', () => {
  const r = refsOf('look 837; looks 709/710 and 711, `docs/X_PREREG.md` docs/HTF_VAULT_TEST_PREREG_20261204.md claim `htf_vault_test_20261204`');
  assert.deepEqual(r.looks, [709, 710, 711, 837]);
  assert.ok(r.docs.includes('docs/HTF_VAULT_TEST_PREREG_20261204.md'));
  assert.ok(r.slugs.includes('htf_vault_test_20261204'));
});
t('user quote and instruments', () => {
  assert.equal(userQuote("GRIND UP (user 2026-11-30: 'up moves grind with defended pullbacks')"), 'up moves grind with defended pullbacks');
  assert.deepEqual(instrumentsOf('NQ and MES, not NQZ6'), ['NQ', 'ES']);
});
t('parseRegister default unchanged; withSuffix adds lettered rows', () => {
  const md = '| 9 | a | b | c | d | e | OPEN |\n| 9a | x | b | c | d | e | WATCHING |\n| 10 | y | b | c | d | e | PARKED |';
  assert.deepEqual(parseRegister(md).map((r) => r.row), [9, 10]);
  assert.deepEqual(parseRegister(md, { withSuffix: true }).map((r) => r.id), ['9', '9a', '10']);
});
t('blind registry: sim forward, ODTE, queue blind slot, unknown forward key stays blind, read-done key leaves', () => {
  const reg = buildBlindRegistry({
    simForward: [['IB_HIGH_FADE_SHORT', { addedDate: '2026-11-12', readAt: 60 }]],
    queue: { default_slots: { B6: { params: {} }, B7: { slot_start_date: '2026-12-07', params: { blind_until: { key: 'swing10Tag', field: 'days', min: 40 } } } } },
    fsc: { swing10Tag: { since: '2026-11-16' }, brandNewStream: { since: '2026-12-04' }, coreFadeTargets: { since: '2026-11-16' } },
  });
  const keys = reg.map((s) => s.key);
  assert.ok(keys.includes('sim_forward:IB_HIGH_FADE_SHORT') && keys.includes('odte:LONG') && keys.includes('tournament:B7'));
  assert.ok(!keys.includes('tournament:B6'));
  assert.ok(keys.includes('fsc:brandNewStream'));
  assert.ok(!keys.includes('fsc:coreFadeTargets'));
  assert.equal(reg.find((s) => s.key === 'tournament:B7').since, '2026-12-07');
});
t('catalog rows: sorted, override wins, blind forward claim hidden, historical claim kept', () => {
  const reg = parseRegister([
    '| 20 | Late row | ev | s | n | r | WATCHING look 55 `fwd_claim_x` `hist_claim_y` |',
    '| 3 | Early row | ev | s | n | r | NOT SHOWN |',
  ].join('\n'), { withSuffix: true });
  const claims = new Map([
    ['fwd_claim_x', { sample_size: 30, ev_per_trade: 12.5, notes: { claim_text: 'forward read: +12.5/trade', source_date: '2026-12-01' } }],
    ['hist_claim_y', { sample_size: 400, ev_per_trade: 3.1, notes: { claim_text: 'sealed window pass', source_date: '2026-12-01' } }],
  ]);
  const blindMap = blindRows([{ key: 'k', label: 'L', rows: [20], since: '2026-11-16' }]);
  const rows = buildRows(reg, { overrides: { 3: { chip: 'PARKED', why: 'test' } }, blindMap, claimsBySlug: claims, looksById: new Map([[55, { id: 55, claim_slug: null }]]) });
  assert.deepEqual(rows.map((r) => r.id), ['3', '20']);
  assert.equal(rows[0].chip, 'PARKED');
  const fwd = rows[1].claims.find((c) => c.slug === 'fwd_claim_x');
  const hist = rows[1].claims.find((c) => c.slug === 'hist_claim_y');
  assert.ok(fwd.hidden && fwd.n == null && fwd.evPerTrade == null && !fwd.text.includes('12.5'));
  assert.ok(!hist.hidden && hist.n === 400);
  assert.equal(rows[1].blind.length, 1);
  assert.equal(rows[1].looks.length, 1);
});
console.log(`all ${n} passed`);
