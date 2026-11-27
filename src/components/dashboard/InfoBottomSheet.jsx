import React, { useEffect } from 'react';
import { MC } from './MonitorPrimitives.jsx';

/**
 * Reusable accessible bottom sheet modal (mobile sheet, desktop centered card)
 * used for (i) card methodology, parked research details, and rules drawers.
 */
export default function InfoBottomSheet({ open, title, subtitle, onClose, children }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape' && onClose) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title || 'Details'}
      onClick={(e) => {
        if (e.target === e.currentTarget && onClose) onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 90,
        background: 'rgba(2, 6, 23, 0.72)',
        display: 'flex',
        alignItems: 'flex-end',
        justifyContent: 'center',
      }}
    >
      <div
        style={{
          width: '100%',
          maxWidth: 620,
          maxHeight: '84vh',
          overflowY: 'auto',
          background: '#0f172a',
          border: '1px solid rgba(148, 163, 184, 0.28)',
          borderRadius: '16px 16px 0 0',
          padding: '16px 16px 24px',
          color: MC.text,
          boxShadow: '0 -12px 40px rgba(0, 0, 0, 0.45)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: MC.text }}>{title || 'Details'}</div>
            {subtitle && (
              <div style={{ fontSize: 12, color: MC.muted, marginTop: 2 }}>{subtitle}</div>
            )}
          </div>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            style={{
              minWidth: 44,
              minHeight: 44,
              margin: '-8px -8px 0 0',
              background: 'none',
              border: 'none',
              color: MC.muted,
              fontSize: 22,
              lineHeight: 1,
              cursor: 'pointer',
            }}
          >
            &times;
          </button>
        </div>
        <div style={{ marginTop: 12, fontSize: 13, color: MC.light, lineHeight: 1.5 }}>{children}</div>
      </div>
    </div>
  );
}
