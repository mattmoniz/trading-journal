import React from 'react';
import NextSteps from './NextSteps.jsx';

// 60-minute model WATCH-ONLY log section of the Learning view (2026-11-18, user: "Yes log", "Fires are fine"; cv-110). Fed by the `msmH60Watch` key of
// /learning_monitor.json (scripts/lib/msmH60WatchSummary.mjs; counts written nightly by scripts/msm/forward_h60.py --model sf --count). Fires only:
// no outcome or P&L is ever shown (sealed for a future prospective test). Never places orders.
const small = { fontSize: 12, color: '#94a3b8', lineHeight: 1.5 };
const box = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };
const Row = ({ k, children }) => <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, fontSize: 13, padding: '2px 0' }}><span style={{ color: '#94a3b8' }}>{k}</span><span style={{ textAlign: 'right' }}>{children}</span></div>;

export default function MsmH60WatchSection({ board }) {
  const head = <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>60-minute model (watch only, no orders, P&amp;L sealed)</div>;
  if (!board) return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>learning_monitor.json has no 60-minute log yet (it fills at the nightly build).</div></div>;
  const status = <div style={{ ...small, color: '#f59e0b', marginBottom: 6 }}>{board.status}</div>;
  if (board.state !== 'OK') return <div style={box}>{head}{status}<div style={small}>{board.rule}</div><div style={{ ...small, marginTop: 6 }}>No session logged yet; the first one is written after tonight&apos;s close.</div></div>;
  return (
    <div style={box}>
      {head}
      {status}
      <div style={{ ...small, marginBottom: 10 }}>{board.rule}</div>
      <Row k={`Sessions since ${board.since}`}><b>{board.sessions}</b> · last {board.lastSession || 'n/a'}</Row>
      <Row k="Fires">{board.fires} ({board.long} long · {board.short} short) of {board.eventsCusum} events</Row>
      <div style={{ ...small, margin: '8px 0 2px' }}>Latest fires (time ET, side, price at the decision)</div>
      {(board.recent || []).length === 0 ? <div style={small}>No fire yet.</div> : board.recent.map((r, i) => (
        <div key={`${r.date}-${r.time_et}-${i}`} style={{ fontSize: 13, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '2px 0' }}>
          <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{r.date} {r.time_et}</span><span>{r.side === 'LONG' ? '▲ long' : '▼ short'}</span><span>{r.ref_price}</span>
        </div>))}
      {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
      <div style={{ ...small, marginTop: 6 }}>{(board.notes || []).join(' ')}</div>
    </div>
  );
}
