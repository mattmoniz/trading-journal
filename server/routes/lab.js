import express from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { getMoveOutlookSafe } from '../services/moveOutlook.js';

// Research Lab P1 (docs/RESEARCH_LAB_DESIGN_20261204.md v2): read-only, no daemon. Serves the nightly catalog built by
// scripts/lab/build_catalog.mjs (public/lab_catalog.json), the blind registry, and the hub's "today" readings
// (public/lab_today.json from scripts/lab/today_readings.py + the live move outlook). Files are re-read only when their mtime changes.
//   GET /api/lab/catalog       list: every card with long text cut to a preview (phone-sized)
//   GET /api/lab/catalog/:id   one card in full
//   GET /api/lab/today         daily lean per root + live T5A / day-size outlook
const router = express.Router();
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const CATALOG = path.join(ROOT, 'public/lab_catalog.json');
const TODAY = path.join(ROOT, 'public/lab_today.json');
const PREVIEW = 260;

const _files = new Map();
function readJsonCached(p) {
  let st;
  try { st = fs.statSync(p); } catch { return null; }
  const hit = _files.get(p);
  if (hit && hit.mtimeMs === st.mtimeMs) return hit.data;
  const data = JSON.parse(fs.readFileSync(p, 'utf8'));
  _files.set(p, { mtimeMs: st.mtimeMs, data, list: null });
  return data;
}
const cut = (s) => (!s ? '' : (s.length > PREVIEW ? `${s.slice(0, PREVIEW).trim()}…` : s));

function listView(cat) {
  const hit = _files.get(CATALOG);
  if (hit?.list) return hit.list;
  const list = {
    generatedAt: cat.generatedAt, registerMtime: cat.registerMtime, source: cat.source, summary: cat.summary,
    rows: cat.rows.map((r) => ({
      id: r.id, row: r.row, title: r.title, question: r.question ? cut(r.question) : null, status: cut(r.status), chip: r.chip, chipWhy: r.chipWhy,
      lead: r.lead, blind: r.blind.map((b) => b.label), topics: r.topics, instruments: r.instruments, dates: r.dates,
      nClaims: r.claims.length, nLooks: r.looks.length, nDocs: r.docs.length,
    })),
  };
  if (hit) hit.list = list;
  return list;
}

router.get('/lab/catalog', (req, res) => {
  try {
    const cat = readJsonCached(CATALOG);
    if (!cat) return res.status(503).json({ error: 'catalog not built yet: node scripts/lab/build_catalog.mjs' });
    res.json(listView(cat));
  } catch (err) {
    console.error('[lab/catalog]', err.message);
    res.status(500).json({ error: err.message });
  }
});

router.get('/lab/catalog/:id', (req, res) => {
  try {
    const cat = readJsonCached(CATALOG);
    if (!cat) return res.status(503).json({ error: 'catalog not built yet' });
    const row = cat.rows.find((r) => r.id === String(req.params.id));
    if (!row) return res.status(404).json({ error: 'no such register row' });
    res.json({ generatedAt: cat.generatedAt, row });
  } catch (err) {
    console.error('[lab/catalog/:id]', err.message);
    res.status(500).json({ error: err.message });
  }
});

router.get('/lab/today', async (req, res) => {
  try {
    const [today, outlook] = [readJsonCached(TODAY), await getMoveOutlookSafe()];
    res.json({ generatedAt: new Date().toISOString(), dailyLean: today?.dailyLean ?? null, dailyLeanBuiltAt: today?.generatedAt ?? null, moveOutlook: outlook });
  } catch (err) {
    console.error('[lab/today]', err.message);
    res.status(500).json({ error: err.message });
  }
});

export default router;
