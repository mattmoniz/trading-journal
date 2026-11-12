import { recordClaim } from '../record_claim.mjs';
await recordClaim({
  slug: 'fable_session_handoff_20261111',
  sampleSize: 455, evPerTrade: null, rigorStatus: 'not_checked', status: 'PROVISIONAL',
  sourceFile: 'scripts/fable_review_20261111/session_handoff.py', sourceDate: '2026-11-11',
  claimText: 'NOT SHOWN x4 (prereg amendment A10, look 288, explore 2023-04..2025-05-16, 453-455 days per hand-off, Holm 0.10): the outgoing session net move does not predict the direction of the next session first 60 minutes. Spearman rho: Asia to Europe open -0.008 [-0.091, +0.078] p 0.86; Europe to 08:00 ET +0.049 [-0.029, +0.126] p 0.29; 08:00-09:30 to cash open +0.018 [-0.065, +0.102] p 0.71; cash to last hour +0.027 [-0.053, +0.109] p 0.57. None reaches 0.10 in size; three of four flip sign between halves. Descriptive: the SIZE of the outgoing move does carry into the next window range (rho +0.30 Asia to Europe, +0.26 pre-open to cash, +0.21 cash to last hour, +0.02 Europe to 08:00). Europe to 08:00 extreme quintiles followed by +6.3 pt gross (uncounted, inside noise: sd 59). PARKED, not retired (detectable rho about 0.09-0.11).',
  unblockCondition: 'A new hand-off idea needs a different state variable than the net move (e.g. inventory from depth or delta); do not re-cut this one on explore.',
});
console.log('claim recorded');
