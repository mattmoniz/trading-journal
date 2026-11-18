import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Level-confluence TAG logger section (2026-11-09, register row 33).
const NAMES = { TELL: 'AMT tell', VACUUM: 'Vacuum onsets', TURN: 'Turn signal' };

export default function LevelConfluenceSection({ board }) {
  const title = 'Level confluence tags';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no level-confluence data yet.</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const totalTags = (board.setups || []).reduce((a, s) => a + (s.n || 0), 0);
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`${totalTags} tagged (floor ${board.floor})`} badge="Tag logger" badgeColor={MC.purple} />
      {(board.setups || []).map((s) => (
        <div key={s.setup} style={{ padding: '3px 0' }}>
          <KvRow k={NAMES[s.setup] || s.setup}>
            <b>{s.n}/{board.floor}</b> · {s.days}d · {s.defended} defended · {s.fresh_break} broke
          </KvRow>
          <ProgressBar value={s.n} max={board.floor || 1} height={4} />
        </div>
      ))}
      <div style={{ ...subBox, marginTop: 8, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600 }}>Latest tags</div>
        <ShowAllList
          items={board.recent || []}
          limit={3}
          noun="tags"
          empty={<div style={smallText}>No tag yet.</div>}
          renderItem={(r, i) => (
            <div key={i} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.1)' : undefined, ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{r.t}</span>
              <span style={{ color: r.d === 1 ? MC.green : MC.red }}>{r.d === 1 ? '▲' : '▼'}</span>
              <span>{NAMES[r.setup] || r.setup}</span>
              <span style={{ color: MC.muted, marginLeft: 'auto' }}>ahead {r.ahead_name || 'none'}{r.ahead != null ? ` ${r.ahead}` : ''}{r.defended ? ' · def' : ''}</span>
            </div>
          )}
        />
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>{board.rule}</div>
        {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
