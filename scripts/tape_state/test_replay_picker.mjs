/* global document, window, localStorage, fetch */
// Playwright test of scratch/tape_state/replay_picker/index.html (row 454 blind replay picker). 390x844, local http server, localStorage fallback.
// Usage: node scripts/tape_state/test_replay_picker.mjs     (foreground; ~20 s)
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DIR = path.join(ROOT, 'scratch', 'tape_state', 'replay_picker');
const PORT = 8765 + Math.floor(Math.random() * 100);
let fails = 0;
const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const srv = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1', '--directory', DIR], { stdio: 'ignore' });
await new Promise(r => setTimeout(r, 1200));
const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, acceptDownloads: true, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await page.goto(`http://127.0.0.1:${PORT}/index.html`);
  await page.waitForSelector('.dayitem');
  ok((await page.locator('.dayitem').count()) === 97, 'day list shows 97 anonymous days');
  const txt = await page.locator('#picker').innerText();
  ok(!/20\d\d-\d\d-\d\d/.test(txt) && !/day_map/.test(await page.content()), 'picker shows no date and never references day_map');
  await page.click('.dayitem[data-id="D01"]');
  await page.waitForSelector('#svg .cd');
  const dayJson = await page.evaluate(async () => (await (await fetch('data/D01.json')).json()));
  const st = () => page.evaluate(() => { const s = document.getElementById('svg'); const idx = [...s.querySelectorAll('.cd')].map(e => +e.dataset.i);
    return { cur: window.__rp.cur, a: +s.dataset.a, b: +s.dataset.b, hi: +s.dataset.hi, lo: +s.dataset.lo, rawhi: +s.dataset.rawhi, rawlo: +s.dataset.rawlo, n: idx.length, maxI: Math.max(...idx), minI: Math.min(...idx),
      clock: document.getElementById('clock').textContent }; });
  const s0 = await st();
  const first = dayJson.t.findIndex(t => t >= 55800);
  ok(s0.cur === first, `day opens at the RTH open bar (cursor ${s0.cur} == first bar with t>=09:30 ${first}); clock ${s0.clock}`);
  ok(s0.clock >= '09:30:00' && s0.clock < '09:31:30', 'clock shows ET time of session only (' + s0.clock + ')');
  ok(s0.maxI === s0.cur && s0.n === s0.b - s0.a + 1, `chart holds no bar beyond the cursor (max drawn index ${s0.maxI} == cursor ${s0.cur}, ${s0.n} bars)`);
  const rng = (st_) => { let hi = -1e18, lo = 1e18; for (let i = st_.a; i <= st_.b; i++) { hi = Math.max(hi, dayJson.h[i]); lo = Math.min(lo, dayJson.l[i]); } return [hi / 4, lo / 4]; };
  const yr = (s) => { const [h, l] = rng(s); const pad = (h - l) * 0.06; return Math.abs(s.rawhi - h) < 1e-9 && Math.abs(s.rawlo - l) < 1e-9 && Math.abs(s.hi - (h + pad)) < 1e-6 && Math.abs(s.lo - (l - pad)) < 1e-6; };
  ok(yr(s0), 'y-range equals the visible bars range +- 6% padding (computed independently from the day file)');
  // LEAK TEST: poison every bar after the cursor with absurd values; the picture must not change
  const before = await page.evaluate(() => document.getElementById('svg').innerHTML);
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; V.__bk = { h: d.h.slice(), l: d.l.slice(), s: d.s.slice(), f: d.f.slice() };
    for (let i = V.cur + 1; i < d.n; i++) { d.h[i] = 4e7; d.l[i] = -4e7; d.s[i] = 3; d.f[i] = 9e6; } window.__rp.draw(); });
  const after = await page.evaluate(() => document.getElementById('svg').innerHTML);
  ok(before === after, 'poisoned future bars (h=1e7, l=-1e7, flow=9e6) leave the drawn chart byte-identical (no autoscale / flow-scale leak)');
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; d.h = V.__bk.h; d.l = V.__bk.l; d.s = V.__bk.s; d.f = V.__bk.f; window.__rp.draw(); });
  // ---- bubbles + DOM heat + ladder: only revealed bars; poison test; ladder consistency ----
  const lay = () => page.evaluate(() => { const sv = document.getElementById('svg'), b = +sv.dataset.b, a = +sv.dataset.a;
    const hm = [...sv.querySelectorAll('.hm')].map(e => +e.dataset.i), bu = [...sv.querySelectorAll('circle.bub')].map(e => ({ i: +e.dataset.i, lots: +e.dataset.lots, r: +e.getAttribute('r') }));
    return { a, b, hm: hm.length, hmMax: Math.max(...hm), hmMin: Math.min(...hm), bu, ladRows: document.querySelectorAll('#dombody tr').length }; });
  const l0 = await lay();
  ok(l0.bu.length > 0 && l0.bu.every(x => x.i <= l0.b && x.i >= l0.a), `bubbles are drawn only for revealed bars (${l0.bu.length} circles, bars ${l0.a}..${l0.b}, cursor ${l0.b})`);
  ok(l0.hm > 0 && l0.hmMax <= l0.b && l0.hmMin >= l0.a, `DOM heat cells only for revealed bars (${l0.hm} cells)`);
  const capped = l0.bu.filter(x => x.r < 24 - 1e-6);
  ok(capped.length > 0 && capped.every(x => Math.abs(x.r * x.r / x.lots - 1.69) < 0.15), 'bubble AREA is proportional to lots (r^2 / lots constant 1.69 for every uncapped circle)');
  ok(/big orders|no 30\+ lot order/.test(await page.locator('#readout').innerText()), 'readout shows the largest buy and sell order of the bar');
  const svgA = await page.evaluate(() => document.getElementById('svg').innerHTML), domA = await page.evaluate(() => document.getElementById('dombody').innerHTML);
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; V.__lad = d.lad.slice(); V.__bub = d.bub.map(r => r.slice());
    for (let i = V.cur + 1; i < d.n; i++) { if (d.lad[i]) d.lad[i] = d.lad[i].map(() => 9999999); }
    for (const r of d.bub) if (r[0] > V.cur) { r[3] = 9e6; r[2] = r[2] + 5; } window.__rp.draw(); });
  const svgB = await page.evaluate(() => document.getElementById('svg').innerHTML), domB = await page.evaluate(() => document.getElementById('dombody').innerHTML);
  ok(svgA === svgB && domA === domB, 'poisoned later ladders (9999999) and later bubbles (9e6 lots) leave the SVG and the ladder table byte-identical');
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; d.lad = V.__lad; d.bub = V.__bub; window.__rp.draw(); });
  const ldg = await page.evaluate(() => { const V = window.__rp.V, d = V.day; let pick = -1;
    for (let i = V.cur + 1; i < d.n - 1; i++) if (d.lad[i] && d.lad[i - 1] && d.lad[i][0] === d.lad[i - 1][0] && d.lad[i][1] === d.lad[i - 1][1]) { pick = i; break; }
    V.cur = pick; window.__rp.draw();
    const rows = [...document.querySelectorAll('#dombody tr')].map(tr => [...tr.children].map(c => c.textContent)), L2 = d.lad[pick], P = d.lad[pick - 1];
    const bb = L2[0], ba = L2[0] + L2[1], tkOf = r => Math.round(+r[0] * 4);   // price rows, so empty (blank) levels keep their place
    const bid = rows.filter(r => tkOf(r) <= bb && tkOf(r) >= bb - 9).map(r => +r[1] || 0), ask = rows.filter(r => tkOf(r) >= ba && tkOf(r) <= ba + 9).map(r => +r[2] || 0);
    return { pick, nrows: rows.length, bk: d.bk[pick], ak: d.ak[pick], bidSum10: bid.reduce((x, y) => x + y, 0), askSum10: ask.reduce((x, y) => x + y, 0),
      bestBidChg: rows.find(r => r[0] === (L2[0] / 4).toFixed(2))[3], expBidChg: L2[2] - P[2] }; });
  ok(ldg.pick > 0 && ldg.nrows >= 21 && ldg.bidSum10 === ldg.bk && ldg.askSum10 === ldg.ak, `ladder at bar ${ldg.pick}: ${ldg.nrows} rows; sum of the 10 best bid levels ${ldg.bidSum10} == bidK ${ldg.bk}; 10 best ask levels ${ldg.askSum10} == askK ${ldg.ak}`);
  ok(ldg.expBidChg === 0 ? ldg.bestBidChg === '' : ldg.bestBidChg === (ldg.expBidChg > 0 ? '+' : '') + ldg.expBidChg, `ladder change at the best bid is ${JSON.stringify(ldg.bestBidChg)} (expected ${ldg.expBidChg}: + stacked, - pulled)`);
  await page.click('#btn-bub'); ok((await lay()).bu.length === 0, 'Bubbles toggle hides the circles'); await page.click('#btn-bub');
  await page.click('#btn-heat'); ok((await lay()).hm === 0, 'DOM heat toggle hides the heat cells'); await page.click('#btn-heat');
  await page.evaluate((c) => { window.__rp.V.cur = c; window.__rp.draw(); }, s0.cur);
  // ---- shelf lines + last time here + round-number note ----
  ok((await page.locator('#roundnote').innerText()).includes('Round numbers (100s / 500s / 1000s) on this page are real round numbers.'), 'the page states that round numbers are real round numbers');
  const sh = await page.evaluate(() => { const V = window.__rp.V, d = V.day, sv = document.getElementById('svg'); const out = { nOnp: d.shelf.filter(x => x[2] === 1).length, nPdp: d.shelf.filter(x => x[2] === 0).length };
    const early = d.t.findIndex(t => t > 3600), first = d.t.findIndex(t => t >= 55800), keep = V.cur;           // a bar well before 09:30, and the first bar at / after it
    V.cur = early; window.__rp.draw(); out.early = { t: d.t[early], onp: +sv.dataset.shelfOnp, pdp: +sv.dataset.shelfPdp, onpLines: sv.querySelectorAll('.shelf[data-fam="ONP"]').length };
    V.cur = first - 1; window.__rp.draw(); out.before = { t: d.t[first - 1], onp: +sv.dataset.shelfOnp, onpLines: sv.querySelectorAll('.shelf[data-fam="ONP"]').length };
    V.cur = first; window.__rp.draw(); out.at = { t: d.t[first], onp: +sv.dataset.shelfOnp, pdp: +sv.dataset.shelfPdp };
    V.cur = keep; window.__rp.draw(); return out; });
  ok(sh.nOnp > 0 && sh.nPdp > 0 && sh.early.t < 55800 && sh.early.onp === 0 && sh.early.onpLines === 0 && sh.before.t < 55800 && sh.before.onp === 0 && sh.before.onpLines === 0,
     `ONP shelf lines never appear before 09:30 (bar at ${Math.round(sh.early.t)} s and the last bar before 09:30: 0 ONP lines)`);
  ok(sh.early.pdp === sh.nPdp && sh.at.onp === sh.nOnp && sh.at.pdp === sh.nPdp, `PDP edges (${sh.nPdp}) are eligible from the first bar and ONP edges (${sh.nOnp}) from the first bar at or after 09:30`);
  const shelfN = () => page.evaluate(() => document.querySelectorAll('#svg .shelf').length);
  const shDraw = await page.evaluate(() => { const V = window.__rp.V, d = V.day; let best = -1, bi = -1;      // find a revealed-bar view where a shelf line falls inside the price range
    for (let i = V.start; i < d.n; i += 5) { V.cur = i; window.__rp.draw(); const n = document.querySelectorAll('#svg .shelf').length; if (n > best) { best = n; bi = i; } if (n >= 2) break; }
    V.cur = bi; window.__rp.draw(); return { best, bi, label: (document.querySelector('#svg .shelf + text') || {}).textContent }; });
  ok(shDraw.best > 0 && /^shelf \(thin (above|below)\)$/.test(shDraw.label), `shelf lines are drawn as thin dotted lines labelled "${shDraw.label}" (${shDraw.best} in view at bar ${shDraw.bi})`);
  await page.click('#btn-shelf'); ok((await shelfN()) === 0, 'Shelf lines toggle hides the lines'); await page.click('#btn-shelf'); ok((await shelfN()) === shDraw.best, 'Shelf lines toggle shows them again');
  const lh = await page.evaluate(() => { const V = window.__rp.V, d = V.day; const i = d.lh.findIndex((r, j) => Array.isArray(r) && j > V.start); V.cur = i; window.__rp.draw(); return { i, text: document.getElementById('lasthere').textContent, rec: d.lh[i] }; });
  ok(/^Last here (\(prior session\) )?\d\d:\d\d-\d\d:\d\d \(\d+\.\d h ago\): (passed through and paused|turned there|was already under way when the data starts, stayed) \d+ min, [\d,]+ lots in the band, delta [+-]?\d+, .*left (UP|DOWN) \d+ min after\.$/.test(lh.text) && !/20\d\d-\d\d-\d\d/.test(lh.text), 'last-time-here readout: ' + lh.text);
  const lhA = await page.evaluate(() => ({ s: document.getElementById('svg').innerHTML, r: document.getElementById('readout').textContent, l: document.getElementById('lasthere').textContent }));
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; V.__lh = d.lh.slice(); for (let i = V.cur + 1; i < d.n; i++) d.lh[i] = [1, 1, 2, 999, 999, 999, 1, 9e9, -9e9, 9999, 1, 9999, 1]; window.__rp.draw(); });
  const lhB = await page.evaluate(() => ({ s: document.getElementById('svg').innerHTML, r: document.getElementById('readout').textContent, l: document.getElementById('lasthere').textContent }));
  ok(lhA.s === lhB.s && lhA.r === lhB.r && lhA.l === lhB.l, 'poisoned later last-here records leave the SVG, the readout and the last-here line byte-identical');
  await page.evaluate(() => { const V = window.__rp.V, d = V.day; d.lh = V.__lh; V.cur = d.t.findIndex(t => t >= 55800); window.__rp.draw(); });
  // Next reveals exactly one bar
  await page.click('#btn-next');
  const s1 = await st();
  ok(s1.cur === s0.cur + 1 && s1.maxI === s1.cur && s1.b === s0.b + 1, `Next reveals exactly one more bar (cursor ${s0.cur} -> ${s1.cur}, newest drawn index ${s1.maxI})`);
  ok(yr(s1), 'y-range still equals the visible range after Next');
  // a nulled (late-book) bar draws plain grey and reads NA
  const na = await page.evaluate(() => { const d = window.__rp.V.day; const i = d.s.findIndex(v => v === null); if (i < 0) return null; window.__rp.V.cur = i; window.__rp.draw();
    const g = document.querySelector('.cd[data-i="' + i + '"] rect'); const r = { i, fill: g.getAttribute('fill'), txt: document.getElementById('readout').textContent.split(' | ')[0] }; return r; });
  ok(na && na.txt === 'NA' && ['#2b3a4c', '#3a4756'].includes(na.fill), 'a late-book bar has state NA: plain grey candle, readout label NA ' + JSON.stringify(na));
  await page.evaluate((c) => { window.__rp.V.cur = c; window.__rp.draw(); }, s1.cur);
  // pick: LONG with a 12-point stop
  await page.click('#btn-long');
  await page.click('#qstops button[data-pts="12"]');
  await page.click('#chips button[data-chip="absorbed"]');
  await page.click('#btn-confirm');
  const picks = await page.evaluate(() => JSON.parse(localStorage.getItem('rp1_picks') || '{}'));
  const ids = Object.keys(picks);
  const p = picks[`D01_${s1.cur}_PICK`];
  const lc = dayJson.c[s1.cur] / 4;
  ok(ids.length === 1 && !!p, 'one pick saved to localStorage under id D01_<bar>_PICK: ' + ids.join(','));
  ok(p && p.day_id === 'D01' && p.bar_index === s1.cur && p.t_sec === dayJson.t[s1.cur] && p.kind === 'PICK' && p.side === 1 && p.stop_px === lc - 12 && p.last_close === lc &&
     JSON.stringify(p.chips) === '["absorbed"]' && /^\d{4}-\d\d-\d\dT/.test(p.created_at), 'pick fields correct ' + JSON.stringify(p));
  ok((await page.locator('#marklist button:has-text("Undo")').count()) === 1, 'before the next bar the pick can be undone');
  await page.click('#btn-next');
  ok((await page.locator('#marklist button:has-text("Undo")').count()) === 0 && /locked/.test(await page.locator('#marklist').innerText()), 'after Next the pick is LOCKED (no undo, shows locked)');
  ok(await page.locator('#btn-long').isDisabled() === false, 'at the frontier picking is enabled');
  await page.click('#btn-back');
  ok(await page.locator('#btn-long').isDisabled() && await page.locator('#btn-confirm').isDisabled(), 'after Back (behind the frontier) new marks are disabled (no hindsight picks)');
  ok(await page.locator('#btn-back').isDisabled(), 'Back is not allowed past the pick bar');
  await page.click('#btn-next');
  // PASS + undo before the next bar
  await page.click('#btn-pass'); await page.click('#chips button[data-chip="level"]'); await page.click('#btn-confirm');
  const cur2 = await page.evaluate(() => window.__rp.cur);
  let pk = await page.evaluate(() => JSON.parse(localStorage.getItem('rp1_picks')));
  const pp = pk[`D01_${cur2}_PASS`];
  ok(pp && pp.kind === 'PASS' && pp.side === 0 && pp.stop_px === null && JSON.stringify(pp.chips) === '["level"]', 'explicit PASS saved with side 0, no stop, chip');
  await page.click('#marklist button:has-text("Undo")');
  pk = await page.evaluate(() => JSON.parse(localStorage.getItem('rp1_picks')));
  ok(pk[`D01_${cur2}_PASS`].deleted === true && !/PASS/.test(await page.locator('#marklist').innerText()), 'unlocked PASS can be undone (tombstoned, hidden)');
  // tap on the chart sets a stop below the close for a short? (short needs a price above the close)
  await page.click('#btn-short');
  await page.locator('#svg').scrollIntoViewIfNeeded();
  const box = await page.locator('#svg').boundingBox();
  await page.mouse.click(box.x + box.width * 0.5, box.y + 8);   // near the top = a price above the last close
  ok(/Stop \d/.test(await page.locator('#stoptxt').innerText()), 'tapping the chart sets a stop: ' + (await page.locator('#stoptxt').innerText()) + ' | msg: ' + (await page.locator('#msg').innerText()));
  await page.click('#btn-clear');
  // remember toggle and export
  await page.click('#btn-remember');
  const days = await page.evaluate(() => JSON.parse(localStorage.getItem('rp1_days') || '{}'));
  ok(days.D01 && days.D01.day_id === 'D01' && days.D01.remembered === true && !!days.D01.updated_at, 'I remember this day saved as a days doc: ' + JSON.stringify(days.D01));
  await page.evaluate(() => { window.__copied = null; navigator.clipboard.writeText = async t => { window.__copied = t; }; });
  await page.click('#dl2'); await page.waitForFunction(() => window.__copied !== null);
  const out = JSON.parse(await page.evaluate(() => window.__copied));
  ok(out.picks.length === 1 && out.days.length === 1 && out.days[0].remembered === true, 'Copy JSON holds the pick (not the undone pass) and the days docs');
  // Globex start option opens at the first bar
  await page.click('#btn-menu'); await page.click('#start-glx'); await page.click('.dayitem[data-id="D02"]'); await page.waitForSelector('#svg .cd');
  ok((await st()).cur === 0, 'Globex 18:00 start opens at the first bar of the session');
  await page.click('#btn-menu'); await page.click('.dayitem[data-id="D01"]'); await page.waitForSelector('#svg .cd');
  ok((await st()).cur === (await page.evaluate(() => window.__rp.maxSeen)), 'reopening a day resumes at the frontier already seen');
  await page.screenshot({ path: path.join(DIR, 'shot.png') });
  ok(errors.length === 0, 'no console errors' + (errors.length ? ': ' + errors.join(' | ') : ''));

  // ---- artifact db path: stub window.claude = {use: async n => n==='db' ? fakeDb : null}; one doc per item (picks/<id>, days/<id>, progress/<id>) ----
  const ctx2 = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await ctx2.addInitScript(() => {
    if (!localStorage.getItem('seeded')) {                         // a local-only doc the db lacks must be pushed after the first non-cache snapshot
      localStorage.setItem('seeded', '1');
      localStorage.setItem('rp1_days', JSON.stringify({ D05: { day_id: 'D05', remembered: true, updated_at: '2026-01-01T00:00:00.000Z' } }));
    }
    const store = new Map(), listeners = new Map(), writes = [];
    store.set('progress/D03', { day_id: 'D03', max_bar: 50, updated_at: '2026-01-02T00:00:00.000Z' });   // a doc only the db has: must merge into the page
    const snapOf = (col) => ({ fromCache: false, docs: [...store].filter(([k]) => k.startsWith(col + '/')).map(([k, v]) => ({ id: k.slice(col.length + 1), exists: true, data: () => Object.freeze({ ...v }) })) });
    const fire = (col) => (listeners.get(col) || []).forEach(cb => cb(snapOf(col)));
    window.__fake = { store, writes };
    const fakeDb = {
      doc: (path) => ({ set: async (rec) => { writes.push(path); store.set(path, JSON.parse(JSON.stringify(rec))); setTimeout(() => fire(path.split('/')[0]), 0); }, get: async () => ({ exists: store.has(path), data: () => store.get(path) }) }),
      collection: (col) => ({ onSnapshot: (cb) => { if (!listeners.has(col)) listeners.set(col, []); listeners.get(col).push(cb); setTimeout(() => cb(snapOf(col)), 80); return () => {}; } }),
    };
    window.claude = { use: async (n) => (n === 'db' ? fakeDb : null) };
  });
  const p2 = await ctx2.newPage(); const err2 = [];
  p2.on('console', m => { if (m.type() === 'error') err2.push(m.text()); }); p2.on('pageerror', e => err2.push(e.message));
  await p2.goto(`http://127.0.0.1:${PORT}/index.html`); await p2.waitForSelector('.dayitem'); await p2.waitForTimeout(500);
  const fk = () => p2.evaluate(() => ({ keys: [...window.__fake.store.keys()], writes: window.__fake.writes.slice() }));
  let f = await fk();
  ok(f.keys.includes('days/D05') && f.writes.length === 1, 'local-only doc pushed to the db after the first non-cache snapshot (days/D05), and no starter data written: writes=' + JSON.stringify(f.writes));
  ok(!!(await p2.evaluate(() => JSON.parse(localStorage.getItem('rp1_progress') || '{}')))['D03'] && (await p2.locator('.dayitem[data-id="D03"]').innerText()).includes('seen'), 'a db-only progress doc merged into the page and local copy');
  await p2.click('.dayitem[data-id="D01"]'); await p2.waitForSelector('#svg .cd');
  await p2.click('#btn-next'); await p2.click('#btn-long'); await p2.click('#qstops button[data-pts="12"]'); await p2.click('#btn-confirm'); await p2.waitForTimeout(300);
  f = await fk();
  const pid = f.keys.find(k => k.startsWith('picks/'));
  const rec = await p2.evaluate((k) => window.__fake.store.get(k), pid);
  ok(!!pid && /^picks\/D01_\d+_PICK$/.test(pid) && rec.day_id === 'D01' && rec.kind === 'PICK' && rec.side === 1 && rec.stop_px === rec.last_close - 12, 'a LONG pick landed in fakeDb as ' + pid + ' ' + JSON.stringify(rec));
  ok(f.keys.some(k => k.startsWith('progress/D01')), 'progress/D01 written as its own doc');
  const nW = f.writes.length; await p2.waitForTimeout(400); f = await fk();
  ok(f.writes.length === nW, 'no extra writes while nothing changes (write only on a change)');
  await p2.click('#btn-remember'); await p2.waitForTimeout(200); f = await fk();
  ok(f.keys.includes('days/D01') && (await p2.evaluate(() => window.__fake.store.get('days/D01').remembered)) === true, 'remember toggle written as days/D01');
  ok(err2.length === 0, 'db-path page: no console errors' + (err2.length ? ': ' + err2.join(' | ') : ''));

  // ---- "Later fight" jump: fresh browser storage; a day with a jump and a day without (a real one if any, else the same file served with its jump removed) ----
  const ctx3 = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const p3 = await ctx3.newPage(); const err3 = [];
  p3.on('console', m => { if (m.type() === 'error') err3.push(m.text()); }); p3.on('pageerror', e => err3.push(e.message));
  await p3.goto(`http://127.0.0.1:${PORT}/index.html`); await p3.waitForSelector('.dayitem');
  const scan = await p3.evaluate(async () => { const man = await (await fetch('data.json')).json(); const out = { withJ: null, noJ: null, n: 0 };
    for (const m of man.days) { const d = await (await fetch(m.file, { cache: 'no-store' })).json(); if (d.jump) { out.n++; if (!out.withJ && m.id > 'D15') out.withJ = { id: m.id, jump: d.jump }; } else if (!out.noJ) out.noJ = m.id; }
    return out; });
  ok(!!scan.withJ, `${scan.n} of 97 day files carry a jump; testing on ${scan.withJ && scan.withJ.id} (jump ${JSON.stringify(scan.withJ && scan.withJ.jump)}); a day without one: ${scan.noJ || 'none (simulated)'}`);
  const J = scan.withJ.id, JB = scan.withJ.jump.bar;
  await p3.click(`.dayitem[data-id="${J}"]`); await p3.waitForSelector('#svg .cd');
  ok(await p3.locator('#btn-jump').isVisible() && (await p3.locator('#btn-jump').innerText()) === 'Later fight', `"Later fight" button is visible on ${J}`);
  const fs = await p3.evaluate(() => getComputedStyle(document.getElementById('btn-jump')).fontSize);
  ok(parseFloat(fs) >= 13, 'button text is ' + fs + ' (>= 13px)');
  const c0 = await p3.evaluate(() => window.__rp.cur);
  await p3.click('#btn-jump');
  const js = await p3.evaluate(() => { const V = window.__rp.V, d = V.day, sv = document.getElementById('svg');
    const idx = (sel) => [...sv.querySelectorAll(sel)].map(e => +e.dataset.i);
    return { cur: V.cur, b: +sv.dataset.b, cd: Math.max(...idx('.cd')), hm: Math.max(-1, ...idx('.hm')), bub: Math.max(-1, ...idx('circle.bub')), mk: Math.max(-1, ...idx('rect.mk')),
      clock: document.getElementById('clock').textContent, t: d.t[V.cur], msg: document.getElementById('msg').textContent,
      prog: JSON.parse(localStorage.getItem('rp1_progress') || '{}'), maxSeen: window.__rp.maxSeen }; });
  ok(js.cur === JB && js.b === JB, `click moves the cursor from ${c0} to jump.bar ${JB} (cursor ${js.cur}, chart's last bar ${js.b})`);
  ok(js.cd === JB && js.hm <= JB && js.bub <= JB && js.mk <= JB, `nothing beyond the cursor is drawn (max candle ${js.cd}, heat ${js.hm}, bubble ${js.bub}, refill mark ${js.mk})`);
  ok(js.prog[J] && js.prog[J].max_bar === JB && js.maxSeen === JB, `progress saved like Next: progress/${J}.max_bar = ${js.prog[J] && js.prog[J].max_bar}`);
  ok(/^About 2 minutes before a level fight/.test(js.msg) && !/20\d\d-\d\d-\d\d/.test(js.msg), 'message: ' + js.msg + ' | clock ' + js.clock);
  ok(await p3.locator('#btn-long').isDisabled() === false, 'at the jump bar (the frontier) marking is enabled');
  const A3 = await p3.evaluate(() => ({ s: document.getElementById('svg').innerHTML, r: document.getElementById('readout').textContent, l: document.getElementById('lasthere').textContent, dm: document.getElementById('dombody').innerHTML }));
  await p3.evaluate(() => { const V = window.__rp.V, d = V.day;
    for (let i = V.cur + 1; i < d.n; i++) { d.h[i] = 4e7; d.l[i] = -4e7; d.s[i] = 3; d.f[i] = 9e6; d.ma[i] = 1; d.mb[i] = 1; if (d.lad[i]) d.lad[i] = d.lad[i].map(() => 9999999); if (d.lh) d.lh[i] = [1, 1, 2, 999, 999, 999, 1, 9e9, -9e9, 9999, 1, 9999, 1]; d.t[i] = 1e5; }
    for (const r of d.bub) if (r[0] > V.cur) { r[3] = 9e6; r[2] += 5; } window.__rp.draw(); });
  const B3 = await p3.evaluate(() => ({ s: document.getElementById('svg').innerHTML, r: document.getElementById('readout').textContent, l: document.getElementById('lasthere').textContent, dm: document.getElementById('dombody').innerHTML }));
  ok(A3.s === B3.s && A3.r === B3.r && A3.l === B3.l && A3.dm === B3.dm, 'after the jump, poisoning every later bar / ladder / bubble / last-here / time leaves the SVG, readout, last-here and ladder byte-identical');
  await p3.click('#btn-jump');
  ok((await p3.evaluate(() => window.__rp.cur)) === JB && /already at or past/.test(await p3.locator('#msg').innerText()), 'a second click does not move the cursor (already at the jump point)');
  await p3.click('#btn-menu');
  let noJ = scan.noJ;
  if (!noJ) { noJ = 'D02'; await p3.route('**/data/D02.json', async (route) => { const r = await route.fetch(); const j = await r.json(); delete j.jump; await route.fulfill({ response: r, json: j }); }); }
  await p3.click(`.dayitem[data-id="${noJ}"]`); await p3.waitForSelector('#svg .cd');
  ok(await p3.evaluate(() => !window.__rp.V.day.jump) && !(await p3.locator('#btn-jump').isVisible()), `"Later fight" is hidden on a day without a jump (${noJ}${scan.noJ ? '' : ', jump removed in transit'})`);
  ok(err3.length === 0, 'jump page: no console errors' + (err3.length ? ': ' + err3.join(' | ') : ''));

  // ---- notes + drawing (12-11): a finger stroke is stored as [bar, price] pairs, saved with the text at the cursor bar, survives a reload, deletes cleanly
  const ctx4 = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const p4 = await ctx4.newPage(); const err4 = [];
  p4.on('console', m => { if (m.type() === 'error') err4.push(m.text()); }); p4.on('pageerror', e => err4.push(e.message));
  await p4.goto(`http://127.0.0.1:${PORT}/index.html`); await p4.waitForSelector('.dayitem');
  await p4.click('.dayitem[data-id="D03"]'); await p4.waitForSelector('#svg .cd');
  await p4.click('#btn-next5');
  await p4.click('#btn-note-save');
  ok(/Write something/.test(await p4.locator('#notemsg').innerText()), 'an empty note is refused');
  await p4.click('#btn-draw');
  ok(await p4.evaluate(() => document.getElementById('chart').classList.contains('pen') && getComputedStyle(document.getElementById('chart')).touchAction === 'none'), 'draw mode: the chart stops page scrolling (touch-action none)');
  const bx = await p4.locator('#svg').boundingBox();
  const drawCircle = async (cx, cy, r) => { await p4.mouse.move(cx + r, cy); await p4.mouse.down(); for (let k = 1; k <= 24; k++) { const t = k / 24 * 2 * Math.PI; await p4.mouse.move(cx + r * Math.cos(t), cy + r * Math.sin(t)); } await p4.mouse.up(); };
  const cxp = bx.x + bx.width * 0.6, cyp = bx.y + bx.height * 0.35;
  await drawCircle(cxp, cyp, 30);
  ok((await p4.locator('#svg path.pd').count()) === 1, 'one pending stroke drawn in red');
  await drawCircle(cxp - 60, cyp + 20, 15); await p4.click('#btn-pen-undo');
  ok((await p4.locator('#svg path.pd').count()) === 1, 'Undo line removes the last stroke only');
  // the stored points must map back to the pixels drawn: invert with the chart's own scale
  const back = await p4.evaluate(([cx, cy]) => { const V = window.__rp.V, s = V.scale, r = document.getElementById('svg').getBoundingClientRect();
    const st = V.pen.strokes[0], xs = st.map(q => r.left + s.L + (q[0] - s.off + .5) * s.bw), ys = st.map(q => r.top + s.top + (s.hi - q[1]) / (s.hi - s.lo) * s.h);
    const mx = xs.reduce((a, b) => a + b) / xs.length, my = ys.reduce((a, b) => a + b) / ys.length; return { n: st.length, dx: Math.abs(mx - cx), dy: Math.abs(my - cy), maxBar: Math.max(...st.map(q => q[0])), cur: V.cur }; }, [cxp, cyp]);
  ok(back.n > 10 && back.dx < 4 && back.dy < 4, `stroke stored in bar/price units maps back to where it was drawn (${back.n} points, centre off by ${back.dx.toFixed(1)}/${back.dy.toFixed(1)} px)`);
  await p4.fill('#notetext', 'sellers stuffed at the round number'); await p4.click('#btn-decided'); await p4.click('#btn-note-save');
  const n1 = await p4.evaluate(() => JSON.parse(localStorage.getItem('rp1_notes') || '{}'));
  const k1 = Object.keys(n1); const r1 = n1[k1[0]] || {}; const cur4 = await p4.evaluate(() => window.__rp.cur);
  ok(k1.length === 1 && r1.day_id === 'D03' && r1.bar_index === cur4 && r1.text === 'sellers stuffed at the round number' && r1.decided === true && r1.strokes.length === 1 && r1.max_seen === cur4 && !r1.deleted,
    `note saved: ${k1[0]} bar ${r1.bar_index} decided ${r1.decided} strokes ${r1.strokes && r1.strokes.length}`);
  ok((await p4.locator('#svg path.pd').count()) === 0 && (await p4.locator('#svg path.nd').count()) === 1 && !(await p4.evaluate(() => window.__rp.V.pen.on)), 'after Save the stroke is drawn as a saved (amber) line and draw mode is off');
  ok(/fight decided \| 1 line drawn/.test(await p4.locator('#notelist').innerText()), 'note list shows time, decided flag, line count and text');
  await p4.reload(); await p4.waitForSelector('.dayitem');
  ok(/1 note/.test(await p4.locator('.dayitem[data-id="D03"]').innerText()), 'day list shows the note count after a reload');
  await p4.click('.dayitem[data-id="D03"]'); await p4.waitForSelector('#svg .cd');
  ok((await p4.locator('#svg path.nd').count()) === 1 && /sellers stuffed/.test(await p4.locator('#notelist').innerText()), 'note and drawing survive a reload');
  await p4.click('#notelist button:has-text("Delete")');
  const n2 = await p4.evaluate(() => JSON.parse(localStorage.getItem('rp1_notes') || '{}'));
  ok(n2[k1[0]].deleted === true && (await p4.locator('#svg path.nd').count()) === 0 && /No notes yet/.test(await p4.locator('#notelist').innerText()), 'Delete tombstones the note and removes its drawing');
  ok(err4.length === 0, 'notes page: no console errors' + (err4.length ? ': ' + err4.join(' | ') : ''));
} finally { await browser.close(); srv.kill(); }
console.log(fails ? `\n${fails} FAILED` : '\nALL PASSED');
process.exit(fails ? 1 : 0);
