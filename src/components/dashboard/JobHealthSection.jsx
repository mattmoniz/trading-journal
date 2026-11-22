import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, Pill, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Scheduled-job health + de-duplicated alert digest (Fable audit F07/F08, 2026-11-10).
export default function JobHealthSection({ board }) {
  const title = 'Scheduled jobs & alerts';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>The monitor summary has no job-health data yet.</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const bad = board.failing.length + board.stuck.length;
  const al = board.alerts;
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${board.jobsTracked} tracked${al?.state === 'OK' ? ` · ${al.distinct} distinct alerts` : ''}`}
        badge={bad ? `${bad} need attention` : 'All healthy'}
        badgeColor={bad ? MC.red : MC.green}
      />
      {board.roster && board.roster.gateEnabled && board.roster.state !== 'OK' && (() => {
        const isEmpty = board.roster.state === 'EMPTY';
        const rosterCol = isEmpty ? MC.amber : MC.red;
        return (
          <div style={{ ...subBox, marginBottom: 8, borderLeft: `3px solid ${rosterCol}`, fontSize: 13 }}>
            <b style={{ color: rosterCol }}>Live roster {board.roster.state}</b>: {isEmpty ? 'no setup type chosen' : 'no current roster'}; fails closed to SHADOW (last {board.roster.runDate || 'never'}).{isEmpty ? ' (Sim1 forward-test setups run roster-exempt)' : ''}
          </div>
        );
      })()}
      {board.failing.map((j) => (
        <div key={j.name} style={{ ...subBox, marginBottom: 6, borderLeft: `3px solid ${MC.red}`, fontSize: 13 }}>
          <div><b style={{ color: MC.red }}>{j.name}</b> failed {j.consecutiveFailures}× (last {j.latestAt}; ok {j.lastSuccessAt || 'none in 14d'})</div>
          {j.lastError && <div style={{ ...smallText, marginTop: 2, overflowWrap: 'anywhere' }}>{j.lastError}</div>}
        </div>
      ))}
      {board.stuck.map((j) => (
        <div key={j.name} style={{ ...subBox, marginBottom: 6, borderLeft: `3px solid ${MC.amber}`, fontSize: 13 }}>
          <b style={{ color: MC.amber }}>{j.name}</b> started {j.latestAt} and never finished
        </div>
      ))}
      {!al || al.state !== 'OK' ? (
        <div style={{ ...smallText, color: MC.amber }}>Alerts unavailable: {al ? (al.error || al.state) : 'no data'}</div>
      ) : (
        <div style={{ ...subBox, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <div style={{ fontSize: 12, color: MC.muted, marginBottom: 4 }}>{al.lines} alert lines → {al.distinct} distinct warnings</div>
          <ShowAllList
            items={al.groups || []}
            limit={3}
            noun="alerts"
            renderItem={(g, i) => (
              <div key={i} style={{ fontSize: 12.5, padding: '4px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.12)' : undefined, lineHeight: 1.4, ...numStyle }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <Pill color={MC.amber}>{g.count}×</Pill>
                  <span style={{ fontWeight: 600, color: MC.light }}>[{g.tag}]</span>
                  <span style={{ color: MC.muted, fontSize: 11.5 }}>{g.firstAt === g.lastAt ? g.lastAt : `${g.firstAt}..${g.lastAt}`}</span>
                </div>
                <div style={{ ...smallText, overflowWrap: 'anywhere', marginTop: 2 }}>{g.sample}</div>
              </div>
            )}
          />
        </div>
      )}
      <DetailsToggle label="Details & next step">
        <div style={smallText}>Newest run of every scheduled job in the last 14 days (process_log), and the alert file ({al && al.windowBytes ? `last ${Math.round(al.windowBytes / 1048576)} MB` : ''}{al && al.fileBytes ? `, total ${Math.round(al.fileBytes / 1048576)} MB` : ''}) grouped so a repeated warning shows once with a count.</div>
        {board.nextSteps && (
          <div style={{ ...subBox, borderLeft: '3px solid #475569', fontSize: 12, color: MC.muted, lineHeight: 1.5 }}>
            <div><b style={{ color: MC.light }}>Next:</b> {board.nextSteps.review}</div>
            <div><b style={{ color: MC.light }}>If it holds:</b> {board.nextSteps.ifConfirmed}</div>
            <div><b style={{ color: MC.light }}>If it fails:</b> {board.nextSteps.ifFailed}</div>
          </div>
        )}
      </DetailsToggle>
    </div>
  );
}
