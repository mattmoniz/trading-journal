// 60-minute model WATCH-ONLY log summary for the Monitor & Learning page (2026-11-18, user 2026-11-17: "Yes log", "Fires are fine"; cv-110).
// Reads ONLY the blind counts key `msmH60Forward` of public/forward_shadow_counts.json, written nightly by
// `scripts/msm/forward_h60.py --model sf --count` (counts + the last 25 fires: date, time, side, decision-time reference price).
// No outcome, label or P&L is read or shown: P&L stays sealed so the 2026-11-18+ sessions stay usable for a future prospective prereg.
// Gate A NOT PASSED (look 414, docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md): this model never places orders.
import fs from 'node:fs';

export async function msmH60WatchSummary() {
  let c = null;
  try { c = JSON.parse(fs.readFileSync(new URL('../../public/forward_shadow_counts.json', import.meta.url), 'utf8')).msmH60Forward || null; } catch { c = null; }
  const base = {
    rule: 'Scale-free 60-minute direction model (H60_k3): at each RTH CUSUM event it scores long vs short; it "fires" when the score is in the top or bottom 10% of the last 60 sessions. Watch only: no orders, P&L sealed.',
    status: 'UNPROVEN: did not pass its pre-registered history test (Gate A, look 414: +$7.68 a trade overall but -$1.86 in the first half, 78% of profit from 5 days).',
    next: {
      review: 'No verdict from this log. P&L stays sealed. Any revival needs a NEW pre-registered test written BEFORE the sealed sessions are opened (2026-11-18 onward).',
      ifConfirmed: 'Only a passed prospective prereg (written first, then read once on fresh sessions) can move it toward paper-fire / Sim1 (hr-031 three phases, the user decides).',
      ifFailed: 'It stays parked (co-025: a second powered null retires it). Autopsy: the edge sat in the 2024-07..2025-05 stretch and a few days; momentum alone carried about half of it.',
    },
    notes: ['Counts are written nightly after the close by scripts/msm/nightly.sh. Fires only: time, side and the price at the decision.'],
  };
  if (!c) return { state: 'NO_DATA', ...base };
  return { state: 'OK', ...base, since: c.since, sessions: c.sessions ?? 0, fires: c.fires ?? 0, long: c.long_fires ?? 0, short: c.short_fires ?? 0,
    eventsCusum: c.events_cusum ?? 0, lastSession: c.last_session ?? null, updated: c.updated ?? null, recent: (c.recent_fires || []).slice().reverse() };
}
