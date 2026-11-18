import React, { useState } from 'react';

// Shared visual primitives for the Monitor & Learning view (2026-11-18).
// Readability floor: labels >= 11px, body >= 13px, muted text >= #94a3b8, status colors green #22c55e / amber #f59e0b / red #ef4444.
export const MC = {
  blue: '#3b82f6',
  purple: '#8b5cf6',
  green: '#22c55e',
  red: '#ef4444',
  amber: '#f59e0b',
  teal: '#14b8a6',
  muted: '#94a3b8',
  light: '#cbd5e1',
  text: '#f1f5f9',
  border: 'var(--border-color, #2d3659)',
  grid: '#334155',
  subBg: 'rgba(11, 17, 32, 0.48)',
};

export const cardBox = {
  background: 'var(--card-bg)',
  border: '1px solid var(--border-color, #2d3659)',
  borderRadius: 10,
  padding: '12px 14px',
  marginBottom: 12,
};

export const subBox = {
  background: MC.subBg,
  border: '1px solid rgba(148, 163, 184, 0.16)',
  borderRadius: 8,
  padding: '8px 10px',
};

export const smallText = { fontSize: 12.5, color: MC.muted, lineHeight: 1.45 };
export const numStyle = { fontVariantNumeric: 'tabular-nums' };

export function Pill({ children, color = MC.muted, bg }) {
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        fontSize: 11,
        fontWeight: 700,
        lineHeight: 1.2,
        padding: '2px 8px',
        borderRadius: 999,
        color,
        background: bg || `${color}1f`,
        border: `1px solid ${color}44`,
        whiteSpace: 'nowrap',
        ...numStyle,
      }}
    >
      {children}
    </span>
  );
}

export function CardHead({ title, status, badge, badgeColor = MC.muted, right }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap', minWidth: 0 }}>
        <span style={{ fontSize: 15, fontWeight: 700, color: MC.text, letterSpacing: '-0.01em' }}>{title}</span>
        {status && <span style={{ fontSize: 13, color: MC.light, fontWeight: 600, ...numStyle }}>{status}</span>}
      </div>
      {(badge || right) && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
          {badge && <Pill color={badgeColor}>{badge}</Pill>}
          {right}
        </div>
      )}
    </div>
  );
}

export function SectionBand({ title, sub, accent = MC.blue }) {
  return (
    <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap', margin: '18px 0 10px', paddingLeft: 10, borderLeft: `3px solid ${accent}` }}>
      <span style={{ fontSize: 15.5, fontWeight: 700, color: MC.text, letterSpacing: '-0.01em' }}>{title}</span>
      {sub && <span style={{ fontSize: 12.5, color: MC.muted }}>{sub}</span>}
    </div>
  );
}

export function ProgressBar({ value = 0, max = 100, color, height = 5 }) {
  const safeMax = max > 0 ? max : 1;
  const pct = Math.max(0, Math.min(100, Math.round((100 * (Number(value) || 0)) / safeMax)));
  const fill = color || (pct >= 100 ? MC.green : MC.blue);
  return (
    <div style={{ height, background: 'rgba(148, 163, 184, 0.16)', borderRadius: 999, overflow: 'hidden', width: '100%' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: fill, borderRadius: 999, transition: 'width 0.2s ease' }} />
    </div>
  );
}

export function KvRow({ k, children, borderTop = false }) {
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'baseline',
        gap: 12,
        fontSize: 13,
        padding: '4px 0',
        borderTop: borderTop ? '1px solid rgba(148, 163, 184, 0.14)' : undefined,
        ...numStyle,
      }}
    >
      <span style={{ color: MC.muted }}>{k}</span>
      <span style={{ textAlign: 'right', color: MC.text }}>{children}</span>
    </div>
  );
}

export function KpiTile({ label, value, sub, color }) {
  return (
    <div style={{ ...subBox, flex: '1 1 130px', minWidth: 125 }}>
      <div style={{ fontSize: 11, color: MC.muted, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em' }}>{label}</div>
      <div style={{ fontSize: 18, fontWeight: 700, color: color || MC.text, marginTop: 2, ...numStyle }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: MC.muted, marginTop: 2, lineHeight: 1.35 }}>{sub}</div>}
    </div>
  );
}

// Collapsible details + next-step tree drawer inside any card (job 36b: prose & next-step trees behind 1 tap).
export function DetailsToggle({ label = 'Details & next step', children, defaultOpen = false }) {
  if (!children) return null;
  return (
    <details open={defaultOpen || undefined} style={{ marginTop: 8, borderTop: '1px solid rgba(148, 163, 184, 0.14)', paddingTop: 6 }}>
      <summary style={{ cursor: 'pointer', fontSize: 12.5, fontWeight: 600, color: MC.muted, listStylePosition: 'inside', userSelect: 'none' }}>
        {label}
      </summary>
      <div style={{ marginTop: 6, display: 'flex', flexDirection: 'column', gap: 6 }}>{children}</div>
    </details>
  );
}

// Truncate long lists to top `limit` rows with a 1-tap "Show all" toggle.
export function ShowAllList({ items = [], limit = 4, renderItem, noun = 'items', empty = null }) {
  const [open, setOpen] = useState(false);
  if (!items.length) return empty;
  const shown = open ? items : items.slice(0, limit);
  return (
    <>
      {shown.map(renderItem)}
      {items.length > limit && (
        <button
          type="button"
          onClick={() => setOpen((x) => !x)}
          style={{
            marginTop: 6,
            fontSize: 12,
            fontWeight: 600,
            color: '#60a5fa',
            background: 'rgba(96, 165, 250, 0.08)',
            border: '1px solid rgba(96, 165, 250, 0.28)',
            borderRadius: 999,
            padding: '3px 10px',
            cursor: 'pointer',
            alignSelf: 'flex-start',
          }}
        >
          {open ? 'Show fewer' : `Show all ${items.length} ${noun}`}
        </button>
      )}
    </>
  );
}
