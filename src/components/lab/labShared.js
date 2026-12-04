// Research Lab shared constants (docs/RESEARCH_LAB_DESIGN_20261204.md v2). Chip vocabulary = co-025 + the catalog's chips
// (scripts/lib/registerStatus.mjs CHIPS). Colours follow the monitor readability floor (MonitorPrimitives MC).
import { MC } from '../dashboard/MonitorPrimitives.jsx';

export const CHIP_META = {
  CONFIRMED: { label: 'Confirmed', color: MC.green, help: 'Showed something on data it had never seen' },
  FORWARD: { label: 'Forward test', color: MC.blue, help: 'Being checked on new data now; no result yet' },
  LEANING: { label: 'Leaning', color: MC.amber, help: 'A hint, too small or too few to call' },
  OPEN: { label: 'Open', color: MC.light, help: 'Registered, designed or waiting on a go' },
  PARKED: { label: 'Parked', color: MC.purple, help: 'Closed for now with a named next step (not retired)' },
  NOT_SHOWN: { label: 'Not shown', color: MC.red, help: 'Tested; no effect found at this size' },
  RETIRED: { label: 'Retired', color: MC.muted, help: 'Two powered nulls (co-025); only you can revive it' },
};
export const CHIP_ORDER = ['CONFIRMED', 'FORWARD', 'LEANING', 'OPEN', 'PARKED', 'NOT_SHOWN', 'RETIRED'];

export const BLIND_NOTE = 'Blind forward stream: counts only until its pre-registered read (no P&L shown anywhere).';

export function matchesQuery(row, q) {
  if (!q) return true;
  const hay = `${row.id} ${row.title} ${row.question || ''} ${row.status} ${(row.topics || []).join(' ')} ${(row.instruments || []).join(' ')}`.toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
}

export const fmtPts = (v) => (v == null || !Number.isFinite(Number(v)) ? '--' : `${Math.round(Number(v)).toLocaleString()} pts`);
export const fmtPct = (v) => (v == null || !Number.isFinite(Number(v)) ? '--' : `${Math.round(Number(v) * 100)}%`);
export const fmtNum = (v, d = 2) => (v == null || !Number.isFinite(Number(v)) ? '--' : Number(v).toFixed(d));
