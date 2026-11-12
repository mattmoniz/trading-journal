import React from 'react';

// Virtual evaluation account section of the Learning view (2026-11-12, strategy review work plan step 9, CLAUDE.md cv-110). Fed by the `virtualEval` key of /learning_monitor.json
// (scripts/lib/virtualEvalAccount.mjs; nightly build + the detector's per-minute refresh; no fetch of its own). The account rules the user stated, on real Sim1 broker fills.
// Display only, places no orders. Every field tolerates being absent (cv-112).
const small = { fontSize: 12, color: '#94a3b8', lineHeight: 1.5 };
const box = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };
const usd = (x) => (typeof x === 'number' && Number.isFinite(x) ? `${x >= 0 ? '+$' : '-$'}${Math.abs(x).toFixed(0)}` : 'n/a');
const tone = (x) => ((x ?? 0) >= 0 ? '#22c55e' : '#ef4444');

export default function VirtualEvalSection({ board }) {
  const head = <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>Virtual evaluation account (the account rules on real Sim1 fills)</div>;
  if (!board) return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>learning_monitor.json has no virtual account yet (it fills at the next monitor build).</div></div>;
  if (board.state !== 'OK') return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>Unavailable: {board.error || board.state}</div></div>;
  const o = board.open || {};
  return (
    <div style={box}>
      {head}
      <div style={{ ...small, marginBottom: 6 }}>
        Pass at +${board.passTarget}; floor = best end-of-day balance minus ${board.trailLoss}, any intraday touch busts; a pass or bust restarts at 0. From {board.start}. {board.limits}
      </div>
      <div style={{ fontSize: 13, marginBottom: 4 }}>
        Attempt {o.episode || 1} (open): <b style={{ color: tone(o.balance) }}>{usd(o.balance)}</b> · floor {usd(o.floor)} · cushion <b>{usd(o.cushion)}</b> · to target {usd(o.toTarget)} · {o.days || 0} days, {o.trades || 0} trades
      </div>
      <div style={{ fontSize: 13, marginBottom: 6 }}>
        All trades: {board.trades || 0} · total <span style={{ color: tone(board.total) }}>{usd(board.total)}</span> · {usd(board.perTrade)} a trade
        {board.multiClose ? <span style={{ color: '#f59e0b' }}> · {board.multiClose} setup closed twice at the broker (first close counted)</span> : null}
      </div>
      <div style={small}>Finished attempts</div>
      {(board.attempts || []).length === 0 ? <div style={small}>No finished attempt yet.</div> : board.attempts.map((a) => (
        <div key={a.episode} style={{ fontSize: 12.5 }}>
          <b style={{ color: a.result === 'PASS' ? '#22c55e' : '#ef4444' }}>{a.result}</b> attempt {a.episode}: {a.start} to {a.end} · {a.days} days · {a.trades} trades
        </div>))}
      <div style={{ ...small, marginTop: 6 }}>Last 10 closed trades</div>
      {(board.last10 || []).map((r) => (
        <div key={r.id} style={{ fontSize: 12.5, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '1px 0' }}>
          <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{String(r.exitAt || '').slice(5, 16)}</span>
          <span>{r.type}</span>
          <span style={{ color: tone(r.net) }}>{usd(r.net)}</span>
        </div>))}
      {(board.next || []).length > 0 && <div style={{ ...small, margin: '10px 0 2px' }}>{board.next.map((x, i) => <div key={i}>{x}</div>)}</div>}
    </div>
  );
}
