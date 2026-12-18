#!/usr/bin/env node
/**
 * The miner's conveyor, v1 (docs/EDGE_MINER_PROTOCOL_20261217.md section 12 item 3; edge machine build item 2b).
 *
 * Nightly, no person, outcome-blind:
 *   1. PARK AT LIMIT: a FORWARD candidate whose sessions since it entered FORWARD reach its n_max_sessions moves to PARKED
 *      ("no edge of mde_usd or more"), which frees its slot. Sessions = distinct RTH dates in price_bars_primary since the move.
 *   2. SLOTS: recount the pool with slot_count.mjs (the 8-slot cap, co-024) and report free slots.
 *   3. QUEUE: list cards waiting at INTAKE / DRY_OK / FROZEN / SCREEN (oldest first) and how many a free slot could take.
 *      v1 does NOT move a card into FORWARD: that needs a per-card forward logger, and the slot pool is over cap
 *      (decision miner_slot_pool_over_cap_20261218). It flags 'ready to fill' instead.
 *   4. SELF-TEST GATE: a red monthly self-test (scratch/mining/selftest_latest.json, protocol section 7) stops every move and raises the status.
 *   5. HEARTBEAT: live_attestations 'edge_machine_miner' + reports/edge_machine/miner_latest.json (weekly page section C reads it).
 * Usage: node scripts/mining/conveyor.mjs [--dry]
 */
import fs from 'fs';
import path from 'path';
import { execFileSync } from 'child_process';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';
import { listCandidates, getHistory, moveStage } from './registry.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const dry = process.argv.includes('--dry');
const WAITING = ['INTAKE', 'DRY_OK', 'FROZEN', 'SCREEN'];

async function sessionsSince(isoDate) {
  const r = await query(`SELECT COUNT(DISTINCT ts::date)::int AS n FROM price_bars_primary WHERE ts >= $1::date AND ts < (CURRENT_DATE + 1)
                         AND ts::time >= '09:30' AND ts::time < '16:00'`, [isoDate]);
  return r.rows[0].n;
}

export async function conveyor({ write = true } = {}) {
  const out = { parked: [], forward: [], waiting: [], selftest: null, slots: null, ready_to_fill: 0, status: 'OK', notes: [] };
  const st = (() => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, 'scratch', 'mining', 'selftest_latest.json'), 'utf8')); } catch { return null; } })();
  out.selftest = st ? { ok: !!st.ok, at: st.at } : { ok: null, at: null };
  const red = st && st.ok === false;
  if (red) { out.status = 'RED_SELFTEST'; out.notes.push('a self-test failed: no candidate moves (protocol section 7)'); }

  for (const c of await listCandidates({ stage: 'FORWARD' })) {
    const hist = await getHistory(c.slug); const entered = [...hist].reverse().find((h) => h.to_stage === 'FORWARD');
    const since = entered ? String(entered.at).slice(0, 10) : null; const n = since ? await sessionsSince(since) : null;
    const atLimit = n != null && c.n_max_sessions != null && n >= c.n_max_sessions;
    out.forward.push({ slug: c.slug, sessions: n, limit: c.n_max_sessions, at_limit: atLimit });
    if (atLimit && !red) {
      if (write) await moveStage(c.slug, 'PARKED', { by: 'conveyor', note: `session limit ${c.n_max_sessions} reached without a pass: no edge of $${c.mde_usd} or more` });
      out.parked.push(c.slug);
    }
  }
  for (const s of WAITING) for (const c of await listCandidates({ stage: s })) out.waiting.push({ slug: c.slug, stage: s, prior_class: c.prior_class, created: String(c.created_at).slice(0, 10) });
  out.waiting.sort((a, b) => a.created.localeCompare(b.created));

  try {
    const tmp = path.join(ROOT, 'scratch', 'mining', 'slot_state.json');
    execFileSync('node', ['scripts/mining/slot_count.mjs', '--out', tmp], { cwd: ROOT, stdio: 'ignore' });
    const s = JSON.parse(fs.readFileSync(tmp, 'utf8')); out.slots = { used: s.used, cap: s.cap, free: s.free, over_cap: s.over_cap };
  } catch (e) { out.slots = null; out.notes.push(`slot count failed: ${e.message}`); if (out.status === 'OK') out.status = 'ERROR'; }
  out.ready_to_fill = out.slots && !red ? Math.min(out.slots.free, out.waiting.filter((w) => w.stage === 'FROZEN' || w.stage === 'SCREEN').length) : 0;
  if (out.ready_to_fill > 0) out.notes.push(`${out.ready_to_fill} frozen card(s) can take a free slot: v1 flags it, a person starts the forward logger`);
  if (out.slots && out.slots.free <= 0) out.notes.push(`no free slot (${out.slots.used} of ${out.slots.cap}): the generator stays at its outcome-blind stages`);
  out.updated = new Date().toISOString();
  if (write) {
    const f = path.join(ROOT, 'reports', 'edge_machine', 'miner_latest.json'); fs.mkdirSync(path.dirname(f), { recursive: true });
    fs.writeFileSync(f + '.tmp', JSON.stringify(out, null, 1)); fs.renameSync(f + '.tmp', f);
    await query(`INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES (CURRENT_DATE, 'edge_machine_miner', $1, $2::jsonb)
      ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()`,
    [out.status === 'OK' ? 'OK' : (out.status === 'RED_SELFTEST' ? 'DIVERGENCE' : 'ERROR'), JSON.stringify({ parked: out.parked, waiting: out.waiting.length, slots: out.slots, ready: out.ready_to_fill })]);
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  conveyor({ write: !dry }).then((o) => { console.log(JSON.stringify(o, null, 1)); process.exit(0); })
    .catch((e) => { console.error('[conveyor] failed:', e.message); process.exit(1); });
}
