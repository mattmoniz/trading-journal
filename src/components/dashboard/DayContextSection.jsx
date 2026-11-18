import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// Day context section (2026-11-04). Display only: gates nothing and is not a signal.
const f0 = (v) => (v == null ? 'n/a' : Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 }));
const f2 = (v) => (v == null ? 'n/a' : Number(v).toFixed(2));
const sg = (n) => `${n >= 0 ? '+' : ''}${f0(n)}`;

function Level({ L, up }) {
  return (
    <div style={{ padding: '4px 0', borderTop: '1px solid rgba(148, 163, 184, 0.14)', ...numStyle }}>
      <div style={{ display: 'flex', gap: 8, fontSize: 12.5 }}>
        <span>{up ? '▲' : '▼'}</span>
        <span style={{ fontFamily: 'monospace', whiteSpace: 'nowrap' }}>{f0(L.lo)}{L.hi > L.lo ? `–${f0(L.hi)}` : ''}</span>
        <span style={{ color: MC.muted }}>{f0(L.distPts)} pts · {f2(L.distAdr)} ADR · {L.kind} {String(L.date).slice(5)}</span>
        {L.touched && <span style={{ marginLeft: 'auto', color: MC.amber }}>touched</span>}
      </div>
    </div>
  );
}

function RotationRows({ r }) {
  if (!r) return <KvRow k="Rotation guide" borderTop><span style={{ color: MC.amber }}>not served yet</span></KvRow>;
  if (r.state === 'ERROR') return <KvRow k="Rotation guide" borderTop><span style={{ color: MC.amber }}>unavailable: {r.error || 'error'}</span></KvRow>;
  if (r.state !== 'OK') return <KvRow k="Rotation guide" borderTop><span style={{ color: MC.muted }}>{r.note || r.state}</span></KvRow>;
  const n = r.now;
  if (!n || !n.dir) return <KvRow k="Rotation (65 pt)" borderTop><span style={{ color: MC.muted }}>no 65-pt leg yet</span></KvRow>;
  return (
    <>
      <KvRow k="Rotation (65 pt)" borderTop><b>{n.dir}</b> from {n.anchorT} @{n.anchorPrice} ({n.size} pts, {n.minutesSinceConfirm}m ago)</KvRow>
      <KvRow k="Rotational VWAP" borderTop><b>{n.rvwap}</b> ({Math.abs(n.distPts)} pts {n.side.toLowerCase()}) · <b style={{ color: n.supported ? MC.green : MC.red }}>{n.supported ? 'supported' : 'LOST VWAP'}</b></KvRow>
    </>
  );
}

function DayStateText({ ds }) {
  if (!ds) return <span style={{ color: MC.muted }}>not served yet</span>;
  if (ds.error) return <span style={{ color: MC.amber }}>unavailable: {ds.error}</span>;
  const one = (x) => (!x ? 'none' : x.warmup ? 'warming' : (<b style={{ color: x.liquidation ? MC.red : x.meltUp ? MC.green : undefined }}>{x.state}</b>));
  return (<>RTH {one(ds.RTH)} · GBX {one(ds.GLOBEX)}</>);
}

export default function DayContextSection({ board, next }) {
  const title = 'Day context';
  if (!board || board.state !== 'OK') {
    return (<div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>{!board ? 'The summary has no day-context data yet (restart pending).' : `Unavailable: ${board.error || board.state}.`}</div></div>);
  }
  const { overnight: on, ib, watcher: w, above = [], below = [], notes = [] } = board;
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`ADR ${f0(board.adr)} pts · ${board.unfilledTotal} unfilled`} badge={board.stale ? 'STALE' : `${f2(board.price)}`} badgeColor={board.stale ? MC.amber : MC.blue} />
      <KvRow k="Overnight">{on ? `${f0(on.range)} pts (${f2(on.rangeAdr)} ADR) · net ${sg(on.net)} · low ${f2(on.low)}` : 'no bars yet'}</KvRow>
      <KvRow k="IB / Day state" borderTop>{ib ? ib.state : (board.ibNote || 'n/a')} · <DayStateText ds={board.dayState} /></KvRow>
      <RotationRows r={board.rotation} />
      <DetailsToggle label={`Unfinished business (${board.unfilledTotal}), watcher & next step`}>
        <KvRow k="Latest bar">{board.asOf} · {board.ageMin != null ? `${board.ageMin} min old` : 'age unknown'}</KvRow>
        <KvRow k="Watcher" borderTop>{w ? `${w.state} since ${w.t}` : 'no state yet today'}</KvRow>
        <div style={subBox}>
          {(above.length || below.length) ? (
            <>
              <div style={{ ...smallText, margin: '2px 0', fontWeight: 600 }}>Above price</div>
              {above.length ? above.map((L, i) => <Level key={`a${i}`} L={L} up />) : <div style={smallText}>none</div>}
              <div style={{ ...smallText, margin: '6px 0 2px', fontWeight: 600 }}>Below price</div>
              {below.length ? below.map((L, i) => <Level key={`b${i}`} L={L} up={false} />) : <div style={smallText}>none</div>}
            </>
          ) : <div style={smallText}>No unfilled single prints or poor highs / lows in the last 5 sessions.</div>}
        </div>
        {notes.map((n, i) => <div key={i} style={smallText}>{n}</div>)}
        <NextSteps n={next} />
      </DetailsToggle>
    </div>
  );
}
