import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// 60-minute model WATCH-ONLY log section (2026-11-18). Fires only: no outcome or P&L is ever shown.
export default function MsmH60WatchSection({ board }) {
  const title = '60-minute model';
  if (!board) return <div style={cardBox}><CardHead title={title} badge="P&L sealed" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no 60-minute log yet (fills at nightly build).</div></div>;
  const isOk = board.state === 'OK';
  const summary = isOk ? `${board.sessions}d · ${board.fires} fires (${board.long}▲ / ${board.short}▼)` : 'UNPROVEN · awaiting close';
  return (
    <div style={cardBox}>
      <CardHead title={title} status={summary} badge="Watch only · P&L sealed" badgeColor={MC.amber} />
      {isOk && (
        <>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
            <KpiTile label={`Sessions (${board.since}+)`} value={board.sessions} sub={`last ${board.lastSession || 'n/a'}`} />
            <KpiTile label="Fires" value={board.fires} sub={`${board.long} long · ${board.short} short · ${board.eventsCusum} ev`} />
          </div>
          <div style={{ ...subBox, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <ShowAllList
              items={board.recent || []}
              limit={3}
              noun="fires"
              empty={<div style={smallText}>No fire yet.</div>}
              renderItem={(r, i) => (
                <div key={`${r.date}-${r.time_et}-${i}`} style={{ fontSize: 13, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '3px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.12)' : undefined, ...numStyle }}>
                  <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{r.date} {r.time_et}</span>
                  <span style={{ color: r.side === 'LONG' ? MC.green : MC.red, fontWeight: 600 }}>{r.side === 'LONG' ? '▲ long' : '▼ short'}</span>
                  <span style={{ fontFamily: 'monospace', marginLeft: 'auto' }}>{r.ref_price}</span>
                </div>
              )}
            />
          </div>
        </>
      )}
      <DetailsToggle label="Details & next step">
        {board.status && <div style={{ fontSize: 12.5, color: MC.amber }}>{board.status}</div>}
        {board.rule && <div style={smallText}>{board.rule}</div>}
        {!isOk && <div style={smallText}>No session logged yet; the first one is written after tonight&apos;s close.</div>}
        {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
