import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Overnight order-flow forward race section (2026-11-04).
const COL = { WATCHING: MC.muted, 'FIRST LOOK': MC.blue, INCONCLUSIVE: MC.amber, CONFIRMED: MC.green, FAILED: MC.red };
const money = (v) => (v == null ? 'n/a' : `${v < 0 ? '-' : '+'}$${Math.abs(v).toFixed(2)}`);

function Rule({ R }) {
  return (
    <div style={{ ...subBox, marginBottom: 6 }}>
      <KvRow k={<b style={{ color: MC.text }}>{R.label}</b>}>
        <span>{R.completeNights} nights · <b style={{ color: COL[R.status] || MC.muted }}>{R.status}</b></span>
      </KvRow>
      {R.completeNights > 0 && (
        <KvRow k="Mean / trade" borderTop>
          BASE {money(R.baseMean)} · RISK {money(R.riskMean)} · MOM {money(R.momMean)} · MIR {money(R.mirrorMean)}
        </KvRow>
      )}
    </div>
  );
}

export default function OvnArmsSection({ board }) {
  const title = 'Overnight order-flow race';
  if (!board || board.state !== 'OK') {
    return (<div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>{!board ? 'The summary has no overnight order-flow data yet.' : `Unavailable: ${board.error || board.state}.`}</div></div>);
  }
  const { research, live, nights = [], fires = [], notes = [] } = board;
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`Research ${research?.completeNights || 0}/15 · Live ${live?.completeNights || 0}`} badge="Shadow race" badgeColor={MC.purple} />
      <Rule R={research} />
      <Rule R={live} />
      <DetailsToggle label={`Nights (${nights.length}), shadow fires (${fires.length}) & next step`}>
        <div style={smallText}>Forward nights from {board.forwardFrom}. Live detector counts legs on closes only (threshold {board.liveLegsThreshold}).</div>
        <div style={smallText}><b>Research next:</b> {research.next}</div>
        <div style={smallText}><b>Live next:</b> {live.next}</div>
        <div style={subBox}>
          <ShowAllList
            items={nights}
            limit={5}
            noun="nights"
            empty={<div style={smallText}>No qualifying forward night yet.</div>}
            renderItem={(n) => (
              <div key={n.td} style={{ fontSize: 12.5, display: 'flex', gap: 8, padding: '2px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
                <span style={{ fontFamily: 'monospace', color: MC.muted }}>{String(n.td).slice(5)}</span>
                <span style={{ color: n.dir === 'LONG' ? MC.green : MC.red }}>{n.dir === 'LONG' ? '▲' : '▼'}</span>
                <span style={{ color: MC.muted }}>legs {n.legsHl}/{n.legsClose} · flow {n.flowPct}%</span>
                <span style={{ marginLeft: 'auto' }}>{n.complete ? money(n.base) : 'in progress'}</span>
              </div>
            )}
          />
        </div>
        {fires.length > 0 && (
          <div style={subBox}>
            {fires.map((f) => (
              <div key={`${f.d}-${f.setup_type}`} style={{ fontSize: 12.5, display: 'flex', gap: 8, padding: '2px 0', ...numStyle }}>
                <span style={{ fontFamily: 'monospace', color: MC.muted }}>{String(f.d).slice(5)}</span>
                <span>{String(f.setup_type).replace('OVERNIGHT_ORDERFLOW_', '')}</span>
                <span style={{ marginLeft: 'auto' }}>{f.pnl != null ? money(f.pnl) : 'open'}</span>
              </div>
            ))}
          </div>
        )}
        {notes.map((n, i) => <div key={i} style={smallText}>{n}</div>)}
      </DetailsToggle>
    </div>
  );
}
