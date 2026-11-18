// Long-running detector / sidecar heartbeats for the Monitor & Learning health strip (2026-11-18). Why: the liquidity-pull (vacuum) and Argon
// shadow detectors are started by hand (scripts/*/run.sh, setsid nohup), not by systemd, and BOTH died on 2026-11-16 ~23:10 ET; nothing showed it
// for ~32 hours. Read-only: HTTP GET of each daemon's own /health on localhost plus file timestamps; never starts, stops or changes anything.
import fs from 'fs';
import path from 'path';

const ROOT = process.cwd();
const ET = 'America/New_York';
const etParts = (d = new Date()) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: ET, hour12: false, weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    .formatToParts(d).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, wd: p.weekday, mins: (Number(p.hour) % 24) * 60 + Number(p.minute) };
};

async function getJson(url, ms = 1500) {
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), ms);
  try { const r = await fetch(url, { signal: ctl.signal }); return r.ok ? await r.json() : null; } catch { return null; } finally { clearTimeout(t); }
}

/** Pure: classify one daemon's /health payload (exported for the unit test). */
export function classifyDaemon(h, { expectRunning = true } = {}) {
  if (!h) return { state: expectRunning ? 'DOWN' : 'IDLE', detail: expectRunning ? 'no answer on its health port' : 'off hours' };
  if (h.ok === false || (h.errors ?? 0) > 0 && h.lastError) return { state: 'WARN', detail: `errors ${h.errors}: ${String(h.lastError).slice(0, 80)}` };
  if (h.tickStale) return { state: 'WARN', detail: 'running but its tick feed is stale' };
  return { state: 'OK', detail: `${h.state || 'running'}${h.session ? ` · session ${h.session}` : ''}` };
}

const fileAgeMin = (p) => { try { return (Date.now() - fs.statSync(p).mtimeMs) / 60000; } catch { return null; } };

let cache = null;
export async function getDetectorHealth() {
  if (cache && Date.now() - cache.at < 30000) return cache.value;
  const now = etParts(); const weekday = !['Sat', 'Sun'].includes(now.wd);
  const marketWeek = !(now.wd === 'Sat' || (now.wd === 'Fri' && now.mins >= 17 * 60) || (now.wd === 'Sun' && now.mins < 18 * 60));
  const rthWindow = weekday && now.mins >= 9 * 60 + 31 && now.mins <= 15 * 60;
  const [vac, argon, tell] = await Promise.all([getJson('http://127.0.0.1:8906/health'), getJson('http://127.0.0.1:8905/health'), getJson('http://127.0.0.1:8898/health')]);
  const items = [
    { key: 'vacuum', name: 'Liquidity pull detector', ...classifyDaemon(vac, { expectRunning: marketWeek }), fix: 'scripts/vacuum_live/run.sh start' },
    { key: 'argon', name: 'Argon pullback detector', ...classifyDaemon(argon, { expectRunning: marketWeek }), fix: 'scripts/argon_vacuum_live/run.sh start' },
    { key: 'tell', name: 'AMT tell sidecar', ...classifyDaemon(tell, { expectRunning: marketWeek }), fix: 'restarts with the server' },
  ];
  // MSM Head 1 live sidecar: systemd timer 09:31-15:00; judged by its own log for today.
  // judged by its per-minute output file (scratch/msm/live/<date>.jsonl); under systemd its text log goes to the journal, not sidecar_<date>.log
  // (FIX 2026-11-18 11:00 ET: the old check read sidecar_<date>.log and showed a false DOWN while the sidecar wrote every minute)
  const sc = path.join(ROOT, 'scratch', 'msm', 'live', `${now.date}.jsonl`); const scAge = fileAgeMin(sc);
  items.push({ key: 'msmSidecar', name: 'Market-state sidecar', fix: 'systemctl --user start msm-sidecar.service',
    ...(rthWindow ? (scAge != null && scAge < 10 ? { state: 'OK', detail: `forecast written ${Math.round(scAge)} min ago` } : { state: 'DOWN', detail: scAge == null ? 'no forecast file for today' : `no forecast for ${Math.round(scAge)} min` })
      : { state: 'IDLE', detail: 'runs 09:31-15:00 ET on weekdays' }) });
  // MSM nightly: last_done should be the latest weekday whose 17:15 run has passed.
  let lastDone = null; try { lastDone = fs.readFileSync(path.join(ROOT, 'scratch', 'msm', 'nightly', 'last_done'), 'utf8').trim(); } catch { /* missing */ }
  const expect = (() => { const d = new Date(`${now.date}T12:00:00Z`); const ok = weekday && now.mins >= 17 * 60 + 45; if (!ok) d.setUTCDate(d.getUTCDate() - 1);
    while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); })();
  items.push({ key: 'msmNightly', name: 'Nightly market-state update', fix: 'scripts/msm/nightly.sh (systemd msm-nightly.timer 17:15 ET)',
    ...(lastDone && lastDone >= expect ? { state: 'OK', detail: `last done ${lastDone}` } : { state: 'DOWN', detail: `last done ${lastDone || 'never'}, expected ${expect}` }) });
  const value = { state: 'OK', checkedAt: new Date().toISOString(), down: items.filter((i) => i.state === 'DOWN').length, warn: items.filter((i) => i.state === 'WARN').length, items };
  cache = { at: Date.now(), value };
  return value;
}
