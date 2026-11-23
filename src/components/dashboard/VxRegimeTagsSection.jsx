import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, KvRow, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// VX regime tags card (J17, cv-110 / cv-112): counts only from fire_vx_tags since 2026-11-22 18:00 ET, never P&L by regime.
const REGIME_ROWS = [
  ['STRESS', 'STRESS', MC.red],
  ['CONTANGO', 'CONTANGO', MC.green],
  ['NEUTRAL', 'NEUTRAL', MC.blue],
  ['UNKNOWN', 'UNKNOWN', MC.amber],
];

const KIND_ROWS = [
  ['MARKET_MECHANICS', 'Market mechanics'],
  ['LEVEL', 'Level'],
  ['STRUCTURE', 'Structure'],
  ['OTHER', 'Other'],
];

export default function VxRegimeTagsSection({ board }) {
  const title = 'VX Calm/Stress Tags';
  if (!board || board.state === 'NO_DATA') {
    return (
      <div style={cardBox}>
        <CardHead title={title} status="not started" badge="Counts only · Tag logger" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>not started (fire_vx_tags table has no data yet).</div>
        {board?.next && (
          <DetailsToggle label="Details & next step">
            {board.rule && <div style={smallText}>{board.rule}</div>}
            <NextSteps n={board.next} label={null} />
          </DetailsToggle>
        )}
      </div>
    );
  }
  if (board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="Unavailable" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div>
      </div>
    );
  }

  const total = board.total ?? 0;
  const byRegime = board.byRegime || {};
  const byKind = board.byKind || {};
  const byKindRegime = board.byKindRegime || {};
  const unknownSharePct = total > 0 ? Math.round((1000 * (board.unknownShare || 0)) / 10) : 0;
  const latest = board.latestFiredAt ? String(board.latestFiredAt).slice(0, 16) : (board.latestTagAt ? String(board.latestTagAt).slice(0, 19).replace('T', ' ') : 'none');
  const reasons = board.unknownReasons || [];
  const status = total > 0
    ? `${total} tagged · ${unknownSharePct}% UNKNOWN · last ${latest}`
    : `0 tagged since ${board.since || '2026-11-22 18:00'}`;

  return (
    <div style={cardBox}>
      <CardHead title={title} status={status} badge="Counts only · Tag logger" badgeColor={MC.teal} />
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label={`Tagged (${board.since || '11-22 18:00'}+)`} value={total} sub={`latest ${latest}`} />
        <KpiTile
          label="UNKNOWN share"
          value={`${unknownSharePct}%`}
          sub={`${board.unknownCount ?? 0} of ${total}`}
          color={unknownSharePct > 20 ? MC.amber : MC.text}
        />
      </div>
      <div style={{ ...subBox, marginBottom: 8 }}>
        {REGIME_ROWS.map(([key, label, col], idx) => {
          const cnt = byRegime[key] ?? 0;
          const pct = total > 0 ? Math.round((100 * cnt) / total) : 0;
          return (
            <div key={key} style={{ padding: '3px 0', borderTop: idx > 0 ? '1px solid rgba(148, 163, 184, 0.12)' : undefined }}>
              <KvRow k={<span style={{ color: col, fontWeight: 600 }}>{label}</span>}>
                <b>{cnt}</b> <span style={{ color: MC.muted }}>({pct}%)</span>
              </KvRow>
              <ProgressBar value={cnt} max={total || 1} color={col} height={4} />
            </div>
          );
        })}
      </div>
      <div style={{ ...subBox, marginBottom: reasons.length ? 8 : 0 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600, marginBottom: 4 }}>By setup kind (counts only)</div>
        {KIND_ROWS.map(([key, label], idx) => {
          const kr = byKindRegime[key] || {};
          const detail = REGIME_ROWS.map(([rk]) => `${rk[0]}:${kr[rk] ?? 0}`).join(' ');
          return (
            <KvRow key={key} k={label} borderTop={idx > 0}>
              <span><b>{byKind[key] ?? 0}</b> <span style={{ color: MC.muted, fontSize: 11.5 }}>({detail})</span></span>
            </KvRow>
          );
        })}
      </div>
      {reasons.length > 0 && (
        <div style={{ ...subBox, marginTop: 8, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <div style={{ fontSize: 11.5, color: MC.amber, fontWeight: 600 }}>UNKNOWN reasons</div>
          <ShowAllList
            items={reasons}
            limit={4}
            noun="reasons"
            renderItem={(r) => (
              <div key={r.reason} style={{ fontSize: 12.5, display: 'flex', justifyContent: 'space-between', padding: '2px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
                <span style={{ color: MC.light, fontFamily: 'monospace' }}>{r.reason}</span>
                <b>{r.count}</b>
              </div>
            )}
          />
        </div>
      )}
      <DetailsToggle label="Details & next step">
        {board.rule && <div style={smallText}>{board.rule}</div>}
        {board.latestTagAt && <div style={smallText}>Latest tagged_at: {board.latestTagAt}</div>}
        {board.next && <NextSteps n={board.next} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{board.notes.join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
