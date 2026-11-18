import React from 'react';

// Health strip at the top of the Monitor & Learning page (2026-11-18, user: "clean up the page ... more visual, relevant to what we're working on now").
// Why: the liquidity-pull and Argon detectors died on 2026-11-16 ~23:10 ET and nothing on this page showed it for ~32 hours. Fed by
// GET /api/setups/monitor-summary -> jobHealth.detectors (server/services/detectorHealth.js, live, read-only) plus the age of /learning_monitor.json.
// cv-112: tolerates an absent `detectors` key (old server process) and shows that instead of hiding.
const COL = { OK: '#22c55e', IDLE: '#64748b', WARN: '#f59e0b', DOWN: '#ef4444', ERROR: '#ef4444' };

export default function HealthStrip({ jobHealth, dataGeneratedAt, msErr }) {
  const det = jobHealth?.detectors;
  const ageMin = dataGeneratedAt ? Math.round((Date.now() - Date.parse(dataGeneratedAt)) / 60000) : null;
  const chip = (key, name, state, detail, fix) => (
    <div key={key} title={fix ? `${detail} · fix: ${fix}` : detail} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 10px', borderRadius: 14, background: 'var(--card-bg)', border: `1px solid ${COL[state] || '#64748b'}`, fontSize: 12.5 }}>
      <span style={{ width: 9, height: 9, borderRadius: 5, background: COL[state] || '#64748b', display: 'inline-block' }} />
      <span style={{ fontWeight: 600 }}>{name}</span><span style={{ color: '#94a3b8' }}>{state === 'DOWN' ? 'DOWN' : detail}</span>
    </div>);
  const failing = (jobHealth?.failing || []).length, stuck = (jobHealth?.stuck || []).length;
  return (
    <div style={{ margin: '6px 0 14px' }}>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {msErr && chip('srv', 'Server summary', 'DOWN', msErr)}
        {!msErr && !det && chip('det', 'Detectors', 'WARN', 'not reported yet (server restart pending)')}
        {(det?.items || []).map((i) => chip(i.key, i.name, i.state, i.detail, i.fix))}
        {jobHealth && chip('jobs', 'Scheduled jobs', failing || stuck ? 'WARN' : 'OK', failing || stuck ? `${failing} failing, ${stuck} stuck` : `${jobHealth.jobsTracked ?? 0} healthy`)}
        {ageMin != null && chip('data', 'Page data', ageMin > 26 * 60 ? 'DOWN' : ageMin > 90 ? 'WARN' : 'OK', `built ${ageMin < 60 ? `${ageMin} min` : `${Math.round(ageMin / 60)} h`} ago`)}
      </div>
      {(det?.items || []).some((i) => i.state === 'DOWN') && <div style={{ fontSize: 12, color: '#ef4444', marginTop: 6 }}>Down: {det.items.filter((i) => i.state === 'DOWN').map((i) => `${i.name} (fix: ${i.fix})`).join(' · ')}</div>}
    </div>
  );
}
