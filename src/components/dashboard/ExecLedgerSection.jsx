import React from 'react';

// Execution ledger section of the Learning view (2026-11-11, strategy review work plan step 1, CLAUDE.md cv-110). Fed by the `execLedger` key of /learning_monitor.json
// (scripts/lib/execLedgerSummary.mjs, rebuilt by scripts/learning_monitor_build.mjs; no fetch of its own). Display only: reads no outcome, places no orders. Every field tolerates being absent.
const small = { fontSize: 12, color: '#94a3b8', lineHeight: 1.5 };
const box = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };
const th = { textAlign: 'left', fontWeight: 600, color: '#94a3b8', fontSize: 12, padding: '2px 14px 2px 0' };
const td = { fontSize: 13, padding: '2px 14px 2px 0', whiteSpace: 'nowrap' };
const f = (x, k = 1) => (typeof x === 'number' && Number.isFinite(x) ? x.toFixed(k) : 'n/a');
const pair = (o, k) => (o && o.n ? `${f(o.med, k)} / ${f(o.p90, k)}` : 'n/a');
const ROWS = [['fire_to_detect', 'Fire to detect (s)', 1], ['detect_to_submit', 'Detect to submit (s)', 1], ['fire_to_submit', 'Fire to submit (s)', 1], ['submit_to_fill', 'Submit to fill (s)', 1], ['gap_pts', 'Fill gap (pt, + = worse)', 2]];

function Signal({ name, s }) {
  if (!s) return <div style={{ ...small, color: '#f59e0b', margin: '6px 0' }}>{name}: no data.</div>;
  const st = s.stats || {}, fd = s.flaggedDays;
  const fdTxt = !Array.isArray(fd)
    ? `not enough history (${s.days || 0} days logged, a day is judged once 10 earlier days exist)`
    : (fd.length ? null : `none of ${s.days || 0} days`);
  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ fontSize: 13 }}><b>{name}</b> <span style={{ color: '#94a3b8' }}>{s.n || 0} entries on {s.days || 0} days{s.firstDate ? ` (${s.firstDate} to ${s.lastDate})` : ''}</span></div>
      <table style={{ borderCollapse: 'collapse', marginTop: 2 }}>
        <thead><tr><th style={th}>median / 90th pct</th><th style={th}>all entries</th><th style={th}>last 30</th></tr></thead>
        <tbody>
          {ROWS.map(([k, label, d]) => <tr key={k}><td style={td}>{label}</td><td style={td}>{pair(st[k] && st[k].all, d)}</td><td style={td}>{pair(st[k] && st[k].last30, d)}</td></tr>)}
          <tr><td style={td}>Gap share of risk</td><td style={td}>{pair(s.gapShareOfRisk && s.gapShareOfRisk.all, 2)}</td><td style={td}>{pair(s.gapShareOfRisk && s.gapShareOfRisk.last30, 2)}</td></tr>
        </tbody>
      </table>
      <div style={{ fontSize: 12, margin: '4px 0 2px' }}><span style={{ color: '#94a3b8' }}>Flagged days:</span> {fdTxt != null ? fdTxt : fd.map((x) => <span key={x.date}><b style={{ color: '#f59e0b' }}>{x.date}</b> (median |gap| {f(x.medAbsGap, 2)} pt vs p90 {f(x.threshold, 2)}) </span>)}</div>
      <div style={{ ...small, margin: '4px 0 0' }}>Last 10 entries: fire to detect / detect to submit / fire to submit / submit to fill</div>
      {(s.last10 || []).length === 0 ? <div style={small}>No entry yet.</div> : s.last10.map((r, i) => (
        <div key={`${r.t}-${i}`} style={{ fontSize: 12.5, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '2px 0' }}>
          <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{String(r.t || '').slice(5)}</span>
          <span>{r.side === 'LONG' ? '▲ long' : '▼ short'}{r.track ? ` ${r.track === 'GBX' ? 'Globex' : r.track}` : ''}</span>
          <span style={{ fontFamily: 'monospace' }}>{[r.fire_to_detect, r.detect_to_submit, r.fire_to_submit, r.submit_to_fill].map((x) => f(x, 1)).join(' / ')} s</span>
          <span style={{ fontFamily: 'monospace' }}>gap {f(r.gap_pts, 2)} pt</span>
        </div>))}
    </div>
  );
}

export default function ExecLedgerSection({ board }) {
  const head = <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>Execution ledger (how late and how far off each market entry is)</div>;
  if (!board) return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>learning_monitor.json has no execution ledger yet (it fills at the next monitor build).</div></div>;
  if (board.state !== 'OK') return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>Unavailable: {board.error || board.state}</div></div>;
  return (
    <div style={box}>
      {head}
      <div style={{ ...small, marginBottom: 4 }}>Real market entries on Sim1: the delay from the signal to the order and the distance between the model price and the fill. The turn signal is not measured (no order is linked to it). Display only, no orders.</div>
      <Signal name="AMT tell" s={board.tell} />
      <Signal name="Liquidity pull" s={board.vacuum} />
      {(board.next || []).length > 0 && <div style={{ ...small, margin: '10px 0 2px' }}>{board.next.map((x, i) => <div key={i}>{x}</div>)}</div>}
    </div>
  );
}
