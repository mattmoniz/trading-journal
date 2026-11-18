import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Capitulation-exit overlay FORWARD SHADOW section (2026-11-09, register row 30).
const usd = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Number(v)).toFixed(0)}`);
const Progress = ({ label, p }) => (
  <div style={{ padding: '3px 0' }}>
    <KvRow k={label}>
      <b>{p.events || 0}/{p.floorEvents || 0}</b> ev · {p.days || 0}/{p.floorDays || 0}d
      {p.events ? <> · Δ {usd(p.meanDelta)}</> : null}
    </KvRow>
    <ProgressBar value={p.events} max={p.floorEvents || 1} height={4} />
  </div>
);

export default function CapitulationShadowSection({ board }) {
  const title = 'Capitulation exit overlay';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no overlay data yet.</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const t = board.totals || {};
  const age = t.age_sec == null ? null : t.age_sec + Math.max(0, Math.round((Date.now() - Date.parse(board.generatedAt)) / 1000));
  const col = age != null && age < 36 * 3600 ? MC.green : MC.amber;
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`${t.sig || 0} signalled of ${t.fwd || 0} fwd`} badge="Shadow" badgeColor={col} />
      <Progress label="T1: boundary" p={board.c1 || {}} />
      <Progress label="T2: defended pivot" p={board.c2 || {}} />
      <Progress label="T3: failed sweep rev" p={board.c3 || {}} />
      <Progress label="F1: hold to capitulation" p={board.c4 || {}} />
      <div style={{ ...subBox, marginTop: 8, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600 }}>Latest signalled rows</div>
        <ShowAllList
          items={board.recent || []}
          limit={3}
          noun="rows"
          empty={<div style={smallText}>No signalled row yet.</div>}
          renderItem={(r) => (
            <div key={r.setup_id} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{r.t}</span>
              <span style={{ color: r.side === 1 ? MC.green : MC.red }}>{r.side === 1 ? '▲' : '▼'}</span>
              <span>{r.setup_type}</span>
              <span style={{ marginLeft: 'auto' }}>act {usd(r.actual)} · virt {usd(r.virt)}</span>
            </div>
          )}
        />
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>{board.rule}</div>
        <div style={smallText}>Logger: {age == null ? 'no rows' : `${age >= 7200 ? `${Math.round(age / 3600)}h` : `${Math.round(age / 60)}m`} ago`} · forward since {board.forwardFrom}: {t.fwd || 0} rows, {t.open_fwd || 0} open, {t.atb || 0} boundary, {t.piv || 0} pivot, {t.near || 0} near.</div>
        {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
