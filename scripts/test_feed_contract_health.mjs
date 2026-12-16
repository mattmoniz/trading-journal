#!/usr/bin/env node
// Safety net for the "bar feed contract = order contract" alarm (server/services/feedContractHealth.js). READ-ONLY: the unit checks use a fake `q`; the live part is SELECT only.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { contractCode, classifyFeedContract, getFeedContractHealth, readNewestScidContract, nextOrderFlip, classifyRollReadiness, getRollReadiness, entryContractGate, pickServedBar, withVolumeCheck } from '../server/services/feedContractHealth.js';
let fails = 0;
const check = (name, ok, extra = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ` ${extra}`}`); if (!ok) fails++; };
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

for (const [s, m, y] of [['NQZ26', 'Z', '6'], ['ESZ26', 'Z', '6'], ['MNQH7', 'H', '7'], ['MNQH27', 'H', '7'], ['MESH7', 'H', '7'], ['MNQH7.CME', 'H', '7']])
  check(`contractCode ${s}`, eq(contractCode(s), { month: m, year1: y }), JSON.stringify(contractCode(s)));
for (const g of ['', null, undefined, 'garbage', 'NQ', 'NQA26', '26', 'NQZ'])
  check(`contractCode garbage ${JSON.stringify(g)} -> null`, contractCode(g) === null);

const c = (o) => classifyFeedContract({ root: 'NQ', barAgeMin: 1, ...o });
let r = c({ barContract: 'NQH27', orderSymbol: 'MNQH7.CME' });
check('equal, 1-digit order year', r.status === 'ok' && r.detail.includes('NQH27') && r.detail.includes('MNQH7'), r.detail);
r = c({ barContract: 'NQH27', orderSymbol: 'MNQH27.CME' });
check('equal, 2-digit order year', r.status === 'ok', r.detail);
r = c({ barContract: 'NQZ26', orderSymbol: 'MNQH7.CME' });
check('Dec bars vs Mar order = bad, both named', r.status === 'bad' && r.detail.includes('NQZ26') && r.detail.includes('MNQH7'), r.detail);
r = c({ barContract: 'NQZ26', orderSymbol: 'MNQH27.CME' });
check('Dec bars vs Mar order (2-digit) = bad', r.status === 'bad', r.detail);
r = c({ barContract: 'NQZ26', barAgeMin: 45, orderSymbol: 'MNQH7.CME' });
check('stale bars = not an alarm', r.status === 'idle', r.status);
r = c({ barContract: null, barAgeMin: null, orderSymbol: 'MNQH7.CME' });
check('missing bars = not an alarm', r.status === 'idle', r.status);
r = c({ barContract: 'NQ??', orderSymbol: 'MNQH7.CME' });
check('unparseable bar contract = warn naming it', r.status === 'warn' && r.detail.includes('NQ??'), r.detail);
r = c({ barContract: 'NQH27', orderSymbol: 'weird' });
check('unparseable order symbol = warn naming it', r.status === 'warn' && r.detail.includes('weird'), r.detail);
r = classifyFeedContract({ root: 'ES', barContract: 'ESZ26', barAgeMin: 0.5, orderSymbol: 'MESH7.CME' });
check('ES / MES pair mismatch = bad', r.status === 'bad' && r.detail.includes('ESZ26') && r.detail.includes('MESH7'), r.detail);
r = classifyFeedContract({ root: 'ES', barContract: 'ESH27', barAgeMin: 0.5, orderSymbol: 'MESH7.CME' });
check('ES / MES pair match = ok', r.status === 'ok', r.detail);

// getFeedContractHealth with a fake q. 2026-12-14 is inside the roll window, so the order contracts are H7.
const fake = (rows) => async () => ({ rows });
let h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }, { symbol: 'ES', contract: 'ESH27', age_min: 0.4 }]), nowDateStr: '2026-12-14' });
check('fake q match: ok', h.status === 'ok' && h.NQ.status === 'ok' && h.ES.status === 'ok', JSON.stringify(h));
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQZ26', age_min: 0.4 }, { symbol: 'ES', contract: 'ESH27', age_min: 0.4 }]), nowDateStr: '2026-12-14' });
check('fake q mismatch: bad overall, NQ bad, ES ok', h.status === 'bad' && h.NQ.status === 'bad' && h.ES.status === 'ok', JSON.stringify(h));
h = await getFeedContractHealth({ q: fake([]), nowDateStr: '2026-12-14' });
check('fake q no rows: idle, not an alarm', h.status === 'idle', JSON.stringify(h));
let threw = false;
try { await getFeedContractHealth({ q: async () => { throw new Error('boom'); }, nowDateStr: '2026-12-14' }); } catch (e) { threw = e.message === 'boom'; }
check('fake q throws: error propagates to the caller (detectorHealth isolates it)', threw);

// Tick-file fallback (the S&P half: price_bars holds NQ only). A scratch folder with made-up file names and set mtimes; nothing real is read.
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'feedcontract-'));
const now = Date.now();
const mk = (name, ageMin) => { const p = path.join(tmp, name); fs.writeFileSync(p, ''); const t = new Date(now - ageMin * 60000); fs.utimesSync(p, t, t); };
mk('ESZ26.scid', 1); mk('ESH27.scid', 15000); mk('ESH17.scid', 20000); mk('ESZ26.scid.bak', 0); mk('MESZ26.scid', 0); mk('NQZ26.scid', 0.5);
let sc = await readNewestScidContract('ES', tmp, now);
check('tick file: newest-written ES file wins, look-alikes ignored', sc && sc.contract === 'ESZ26' && sc.source === 'scid' && Math.abs(sc.ageMin - 1) < 0.1, JSON.stringify(sc));
check('tick file: missing folder -> null', (await readNewestScidContract('ES', path.join(tmp, 'nope'), now)) === null);
check('tick file: no folder configured -> null', (await readNewestScidContract('ES', '', now)) === null);
check('tick file: no file of that root -> null', (await readNewestScidContract('RTY', tmp, now)) === null);
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }]), nowDateStr: '2026-12-14', scidDir: tmp });
check('no ES bars + December ES tick file being written: ES bad, NQ ok, overall bad', h.status === 'bad' && h.ES.status === 'bad' && h.NQ.status === 'ok' && h.ES.detail.includes('ESZ26'), JSON.stringify(h));
mk('ESH27.scid', 0.2);
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }]), nowDateStr: '2026-12-14', scidDir: tmp });
check('after the roll (March ES tick file newest): ES ok', h.ES.status === 'ok' && h.status === 'ok', JSON.stringify(h));
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }, { symbol: 'ES', contract: 'ESH27', age_min: 0.4 }]), nowDateStr: '2026-12-14', scidDir: path.join(tmp, 'nope') });
check('stored ES bars win over the tick file (no fallback read)', h.ES.status === 'ok', JSON.stringify(h));
// Both contracts' files being written (charts for both open during a roll): the ORDER contract's own fresh file wins, so the check does not flip at random.
mk('ESZ26.scid', 0.05); mk('ESH27.scid', 0.3);
sc = await readNewestScidContract('ES', tmp, now);
check('tick file, both written, no preference: newest wins (December)', sc.contract === 'ESZ26', JSON.stringify(sc));
sc = await readNewestScidContract('ES', tmp, now, 'MESH27.CME');
check('tick file, both written, order contract preferred: its own fresh file wins (March)', sc.contract === 'ESH27' && Math.abs(sc.ageMin - 0.3) < 0.1, JSON.stringify(sc));
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }]), nowDateStr: '2026-12-14', scidDir: tmp });
check('both ES files written: ES ok (the order contract is being fed), not bad', h.ES.status === 'ok' && h.status === 'ok', JSON.stringify(h));
mk('ESH27.scid', 30);
sc = await readNewestScidContract('ES', tmp, now, 'MESH27.CME');
check('tick file: a STALE order-contract file is not preferred (newest-written wins: December)', sc.contract === 'ESZ26', JSON.stringify(sc));
h = await getFeedContractHealth({ q: fake([{ symbol: 'NQ', contract: 'NQH27', age_min: 0.4 }]), nowDateStr: '2026-12-14', scidDir: tmp });
check('March ES file stale, December being written: ES bad again', h.ES.status === 'bad', JSON.stringify(h));
mk('ESH17.scid', 0.01); mk('ESH27.scid', 30);
sc = await readNewestScidContract('ES', tmp, now, 'MESH27.CME');
check('tick file: a same-letter same-last-digit file (ESH17) can only win by being the one written now (known 1-digit-year collision, cv-133)', sc.contract === 'ESH17', JSON.stringify(sc));
fs.rmSync(tmp, { recursive: true, force: true });

// Roll readiness (2026-12-14). The order flips match the resolver (Monday of expiry week since the 2026-12-14 volume rule): Dec 2026 Monday 12-14, then 2027 Mar 15 / Jun 14 / Sep 13 / Dec 13.
for (const [t, d, f, to] of [['2026-12-01', '2026-12-14', 'Z26', 'H27'], ['2026-12-14', '2027-03-15', 'H27', 'M27'], ['2027-03-14', '2027-03-15', 'H27', 'M27'],
  ['2027-03-15', '2027-06-14', 'M27', 'U27'], ['2027-07-01', '2027-09-13', 'U27', 'Z27'], ['2027-10-01', '2027-12-13', 'Z27', 'H28']]) {
  const fl = nextOrderFlip(t);
  check(`nextOrderFlip ${t} -> ${d} ${f}->${to}`, fl && fl.date === d && fl.fromCode === f && fl.toCode === to, JSON.stringify(fl));
}
const FL = { date: '2027-03-15', fromCode: 'H27', toCode: 'M27' };
r = classifyRollReadiness({ today: '2027-02-20', flip: FL, scidAgeMin: {} });
check('roll far away = ok, names the date', r.status === 'ok' && r.detail.includes('2027-03-15'), r.detail);
r = classifyRollReadiness({ today: '2027-03-09', flip: FL, scidAgeMin: { NQ: null, ES: 3 } });
check('6 days out, NQ not recorded = warn naming NQM27', r.status === 'warn' && r.missing.join() === 'NQM27' && r.detail.includes('NOT recording'), r.detail);
r = classifyRollReadiness({ today: '2027-03-13', flip: FL, scidAgeMin: { NQ: null, ES: null } });
check('2 days out (Saturday), nothing recorded = bad', r.status === 'bad' && r.missing.length === 2, r.detail);
r = classifyRollReadiness({ today: '2027-03-13', flip: FL, scidAgeMin: { NQ: 9 * 1440, ES: 2 } });
check('a stale (9-day-old) next file counts as not recording', r.status === 'bad' && r.missing.join() === 'NQM27', r.detail);
r = classifyRollReadiness({ today: '2027-03-12', flip: FL, scidAgeMin: { NQ: 2, ES: 2 } });
check('recorded = warn reminder naming the weekend and Sunday open', r.status === 'warn' && r.missing.length === 0 && r.detail.includes('2027-03-14') && r.detail.includes('weekend'), r.detail);
r = classifyRollReadiness({ today: '2027-03-12', flip: null });
check('no flip = warn, never silent ok', r.status === 'warn', r.detail);
// Replay of December 2026: the March files were not being written into (NQH27.scid last written 12-03) -> yellow from Mon 12-07, red from Fri 12-12 (2 days before the Monday switch).
r = classifyRollReadiness({ today: '2026-12-08', flip: nextOrderFlip('2026-12-08'), scidAgeMin: { NQ: 5 * 1440, ES: null } });
check('Dec 2026 replay: 12-08 = warn naming both files', r.status === 'warn' && r.missing.length === 2, r.detail);
r = classifyRollReadiness({ today: '2026-12-12', flip: nextOrderFlip('2026-12-12'), scidAgeMin: { NQ: 9 * 1440, ES: null } });
check('Dec 2026 replay: 12-12 = bad', r.status === 'bad', r.detail);
const tmp2 = fs.mkdtempSync(path.join(os.tmpdir(), 'rollready-'));
fs.writeFileSync(path.join(tmp2, 'NQM27.scid'), 'x'); fs.writeFileSync(path.join(tmp2, 'ESM27.scid'), 'x');
r = await getRollReadiness({ nowDateStr: '2027-03-12', scidDir: tmp2 });
check('getRollReadiness reads the next files from a folder', r.status === 'warn' && r.missing.length === 0, r.detail);
r = await getRollReadiness({ nowDateStr: '2027-03-12', scidDir: path.join(tmp2, 'none') });
check('getRollReadiness, folder without the files = warn/bad naming both', ['warn', 'bad'].includes(r.status) && r.missing.length === 2, r.detail);
fs.rmSync(tmp2, { recursive: true, force: true });
console.log('LIVE getRollReadiness():', JSON.stringify(await getRollReadiness()));

// Nightly roll-volume check folded into rollReady.
const RR = { status: 'ok', detail: 'next roll' };
let wv = withVolumeCheck(RR, { rolls: [{ pair: 'A>B', crossed_before_switch: false }], mtimeMs: Date.now() });
check('volume crossed on/after the switch: stays ok', wv.status === 'ok', JSON.stringify(wv));
wv = withVolumeCheck(RR, { rolls: [{ pair: 'A>B', vol_cross: '2027-03-12', switch_monday: '2027-03-15', crossed_before_switch: true }], mtimeMs: Date.now() });
check('a roll crossed before the switch Monday: warn naming it', wv.status === 'warn' && wv.detail.includes('A>B'), JSON.stringify(wv));
wv = withVolumeCheck({ status: 'bad', detail: 'x' }, { rolls: [{ crossed_before_switch: true, pair: 'A>B' }], mtimeMs: Date.now() });
check('never softens a red item', wv.status === 'bad', JSON.stringify(wv));
check('missing file: warn', withVolumeCheck(RR, null).status === 'warn');
check('stale file: warn', withVolumeCheck(RR, { rolls: [], mtimeMs: Date.now() - 6 * 86400000 }).status === 'warn');

// Served-contract pick (review fixes 2026-12-14): the calendar's contract counts; if it has no fresh bar it is reported stale, never swapped.
const R2 = [{ contract: 'NQH27', age_min: 0.5 }, { contract: 'NQZ26', age_min: 0.7 }];
let pk = pickServedBar(R2, { calendarContract: 'NQZ26' });
check('both fresh: the SERVED (old) contract counts, not the newest', pk.contract === 'NQZ26' && pk.served, JSON.stringify(pk));
pk = pickServedBar([...R2].reverse(), { calendarContract: 'NQZ26' });
check('... in either row order', pk.contract === 'NQZ26', JSON.stringify(pk));
pk = pickServedBar([{ contract: 'NQH27', age_min: 0.5 }], { calendarContract: 'NQZ26' });
check('calendar names a contract with no fresh bar: reported stale (idle), not swapped for the fresh one', pk.contract === 'NQZ26' && pk.ageMin === null && pk.staleServed, JSON.stringify(pk));
check('... which the gate treats as idle (no block, no false pass)', classifyFeedContract({ root: 'NQ', barContract: pk.contract, barAgeMin: pk.ageMin, orderSymbol: 'MNQH7.CME' }).status === 'idle');
pk = pickServedBar([{ contract: 'NQZ26', age_min: 0.4 }, { contract: 'NQH27', age_min: 0.6 }], { preferContract: 'MNQH7.CME' });
check('no calendar row: the order contract wins when fresh (no name-sort tiebreak)', pk.contract === 'NQH27' && !pk.served, JSON.stringify(pk));
pk = pickServedBar([{ contract: 'NQZ26', age_min: 3 }, { contract: 'NQH27', age_min: 1 }]);
check('no calendar row, no preference: the freshest', pk.contract === 'NQH27', JSON.stringify(pk));
check('no rows, no calendar: null', pickServedBar([]) === null);

// Entry block on a confirmed mismatch (2026-12-14). readFn injected: no DB, no cache.
const bars = (nq, es) => async () => ({ NQ: nq, ES: es });
let g = await entryContractGate('MNQH7.CME', { readFn: bars({ contract: 'NQZ26', ageMin: 1 }, null) });
check('gate: fresh December bars vs March MNQ order = BLOCKED, reason names both', g.blocked && g.reason.startsWith('GUARD_CONTRACT_MISMATCH') && g.reason.includes('NQZ26') && g.reason.includes('MNQH7'), JSON.stringify(g));
g = await entryContractGate('MNQH7.CME', { readFn: bars({ contract: 'NQH27', ageMin: 1 }, null) });
check('gate: same contract = allowed', !g.blocked, JSON.stringify(g));
g = await entryContractGate('MNQH7.CME', { readFn: bars({ contract: 'NQZ26', ageMin: 45 }, null) });
check('gate: stale bars = allowed (the feed gate owns staleness)', !g.blocked, JSON.stringify(g));
g = await entryContractGate('MNQH7.CME', { readFn: bars(null, null) });
check('gate: no bars = allowed', !g.blocked, JSON.stringify(g));
g = await entryContractGate('MESH7.CME', { readFn: bars({ contract: 'NQZ26', ageMin: 1 }, { contract: 'ESZ26', ageMin: 2 }) });
check('gate: MES order judged on ES bars only (ES December = blocked)', g.blocked && g.reason.includes('ESZ26'), JSON.stringify(g));
g = await entryContractGate('MESH7.CME', { readFn: bars({ contract: 'NQZ26', ageMin: 1 }, { contract: 'ESH27', ageMin: 2 }) });
check('gate: MES order with ES on March = allowed even if NQ mismatched', !g.blocked, JSON.stringify(g));
g = await entryContractGate('MGCG7.COMEX', { readFn: bars({ contract: 'NQZ26', ageMin: 1 }, null) });
check('gate: gold is not judged by this gate', !g.blocked, JSON.stringify(g));
g = await entryContractGate('MNQH7.CME', { readFn: async () => { throw new Error('boom'); } });
check('gate: a failed read does NOT block (logged), returns the error', !g.blocked && g.error === 'boom', JSON.stringify(g));
g = await entryContractGate('MNQH7.CME', { readFn: bars({ contract: 'NQ??', ageMin: 1 }, null) });
check('gate: unreadable bar contract = allowed (health item shows WARN)', !g.blocked, JSON.stringify(g));
console.log('LIVE entryContractGate(MNQ session):', JSON.stringify(await entryContractGate((await import('../server/services/sierraChart/contractSymbol.js')).liveQuarterlyOrderSymbols().mnq)));

// Live, SELECT only.
const live = await getFeedContractHealth();
console.log('LIVE getFeedContractHealth():', JSON.stringify(live, null, 1));
check('live call returns a status', ['ok', 'idle', 'warn', 'bad'].includes(live.status));

// Wiring: real import + one call.
const dh = await import('../server/services/detectorHealth.js');
const hv = await dh.getDetectorHealth();
const item = hv.items.find((i) => i.key === 'feedContract');
console.log('detectorHealth feedContract item:', JSON.stringify(item, null, 1));
check('detectorHealth carries the feedContract item', !!item && ['OK', 'WARN', 'DOWN', 'IDLE'].includes(item.state));
const ri = hv.items.find((i) => i.key === 'rollReady');
console.log('detectorHealth rollReady item:', JSON.stringify(ri));
check('detectorHealth carries the rollReady item', !!ri && ['OK', 'WARN', 'DOWN'].includes(ri.state));
console.log(fails ? `${fails} FAILED` : 'ALL PASSED');
process.exit(fails ? 1 : 0);
