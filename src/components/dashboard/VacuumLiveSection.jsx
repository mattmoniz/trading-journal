import React from 'react';
import NextSteps from './NextSteps.jsx';

// LIVE expansion-rule section of the Learning view (2026-11-09, the user's ORIGINAL idea, candidate Q4-5, CLAUDE.md cv-110). Fed by the `vacuumLive` key of /learning_monitor.json (scripts/lib/vacuumLiveSummary.mjs, refreshed by
// scripts/vacuum_live/shadow.py every minute and after each fire; no fetch of its own). Taken fires become real orders on the SIMULATED account (server/services/vacuumLiveOrders.js).
const small = { fontSize: 12, color: '#94a3b8', lineHeight: 1.5 };
const box = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };
const pt = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(1)}`);
const Row = ({ k, children }) => <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, fontSize: 13, padding: '2px 0' }}><span style={{ color: '#94a3b8' }}>{k}</span><span style={{ textAlign: 'right' }}>{children}</span></div>;

export default function VacuumLiveSection({ board }) {
  const head = <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>Liquidity pull, live (orders on Sim1)</div>;
  if (!board) return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>learning_monitor.json has no live-rule data yet.</div></div>;
  if (board.state !== 'OK') return <div style={box}>{head}<div style={{ ...small, color: '#f59e0b' }}>Unavailable: {board.error || board.state}</div></div>;
  const dm = board.daemon; const age = board.generatedAt ? Math.max(0, Math.round((Date.now() - Date.parse(board.generatedAt)) / 1000)) : 0;
  const la = dm && dm.loopAgeSec != null ? dm.loopAgeSec + age : null; const ok = dm && la != null && la < 180 && dm.state === 'LIVE'; const col = ok ? '#22c55e' : (la != null && la < 900 ? '#f59e0b' : '#ef4444');
  return (
    <div style={box}>
      {head}
      <div style={{ ...small, marginBottom: 10 }}>{board.rule}</div>
      {dm ? <>
        <Row k="Detector"><b style={{ color: col }}>{dm.state}</b> <span style={{ color: '#94a3b8' }}>{la == null ? 'n/a' : `${la >= 120 ? `${Math.round(la / 60)} min` : `${la} s`} since the last loop`} · session {dm.session}</span></Row>
        <Row k="This session">{dm.bars} bars · {dm.events} expansion events</Row>
      </> : <Row k="Detector"><span style={{ color: '#ef4444' }}>not reachable</span></Row>}
      <Row k="Latest session">{board.today || 'n/a'}: {(board.sessionCounts || []).map((r) => `${r.track === 'GBX' ? 'Globex' : 'RTH'} ${r.n} (${r.taken} taken)`).join(' · ') || 'none yet'}</Row>
      <div style={{ ...small, margin: '8px 0 2px' }}>Forward since {board.forwardFrom}</div>
      {(board.forward || []).length === 0 ? <div style={small}>No forward events yet.</div> : board.forward.map((r) => (
        <div key={r.track} style={{ fontSize: 13, padding: '2px 0' }}><b>{r.track === 'GBX' ? 'Globex' : 'RTH'}</b>: {r.n} events on {r.days} days · taken {r.taken} (results {r.taken_done}) · mean net per trade WITH the expansion, no stop {pt(r.net_nostop)} pt · with the 2.5x stop {pt(r.net_stop25)} pt · FADING it {pt(r.net_fade)} pt</div>))}
      <div style={{ ...small, margin: '8px 0 2px' }}>Orders on the simulated account (Sim1)</div>
      {board.orders && !board.orders.error ? <>
        <div style={{ fontSize: 13, padding: '2px 0' }}>{(board.orders.states || []).map((x) => `${x.track === 'GBX' ? 'Globex' : 'RTH'} ${String(x.st).toLowerCase().replace('skipped_', 'skipped: ')} ${x.n}`).join(' · ') || 'no taken event yet'}</div>
        {(board.orders.rows || []).length === 0 ? <div style={small}>No order yet: the next taken fire becomes a market order with a 2.5 x EMA10(TR) stop, held 30 bars.</div> : board.orders.rows.map((r) => (
          <div key={r.id} style={{ fontSize: 13, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '2px 0' }}>
            <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{r.t}</span><span>{r.setup_type === 'VACUUM_EXP_LONG' ? '▲ long' : '▼ short'}</span>
            <span>{r.fill == null ? 'no fill yet' : `filled ${Number(r.fill).toFixed(2)}`} · stop {Number(r.stop).toFixed(2)}</span>
            <b>{r.status === 'ACTIVE' ? 'OPEN' : `${r.resolution || r.status}${r.pnl == null ? '' : ` ${r.pnl >= 0 ? '+$' : '-$'}${Math.abs(r.pnl).toFixed(2)}`}`}</b>
          </div>))}
      </> : <div style={{ ...small, color: '#f59e0b' }}>Order status unavailable.</div>}
      <div style={{ ...small, margin: '8px 0 2px' }}>Bar-6 flag (forward, informational, gates nothing; judge at 30 deteriorating taken trades per track)</div>
      {(board.bar6 || []).length === 0 ? <div style={small}>No flagged trade yet.</div> : board.bar6.map((r) => (
        <div key={`${r.track}${r.src}${r.st}`} style={{ fontSize: 13, padding: '2px 0' }}><b>{r.track === 'GBX' ? 'Globex' : 'RTH'}</b> {String(r.st).toLowerCase()} ({r.src === 'LIVE' ? 'live flag' : 'flagged afterwards'}): {r.n} taken on {r.days} days · live exit {pt(r.net_a)} pt · cutting at bar 6 would change it by {pt(r.b_minus_a)} pt</div>))}
      <div style={{ ...small, margin: '8px 0 2px' }}>Latest fires</div>
      {(board.recent || []).length === 0 ? <div style={small}>No event logged yet.</div> : board.recent.map((r, i) => (
        <div key={i} style={{ fontSize: 13, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '2px 0' }}>
          <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{String(r.d).slice(5)} {r.t}</span><span>{r.track === 'GBX' ? 'Globex' : 'RTH'}</span><span>{r.direction === 1 ? '▲ long' : '▼ short'}</span><span style={{ fontFamily: 'monospace' }}>@ {Number(r.sc).toFixed(2)}</span>
          <span style={{ color: '#94a3b8' }}>Z {Number(r.z).toFixed(2)}{r.late > 3 ? ` · late ${Math.round(r.late)} min` : ''}</span><span>{r.taken ? 'taken' : 'skipped (position open)'}</span><span style={{ fontFamily: 'monospace' }}>{r.nn == null ? 'open' : `30 bars ${pt(r.f30)} pt`}</span>
        </div>))}
      {board.roc3 && !board.roc3.error && board.roc3.forward ? (() => {
        const r3 = board.roc3, f = r3.forward;
        return <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border-color, #334155)' }}>
          <div style={{ ...small, margin: '0 0 2px' }}>ROC3 arm (Globex only, log only, no orders; register row 36)</div>
          <div style={{ ...small, marginBottom: 6 }}>{r3.rule}</div>
          <Row k="Forward events">{f.n} on {f.days} {f.days === 1 ? 'day' : 'days'} · taken {f.taken} (results {f.taken_done}) of the {r3.floorTaken} needed{r3.backfill ? ` · ${r3.backfill} replayed after a restart, not counted` : ''}</Row>
          <Row k="Mean net per taken trade">no stop <b>{pt(f.net_nostop)}</b> pt · 2.5x stop {pt(f.net_stop25)} pt <span style={{ color: '#94a3b8' }}>{f.taken < 20 ? '(under 20 trades: not decisive)' : ''}</span></Row>
          <Row k="Live Globex ROC10, same period">{r3.roc10Gbx ? `${r3.roc10Gbx.taken} taken · no stop ${pt(r3.roc10Gbx.net_nostop)} pt` : 'n/a'}</Row>
          {(r3.recent || []).map((r, i) => (
            <div key={i} style={{ fontSize: 13, display: 'flex', gap: 10, flexWrap: 'wrap', padding: '2px 0' }}>
              <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>{String(r.d).slice(5)} {r.t}</span><span>{r.direction === 1 ? '▲ long' : '▼ short'}</span><span style={{ fontFamily: 'monospace' }}>@ {Number(r.sc).toFixed(2)}</span>
              <span style={{ color: '#94a3b8' }}>Z {Number(r.z).toFixed(2)}{r.late >= 3 ? ` · replayed, late ${Math.round(r.late)} min` : ''}</span><span>{r.taken ? 'taken' : 'skipped (position open)'}</span><span style={{ fontFamily: 'monospace' }}>{r.done ? `30 bars ${pt(r.nn)} pt` : 'open'}</span>
            </div>))}
          {r3.next && <NextSteps n={{ review: r3.next.review, ifConfirmed: r3.next.ifConfirmed, ifFailed: r3.next.ifFailed }} label={null} />}
        </div>;
      })() : (board.roc3 && board.roc3.error ? <div style={{ ...small, color: '#f59e0b', marginTop: 8 }}>ROC3 arm unavailable: {board.roc3.error}</div> : null)}
      {board.structureLog && !board.structureLog.error && board.structureLog.byOtf ? (() => {
        const sl = board.structureLog;
        const tally = (o, order) => ['LIVE', 'BACKFILL'].filter((k) => o && o[k]).map((k) => `${k === 'LIVE' ? 'live' : 'filled afterwards'}: ${order.map((c) => `${c} ${o[k][c] || 0}`).join(' · ')}`);
        const lines = (o, order) => { const t = tally(o, order); return t.length ? t.map((x, i) => <div key={i}>{x}</div>) : 'none yet'; };
        return <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border-color, #334155)' }}>
          <div style={{ ...small, margin: '0 0 2px' }}>Day structure log (log only, no orders; amendment A17)</div>
          <div style={{ ...small, marginBottom: 6 }}>{sl.rule}</div>
          <Row k="Final rows for the one read"><b>{sl.finalWithRth} / {sl.target}</b> <span style={{ color: '#94a3b8' }}>(taken RTH fires, one-way day WITH the trade, final hang-on result)</span></Row>
          <Row k="One-way day (WITH / AGAINST / NONE)">{lines(sl.byOtf, ['WITH', 'AGAINST', 'NONE'])}</Row>
          <Row k="RTH side of the range and VWAP (WITH / COUNTER / MIDDLE / PRE_IB)">{lines(sl.bySide, ['WITH', 'COUNTER', 'MIDDLE', 'PRE_IB'])}</Row>
          {sl.pending ? <div style={small}>{sl.pending} rows not yet classified (the detector writes them after its next restart)</div> : null}
          {sl.next && <div style={{ ...small, margin: '6px 0 2px' }}><b>Next:</b> {sl.next.confirm}<br />{sl.next.fail}<br />{sl.next.cont}</div>}
        </div>;
      })() : (board.structureLog && board.structureLog.error ? <div style={{ ...small, color: '#f59e0b', marginTop: 8 }}>Day structure log unavailable: {board.structureLog.error}</div> : null)}
      {board.forwardLabels && !board.forwardLabels.error && board.forwardLabels.labelled != null ? (() => {
        const fl = board.forwardLabels;   // prereg A26 (2026-11-12): nightly forward labels, counts only (blind)
        return <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border-color, #334155)' }}>
          <div style={{ ...small, margin: '0 0 2px' }}>Nightly forward labels (log only; amendment A26; counts only, no results shown)</div>
          <Row k="ES joined the thrust? (forward taken RTH, final)">NQ only <b>{fl.nq_only} / {fl.target}</b> · ES shared {fl.shared}</Row>
          <Row k="Fade small NQ-only thrusts (forward RTH, shadow)"><b>{fl.fade_small ?? 0} / {fl.target}</b></Row>
          <Row k="Grind day by ETR? (forward taken RTH, final)">grind <b>{fl.daylow} / {fl.target}</b> · not grind <b>{fl.not_daylow} / {fl.target}</b></Row>
          <div style={small}>{fl.labelled} rows labelled{fl.bad_bar ? <span style={{ color: '#f59e0b' }}>, {fl.bad_bar} failed the bar check</span> : null} · last run {String(fl.last_run || 'n/a').slice(0, 16)}</div>
          {fl.next && <div style={{ ...small, margin: '6px 0 2px' }}>{fl.next.es}<br />{fl.next.etr}{fl.next.fade ? <><br />{fl.next.fade}</> : null}</div>}
        </div>;
      })() : null}
      {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
      <div style={{ ...small, marginTop: 6 }}>{(board.notes || []).join(' ')}</div>
    </div>
  );
}
