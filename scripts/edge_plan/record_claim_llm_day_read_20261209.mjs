// 2026-12-09: register row 434, LLM day read (two paper entries on the tracking tournament; prereg docs/LLM_DAY_READ_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'llm_day_read_20261209', sourceFile: 'scripts/edge_plan/llm_day_read.py',
  claimText: res ? res.text : 'REGISTERED, NO READ YET (row 434): forward-only paper log. Each trading day an LLM (T10 Claude claude-opus-5-5, T11 Gemini Hydrogen Medium) reads free official calendars, free headline feeds and our NQ numbers at about 09:00 ET (window 09:30-16:00) and 12:30 ET (window 13:00-16:00) and gives direction / confidence / day size / reason before the window; scored open-to-close, 1 MNQ, $4; 4 tests (2 direction, 2 size), Holm 0.10 split over reads at 26 and 52 weeks. Power stated: confirms only a strong reader (about 65% right in 26 weeks, 60% in 52).',
  unblockCondition: res ? res.next : 'Build llm_day_read.py (Gemini J281, audited by Claude), one test read, wire into the tracking tournament board; the user adds the two timers; Read 1 at 26 weeks after the first scored day.' });
console.log('claim recorded'); process.exit(0);
