import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Tell context section (2026-11-03). Display and learning only: not validated, gates nothing.
const COL = { AGREES: MC.green, AGAINST: MC.red, NEUTRAL: MC.muted, UNKNOWN: MC.muted };
const LABELS = ['AGREES', 'AGAINST', 'NEUTRAL', 'UNKNOWN'];
const money = (v) => (v == null ? '--' : `${v < 0 ? '-' : '+'}$${Math.abs(v).toFixed(2)}`);

export default function TellContextSection({ board, next }) {
  const title = 'Tell context';
  if (!board || board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} />
        <div style={{ ...smallText, color: MC.amber }}>{!board ? 'The summary has no tell-context data yet (server restart pending).' : `Unavailable: ${board.error || board.state}.`}</div>
      </div>
    );
  }
  const { byLabel = {}, span = {}, reader = {}, recent = [], notes = [], minN, missing = [] } = board;
  const missingN = missing.reduce((a, m) => a + m.n, 0);
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${span.rows || 0} fires · ${span.days || 0}d`}
        badge={reader.childAlive ? 'Reader running' : 'Shadow'}
        badgeColor={reader.problem ? MC.amber : reader.childAlive ? MC.green : MC.muted}
      />
      {missingN > 0 && <div style={{ ...smallText, color: MC.amber, marginBottom: 6 }}>{missingN} fire(s) in last 7d missing context ({missing.map((m) => `${m.d}: ${m.n}`).join(', ')}).</div>}
      <div style={{ overflowX: 'auto', marginBottom: 8 }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, ...numStyle }}>
          <thead>
            <tr style={{ color: MC.muted, textAlign: 'left', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.03em' }}>
              <th style={{ padding: '3px 8px 4px 0' }}>Label</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Fires</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Closed</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Wins</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Broke</th>
              <th style={{ padding: '3px 0 4px', textAlign: 'right' }}>Per trade</th>
            </tr>
          </thead>
          <tbody>
            {LABELS.map((k) => {
              const x = byLabel[k] || {};
              return (
                <tr key={k} style={{ borderTop: '1px solid rgba(148, 163, 184, 0.14)' }}>
                  <td style={{ color: COL[k], fontWeight: 600, padding: '4px 8px 4px 0' }}>{k}</td>
                  <td style={{ padding: '4px 8px 4px 0' }}>{x.n ?? 0}</td>
                  <td style={{ padding: '4px 8px 4px 0' }}>{x.closed ?? 0}</td>
                  <td style={{ padding: '4px 8px 4px 0' }}>{x.wins ?? 0}</td>
                  <td style={{ padding: '4px 8px 4px 0' }}>{x.broke ?? 0}</td>
                  <td style={{ padding: '4px 0', textAlign: 'right', color: x.perTrade == null ? undefined : (x.perTrade < 0 ? MC.red : MC.green) }}>
                    {money(x.perTrade)}{x.belowFloor ? <span style={{ color: MC.muted }}> (N&lt;{minN})</span> : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div style={{ ...subBox, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600 }}>Latest tagged fires</div>
        <ShowAllList
          items={recent}
          limit={3}
          noun="fires"
          empty={<div style={smallText}>No recent fire.</div>}
          renderItem={(r) => (
            <div key={r.id} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '2px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{String(r.fired_at).slice(5, 16)}</span>
              <span style={{ color: r.direction === 1 ? MC.green : MC.red }}>{r.direction === 1 ? '▲' : '▼'}</span>
              <span style={{ color: COL[r.label], fontWeight: 600 }}>{r.label}</span>
              <span style={{ color: MC.muted }}>{r.tail === 'INSIDE' ? (r.location != null ? `${Math.round(r.location * 100)}%` : 'inside') : r.tail}</span>
              <span style={{ marginLeft: 'auto', color: r.net == null ? undefined : (r.net < 0 ? MC.red : MC.green) }}>{r.status === 'OPEN' ? 'open' : money(r.net)}</span>
            </div>
          )}
        />
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>Where each tell fire sat in the developing RTH value area when it fired. Not validated; gates nothing. Reader: {reader.problem || (reader.childAlive ? `running (${reader.session || ''})` : 'not running')}{span.backfilled ? ` · ${span.backfilled} backfilled` : ''}.</div>
        {notes.map((n, i) => <div key={i} style={smallText}>{n}</div>)}
        <NextSteps n={next} />
      </DetailsToggle>
    </div>
  );
}
