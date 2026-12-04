import React, { useEffect, useMemo, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, cardBox, subBox, smallText, CardHead, Pill } from '../dashboard/MonitorPrimitives.jsx';
import { CHIP_META, CHIP_ORDER, BLIND_NOTE, matchesQuery, fmtNum } from './labShared.js';

// Test Library (design v2 section 3b): one card per improvement-register row. Narrative text is the register's own words; numbers appear
// only from recorded claims (hr-019). Blind rows say so and their forward results stay hidden (catalog builder, fail-closed).
const PAGE = 30;

function Section({ label, text }) {
  if (!text) return null;
  return (
    <div style={{ marginTop: 8 }}>
      <div style={{ fontSize: 11, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em' }}>{label}</div>
      <div style={{ fontSize: 13, color: MC.light, lineHeight: 1.5, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text}</div>
    </div>
  );
}

function Detail({ id }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let live = true;
    fetch(`${API_URL}/lab/catalog/${encodeURIComponent(id)}`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => { if (live) setD(j.row); })
      .catch((e) => { if (live) setErr(e.message); });
    return () => { live = false; };
  }, [id]);
  if (err) return <div style={{ fontSize: 13, color: MC.red }}>Card failed to load ({err}).</div>;
  if (!d) return <div style={smallText}>Loading…</div>;
  return (
    <div style={{ ...subBox, marginTop: 8 }}>
      {d.chipWhy && <div style={{ ...smallText, color: MC.amber }}>Status label set by hand: {d.chipWhy}</div>}
      {d.blind.length > 0 && <div style={{ ...smallText, color: '#60a5fa' }}>{BLIND_NOTE} Streams: {d.blind.map((b) => `${b.label}${b.read ? ` (read: ${b.read})` : ''}`).join('; ')}</div>}
      <Section label="Status (register, last column)" text={d.status} />
      <Section label="What the evidence says" text={d.evidence} />
      <Section label="What can be salvaged" text={d.salvage} />
      <Section label="Cheapest next test" text={d.next} />
      <Section label="Retire if" text={d.retireIf} />
      {d.claims.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: MC.muted, textTransform: 'uppercase' }}>Recorded claims ({d.claims.length})</div>
          {d.claims.map((c) => (
            <div key={c.slug} style={{ marginTop: 6, fontSize: 13, color: MC.light, lineHeight: 1.45 }}>
              <span style={{ color: MC.text, fontWeight: 600 }}>{c.slug}</span>{' '}
              <span style={{ color: MC.muted }}>[{c.status || '?'}{c.sourceDate ? ` · ${c.sourceDate}` : ''}]</span>
              {!c.hidden && (c.n != null || c.evPerTrade != null) && (
                <span style={{ color: MC.muted }}> · N {c.n ?? '--'}{c.winRate != null ? ` · win ${fmtNum(c.winRate * (c.winRate <= 1 ? 100 : 1), 0)}%` : ''}{c.evPerTrade != null ? ` · EV ${fmtNum(c.evPerTrade)}` : ''}</span>
              )}
              <div style={{ ...smallText, marginTop: 2 }}>{c.text}</div>
            </div>
          ))}
        </div>
      )}
      {(d.looks.length > 0 || d.docs.length > 0) && (
        <div style={{ ...smallText, marginTop: 10 }}>
          {d.looks.length > 0 && <div>Ledger looks: {d.looks.map((l) => `#${l.id} ${l.date || ''}${l.kind ? ` ${l.kind}` : ''}`).join(' · ')}</div>}
          {d.docs.length > 0 && <div>Docs: {d.docs.join(' · ')}</div>}
        </div>
      )}
    </div>
  );
}

export default function TestLibrary({ catalog, err, openId, setOpenId }) {
  const [q, setQ] = useState('');
  const [chip, setChip] = useState('ALL');
  const [topic, setTopic] = useState('ALL');
  const [limit, setLimit] = useState(PAGE);
  const rows = catalog?.rows || [];
  const topics = useMemo(() => Object.entries(catalog?.summary?.topics || {}).sort((a, b) => b[1] - a[1]), [catalog]);
  const shown = useMemo(() => rows
    .filter((r) => (chip === 'ALL' || r.chip === chip || (chip === 'BLIND' && r.blind.length)) && (topic === 'ALL' || r.topics.includes(topic)) && matchesQuery(r, q))
    .sort((a, b) => b.row - a.row || String(b.id).localeCompare(String(a.id))), [rows, chip, topic, q]);
  useEffect(() => { setLimit(PAGE); }, [chip, topic, q]);
  const chips = catalog?.summary?.chips || {};
  return (
    <div style={cardBox}>
      <CardHead title="Test Library" status={catalog ? `${rows.length} tests · register updated ${String(catalog.registerMtime).slice(0, 10)}` : 'loading'} />
      {err && <div style={{ fontSize: 13, color: MC.red, marginBottom: 6 }}>Library failed to load ({err}).</div>}
      <input
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search: e.g. vix globex, daily lean, fade, 279"
        aria-label="Search the test library"
        style={{ width: '100%', boxSizing: 'border-box', minHeight: 40, fontSize: 14, padding: '6px 10px', borderRadius: 8, border: '1px solid rgba(148,163,184,0.3)', background: 'rgba(15,23,42,0.85)', color: MC.text }}
      />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, margin: '8px 0' }}>
        {['ALL', ...CHIP_ORDER, 'BLIND'].map((k) => {
          const m = CHIP_META[k];
          const n = k === 'ALL' ? rows.length : k === 'BLIND' ? catalog?.summary?.blindRows : chips[k];
          return (
            <button key={k} type="button" title={m?.help || (k === 'BLIND' ? BLIND_NOTE : 'Every test')} onClick={() => setChip(k)} style={filterBtn(chip === k, m?.color || '#60a5fa')}>
              {k === 'ALL' ? 'All' : k === 'BLIND' ? 'Blind' : m.label} {n != null ? `(${n})` : ''}
            </button>
          );
        })}
        <select value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Topic" style={{ minHeight: 34, fontSize: 13, borderRadius: 8, background: 'rgba(15,23,42,0.85)', color: MC.text, border: '1px solid rgba(148,163,184,0.3)', padding: '2px 8px' }}>
          <option value="ALL">All topics</option>
          {topics.map(([t, n]) => <option key={t} value={t}>{t} ({n})</option>)}
        </select>
      </div>
      <div style={smallText}>{shown.length} match{shown.length === 1 ? '' : 'es'}. Tap a test for the full record. Status = the register's last column; numbers only from recorded claims.</div>
      {shown.slice(0, limit).map((r) => {
        const m = CHIP_META[r.chip] || CHIP_META.OPEN;
        const open = openId === r.id;
        return (
          <div key={r.id} id={`lab-row-${r.id}`} style={{ borderTop: '1px solid rgba(148,163,184,0.12)', padding: '8px 0' }}>
            <button type="button" onClick={() => setOpenId(open ? null : r.id)} aria-expanded={open} style={{ display: 'block', width: '100%', textAlign: 'left', background: 'none', border: 'none', padding: 0, cursor: 'pointer', color: MC.text }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <Pill color={m.color}>{m.label}</Pill>
                {r.lead && <Pill color={MC.amber}>lead</Pill>}
                {r.blind.length > 0 && <Pill color="#60a5fa">blind</Pill>}
                <span style={{ fontSize: 14, fontWeight: 600 }}>{r.title}</span>
                <span style={{ fontSize: 12, color: MC.muted }}>#{r.id}{r.dates?.first ? ` · ${r.dates.first}` : ''}</span>
              </div>
              {r.question && <div style={{ fontSize: 13, color: MC.light, marginTop: 3, fontStyle: 'italic' }}>“{r.question}”</div>}
              <div style={{ ...smallText, marginTop: 3 }}>{r.status}</div>
            </button>
            {open && <Detail id={r.id} />}
          </div>
        );
      })}
      {shown.length > limit && (
        <button type="button" onClick={() => setLimit((x) => x + PAGE)} style={{ ...filterBtn(false, '#60a5fa'), marginTop: 8 }}>Show {Math.min(PAGE, shown.length - limit)} more</button>
      )}
    </div>
  );
}

const filterBtn = (on, color) => ({
  minHeight: 34, fontSize: 12.5, fontWeight: 600, padding: '3px 10px', borderRadius: 999, cursor: 'pointer',
  color: on ? MC.text : color, background: on ? `${color}33` : 'transparent', border: `1px solid ${color}${on ? 'aa' : '55'}`,
});
