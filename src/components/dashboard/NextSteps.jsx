import React from 'react';
import { MC } from './MonitorPrimitives.jsx';

// The written next-step tree of one monitor (CLAUDE.md co-022): when it is judged, what follows if it holds, what follows if it fails.
// `n` comes from the `nextSteps` key of GET /api/setups/monitor-summary (server/services/monitorNextSteps.js); renders nothing when absent. `label` names the monitor when a card shows several.
export default function NextSteps({ n, label }) {
  if (!n) return null;
  return (
    <div
      style={{
        marginTop: 10,
        padding: '8px 12px',
        borderRadius: 6,
        background: MC.subBg,
        border: '1px solid rgba(148, 163, 184, 0.14)',
        borderLeft: '3px solid #475569',
        fontSize: 12,
        color: MC.muted,
        lineHeight: 1.5,
      }}
    >
      <div><b style={{ color: MC.light }}>Next{label ? ` (${label})` : ''}:</b> {n.review}</div>
      <div><b style={{ color: MC.light }}>If it holds:</b> {n.ifConfirmed}</div>
      <div><b style={{ color: MC.light }}>If it fails:</b> {n.ifFailed}</div>
    </div>
  );
}
