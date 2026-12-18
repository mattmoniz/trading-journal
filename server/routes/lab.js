import express from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { getMoveOutlookSafe } from '../services/moveOutlook.js';
import { flagDecision } from '../../scripts/flag_decision.mjs';

// Research Lab P1 (docs/RESEARCH_LAB_DESIGN_20261204.md v2): read-only, no daemon. Serves the nightly catalog built by
// scripts/lab/build_catalog.mjs (public/lab_catalog.json), the blind registry, and the hub's "today" readings
// (public/lab_today.json from scripts/lab/today_readings.py + the live move outlook). Files are re-read only when their mtime changes.
//   GET /api/lab/catalog       list: every card with long text cut to a preview (phone-sized)
//   GET /api/lab/catalog/:id   one card in full
//   GET /api/lab/today         daily lean per root + live T5A / day-size outlook
// P2: GET /api/lab/q/<health|meta|bars|iv|cot|fires/counts>  proxied to the lab-query sidecar (127.0.0.1:3009, scripts/lab/lab_query.py);
//       503 with a reason when the sidecar is down or the machine is short of memory (cv-103 / cv-136); identical in-flight requests share
//       one upstream call (cv-046) and answers are cached per store build.
//     POST /api/lab/request      "Send to Claude": writes scratch/lab/requests/<stamp>.json and raises one OPEN_DECISION (shown at session start)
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

// ---- P2: sidecar proxy ----
const SIDECAR = 'http://127.0.0.1:3009';
const Q_PATHS = new Set(['health', 'meta', 'bars', 'iv', 'cot', 'va', 'fires/counts', 'factors', 'explore', 'strategy', 'sandbox_meta', 'sandbox', 'gauntlet_meta', 'gauntlet']);
// /explore (P4 Factor Explorer) scores a factor on the EXPLORE window: the sidecar logs it as a Lab trial first, one run at a time (~5-10 s)
const SLOW_PATHS = { explore: 90000, strategy: 180000, gauntlet_meta: 45000, gauntlet: 45000 };   // strategy: 40 B0 replays, ~1 min
const MIN_AVAILABLE_MB = 1500;
const _inflight = new Map();
const _qcache = new Map();          // key = build id + url -> body; cleared when the build changes
let _build = { id: null, at: 0 };

function memAvailableMb() {
  try {
    const m = fs.readFileSync('/proc/meminfo', 'utf8').match(/MemAvailable:\s+(\d+) kB/);
    return m ? Math.round(Number(m[1]) / 1024) : null;
  } catch { return null; }
}

async function upstream(pathAndQuery, timeoutMs = 15000) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(`${SIDECAR}/${pathAndQuery}`, { signal: ctl.signal });
    const body = await r.text();
    return { status: r.status, body };
  } finally { clearTimeout(t); }
}

async function buildId() {
  if (_build.id && Date.now() - _build.at < 60000) return _build.id;
  const h = await upstream('health', 3000);
  const id = h.status === 200 ? JSON.parse(h.body).build_id : null;
  if (id !== _build.id) _qcache.clear();
  _build = { id, at: Date.now() };
  return id;
}

router.get(/^\/lab\/q\/(.+)$/, async (req, res) => {
  const p = req.params[0];
  if (!Q_PATHS.has(p)) return res.status(404).json({ error: 'no such lab query' });
  const avail = memAvailableMb();
  if (p !== 'health' && avail != null && avail < MIN_AVAILABLE_MB) {
    return res.status(503).json({ error: `Lab queries paused: only ${avail} MB of memory free (needs ${MIN_AVAILABLE_MB})`, reason: 'LOW_MEMORY' });
  }
  const qs = req.originalUrl.includes('?') ? req.originalUrl.slice(req.originalUrl.indexOf('?')) : '';
  try {
    const id = await buildId();
    const key = `${id}|${p}${qs}`;
    if (p !== 'health' && _qcache.has(key)) return res.type('json').send(_qcache.get(key));
    if (!_inflight.has(key)) {
      const prom = upstream(`${p}${qs}`, SLOW_PATHS[p] || 15000);
      _inflight.set(key, prom);
      prom.finally(() => _inflight.delete(key)).catch(() => {});
    }
    const r = await _inflight.get(key);
    if (r.status === 200 && p !== 'health') {
      if (_qcache.size > 300) _qcache.delete(_qcache.keys().next().value);
      _qcache.set(key, r.body);
    }
    res.status(r.status).type('json').send(r.body);
  } catch (err) {
    res.status(503).json({ error: `Lab query service unavailable (${err.name === 'AbortError' ? 'timeout' : err.message}); systemctl --user status lab-query`, reason: 'SIDECAR_DOWN' });
  }
});

// ---- P2: Send to Claude ----
const REQ_DIR = path.join(ROOT, 'scratch/lab/requests');
const clip = (v, n) => String(v ?? '').slice(0, n);
router.post('/lab/request', async (req, res) => {
  try {
    const b = req.body || {};
    const question = clip(b.question, 2000).trim();
    if (question.length < 10) return res.status(400).json({ error: 'Write the question in a sentence or two (at least 10 characters).' });
    const now = new Date();
    const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\..+/, '');
    const rec = {
      stamp, createdAt: now.toISOString(), question, details: clip(b.details, 4000), source: clip(b.source || 'lab', 80),
      config: b.config && typeof b.config === 'object' ? b.config : null, status: 'NEW',
      rule: 'A Lab request is a prompt for a pre-registered test (design v2 section 5.8): Claude writes the prereg, logs the look, and asks before any sealed or vault window or anything live.',
    };
    fs.mkdirSync(REQ_DIR, { recursive: true });
    const file = path.join(REQ_DIR, `${stamp}.json`);
    fs.writeFileSync(file, JSON.stringify(rec, null, 1));
    const rel = path.relative(ROOT, file);
    await flagDecision({
      slug: `lab_request_${stamp}`.slice(0, 60),
      decisionText: `Research Lab request from the user (${now.toISOString().slice(0, 16)}Z): "${question.slice(0, 300)}". Full request: ${rel}. Next: draft a prereg (family, window, MDE, placebo) and confirm with the user before any look.`,
      sourceFile: rel, priority: 'MEDIUM',
    });
    res.json({ ok: true, file: rel, message: 'Sent. Claude will see it at the start of the next session (open decisions) and draft a proper test.' });
  } catch (err) {
    console.error('[lab/request]', err.message);
    res.status(500).json({ error: err.message });
  }
});

// ---- P5: CONFIRM request (design v2 section 5.6, deviation logged in the design build log) ----
// The page FREEZES a WORTH TESTING config and files it; it never spends held-back data itself. Claude runs the one-shot (sealed year via
// spendSealedLook for market rules, a forward tournament challenger slot for setup rules) only after the user's go in a session (hr-023).
// Near-identical configs are refused: the same factor, or a factor in the same correlated group, already filed for that domain.
const CONFIRM_DIR = path.join(ROOT, 'scratch/lab/confirms');
const CORRELATED = [['vix_level', 'vix1d_vix', 'vix_change_5d'], ['va4h_migration', 'va4h_acceptance']];
const groupOf = (f) => (CORRELATED.find((g) => g.includes(f)) || [f]);
router.post('/lab/confirm', async (req, res) => {
  try {
    const b = req.body || {};
    const cfg = b.config && typeof b.config === 'object' ? b.config : null;
    if (!cfg || !['market_explore', 'setups_recent'].includes(cfg.domain) || !/^[a-z0-9_]{1,40}$/.test(String(cfg.factor || ''))) {
      return res.status(400).json({ error: 'A CONFIRM needs the frozen config of a Lab result.' });
    }
    if (b.verdict !== 'WORTH TESTING') return res.status(400).json({ error: 'Only a WORTH TESTING result can be sent to CONFIRM.' });
    fs.mkdirSync(CONFIRM_DIR, { recursive: true });
    const group = groupOf(cfg.factor);
    for (const fn of fs.readdirSync(CONFIRM_DIR).filter((x) => x.endsWith('.json'))) {
      const prev = JSON.parse(fs.readFileSync(path.join(CONFIRM_DIR, fn), 'utf8'));
      if (prev.config?.domain === cfg.domain && group.includes(prev.config?.factor)) {
        return res.status(409).json({ error: `Refused: ${prev.config.factor} (${cfg.domain}) already went to CONFIRM on ${String(prev.createdAt).slice(0, 10)}; a near-identical config would spend the held-back data twice.`, file: path.relative(ROOT, path.join(CONFIRM_DIR, fn)) });
      }
    }
    const now = new Date();
    const hash = clip(b.configHash, 40).replace(/[^a-f0-9]/g, '') || 'nohash';
    const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\..+/, '');
    const target = cfg.domain === 'market_explore'
      ? 'one-shot on the SEALED year 2025-05-17..2026-06-14 via spendSealedLook (one spend per family), same engine and config hash'
      : 'a forward tournament challenger slot (queue amendment), judged on days the Lab has not shown';
    const rec = { stamp, createdAt: now.toISOString(), status: 'AWAITING_USER_GO', kind: clip(b.kind, 20), config: cfg, configHash: hash,
      verdict: b.verdict, summary: clip(b.summary, 2000), target,
      rule: 'Frozen by the user from the Lab. Claude writes the prereg (pass rule = the Lab verdict rules, fixed now), asks the user, and only then spends the held-back data ONCE.' };
    const file = path.join(CONFIRM_DIR, `${stamp}_${hash.slice(0, 8)}.json`);
    fs.writeFileSync(file, JSON.stringify(rec, null, 1));
    const rel = path.relative(ROOT, file);
    await flagDecision({
      slug: `lab_confirm_${stamp}`.slice(0, 60),
      decisionText: `Research Lab CONFIRM filed (${now.toISOString().slice(0, 16)}Z): ${cfg.domain} ${cfg.factor} (${clip(b.summary, 200)}). Target: ${target}. Frozen config: ${rel}. Needs the user's go before any held-back data is spent.`,
      sourceFile: rel, priority: 'HIGH',
    });
    res.json({ ok: true, file: rel, message: 'Frozen and filed. Claude will write the one-shot test plan and ask you before it spends any held-back data.' });
  } catch (err) {
    console.error('[lab/confirm]', err.message);
    res.status(500).json({ error: err.message });
  }
});

export default router;
