import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// Live watch flag (2026-12-07, register row 367; cv-110 / cv-112 / co-022): every test of the day's known edges with its number. LOG ONLY, no orders.
// Written each minute of the cash session by scripts/edge_plan/edge_test_watch.py into learning_monitor.json (key edgeTests). Each edge's sentence and tone come
// ready from the script (the phone page prints the same ones); the 2016-2025 rates come from row 366's saved result, never typed here (hr-019).

const WORDS = {
  NO_SESSION: 'No cash-session bars today (a holiday, or the bar feed is down).',
  ROLL_DAY: 'Contract roll day: no edges today (the tested sessions leave these days out too)',
  NO_ADR: 'Not enough recent sessions for the day range.',
  EDGES_NOT_AVAILABLE: 'Edges not available today',
  ERROR: 'The last pass failed',
};
const TONE = { now: MC.amber, held: MC.green, quiet: MC.text, gone: MC.red, off: MC.muted };
const px = (v) => Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const minOf = (s) => Number(String(s).slice(11, 13)) * 60 + Number(String(s).slice(14, 16));

function EdgeRow({ e }) {
  return (
    <div style={{ padding: '6px 0', borderTop: '1px solid rgba(148, 163, 184, 0.14)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13, color: MC.text, ...numStyle }}>
        <span style={{ fontWeight: 600 }}>
          <span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', marginRight: 6, background: TONE[e.tone] || MC.muted }} />
          {e.label || e.name}
        </span>
        <span>{px(e.level)}</span>
      </div>
      <div style={{ fontSize: 12.5, lineHeight: 1.4, marginTop: 2, color: e.tone === 'now' ? MC.amber : e.tone === 'off' ? MC.muted : MC.text }}>{e.text}</div>
    </div>
  );
}

function History({ hist }) {
  if (!hist || !Array.isArray(hist.byTest)) return null;
  return (
    <div style={{ ...subBox, padding: '6px 10px', marginTop: 8 }}>
      <div style={{ fontSize: 11.5, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 4 }}>
        {hist.window}: how often the edge held (in 100)
      </div>
      <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', fontSize: 12.5, color: MC.text, ...numStyle }}>
        {hist.byTest.map((x) => (
          <span key={x.label}>{x.label} test <strong>{Number(x.held).toFixed(1)}</strong> <span style={{ color: MC.muted }}>({Number(x.n).toLocaleString()} trades)</span></span>
        ))}
      </div>
      <div style={{ ...smallText, marginTop: 4 }}>Fading the edge was not shown at any test number.</div>
    </div>
  );
}

export default function EdgeTestsSection({ board }) {
  const title = 'Edge tests today';
  const head = <CardHead title={title} badge="Watch only" badgeColor={MC.blue} />;
  if (!board) {
    return <div style={cardBox}>{head}<div style={{ ...smallText, color: MC.amber }}>Not running yet: it starts with the next server restart.</div></div>;
  }
  if (board.state !== 'OK') {
    return (
      <div style={cardBox}>
        {head}
        <div style={{ ...smallText, color: MC.amber }}>{WORDS[board.state] || board.state}{board.why ? `: ${board.why}` : ''}</div>
        <div style={smallText}>as of {board.asOf}</div>
        <History hist={board.history} />
      </div>
    );
  }
  // a card that has stopped updating in cash hours says so (cv-103)
  const ny = new Date().toLocaleString('sv-SE', { timeZone: 'America/New_York' });
  const dow = new Date(`${ny.slice(0, 10)}T12:00:00Z`).getUTCDay();                // no 'stopped updating' banner at a weekend (review J230)
  const nyMin = minOf(ny), inCash = dow >= 1 && dow <= 5 && nyMin >= 572 && nyMin <= 960;
  const stale = inCash && (String(board.asOf).slice(0, 10) !== ny.slice(0, 10) || nyMin - minOf(board.asOf) > 4);
  const c = board.counts || {}, hist = board.history;
  const near = (board.edges || []).filter((e) => !e.far), farE = (board.edges || []).filter((e) => e.far);
  return (
    <div style={cardBox}>
      {head}
      <div style={{ ...smallText, marginBottom: 6, ...numStyle }}>
        as of {String(board.asOf).slice(11, 16)} New York · bars through {board.barsThrough} · last {px(board.lastClose)}
      </div>
      {stale && <div style={{ ...smallText, color: MC.amber }}>This has not updated since {String(board.asOf).slice(0, 16)}.</div>}
      {board.feedStale && <div style={{ ...smallText, color: MC.amber }}>No new bars since {board.barsThrough} (the feed is behind, or the market closed early).</div>}
      {board.contractChanged && <div style={{ ...smallText, color: MC.amber }}>The contract changed since the last session: the value-area levels are in the old contract&apos;s prices.</div>}
      <div style={{ display: 'flex', flexDirection: 'column' }}>
        {near.length ? near.map((e) => <EdgeRow key={`${e.kind}${e.side}`} e={e} />) : <div style={{ fontSize: 13, color: MC.light, padding: '6px 0' }}>No edge is in play right now.</div>}
      </div>
      {farE.length > 0 && (
        <DetailsToggle label={`${farE.length} more edge${farE.length === 1 ? '' : 's'}: price is outside the range, or no longer watched`}>
          <div style={{ display: 'flex', flexDirection: 'column' }}>{farE.map((e) => <EdgeRow key={`${e.kind}${e.side}`} e={e} />)}</div>
        </DetailsToggle>
      )}
      <History hist={hist} />
      <DetailsToggle label="What this is for, and what comes next">
        <div style={{ fontSize: 12.5, color: MC.text, lineHeight: 1.5, marginTop: 6 }}>
          <div>A learning aid: it shows which edge is being tested and which test it is. It places no order and nothing reads it to decide.</div>
          <div><strong>A test</strong> = price trades through the edge from inside the range and a bar closes back inside within 30 minutes. <strong>A new number</strong> needs price to have left the edge by {board.sepPts != null ? `${Number(board.sepPts).toFixed(1)} pts` : 'a tenth of the day range'} first.</div>
          {hist && (
            <div><strong>The one open question:</strong> from the 4th test on, does going WITH the break pay? Fading these tests lost on both 2010-2016 and 2016-2025; going with the break made money in both (clear on 2016-25 only). It is now read once together with two related spots (register row 376; its count is on the research board). 4th-or-later tests logged on time so far: {Number(c.fourthPlusOnTime || 0).toLocaleString()}.</div>
          )}
          <div><strong style={{ color: MC.green }}>Confirm:</strong> a paper log of trading with the break from the 4th test on, then Sim1.</div>
          <div><strong style={{ color: MC.amber }}>Fail:</strong> this stays a learning aid or is switched off.</div>
          <div><strong style={{ color: MC.blue }}>Continue:</strong> counts only until the read.</div>
          <div><strong>Log health:</strong> {Number(c.tests || 0).toLocaleString()} tests on {Number(c.days || 0).toLocaleString()} days; late rows {Number(c.lateRows || 0)}; days rebuilt {Number(c.daysRebuilt || 0)}, tests that differed {Number(c.rebuiltMismatch || 0)}.</div>
        </div>
      </DetailsToggle>
    </div>
  );
}
