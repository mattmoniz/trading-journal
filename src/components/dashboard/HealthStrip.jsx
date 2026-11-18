import React from 'react';
import { MC, Pill } from './MonitorPrimitives.jsx';

// Health strip at the top of the Monitor & Learning page (2026-11-18).
// Fed by GET /api/setups/monitor-summary -> jobHealth.detectors (server/services/detectorHealth.js) + age of /learning_monitor.json.
// cv-112: tolerates an absent `detectors` key and shows "not reported yet" instead of hiding.
const COL = { OK: MC.green, IDLE: MC.muted, WARN: MC.amber, DOWN: MC.red, ERROR: MC.red };

export default function HealthStrip({ jobHealth, dataGeneratedAt, msErr }) {
  const det = jobHealth?.detectors;
  const ageMin = dataGeneratedAt ? Math.round((Date.now() - Date.parse(dataGeneratedAt)) / 60000) : null;
  const chip = (key, name, state, detail, fix) => {
    const c = COL[state] || MC.muted;
    const isHot = state === 'DOWN' || state === 'ERROR' || state === 'WARN';
    const bg = isHot ? `${c}18` : 'rgba(11, 17, 32, 0.45)';
    const border = isHot ? `1px solid ${c}` : `1px solid ${state === 'OK' ? 'rgba(34, 197, 94, 0.35)' : 'rgba(148, 163, 184, 0.25)'}`;
    return (
      <div
        key={key}
        title={fix ? `${detail} · fix: ${fix}` : detail}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 10px',
          borderRadius: 999,
          background: bg,
          border,
          fontSize: 12,
          lineHeight: 1.25,
        }}
      >
        <span style={{ width: 7, height: 7, borderRadius: 999, background: c, display: 'inline-block', flexShrink: 0 }} />
        <span style={{ fontWeight: 600, color: MC.text }}>{name}</span>
        <span style={{ color: state === 'DOWN' || state === 'ERROR' ? MC.red : MC.muted, fontWeight: state === 'DOWN' || state === 'ERROR' ? 700 : 500 }}>
          {state === 'DOWN' ? 'DOWN' : (state === 'OK' ? 'OK' : detail)}
        </span>
      </div>
    );
  };
  const failing = (jobHealth?.failing || []).length;
  const stuck = (jobHealth?.stuck || []).length;
  const downItems = (det?.items || []).filter((i) => i.state === 'DOWN');
  return (
    <div style={{ background: 'var(--card-bg)', border: `1px solid ${downItems.length || msErr ? 'rgba(239, 68, 68, 0.5)' : 'var(--border-color, #2d3659)'}`, borderRadius: 10, padding: '8px 12px', margin: '6px 0 12px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
        <span style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: MC.muted }}>System &amp; Detector Health</span>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          {downItems.length > 0 && <Pill color={MC.red}>{downItems.length} down</Pill>}
          {det && downItems.length === 0 && !msErr && <Pill color={MC.green}>All active live</Pill>}
        </div>
      </div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {msErr && chip('srv', 'Server summary', 'DOWN', msErr)}
        {!msErr && !det && chip('det', 'Detectors', 'WARN', 'not reported yet')}
        {(det?.items || []).map((i) => chip(i.key, i.name, i.state, i.detail, i.fix))}
        {jobHealth && chip('jobs', 'Jobs', failing || stuck ? 'WARN' : 'OK', failing || stuck ? `${failing} fail, ${stuck} stuck` : `${jobHealth.jobsTracked ?? 0} ok`)}
        {ageMin != null && chip('data', 'Data', ageMin > 26 * 60 ? 'DOWN' : ageMin > 90 ? 'WARN' : 'OK', `${ageMin < 60 ? `${ageMin}m` : `${Math.round(ageMin / 60)}h`} ago`)}
      </div>
      {downItems.length > 0 && (
        <div style={{ marginTop: 8, padding: '7px 10px', borderRadius: 8, background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.35)', fontSize: 12.5, color: MC.text, display: 'flex', flexDirection: 'column', gap: 4 }}>
          {downItems.map((i) => (
            <div key={i.key} style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <b style={{ color: MC.red }}>Down: {i.name}</b>
              <code style={{ fontSize: 12, padding: '1px 7px', borderRadius: 4, background: 'rgba(15, 23, 42, 0.8)', border: '1px solid rgba(239, 68, 68, 0.3)', color: MC.light }}>{i.fix}</code>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
