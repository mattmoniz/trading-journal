#!/usr/bin/env node
// Adds generator cards (scratch/mining/grid1_cards.json by default) to mining_candidates at INTAKE (edge machine item 2b; miner protocol stage M0),
// then moves a card whose blind M1 gates all passed to DRY_OK. Idempotent: a slug already in the registry is skipped, never re-added or amended.
// Nothing here reads an outcome; M3 screens need a free paper slot (protocol section 3.5) and are not started here.
// Usage: node scripts/mining/intake_cards.mjs [cards.json] [--dry]
import fs from 'node:fs';
import path from 'node:path';
import { addCandidate, listCandidates, moveStage } from './registry.mjs';

const args = process.argv.slice(2);
const dry = args.includes('--dry');
const file = args.find((a) => !a.startsWith('--')) || path.resolve('scratch/mining/grid1_cards.json');

async function main() {
  const cards = JSON.parse(fs.readFileSync(file, 'utf8'));
  const have = new Set((await listCandidates({})).map((r) => r.slug));
  const out = [];
  for (const c of cards) {
    if (have.has(c.slug)) { out.push({ slug: c.slug, action: 'skipped (already in the registry)' }); continue; }
    const gates = c.m1?.gates || {};
    const input = {
      slug: c.slug, cohort: c.cohort, prior_class: c.prior_class, family: c.family, hypothesis: c.hypothesis, sign: c.sign,
      target: c.target, frozen_exit: c.frozen_exit, sessions: c.sessions, roots: c.roots, mde_usd: c.mde_usd,
      n_max_sessions: c.n_max_sessions, kill_rule: c.kill_rule, next_step_tree: c.next_step_tree,
    };
    if (dry) { out.push({ slug: c.slug, action: 'would add', gates }); continue; }
    await addCandidate(input, { by: 'generator_grid1', note: `M0 card; M1 gates ${JSON.stringify(gates)}` });
    if (c.m1?.all_blind_gates_pass) {
      await moveStage(c.slug, 'DRY_OK', { by: 'generator_grid1', note: 'all M1 blind gates passed (card lint, tick grid, truncation, dry check)' });
      out.push({ slug: c.slug, action: 'added, DRY_OK' });
    } else {
      const failed = Object.entries(gates).filter(([, v]) => !v).map(([k]) => k);
      out.push({ slug: c.slug, action: `added, stays INTAKE (failed: ${failed.join(', ')})`, dry_reasons: c.m1?.dry?.reasons });
    }
  }
  console.log(JSON.stringify(out, null, 1));
}

main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
