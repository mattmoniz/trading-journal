// 2026-11-22: a Sim1 step-down DEMOTION must override the AMT_TELL / VACUUM_EXP sim exemption (Hydrogen J16 open question 1).
process.env.DTC_AUTO_REARM_SAFE = 'true';
import assert from 'node:assert/strict';
const m = await import('../server/services/setupEligibility.js');
m.__setSim1StepdownForTest(['VACUUM_EXP_LONG', 'AMT_TELL_SHORT']);
const sets = await m.computeSuppressionSets(1);
const blocked = sets.rosterBlocked;
assert.ok(blocked.has('VACUUM_EXP_LONG'), 'demoted VACUUM_EXP_LONG must stay roster-blocked (SHADOW)');
assert.ok(blocked.has('AMT_TELL_SHORT'), 'demoted AMT_TELL_SHORT must stay roster-blocked (SHADOW)');
assert.ok(!blocked.has('VACUUM_EXP_SHORT'), 'non-demoted VACUUM_EXP_SHORT keeps its sim exemption');
m.__resetSim1StepdownForTest(); m.__setSim1StepdownForTest([]);
const sets2 = await m.computeSuppressionSets(1);
assert.ok(!sets2.rosterBlocked.has('VACUUM_EXP_LONG') && !sets2.rosterBlocked.has('AMT_TELL_SHORT'), 'with no demotions the exemption applies as before');
console.log('ok: demotion overrides the tell / vacuum sim exemption; nothing changes without a demotion');
process.exit(0);
