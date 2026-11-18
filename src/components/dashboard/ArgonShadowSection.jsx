import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Argon liquidity-vacuum pullback LIVE SHADOW section (2026-11-08).
const pt = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(1)}`);
const outcome = (r) => (r && r.n_out ? `n=${r.n_out} · 10b ${pt(r.m10)} · 30b ${pt(r.m30)} · 60b ${pt(r.m60)} pt (${Math.round(100 * r.up30)}% up)` : 'no finished outcomes yet');

export default function ArgonShadowSection({ board }) {
  const title = 'Argon vacuum pullback';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no Argon shadow data yet.</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const dm = board.daemon;
  const age = board.generatedAt ? Math.max(0, Math.round((Date.now() - Date.parse(board.generatedAt)) / 1000)) : 0;
  const hb = dm && dm.heartbeatAgeSec != null ? dm.heartbeatAgeSec + age : null;
  const ok = dm && hb != null && hb < 180 && dm.state === 'LIVE';
  const col = ok ? MC.green : (hb != null && hb < 900 ? MC.amber : MC.red);
  const F = board.forward || {}; const C = F.cand || {}; const K = F.ffc || {}; const X = board.explore;
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`Setup ${C.n || 0} (${C.days || 0}d) · Ctrl ${K.n || 0}`} badge={dm ? dm.state : 'NO HEARTBEAT'} badgeColor={col} />
      {dm ? (
        <KvRow k="Detector"><b style={{ color: col }}>{dm.state}</b> <span style={{ color: MC.muted }}>{hb == null ? 'n/a' : `${hb >= 120 ? `${Math.round(hb / 60)}m` : `${hb}s`} ago`} · {dm.bars} bars · {dm.cand} setup / {dm.ffc} ctrl</span></KvRow>
      ) : <KvRow k="Detector"><span style={{ color: MC.red }}>no heartbeat</span></KvRow>}
      <KvRow k={`Setup (${board.forwardFrom}+)`} borderTop>{outcome(C)}</KvRow>
      <KvRow k="Control" borderTop>{outcome(K)}</KvRow>
      <div style={{ ...subBox, marginTop: 8, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600 }}>Latest setup fires</div>
        <ShowAllList
          items={board.recent || []}
          limit={3}
          noun="fires"
          empty={<div style={smallText}>No setup has fired yet.</div>}
          renderItem={(r, i) => (
            <div key={i} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.1)' : undefined, ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{String(r.d).slice(5)} {r.t}</span>
              <span style={{ color: r.direction === 1 ? MC.green : MC.red }}>{r.direction === 1 ? '▲' : '▼'}</span>
              <span style={{ fontFamily: 'monospace' }}>@{Number(r.ref).toFixed(2)}</span>
              <span style={{ color: MC.muted }}>risk {Number(r.risk).toFixed(1)}</span>
              <span style={{ fontFamily: 'monospace', marginLeft: 'auto' }}>{r.f30 == null ? 'open' : `${pt(r.f30)} pt`}</span>
            </div>
          )}
        />
      </div>
      {(board.alarms || []).length > 0 && <div style={{ ...smallText, color: MC.amber, marginTop: 6 }}>Alarms (3d): {board.alarms.map((x) => `${x.kind} ×${x.n}`).join(' · ')}</div>}
      <DetailsToggle label="Details, explore power & next step">
        <div style={smallText}>Watches the live tape for the Argon spec&apos;s pullback-reclaim setup and its plain fast-flow control. Watch only: no orders, not a validated edge. Outcomes are signed points before cost (~2 pt/MNQ).</div>
        <div style={smallText}>Sessions finished: {F.sessionsFinal || 0}{F.sessionsInvalid ? ` · ${F.sessionsInvalid} invalid` : ''}</div>
        {X && (
          <div style={subBox}>
            <KvRow k="Explore count">{X.triggers} fires on {X.scoredSessions} sessions · {X.activeDays} active days</KvRow>
            <KvRow k="Min detectable mean" borderTop>{pt(X.mdePool)} pt pooled · {pt(X.mdePair)} pt vs control (gate {X.gate} pt)</KvRow>
            <KvRow k="Days needed" borderTop>{X.activeDaysNeeded}</KvRow>
            <div style={{ ...smallText, color: MC.amber }}>{X.verdict}</div>
          </div>
        )}
        {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
