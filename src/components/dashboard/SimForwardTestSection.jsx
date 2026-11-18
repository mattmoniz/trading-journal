import React from 'react';

// Sim1 forward test + drift guard progress in the Learning view (2026-11-12, prereg A30 / A30b / A30c, register rows 75 and 85; cv-110). Fed by the `simForwardTest`
// key of /learning_monitor.json (scripts/lib/simForwardTestSummary.mjs). COUNTS ONLY until each stream's single read. Display only. Tolerates an absent key (cv-112).
const small = { fontSize: 12, color: '#94a3b8', lineHeight: 1.5 };
const box = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };

export default function SimForwardTestSection({ board }) {
  const n = (board?.streams || []).length;
  const head = <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>Sim1 forward test{n ? ` (${n} streams)` : ''}: progress to each read</div>;
  if (!board) return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>learning_monitor.json has no forward-test data yet (it fills at the next monitor build).</div></div>;
  if (board.state !== 'OK') return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>Unavailable: {board.error || board.state}</div></div>;
  const g = board.guard || {};
  return (
    <div style={box}>
      {head}
      <div style={{ ...small, marginBottom: 6 }}>Counts only until each read (no results shown before it). Started {String(board.start || '').slice(0, 16)} ET.</div>
      {(board.streams || []).map((s) => {
        const done = s.resolved_filled || 0, goal = s.readAt || board.readAt || 60, pct = Math.min(100, Math.round((100 * done) / goal));
        return (
        <div key={s.name} style={{ fontSize: 13, padding: '3px 0' }}>
          {/* 2026-11-18 visual cleanup: progress bar toward the single read (counts only, never P&L) */}
          <div style={{ height: 6, background: 'var(--border-color, #334155)', borderRadius: 3, overflow: 'hidden', margin: '2px 0 3px' }}><div style={{ width: `${pct}%`, height: '100%', background: pct >= 100 ? '#22c55e' : '#3b82f6' }} /></div>
          <b>{s.name}</b> <span style={{ color: '#94a3b8' }}>({s.session})</span>: <b>{s.resolved_filled || 0} / {s.readAt || board.readAt}</b> traded and closed · {s.fires || 0} fires: {s.live || 0} live, {s.shadowed || 0} stayed shadow
          {s.closed_without_fill ? <span style={{ color: '#f59e0b' }}>, {s.closed_without_fill} closed without a fill</span> : null}
          {s.active ? null : <span style={{ color: '#ef4444' }}> · exemption removed</span>}
        </div>);
      })}
      <div style={{ fontSize: 13, padding: '4px 0 2px' }}><b>Entry drift guard (log only)</b>: <b>{g.filled_entries || 0} / {g.readAt || 30}</b> filled entries checked · would skip {g.would_skip || 0} · stale price {g.stale || 0}</div>
      {board.dayRegime && <div style={{ fontSize: 13, padding: '2px 0' }}><b>Day regime log (gap + level density)</b>: <b>{board.dayRegime.forwardDays} / {board.dayRegime.readAt}</b> forward days · gap down {board.dayRegime.gapDown} · dense map {board.dayRegime.dense}</div>}
      {(board.next || []).length > 0 && <div style={{ ...small, margin: '10px 0 2px' }}>{board.next.map((x, i) => <div key={i}>{x}</div>)}</div>}
    </div>
  );
}
