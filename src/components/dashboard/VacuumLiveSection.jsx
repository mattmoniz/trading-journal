import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KvRow, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// LIVE expansion-rule section (2026-11-09, candidate Q4-5). Taken fires become real orders on Sim1.
const pt = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(1)}`);

export default function VacuumLiveSection({ board }) {
  const title = 'Liquidity pull, live (Sim1)';
  if (!board) return <div style={cardBox}><CardHead title={title} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no live-rule data yet.</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;
  const dm = board.daemon;
  const age = board.generatedAt ? Math.max(0, Math.round((Date.now() - Date.parse(board.generatedAt)) / 1000)) : 0;
  const la = dm && dm.loopAgeSec != null ? dm.loopAgeSec + age : null;
  const ok = dm && la != null && la < 180 && dm.state === 'LIVE';
  const col = ok ? MC.green : (la != null && la < 900 ? MC.amber : MC.red);
  const sessStr = (board.sessionCounts || []).map((r) => `${r.track === 'GBX' ? 'GBX' : 'RTH'} ${r.n} (${r.taken})`).join(' · ') || 'none';
  return (
    <div style={cardBox}>
      <CardHead title={title} status={`${board.today || 'n/a'}: ${sessStr}`} badge={dm ? dm.state : 'OFFLINE'} badgeColor={col} />
      {dm ? (
        <KvRow k="Detector">
          <b style={{ color: col }}>{dm.state}</b> <span style={{ color: MC.muted }}>{la == null ? 'n/a' : `${la >= 120 ? `${Math.round(la / 60)}m` : `${la}s`} ago`} · {dm.bars} bars · {dm.events} ev</span>
        </KvRow>
      ) : <KvRow k="Detector"><span style={{ color: MC.red }}>not reachable</span></KvRow>}
      {(board.forward || []).map((r) => (
        <KvRow key={r.track} k={`${r.track === 'GBX' ? 'Globex' : 'RTH'} (${board.forwardFrom}+)`} borderTop>
          {r.n} ev ({r.days}d) · {r.taken} taken · no-stop <b>{pt(r.net_nostop)}</b> pt · 2.5× <b>{pt(r.net_stop25)}</b> pt · fade {pt(r.net_fade)} pt
        </KvRow>
      ))}
      <div style={{ ...subBox, marginTop: 8, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ fontSize: 11.5, color: MC.muted, fontWeight: 600 }}>Latest fires</div>
        <ShowAllList
          items={board.recent || []}
          limit={3}
          noun="fires"
          empty={<div style={smallText}>No event logged yet.</div>}
          renderItem={(r, i) => (
            <div key={i} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: i > 0 ? '1px solid rgba(148, 163, 184, 0.1)' : undefined, ...numStyle }}>
              <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{String(r.d).slice(5)} {r.t}</span>
              <span>{r.track === 'GBX' ? 'GBX' : 'RTH'}</span>
              <span style={{ color: r.direction === 1 ? MC.green : MC.red }}>{r.direction === 1 ? '▲' : '▼'}</span>
              <span style={{ fontFamily: 'monospace' }}>@{Number(r.sc).toFixed(2)}</span>
              <span style={{ color: MC.muted }}>Z {Number(r.z).toFixed(2)}</span>
              <span>{r.taken ? 'taken' : 'skip'}</span>
              <span style={{ fontFamily: 'monospace', marginLeft: 'auto' }}>{r.nn == null ? 'open' : `${pt(r.f30)} pt`}</span>
            </div>
          )}
        />
      </div>
      <DetailsToggle label="Orders, sub-arms, rules & next step">
        <div style={smallText}>{board.rule}</div>
        <div style={{ ...smallText, fontWeight: 600, color: MC.light }}>Sim1 Orders</div>
        {board.orders && !board.orders.error ? (
          <div style={subBox}>
            <div style={{ fontSize: 12.5, padding: '2px 0' }}>{(board.orders.states || []).map((x) => `${x.track === 'GBX' ? 'Globex' : 'RTH'} ${String(x.st).toLowerCase().replace('skipped_', 'skipped: ')} ${x.n}`).join(' · ') || 'no taken event yet'}</div>
            {(board.orders.rows || []).length === 0 ? <div style={smallText}>No order yet.</div> : board.orders.rows.map((r) => (
              <div key={r.id} style={{ fontSize: 12.5, display: 'flex', gap: 8, flexWrap: 'wrap', padding: '3px 0', borderTop: '1px solid rgba(148, 163, 184, 0.1)', ...numStyle }}>
                <span style={{ color: MC.muted, fontFamily: 'monospace' }}>{r.t}</span><span>{r.setup_type === 'VACUUM_EXP_LONG' ? '▲ long' : '▼ short'}</span>
                <span>{r.fill == null ? 'no fill' : `filled ${Number(r.fill).toFixed(2)}`} · stop {Number(r.stop).toFixed(2)}</span>
                <b>{r.status === 'ACTIVE' ? 'OPEN' : `${r.resolution || r.status}${r.pnl == null ? '' : ` ${r.pnl >= 0 ? '+$' : '-$'}${Math.abs(r.pnl).toFixed(2)}`}`}</b>
              </div>
            ))}
          </div>
        ) : <div style={{ ...smallText, color: MC.amber }}>Order status unavailable.</div>}
        <div style={{ ...smallText, fontWeight: 600, color: MC.light }}>Bar-6 flag (judge at 30 deteriorating taken)</div>
        {(board.bar6 || []).length === 0 ? <div style={smallText}>No flagged trade yet.</div> : board.bar6.map((r) => (
          <div key={`${r.track}${r.src}${r.st}`} style={{ fontSize: 12.5, ...numStyle }}><b>{r.track === 'GBX' ? 'Globex' : 'RTH'}</b> {String(r.st).toLowerCase()} ({r.src}): {r.n} taken ({r.days}d) · live {pt(r.net_a)} pt · bar-6 Δ {pt(r.b_minus_a)} pt</div>
        ))}
        {board.roc3 && !board.roc3.error && board.roc3.forward && (() => {
          const r3 = board.roc3, f = r3.forward;
          return (
            <div style={subBox}>
              <div style={{ ...smallText, color: MC.light, fontWeight: 600 }}>ROC3 arm (Globex log only; row 36)</div>
              <div style={smallText}>{r3.rule}</div>
              <KvRow k="Taken">{f.taken} / {r3.floorTaken} (done {f.taken_done}) · {f.n} ev on {f.days}d</KvRow>
              <ProgressBar value={f.taken} max={r3.floorTaken || 30} height={4} />
              <KvRow k="Mean net">no stop <b>{pt(f.net_nostop)}</b> pt · 2.5× {pt(f.net_stop25)} pt</KvRow>
              <KvRow k="Live GBX ROC10">{r3.roc10Gbx ? `${r3.roc10Gbx.taken} taken · ${pt(r3.roc10Gbx.net_nostop)} pt` : 'n/a'}</KvRow>
              {r3.next && <NextSteps n={{ review: r3.next.review, ifConfirmed: r3.next.ifConfirmed, ifFailed: r3.next.ifFailed }} label={null} />}
            </div>
          );
        })()}
        {board.structureLog && !board.structureLog.error && board.structureLog.byOtf && (() => {
          const sl = board.structureLog;
          const tally = (o, order) => ['LIVE', 'BACKFILL'].filter((k) => o && o[k]).map((k) => `${k === 'LIVE' ? 'live' : 'backfill'}: ${order.map((c) => `${c} ${o[k][c] || 0}`).join(' · ')}`).join(' | ') || 'none';
          return (
            <div style={subBox}>
              <div style={{ ...smallText, color: MC.light, fontWeight: 600 }}>Day structure log (A17)</div>
              <div style={smallText}>{sl.rule}</div>
              <KvRow k="Final rows"><b>{sl.finalWithRth} / {sl.target}</b></KvRow>
              <ProgressBar value={sl.finalWithRth} max={sl.target || 20} height={4} />
              <KvRow k="One-way">{tally(sl.byOtf, ['WITH', 'AGAINST', 'NONE'])}</KvRow>
              <KvRow k="RTH side">{tally(sl.bySide, ['WITH', 'COUNTER', 'MIDDLE', 'PRE_IB'])}</KvRow>
              {sl.next && <div style={smallText}><b>Next:</b> {sl.next.confirm} {sl.next.fail} {sl.next.cont}</div>}
            </div>
          );
        })()}
        {board.forwardLabels && !board.forwardLabels.error && board.forwardLabels.labelled != null && (() => {
          const fl = board.forwardLabels;
          return (
            <div style={subBox}>
              <div style={{ ...smallText, color: MC.light, fontWeight: 600 }}>Nightly forward labels (A26; counts only)</div>
              <KvRow k="ES joined">NQ only <b>{fl.nq_only} / {fl.target}</b> · ES shared {fl.shared}</KvRow>
              <KvRow k="Fade small NQ"><b>{fl.fade_small ?? 0} / {fl.target}</b></KvRow>
              <KvRow k="Grind by ETR">grind <b>{fl.daylow} / {fl.target}</b> · not {fl.not_daylow} / {fl.target}</KvRow>
              <div style={smallText}>{fl.labelled} labelled{fl.bad_bar ? ` · ${fl.bad_bar} bad bar` : ''} · {String(fl.last_run || 'n/a').slice(0, 16)}</div>
            </div>
          );
        })()}
        {board.next && <NextSteps n={{ review: board.next.review, ifConfirmed: board.next.ifConfirmed, ifFailed: board.next.ifFailed }} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
