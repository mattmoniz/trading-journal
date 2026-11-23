// Model R shadow sizing summary for the Monitor & Learning page (J17, cv-110 / cv-112).
// Reads scratch/fire_sim/model_r_shadow.json (built nightly by scripts/fire_sim/model_r_shadow.py).
// COUNTS ONLY: fires sized, K_shadow distribution, VAR_VETO by reason, halts, intraday kills, breaches, plus co-022 next-step tree. No P&L.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'model_r_shadow.json');

export const MODEL_R_NEXT = {
  review: 'Counts only while forward fires accrue (2026-11-23+). Once forward sample clears MDE, freeze and pre-register test R1 (shadow-sized vs fixed 1 MNQ on synthetic evaluation rules) before reading P(pass) or P&L.',
  ifConfirmed: 'R1 passes on forward fires (higher P(pass) without higher breach rate): calibrate c_max and propose stepping up K_cap on the promotion ladder one tier at a time with explicit user go (Sim1 stays 1 MNQ until then).',
  ifFailed: 'R1 fails or increases breach rate: keep 1 MNQ live cap, inspect VAR_VETO reasons, intraday kills, and VaR_hold calibration by setup family / session.',
};

const BASE = {
  rule: 'Chronological Model R shadow sizing pass over clean fire_sim fires against a synthetic evaluation account ($2k trailing floor, $3k target, locked at +$1k). Counts only; Sim1 stays 1 MNQ.',
  next: MODEL_R_NEXT,
  notes: [
    'K_shadow = floor(f_risk * cushion / VaR_hold), shadow K_cap = 1. VAR_VETO logs K = 0 by reason without defaulting to 1.',
    'Intraday kill flattens when equity <= floor + 60-session Q95 1-minute buffer; EVALUATION_HALT requires manual reset (--reset-session).',
  ],
};

export async function modelRShadowSummary(filePath = DEFAULT_PATH) {
  if (!fs.existsSync(filePath)) {
    return { state: 'NO_DATA', ...BASE };
  }
  const raw = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  const s = raw.summary || {};
  const rows = Array.isArray(raw.rows) ? raw.rows : [];
  const dates = rows.map((r) => r.session_date).filter(Boolean).sort();
  const vetoByReason = s.VAR_VETO_by_reason || {};
  const varVetoTotal = Object.values(vetoByReason).reduce((acc, v) => acc + (Number(v) || 0), 0);

  return {
    state: 'OK',
    generatedAt: raw.generatedAt || null,
    forwardStart: raw.forward_start || '2026-11-23',
    days: new Set(dates).size,
    latestSession: dates.length ? dates[dates.length - 1] : null,
    params: raw.params
      ? {
          c_max: raw.params.c_max ?? null,
          k_cap: raw.params.k_cap ?? null,
          kelly_frac: raw.params.kelly_frac ?? null,
          min_var_samples: raw.params.min_var_samples ?? null,
        }
      : null,
    summary: {
      fires: Number(s.fires ?? 0),
      taken: Number(s.taken ?? 0),
      kShadowDist: s.K_shadow_dist || {},
      kTakenDist: s.K_taken_dist || {},
      varVetoByReason: vetoByReason,
      varVetoTotal,
      halts: Number(s.halts ?? 0),
      intradayKills: Number(s.intraday_kills ?? 0),
      breaches: Number(s.breaches ?? 0),
      haltedFinal: Boolean(s.halted_final),
    },
    ...BASE,
  };
}
