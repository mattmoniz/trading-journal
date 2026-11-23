import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, KvRow, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// Position Size & Halts (shadow) card (J17, cv-110 / cv-112): counts only from scratch/fire_sim/model_r_shadow.json, no P&L.
const VETO_LABELS = [
  ['cushion', 'Cushion <= 0'],
  ['var_missing', 'VaR missing'],
  ['ev_non_positive', 'EV <= 0'],
  ['trade_sd_missing', 'Trade SD missing'],
  ['budget_full', 'Budget full'],
];

function fmtDist(dist) {
  const entries = Object.entries(dist || {}).sort((a, b) => Number(a[0]) - Number(b[0]));
  if (!entries.length) return 'none yet';
  return entries.map(([k, v]) => `K=${k}: ${v}`).join(' · ');
}

export default function ModelRShadowSection({ board }) {
  const title = 'Position Size & Halts (shadow)';
  if (!board || board.state === 'NO_DATA') {
    return (
      <div style={cardBox}>
        <CardHead title={title} status="not started" badge="Counts only · Shadow" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>not started (no scratch/fire_sim/model_r_shadow.json yet).</div>
        {board?.next && (
          <DetailsToggle label="Details & next step">
            {board.rule && <div style={smallText}>{board.rule}</div>}
            <NextSteps n={board.next} label={null} />
          </DetailsToggle>
        )}
      </div>
    );
  }
  if (board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="Unavailable" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div>
      </div>
    );
  }

  const s = board.summary || {};
  const vetoMap = s.varVetoByReason || {};
  const hasAlert = (s.breaches || 0) > 0 || Boolean(s.haltedFinal);
  const badgeCol = hasAlert ? MC.red : MC.purple;
  const status = `${s.fires ?? 0} fires · ${s.taken ?? 0} taken · ${s.varVetoTotal ?? 0} veto · ${s.halts ?? 0} halts`;
  const p = board.params || {};

  return (
    <div style={cardBox}>
      <CardHead title={title} status={status} badge="Counts only · Shadow" badgeColor={badgeCol} />
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile
          label={`Fires (${board.forwardStart || '2026-11-23'}+)`}
          value={s.fires ?? 0}
          sub={`${s.taken ?? 0} taken · ${board.days ?? 0}d${board.latestSession ? ` · last ${board.latestSession}` : ''}`}
        />
        <KpiTile
          label="VAR_VETO"
          value={s.varVetoTotal ?? 0}
          sub={`halts ${s.halts ?? 0} · kills ${s.intradayKills ?? 0} · breaches ${s.breaches ?? 0}`}
          color={hasAlert ? MC.red : undefined}
        />
      </div>
      <div style={subBox}>
        <KvRow k="K_shadow distribution">
          <span style={{ fontWeight: 600, ...numStyle }}>{fmtDist(s.kShadowDist)}</span>
        </KvRow>
        <KvRow k="Evaluation halt state" borderTop>
          <span style={{ fontWeight: 600, color: s.haltedFinal ? MC.red : MC.green }}>
            {s.haltedFinal ? 'HALTED' : 'ACTIVE'}
          </span>
        </KvRow>
        {VETO_LABELS.map(([key, label]) => (
          <KvRow key={key} k={`VAR_VETO · ${label}`} borderTop>
            <span>{vetoMap[key] ?? 0}</span>
          </KvRow>
        ))}
      </div>
      <DetailsToggle label="Details & next step">
        {board.rule && <div style={smallText}>{board.rule}</div>}
        {p && (
          <div style={smallText}>
            Params: c_max={p.c_max ?? '--'}, K_cap={p.k_cap ?? '--'}, kelly={p.kelly_frac ?? '--'}, min_var_samples={p.min_var_samples ?? '--'}.
          </div>
        )}
        {board.next && <NextSteps n={board.next} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{board.notes.join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
