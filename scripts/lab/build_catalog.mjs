// Research Lab catalog (P1, docs/RESEARCH_LAB_DESIGN_20261204.md v2 sections 2 + 3b): every improvement-register row as one Test Library
// card, joined to its looks (research_looks), claims (RESEARCH_CLAIM via listClaims) and docs, with a status chip and the blind overlay.
// Writes public/lab_catalog.json (served by GET /api/lab/catalog) and public/lab_blind_registry.json (the Python side of P2 reads it).
// Reads NO outcome labels and computes nothing: it copies text and structured claim fields (hr-019: numbers only from claims; register
// prose is shown as narrative). Usage: node scripts/lab/build_catalog.mjs [--out public/lab_catalog.json]   (nightly; safe to run any time)
import fs from 'fs';
import path from 'path';
import { query } from '../../server/db.js';
import { listClaims } from '../record_claim.mjs';
import { parseRegister, plainTitle } from '../lib/researchBoard.mjs';
import { classifyStatus, topicsOf, instrumentsOf, userQuote, datesOf, refsOf } from '../lib/registerStatus.mjs';
import { loadBlindRegistry, blindRows } from '../lib/blindRegistry.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const REGISTER = path.join(ROOT, 'docs/IMPROVEMENT_REGISTER_20261104.md');
const OVERRIDES = path.join(ROOT, 'scripts/lab/chip_overrides.json');
const BLIND_TEXT = /forward|shadow|sim1|live/i;
// A claim about a historical window (or a registration with no result) is not a forward result, even on a blind row.
const HISTORICAL_TEXT = /sealed|explore|vault|history|replay|backtest|NO RESULT|never.read|registered at its start/i;

const strip = (s) => String(s || '').replace(/\*\*/g, '').trim();

// Pure: register rows + joins -> catalog rows (unit-tested in scripts/lab/test_catalog.mjs).
export function buildRows(regRows, { overrides = {}, blindMap = new Map(), looksById = new Map(), claimsBySlug = new Map(), docExists = () => true } = {}) {
  const sorted = [...regRows].sort((a, b) => a.row - b.row || String(a.id).localeCompare(String(b.id)));
  return sorted.map((r) => {
    const cells = r.cells || [];
    const text = r.text;
    const cls = classifyStatus(r.status);
    const ov = overrides[r.id] || null;
    const blind = (blindMap.get(r.row) || []).map((s) => ({ key: s.key, label: s.label, since: s.since, read: s.read }));
    const refs = refsOf(text);
    const looks = refs.looks.map((n) => looksById.get(n)).filter(Boolean);
    const slugs = new Set(refs.slugs.filter((s) => claimsBySlug.has(s)));
    for (const l of looks) if (l.claim_slug && claimsBySlug.has(l.claim_slug)) slugs.add(l.claim_slug);
    const earliestBlind = blind.map((b) => b.since).filter(Boolean).sort()[0] || null;
    const claims = [...slugs].map((s) => {
      const c = claimsBySlug.get(s);
      const src = c.notes?.source_date || (c.run_date ? String(c.run_date).slice(0, 10) : null);
      // Fail closed: on a row with a blind stream, a forward-looking claim recorded after the stream started (and not about a historical
      // window) shows neither numbers nor text.
      const ctext = `${s} ${c.notes?.claim_text || ''}`;
      const hide = blind.length > 0 && BLIND_TEXT.test(ctext) && !HISTORICAL_TEXT.test(ctext) && (!earliestBlind || !src || src >= earliestBlind);
      return {
        slug: s, status: c.notes?.status || null, rigor: c.notes?.rigor_status || null, sourceDate: src, sourceFile: c.notes?.source_file || null,
        text: hide ? '(forward result: hidden until its read)' : (c.notes?.claim_text || ''),
        n: hide ? null : c.sample_size, winRate: hide ? null : c.win_rate, evPerTrade: hide ? null : c.ev_per_trade, hidden: hide,
      };
    });
    return {
      id: r.id, row: r.row, title: plainTitle(strip(r.title)), titleRaw: strip(r.title),
      question: userQuote(r.title) || userQuote(text),
      evidence: strip(cells[2]), salvage: strip(cells[3]), next: strip(cells[4]), retireIf: strip(cells[5]), status: strip(r.status),
      chip: ov?.chip || cls.chip, chipWhy: ov?.why || null, chipBasis: cls.basis, lead: cls.lead,
      blind, topics: topicsOf(`${r.title} ${text}`), instruments: instrumentsOf(text), dates: datesOf(text),
      looks: looks.map((l) => ({ id: l.id, date: l.date, family: l.family, window: l.data_window, kind: l.window_kind, outcome: l.outcome, prereg: l.prereg })),
      lookRefs: refs.looks, claims, docs: refs.docs.filter((d) => docExists(d)),
    };
  });
}

export function summarize(rows) {
  const chips = {}; const topics = {};
  for (const r of rows) {
    chips[r.chip] = (chips[r.chip] || 0) + 1;
    for (const t of r.topics) topics[t] = (topics[t] || 0) + 1;
  }
  return { total: rows.length, chips, topics, blindRows: rows.filter((r) => r.blind.length).length };
}

async function main() {
  const outArg = process.argv.indexOf('--out');
  const out = path.join(ROOT, outArg > 0 ? process.argv[outArg + 1] : 'public/lab_catalog.json');
  const md = fs.readFileSync(REGISTER, 'utf8');
  const regRows = parseRegister(md, { withSuffix: true });
  const overrides = JSON.parse(fs.readFileSync(OVERRIDES, 'utf8'));
  const blindReg = await loadBlindRegistry();
  const lk = await query(`SELECT id, logged_at::date::text AS date, family, data_window, window_kind, outcome, prereg, claim_slug FROM research_looks`);
  const looksById = new Map(lk.rows.map((l) => [Number(l.id), l]));
  const claims = await listClaims();
  const claimsBySlug = new Map(claims.map((c) => [c.slug, c]));
  const rows = buildRows(regRows, {
    overrides, blindMap: blindRows(blindReg), looksById, claimsBySlug, docExists: (d) => fs.existsSync(path.join(ROOT, d)),
  });
  const ids = rows.map((r) => r.id);
  if (new Set(ids).size !== ids.length) throw new Error('duplicate register ids');
  const payload = {
    generatedAt: new Date().toISOString(), registerMtime: fs.statSync(REGISTER).mtime.toISOString(),
    source: 'docs/IMPROVEMENT_REGISTER_20261104.md', summary: summarize(rows), rows,
  };
  fs.writeFileSync(out + '.tmp', JSON.stringify(payload));
  fs.renameSync(out + '.tmp', out);
  const breg = path.join(ROOT, 'public/lab_blind_registry.json');
  fs.writeFileSync(breg + '.tmp', JSON.stringify({ generatedAt: payload.generatedAt, streams: blindReg }, null, 1));
  fs.renameSync(breg + '.tmp', breg);
  console.log(`[lab catalog] ${rows.length} rows, chips ${JSON.stringify(payload.summary.chips)}, blind rows ${payload.summary.blindRows}, ${blindReg.length} blind streams -> ${path.relative(ROOT, out)}`);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().then(() => process.exit(0)).catch((e) => { console.error('[lab catalog] FAILED', e); process.exit(1); });
}
