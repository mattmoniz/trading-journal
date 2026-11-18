import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, Pill, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Virtual evaluation account section (2026-11-12, strategy review work plan step 9).
// Display only, places no orders. Every field tolerates being absent (cv-112).
const usd = (x) => (typeof x === 'number' && Number.isFinite(x) ? `${x >= 0 ? '+$' : '-$'}${Math.abs(x).toFixed(0)}` : 'n/a');
const tone = (x) => ((x ?? 0) >= 0 ? MC.green : MC.red);

function EvalMeter({ balance, floor, target }) {
  if (!Number.isFinite(balance) || !Number.isFinite(floor) || !Number.isFinite(target) || target <= floor) return null;
  const span = target - floor;
  const pct = Math.max(0, Math.min(100, ((balance - floor) / span) * 100));
  const zeroPct = Math.max(0, Math.min(100, ((0 - floor) / span) * 100));
  return (
    <div style={{ ...subBox, marginBottom: 8, padding: '7px 10px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: MC.muted, marginBottom: 5, ...numStyle }}>
        <span style={{ color: MC.red }}>Floor {usd(floor)}</span>
        <span>Bal <b style={{ color: tone(balance) }}>{usd(balance)}</b></span>
        <span style={{ color: MC.green }}>Target +${target}</span>
      </div>
      <div style={{ position: 'relative', height: 9, borderRadius: 999, background: 'linear-gradient(90deg, rgba(239,68,68,0.28) 0%, rgba(148,163,184,0.18) 40%, rgba(34,197,94,0.28) 100%)', border: '1px solid rgba(148,163,184,0.2)' }}>
        <div style={{ position: 'absolute', left: `${zeroPct}%`, top: -2, bottom: -2, width: 2, background: MC.muted, opacity: 0.7 }} title="$0" />
        <div style={{ position: 'absolute', left: `calc(${pct}% - 5px)`, top: -2, width: 11, height: 11, borderRadius: 999, background: tone(balance), border: '2px solid #0f172a', boxShadow: '0 0 0 1px rgba(255,255,255,0.25)' }} />
      </div>
    </div>
  );
}

export default function VirtualEvalSection({ board }) {
  const title = 'Virtual eval (Sim1)';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no virtual account yet (fills at next build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const o = board.open || {};
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`#${o.episode || 1}: ${usd(o.balance)} · cushion ${usd(o.cushion)}`}
        badge={`Attempt ${o.episode || 1} open`}
        badgeColor={tone(o.balance)}
      />
      <EvalMeter balance={o.balance} floor={o.floor} target={board.passTarget} />
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label="Open" value={usd(o.balance)} color={tone(o.balance)} sub={`${o.days || 0}d · ${o.trades || 0} tr`} />
        <KpiTile label="To target" value={usd(o.toTarget)} sub={`cushion ${usd(o.cushion)}`} />
        <KpiTile label={`All (${board.trades || 0})`} value={usd(board.total)} color={tone(board.total)} sub={`${usd(board.perTrade)}/tr`} />
      </div>
      <div style={{ ...subBox, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600, marginBottom: 2 }}>Recent closed trades</div>
        <ShowAllList
          items={board.last10 || []}
          limit={3}
          noun="trades"
          empty={<div style={smallText}>No closed trade yet.</div>}
          renderItem={(r) => (
            <div key={r.id} style={{ fontSize: 12.5, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '2px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace', whiteSpace: 'nowrap' }}>{String(r.exitAt || '').slice(5, 16)}</span>
              <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: MC.text }}>{r.type}</span>
              <b style={{ color: tone(r.net), whiteSpace: 'nowrap' }}>{usd(r.net)}</b>
            </div>
          )}
        />
      </div>
      <DetailsToggle label="Rules, attempts & next step">
        <div style={smallText}>
          Pass at +${board.passTarget}; floor = best end-of-day balance minus ${board.trailLoss}, any intraday touch busts; a pass or bust restarts at 0. From {board.start}. {board.limits}
        </div>
        {board.multiClose ? <div style={{ fontSize: 12.5, color: MC.amber }}>{board.multiClose} setup closed twice at the broker (first close counted)</div> : null}
        <div style={subBox}>
          <div style={{ ...smallText, fontWeight: 600, color: MC.light, marginBottom: 4 }}>Finished attempts</div>
          {(board.attempts || []).length === 0 ? <div style={smallText}>No finished attempt yet.</div> : board.attempts.map((a) => (
            <div key={a.episode} style={{ fontSize: 12.5, display: 'flex', alignItems: 'center', gap: 8, padding: '2px 0', flexWrap: 'wrap', ...numStyle }}>
              <Pill color={a.result === 'PASS' ? MC.green : MC.red}>{a.result}</Pill>
              <span>attempt {a.episode}: {a.start} to {a.end} · {a.days}d · {a.trades} tr</span>
            </div>
          ))}
        </div>
        {(board.next || []).map((x, i) => <div key={i} style={smallText}>{x}</div>)}
      </DetailsToggle>
    </div>
  );
}
