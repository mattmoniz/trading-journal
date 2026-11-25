import React from 'react';
import { MC } from './MonitorPrimitives.jsx';

// Morning range readout (2026-11-24, user go; register row 163). Fed by GET /api/setups/monitor-summary -> dayOutlook
// (server/services/odteOrbOrders.js getDayOutlook: the same prior-close VIX1D / VIX percentile the live ODTE_ORB gate uses).
// Range only, never direction. cv-112: renders nothing when the field is absent (older server), a warning when data is missing.
const MAP = { WIDE_RANGE: ['Wide-range day expected', MC.amber], NORMAL: ['Normal day expected', MC.muted], CALM: ['Calm day expected', '#38bdf8'] };

export default function DayOutlookLine({ dayOutlook }) {
  const o = dayOutlook;
  if (!o) return null;
  if (o.state !== 'OK') {
    return (
      <div style={{ margin: '6px 0 8px', padding: '8px 10px', borderRadius: 8, border: `1px solid ${MC.amber}`, background: `${MC.amber}18`, fontSize: 13 }}>
        Day outlook: no 0DTE data yet for the prior close ({o.basedOnClose || '?'})
      </div>
    );
  }
  const [label, color] = MAP[o.label] || ['Unknown', MC.muted];
  const orb = o.odteOrbArmedToday ? '0DTE breakout ARMED today' : '0DTE breakout off today (paper only)';
  return (
    <div style={{ margin: '6px 0 8px', padding: '8px 10px', borderRadius: 8, border: `1px solid ${color}`, background: `${color}14`, fontSize: 13 }}>
      <b style={{ color }}>{label}</b>{' '}
      <span style={{ color: '#94a3b8' }}>(0DTE demand {Math.round((o.pct || 0) * 100)}th pct, close {o.basedOnClose})</span>
      <br />
      <span style={{ color: '#cbd5e1' }}>
        {orb}
        {o.odteOrbToday ? ` · today: ${o.odteOrbToday.live} live / ${o.odteOrbToday.shadow} paper` : ''}
      </span>{' '}
      <span style={{ color: '#94a3b8', fontSize: 12 }}>· range only, no direction</span>
    </div>
  );
}
