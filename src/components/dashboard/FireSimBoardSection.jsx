import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, KvRow, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Every-fire tick simulation + hierarchical EB shrinkage leaderboard (cv-110, cv-112 tolerant of absent key).
// Display / telemetry only: places no orders, changes no stops/sizing/roster. Blind SIM_FORWARD_TEST streams show counts only.
const usd = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Number(v)).toFixed(2)}`);
const tone = (v) => (v == null ? MC.text : Number(v) >= 0 ? MC.green : MC.red);

export default function FireSimBoardSection({ board }) {
  const title = 'Every-fire tick sim & shrinkage';
  if (!board) return <div style={cardBox}><CardHead title={title} badge="Watch only" /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no fire-sim board yet (fills at the nightly build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Watch only" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;

  const c = board.counts || {};
  const g = board.liveGap;
  const ov = g?.overall;
  const ciStr = (ci) => (Array.isArray(ci) && ci.length === 2 ? `[${usd(ci[0])}, ${usd(ci[1])}]` : null);
  const simCount = c.clean_simulable ?? c.clean_unmasked ?? 0;
  const exclList = board.excludedNonSimulable || [];
  const famNote = board.familyNote || (board.tau2?.family === 0 ? 'Families are statistically indistinguishable (tau2 = 0), so setups shrink toward their level, then the grand mean.' : null);

  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${simCount.toLocaleString('en-US')} fires · mean ${usd(board.grandMean)}`}
        badge="Watch only"
        badgeColor={MC.purple}
      />

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label="Simulable" value={simCount} sub={`${board.rthCount || 0} RTH · ${board.globexCount || 0} Globex`} />
        <KpiTile label="Grand mean" value={usd(board.grandMean)} color={tone(board.grandMean)} sub={`${c.session_min || '--'}..${c.session_max || '--'}`} />
        <KpiTile label="Blind masked" value={c.blind_masked || 0} sub={`${c.excluded_non_simulable || 0} non-simulable`} />
        {g && ov && (
          <KpiTile
            label={`Live gap (n=${ov.n})`}
            value={`${usd(ov.median_gap)}/tr`}
            color={tone(ov.median_gap)}
            sub={g.fillAgreement ? `fill agree ${Math.round((g.fillAgreement.agreement_rate || 0) * 100)}%` : undefined}
          />
        )}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        <ShowAllList
          items={board.familyTree || []}
          limit={3}
          noun="families"
          renderItem={(f) => (
            <div key={f.bet_class} style={{ ...subBox, padding: '5px 10px' }}>
              <KvRow k={<b style={{ color: MC.text, fontSize: 12.5 }}>{f.bet_class}</b>}>
                <span>
                  <span style={{ color: MC.muted }}>n={f.n} ({f.days}d)</span> · <b style={{ color: tone(f.shrunk_mean) }}>{usd(f.shrunk_mean)}</b>
                </span>
              </KvRow>
              {(f.top?.length > 0 || f.bottom?.length > 0) && (
                <details style={{ marginTop: 2 }}>
                  <summary style={{ cursor: 'pointer', fontSize: 11.5, color: MC.muted, listStylePosition: 'inside' }}>
                    raw {usd(f.raw_mean)}{ciStr(f.raw_day_block_ci) ? ` ${ciStr(f.raw_day_block_ci)}` : ''} · setups
                  </summary>
                  {f.top?.length > 0 && (
                    <div style={{ fontSize: 12, color: MC.muted, marginTop: 3, lineHeight: 1.45, ...numStyle }}>
                      <span style={{ color: MC.green, fontWeight: 700 }}>Top:</span>{' '}
                      {f.top.map((s) => `${s.setup_type} ${usd(s.shrunk_mean)} (n=${s.n})`).join(' · ')}
                    </div>
                  )}
                  {f.bottom?.length > 0 && (
                    <div style={{ fontSize: 12, color: MC.muted, marginTop: 2, lineHeight: 1.45, ...numStyle }}>
                      <span style={{ color: MC.red, fontWeight: 700 }}>Bottom:</span>{' '}
                      {f.bottom.map((s) => `${s.setup_type} ${usd(s.shrunk_mean)} (n=${s.n})`).join(' · ')}
                    </div>
                  )}
                </details>
              )}
            </div>
          )}
        />
      </div>

      <DetailsToggle label="Details, blind streams & next step">
        <div style={{ ...smallText, color: MC.light }}>
          {board.simModelNote || "Simulated with each fire's own stop / target / expiry; breakeven moves, trails and timed exits are NOT modeled."}
        </div>
        {famNote && <div style={smallText}>{famNote}</div>}
        {g && ov && (
          <div style={subBox}>
            <KvRow k={`Live-vs-sim gap (Sim1 ${g.start}+, live minus simulated, per trade, n=${ov.n})`}>
              <span>
                med <b style={{ color: tone(ov.median_gap) }}>{usd(ov.median_gap)}</b>/tr{ciStr(ov.median_day_block_ci) ? ` (CI ${ciStr(ov.median_day_block_ci)})` : ''}
                {ov.trimmed_mean_gap != null ? ` · trim10 ${usd(ov.trimmed_mean_gap)}${ciStr(ov.trimmed_day_block_ci) ? ` (CI ${ciStr(ov.trimmed_day_block_ci)})` : ''}` : ''}
                {` · mean ${usd(ov.mean_gap)}${ciStr(ov.day_block_ci) ? ` (CI ${ciStr(ov.day_block_ci)})` : ''}`}
                {g.fillAgreement ? ` · fill agree ${Math.round((g.fillAgreement.agreement_rate || 0) * 100)}%` : ''}
              </span>
            </KvRow>
          </div>
        )}
        {exclList.length > 0 && (
          <div style={subBox}>
            <div style={{ ...smallText, marginBottom: 4 }}>Not simulable here (timed / placeholder exits):</div>
            <div style={{ fontSize: 12, color: MC.muted, display: 'flex', flexWrap: 'wrap', gap: '4px 12px', ...numStyle }}>
              {exclList.map((e) => (
                <span key={`${e.setup_type}-${e.sim_exit_model}`}>
                  {e.setup_type}: <b style={{ color: MC.text }}>{e.n}</b> ({e.sim_exit_model})
                </span>
              ))}
            </div>
          </div>
        )}
        {(board.blindStreams || []).length > 0 && (
          <div style={subBox}>
            <div style={{ ...smallText, marginBottom: 6 }}>Blind SIM_FORWARD_TEST streams (all 12, counts only, P&amp;L masked)</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 6 }}>
              {board.blindStreams.map((b) => (
                <div key={b.setup_type} style={{ background: 'rgba(26, 31, 58, 0.55)', border: '1px solid rgba(148, 163, 184, 0.14)', borderRadius: 6, padding: '5px 8px', fontSize: 12, ...numStyle }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, marginBottom: 3 }}>
                    <span style={{ color: MC.light, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{b.setup_type}</span>
                    <b style={{ color: MC.text, whiteSpace: 'nowrap' }}>sealed {b.forward_fires}/{b.read_at}</b>
                  </div>
                  <ProgressBar value={b.forward_fires} max={b.read_at} height={3} />
                </div>
              ))}
            </div>
          </div>
        )}
        {board.next && <NextSteps n={board.next} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
