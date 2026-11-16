// push-v1 STANDARDISATION and STATE RULE (docs/PUSH_STATE_GATE_DESIGN_20261116.md A2 + A2.1). PURE.
// Input per session kind: sessions in chronological order, each { key, ev: rawEvents() output }. The baseline for an event is the previous <= 60 sessions of the SAME kind (earlier keys only, expanding from 20), one window per prior
// session = the valid event whose session-minute is nearest within +/- 10 minutes. Sign rule (A2.1): every standardised feature is UP-positive; own-sign features: sign(x) x midrank(|x|); magnitude features (Q, P): dir x midrank(x).
// States: UP_STRONG / DOWN_STRONG / NONE with reason THIN | ZERO_MOVE | WARMUP | AXIS_DISAGREE | WEAK | ZERO_SCORE.
import { FEATS, AXES, MAGNITUDE, REQUIRED } from './pushStateV1.mjs';
export const STD = Object.freeze({ MIN_PRIOR: 20, MAX_PRIOR: 60, NEAR_MIN: 10, STRONG_RANK: 2 / 3 });
const TOL = 1e-9;   // float tolerance: values equal in exact arithmetic (a POC mean, a quotient) can differ by an ulp, which must not break ties differently on a mirrored series
export function midrank(v, arr) { const e = TOL * (1 + Math.abs(v)); let lt = 0, eq = 0; for (let i = 0; i < arr.length; i++) { if (arr[i] < v - e) lt++; else if (arr[i] <= v + e) eq++; } return (lt + 0.5 * eq) / arr.length; }
const sgn = (x) => (Math.abs(x) <= TOL ? 0 : Math.sign(x));
function nearest(list, m, win) {   // list sorted by m; closest event within +/- win minutes, or null
  let lo = 0, hi = list.length - 1, best = -1; while (lo <= hi) { const mid = (lo + hi) >> 1; if (list[mid].m <= m) { best = mid; lo = mid + 1; } else hi = mid - 1; }
  let a = best >= 0 ? list[best] : null, b = best + 1 < list.length ? list[best + 1] : null, pick = null;
  if (a && Math.abs(a.m - m) <= win) pick = a; if (b && Math.abs(b.m - m) <= win && (!pick || Math.abs(b.m - m) < Math.abs(pick.m - m))) pick = b; return pick;
}
export function standardise(sessions) {   // mutates events: .std (Float64Array 9), .A .B .C .score, .state, .reason, .warm
  const SI = Object.fromEntries(FEATS.map((f, i) => [f, i]));
  sessions.forEach((ses) => { ses.vev = ses.ev.filter((e) => e.valid); });
  for (let j = 0; j < sessions.length; j++) {   // pass 1: standardised features, axes, Score
    const pri = sessions.slice(Math.max(0, j - STD.MAX_PRIOR), j);
    for (const e of sessions[j].ev) {
      if (!e.valid) { e.state = 'NONE'; e.reason = e.reason || 'THIN'; continue; }
      const arr = FEATS.map(() => []); let nPri = 0;
      for (const s of pri) { const r = nearest(s.vev, e.m, STD.NEAR_MIN); if (!r) continue; nPri++; for (let k = 0; k < 9; k++) { const x = r.raw[k]; if (Number.isFinite(x)) arr[k].push(MAGNITUDE.has(FEATS[k]) ? x : Math.abs(x)); } }
      const std = new Float64Array(9).fill(NaN); let warm = true;
      for (let k = 0; k < 9; k++) { const x = e.raw[k]; if (!Number.isFinite(x)) continue; if (arr[k].length < STD.MIN_PRIOR) { if (REQUIRED.includes(FEATS[k])) warm = false; continue; }
        std[k] = MAGNITUDE.has(FEATS[k]) ? e.dir * midrank(x, arr[k]) : sgn(x) * midrank(Math.abs(x), arr[k]); }
      for (const f of REQUIRED) if (!Number.isFinite(e.raw[SI[f]])) warm = false;   // E can be NaN (zero volume)
      e.std = std; e.warm = warm; if (!warm) { e.state = 'NONE'; e.reason = 'WARMUP'; continue; }
      const ax = {}; for (const [a, fs] of Object.entries(AXES)) { const v = fs.map((f) => std[SI[f]]).filter(Number.isFinite); ax[a] = v.length ? v.reduce((x, y) => x + y, 0) / v.length : NaN; }
      if (!Number.isFinite(ax.A) || !Number.isFinite(ax.B) || !Number.isFinite(ax.C)) { e.warm = false; e.state = 'NONE'; e.reason = 'WARMUP'; continue; }
      e.A = ax.A; e.B = ax.B; e.C = ax.C; e.score = (ax.A + ax.B + ax.C) / 3;
    }
    sessions[j].sev = sessions[j].ev.filter((e) => Number.isFinite(e.score));
  }
  for (let j = 0; j < sessions.length; j++) {   // pass 2: STRONG against the prior sessions' |Score| at the same session-minute
    const pri = sessions.slice(Math.max(0, j - STD.MAX_PRIOR), j);
    for (const e of sessions[j].ev) {
      if (!Number.isFinite(e.score)) continue;
      const prior = []; for (const s of pri) { const r = nearest(s.sev, e.m, STD.NEAR_MIN); if (r) prior.push(Math.abs(r.score)); }
      if (prior.length < STD.MIN_PRIOR) { e.state = 'NONE'; e.reason = 'WARMUP'; e.warm = false; continue; }
      if (e.score === 0) { e.state = 'NONE'; e.reason = 'ZERO_SCORE'; continue; }
      const sg = Math.sign(e.score), agree = [e.A, e.B, e.C].filter((a) => Math.sign(a) === sg).length;
      if (agree < 2) { e.state = 'NONE'; e.reason = 'AXIS_DISAGREE'; continue; }
      e.rank = midrank(Math.abs(e.score), prior);   // diagnostic: should be roughly uniform on (0, 1) if the baseline is comparable
      if (e.rank < STD.STRONG_RANK) { e.state = 'NONE'; e.reason = 'WEAK'; continue; }
      e.state = sg > 0 ? 'UP_STRONG' : 'DOWN_STRONG'; e.reason = null;
    }
  }
  return sessions;
}
