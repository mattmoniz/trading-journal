import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, ProgressBar, Pill, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Sim1 forward test + drift guard progress (2026-11-12, prereg A30 / A30b / A30c, register rows 75 and 85; cv-110).
// COUNTS ONLY until each stream's single read. Tolerates an absent key (cv-112).

function StreamRow({ title, sub, done, goal, extra }) {
  const safeGoal = goal || 1;
  const pct = Math.min(100, Math.round((100 * (done || 0)) / safeGoal));
  const tone = pct >= 100 ? MC.green : done > 0 ? MC.blue : MC.muted;
  return (
    <div style={{ ...subBox, padding: '6px 10px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 4 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: MC.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }}>
          {title} {sub && <span style={{ color: MC.muted, fontWeight: 400, fontSize: 12 }}>{sub}</span>}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0, ...numStyle }}>
          <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>{done || 0}/{goal}</span>
          <Pill color={tone}>{pct}%</Pill>
        </div>
      </div>
      <ProgressBar value={done || 0} max={safeGoal} color={tone} height={4} />
      {extra && <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 3, ...numStyle }}>{extra}</div>}
    </div>
  );
}

export default function SimForwardTestSection({ board, forwardVariants, sim1Stepdown }) {
  const n = (board?.streams || []).length;
  const title = 'Sim1 forward test';
  const fv = forwardVariants;
  const sd = sim1Stepdown;
  const fvOk = fv && fv.state === 'OK';
  const sdOk = sd && sd.state === 'OK';

  const newForwardBlock = (
    <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px solid rgba(148, 163, 184, 0.16)', display: 'flex', flexDirection: 'column', gap: 6 }}>
      <div style={{ fontSize: 11.5, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
        Shadow Tests & Auto-Demote
      </div>
      {!fvOk ? (
        <>
          <div style={{ ...subBox, padding: '6px 10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
            <span style={{ fontWeight: 600, color: MC.text }}>Later-entry shadow (J15)</span>
            <Pill color={MC.muted}>not started</Pill>
          </div>
          <div style={{ ...subBox, padding: '6px 10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
            <span style={{ fontWeight: 600, color: MC.text }}>T-run exit (J15)</span>
            <Pill color={MC.muted}>not started</Pill>
          </div>
        </>
      ) : (
        <>
          <StreamRow
            title="Later-entry AMT tell (J15)"
            sub={`${fv.laterEntry?.amtTell?.days || 0}/${fv.laterEntry?.amtTell?.targetDays || 25}d`}
            done={fv.laterEntry?.amtTell?.fires || 0}
            goal={fv.laterEntry?.amtTell?.targetFires || 120}
            extra={`Vacuum ${fv.laterEntry?.vacuumExp?.fires || 0}/${fv.laterEntry?.vacuumExp?.targetFires || 200} fires (${fv.laterEntry?.vacuumExp?.days || 0}/${fv.laterEntry?.vacuumExp?.targetDays || 25}d) · sessions ${fv.laterEntry?.tradingSessions || 0}/${fv.laterEntry?.targetFallbackSessions || 60} · ${fv.laterEntry?.readyForRead ? 'READY FOR READ' : `earliest ${fv.laterEntry?.earliestDate || '2027-01-08'}`}`}
          />
          <StreamRow
            title="T-run exit (J15)"
            sub={`${fv.trun?.days || 0}/${fv.trun?.targetDays || 40}d`}
            done={fv.trun?.activatedRunners || 0}
            goal={fv.trun?.targetActivatedRunners || 60}
            extra={`${fv.trun?.fires || 0} fires · ${fv.trun?.t1Touches || 0} T1 touches · clean RTH ${fv.trun?.cleanRthSessions || 0}/${fv.trun?.targetCleanRthSessions || 60} · ${fv.trun?.readyForRead ? 'READY FOR READ' : `earliest ${fv.trun?.earliestDate || '2027-01-08'}`}`}
          />
        </>
      )}
      {!sdOk ? (
        <div style={{ ...subBox, padding: '6px 10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
          <span style={{ fontWeight: 600, color: MC.text }}>Sim1 step-down (J16)</span>
          <Pill color={MC.muted}>not started</Pill>
        </div>
      ) : (
        <div style={{ ...subBox, padding: '6px 10px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: MC.text }}>
              Sim1 step-down (J16) <span style={{ color: MC.muted, fontWeight: 400, fontSize: 12 }}>{sd.evaluated} MM types</span>
            </span>
            <Pill color={sd.demoted?.length ? MC.red : MC.green}>
              {sd.demoted?.length ? `${sd.demoted.length} DEMOTED` : '0 demoted'}
            </Pill>
          </div>
          <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 3, ...numStyle }}>
            {sd.ok} &ge;20 fills · {sd.insufficient} &lt;20 fills · {sd.suppressed} suppressed · {sd.wouldDemoteEvCount} log-only EV · last {sd.latestRunDate || 'n/a'}
            {sd.demoted?.length ? <span style={{ color: MC.red }}> · demoted: {sd.demoted.join(', ')}</span> : null}
          </div>
        </div>
      )}
    </div>
  );

  if (!board) return <div style={cardBox}><CardHead title={title} badge="Counts only" badgeColor={MC.blue} /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no forward-test data yet (fills at next build).</div>{newForwardBlock}</div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Unavailable" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div>{newForwardBlock}</div>;
  const g = board.guard || {};
  const streams = (board.streams || []).slice().sort((a, b) => {
    const pa = (a.resolved_filled || 0) / (a.readAt || board.readAt || 60);
    const pb = (b.resolved_filled || 0) / (b.readAt || board.readAt || 60);
    return pb - pa || (b.fires || 0) - (a.fires || 0);
  });
  const totalClosed = streams.reduce((acc, s) => acc + (s.resolved_filled || 0), 0);
  const totalFires = streams.reduce((acc, s) => acc + (s.fires || 0), 0);
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${n} streams · ${totalClosed} closed (${totalFires} fires)`}
        badge="Counts only · P&L blind"
        badgeColor={MC.blue}
      />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <ShowAllList
          items={streams}
          limit={3}
          noun="streams"
          renderItem={(s) => (
            <StreamRow
              key={s.name}
              title={s.name}
              sub={s.session}
              done={s.resolved_filled || 0}
              goal={s.readAt || board.readAt || 60}
              extra={
                <>
                  {s.fires || 0} fires ({s.live || 0} live, {s.shadowed || 0} shadow)
                  {s.closed_without_fill ? <span style={{ color: MC.amber }}> · {s.closed_without_fill} no-fill</span> : null}
                  {s.active ? null : <span style={{ color: MC.red }}> · exemption removed</span>}
                </>
              }
            />
          )}
        />
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 6 }}>
          <StreamRow
            title="Entry drift guard"
            sub="log"
            done={g.filled_entries || 0}
            goal={g.readAt || 30}
            extra={`skip ${g.would_skip || 0} · stale ${g.stale || 0}`}
          />
          {board.dayRegime && (
            <StreamRow
              title="Day regime log"
              sub="gap + density"
              done={board.dayRegime.forwardDays}
              goal={board.dayRegime.readAt}
              extra={`gap down ${board.dayRegime.gapDown} · dense ${board.dayRegime.dense}`}
            />
          )}
        </div>
        {newForwardBlock}
      </div>
      <DetailsToggle label="Details & next step">
        <div style={smallText}>Counts only until each read (no results shown before it). Started {String(board.start || '').slice(0, 16)} ET.</div>
        {(board.next || []).map((x, i) => <div key={i} style={smallText}>{x}</div>)}
      </DetailsToggle>
    </div>
  );
}
