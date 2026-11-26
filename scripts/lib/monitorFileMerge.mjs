// Merge a few keys into public/learning_monitor.json without losing anyone else's write (Claude 2026-11-26).
// The per-minute refreshers used to read the whole file, spend seconds computing, then write their stale copy back:
// a nightly learning_monitor_build.mjs (or any other writer) that landed in between lost all its new keys
// (seen live 2026-11-26: a new `setupSituations` key vanished within a minute of the build).
// Now: compute everything first, then re-read the CURRENT file immediately before the atomic rename and set only our keys.
import fs from 'fs';

const readJson = (file) => JSON.parse(fs.readFileSync(file, 'utf8'));

export async function mergeIntoMonitorFile(file, updates, tag = 'merge', post = null) {
  let snapshot;
  try { snapshot = readJson(file); } catch (e) { console.error('no learning_monitor.json yet:', e.code || e.message); return null; }
  let extra = {};
  if (post) {
    try { extra = (await post(Object.assign(snapshot, updates))) || {}; } catch (e) { console.error(`${tag} post-merge step skipped:`, e.message); }
  }
  let fresh;
  try { fresh = readJson(file); } catch { fresh = snapshot; }   // the latest file, read right before writing
  Object.assign(fresh, updates, extra);
  const tmp = `${file}.${tag}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(fresh));
  fs.renameSync(tmp, file);
  return fresh;
}
