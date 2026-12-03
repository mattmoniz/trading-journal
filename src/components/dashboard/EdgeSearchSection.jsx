import React from 'react';
import { MC, cardBox, subBox, smallText, CardHead, Pill, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// Continuous-mining "Edge search" card (2026-12-03, J204; cv-110 / cv-112 / co-022).
// Outcome-blind: slots used / 8, candidates per stage (counts only), next read dates, and plain next-step tree.

const STAGE_LABELS = [
  ['INTAKE', 'Intake'],
  ['DRY_OK', 'Dry OK'],
  ['FROZEN', 'Frozen'],
  ['SCREEN', 'Screen'],
  ['FORWARD', 'Forward'],
  ['VERDICT_PASSED', 'Passed'],
  ['PARKED', 'Parked'],
  ['RETIRED', 'Retired'],
];

export default function EdgeSearchSection({ board }) {
  const title = 'Edge search';
  if (!board) {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="Counts only" badgeColor={MC.blue} />
        <div style={{ ...smallText, color: MC.amber }}>
          learning_monitor.json has no edge-search data yet (fills at next build).
        </div>
      </div>
    );
  }

  const slots = board.slots || {};
  const used = slots.used ?? 0;
  const cap = slots.cap ?? 8;
  const free = slots.free ?? Math.max(0, cap - used);
  const overCap = slots.over_cap ?? Math.max(0, used - cap);
  const slotTone = overCap > 0 ? MC.amber : free > 0 ? MC.green : MC.blue;

  const stages = board.stages || {};
  const nextReads = Array.isArray(board.nextReads) ? board.nextReads : [];
  const tree = board.nextStepTree || {};
  const arms = Array.isArray(slots.arms) ? slots.arms : [];

  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${used}/${cap} slots`}
        badge={overCap > 0 ? `${overCap} over cap` : `${free} free`}
        badgeColor={slotTone}
      />

      {/* Slots summary + stage counts */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
        <Pill color={slotTone}>Slots: {used}/{cap}</Pill>
        {STAGE_LABELS.map(([k, lbl]) => {
          const n = stages[k] ?? 0;
          return (
            <Pill key={k} color={n > 0 ? MC.blue : MC.muted}>
              {lbl}: {n}
            </Pill>
          );
        })}
        {board.tableReady === false && (
          <Pill color={MC.amber}>Registry table pending</Pill>
        )}
      </div>

      {/* Next read dates */}
      <div style={{ ...subBox, padding: '6px 10px', marginBottom: 8 }}>
        <div style={{ fontSize: 11.5, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 4 }}>
          Next read dates
        </div>
        {nextReads.length === 0 ? (
          <div style={{ ...smallText, color: MC.muted }}>No upcoming scheduled reads.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            {nextReads.slice(0, 6).map((nr, i) => (
              <div key={i} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 12.5, ...numStyle }}>
                <span style={{ color: MC.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {nr.label || nr.source || 'Scheduled read'}
                </span>
                <span style={{ color: MC.blue, fontWeight: 700, flexShrink: 0 }}>{nr.date || '--'}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Plain next-step tree (co-022) */}
      <div style={{ ...subBox, padding: '6px 10px', marginBottom: arms.length ? 8 : 0 }}>
        <div style={{ fontSize: 11.5, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 4 }}>
          Next-step rule
        </div>
        <div style={{ fontSize: 12, color: MC.text, lineHeight: 1.45 }}>
          <div><strong style={{ color: MC.green }}>Confirm:</strong> {tree.confirm || '--'}</div>
          <div><strong style={{ color: MC.amber }}>Fail:</strong> {tree.fail || '--'}</div>
          <div><strong style={{ color: MC.blue }}>Continue:</strong> {tree.continue || '--'}</div>
        </div>
      </div>

      {arms.length > 0 && (
        <DetailsToggle label={`Active forward arms (${arms.length})`}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6 }}>
            {arms.map((a, i) => (
              <div key={a.id || i} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 12, ...numStyle }}>
                <span style={{ color: MC.text }}>{a.name || a.id}</span>
                <span style={{ color: MC.muted, flexShrink: 0 }}>
                  {a.status || 'ACTIVE'}{a.next_read_date ? ` · ${a.next_read_date}` : ''}
                </span>
              </div>
            ))}
          </div>
        </DetailsToggle>
      )}
    </div>
  );
}
