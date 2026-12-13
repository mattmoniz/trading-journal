// Keeps research organized as tests and variants are added (user, 2026-11-04: "make sure that everything stays organized as we test and move forward").
// Fails (exit 1) when: (1) a docs/*PREREG*|*SCOPE*|*DESIGN* file dated 2026-10-25 or later is missing from the generated docs/RESEARCH_INDEX.md; (2) a Monitor & Learning card on the phone page has no
// entry in server/services/monitorNextSteps.js and is not listed as covered; (3) a row of docs/IMPROVEMENT_REGISTER_*.md has no cheapest-next-test or retire rule; (4) a research_looks row with tests has no recorded claim. Usage: node scripts/check_research_organized.mjs   (also run by .claude/hooks/check-docs-drift.sh)
import { readdir, readFile } from 'node:fs/promises';
const R = new URL('../', import.meta.url).pathname;
const read = async (p) => { try { return await readFile(R + p, 'utf8'); } catch { return ''; } };
const problems = [];

const INDEX_DOCS = ['docs/OPEN_THREADS.md', 'docs/OPEN_THREADS_ARCHIVE.md', 'docs/CLAUDE_MD_ARCHIVE/where_to_look.md'];
const registers = (await readdir(R + 'docs')).filter((f) => /^IMPROVEMENT_REGISTER_\d+\.md$/.test(f));
const handoffs = (await readdir(R + 'docs')).filter((f) => /^HANDOFF_\d+_NEXT_SESSION\.md$/.test(f));
const indexText = (await Promise.all([...INDEX_DOCS, ...registers.map((f) => 'docs/' + f), ...handoffs.map((f) => 'docs/' + f)].map(read))).join('\n');

// (1) every pre-registration, scope or design document from the current research arc must be in the generated docs/RESEARCH_INDEX.md (rebuild: node scripts/build_research_index.mjs)
const idx = await read('docs/RESEARCH_INDEX.md');
if (!idx) problems.push('docs/RESEARCH_INDEX.md is missing: run node scripts/build_research_index.mjs');
for (const f of await readdir(R + 'docs')) {
  const m = f.match(/(PREREG|SCOPE|DESIGN).*_(20\d{6})\.md$/);
  if (!m || m[2] < '20261025' || /^(IMPROVEMENT_REGISTER|HANDOFF|RESEARCH_INDEX)/.test(f)) continue;
  if (!idx.includes('## ' + f.replace(/\.md$/, ''))) problems.push(`docs/${f} is not in docs/RESEARCH_INDEX.md: rebuild it (node scripts/build_research_index.mjs)`);
}

// (2) every card on the phone Monitor tab needs a written next-step tree (CLAUDE.md co-022) or an explicit "covered by" line
const COVERED = { // card id -> the nextSteps key that renders on it, or the reason it needs none
  'sb-box': 'statBook (reference card, not a forward test: nothing is judged on it and no gate reads it; its next step is in improvement register row 475 = a line with a real gap becomes its own trade test under its own prereg)',
  'rb-box': 'researchBoard (the status board itself: each line names its register row, and every due read is raised as an OPEN_DECISION by scripts/research_board_due.mjs)',
  'cs-box': 'capitulationShadow (the card renders its own Next lines from the capitulationShadow payload, scripts/lib/capitulationShadowSummary.mjs; improvement register row 30 and docs/CAPITULATION_EXIT_SHADOW_PREREG_20261109.md hold the same tree)',
  'lc-box': 'levelConfluence (the card renders its own Next lines from the levelConfluence payload, scripts/lib/levelConfluenceSummary.mjs; improvement register row 33 and docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md)',
  'jh-box': 'jobHealth (the card renders its own Next lines from the jobHealth payload, server/services/jobHealth.js nextSteps; docs/FABLE_AUDIT_REVIEW_20261110.md BUILD LOG holds the same tree)',
  'fs-box': 'fireSimBoard (the card renders its own Next lines from the fireSimBoard payload, scripts/lib/fireSimSummary.mjs: watch only, promotion to orders needs a pre-registered rule; ARCHITECTURE every-fire simulation row)',
  'mr-box': 'modelRShadow (the card renders its own Next lines from the modelRShadow payload, scripts/lib/modelRShadowSummary.mjs: counts only, R1 prereg after forward fires accrue; MODEL_SPEC_V3 section 5.5)',
  'ua-box': 'onoffShadow.unified + onoffShadow.tournament (scripts/fire_sim/unified_account.py, scripts/fire_sim/tournament.py; next steps = switch layers rows 177/179/180/181 + tournament row 187)',
  'oo-box': 'onoffShadow (the card renders its own Next lines from the onoffShadow payload, scripts/lib/onoffShadowSummary.mjs: shadow journal rows 177 / 179, counts and states only until the read)',
  'etw-box': 'edgeTests (the card renders its own confirm / fail / continue lines from the edgeTests payload, scripts/edge_plan/edge_test_watch.py: register row 367, a watch-only log with no outcome; counts only until the one scored read at 670 on-time fourth-or-later tests)',
  'tt-box': 'trackingTournament',
  'stm-box': 'statModel (the card renders its own Next lines from the statModel payload: results_page.py NEXT_STEPS = docs/STAT_MODEL_ENGINE_PREREG_20261130.md section 9)',
  'vx-box': 'vxRegimeTags (the card renders its own Next lines from the vxRegimeTags payload, scripts/lib/vxRegimeTagsSummary.mjs: outcome-blind counts only since 2026-11-22 18:00, regime splits require a separate frozen prereg)',
  'mh-box': 'history of already-read tests, verdicts final; next steps live on the result docs',
  'h60-box': 'msmH60Watch (the card renders its own Next lines from the msmH60Watch payload, scripts/lib/msmH60WatchSummary.mjs; docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md Option 5)',
  'sft-box': 'simForwardTest (the card renders its own Next lines from the payload, scripts/lib/simForwardTestSummary.mjs; prereg A30, register rows 75 and 85)',
  'sft-h-box': 'simForwardTest summary line on Health & Execution (J134); its next-step tree is the full sft-box card on Models -> Now, which it links to',
  've-box': 'virtualEval (the card renders its own Next lines from the virtualEval payload, scripts/lib/virtualEvalAccount.mjs; work plan step 9, prereg A25)',
  'el-box': 'execLedger (the card renders its own Next lines from the execLedger payload, scripts/lib/execLedgerSummary.mjs; docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md work plan step 1)',
  'vl-box': 'vacuumLive (the card renders its own Next lines from the vacuumLive payload, scripts/lib/vacuumLiveSummary.mjs; candidate queue Q4-5 holds the same tree)',
  'av-box': 'argonShadow (the card renders its own Next lines from the argonShadow payload, scripts/lib/argonShadowSummary.mjs; improvement register row 19 and CANDIDATE_QUEUE Q4-4 hold the same tree)', 'av-explore': 'details of av-box',
  'sm-box': 'structureModel (the card renders its own Next lines from the structureModel payload, public/structure_model.json; the same tree is registered in monitorNextSteps.js)',
  'lm-bots': 'tell', 'lm-delay': 'delay', 'dc-box': 'dayContext', 'oa-box': 'own R.next (ovnArmsSummary)',
  'tc-box': 'tellContext', 'tw-box': 'tellShadow',
  // J134 (2026-11-27) split/summary cards: each points at the tree that already covers the same data.
  'tell-h-box': 'tell',
  'ua-tourn-box': 'onoffShadow.tournament (split out of ua-box by J134; next steps = tournament row 187 + the tournament queue in scripts/fire_sim/tournament.py)',
  'do-box': 'not a monitor: the morning day-outlook readout (VIX1D/VIX flag, register row 163); its decisions live in the ODTE / B5 rows',
  'parked-box': 'not a monitor: a list of parked research; each line links to its register row, which holds the reopen trigger (co-025)',
  'ovnlock-box': 'ovnLockForward (J140 compact card on Models -> History; its (i) sheet holds the frozen J138 rule and the row 207 next-step tree from scripts/lib/ovnLockForwardSummary.mjs)',
  'es-box': 'edgeSearch (the card renders its own Next read dates + next-step tree from the edgeSearch payload, scripts/mining/refresh_monitor.mjs + scripts/mining/registry.mjs; docs/CANDIDATE_QUEUE.md holds the stage rules)',
  'roster-box': 'sim1Roster (the card renders its own next-step tree from the sim1Roster payload, scripts/lib/sim1RosterReview.mjs; rules for joining and leaving in docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 5, register row 319)',
  'lw-box': 'leadsWatch (each lead renders its own Next line + register row from the leadsWatch payload, scripts/lib/leadsWatch.mjs; counts only until each pre-registered read)',
  'lab-today-box': 'not a monitor: the Research Lab readout of live model readings (daily lean rows 238 / 279); its tests and next steps live in those register rows',
  'lab-ask-box': 'not a monitor: a form that sends the user\'s question to Claude as an OPEN_DECISION (Research Lab P2); the resulting test gets its own register row',
  'lab-lib-box': 'not a monitor: the Research Lab Test Library, a searchable view of the register itself; each card shows its own row\'s next test and retire rule',
  'lab-fx-box': 'not a monitor: the Research Lab Factor Explorer (P4), an on-demand tool; every run is a logged Lab trial rolled into research_looks, and a lead goes through Send to Claude into its own register row',
  'dc-levels': 'details of dc-box', 'oa-nights': 'details of oa-box', 'tell-alarms': 'Tell tab: integrity alarms, an alert not a test', 'tell-status': 'Tell tab: detector status, not a test',
};
const page = await read('server/public/quick-check.html');
const ids = [...new Set([...page.matchAll(/mon(?:Box|Details)\('([a-z-]+)'/g)].map((x) => x[1]))];
for (const id of ids) if (!COVERED[id]) problems.push(`card '${id}' on quick-check.html has no next-step tree: add an entry to server/services/monitorNextSteps.js and list it in COVERED in this script`);
const nsSrc = await read('server/services/monitorNextSteps.js');
for (const k of Object.values(COVERED).flatMap((v) => v.split(/[+ ]/)).filter((v) => /^[a-zA-Z]+$/.test(v) && ['scoreboard', 'mlUnseen', 'bot', 'tell', 'delay', 'passRace', 'dayContext', 'tellContext', 'tellShadow', 'forecast', 'regime', 'gates', 'structureModel', 'trackingTournament'].includes(v))) {
  if (!new RegExp(`out\\.${k}\\s*=`).test(nsSrc)) problems.push(`monitorNextSteps.js has no entry out.${k}`);
}

// (3) every register row needs a cheapest next test and a retire rule (cells 5 and 6 of the table)
for (const f of registers) {
  const rows = (await read('docs/' + f)).split('\n').filter((l) => /^\|\s*\d+[a-z]?\s*\|/.test(l));
  for (const l of rows) {
    const c = l.split('|').map((x) => x.trim()); // c[0]='' c[1]=# ... c[5]=cheapest next test c[6]=retire if
    const closed = /RETIRED/.test(c[7] || ''); if (!c[5] || (!closed && /^(tbd|n\/a|none|-)?$/i.test(c[5])) || !c[6] || /^(tbd|n\/a|none|-)?$/i.test(c[6])) problems.push(`${f} row ${c[1]} lacks a cheapest next test or a retire rule`);
  }
}

// (4) every look since 2026-10-25 needs a claim: its own claim_slug/ref, or a claim whose slug or text names its family (hr-024: record every tested claim)
try {
  const { query } = await import('../server/db.js');
  const lk = (await query(`SELECT id, family, claim_slug, ref, prereg, script FROM research_looks WHERE logged_at::date >= DATE '2026-10-25' AND tests > 0`)).rows;
  const cl = (await query(`SELECT string_agg(signal_name || ' ' || COALESCE(notes::jsonb->>'claim_text',''), ' ') t FROM performance_audit WHERE signal_type='RESEARCH_CLAIM'`)).rows[0].t || '';
  const srcs = (await query(`SELECT DISTINCT notes::jsonb->>'source_file' f FROM performance_audit WHERE signal_type='RESEARCH_CLAIM'`)).rows.map((r) => r.f).filter(Boolean);
  const slugs = (await query(`SELECT DISTINCT signal_name s FROM performance_audit WHERE signal_type='RESEARCH_CLAIM'`)).rows.map((r) => r.s);
  const named = (l) => { const base = l.family.replace(/_\d{8}$/, ''), head = base.split('_').slice(0, 3).join('_'); return slugs.some((x) => x.startsWith(base) || x.startsWith(head)); };
  const scriptStem = (l) => (l.script || '').split('/').pop().replace(/\.[a-z]+$/, '');
  const docOf = (l) => (l.prereg || '').match(/docs\/[A-Za-z0-9_]+\.md/)?.[0];
  const miss = [...new Set(lk.filter((l) => !(l.claim_slug && cl.includes(l.claim_slug)) && !(l.ref && cl.includes(l.ref)) && !cl.includes(l.family) && !named(l) && !(scriptStem(l).length > 6 && srcs.some((f) => f.includes(scriptStem(l)))) && !(docOf(l) && srcs.some((f) => f.includes(docOf(l))))).map((l) => l.family))];
  for (const f of miss) problems.push(`look family '${f}' has no recorded claim (record one with recordClaim(), hr-024)`);
  process.stdout.write(`checked ${lk.length} looks with tests since 2026-10-25\n`);
} catch (e) { problems.push('look-ledger check could not run: ' + e.message.split('\n')[0]); }

console.log(problems.length ? `${problems.length} PROBLEM(S):\n- ${problems.join('\n- ')}` : 'research organization check: all clear');
process.exit(problems.length ? 1 : 0);
