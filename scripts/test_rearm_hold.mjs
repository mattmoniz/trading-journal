// Tests for the auto re-arm hold (server/services/sierraChart/rearmHold.js) and its wiring. Pure + source checks: no DB, no kill switch file, no server call.
import fs from 'fs';
import os from 'os';
import path from 'path';
import { readRearmHold, rearmBlockReason, buildRearmHold, MAX_HOLD_DAYS, REARM_HOLD_PATH } from '../server/services/sierraChart/rearmHold.js';

let fails = 0;
const t = (name, ok, extra = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${extra ? ' -- ' + extra : ''}`); if (!ok) fails++; };
const NOW = Date.parse('2026-12-14T08:40:00Z');
const fake = (text) => ({ filePath: '/x', nowMs: NOW, exists: () => text !== null, readFile: () => { if (text instanceof Error) throw text; return text; } });

t('no file = no hold', readRearmHold(fake(null)).active === false);
const good = JSON.stringify({ reason: 'charts on December', by: 'claude', until: '2026-12-15T14:00:00.000Z', setAt: '2026-12-14T08:40:00.000Z' });
const g = readRearmHold(fake(good));
t('a hold with a later until is in force and carries its fields', g.active === true && g.reason === 'charts on December' && g.by === 'claude' && g.until === '2026-12-15T14:00:00.000Z' && !g.malformed);
t('a hold whose until has passed is not in force and says expired', (() => { const e = readRearmHold({ ...fake(good), nowMs: Date.parse('2026-12-15T14:00:00Z') }); return e.active === false && e.expired === true; })());
t('one millisecond before until it is still in force', readRearmHold({ ...fake(good), nowMs: Date.parse('2026-12-15T14:00:00Z') - 1 }).active === true);
t('a file that is not JSON is kept as a hold (fail closed) and marked malformed', (() => { const m = readRearmHold(fake('{oops')); return m.active === true && m.malformed === true && m.until === null; })());
t('a file missing reason / by / until is kept as a hold and marked malformed', ['{}', '{"reason":"x","by":"y"}', '{"reason":"","by":"y","until":"2026-12-15T14:00:00Z"}', '{"reason":"x","by":"y","until":"soon"}', 'null', '[]']
  .every((s) => { const m = readRearmHold(fake(s)); return m.active === true && m.malformed === true; }));
t('a read error is kept as a hold and never throws', (() => { const m = readRearmHold(fake(new Error('EACCES'))); return m.active === true && m.malformed === true && /EACCES/.test(m.reason); })());
t('an exists() that throws is treated as present and never throws', (() => { const m = readRearmHold({ filePath: '/x', nowMs: NOW, exists: () => { throw new Error('boom'); }, readFile: () => good }); return m.active === true; })());

const bad = { status: 'bad', detail: 'NQ bars are NQZ26 but Sim1 orders go to MNQH27' };
t('decision: a hold in force blocks and names who and until', (() => { const b = rearmBlockReason({ hold: g, feed: null }); return b.blocked && b.why === 'hold' && /2026-12-15T14:00/.test(b.detail) && /claude/.test(b.detail); })());
t('decision: a malformed hold blocks and says fix or delete', (() => { const b = rearmBlockReason({ hold: readRearmHold(fake('{oops')), feed: null }); return b.blocked && b.why === 'hold' && /fixed or deleted/.test(b.detail); })());
t('decision: a confirmed contract mismatch blocks with the feed detail', (() => { const b = rearmBlockReason({ hold: { active: false }, feed: bad }); return b.blocked && b.why === 'feed_contract' && /NQZ26/.test(b.detail); })());
t('decision: the hold wins over the feed reason when both apply', rearmBlockReason({ hold: g, feed: bad }).why === 'hold');
t('decision: ok / idle / warn / no reading / no hold do not block', ['ok', 'idle', 'warn'].every((s) => rearmBlockReason({ hold: { active: false }, feed: { status: s, detail: 'd' } }).blocked === false)
  && rearmBlockReason({ hold: { active: false }, feed: null }).blocked === false && rearmBlockReason({}).blocked === false && rearmBlockReason().blocked === false);
t('decision: an expired hold does not block', rearmBlockReason({ hold: readRearmHold({ ...fake(good), nowMs: Date.parse('2027-01-01T00:00:00Z') }), feed: null }).blocked === false);

const b1 = buildRearmHold({ until: '2026-12-15T09:00:00-05:00', by: 'claude', reason: ' charts on December ', nowMs: NOW });
t('build: stores until as a UTC instant, trims, stamps setAt', b1.until === '2026-12-15T14:00:00.000Z' && b1.reason === 'charts on December' && b1.setAt === '2026-12-14T08:40:00.000Z');
const throws = (f) => { try { f(); return false; } catch { return true; } };
t('build: refuses a past time, a time with no offset, a non-time, more than the maximum, and a missing by / reason',
  throws(() => buildRearmHold({ until: '2026-12-14T03:00:00-05:00', by: 'c', reason: 'r', nowMs: NOW })) && throws(() => buildRearmHold({ until: '2026-12-15T09:00:00', by: 'c', reason: 'r', nowMs: NOW }))
  && throws(() => buildRearmHold({ until: 'tomorrow', by: 'c', reason: 'r', nowMs: NOW })) && throws(() => buildRearmHold({ until: new Date(NOW + (MAX_HOLD_DAYS + 1) * 86_400_000).toISOString(), by: 'c', reason: 'r', nowMs: NOW }))
  && throws(() => buildRearmHold({ until: '2026-12-15T09:00:00-05:00', by: '', reason: 'r', nowMs: NOW })) && throws(() => buildRearmHold({ until: '2026-12-15T09:00:00-05:00', by: 'c', reason: ' ', nowMs: NOW })));

// cap at read time: no hold outlives setAt + the maximum, even in a hand-edited file
const far = JSON.stringify({ reason: 'x', by: 'y', until: '2099-01-01T00:00:00Z', setAt: '2026-12-14T08:40:00.000Z' });
const fr = readRearmHold(fake(far));
t('a hand-edited far-off until is capped at setAt + the maximum', fr.active === true && fr.capped === true && fr.until === new Date(NOW + MAX_HOLD_DAYS * 86_400_000).toISOString());
t('and it has ended once setAt + the maximum has passed', readRearmHold({ ...fake(far), nowMs: NOW + MAX_HOLD_DAYS * 86_400_000 }).active === false);
t('a far-off until with no setAt is malformed (held, and it says so)', (() => { const m = readRearmHold(fake(JSON.stringify({ reason: 'x', by: 'y', until: '2099-01-01T00:00:00Z' }))); return m.active && m.malformed && /no setAt/.test(m.reason); })());
t('a near until with no setAt is an ordinary hold', (() => { const m = readRearmHold(fake(JSON.stringify({ reason: 'x', by: 'y', until: '2026-12-15T14:00:00Z' }))); return m.active && !m.malformed && m.until === '2026-12-15T14:00:00.000Z'; })());

// round trip through a real temp file (never the live hold path)
const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'rearmhold-')), 'hold.json');
fs.writeFileSync(tmp, JSON.stringify(b1));
t('round trip through a real file', readRearmHold({ filePath: tmp, nowMs: NOW }).active === true && tmp !== REARM_HOLD_PATH);
fs.unlinkSync(tmp);
t('the real file gone = no hold', readRearmHold({ filePath: tmp, nowMs: NOW }).active === false);

// wiring (source order): the hold is consulted inside maybeAutoRearmAfterReconcile BEFORE the arm call; the self-test gate is still there; the reconcile passes the feed reading
const cm = fs.readFileSync(new URL('../server/services/sierraChart/connectionManager.js', import.meta.url), 'utf8');
const fnAt = cm.indexOf('function maybeAutoRearmAfterReconcile'), armAt = cm.indexOf("killSwitch.arm('auto-rearm-on-simulation-boot')", fnAt);
const holdAt = cm.indexOf('rearmBlockReason({ hold: readRearmHold(), feed })', fnAt), retAt = cm.indexOf('return;', cm.indexOf('if (block.blocked)', fnAt));
t('wiring: the hold decision sits inside the re-arm function, before the arm call, and returns when blocked', fnAt > 0 && holdAt > fnAt && holdAt < armAt && retAt > holdAt && retAt < armAt);
t('wiring: the boot self-test gate is still between the function head and the arm call', cm.indexOf('bootSelfTestAllowsRearm()', fnAt) > fnAt && cm.indexOf('bootSelfTestAllowsRearm()', fnAt) < armAt);
const code = cm.split('\n').filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).map((l) => l.replace(/\/\/.*$/, '')).join('\n'); // comment lines and trailing comments removed
t('wiring: exactly one automatic arm call and one caller of the re-arm function, which passes the feed reading', code.split('killSwitch.arm(').length === 2 && code.split('maybeAutoRearmAfterReconcile(').length === 3 && code.includes('maybeAutoRearmAfterReconcile(feed);'),
  `arm calls ${code.split('killSwitch.arm(').length - 1}, re-arm function mentions ${code.split('maybeAutoRearmAfterReconcile(').length - 1}`);
t('wiring: the feed is read only on a sim-safe profile and only while disarmed, with a time limit; an error or a timeout is null (not a block)',
  cm.includes("(process.env.DTC_AUTO_REARM_SAFE === 'true' && !killSwitch.isArmed()) ? await withTimeout(getFeedContractHealth(), FEED_READ_TIMEOUT_MS, null) : null") && /const withTimeout = \(p, ms, fallback\)/.test(cm));
const rcAt = cm.indexOf('function scheduleHaltRecheckIfNeeded'), rcEnd = cm.indexOf('haltRecheckTimer = setTimeout(', rcAt);
t('wiring: the 45 s recheck is not scheduled while the automatic re-arm is waiting (no endless loop under a hold)', rcAt > 0 && cm.indexOf('if (lastRearmBlock) return;', rcAt) > rcAt && cm.indexOf('if (lastRearmBlock) return;', rcAt) < rcEnd);
t('wiring: the re-arm decision runs before the recheck is scheduled in the same pass', cm.indexOf('maybeAutoRearmAfterReconcile(feed);') > 0 && cm.indexOf('maybeAutoRearmAfterReconcile(feed);') < cm.indexOf('scheduleHaltRecheckIfNeeded();', cm.indexOf('maybeAutoRearmAfterReconcile(feed);')));
t('wiring: the hold module halts nothing and arms nothing', (() => { const src = fs.readFileSync(new URL('../server/services/sierraChart/rearmHold.js', import.meta.url), 'utf8').replace(/^\s*\/\/.*$/gm, ''); return !/killSwitch|\.halt\(|\.arm\(/.test(src); })());
const rt = fs.readFileSync(new URL('../server/routes/sierraChart.js', import.meta.url), 'utf8');
t('wiring: the summary says why the automatic re-arm is waiting, and the manual Arm route is unchanged', rt.includes('Automatic re-arm is waiting:') && rt.includes("killSwitch.arm(req.body?.by || 'dashboard');"));
t('wiring: the summary reads the hold file fresh and shows the stored reason only for a contract mismatch, with its time', rt.includes("hold.active ? rearmBlockReason({ hold }).detail : (stored?.why === 'feed_contract' ?") && rt.includes('(as of ${stored.checkedAt || stored.since})'));
t('the hold path is anchored to the repo, not to the working directory', path.isAbsolute(REARM_HOLD_PATH) && REARM_HOLD_PATH.endsWith(path.join('trading-journal', 'scratch', 'sierra_chart_rearm_hold.json')) === fs.existsSync(path.join(path.dirname(REARM_HOLD_PATH), '..', 'server', 'index.js')) && fs.existsSync(path.join(path.dirname(REARM_HOLD_PATH), '..', 'server', 'index.js')));

console.log(fails ? `\n${fails} FAILED` : '\nALL PASSED');
process.exit(fails ? 1 : 0);
