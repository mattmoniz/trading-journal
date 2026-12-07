#!/usr/bin/env node
// Real-browser check of the live watch flag's card (register row 367) WITHOUT touching public/learning_monitor.json: the monitor summary's reply is intercepted and
// the card of a dry pass (scratch/edge_plan/edge_test_watch/card_dry.json, written by `edge_test_watch.py dry`) is put in as learning.edgeTests.
// Usage: node scripts/edge_plan/edge_test_watch_page_check.mjs phone|app <out.png>     (phone: the server on 3002; app: also the Vite client on 3000)
// REAL=1 in the environment: no interception, the page as it is served now (a screenshot of the live card).
import { chromium } from 'playwright';
import fs from 'fs';
const [mode, out] = process.argv.slice(2); const card = JSON.parse(fs.readFileSync('scratch/edge_plan/edge_test_watch/card_dry.json', 'utf8'));
const browser = await chromium.launch(); const ctx = await browser.newContext({ viewport: mode === 'phone' ? { width: 390, height: 844 } : { width: 1400, height: 1000 }, deviceScaleFactor: 2 });
const page = await ctx.newPage(); const errors = [];
page.on('pageerror', (e) => errors.push(String(e).slice(0, 200))); page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
if (!process.env.REAL) await page.route('**/api/setups/monitor-summary*', async (route) => {
  const resp = await route.fetch(); const body = await resp.json(); body.learning = Object.assign({}, body.learning, { edgeTests: card });
  await route.fulfill({ response: resp, json: body });
});
if (mode === 'phone') {
  await page.goto('http://localhost:3002/quick-check', { waitUntil: 'load' }); await page.evaluate(() => switchPageTab('ml'));
} else {
  await page.goto('http://localhost:3000/', { waitUntil: 'load' }); await page.locator('.nav-item', { hasText: /Learning/i }).first().click();
  const tab = page.getByRole('button', { name: /^Models/i }).first();                                                      // the view's own Models section, if it is not the one open
  if (!(await page.locator('#etw-box').isVisible().catch(() => false)) && await tab.count()) await tab.click();
}
const box = page.locator('#etw-box'); await box.waitFor({ state: 'visible', timeout: 60000 }); await box.scrollIntoViewIfNeeded();
if (process.env.REAL) { /* the card as the reader first sees it */ } else if (mode === 'phone') await page.evaluate(() => { const d = document.querySelector('#etw-box details'); if (d) d.open = true; }); else await box.locator('summary').first().click();
const bb = await box.boundingBox(), sy = await page.evaluate(() => window.scrollY);                                    // a full-page shot, so the sticky header does not cover the card
await page.screenshot({ path: out, fullPage: true, clip: { x: bb.x, y: bb.y + sy, width: bb.width, height: bb.height } }); const text = (await box.innerText()).split('\n').filter(Boolean);
console.log(text.slice(0, 9).join('\n')); console.log('... lines', text.length, '| page errors', errors.length, errors.slice(0, 3).join(' | ')); await browser.close(); process.exit(errors.length ? 1 : 0);
