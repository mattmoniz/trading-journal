import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, KvRow, ProgressBar, Pill, numStyle } from './MonitorPrimitives.jsx';

// Tracking tournament v1 (register row 431, FROZEN prereg docs/TRACKING_TOURNAMENT_PREREG_20261209.md; cv-110: Models tab, Tournament sub-tab; cv-112; co-022).
// Five frozen ideas tracked FORWARD from 2026-12-10 on paper: no orders, no Sim1, nothing reads it to decide. Separate from the shadow tournament above.
// Data: learning_monitor.json key trackingTournament = public/tracking_tournament.json, written by `scripts/edge_plan/tracking_tournament.py log` (daily, after the close). Every
// word and number comes from that file (hr-019); the phone page (server/public/quick-check.html, trackingTournamentBox) prints the same fields. Tolerates the key being absent.

const STATUS_COLOR = { tracking: MC.green, 'waiting for ticks': MC.amber, 'no forward days yet': MC.muted };
const usd = (v) => (v == null ? '—' : `${v < 0 ? '-' : '+'}$${Math.abs(v).toFixed(2)}`);
const pct = (v) => (v == null ? '—' : `${(100 * v).toFixed(1)}%`);

function EntryCard({ e }) {
  const none = !e.trades;
  const split = (s, label) => (s && s.n ? `${label} ${s.n} (${usd(s.meanNet)})` : `${label} 0`);
  return (
    <div style={{ ...subBox, marginTop: 8 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Pill color={STATUS_COLOR[e.status] || MC.muted}>{e.status}</Pill>
        <span style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>{e.name}</span>
        <span style={{ fontSize: 11.5, color: MC.muted }}>{e.id} {e.code}</span>
      </div>
      <div style={{ fontSize: 13, color: MC.light, lineHeight: 1.45, marginTop: 4 }}>{e.plain}</div>
      {none ? (
        <div style={{ ...smallText, marginTop: 6 }}>No forward trades yet ({e.sessions || 0} forward session{e.sessions === 1 ? '' : 's'} so far). {e.feed}</div>
      ) : (
        <div style={{ marginTop: 6 }}>
          <KvRow k="Forward trades">{e.trades}{e.perWeek != null ? ` (${e.perWeek} a week)` : ''}</KvRow>
          <KvRow k="Mean net a trade / total" borderTop>{usd(e.meanNet)} / {usd(e.totalNet)}</KvRow>
          <KvRow k="Hit rate (net above $0)" borderTop>{pct(e.hitRate)}</KvRow>
          <KvRow k="Cash hours / overnight" borderTop>{split(e.rth, 'cash')} &middot; {split(e.globex, 'overnight')}</KvRow>
          {e.confidence && <KvRow k="Net's confidence vs what happened" borderTop>{pct(e.confidence.meanConf)} said, {pct(e.confidence.realisedHit)} right</KvRow>}
        </div>
      )}
      <KvRow k="Days since 2026-12-10" borderTop>{e.daysSince}</KvRow>
      <div style={{ fontSize: 12.5, color: MC.amber, marginTop: 4, fontWeight: 600 }}>{e.notJudged}</div>
      {e.readTrades ? (
        <div style={{ marginTop: 4 }}>
          <ProgressBar value={e.trades} max={e.readTrades} />
          <div style={{ ...smallText, marginTop: 2 }}>{e.trades || 0} of {e.readTrades} trades toward the read{e.readReady ? ' (read is due)' : ''}</div>
        </div>
      ) : null}
      {e.readReady && e.readCut ? (
        <div style={{ ...smallText, color: MC.amber, marginTop: 2 }}>Read is due. Its sample ends at {e.readCut}: later trades show here but are not part of the read.</div>
      ) : null}
      <DetailsToggle label="Latest trades, feed, and what happens next">
        {(e.latest || []).map((t, i) => (
          <div key={`${t.date}-${t.time}-${i}`} style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>{t.date} {t.time} {t.side} {usd(t.net)}</div>
        ))}
        <div style={smallText}>Feed: {e.feed}</div>
        <div style={smallText}>{e.nextStep}</div>
      </DetailsToggle>
    </div>
  );
}

// Drift warnings written by `log` (review fix 2026-12-09). Both fields may be absent (older board file or server, cv-112): then nothing shows.
function DriftWarnings({ board }) {
  const code = Array.isArray(board.codeChanged) ? board.codeChanged : [];
  const h = board.historyChanged || null;
  const dropped = h && Array.isArray(h.sessionsDropped) ? h.sessionsDropped : [];
  const dates = h && Array.isArray(h.dates) ? h.dates : [];
  const warn = { fontSize: 13, color: MC.amber, lineHeight: 1.45, marginTop: 4, fontWeight: 600 };
  return (
    <>
      {code.length > 0 && <div style={warn}>Code changed since the freeze: {code.join(', ')}. These entries may no longer be the rules that were frozen.</div>}
      {h && (h.count > 0 || dropped.length > 0) && (
        <div style={warn}>
          History changed: a later log recomputed {h.count} already-shown trade{h.count === 1 ? '' : 's'} differently
          {dates.length ? ` (${dates.slice(0, 6).join(', ')}${dates.length > 6 ? `, +${dates.length - 6} more` : ''})` : ''}
          {dropped.length ? `; ${dropped.length} logged session${dropped.length === 1 ? '' : 's'} no longer scored` : ''}
          {h.lastAt ? `. Last on ${h.lastAt}` : ''}. The old log files are kept.
        </div>
      )}
      {h && h.error && <div style={{ ...warn, color: MC.red }}>The history check failed: {h.error}</div>}
    </>
  );
}

// Paper side logs (rows 434 and 436): counts only, never dollars or verdicts. `sideLogs` and every field in it may be absent (older board file or server, cv-112);
// an error status is shown in red, never hidden (cv-103). The phone page prints the same fields (quick-check.html, sideLogsBox).
const num = (v) => (v == null ? '—' : v);
function SideLine({ name, log, children }) {
  const st = !log ? 'not started' : (log.status || 'not started');
  const color = st === 'ok' ? MC.green : (st === 'error' ? MC.red : MC.muted);
  return (
    <div style={{ marginTop: 6 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Pill color={color}>{st}</Pill>
        <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>{name}</span>
      </div>
      {st === 'error' && <div style={{ fontSize: 13, color: MC.red, lineHeight: 1.45, marginTop: 2 }}>{(log && log.error) || 'no detail given'}</div>}
      {st === 'ok' && children}
    </div>
  );
}

function SideLogs({ logs }) {
  if (!logs || typeof logs !== 'object') return null;
  const llm = logs.llmDayRead;
  const unf = logs.unfinishedBreak;
  const box = logs.boxBreak;
  const tus = logs.tussleBook;
  const t10 = logs.tussle10;
  const readers = llm && Array.isArray(llm.readers) ? llm.readers : [];
  const cnt = (s) => (unf && unf.counts && unf.counts[s]) || {};
  const side = (s, label) => `${label}: unfinished ${num(cnt(s).unfinished)}, finished ${num(cnt(s).finished)}, unmatched ${num(cnt(s).unmatched)}`;
  return (
    <div style={{ ...subBox, marginTop: 8 }}>
      <div style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>Paper side logs</div>
      <div style={smallText}>Counts only. Nothing is judged before each log&apos;s read.</div>
      <SideLine name="LLM day read (Claude / Gemini)" log={llm}>
        {readers.map((r) => (
          <div key={r.id || r.name} style={{ fontSize: 13, color: MC.light, ...numStyle }}>
            {r.id} {r.name}: {num(r.ok)} read{r.ok === 1 ? '' : 's'} ok and on time, {num(r.missed)} missed, {num(r.late)} late, {num(r.errors)} error{r.errors === 1 ? '' : 's'}
          </div>
        ))}
        <div style={smallText}>First read: {(llm && llm.firstRead) || 'none yet'}{llm && llm.read1Due ? `. Read 1 due ${llm.read1Due}, Read 2 due ${llm.read2Due || '—'}` : ''}. {llm && llm.readRule}</div>
      </SideLine>
      <SideLine name="Break-and-run: unfinished high flag" log={unf}>
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>{side('long', 'Long')}</div>
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>{side('short', 'Short')}</div>
        <div style={smallText}>
          {unf && unf.sessions != null ? `${unf.sessions} session${unf.sessions === 1 ? '' : 's'} since ${unf.forwardFrom || '—'}. ` : ''}
          {unf && unf.readDue ? `Read due ${unf.readDue}. ` : ''}{unf && unf.readRule}
        </div>
      </SideLine>
      <SideLine name="Globex box break: pulled + bubbles (row 454)" log={box}>
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>
          {num(box && box.sessions)} session{box && box.sessions === 1 ? '' : 's'}, {num(box && box.glxBreaks)} Globex breaks, {num(box && box.fires)} fire{box && box.fires === 1 ? '' : 's'}{box && box.skipped ? `, ${box.skipped} skipped` : ''}
        </div>
        <div style={smallText}>
          Verdict: {(box && box.verdict) || '—'} (running test, bar {num(box && box.bar)}; parked at {num(box && box.nMax)} sessions). Since {(box && box.forwardFrom) || '—'}.
        </div>
      </SideLine>
      <SideLine name="RTH tussle breakout: flow agrees, broken side eaten through (row 468)" log={tus}>
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>
          {num(tus && tus.sessions)} session{tus && tus.sessions === 1 ? '' : 's'}, {num(tus && tus.rthBreaks)} RTH breakouts, {num(tus && tus.flowAgrees)} with flow agreeing, {num(tus && tus.fires)} fire{tus && tus.fires === 1 ? '' : 's'}{tus && tus.skipped ? `, ${tus.skipped} skipped` : ''}
        </div>
        <div style={smallText}>
          Verdict: {(tus && tus.verdict) || '—'} (running test, bar {num(tus && tus.bar)}; parked at {num(tus && tus.nMax)} sessions). Since {(tus && tus.forwardFrom) || '—'}.
        </div>
      </SideLine>
      <SideLine name="NQ inside the tussle, 10:00-10:59, no news spike in the hour before (row 471)" log={t10}>
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>
          {num(t10 && t10.sessions)} session{t10 && t10.sessions === 1 ? '' : 's'}, {num(t10 && t10.insideEntries)} inside entries (any hour), {num(t10 && t10.hour10)} at 10:00, {num(t10 && t10.newsSkipped)} skipped for news, {num(t10 && t10.fires)} trade{t10 && t10.fires === 1 ? '' : 's'}{t10 && t10.skipped ? `, ${t10.skipped} session${t10.skipped === 1 ? '' : 's'} skipped` : ''}
        </div>
        <div style={smallText}>
          Verdict: {(t10 && t10.verdict) || '—'} (running test, bar {num(t10 && t10.bar)}; parked at {num(t10 && t10.nMax)} sessions). About 5 trades a year, so this is a slow watch. Since {(t10 && t10.forwardFrom) || '—'}.
        </div>
      </SideLine>
    </div>
  );
}

export default function TrackingTournamentSection({ board, next }) {
  const head = <CardHead title="Tracking tournament" status="5 frozen entries" badge="Paper, not judged" badgeColor={MC.blue} />;
  if (board && board.state === 'ERROR') {
    return (
      <div style={cardBox}>
        {head}
        <div style={{ fontSize: 13, color: MC.red, lineHeight: 1.45 }}>The tracking board could not be read: {board.error || 'no detail given'}. The numbers are not shown until the next good log.</div>
      </div>
    );
  }
  if (!board || !Array.isArray(board.entries)) {
    return (
      <div style={cardBox}>
        {head}
        <div style={{ ...smallText, color: MC.amber }}>No forward days yet: this fills after the first daily log (forward days start 2026-12-10).</div>
      </div>
    );
  }
  const par = board.parity;
  return (
    <div style={cardBox}>
      {head}
      <div style={smallText}>
        Five ideas, each exactly as tested, tracked forward on paper from {board.forwardFrom}. No orders, no Sim1. Numbers show as they come; nothing is judged until each entry&apos;s read.
        {board.lastSession ? ` Scored through ${board.lastSession} (${board.sessionsScored} sessions).` : ' No forward session scored yet.'}
      </div>
      <DriftWarnings board={board} />
      {board.entries.map((e) => <EntryCard key={e.id} e={e} />)}
      <SideLogs logs={board.sideLogs} />
      <DetailsToggle label="Wiring checks, gaps, and what is planned next">
        {par && <div style={smallText}>Parity check (forward code vs research code, 2020-10 to 2020-12, signals only): {par.ok ? 'matches' : 'DOES NOT MATCH'} ({par.at}).</div>}
        {(board.knownGaps || []).map((g) => <div key={g} style={{ ...smallText, color: MC.amber }}>{g}</div>)}
        {(board.plannedNotInV1 || []).map((p) => <div key={p.name} style={smallText}>Planned, not in v1: {p.name}. {p.plain}</div>)}
        <div style={smallText}>As of {board.asOf} New York. Plan: {board.prereg}.</div>
      </DetailsToggle>
      {next && <NextSteps n={next} />}
    </div>
  );
}
