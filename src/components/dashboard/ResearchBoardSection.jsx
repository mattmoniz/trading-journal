import React from 'react';

// Research status board (2026-11-12): the green / yellow / red summary at the top of the Learning view, same data as the phone Monitor tab's researchBoardBox
// (key `researchBoard` of public/learning_monitor.json, scripts/lib/researchBoard.mjs). The filter is owned by LearningMonitorView (it also hides the detail cards);
// in-memory only, default 'all' (cv-049). Counts only: no result is shown before a test's read. cv-112: tolerates an absent key.
export const RB_COL = { green: '#22c55e', yellow: '#f59e0b', red: '#ef4444' };
const HEAD = { green: 'Leads (past data only, not proven)', yellow: 'Collecting data', red: 'Not shown' };
const muted = '#94a3b8';

function Badge({ text, bg }) {
  return <span style={{ fontSize: 11, fontWeight: 700, color: '#0f172a', background: bg, borderRadius: 4, padding: '1px 6px', marginLeft: 8 }}>{text}</span>;
}

function Item({ i, onGo }) {
  const parts = (i.parts || []).filter((p) => p.target != null);
  return (
    <div style={{ borderLeft: `3px solid ${RB_COL[i.color]}`, padding: '4px 0 4px 10px', margin: '6px 0' }}>
      <div style={{ fontSize: 14, fontWeight: 600 }}>
        {i.name}
        {i.due && <Badge text={i.dueText ? 'STEP DUE' : 'READ DUE'} bg="#ef4444" />}
        {i.needsYou && <Badge text="NEEDS YOU" bg="#f59e0b" />}
        {i.noData && <Badge text="NO NEW DATA YET" bg="#94a3b8" />}
        {i.card && <button type="button" onClick={() => onGo(i.card)} style={{ marginLeft: 10, fontSize: 12, color: '#60a5fa', background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}>details ↓</button>}
      </div>
      {(parts.length > 0 || i.estDate) && (
        <div style={{ fontSize: 13, marginTop: 2 }}>
          {parts.map((p, k) => <span key={k}>{k > 0 && ' · '}{p.label ? `${p.label} ` : ''}<b>{p.count ?? '?'} / {p.target}</b></span>)}
          {parts.length > 0 && i.unit && <span style={{ color: muted }}> {i.unit}</span>}
          {i.estDate && !i.due && <span style={{ color: muted }}>{parts.length > 0 ? ' · ' : ''}ready about {i.estDate.slice(5)}</span>}
        </div>
      )}
      {i.due && i.dueText && <div style={{ fontSize: 12, color: '#ef4444' }}>{i.dueText}</div>}
      <div style={{ fontSize: 12, color: muted, lineHeight: 1.4 }}>{i.what || (i.status ? `register row ${i.row} · ${i.status}` : '')}{i.what && i.row ? ` (row ${i.row})` : ''}</div>
    </div>
  );
}

export default function ResearchBoardSection({ board, filter, setFilter, onGo }) {
  const card = { background: 'var(--card-bg)', border: '1px solid var(--border-color, #334155)', borderRadius: 8, padding: 16, marginBottom: 16 };
  if (!board || board.state !== 'OK') {
    return <div style={card}><div style={{ fontSize: 14, fontWeight: 700 }}>What is showing promise</div><div style={{ fontSize: 13, color: '#e0a030' }}>{board ? `Unavailable: ${board.error || board.state}` : 'No board yet (it fills at the next monitor build).'}</div></div>;
  }
  const c = board.counts || {};
  const chip = (k, label) => (
    <button type="button" key={k} onClick={() => setFilter(k)} style={{ fontSize: 13, padding: '4px 12px', borderRadius: 14, cursor: 'pointer', border: `1px solid ${k === 'all' ? '#334155' : RB_COL[k]}`,
      background: filter === k ? (k === 'all' ? '#334155' : RB_COL[k]) : 'transparent', color: filter === k && k !== 'all' ? '#0f172a' : 'var(--text-primary)', fontWeight: filter === k ? 700 : 400 }}>{label}</button>
  );
  return (
    <div style={card}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div style={{ fontSize: 15, fontWeight: 700 }}>What is showing promise</div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>{chip('all', 'All')}{chip('green', `Green ${c.green || 0}`)}{chip('yellow', `Yellow ${c.yellow || 0}`)}{chip('red', `Red ${c.red || 0}`)}</div>
      </div>
      {board.northStar && (
        <div style={{ border: '1px solid #334155', borderRadius: 8, padding: '8px 12px', margin: '10px 0 4px' }}>
          <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>Goal: an automated human</div>
          {board.northStar.goals.map((g) => (
            <div key={g.n} style={{ margin: '4px 0' }}>
              <div style={{ fontSize: 13 }}><span style={{ color: g.done ? '#22c55e' : '#f59e0b' }}>{g.done ? '✓' : '○'}</span> <b>{g.n}. {g.title}</b>: {g.value}</div>
              <div style={{ fontSize: 12, color: muted }}>{g.detail}</div>
            </div>))}
        </div>)}
      {c.due > 0 && (
        <div style={{ fontSize: 13, color: '#ef4444', fontWeight: 700, marginTop: 6 }}>{c.due} read{c.due > 1 ? 's or steps' : ' or step'} due now:
          {(board.items || []).filter((x) => x.due).map((x, k) => <div key={k} style={{ fontWeight: 600, marginLeft: 8 }}>▸ {x.name}{x.card && <button type="button" onClick={() => onGo(x.card)} style={{ marginLeft: 8, fontSize: 12, color: '#60a5fa', background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}>details ↓</button>}</div>)}
        </div>)}
      {['green', 'yellow', 'red'].filter((k) => filter === 'all' || filter === k).map((k) => {
        const its = (board.items || []).filter((i) => i.color === k);
        if (!its.length) return null;
        const head = <span><span style={{ color: RB_COL[k] }}>● {HEAD[k]} ({its.length})</span> <span style={{ fontSize: 12, fontWeight: 400, color: muted }}>{(board.legend || {})[k]}</span></span>;
        const body = <>{its.map((i, n) => <Item key={`${i.row}-${n}`} i={i} onGo={onGo} />)}{k === 'red' && board.redTotal > its.length && <div style={{ fontSize: 12, color: muted }}>The latest {its.length} of {board.redTotal}; the rest are in docs/IMPROVEMENT_REGISTER_20261104.md.</div>}</>;
        return k === 'red' && filter !== 'red'
          ? <details key={k} style={{ marginTop: 10 }}><summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: 14 }}>{head}</summary>{body}</details>
          : <div key={k} style={{ marginTop: 10 }}><div style={{ fontWeight: 700, fontSize: 14 }}>{head}</div>{body}</div>;
      })}
      <div style={{ fontSize: 12, color: muted, marginTop: 8 }}>Counts only: no result is shown before a test reaches its read. Colours come from the register; a row it marks not shown turns red here on its own.</div>
    </div>
  );
}
