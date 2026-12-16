// Gold on Sim1, step 1 (2026-12-13, docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md 5a): the one "which instrument is this?" lookup.
// No DB, no server. Run: node scripts/test_instrument_roots.mjs
// Contract: every MNQ and MES answer equals the OLD binary answer exactly; MGC (micro gold, $10/pt, 0.10 tick) and MCL (micro crude, $100/pt, 0.01 tick, 2026-12-14) come out right.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const imp = (p) => import(path.join(REPO, p));
const inst = await imp('server/config/instruments.js');
const st = await imp('server/config/setupTypes.js');
const pm = await imp('server/services/sierraChart/priceMultiplier.js');

// cv-095: ESLint misses a missing export, so load every new name for real.
for (const n of ['INSTRUMENTS', 'LIVE_INSTRUMENT', 'rootOfSymbol', 'tickFor', 'instrumentForSymbol', 'instrumentForSetupType', 'symbolIsRootSql', 'sameRootAsSymbolSql']) assert.ok(inst[n] !== undefined, `instruments.js exports ${n}`);
for (const n of ['GOLD_MONTH_PREFIX', 'isGoldMonthType', 'rootOfSetupType', 'isMesSetupType']) assert.ok(st[n] !== undefined, `setupTypes.js exports ${n}`);
assert.equal(typeof pm.toTickPrice, 'function');
// every consumer file must load (a bad import name fails here, not at the next restart)
for (const f of ['server/services/strategyOrderCore.js', 'server/services/odteOrbOrders.js', 'server/services/acdRiskGates.js', 'server/services/earlyCloseFlatten.js',
  'server/services/sierraChart/reconciliation.js', 'server/services/sierraChart/fillPriceRepair.js', 'server/services/sierraChart/dllGate.js',
  'server/services/sierraChart/contractSymbol.js', 'server/services/sierraChart/brokerPnlResolver.js', 'server/services/sierraChart/sim1SwitchGate.js']) {
  await imp(f).catch((e) => assert.fail(`${f} failed to import: ${e.message}`));
}

// ---- OLD binary answers, copied verbatim from the code before this change ----
const oldIsMesSymbol = (s) => typeof s === 'string' && s.startsWith('MES');
const oldDppForSymbol = (s) => (oldIsMesSymbol(s) ? 5 : 2);
const oldIsMesSetup = (t) => typeof t === 'string' && (t.startsWith('VOL_CONTROL_CLOSE_MES_') || t.startsWith('OOB_ORB_MES_'));
const oldDppForSetup = (t) => (oldIsMesSetup(t) ? 5 : 2);

// ---- symbols ----
const SYMBOLS = ['MNQZ6', 'MNQH27', 'MESH27', 'MESZ6', 'MGCG27', 'MGCG27.COMEX', 'MCLG27', 'MCLG7.NYMEX', 'MCLF27.NYMEX', 'MNQH7.CME', 'MNQZ26.CME', 'MESZ26.CME', 'NQZ6', 'HARNESS', '', null, undefined, 42];
const expectRoot = { MNQZ6: 'MNQ', MNQH27: 'MNQ', MESH27: 'MES', MESZ6: 'MES', MGCG27: 'MGC', 'MGCG27.COMEX': 'MGC', 'MCLG27': 'MCL', 'MCLG7.NYMEX': 'MCL', 'MCLF27.NYMEX': 'MCL', 'MNQH7.CME': 'MNQ' };
for (const [s, r] of Object.entries(expectRoot)) assert.equal(inst.rootOfSymbol(s), r, `rootOfSymbol(${s})`);
for (const s of SYMBOLS) {
  const r = inst.rootOfSymbol(s);
  if (r !== 'MGC' && r !== 'MCL') {   // MNQ / MES: identical to the old binary answer
    assert.equal(r === 'MES', oldIsMesSymbol(s), `MES-ness of ${s} unchanged`);
    assert.equal(inst.instrumentForSymbol(s).dollarsPerPoint, oldDppForSymbol(s), `$/pt of ${s} unchanged`);
    assert.equal(inst.instrumentForSymbol(s), oldIsMesSymbol(s) ? inst.INSTRUMENTS.MES : inst.LIVE_INSTRUMENT, `instrument object of ${s} unchanged`);
  }
}
assert.equal(inst.instrumentForSymbol('MGCG27.COMEX').dollarsPerPoint, 10);
assert.equal(inst.instrumentForSymbol('MGCG27').commissionPerRoundTrip, 2);
assert.equal(inst.instrumentForSymbol('MCLF27.NYMEX').dollarsPerPoint, 100); assert.equal(inst.instrumentForSymbol('MCLG27').tick, 0.01); assert.equal(inst.instrumentForSymbol('MCLG27').commissionPerRoundTrip, 1, 'MCL: 2 x the 0.50 spec fee per side (contract_specs.json), commission only');
assert.equal(inst.rootOfSymbol(null), 'MNQ', 'no symbol keeps the MNQ default');

// ---- ticks ----
assert.equal(inst.tickFor('MNQZ6'), 0.25);
assert.equal(inst.tickFor('MESH27'), 0.25);
assert.equal(inst.tickFor('MGCG27'), 0.10);
assert.equal(inst.tickFor('MGC'), 0.10);
assert.equal(inst.tickFor('MCLF27.NYMEX'), 0.01); assert.equal(inst.tickFor('MCL'), 0.01); assert.equal(inst.tickFor('CL'), 0.25, 'CL itself is not a traded root here: the NQ default, never silently MCL');
assert.equal(inst.tickFor('MNQ'), 0.25);
assert.equal(inst.tickFor('NQ'), 0.25);
assert.equal(inst.tickFor(null), 0.25, 'no symbol = MNQ tick, the old default');
assert.equal(inst.INSTRUMENTS.MNQ.tick, 0.25); assert.equal(inst.INSTRUMENTS.MES.tick, 0.25); assert.equal(inst.INSTRUMENTS.MGC.tick, 0.10);
assert.equal(pm.toTickPrice(78.135, inst.tickFor('MCLG27')), 78.14); assert.equal(pm.toTickPrice(78.13, inst.tickFor('MCLG27')), 78.13, 'an MCL price at tick 0.01 is never rounded to 0.25'); assert.notEqual(pm.toTickPrice(78.13, inst.tickFor('MCLG27')), 78.25);
assert.equal(pm.toTickPrice(2700.13, inst.tickFor('MGCG27')), 2700.1);
assert.equal(pm.toTickPrice(2700.17, inst.tickFor('MGCG27')), 2700.2);
for (const v of [2700.1, 2700.2, 2700.3, 2700.4, 2700.5, 2700.6, 2700.7, 2700.8, 2700.9]) assert.equal(pm.toTickPrice(v, 0.10), v, `an exact gold tick ${v} survives`);
// MNQ / MES rounding is bit-for-bit what it was (a multiple of 0.25 is exact in binary)
let diff = 0, x = 12345.6789;
for (let i = 0; i < 200000; i++) { x = (x * 1103515245 + 12345) % 40000.123; const old = Math.round(x / 0.25) * 0.25; if (pm.toTickPrice(x) !== old || pm.toTickPrice(x, inst.tickFor('MNQZ6')) !== old || pm.toTickPrice(x, inst.tickFor('MESH27')) !== old) diff++; }
assert.equal(diff, 0, 'toTickPrice for the 0.25 tick is unchanged');
assert.equal(pm.toTickPrice(NaN), null);

// ---- setup types: every prefix constant and every literal setup-type name in setupTypes.js ----
const src = fs.readFileSync(path.join(REPO, 'server/config/setupTypes.js'), 'utf8');
const names = new Set(src.match(/'[A-Z][A-Z0-9_]{3,}'/g).map((q) => q.slice(1, -1)));
for (const v of Object.values(st)) if (typeof v === 'string' && /^[A-Z0-9_]+$/.test(v)) names.add(v);
const prefixes = [...names].filter((n) => n.endsWith('_'));
const types = new Set([...names]);
for (const p of prefixes) for (const sfx of ['LONG', 'SHORT']) types.add(p + sfx);
for (const n of [...names]) if (!n.endsWith('_')) { types.add(`${n}_LONG`); types.add(`${n}_SHORT`); }
for (const t of ['VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT', 'VOL_CONTROL_CLOSE_LONG', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT', 'OOB_ORB_LONG', 'OOB_ORB_SHORT', 'GOLD_MONTH_LONG', 'GOLD_MONTH_SHORT', 'IB_HIGH_FADE_SHORT']) types.add(t);
assert.ok(types.size > 150, `swept a real population of setup types (${types.size})`);
let mes = 0, mgc = 0, mcl = 0;
for (const t of types) {
  const r = st.rootOfSetupType(t);
  if (t.startsWith('GOLD_MONTH_') || t.startsWith('GOLD_AUCTION_')) { assert.equal(r, 'MGC', t); mgc++; continue; }
  if (t.startsWith('CRUDE_API_')) { assert.equal(r, 'MCL', t); assert.equal(inst.instrumentForSetupType(t).dollarsPerPoint, 100, t); mcl++; continue; }
  if (t.startsWith('PAYROLLS_AM_')) {   // 2026-12-15 (register row 593): the payrolls-morning trial trades MNQ / MES / M2K by the type's own segment
    const want = t.startsWith('PAYROLLS_AM_M2K_') ? 'M2K' : t.startsWith('PAYROLLS_AM_MES_') ? 'MES' : 'MNQ';
    assert.equal(r, want, t); assert.equal(inst.instrumentForSetupType(t).dollarsPerPoint, { M2K: 5, MES: 5, MNQ: 2 }[want], t); if (want === 'MES') mes++; continue;
  }
  if (t.startsWith('RETAIL_EVE_')) {   // 2026-12-15 (register row 598): the retail-sales eve trial trades MES / MNQ by the type's own segment (RETAIL_EVE_MES_ vs RETAIL_EVE_NQ_)
    const want = t.startsWith('RETAIL_EVE_MES_') ? 'MES' : 'MNQ';
    assert.equal(r, want, t); assert.equal(inst.instrumentForSetupType(t).dollarsPerPoint, { MES: 5, MNQ: 2 }[want], t); assert.equal(st.isMesSetupType(t), want === 'MES', t); if (want === 'MES') mes++; continue;
  }
  assert.equal(r === 'MES', oldIsMesSetup(t), `MES-ness of ${t} unchanged`);
  assert.equal(r === 'MES', st.isMesSetupType(t), `isMesSetupType agrees with the root for ${t}`);
  assert.equal(inst.instrumentForSetupType(t).dollarsPerPoint, oldDppForSetup(t), `$/pt of ${t} unchanged`);
  assert.equal(inst.instrumentForSetupType(t), oldIsMesSetup(t) ? inst.INSTRUMENTS.MES : inst.LIVE_INSTRUMENT, `instrument object of ${t}`);
  if (r === 'MES') mes++;
}
assert.ok(mes >= 4 && mgc >= 2 && mcl >= 2, 'MES, MGC and MCL types were actually exercised');
for (const bad of [null, undefined, '', 7]) { assert.equal(st.rootOfSetupType(bad), 'MNQ'); assert.equal(inst.instrumentForSetupType(bad), inst.LIVE_INSTRUMENT); }
assert.equal(inst.instrumentForSetupType('GOLD_MONTH_SHORT').dollarsPerPoint, 10);
assert.equal(st.GOLD_MONTH_PREFIX, 'GOLD_MONTH_');
assert.ok(st.isGoldMonthType('GOLD_MONTH_LONG') && !st.isGoldMonthType('GOLD_LONG') && !st.isGoldMonthType(null));
assert.ok(st.isMesSetupType('OOB_ORB_MES_LONG') && st.isMesSetupType('VOL_CONTROL_CLOSE_MES_SHORT') && !st.isMesSetupType('GOLD_MONTH_LONG'), 'isMesSetupType is unchanged and does not claim gold');

// ---- SQL predicates ----
assert.equal(inst.symbolIsRootSql('MES'), "symbol LIKE 'MES%'");
assert.equal(inst.symbolIsRootSql('MGC', 'x.symbol'), "x.symbol LIKE 'MGC%'");
assert.equal(inst.symbolIsRootSql('MCL'), "symbol LIKE 'MCL%'");
assert.equal(inst.symbolIsRootSql('MNQ'), "(symbol NOT LIKE 'MES%' AND symbol NOT LIKE 'MGC%' AND symbol NOT LIKE 'MCL%' AND symbol NOT LIKE 'M2K%')", 'MNQ = everything that is not MES, MGC, MCL or M2K');
assert.equal(inst.sameRootAsSymbolSql('$4'),
  "(CASE WHEN $4 LIKE 'MES%' THEN symbol LIKE 'MES%' WHEN $4 LIKE 'MGC%' THEN symbol LIKE 'MGC%' WHEN $4 LIKE 'MCL%' THEN symbol LIKE 'MCL%' WHEN $4 LIKE 'M2K%' THEN symbol LIKE 'M2K%' ELSE (symbol NOT LIKE 'MES%' AND symbol NOT LIKE 'MGC%' AND symbol NOT LIKE 'MCL%' AND symbol NOT LIKE 'M2K%') END)");
assert.throws(() => inst.symbolIsRootSql('NOPE'), /bad root/);
assert.throws(() => inst.symbolIsRootSql('MNQ', "symbol; DROP TABLE x"), /bad root/);
assert.throws(() => inst.sameRootAsSymbolSql("$1; DROP"), /bad param/);

// Evaluate the SQL's LIKE semantics in JS for the MNQ/MES cases and compare with the OLD predicate for every sample symbol pair.
const like = (v, pat) => typeof v === 'string' && new RegExp(`^${pat.replace(/%/g, '.*')}$`).test(v);
const newSame = (param, col) => (like(param, 'MES%') ? like(col, 'MES%') : like(param, 'MGC%') ? like(col, 'MGC%') : like(param, 'MCL%') ? like(col, 'MCL%') : (!like(col, 'MES%') && !like(col, 'MGC%') && !like(col, 'MCL%')));
const oldSame = (param, col) => (like(param, 'MES%') ? like(col, 'MES%') : !like(col, 'MES%'));
for (const a of SYMBOLS.filter((s) => typeof s === 'string')) for (const b of SYMBOLS.filter((s) => typeof s === 'string')) {
  if (a.startsWith('MGC') || b.startsWith('MGC') || a.startsWith('MCL') || b.startsWith('MCL')) continue;   // gold and crude are new: only MNQ and MES pairs must be bit-identical
  assert.equal(newSame(a, b), oldSame(a, b), `direction gate ${a} vs ${b}`);
}
for (const mgc of ['MGCG27', 'MGCG27.COMEX']) for (const other of ['MNQZ6', 'MESH27', 'MNQH7.CME']) {
  assert.equal(newSame(mgc, other), false, `an MGC order never matches ${other}`);
  assert.equal(newSame(other, mgc), false, `${other} never matches an MGC position`);
  assert.equal(newSame(mgc, mgc), true);
}
for (const mcl of ['MCLG27', 'MCLG7.NYMEX']) for (const other of ['MNQZ6', 'MESH27', 'MGCG27', 'MNQH7.CME']) {
  assert.equal(newSame(mcl, other), false, `an MCL order never matches ${other}`);
  assert.equal(newSame(other, mcl), false, `${other} never matches an MCL position`);
  assert.equal(newSame(mcl, mcl), true);
}
assert.equal(newSame('MNQZ6', 'MESH27'), false); assert.equal(newSame('MESH27', 'MNQZ6'), false); assert.equal(newSame('MNQZ6', 'MNQH7.CME'), true);

// ---- dllGate worst case: $/pt by root, slippage not pooled across gold and the index roots ----
const { DLL_ROW_SQL, buildDllRowSql } = await imp('server/services/sierraChart/dllGate.js');
assert.match(DLL_ROW_SQL, /CASE WHEN e\.symbol LIKE 'MES%' THEN 5 WHEN e\.symbol LIKE 'M2K%' THEN 5 WHEN e\.symbol LIKE 'MGC%' THEN 10 WHEN e\.symbol LIKE 'MCL%' THEN 100 ELSE \$2 END/, 'worst case: MES 5, M2K 5, MGC 10, MCL 100, else the caller $/pt');
assert.match(DLL_ROW_SQL, /AND NOT \(x\.symbol LIKE 'MGC%'\)/, 'the MNQ+MES slippage pool excludes gold');
assert.match(DLL_ROW_SQL, /slip_crude AS \([\s\S]*AND x\.symbol LIKE 'MCL%'/, 'crude has its own slippage allowance');
assert.match(DLL_ROW_SQL, /slip_gold AS \([\s\S]*AND x\.symbol LIKE 'MGC%'/, 'gold has its own slippage allowance');
assert.match(DLL_ROW_SQL, /THEN \(CASE WHEN e\.symbol LIKE 'MGC%' THEN slip_gold\.p WHEN e\.symbol LIKE 'MCL%' THEN slip_crude\.p ELSE slip\.p END\) ELSE 0 END/);
assert.throws(() => buildDllRowSql(5, 0), /MGC/);
assert.equal((DLL_ROW_SQL.match(/\$[1-9]/g) || []).filter((v, i, a) => a.indexOf(v) === i).sort().join(), '$1,$2,$3', 'the DLL query still takes exactly 3 parameters');

// ---- contractSymbolForSetupType: gold resolves from the signal's prep file (fails closed without one; step 2), MNQ / MES unchanged ----
const cs = await imp('server/services/sierraChart/contractSymbol.js');
assert.throws(() => cs.contractSymbolForSetupType('GOLD_MONTH_LONG', '2027-01-04'), /resolveMgcSymbol: no usable gold prep file for 2027-01-04.*failing closed/);
assert.throws(() => cs.contractSymbolForSetupType('CRUDE_API_LONG', '2027-01-04'), /resolveMclSymbol: no usable crude file for 2027-01-04.*failing closed/, 'crude resolves from its own reader file and fails closed without one');
assert.equal(cs.contractSymbolForSetupType('OOB_ORB_MES_LONG', '2026-12-14').orderSymbol.startsWith('MESH'), true);
assert.equal(cs.contractSymbolForSetupType('OOB_ORB_LONG', '2026-12-14').orderSymbol.startsWith('MNQH'), true);

console.log('ALL INSTRUMENT ROOT TESTS PASSED');
