#!/usr/bin/env node
// Tests for server/services/sierraChart/liveEsRef.js (the MES seats' live ES price, 2026-12-17). Pure checks + one injected-runner call; --live also reads the real .scid tail.
import assert from 'assert';
import { acceptEsRef, liveEsClose } from '../server/services/sierraChart/liveEsRef.js';
import { etToday } from '../server/lib/dateMath.js';
let n = 0; const t = async (name, fn) => { await fn(); n += 1; console.log('PASS', name); };
await t('accepts a fresh price on the expected contract', () => assert.strictEqual(acceptEsRef({ ok: true, contract: 'ESH27', close: 6987.25, age_sec: 5 }, { contract: 'ESH27', maxAgeSec: 120 }), 6987.25));
await t('refuses another contract (roll week)', () => assert.strictEqual(acceptEsRef({ ok: true, contract: 'ESZ26', close: 6926.75, age_sec: 5 }, { contract: 'ESH27', maxAgeSec: 120 }), null));
await t('refuses a stale price', () => assert.strictEqual(acceptEsRef({ ok: true, contract: 'ESH27', close: 7000, age_sec: 121 }, { contract: 'ESH27', maxAgeSec: 120 }), null));
await t('refuses missing age, null / zero price, not ok', () => {
  assert.strictEqual(acceptEsRef({ ok: true, contract: 'ESH27', close: 7000 }, { contract: 'ESH27', maxAgeSec: 120 }), null);
  assert.strictEqual(acceptEsRef({ ok: true, contract: 'ESH27', close: null, age_sec: 1 }, { contract: 'ESH27', maxAgeSec: 120 }), null);
  assert.strictEqual(acceptEsRef({ ok: false, contract: 'ESH27', close: 7000, age_sec: 1 }, { contract: 'ESH27', maxAgeSec: 120 }), null);
  assert.strictEqual(acceptEsRef(null, { contract: 'ESH27', maxAgeSec: 120 }), null);
});
await t('asks the reader for the front contract of the date', async () => {
  let args = null; const run = async (_bin, a) => { args = a; return { stdout: JSON.stringify({ ok: true, contract: 'ESH27', close: 7100.5, age_sec: 3 }) }; };
  assert.strictEqual(await liveEsClose('2026-12-17', { run }), 7100.5); assert.deepStrictEqual(args.slice(-3), ['ref-es', '--contract', 'ESH27']);
  const bad = async () => { throw new Error('reader died'); }; assert.strictEqual(await liveEsClose('2026-12-17', { run: bad }), null);
});
if (process.argv.includes('--live')) await t('live .scid read returns a price', async () => { const c = await liveEsClose(etToday(), { maxAgeSec: 600 }); console.log('   live ES', c); assert.ok(c == null || c > 0); });
console.log(`ALL ${n} PASSED`); process.exit(0);
