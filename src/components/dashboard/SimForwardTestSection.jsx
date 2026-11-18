import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, ProgressBar, Pill, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Sim1 forward test + drift guard progress (2026-11-12, prereg A30 / A30b / A30c, register rows 75 and 85; cv-110).
// COUNTS ONLY until each stream's single read. Tolerates an absent key (cv-112).

function StreamRow({ title, sub, done, goal, extra }) {
  const safeGoal = goal || 1;
  const pct = Math.min(100, Math.round((100 * (done || 0)) / safeGoal));
  const tone = pct >= 100 ? MC.green : done > 0 ? MC.blue : MC.muted;
  return (
    <div style={{ ...subBox, padding: '6px 10px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 4 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: MC.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }}>
          {title} {sub && <span style={{ color: MC.muted, fontWeight: 400, fontSize: 12 }}>{sub}</span>}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0, ...numStyle }}>
          <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>{done || 0}/{goal}</span>
          <Pill color={tone}>{pct}%</Pill>
        </div>
      </div>
      <ProgressBar value={done || 0} max={safeGoal} color={tone} height={4} />
      {extra && <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 3, ...numStyle }}>{extra}</div>}
    </div>
  );
}

export default function SimForwardTestSection({ board }) {
  const n = (board?.streams || []).length;
  const title = 'Sim1 forward test';
  if (!board) return <div style={cardBox}><CardHead title={title} badge="Counts only" badgeColor={MC.blue} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no forward-test data yet (fills at next build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const g = board.guard || {};
  const streams = (board.streams || []).slice().sort((a, b) => {
    const pa = (a.resolved_filled || 0) / (a.readAt || board.readAt || 60);
    const pb = (b.resolved_filled || 0) / (b.readAt || board.readAt || 60);
    return pb - pa || (b.fires || 0) - (a.fires || 0);
  });
  const totalClosed = streams.reduce((acc, s) => acc + (s.resolved_filled || 0), 0);
  const totalFires = streams.reduce((acc, s) => acc + (s.fires || 0), 0);
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${n} streams · ${totalClosed} closed (${totalFires} fires)`}
        badge="Counts only · P&L blind"
        badgeColor={MC.blue}
      />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <ShowAllList
          items={streams}
          limit={3}
          noun="streams"
          renderItem={(s) => (
            <StreamRow
              key={s.name}
              title={s.name}
              sub={s.session}
              done={s.resolved_filled || 0}
              goal={s.readAt || board.readAt || 60}
              extra={
                <>
                  {s.fires || 0} fires ({s.live || 0} live, {s.shadowed || 0} shadow)
                  {s.closed_without_fill ? <span style={{ color: MC.amber }}> · {s.closed_without_fill} no-fill</span> : null}
                  {s.active ? null : <span style={{ color: MC.red }}> · exemption removed</span>}
                </>
              }
            />
          )}
        />
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 6 }}>
          <StreamRow
            title="Entry drift guard"
            sub="log"
            done={g.filled_entries || 0}
            goal={g.readAt || 30}
            extra={`skip ${g.would_skip || 0} · stale ${g.stale || 0}`}
          />
          {board.dayRegime && (
            <StreamRow
              title="Day regime log"
              sub="gap + density"
              done={board.dayRegime.forwardDays}
              goal={board.dayRegime.readAt}
              extra={`gap down ${board.dayRegime.gapDown} · dense ${board.dayRegime.dense}`}
            />
          )}
        </div>
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>Counts only until each read (no results shown before it). Started {String(board.start || '').slice(0, 16)} ET.</div>
        {(board.next || []).map((x, i) => <div key={i} style={smallText}>{x}</div>)}
      </DetailsToggle>
    </div>
  );
}
