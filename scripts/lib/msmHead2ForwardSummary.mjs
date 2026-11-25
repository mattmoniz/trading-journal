// Blind summary for MSM Head 2 Forward Shadow (J104, register row 185, cv-110 / cv-112).
// Reads ONLY public/forward_shadow_counts.json key `msmHead2Forward`.
// Counts + learning-curve generation status ONLY; never returns P&L or OOS IC before the read.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DEFAULT_PATH = path.join(ROOT, 'public', 'forward_shadow_counts.json');

export async function msmHead2ForwardSummary(filePath = DEFAULT_PATH) {
  if (!fs.existsSync(filePath)) return { state: 'NO_DATA' };
  let raw;
  try {
    raw = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return { state: 'NO_DATA' };
  }
  const c = raw && raw.msmHead2Forward;
  if (!c || typeof c !== 'object') return { state: 'NO_DATA' };

  return {
    state: 'OK',
    prereg: c.prereg || 'docs/MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md',
    since: c.since || '2026-11-18',
    capDate: c.cap_date || '2027-01-06',
    sessions: Number(c.sessions ?? 0),
    joinedSessions: Number(c.joined_sessions ?? 0),
    targetSessions: Number(c.target_sessions ?? 60),
    predictions: Number(c.predictions ?? 0),
    refitGen: Number(c.refit_gen ?? 0),
    trainedDays: Number(c.trained_days ?? 0),
    trainedThrough: c.trained_through || null,
    nextRefitAt: Number(c.next_refit_at ?? 5),
    learningCurveStatus: String(c.learning_curve_status || 'awaiting first forward session'),
    lastSession: c.last_session || null,
    readyForRead: Boolean(c.ready_for_read),
    readVerdict: c.read_verdict || null,
    updated: c.updated || null,
  };
}
