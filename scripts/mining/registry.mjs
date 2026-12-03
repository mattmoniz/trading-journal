#!/usr/bin/env node
/**
 * Continuous-mining candidate registry (Build 2b, J204).
 * Design: scratch/mining_design/opus_design.md section 6 "Build 2".
 *
 * Manages `mining_candidates` and append-only `mining_candidate_history`.
 * Outcome-blind: stores specification, freeze hash, look_id, and stage only.
 *
 * Programmatic API accepts `{ schema }` (default 'public') for isolated scratch-schema testing.
 * CLI:
 *   node scripts/mining/registry.mjs list [--stage STAGE] [--cohort COHORT] [--schema SCHEMA]
 *   node scripts/mining/registry.mjs add --json '{...}' [--by USER] [--schema SCHEMA]
 *   node scripts/mining/registry.mjs amend --slug SLUG --json '{...}' | --file F [--by USER] [--note NOTE]   (INTAKE / DRY_OK only)
 *   node scripts/mining/registry.mjs freeze --slug SLUG --prereg PATH [--by USER] [--note NOTE] [--schema SCHEMA]
 *   node scripts/mining/registry.mjs move --slug SLUG --to STAGE [--prereg PATH] [--look-id N] [--by USER] [--note NOTE] [--schema SCHEMA]
 */
import crypto from 'crypto';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { getClient } from '../../server/db.js';

export const STAGES = [
  'INTAKE',
  'DRY_OK',
  'FROZEN',
  'SCREEN',
  'FORWARD',
  'VERDICT_PASSED',
  'PARKED',
  'RETIRED',
];

export const VALID_TRANSITIONS = {
  INTAKE: ['DRY_OK', 'PARKED', 'RETIRED'],
  DRY_OK: ['FROZEN', 'PARKED', 'RETIRED'],
  FROZEN: ['SCREEN', 'FORWARD', 'PARKED', 'RETIRED'],
  SCREEN: ['FORWARD', 'PARKED', 'RETIRED'],
  FORWARD: ['VERDICT_PASSED', 'PARKED', 'RETIRED'],
  VERDICT_PASSED: ['RETIRED'],
  PARKED: ['RETIRED'],
  RETIRED: [],
};

export const PRIOR_CLASSES = ['A', 'B', 'C'];
export const DEFAULT_WEIGHTS = { A: 2.0, B: 1.0, C: 0.5 };   // opus_design.md 3.2 (published 2 / mechanism 1 / data-mined 0.5); evidence.cohort_bars normalises to sum K
export const SESSIONS_ALLOWED = ['RTH', 'GLOBEX', 'BOTH'];
export const PAYOFF_SHAPES = ['symmetric_or_right', 'left'];

const IDENT_RE = /^[a-zA-Z_][a-zA-Z0-9_]*$/;

function assertSchema(schema) {
  const s = schema || 'public';
  if (!IDENT_RE.test(s)) throw new Error(`Invalid schema identifier: ${s}`);
  return s;
}

/**
 * Outcome-blind payoff shape from frozen exit geometry.
 * Matches scripts/mining/evidence.py `payoff_shape_from_exit(target_pts, stop_pts)`.
 */
export function payoffShapeFromExit(targetPts, stopPts) {
  const t = Number(targetPts);
  const s = Number(stopPts);
  if (!Number.isFinite(t) || !Number.isFinite(s) || t <= 0 || s <= 0) return 'left';
  return t < s ? 'left' : 'symmetric_or_right';
}

function stableStringify(val) {
  if (val === null || typeof val !== 'object') return JSON.stringify(val);
  if (Array.isArray(val)) return `[${val.map(stableStringify).join(',')}]`;
  const keys = Object.keys(val).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableStringify(val[k])}`).join(',')}}`;
}

export function canonicalCardPayload(row) {
  return {
    slug: row.slug,
    cohort: row.cohort,
    prior_class: row.prior_class,
    weight: Number(row.weight),
    family: row.family,
    hypothesis: row.hypothesis,
    sign: row.sign,
    target: row.target,
    frozen_exit: row.frozen_exit ?? null,
    payoff_shape: row.payoff_shape,
    sessions: row.sessions,
    roots: Array.isArray(row.roots) ? [...row.roots] : [],
    mde_usd: Number(row.mde_usd),
    n_max_sessions: Number(row.n_max_sessions),
    kill_rule: row.kill_rule,
    next_step_tree: row.next_step_tree ?? null,
  };
}

export function computeFreezeHash(cardRow, preregContent) {
  const payload = `${stableStringify(canonicalCardPayload(cardRow))}\n---\n${preregContent}`;
  return crypto.createHash('sha256').update(payload, 'utf8').digest('hex');
}

export function isPreregFrozen(preregContent) {
  return /^(?:\*\*)?Status:(?:\*\*)?\s*(?:\*\*)?FROZEN\b/m.test(preregContent);
}

function validateCandidateInput(input) {
  if (!input || typeof input !== 'object') throw new Error('Candidate input must be an object');
  const reqText = ['slug', 'cohort', 'family', 'hypothesis', 'sign', 'target', 'kill_rule'];
  for (const k of reqText) {
    if (typeof input[k] !== 'string' || !input[k].trim()) {
      throw new Error(`Missing or empty required string field: ${k}`);
    }
  }
  if (!/^[a-z0-9][a-z0-9_-]{1,80}$/i.test(input.slug)) {
    throw new Error(`Invalid slug format: ${input.slug}`);
  }
  if (!PRIOR_CLASSES.includes(input.prior_class)) {
    throw new Error(`prior_class must be one of ${PRIOR_CLASSES.join(', ')}`);
  }
  const weight = input.weight != null ? Number(input.weight) : DEFAULT_WEIGHTS[input.prior_class];
  if (!Number.isFinite(weight) || weight <= 0) {
    throw new Error(`weight must be > 0 (got ${input.weight})`);
  }
  if (!SESSIONS_ALLOWED.includes(input.sessions)) {
    throw new Error(`sessions must be one of ${SESSIONS_ALLOWED.join(', ')}`);
  }
  const roots = Array.isArray(input.roots) ? input.roots.map((r) => String(r).trim()).filter(Boolean) : [];
  if (roots.length === 0) {
    throw new Error('roots must be a non-empty array of symbols (e.g. ["NQ", "ES"])');
  }
  const mdeUsd = Number(input.mde_usd);
  if (!Number.isFinite(mdeUsd) || mdeUsd <= 0) {
    throw new Error(`mde_usd must be > 0 (got ${input.mde_usd})`);
  }
  const nMax = Number(input.n_max_sessions);
  if (!Number.isInteger(nMax) || nMax <= 0) {
    throw new Error(`n_max_sessions must be a positive integer (got ${input.n_max_sessions})`);
  }

  let frozenExit = input.frozen_exit ?? null;
  if (typeof frozenExit === 'string') {
    frozenExit = JSON.parse(frozenExit);
  }
  const targetPts = input.target_pts ?? frozenExit?.target_pts ?? frozenExit?.targetPts ?? null;
  const stopPts = input.stop_pts ?? frozenExit?.stop_pts ?? frozenExit?.stopPts ?? null;
  let payoffShape;
  if (targetPts != null || stopPts != null) {
    payoffShape = payoffShapeFromExit(targetPts, stopPts);
  } else if (input.payoff_shape != null) {
    if (!PAYOFF_SHAPES.includes(input.payoff_shape)) {
      throw new Error(`payoff_shape must be one of ${PAYOFF_SHAPES.join(', ')}`);
    }
    payoffShape = input.payoff_shape;
  } else {
    payoffShape = 'left';
  }

  let nextStepTree = input.next_step_tree ?? null;
  if (typeof nextStepTree === 'string') {
    try { nextStepTree = JSON.parse(nextStepTree); } catch { /* keep as JSON string value */ }
  }

  return {
    slug: input.slug.trim(),
    cohort: input.cohort.trim(),
    prior_class: input.prior_class,
    weight,
    family: input.family.trim(),
    hypothesis: input.hypothesis.trim(),
    sign: input.sign.trim(),
    target: input.target.trim(),
    frozen_exit: frozenExit,
    payoff_shape: payoffShape,
    sessions: input.sessions,
    roots,
    mde_usd: mdeUsd,
    n_max_sessions: nMax,
    look_id: input.look_id != null ? Number(input.look_id) : null,
    claim_slug: input.claim_slug ? String(input.claim_slug).trim() : null,
    kill_rule: input.kill_rule.trim(),
    next_step_tree: nextStepTree,
  };
}

async function withTx(schema, fn) {
  const s = assertSchema(schema);
  const client = await getClient();
  try {
    await client.query('BEGIN');
    await client.query(`SET LOCAL search_path TO ${s}, public`);
    const res = await fn(client, s);
    await client.query('COMMIT');
    return res;
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

export async function addCandidate(input, { by = 'system', note = 'initial intake', schema = 'public' } = {}) {
  const v = validateCandidateInput(input);
  return withTx(schema, async (client) => {
    const ins = await client.query(
      `INSERT INTO mining_candidates (
        slug, cohort, prior_class, weight, family, hypothesis, sign, target,
        frozen_exit, payoff_shape, sessions, roots, mde_usd, n_max_sessions,
        stage, look_id, claim_slug, kill_rule, next_step_tree
      ) VALUES (
        $1, $2, $3, $4, $5, $6, $7, $8,
        $9::jsonb, $10, $11, $12::text[], $13, $14,
        'INTAKE', $15, $16, $17, $18::jsonb
      ) RETURNING *`,
      [
        v.slug, v.cohort, v.prior_class, v.weight, v.family, v.hypothesis, v.sign, v.target,
        v.frozen_exit == null ? null : JSON.stringify(v.frozen_exit),
        v.payoff_shape, v.sessions, v.roots, v.mde_usd, v.n_max_sessions,
        v.look_id, v.claim_slug, v.kill_rule,
        v.next_step_tree == null ? null : JSON.stringify(v.next_step_tree),
      ],
    );
    const row = ins.rows[0];
    await client.query(
      `INSERT INTO mining_candidate_history (candidate_id, from_stage, to_stage, by, note)
       VALUES ($1, NULL, 'INTAKE', $2, $3)`,
      [row.id, by, note],
    );
    return row;
  });
}

export async function freezeCandidate(
  slug,
  preregPath,
  { by = 'system', note = 'frozen prereg', schema = 'public' } = {},
) {
  if (!slug) throw new Error('slug is required');
  if (!preregPath) throw new Error('preregPath is required to compute freeze_hash');
  const resolved = path.resolve(preregPath);
  if (!fs.existsSync(resolved)) throw new Error(`Prereg file not found: ${resolved}`);
  const preregContent = fs.readFileSync(resolved, 'utf8');

  return withTx(schema, async (client) => {
    const cur = await client.query('SELECT * FROM mining_candidates WHERE slug = $1 FOR UPDATE', [slug]);
    if (cur.rows.length === 0) throw new Error(`Candidate not found: ${slug}`);
    const row = cur.rows[0];
    if (row.stage !== 'DRY_OK') {
      throw new Error(`Cannot freeze candidate ${slug} from stage ${row.stage} (must be DRY_OK)`);
    }
    const freezeHash = computeFreezeHash(row, preregContent);
    const upd = await client.query(
      `UPDATE mining_candidates
       SET freeze_hash = $1, stage = 'FROZEN', updated_at = NOW()
       WHERE id = $2
       RETURNING *`,
      [freezeHash, row.id],
    );
    await client.query(
      `INSERT INTO mining_candidate_history (candidate_id, from_stage, to_stage, by, note)
       VALUES ($1, $2, 'FROZEN', $3, $4)`,
      [row.id, row.stage, by, `${note} (sha256:${freezeHash.slice(0, 12)})`],
    );
    return upd.rows[0];
  });
}

export async function moveStage(
  slug,
  toStage,
  { by = 'system', note = null, lookId = null, claimSlug = null, preregPath = null, schema = 'public' } = {},
) {
  if (!slug) throw new Error('slug is required');
  if (!STAGES.includes(toStage)) throw new Error(`Invalid target stage: ${toStage}`);

  return withTx(schema, async (client) => {
    const cur = await client.query('SELECT * FROM mining_candidates WHERE slug = $1 FOR UPDATE', [slug]);
    if (cur.rows.length === 0) throw new Error(`Candidate not found: ${slug}`);
    const row = cur.rows[0];
    const allowed = VALID_TRANSITIONS[row.stage] || [];
    if (!allowed.includes(toStage)) {
      throw new Error(`Illegal stage move for ${slug}: ${row.stage} -> ${toStage}`);
    }
    if (toStage === 'FROZEN' && !row.freeze_hash) {
      throw new Error(`Cannot move ${slug} to FROZEN without freeze_hash (use freezeCandidate)`);
    }

    const effectiveLookId = lookId != null ? Number(lookId) : row.look_id;
    if (toStage === 'FORWARD') {
      if (!Number.isInteger(effectiveLookId) || effectiveLookId <= 0) {
        throw new Error(`Cannot move ${slug} to FORWARD without a valid look_id`);
      }
      if (!preregPath) {
        throw new Error(`Cannot move ${slug} to FORWARD without preregPath to verify 'Status: FROZEN'`);
      }
      const resolved = path.resolve(preregPath);
      if (!fs.existsSync(resolved)) throw new Error(`Prereg file not found: ${resolved}`);
      const preregContent = fs.readFileSync(resolved, 'utf8');
      if (!isPreregFrozen(preregContent)) {
        throw new Error(`Cannot move ${slug} to FORWARD: prereg ${preregPath} does not have 'Status: FROZEN'`);
      }
    }

    const upd = await client.query(
      `UPDATE mining_candidates
       SET stage = $1,
           look_id = COALESCE($2, look_id),
           claim_slug = COALESCE($3, claim_slug),
           updated_at = NOW()
       WHERE id = $4
       RETURNING *`,
      [toStage, effectiveLookId, claimSlug, row.id],
    );
    await client.query(
      `INSERT INTO mining_candidate_history (candidate_id, from_stage, to_stage, by, note)
       VALUES ($1, $2, $3, $4, $5)`,
      [row.id, row.stage, toStage, by, note],
    );
    return upd.rows[0];
  });
}

export async function listCandidates({ stage = null, cohort = null, schema = 'public' } = {}) {
  return withTx(schema, async (client) => {
    const clauses = [];
    const params = [];
    if (stage) {
      params.push(stage);
      clauses.push(`stage = $${params.length}`);
    }
    if (cohort) {
      params.push(cohort);
      clauses.push(`cohort = $${params.length}`);
    }
    const where = clauses.length ? `WHERE ${clauses.join(' AND ')}` : '';
    const res = await client.query(
      `SELECT * FROM mining_candidates ${where} ORDER BY created_at ASC, id ASC`,
      params,
    );
    return res.rows;
  });
}

// Amend a card BEFORE freeze (INTAKE / DRY_OK only): a redesign after a design critique (e.g. J211 for C5). slug, cohort,
// prior_class and weight are fixed at intake (no class shopping after seeing data); everything else is re-validated as at add.
// The history row lists the changed fields. After freeze the card is immutable: a change is a new candidate.
export const AMENDABLE = ['family', 'hypothesis', 'sign', 'target', 'frozen_exit', 'payoff_shape', 'sessions', 'roots', 'mde_usd',
  'n_max_sessions', 'kill_rule', 'next_step_tree'];
export async function amendCandidate(slug, patch, { by = 'system', note = 'amend before freeze', schema = 'public' } = {}) {
  if (!slug) throw new Error('slug is required');
  const bad = Object.keys(patch || {}).filter((k) => !AMENDABLE.includes(k));
  if (bad.length) throw new Error(`not amendable: ${bad.join(', ')} (allowed: ${AMENDABLE.join(', ')})`);
  return withTx(schema, async (client) => {
    const cur = await client.query('SELECT * FROM mining_candidates WHERE slug = $1 FOR UPDATE', [slug]);
    if (cur.rows.length === 0) throw new Error(`Candidate not found: ${slug}`);
    const row = cur.rows[0];
    if (!['INTAKE', 'DRY_OK'].includes(row.stage)) throw new Error(`Cannot amend ${slug} at stage ${row.stage} (INTAKE / DRY_OK only)`);
    const v = validateCandidateInput({ ...row, ...patch, weight: row.weight });
    const changed = AMENDABLE.filter((k) => stableStringify(v[k]) !== stableStringify(row[k] == null ? null : (k === 'mde_usd' ? Number(row[k]) : row[k])));
    const upd = await client.query(
      `UPDATE mining_candidates SET family = $1, hypothesis = $2, sign = $3, target = $4, frozen_exit = $5::jsonb, payoff_shape = $6,
         sessions = $7, roots = $8::text[], mde_usd = $9, n_max_sessions = $10, kill_rule = $11, next_step_tree = $12::jsonb, updated_at = NOW()
       WHERE id = $13 RETURNING *`,
      [v.family, v.hypothesis, v.sign, v.target, v.frozen_exit == null ? null : JSON.stringify(v.frozen_exit), v.payoff_shape,
        v.sessions, v.roots, v.mde_usd, v.n_max_sessions, v.kill_rule, v.next_step_tree == null ? null : JSON.stringify(v.next_step_tree), row.id],
    );
    await client.query(
      `INSERT INTO mining_candidate_history (candidate_id, from_stage, to_stage, by, note) VALUES ($1, $2, $2, $3, $4)`,
      [row.id, row.stage, by, `${note} (changed: ${changed.join(', ') || 'nothing'})`],
    );
    return upd.rows[0];
  });
}

export async function getHistory(slug, { schema = 'public' } = {}) {
  return withTx(schema, async (client) => {
    const res = await client.query(
      `SELECT h.* FROM mining_candidate_history h
       JOIN mining_candidates c ON c.id = h.candidate_id
       WHERE c.slug = $1
       ORDER BY h.at ASC, h.id ASC`,
      [slug],
    );
    return res.rows;
  });
}

function parseArgs(argv) {
  const [cmd, ...rest] = argv;
  const opts = {};
  for (let i = 0; i < rest.length; i += 1) {
    const a = rest[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      const v = rest[i + 1] && !rest[i + 1].startsWith('--') ? rest[++i] : 'true';
      opts[k] = v;
    }
  }
  return { cmd, opts };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const { cmd, opts } = parseArgs(process.argv.slice(2));
  const schema = opts.schema || 'public';
  try {
    if (cmd === 'add') {
      const input = opts.file ? JSON.parse(fs.readFileSync(opts.file, 'utf8')) : JSON.parse(opts.json || '{}');
      const row = await addCandidate(input, { by: opts.by || 'cli', note: opts.note || 'cli add', schema });
      console.log(JSON.stringify(row, null, 2));
    } else if (cmd === 'freeze') {
      const row = await freezeCandidate(opts.slug, opts.prereg, {
        by: opts.by || 'cli',
        note: opts.note || 'cli freeze',
        schema,
      });
      console.log(JSON.stringify(row, null, 2));
    } else if (cmd === 'move') {
      const row = await moveStage(opts.slug, opts.to, {
        by: opts.by || 'cli',
        note: opts.note || null,
        lookId: opts['look-id'] ? Number(opts['look-id']) : null,
        claimSlug: opts['claim-slug'] || null,
        preregPath: opts.prereg || null,
        schema,
      });
      console.log(JSON.stringify(row, null, 2));
    } else if (cmd === 'amend') {
      const patch = opts.file ? JSON.parse(fs.readFileSync(opts.file, 'utf8')) : JSON.parse(opts.json || '{}');
      const row = await amendCandidate(opts.slug, patch, { by: opts.by || 'cli', note: opts.note || 'cli amend before freeze', schema });
      console.log(JSON.stringify(row, null, 2));
    } else if (cmd === 'list') {
      const rows = await listCandidates({ stage: opts.stage || null, cohort: opts.cohort || null, schema });
      console.log(JSON.stringify(rows, null, 2));
    } else if (cmd === 'history') {
      const rows = await getHistory(opts.slug, { schema });
      console.log(JSON.stringify(rows, null, 2));
    } else {
      console.error('Usage: registry.mjs <add|amend|freeze|move|list|history> [options]');
      process.exit(2);
    }
    process.exit(0);
  } catch (err) {
    console.error('ERROR:', err.message);
    process.exit(1);
  }
}
