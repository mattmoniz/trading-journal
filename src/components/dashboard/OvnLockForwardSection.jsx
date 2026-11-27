import React from 'react';
import { MC, cardBox, smallText, CardHead, ProgressBar, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// J140: Compact Models -> History card for the OVN profit-lock forward tracker (cv-112 tolerant).
const fmtUsd = (v) => {
  const n = Number(v || 0);
  return `${n < 0 ? '-' : '+'}$${Math.abs(n).toFixed(0)}`;
};

export default function OvnLockForwardSection({ board }) {
  const title = 'OVN Profit Lock (Forward)';
  const nTriggered = Number(board?.nTriggered ?? 0);
  const finalTarget = Number(board?.finalTarget ?? 20);
  const interimTarget = Number(board?.interimTarget ?? 10);
  const nFires = Number(board?.nFires ?? 0);
  const cumDelta = Number(board?.cumDeltaDollars ?? 0);
  const hasData = board && board.state === 'OK';
  const deltaColor = cumDelta > 0 ? MC.green : (cumDelta < 0 ? MC.red : MC.muted);
  const badge = board?.finalReadReady ? 'Read due (20)' : (board?.interimReadReady ? 'Interim due (10)' : `${nTriggered}/${finalTarget} triggered`);
  const badgeColor = board?.finalReadReady ? MC.green : (board?.interimReadReady ? MC.amber : MC.blue);
  const next = board?.next || {};

  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={hasData ? `${nFires} fires since ${board.forwardStart || '2026-11-28'}` : 'Log-only shadow · awaiting fires'}
        badge={badge}
        badgeColor={badgeColor}
      />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 10, marginBottom: 6 }}>
        <div style={{ fontSize: 15, fontWeight: 700, ...numStyle }}>
          {nTriggered} / {finalTarget} <span style={{ fontSize: 12, fontWeight: 500, color: MC.muted }}>triggered</span>
        </div>
        <div style={{ fontSize: 15, fontWeight: 700, color: deltaColor, ...numStyle }}>
          {fmtUsd(cumDelta)} <span style={{ fontSize: 11.5, fontWeight: 500, color: MC.muted }}>cum delta</span>
        </div>
      </div>
      <ProgressBar value={nTriggered} max={finalTarget || 1} color={badgeColor} height={5} />
      {!hasData && (
        <div style={{ ...smallText, color: MC.amber, marginTop: 6 }}>
          No forward OVN lock file yet (fills at nightly build; 0/{finalTarget} triggered).
        </div>
      )}
      <DetailsToggle label="(i) Rule & next-step tree">
        <div style={{ ...smallText, marginBottom: 6 }}>
          <b>Frozen rule (J138):</b> {next.rule || 'Immediate trail on OVERNIGHT_ORDERFLOW_* (ACTIVE + SHADOW, primary cluster, fired >= 2026-11-28): trigger at 1.5x planned risk (floor 10 pt), lock 75% of peak open profit, floor-preserving ratchet (cv-035), causal 1-min checkpoints (cv-118), cv-030 gap fills.'}
        </div>
        <div style={{ ...smallText, marginBottom: 4 }}>
          <b>Read schedule:</b> {next.review || `Interim check at ${interimTarget} triggered; final read at ${finalTarget} triggered (register row 207).`}
        </div>
        <div style={{ ...smallText, color: MC.green, marginBottom: 4 }}>
          <b>If confirmed:</b> {next.ifConfirmed || 'Positive delta beating post-trigger random-exit placebo (p <= 0.10) at 20 triggered -> ask user go before live stop-lock wiring.'}
        </div>
        <div style={{ ...smallText, color: MC.red }}>
          <b>If failed:</b> {next.ifFailed || 'Delta <= 0 or fails placebo (p > 0.10) at 20 triggered -> park (co-025).'}
        </div>
      </DetailsToggle>
    </div>
  );
}
