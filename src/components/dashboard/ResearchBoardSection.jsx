import React from 'react';
import { MC, cardBox, subBox, smallText, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Research status board (2026-11-12, compacted 2026-11-18 job 36b).
// Counts only: no result is shown before a test's read. cv-112: tolerates an absent key.
export const RB_COL = { green: MC.green, yellow: MC.amber, red: MC.red };
const HEAD = { green: 'Leads (past data)', yellow: 'Collecting data', red: 'Not shown' };

function Badge({ text, bg }) {
  return <span style={{ fontSize: 11, fontWeight: 700, color: '#0f172a', background: bg, borderRadius: 4, padding: '1px 6px', whiteSpace: 'nowrap' }}>{text}</span>;
}

function Item({ i, onGo }) {
  const parts = (i.parts || []).filter((p) => p.target != null);
  const firstPart = parts.find((p) => p.target > 0 && p.count != null);
  return (
    <div style={{ ...subBox, borderLeft: `3px solid ${RB_COL[i.color]}`, padding: '7px 10px', display: 'flex', flexDirection: 'column', gap: 4 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: MC.text, lineHeight: 1.3, display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', minWidth: 0 }}>
          <span>{i.name}</span>
          {i.due && <Badge text={i.dueText ? 'STEP DUE' : 'READ DUE'} bg={MC.red} />}
          {i.needsYou && <Badge text="NEEDS YOU" bg={MC.amber} />}
          {i.noData && <Badge text="NO NEW DATA" bg={MC.muted} />}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0, ...numStyle }}>
          {parts.length > 0 && (
            <span style={{ fontSize: 12.5, color: MC.light, fontWeight: 700 }}>
              {parts.map((p, k) => `${k > 0 ? ' · ' : ''}${p.count ?? '?'}/${p.target}`).join('')}
            </span>
          )}
          {i.card && (
            <button
              type="button"
              onClick={() => onGo(i.card)}
              style={{ fontSize: 11.5, fontWeight: 600, color: '#60a5fa', background: 'rgba(96, 165, 250, 0.1)', border: '1px solid rgba(96, 165, 250, 0.3)', borderRadius: 999, cursor: 'pointer', padding: '1px 8px', whiteSpace: 'nowrap' }}
            >
              card ↓
            </button>
          )}
        </div>
      </div>
      {firstPart && (
        <ProgressBar value={firstPart.count} max={firstPart.target} color={firstPart.count >= firstPart.target ? MC.green : RB_COL[i.color]} height={4} />
      )}
      {i.due && i.dueText && <div style={{ fontSize: 12, color: MC.red, fontWeight: 600 }}>{i.dueText}</div>}
      {(i.what || i.row || i.estDate) && (
        <details style={{ marginTop: 1 }}>
          <summary style={{ cursor: 'pointer', fontSize: 11.5, color: MC.muted, listStylePosition: 'inside' }}>
            {i.estDate && !i.due ? `ready ~${i.estDate.slice(5)} · ` : ''}info{i.row ? ` (row ${i.row})` : ''}
          </summary>
          <div style={{ fontSize: 12, color: MC.muted, lineHeight: 1.4, marginTop: 3 }}>
            {parts.length > 0 && (
              <div>
                {parts.map((p, k) => <span key={k}>{k > 0 && ' · '}{p.label ? `${p.label} ` : ''}<b>{p.count ?? '?'} / {p.target}</b></span>)}
                {i.unit && ` ${i.unit}`}
              </div>
            )}
            <div>{i.what || (i.status ? `register row ${i.row} · ${i.status}` : '')}{i.what && i.row ? ` (row ${i.row})` : ''}</div>
          </div>
        </details>
      )}
    </div>
  );
}

export default function ResearchBoardSection({ board, filter, setFilter, onGo, portfolio }) {
  if (!board || board.state !== 'OK') {
    return <div style={cardBox}><div style={{ fontSize: 15, fontWeight: 700, marginBottom: 4 }}>What is showing promise</div><div style={{ fontSize: 13, color: MC.amber }}>{board ? `Unavailable: ${board.error || board.state}` : 'No board yet (it fills at the next monitor build).'}</div></div>;
  }
  const c = board.counts || {};
  const chip = (k, label) => (
    <button
      type="button"
      key={k}
      onClick={() => setFilter(k)}
      style={{
        fontSize: 12,
        padding: '3px 10px',
        borderRadius: 999,
        cursor: 'pointer',
        border: `1px solid ${k === 'all' ? '#475569' : RB_COL[k]}`,
        background: filter === k ? (k === 'all' ? '#334155' : RB_COL[k]) : 'transparent',
        color: filter === k && k !== 'all' ? '#0f172a' : MC.text,
        fontWeight: filter === k ? 700 : 500,
        ...numStyle,
      }}
    >
      {label}
    </button>
  );
  return (
    <div style={cardBox}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
        <div style={{ fontSize: 15, fontWeight: 700, color: MC.text }}>What is showing promise</div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>{chip('all', 'All')}{chip('green', `Green ${c.green || 0}`)}{chip('yellow', `Yellow ${c.yellow || 0}`)}{chip('red', `Red ${c.red || 0}`)}</div>
      </div>

      {portfolio && portfolio.state === 'OK' && (
        <div style={{ fontSize: 12, color: MC.muted, margin: '0 0 8px', padding: '6px 8px', borderRadius: 8, background: 'rgba(56,189,248,0.07)', border: '1px solid rgba(56,189,248,0.2)' }}>
          <b style={{ color: '#7dd3fc' }}>{portfolio.active} forward tests running</b>
          {` · at a 10% bar about ${portfolio.luckyPassesAt10pct} could pass by luck, so a pass must also survive a false-discovery check across all reads this quarter (${portfolio.quarter}: ${portfolio.readsThisQuarter} read, ${(portfolio.promotable || []).length} promotable)`}
        </div>
      )}
      {board.northStar && (
        <div style={{ ...subBox, marginBottom: 8, padding: '7px 10px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            {board.northStar.goals.map((g) => (
              <div key={g.n} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', columnGap: 10, rowGap: 2, fontSize: 12.5, flexWrap: 'wrap', ...numStyle }}>
                <span style={{ color: MC.text, minWidth: 0 }}>
                  <span style={{ color: g.done ? MC.green : MC.amber, fontWeight: 700 }}>{g.done ? '✓' : '○'}</span>{' '}
                  <b>{g.n}. {g.title}</b>
                </span>
                <span style={{ color: MC.light, fontWeight: 600 }}>{g.value}</span>
              </div>
            ))}
          </div>
          <DetailsToggle label="Goal details">
            {board.northStar.goals.map((g) => (
              <div key={g.n} style={smallText}><b>{g.n}. {g.title}:</b> {g.detail}</div>
            ))}
          </DetailsToggle>
        </div>
      )}

      {c.due > 0 && (
        <div style={{ fontSize: 13, color: MC.red, fontWeight: 700, margin: '6px 0', padding: '7px 10px', borderRadius: 8, background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)' }}>
          {c.due} read{c.due > 1 ? 's or steps' : ' or step'} due now:
          {(board.items || []).filter((x) => x.due).map((x, k) => (
            <div key={k} style={{ fontWeight: 600, marginLeft: 8, marginTop: 2 }}>
              ▸ {x.name}{x.card && <button type="button" onClick={() => onGo(x.card)} style={{ marginLeft: 8, fontSize: 12, color: '#60a5fa', background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}>card ↓</button>}
            </div>
          ))}
        </div>
      )}

      {['green', 'yellow', 'red'].filter((k) => filter === 'all' || filter === k).map((k) => {
        const its = (board.items || []).filter((i) => i.color === k);
        if (!its.length) return null;
        const head = (
          <span style={{ fontSize: 13.5, fontWeight: 700 }}>
            <span style={{ color: RB_COL[k] }}>● {HEAD[k]} ({its.length})</span>
          </span>
        );
        const list = (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
            <ShowAllList
              items={its}
              limit={filter === k ? 5 : 3}
              noun={`${k} items`}
              renderItem={(i, n) => <Item key={`${i.row}-${n}`} i={i} onGo={onGo} />}
            />
            {k === 'red' && board.redTotal > its.length && (
              <div style={smallText}>The latest {its.length} of {board.redTotal}; the rest are in docs/IMPROVEMENT_REGISTER_20261104.md.</div>
            )}
          </div>
        );
        const collapsedByDefault = filter === 'all' && (k === 'yellow' || k === 'red');
        return collapsedByDefault ? (
          <details key={k} style={{ marginTop: 8, paddingTop: 6, borderTop: '1px solid rgba(148, 163, 184, 0.14)' }}>
            <summary style={{ cursor: 'pointer', listStylePosition: 'inside' }}>{head}</summary>
            {list}
          </details>
        ) : (
          <div key={k} style={{ marginTop: 8, paddingTop: 6, borderTop: '1px solid rgba(148, 163, 184, 0.14)' }}>
            {head}
            {list}
          </div>
        );
      })}

      <DetailsToggle label="Details & legend">
        {['green', 'yellow', 'red'].map((k) => (board.legend || {})[k] ? (
          <div key={k} style={smallText}><b style={{ color: RB_COL[k] }}>{HEAD[k]}:</b> {board.legend[k]}</div>
        ) : null)}
        <div style={smallText}>Counts only: no result is shown before a test reaches its read. Colours come from the register; a row it marks not shown turns red here on its own.</div>
      </DetailsToggle>
    </div>
  );
}
