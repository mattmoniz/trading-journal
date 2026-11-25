import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, DetailsToggle } from './MonitorPrimitives.jsx';

// "What's working now (shadow)" card (2026-11-25, user: "How do i track it"; cv-110 / cv-112). Fed by learning_monitor.json -> onoffShadow
// (scripts/lib/onoffShadowSummary.mjs, shadow journal rows 177 / 179). Counts and states only; no forward P&L before the read.
export default function OnOffShadowSection({ board }) {
  const title = "What's working now (shadow)";
  if (!board) return null;
  if (board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} status="not started" badge="Shadow · no orders" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>{board.state === 'NO_DATA' ? 'not started (the nightly journal has not written yet).' : `Unavailable: ${board.error || board.state}`}</div>
      </div>
    );
  }
  const ll = board.levelLock || {};
  const ro = board.runOver || {};
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${board.onCount || 0} ON · ${board.benchedCount || 0} benched · ${board.sessionsCollected || 0}/${board.sessionsNeeded || 30} sessions`}
        badge="Shadow · no orders"
        badgeColor={MC.teal || '#14b8a6'}
      />
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label={`Calls for ${board.decisionsFor}`} value={`${board.onCount || 0} ON / ${board.benchedCount || 0} benched`} sub={`${board.sessionsCollected || 0}/${board.sessionsNeeded || 30} sessions to the read`} />
        <KpiTile label={`Level lock (${ll.session || '-'})`} value={`${ll.wouldLock || 0} would block`} sub={`of ${ll.signals || 0} signals · random arm ${ll.randomSkip || 0}`} />
        <KpiTile label={`Run-over rule (${ro.session || '-'})`} value={`${ro.wouldBench || 0} would bench`} sub={`${ro.runOver || 0} run-over signals · ${ro.runOverSessions || 0}/${ro.runOverSessionsNeeded || 40} run-over days`} />
        {board.ml && (
          <KpiTile label={`ML model calls (${board.ml.decisionsFor})`} value={`${board.ml.gbmOn || 0} / ${board.ml.units || 0} ON (GBM)`} sub={`logistic ${board.ml.logisticOn || 0} ON · agrees with rule ${board.ml.agreeWithRule || 0} · ${board.ml.sessionsCollected || 0}/${board.ml.sessionsNeeded || 40} sessions`} />
        )}
        {board.inDay && (
          <KpiTile label={`Off-for-the-day rule (${board.inDay.session})`} value={`${board.inDay.wouldTurnOff || 0} would skip`} sub={`of ${board.inDay.signals || 0} signals · ${board.inDay.bigLoss || 0} big losses · random arm ${board.inDay.randomSkip || 0}`} />
        )}
      </div>
      <div style={subBox}>
        {(board.families || []).map((f) => (
          <div key={f.unit} style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13 }}>
            <span style={{ color: MC.text }}>{f.name}{f.flipped ? <b style={{ color: MC.amber }}> (flipped)</b> : null}</span>
            <span>
              <b style={{ color: f.state === 'ON' ? MC.green : MC.muted }}>{f.state}</b>{' '}
              <span style={{ color: MC.muted, fontSize: 12 }}>{f.losingDays}/{f.daysSeen} losing days</span>
            </span>
          </div>
        ))}
      </div>
      <DetailsToggle label="Details & next step">
        {board.rule && <div style={smallText}>{board.rule}</div>}
        {board.next && <NextSteps n={board.next} label={null} />}
        {board.byDirection && (
          <div style={{ ...subBox, marginTop: 8 }}>
            <div style={{ ...smallText, color: MC.muted }}>By direction, calls for {board.byDirection.decisionsFor}: {board.byDirection.onCount || 0} ON / {board.byDirection.benchedCount || 0} benched</div>
            {(board.byDirection.units || []).map((f) => (
              <div key={f.unit} style={{ display: 'flex', justifyContent: 'space-between', padding: '3px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13 }}>
                <span style={{ color: MC.text }}>{f.name}</span>
                <span>
                  <b style={{ color: f.state === 'ON' ? MC.green : MC.muted }}>{f.state}</b>{' '}
                  <span style={{ color: MC.muted, fontSize: 12 }}>{f.losingDays}/{f.daysSeen} losing days</span>
                </span>
              </div>
            ))}
          </div>
        )}
      </DetailsToggle>
    </div>
  );
}
