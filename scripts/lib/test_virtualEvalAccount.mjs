// Unit tests for scripts/lib/virtualEvalAccount.mjs (synthetic trades only). Run: node scripts/lib/test_virtualEvalAccount.mjs
import assert from 'node:assert/strict';
import { walkAccount, tradeDollars } from './virtualEvalAccount.mjs';
assert.equal(tradeDollars('BUY', 28288.5, 28235), -109);          // 2026-11-12 first F26 trade: -53.5 pt x 2 - 2
assert.equal(tradeDollars('SELL', 100, 90), 18);
let w = walkAccount([{ d: '1', net: 3000 }]); assert.equal(w.attempts[0].result, 'PASS'); assert.equal(w.open.trades, 0);
w = walkAccount([{ d: '1', net: 500 }, { d: '1', net: -2600 }]); assert.equal(w.attempts[0].result, 'BUST', 'intraday: floor -2000 fixed during day 1');
w = walkAccount([{ d: '1', net: 500 }, { d: '1', net: -2400 }]); assert.equal(w.attempts.length, 0); assert.equal(w.open.balance, -1900); assert.equal(w.open.floor, -2000);
w = walkAccount([{ d: '1', net: 1000 }, { d: '2', net: -2999 }]); assert.equal(w.attempts[0].result, 'BUST', 'floor trailed to -1000 after day 1 closed at +1000');
w = walkAccount([{ d: '1', net: 1000 }, { d: '1', net: -2999 }]); assert.equal(w.attempts.length, 0, 'same day: the floor has not moved yet');
w = walkAccount([{ d: '1', net: 3000 }, { d: '1', net: -100 }, { d: '2', net: 50 }]); assert.equal(w.open.episode, 2); assert.equal(w.open.balance, -50); assert.equal(w.open.trades, 2);
console.log('virtualEvalAccount: all tests pass'); process.exit(0);
