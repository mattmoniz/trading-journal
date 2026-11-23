import React, { useEffect, useState } from 'react';
import { buildModelLineup } from '../../../scripts/lib/modelLineup.mjs';
import { MC, cardBox, smallText, Pill, numStyle } from './MonitorPrimitives.jsx';
import NextSteps from './NextSteps.jsx';

// Model Lineup section (J30, 2026-11-23): plain names from docs/MODEL_NAMES_GLOSSARY.md,
// status chips (colour + text), counts only, collapsible groups, and doc-backed bottom sheet.
const TONE_COLOR = {
  green: MC.green,
  blue: MC.blue,
  purple: MC.purple,
  amber: MC.amber,
  red: MC.red,
  muted: MC.muted,
};

export default function ModelLineupSection({ board, fallbackData, onGo }) {
  const [sheetRow, setSheetRow] = useState(null);

  useEffect(() => {
    if (!sheetRow) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') setSheetRow(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sheetRow]);

  // Tolerate absent board key in older learning_monitor.json using the single-source builder (cv-112).
  const lineup = board && board.state === 'OK' && Array.isArray(board.rows)
    ? board
    : buildModelLineup(fallbackData || {});

  const rows = lineup.rows || [];
  const groups = lineup.groups || [];

  const handleRowTap = (row) => {
    if (row.cardId && typeof document !== 'undefined' && document.getElementById(row.cardId) && onGo) {
      onGo(row.cardId);
      return;
    }
    setSheetRow(row);
  };

  return (
    <div style={{ ...cardBox, padding: '12px 14px', marginBottom: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
        <div>
          <span style={{ fontSize: 15, fontWeight: 700, color: MC.text, letterSpacing: '-0.01em' }}>Model Lineup</span>
          <span style={{ fontSize: 12, color: MC.muted, marginLeft: 8 }}>Plain names · counts only · tap row for card or rules</span>
        </div>
        <Pill color={MC.muted}>{rows.length} tracked</Pill>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {groups.map((grp) => {
          const grpRows = rows.filter((r) => r.group === grp);
          if (!grpRows.length) return null;
          return (
            <details key={grp} open style={{ background: 'rgba(11, 17, 32, 0.45)', border: '1px solid rgba(148, 163, 184, 0.16)', borderRadius: 8, padding: '6px 8px' }}>
              <summary style={{ cursor: 'pointer', fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: MC.muted, listStylePosition: 'inside', padding: '2px 2px 4px', userSelect: 'none' }}>
                {grp} <span style={{ fontWeight: 600, color: MC.light }}>({grpRows.length})</span>
              </summary>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 4 }}>
                {grpRows.map((row) => {
                  const tone = TONE_COLOR[row.chipTone] || MC.muted;
                  return (
                    <button
                      key={row.id}
                      type="button"
                      data-lineup-row={row.id}
                      onClick={() => handleRowTap(row)}
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        justifyContent: 'center',
                        gap: 4,
                        width: '100%',
                        minHeight: 56,
                        padding: '8px 10px',
                        borderRadius: 7,
                        border: '1px solid rgba(148, 163, 184, 0.14)',
                        background: 'rgba(15, 23, 42, 0.72)',
                        color: MC.text,
                        textAlign: 'left',
                        cursor: 'pointer',
                        ...numStyle,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, width: '100%' }}>
                        <span style={{ fontSize: 13.5, fontWeight: 700, color: MC.text, lineHeight: 1.25, minWidth: 0 }}>
                          {row.plainName}
                        </span>
                        <Pill color={tone}>{row.chipLabel}</Pill>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 8, width: '100%' }}>
                        <span style={{ fontSize: 13, color: MC.muted, lineHeight: 1.3, minWidth: 0, flex: 1 }}>
                          {row.what}
                        </span>
                        <span style={{ fontSize: 11, color: MC.light, whiteSpace: 'nowrap', flexShrink: 0 }}>
                          {row.countText}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </details>
          );
        })}
      </div>

      {sheetRow && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={sheetRow.plainName}
          onClick={(e) => { if (e.target === e.currentTarget) setSheetRow(null); }}
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 1100,
            background: 'rgba(0, 0, 0, 0.68)',
            display: 'flex',
            alignItems: 'flex-end',
            justifyContent: 'center',
            padding: 12,
          }}
        >
          <div
            style={{
              width: '100%',
              maxWidth: 460,
              maxHeight: '82vh',
              overflowY: 'auto',
              background: '#0f172a',
              border: '1px solid rgba(148, 163, 184, 0.28)',
              borderRadius: '14px 14px 10px 10px',
              padding: '16px 16px 18px',
              boxShadow: '0 20px 60px rgba(0, 0, 0, 0.65)',
              color: MC.text,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 16, fontWeight: 700, color: MC.text }}>{sheetRow.plainName}</div>
                <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 2 }}>
                  ID: {sheetRow.oldName} · {sheetRow.group} · as of {sheetRow.asOf}
                </div>
              </div>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setSheetRow(null)}
                style={{ background: 'none', border: 'none', color: MC.muted, fontSize: 22, lineHeight: 1, cursor: 'pointer', padding: '0 4px' }}
              >
                ×
              </button>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginTop: 10, ...numStyle }}>
              <Pill color={TONE_COLOR[sheetRow.chipTone] || MC.muted}>{sheetRow.chipLabel}</Pill>
              <span style={{ fontSize: 13, fontWeight: 600, color: MC.light }}>{sheetRow.countText}</span>
            </div>

            <div style={{ marginTop: 12, fontSize: 13, color: MC.text, lineHeight: 1.5, background: 'rgba(11, 17, 32, 0.55)', border: '1px solid rgba(148, 163, 184, 0.16)', borderRadius: 8, padding: '9px 11px' }}>
              {sheetRow.glossaryLine}
            </div>

            {sheetRow.next && <NextSteps n={sheetRow.next} />}

            {sheetRow.docRef && (
              <div style={{ ...smallText, marginTop: 8, fontSize: 11.5 }}>
                Source: <span style={{ color: MC.light }}>{sheetRow.docRef}</span>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
