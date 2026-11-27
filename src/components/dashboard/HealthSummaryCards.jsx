import React from 'react';
import { MC, cardBox, CardHead, DetailsToggle, KvRow, numStyle } from './MonitorPrimitives.jsx';
import NextSteps from './NextSteps.jsx';

function InfoButton({ onClick, label = 'Card info' }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      style={{
        minWidth: 44,
        minHeight: 44,
        margin: '-8px -8px -8px 0',
        border: 'none',
        background: 'transparent',
        color: MC.light,
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        cursor: 'pointer',
        flexShrink: 0,
      }}
    >
      <span
        style={{
          width: 24,
          height: 24,
          borderRadius: 999,
          border: '1px solid rgba(148, 163, 184, 0.35)',
          background: 'rgba(148, 163, 184, 0.12)',
          fontSize: 12,
          fontWeight: 700,
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        i
      </span>
    </button>
  );
}

/**
 * 1-line summary of Liquidity-Pull daemon (SHADOW since 2026-11-24).
 */
export function VacuumLiveSummaryCard({ v, onInfo }) {
  if (!v || v.state !== 'OK') {
    return (
      <div id="vl-box" style={cardBox}>
        <CardHead title="Liquidity Pull" badge="SHADOW" badgeColor={MC.amber} />
        <div style={{ fontSize: 13, color: MC.amber }}>
          {!v ? 'Awaiting liquidity-pull summary.' : `Unavailable: ${v.error || v.state}`}
        </div>
      </div>
    );
  }
  const dm = v.daemon;
  const age = v.generatedAt ? Math.max(0, Math.round((Date.now() - Date.parse(v.generatedAt)) / 1000)) : 0;
  const la = dm && dm.loopAgeSec != null ? dm.loopAgeSec + age : null;
  const ok = Boolean(dm && la != null && la < 180 && dm.state === 'LIVE');
  const col = ok ? MC.green : (la != null && la < 900 ? MC.amber : MC.red);
  const sc = (v.sessionCounts || []).map((r) => `${r.track === 'GBX' ? 'GBX' : 'RTH'} ${r.n} (${r.taken})`).join(' · ') || '0 fires today';
  const ageStr = la == null ? 'n/a' : la >= 120 ? `${Math.round(la / 60)}m ago` : `${la}s ago`;

  return (
    <div id="vl-box" style={cardBox}>
      <CardHead
        title="Liquidity Pull"
        badge={dm ? `SHADOW · ${dm.state}` : 'SHADOW'}
        badgeColor={col}
        right={onInfo && <InfoButton label="Liquidity Pull info" onClick={() => onInfo({
          title: 'Liquidity Pull (Shadow)',
          subtitle: 'Shadow since 2026-11-24',
          body: (
            <div>
              <div>{v.rule || 'Shadow liquidity-pull expansion detector; parked for live orders since 2026-11-24.'}</div>
              {v.next && <NextSteps n={v.next} />}
            </div>
          ),
        })} />}
      />
      <div style={{ fontSize: 13, color: MC.light, marginBottom: 4, ...numStyle }}>
        Shadow since 2026-11-24 · Today: {sc} ({ageStr})
      </div>
      {(v.recent || []).length > 0 && (
        <DetailsToggle label={`Recent fires (${v.recent.length})`}>
          {v.recent.slice(0, 5).map((r, i) => (
            <KvRow key={i} k={`${String(r.d || '').slice(5)} ${r.t || ''}`} borderTop={i > 0}>
              <span>{r.track === 'GBX' ? 'GBX' : 'RTH'} {r.direction === 1 ? '▲' : '▼'} @{Number(r.sc).toFixed(2)}</span>
            </KvRow>
          ))}
        </DetailsToggle>
      )}
    </div>
  );
}

/**
 * AMT Tell live status + Stage 2 forward progress + 48h alarm count.
 */
export function TellHealthSummaryCard({ tellStatus, tellFw, msNext, onInfo }) {
  const dm = tellStatus?.daemon;
  const alarms = Array.isArray(tellStatus?.alarms) ? tellStatus.alarms : [];
  const todayFires = Array.isArray(tellStatus?.today?.fires) ? tellStatus.today.fires.length : 0;
  const alive = dm?.state === 'LIVE' || dm?.alive;
  const col = alarms.length > 0 ? MC.amber : (alive ? MC.green : MC.muted);

  return (
    <div id="tell-h-box" style={cardBox}>
      <CardHead
        title="AMT Tell & Alarms"
        badge={alarms.length ? `${alarms.length} alarms` : (alive ? 'LIVE' : 'Standby')}
        badgeColor={col}
        right={onInfo && <InfoButton label="AMT Tell info" onClick={() => onInfo({
          title: 'AMT Tell Stage 2 & Alarms',
          subtitle: 'Live node-ladder detector',
          body: (
            <div>
              <div>Stage 2 rules frozen until 150 trades on Sim1. Alarms show any 48h detector anomalies.</div>
              {msNext?.tell && <NextSteps n={msNext.tell} label="AMT tell Stage 2" />}
            </div>
          ),
        })} />}
      />
      <div style={{ fontSize: 13, color: MC.light, marginBottom: alarms.length ? 6 : 0, ...numStyle }}>
        {todayFires} fires today · Stage 2: {tellFw ? `${tellFw.trades}/${tellFw.floor} tr` : '—'} · 48h alarms: {alarms.length}
      </div>
      {alarms.length > 0 && (
        <DetailsToggle label={`Alarms (${alarms.length})`}>
          {alarms.slice(0, 6).map((a, i) => (
            <KvRow key={i} k={a.kind || a.type || 'Alarm'} borderTop={i > 0}>
              <span>{a.msg || a.message || String(a.t || '')}</span>
            </KvRow>
          ))}
        </DetailsToggle>
      )}
    </div>
  );
}

/**
 * Compact Sim1 Forward-Test summary linking to Models -> Now (sft-box).
 */
export function SimForwardSummaryCard({ simForwardTest, sim1Stepdown, onOpenModels }) {
  const streams = Array.isArray(simForwardTest?.streams) ? simForwardTest.streams : [];
  const totalClosed = streams.reduce((a, s) => a + (s.resolved_filled || 0), 0);
  const totalFires = streams.reduce((a, s) => a + (s.fires || 0), 0);
  const demoted = Array.isArray(sim1Stepdown?.demoted) ? sim1Stepdown.demoted.length : 0;

  return (
    <div id="sft-h-box" style={cardBox}>
      <CardHead
        title="Sim1 Forward Status"
        badge={`${totalClosed} closed · ${demoted} demoted`}
        badgeColor={demoted > 0 ? MC.red : MC.blue}
      />
      <div style={{ fontSize: 13, color: MC.light, marginBottom: 8, ...numStyle }}>
        {streams.length} blind streams ({totalFires} fires) · P&amp;L masked until each N
      </div>
      <button
        type="button"
        onClick={onOpenModels}
        style={{
          minHeight: 44,
          padding: '6px 14px',
          borderRadius: 999,
          border: '1px solid rgba(96, 165, 250, 0.35)',
          background: 'rgba(96, 165, 250, 0.1)',
          color: '#60a5fa',
          fontSize: 12.5,
          fontWeight: 600,
          cursor: 'pointer',
        }}
      >
        Counts per model &rarr;
      </button>
    </div>
  );
}
