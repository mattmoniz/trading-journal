import React from 'react';
import { MC, cardBox, subBox, CardHead, DetailsToggle, KvRow, numStyle } from './MonitorPrimitives.jsx';
import NextSteps from './NextSteps.jsx';

/**
 * Single collapsed list replacing removed/parked watch-only & retired research cards.
 * Keeps links to register rows and docs without adding scroll weight.
 */
export const PARKED_RESEARCH_ITEMS = [
  { id: 'h60-box', name: '60-Min Move Watch (H60)', status: 'Gate A NOT PASSED (2026-11-17), watch-only', ref: 'docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md', summaryKey: 'msmH60Watch' },
  { id: 'h2-fwd', name: 'Order-Book Tape (Head 2 Forward)', status: 'Stage 1a NOT PASSED; forward shadow only', ref: 'docs/MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md · row 188', summaryKey: 'msmHead2Forward' },
  { id: 'h3', name: 'Skip-Bad-Trades Filter (Head 3)', status: 'DEV Gate D NOT PASSED (2026-11-18), PARKED', ref: 'docs/MSM_HEAD3_DEV_RESULT_20261118.md · row 131', summaryKey: null },
  { id: 'av-box', name: 'Argon liquidity-vacuum pullback', status: 'PARKED (2026-11-24), underpowered shadow', ref: 'register row 19', summaryKey: 'argonShadow' },
  { id: 'oa-box', name: 'Overnight order-flow race', status: 'Study frozen / shadow race', ref: 'register row 5 / 99', summaryKey: 'ovnArms', topKey: 'ovnArms' },
  { id: 'cs-box', name: 'Capitulation exit overlay', status: 'PARKED (2026-11-26), exits are not the edge', ref: 'register row 30 · docs/CAPITULATION_EXIT_SHADOW_PREREG_20261109.md', summaryKey: 'capitulationShadow' },
  { id: 'lc-box', name: 'Level confluence tags', status: 'Not validated, gates nothing (step due 11-29)', ref: 'register row 33 · docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md', summaryKey: 'levelConfluence' },
  { id: 'tc-box', name: 'Tell context (value area)', status: 'Not validated, gates nothing', ref: 'docs/TELL_CONTEXT_OVERLAY_SCOPE_20261103.md', summaryKey: 'tellContext', topKey: 'tellContext' },
  { id: 'legacy-silo', name: 'Legacy Oct-25 RTH Meta-Labeler Silo', status: 'Log-only, inverted OOS (retired from Models)', ref: 'App: ML Silo view · /api/ml-silo/*', summaryKey: null },
];

export function renderParkedSheetBody(item, data, ms) {
  if (!item) return null;
  const payload = item.topKey ? ms?.[item.topKey] : (item.summaryKey ? data?.[item.summaryKey] : null);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ fontSize: 13.5, color: MC.text, lineHeight: 1.5 }}>{item.status}</div>
      <div style={{ fontSize: 12, color: MC.muted }}>
        Ref: <span style={{ color: MC.light }}>{item.ref}</span>
      </div>
      {item.id === 'lc-box' && payload?.state === 'OK' && (
        <div style={subBox}>
          {(payload.setups || []).map((s) => (
            <KvRow key={s.setup} k={s.setup}>
              <b style={numStyle}>{s.n}/{payload.floor}</b> · {s.days}d · {s.defended} def
            </KvRow>
          ))}
        </div>
      )}
      {item.id === 'h2-fwd' && payload?.state === 'OK' && (
        <div style={subBox}>
          <KvRow k="Sessions">{payload.sessions || 0}/{payload.targetSessions || 60}</KvRow>
          <KvRow k="Predictions">{Number(payload.predictions || 0).toLocaleString()}</KvRow>
          <KvRow k="Refit status">{payload.learningCurveStatus || 'n/a'}</KvRow>
        </div>
      )}
      {payload?.next && <NextSteps n={payload.next} />}
    </div>
  );
}

export default function ParkedResearchSection({ onOpenItem }) {
  return (
    <div id="parked-box" style={cardBox}>
      <CardHead
        title="Parked research"
        status={`${PARKED_RESEARCH_ITEMS.length} retired / watch-only`}
        badge="Collapsed"
        badgeColor={MC.muted}
      />
      <DetailsToggle label={`Parked research (${PARKED_RESEARCH_ITEMS.length}) · tap for status & doc`}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {PARKED_RESEARCH_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onOpenItem(item)}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                width: '100%',
                minHeight: 44,
                padding: '8px 10px',
                borderRadius: 8,
                border: '1px solid rgba(148, 163, 184, 0.16)',
                background: 'rgba(11, 17, 32, 0.5)',
                color: MC.text,
                textAlign: 'left',
                cursor: 'pointer',
              }}
            >
              <span style={{ minWidth: 0, flex: 1 }}>
                <b style={{ display: 'block', fontSize: 13, color: MC.text }}>{item.name}</b>
                <span style={{ fontSize: 12, color: MC.muted }}>{item.status}</span>
              </span>
              <span style={{ fontSize: 12, color: '#60a5fa', fontWeight: 600, whiteSpace: 'nowrap' }}>Info &rsaquo;</span>
            </button>
          ))}
        </div>
      </DetailsToggle>
    </div>
  );
}
