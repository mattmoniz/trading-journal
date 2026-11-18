import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Watcher and shadow books section (2026-11-03). Display and learning only: NOT VALIDATED, nothing ordered or gated.
const STATE = { UNKNOWN: 'unknown (<60m RTH)', BALANCE_FORMING: 'balance forming', BALANCE_CONFIRMED: 'balance confirmed', DRIVE_UP: 'driving up', DRIVE_DOWN: 'driving down', DRIVE_UP_BUILDING: 'driving up (built)', DRIVE_DOWN_BUILDING: 'driving down (built)' };
const money = (v) => (v == null ? '--' : `${v < 0 ? '-' : '+'}$${Math.abs(v).toFixed(2)}`);
const tone = (v) => (v == null ? undefined : (v < 0 ? MC.red : MC.green));

export default function TellShadowSection({ board, next }) {
  if (!board || board.state !== 'OK' || !board.shadow) return null;
  const { watcher: w = {}, shadow: sh, missingShadow = [] } = board;
  const stateTxt = w.current ? (STATE[w.current] || w.current) : 'no data yet';
  return (
    <div style={cardBox}>
      <CardHead title="Watcher & shadow books" status={`${stateTxt} · ${sh.control.fires} fires`} badge="Shadow books" badgeColor={MC.purple} />
      {missingShadow.length > 0 && <div style={{ ...smallText, color: MC.amber, marginBottom: 6 }}>{missingShadow.reduce((a, m) => a + m.n, 0)} fire(s) missing shadow books.</div>}
      <div style={{ overflowX: 'auto', marginBottom: 6 }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5, ...numStyle }}>
          <thead>
            <tr style={{ color: MC.muted, textAlign: 'left', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.03em' }}>
              <th style={{ padding: '3px 8px 4px 0' }}>Book</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Differs</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Mean vs tell</th>
              <th style={{ padding: '3px 8px 4px 0' }}>Med vs tell</th>
              <th style={{ padding: '3px 0 4px' }}>B / W / S</th>
            </tr>
          </thead>
          <tbody>
            {[['B', 'B: value-edge stop'], ['C', 'C: flip AGAINST'], ['D', 'D: behind node 4'], ['E', 'E: Sierra node'], ['F', 'F: day extreme']].filter(([k]) => sh.books[k]).map(([k, name]) => {
              const b = sh.books[k];
              return (
                <tr key={k} style={{ borderTop: '1px solid rgba(148, 163, 184, 0.14)' }}>
                  <td style={{ padding: '4px 8px 4px 0' }}>{name}</td>
                  <td style={{ padding: '4px 8px 4px 0' }}>{b.changed}/{b.fires} ({b.days}d)</td>
                  <td style={{ padding: '4px 8px 4px 0', color: tone(b.meanDiff) }}>{money(b.meanDiff)}</td>
                  <td style={{ padding: '4px 8px 4px 0', color: tone(b.medianDiff) }}>{money(b.medianDiff)}</td>
                  <td style={{ padding: '4px 0' }}>{b.better == null ? `N<${b.floor || sh.minN}` : `${b.better}/${b.worse}/${b.same}`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <DetailsToggle label="Timeline, overrides, rules & next step">
        <div style={smallText}>The watcher reads how the day is developing; the shadow books re-run each tell fire with its own exit code, changing only the stop (B) or direction+stop (C).</div>
        <div style={smallText}>Control: {sh.control.fires} closed fires ({sh.control.days}d), mean {money(sh.control.mean)}, median {money(sh.control.median)} · parity: {sh.parityFailures ? `${sh.parityFailures} failure(s)` : 'exact'} · stability: {w.flipsPerDay ?? '--'} flips/d.</div>
        <div style={subBox}>
          <ShowAllList
            items={(w.timeline || []).slice(-8)}
            limit={4}
            noun="events"
            renderItem={(x, i) => <div key={i} style={{ fontSize: 12, display: 'flex', gap: 10, padding: '1px 0', ...numStyle }}><span style={{ color: MC.muted, fontFamily: 'monospace' }}>{x.t}</span><span>{STATE[x.state] || x.state}</span></div>}
          />
        </div>
        <div style={smallText}>Live override orders (sim): {(sh.live || []).length ? (sh.live || []).map((x) => `${x.order_state === 'LINKED_C' ? 'flip' : 'edge stop'} ${x.d} ${x.status === 'ACTIVE' ? 'open' : money(x.pnl)} (tell ${x.tell_sim_net == null ? 'n/a' : money(x.tell_sim_net)})`).join(' · ') : 'none yet'}</div>
        {(sh.notes || []).map((n, i) => <div key={i} style={smallText}>{n}</div>)}
        <NextSteps n={next} />
      </DetailsToggle>
    </div>
  );
}
