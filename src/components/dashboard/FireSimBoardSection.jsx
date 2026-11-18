import React from 'react';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, KvRow, Pill, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Every-fire tick simulation + hierarchical EB shrinkage leaderboard (cv-110, cv-112 tolerant of absent key).
// Display / telemetry only: places no orders, changes no stops/sizing/roster. Blind SIM_FORWARD_TEST streams show counts only.
const usd = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Number(v)).toFixed(2)}`);
const tone = (v) => (v == null ? MC.text : Number(v) >= 0 ? MC.green : MC.red);
const ciStr = (ci) => (Array.isArray(ci) && ci.length === 2 ? `[${usd(ci[0])}, ${usd(ci[1])}]` : null);
const fmtTau2 = (t) => {
  if (!t || typeof t !== 'object') return null;
  const parts = ['family', 'level', 'setup']
    .filter((k) => t[k] != null)
    .map((k) => `${k} ${Number(t[k]).toFixed(2)}`);
  return parts.length ? `τ²: ${parts.join(' · ')}` : null;
};

function ciDomain(tree) {
  let lo = 0;
  let hi = 0;
  for (const f of tree || []) {
    if (Array.isArray(f.ci80) && f.ci80.length === 2) {
      lo = Math.min(lo, Number(f.ci80[0]));
      hi = Math.max(hi, Number(f.ci80[1]));
    }
    if (f.shrunk_mean != null) {
      lo = Math.min(lo, Number(f.shrunk_mean));
      hi = Math.max(hi, Number(f.shrunk_mean));
    }
  }
  if (lo === hi) {
    lo -= 10;
    hi += 10;
  }
  return [lo, hi];
}

function Ci80Bar({ ci, mean, domain }) {
  if (!Array.isArray(ci) || ci.length !== 2) return null;
  const [minX, maxX] = domain;
  const span = maxX - minX || 1;
  const pct = (v) => Math.max(0, Math.min(100, ((Number(v) - minX) / span) * 100));
  const loP = pct(ci[0]);
  const hiP = pct(ci[1]);
  const zeroP = pct(0);
  const meanP = mean != null ? pct(mean) : (loP + hiP) / 2;
  const barCol = ci[0] > 0 ? MC.green : ci[1] < 0 ? MC.red : MC.blue;
  return (
    <div
      title={`CI80 ${ciStr(ci)}`}
      style={{
        position: 'relative',
        height: 6,
        flex: '1 1 76px',
        minWidth: 64,
        maxWidth: 140,
        background: 'rgba(148, 163, 184, 0.16)',
        borderRadius: 999,
      }}
    >
      <div style={{ position: 'absolute', left: `${zeroP}%`, top: -2, bottom: -2, width: 1.5, background: 'rgba(148, 163, 184, 0.55)' }} />
      <div style={{ position: 'absolute', left: `${loP}%`, width: `${Math.max(2, hiP - loP)}%`, top: 0, bottom: 0, background: barCol, borderRadius: 999, opacity: 0.85 }} />
      <div style={{ position: 'absolute', left: `calc(${meanP}% - 2px)`, top: -1, width: 4, height: 8, background: MC.text, borderRadius: 2 }} />
    </div>
  );
}

function FamilyList({ tree, limit = 4 }) {
  const domain = ciDomain(tree);
  return (
    <ShowAllList
      items={tree || []}
      limit={limit}
      noun="families"
      renderItem={(f) => {
        const name = f.family || f.bet_class;
        return (
          <div key={name} style={{ ...subBox, padding: '5px 9px' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', ...numStyle }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                <b style={{ color: MC.text, fontSize: 12.5 }}>{name}</b>
                {f.approximate && <Pill color={MC.amber}>approximate</Pill>}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 230px', justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                <span style={{ fontSize: 12, color: MC.muted }}>n={f.n} ({f.days}d)</span>
                <Ci80Bar ci={f.ci80} mean={f.shrunk_mean} domain={domain} />
                <b style={{ fontSize: 12.5, color: tone(f.shrunk_mean) }}>{usd(f.shrunk_mean)}</b>
                {ciStr(f.ci80) && <span style={{ fontSize: 11.5, color: MC.muted }}>{ciStr(f.ci80)}</span>}
              </div>
            </div>
            {f.approximate && f.approximate_reason && (
              <div style={{ fontSize: 11.5, color: MC.amber, marginTop: 2 }}>{f.approximate_reason}</div>
            )}
            {(f.top?.length > 0 || f.bottom?.length > 0) && (
              <details style={{ marginTop: 2 }}>
                <summary style={{ cursor: 'pointer', fontSize: 11.5, color: MC.muted, listStylePosition: 'inside' }}>
                  raw {usd(f.raw_mean)}{ciStr(f.raw_day_block_ci) ? ` ${ciStr(f.raw_day_block_ci)}` : ''} · setups
                </summary>
                {f.top?.length > 0 && (
                  <div style={{ fontSize: 12, color: MC.muted, marginTop: 3, lineHeight: 1.45, ...numStyle }}>
                    <span style={{ color: MC.green, fontWeight: 700 }}>Top:</span>{' '}
                    {f.top.map((s) => `${s.setup_type}${s.approximate ? ' [approx]' : ''} ${usd(s.shrunk_mean)} ${ciStr(s.ci80) || ''} (n=${s.n})`).join(' · ')}
                  </div>
                )}
                {f.bottom?.length > 0 && (
                  <div style={{ fontSize: 12, color: MC.muted, marginTop: 2, lineHeight: 1.45, ...numStyle }}>
                    <span style={{ color: MC.red, fontWeight: 700 }}>Bottom:</span>{' '}
                    {f.bottom.map((s) => `${s.setup_type}${s.approximate ? ' [approx]' : ''} ${usd(s.shrunk_mean)} ${ciStr(s.ci80) || ''} (n=${s.n})`).join(' · ')}
                  </div>
                )}
              </details>
            )}
          </div>
        );
      }}
    />
  );
}

export default function FireSimBoardSection({ board }) {
  const title = 'Every-fire tick sim & shrinkage';
  if (!board) return <div style={cardBox}><CardHead title={title} badge="Watch only" /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no fire-sim board yet (fills at the nightly build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Watch only" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;

  const c = board.counts || {};
  const g = board.liveGap;
  const ov = g?.overall;
  const simCount = c.clean_simulable ?? c.clean_unmasked ?? 0;
  const exclList = board.excludedNonSimulable || [];
  const mm = board.marketMechanics;
  const lf = board.levelFade;
  const oth = board.other;
  const otherTypes = board.otherTypes || [];
  const approxList = board.approximateFamilies || [];
  const primaryTree = mm?.familyTree ?? board.familyTree ?? [];
  const primaryMean = mm ? mm.grandMean : board.grandMean;
  const primaryFires = mm ? mm.n_fires : simCount;
  const mmTau = fmtTau2(mm?.tau2 || board.tau2);
  const lfTau = fmtTau2(lf?.tau2);
  const othTau = fmtTau2(oth?.tau2);

  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={mm ? `Market mechanics ${mm.n_fires} fires · mean ${usd(mm.grandMean)}` : `${simCount.toLocaleString('en-US')} fires · mean ${usd(board.grandMean)}`}
        badge="Watch only"
        badgeColor={MC.purple}
      />

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label="Market mechanics" value={primaryFires} sub={mm ? `${mm.n_setups} setups · ${primaryTree.length} families` : `${board.rthCount || 0} RTH · ${board.globexCount || 0} Globex`} />
        <KpiTile label="MM mean" value={usd(primaryMean)} color={tone(primaryMean)} sub={`${c.session_min || '--'}..${c.session_max || '--'}`} />
        <KpiTile label="Total simulable" value={simCount} sub={`${board.rthCount || 0} RTH · ${board.globexCount || 0} Globex`} />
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

      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, flexWrap: 'wrap', marginTop: 2 }}>
          <span style={{ ...smallText, fontWeight: 700, color: MC.text }}>
            Market-mechanics setups (primary{mm ? ` · ${mm.n_fires} fires · ${mm.n_setups} setups` : ''})
          </span>
          {mmTau && <span style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>{mmTau}</span>}
        </div>
        <FamilyList tree={primaryTree} limit={20} />
      </div>

      {lf && (lf.familyTree?.length > 0 || lf.n_fires > 0) && (
        <details style={{ marginTop: 8 }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
            Level fades — secondary context ({lf.n_fires} fires · {lf.n_setups} setups · mean {usd(lf.grandMean)}{lfTau ? ` · ${lfTau}` : ''})
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6 }}>
            {lfTau && <div style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>{lfTau}</div>}
            <FamilyList tree={lf.familyTree} limit={4} />
          </div>
        </details>
      )}

      {oth && (oth.n_fires > 0 || otherTypes.length > 0) && (
        <details style={{ marginTop: 6 }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
            OTHER — classification pending the user ({oth.n_fires} fires · {oth.n_setups} types · mean {usd(oth.grandMean)}{othTau ? ` · ${othTau}` : ''})
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5, marginTop: 6 }}>
            <div style={{ fontSize: 12, color: MC.amber, fontWeight: 600 }}>
              Classification pending the user ({oth.n_fires} fires across {oth.n_setups} types{othTau ? ` · ${othTau}` : ''}).
            </div>
            {oth.familyTree?.length > 0 && <FamilyList tree={oth.familyTree} limit={4} />}
            {otherTypes.length > 0 && (
              <div style={{ ...subBox, fontSize: 12, color: MC.muted, display: 'flex', flexWrap: 'wrap', gap: '4px 12px', ...numStyle }}>
                {otherTypes.map((o) => (
                  <span key={o.setup_type}>{o.setup_type}: <b style={{ color: MC.text }}>{o.n}</b></span>
                ))}
              </div>
            )}
          </div>
        </details>
      )}

      <DetailsToggle label="Details, tau², live gap, blind streams & next step">
        <div style={{ ...smallText, color: MC.light }}>
          {board.simModelNote || "Simulated with each fire's own stop / target / expiry; breakeven moves, trails and placeholder-target setups are NOT modeled."}
        </div>
        <div style={{ ...subBox, fontSize: 12, color: MC.muted, ...numStyle }}>
          <div><b style={{ color: MC.text }}>tau² per level per kind:</b></div>
          {mm && <div>MARKET_MECHANICS ({mm.hierarchy || 'kind -> setup_family -> setup_type'}): {mmTau}</div>}
          {lf && <div>LEVEL_FADE ({lf.hierarchy || 'bet_class -> base_level -> setup_type'}): {lfTau}</div>}
          {oth && <div>OTHER ({oth.hierarchy || 'bet_class -> base_level -> setup_type'}): {othTau}</div>}
        </div>
        {approxList.length > 0 && (
          <div style={{ ...subBox, fontSize: 12, color: MC.amber }}>
            {approxList.map((a) => (
              <div key={a.family}><b>{a.family} [approximate]:</b> {a.reason}</div>
            ))}
          </div>
        )}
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
            <div style={{ ...smallText, marginBottom: 4 }}>Not simulable here (placeholder targets / unmodeled):</div>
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
