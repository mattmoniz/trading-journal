import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Execution ledger section (2026-11-11, strategy review work plan step 1).
// Display only: reads no outcome, places no orders. Every field tolerates being absent.
const th = { textAlign: 'left', fontWeight: 600, color: MC.muted, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.03em', padding: '3px 10px 4px 0' };
const thNum = { ...th, textAlign: 'right' };
const td = { fontSize: 12.5, padding: '4px 10px 4px 0', whiteSpace: 'nowrap', borderTop: '1px solid rgba(148, 163, 184, 0.12)', ...numStyle };
const tdNum = { ...td, textAlign: 'right', fontFamily: 'monospace' };
const f = (x, k = 1) => (typeof x === 'number' && Number.isFinite(x) ? x.toFixed(k) : 'n/a');
const pair = (o, k) => (o && o.n ? `${f(o.med, k)} / ${f(o.p90, k)}` : 'n/a');
const ROWS = [['fire_to_detect', 'Fire→detect (s)', 1], ['detect_to_submit', 'Detect→submit (s)', 1], ['fire_to_submit', 'Fire→submit (s)', 1], ['submit_to_fill', 'Submit→fill (s)', 1], ['gap_pts', 'Fill gap (pt)', 2]];

function Signal({ name, s }) {
  if (!s) return <div style={{ ...subBox, ...smallText, color: MC.amber }}>{name}: no data.</div>;
  const st = s.stats || {}, fd = s.flaggedDays;
  const fdTxt = !Array.isArray(fd)
    ? `not enough history (${s.days || 0} days logged, judged after 10 earlier days)`
    : (fd.length ? null : `none of ${s.days || 0} days`);
  return (
    <div style={subBox}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
        <b style={{ fontSize: 13.5, color: MC.text }}>{name}</b>
        <span style={{ fontSize: 12, color: MC.muted, ...numStyle }}>
          {s.n || 0} entries · {s.days || 0}d{s.firstDate ? ` (${s.firstDate.slice(5)}..${s.lastDate.slice(5)})` : ''}
        </span>
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th style={th}>Metric (med / p90)</th>
              <th style={thNum}>All</th>
              <th style={thNum}>Last 30</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([k, label, d]) => (
              <tr key={k}>
                <td style={td}>{label}</td>
                <td style={tdNum}>{pair(st[k] && st[k].all, d)}</td>
                <td style={tdNum}>{pair(st[k] && st[k].last30, d)}</td>
              </tr>
            ))}
            <tr>
              <td style={td}>Gap / risk</td>
              <td style={tdNum}>{pair(s.gapShareOfRisk && s.gapShareOfRisk.all, 2)}</td>
              <td style={tdNum}>{pair(s.gapShareOfRisk && s.gapShareOfRisk.last30, 2)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <DetailsToggle label={`Last ${(s.last10 || []).length} entries & flagged days`}>
        <div style={{ fontSize: 12, color: MC.light }}>
          <span style={{ color: MC.muted }}>Flagged days:</span>{' '}
          {fdTxt != null ? fdTxt : fd.map((x) => <span key={x.date}><b style={{ color: MC.amber }}>{x.date}</b> (med |gap| {f(x.medAbsGap, 2)} pt vs p90 {f(x.threshold, 2)}) </span>)}
        </div>
        <div style={{ fontSize: 11.5, color: MC.muted }}>fire→detect / detect→submit / fire→submit / submit→fill</div>
        <ShowAllList
          items={s.last10 || []}
          limit={3}
          noun="entries"
          empty={<div style={smallText}>No entry yet.</div>}
          renderItem={(r, i) => (
            <div key={`${r.t}-${i}`} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.1)' : undefined, ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{String(r.t || '').slice(5)}</span>
              <span style={{ color: r.side === 'LONG' ? MC.green : MC.red, fontWeight: 600 }}>{r.side === 'LONG' ? '▲' : '▼'}{r.track ? ` ${r.track === 'GBX' ? 'GBX' : r.track}` : ''}</span>
              <span style={{ fontFamily: 'monospace' }}>{[r.fire_to_detect, r.detect_to_submit, r.fire_to_submit, r.submit_to_fill].map((x) => f(x, 1)).join('/')}s</span>
              <span style={{ fontFamily: 'monospace', marginLeft: 'auto', color: (r.gap_pts ?? 0) > 2 ? MC.amber : MC.light }}>{f(r.gap_pts, 2)} pt</span>
            </div>
          )}
        />
      </DetailsToggle>
    </div>
  );
}

export default function ExecLedgerSection({ board }) {
  const title = 'Execution ledger';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no execution ledger yet (fills at next build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const tellMed = board.tell?.stats?.fire_to_submit?.all?.med;
  const tellGap = board.tell?.stats?.gap_pts?.all?.med;
  const summary = `Tell ${board.tell?.n || 0} (med ${f(tellMed, 1)}s / ${f(tellGap, 2)}pt) · Pull ${board.vacuum?.n || 0}`;
  return (
    <div style={cardBox}>
      <CardHead title={title} status={summary} badge="Sim1 market entries" badgeColor={MC.blue} />
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 8 }}>
        <Signal name="AMT tell" s={board.tell} />
        <Signal name="Liquidity pull" s={board.vacuum} />
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>Real market entries on Sim1: the delay from the signal to the order and the distance between the model price and the fill. The turn signal is not measured (no order is linked to it). Display only, no orders.</div>
        {(board.next || []).map((x, i) => <div key={i} style={smallText}>{x}</div>)}
      </DetailsToggle>
    </div>
  );
}
