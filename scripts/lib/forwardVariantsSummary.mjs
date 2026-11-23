// Forward variants blind counts summary for the Monitor & Learning page (J17, reads J15 output).
// Reads scratch/fire_sim/forward_variants_counts.json (COUNTS ONLY: zero P&L or outcomes).
// Absent file returns state: 'NO_DATA' so callers display "not started" without error (cv-112).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'forward_variants_counts.json');

export async function forwardVariantsSummary(filePath = DEFAULT_PATH) {
  if (!fs.existsSync(filePath)) {
    return { state: 'NO_DATA' };
  }
  const raw = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  const le = raw.later_entry || {};
  const leCohorts = le.cohorts || {};
  const leTrig = le.read_trigger || {};
  const tr = raw.trun || {};
  const trTrig = tr.read_trigger || {};
  const trArms = tr.arms || {};

  const pickProg = (c) => {
    const p = (c && c.progress) || {};
    return {
      fires: Number(p.fires ?? 0),
      targetFires: Number(p.target_fires ?? 0),
      days: Number(p.days ?? 0),
      targetDays: Number(p.target_days ?? 0),
      primaryMet: Boolean(p.primary_met),
      fallbackMet: Boolean(p.fallback_met),
    };
  };

  return {
    state: 'OK',
    generatedAt: raw.generatedAt || null,
    forwardStart: raw.forward_start || '2026-11-23',
    watermark: raw.watermark || null,
    laterEntry: {
      amtTell: pickProg(leCohorts.AMT_TELL),
      vacuumExp: pickProg(leCohorts.VACUUM_EXP),
      earliestDate: leTrig.earliest_date || '2027-01-08',
      tradingSessions: Number(leTrig.trading_sessions ?? 0),
      targetFallbackSessions: Number(leTrig.target_fallback_sessions ?? 60),
      readyForRead: Boolean(leTrig.ready_for_read),
    },
    trun: {
      fires: Number(trTrig.fires ?? trArms.RUNNER_PLAIN?.fires ?? 0),
      days: Number(trTrig.days ?? trArms.RUNNER_PLAIN?.days ?? 0),
      targetDays: Number(trTrig.target_days ?? 40),
      t1Touches: Number(trTrig.t1_touches ?? trArms.RUNNER_PLAIN?.t1_touches ?? 0),
      activatedRunners: Number(trTrig.activated_runners ?? trArms.RUNNER_PLAIN?.activated_runners ?? 0),
      targetActivatedRunners: Number(trTrig.target_activated_runners ?? 60),
      cleanRthSessions: Number(trTrig.clean_rth_sessions ?? 0),
      targetCleanRthSessions: Number(trTrig.target_clean_rth_sessions ?? 60),
      earliestDate: trTrig.earliest_date || '2027-01-08',
      readyForRead: Boolean(trTrig.ready_for_read),
    },
  };
}
