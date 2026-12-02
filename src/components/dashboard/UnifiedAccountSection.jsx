import React, { useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import { MC, cardBox, smallText, CardHead, KpiTile, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';
import TournamentPanel from './TournamentPanel.jsx';

// Unified paper account card (J92/J99, 2026-11-25; cv-049/cv-052/cv-110/cv-112).
// Matches quick-check.html unifiedAccountBox: layer chips, exit model toggle/select,
// range + stream toggles, blind-forward guard, live/replay chart, grouped session list,
// and by-family breakdown. Tolerates absent/partial fields (cv-112).

const money = (v) => {
  const n = Number(v || 0);
  return `${n >= 0 ? '+$' : '-$'}${Math.abs(Math.round(n)).toLocaleString()}`;
};

// KEEP IN SYNC with server/public/quick-check.html & scripts/lib/simForwardTestSummary.mjs
const SIM_FORWARD_START_BY_TYPE = {
  IB_HIGH_FADE_SHORT: '2026-11-12 08:55:00',
  STOP_SWEEP_LONG: '2026-11-12 08:55:00',
  STOP_SWEEP_SHORT: '2026-11-12 08:55:00',
  FLOOR_PIVOT_FADE_SHORT_OVERNIGHT: '2026-11-12 08:55:00',
  GLOBEX_VWAP_FADE_SHORT: '2026-11-12 08:55:00',
  MAJOR_PIVOT_DEFENDED_BREAK_SHORT: '2026-11-13 07:55:48',
  OPEN_DRIVE_LONG: '2026-11-13 07:55:48',
  FLOOR_R1_FADE_SHORT_OVERNIGHT: '2026-11-13 07:55:48',
  VALUE_AREA_RESPONSIVE_SHORT: '2026-11-13 07:55:48',
  PD_SESSION_MID_FADE_SHORT_OVERNIGHT: '2026-11-13 07:55:48',
  CAM_S1_FADE_LONG: '2026-11-13 07:55:48',
  FLOOR_R3_FADE_SHORT: '2026-11-13 07:55:48',
  PD_LOW_FADE_SHORT: '2026-11-23 00:00:00', // A30e, 13th stream (J109 2026-11-26: was missing)
};

const MARKET_MECHANICS_PREFIXES = [
  'AMT_TELL_',
  'VACUUM_EXP_',
  'STOP_SWEEP_',
  'FAILED_SWEEP_REVERSAL_',
  'RTH_FLUSH_',
  'GLOBEX_FLUSH_',
  'POC_ROTATION_JOIN_',
  'OPEN_DRIVE_',
  'OPENING_DRIVE_15MIN_',
  'IB_LOW_PNR_',
  'MAJOR_PIVOT_DEFENDED_BREAK_',
  'MINOR_DEFENDED_LEVEL_',
  'STALL_DEFENDED_LEVEL_',
  'OVERNIGHT_ORDERFLOW_',
  'MOMENTUM_CHASE_',
  'FAILED_AUCTION_',
  'BRACKET_BREAKOUT_',
  'STACK_VOL_BREAK_',
  'VWAP_RECLAIM_',
  'VALUE_AREA_RESPONSIVE_',
];

function classifySetupKind(setupType) {
  if (typeof setupType !== 'string' || !setupType) return 'OTHER';
  if (MARKET_MECHANICS_PREFIXES.some((p) => setupType.startsWith(p)) || setupType.includes('_SWEEP_REVERSAL_')) {
    return 'MARKET_MECHANICS';
  }
  if (setupType.includes('_FADE') || setupType.startsWith('VWAP_MAGNET_') || setupType.startsWith('GLOBEX_VWAP_MAGNET_')) {
    return 'LEVEL';
  }
  if (setupType === 'IB_BULLISH' || setupType === 'IB_BEARISH' || setupType.startsWith('A_') || setupType.startsWith('C_') || setupType.startsWith('TRT')) {
    return 'STRUCTURE';
  }
  return 'OTHER';
}

// Blind rule = scripts/fire_sim/tournament.py compute_blind_mask: the 12 Sim1 forward-test types from their
// start (all origins) and ODTE_ORB_* from 2026-11-25. KEEP IN SYNC with quick-check.html unifiedIsBlind().
function isBlindRow(setupType, dateStr, extra = {}) {
  const st = SIM_FORWARD_START_BY_TYPE[setupType] || extra[setupType];
  if (st && String(dateStr || '') >= String(st).slice(0, 10)) return true;
  return String(setupType || '').startsWith('ODTE_ORB_') && String(dateStr || '') >= '2026-11-25';
}

function filterModelStreamRows(rows, stream) {
  if (stream === 'sim1' || stream === 'all') return rows;
  if (stream === 'sft') return rows.filter((s) => Object.prototype.hasOwnProperty.call(SIM_FORWARD_START_BY_TYPE, s.setup_type));
  if (stream === 'vac') return rows.filter((s) => (s.setup_type || '').startsWith('VACUUM_EXP_'));
  if (stream === 'tell') return rows.filter((s) => (s.setup_type || '').startsWith('AMT_TELL_'));
  if (stream === 'ovn') return rows.filter((s) => (s.setup_type || '').startsWith('OVERNIGHT_ORDERFLOW_'));
  if (stream === 'poc') return rows.filter((s) => (s.setup_type || '').startsWith('POC_ROTATION_JOIN_'));
  if (stream === 'argon') return rows.filter((s) => (s.setup_type || '').startsWith('ARGON_'));
  if (stream === 'mm') return rows.filter((s) => classifySetupKind(s.setup_type) === 'MARKET_MECHANICS');
  if (stream === 'level') return rows.filter((s) => classifySetupKind(s.setup_type) === 'LEVEL');
  if (stream === 'structure') return rows.filter((s) => classifySetupKind(s.setup_type) === 'STRUCTURE');
  return rows;
}

// KEEP IN SYNC with server/public/quick-check.html UNIFIED_LAYER_META / UNIFIED_LIVE_LAYERS (J106 B0 Sim1 parity).
const UNIFIED_LAYER_META = [
  [1, 'Day switch', 'DAY_BENCHED'],
  [2, 'Off for the day', 'OFF_FOR_DAY'],
  [4, 'Phase 2 skip', 'SIGNAL_SKIP_P2'],
  [8, '$1k DLL', 'DLL_1K'],
  [16, 'Demoted', 'DEMOTED'],
  [32, 'Opposite position open', 'BUSY_OPPOSITE'],
  [64, 'No fades in expansion (L1)', 'GUARD_EXPANSION_FADE'],
  [128, 'Sim1 refused / other', 'SIM1_REFUSED'],
];
// Layers in the LIVE Sim1 model are always on and have no chip (user 2026-11-26); tested layers stay toggles.
const UNIFIED_LIVE_LAYERS = [1, 8, 16, 32, 64, 128];

const RANGE_OPTIONS = [
  ['1d', '1D'],
  ['week', '1W'],
  ['month', '1M'],
  ['year', '1Y'],
  ['all', 'All'],
];

const STREAM_OPTIONS = [
  ['sim1', 'Sim1 (All)'],
  ['sft', 'Sim1 Fwd (12)'],
  ['vac', 'Liq Pull'],
  ['tell', 'AMT Tell'],
  ['ovn', 'OVN Flow'],
  ['poc', 'POC Join'],
  ['argon', 'Argon'],
  ['mm', 'Mkt Mech'],
  ['level', 'Level'],
  ['structure', 'Structure'],
];

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
function stampRow(r) {
  if (!r.date || !r.time) return `${r.date || ''} ${r.time || ''}`.trim();
  const t = new Date(`${r.date}T12:00:00Z`);
  if (r.time >= '18:00') t.setUTCDate(t.getUTCDate() - 1);
  const [h, m] = r.time.split(':').map(Number);
  const h12 = ((h + 11) % 12) + 1;
  return `${DOW[t.getUTCDay()]} ${t.getUTCMonth() + 1}/${t.getUTCDate()} ${h12}:${String(m).padStart(2, '0')}${h < 12 ? 'a' : 'p'}`;
}

const orderKey = (r) => `${r.time >= '18:00' ? '0' : '1'}${r.time || ''}`;
const niceType = (t) => String(t || '')
  .toLowerCase()
  .replace(/_/g, ' ')
  .replace(/\b(pd|pw|poc|vah|val|or5|or10|ib|vwap|amt|glx|rth|ovn|mm|r1|s1|s3|ms2|wpp|odte|orb)\b/g, (x) => x.toUpperCase())
  .replace(/^./, (c) => c.toUpperCase());

const prettyUnit = (x) => String(x || '')
  .replace('LEVEL|VALUE_FADE|', 'Level fades ')
  .replace('LEVEL|GLOBEX_LEVEL|', 'Globex level fades ')
  .replace(/\|/g, ' ')
  .replace(/_/g, ' ')
  .replace(/\bGLX\b/, 'Globex');

const disabledChip = { opacity: 0.45, cursor: 'not-allowed' };
const exitModelCount = (sl) => (Array.isArray(sl?.exitModels) ? sl.exitModels.length : 0);

const chipStyle = (active) => ({
  fontSize: 12,
  fontWeight: 600,
  padding: '3px 10px',
  borderRadius: 999,
  cursor: 'pointer',
  border: active ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.3)',
  background: active ? 'rgba(56, 189, 248, 0.16)' : 'rgba(15, 23, 42, 0.75)',
  color: active ? '#e0f2fe' : MC.muted,
});

export default function UnifiedAccountSection({ unified, sim1Switch, tournament, hideTournament = false }) {
  const [layers, setLayers] = useState({ 1: true, 2: true, 4: false, 8: true, 16: true, 32: true, 64: true, 128: true });
  const [exitOn, setExitOn] = useState(false);
  const [exitKey, setExitKey] = useState('');
  const [range, setRange] = useState('all');
  const [stream, setStream] = useState('sim1');
  const [infoOpen, setInfoOpen] = useState(false);

  const mask = UNIFIED_LAYER_META.reduce((m, [b]) => m | (layers[b] ? b : 0), 0);

  const slice = useMemo(() => {
    if (!unified || unified.error) return null;
    const types = unified.types || [];
    const units = unified.units || [];
    const exitModels = Array.isArray(unified.exitModels) ? unified.exitModels : [];
    const activeExit = exitOn ? (exitModels.find((m) => m.key === exitKey) || exitModels[0] || null) : null;
    const epArr = activeExit && unified.exitPnl && Array.isArray(unified.exitPnl[activeExit.key])
      ? unified.exitPnl[activeExit.key]
      : null;

    if (!Array.isArray(unified.fires)) {
      return {
        rows: [],
        label: unified.window || '',
        intraday: false,
        lastDate: unified.lastSession?.date || '',
        blind: 0,
        exitModels,
        activeExit,
        exitCovered: 0,
        fallbackCurve: Array.isArray(unified.curve) ? unified.curve : [],
      };
    }

    const reasonDict = Array.isArray(unified.reasons) ? unified.reasons : [];
    let rows = unified.fires.map((r, i) => {
      const alt = epArr ? epArr[i] : null;
      const hasAlt = alt != null && Number.isFinite(alt);
      return {
        idx: i,
        b0Reason: (r[6] != null && reasonDict[r[6]]) ? reasonDict[r[6]] : null,
        date: r[0],
        time: r[1],
        setup_type: types[r[2]],
        code: r[3],
        pnl: hasAlt ? alt : r[4],
        exitCovered: hasAlt,
        unit: units[r[5]],
      };
    });

    rows = filterModelStreamRows(rows, stream);
    const dates = [...new Set(unified.fires.map((r) => r[0]))].sort();
    const last = dates[dates.length - 1] || '';
    let from = '';
    const to = last;
    let label = '';
    const back = (n) => {
      if (!last) return '';
      const t = new Date(`${last}T12:00:00Z`);
      t.setUTCDate(t.getUTCDate() - n);
      return t.toISOString().slice(0, 10);
    };

    if (range === '1d') {
      from = last;
      label = `session ${last}`;
    } else if (range === 'week') {
      from = back(7);
      label = 'last week';
    } else if (range === 'month') {
      from = back(31);
      label = 'last month';
    } else if (range === 'year') {
      from = back(366);
      label = 'last year';
    } else {
      label = `all (${dates[0] || ''} to ${last})`;
    }

    rows = rows.filter((r) => (!from || r.date >= from) && (!to || r.date <= to));
    const blind = rows.filter((r) => isBlindRow(r.setup_type, r.date, unified.blindTypes || {})).length;
    rows = rows.filter((r) => !isBlindRow(r.setup_type, r.date, unified.blindTypes || {}));
    const exitCovered = rows.reduce((n, r) => n + (r.exitCovered ? 1 : 0), 0);
    // Coverage in this slice whether or not the chip is on (a chip with nothing to act on is shown disabled).
    const selExit = exitModels.find((m) => m.key === exitKey) || exitModels[0] || null;
    const selArr = selExit && unified.exitPnl && Array.isArray(unified.exitPnl[selExit.key]) ? unified.exitPnl[selExit.key] : null;
    const exitCoverAny = selArr ? rows.filter((r) => selArr[r.idx] != null && Number.isFinite(selArr[r.idx])).length : 0;
    const [p2s, p2e] = String(unified.p2Window || '').split('..');
    const p2Cover = p2s ? rows.filter((r) => r.date >= p2s && (!p2e || r.date <= p2e)).length : 0;
    return {
      rows,
      label,
      intraday: Boolean(from && from === to),
      lastDate: to,
      blind,
      exitModels,
      activeExit,
      exitCovered,
      exitCoverAny,
      p2Cover,
      fallbackCurve: null,
    };
  }, [unified, exitOn, exitKey, range, stream]);

  const chartData = useMemo(() => {
    if (!slice) return [];
    if (slice.fallbackCurve) return slice.fallbackCurve;
    const isTaken = (r) => (r.code & mask) === 0;
    const out = [];
    let ca = 0;
    let cu = 0;
    if (slice.intraday) {
      for (const r of slice.rows) {
        const t = new Date(`${r.date}T12:00:00Z`);
        if (r.time >= '18:00') t.setUTCDate(t.getUTCDate() - 1);
        ca += r.pnl;
        if (isTaken(r)) cu += r.pnl;
        out.push({ date: `${t.toISOString().slice(0, 10)} ${r.time}`, allOn: ca, unified: cu });
      }
      return out;
    }
    const byDate = new Map();
    for (const r of slice.rows) {
      const b = byDate.get(r.date) || { a: 0, u: 0 };
      b.a += r.pnl;
      if (isTaken(r)) b.u += r.pnl;
      byDate.set(r.date, b);
    }
    for (const [k, b] of [...byDate.entries()].sort()) {
      ca += b.a;
      cu += b.u;
      out.push({ date: k, allOn: ca, unified: cu });
    }
    return out;
  }, [slice, mask]);

  if (!unified || unified.error || (!Array.isArray(unified.curve) && !Array.isArray(unified.fires))) return null;

  const isTaken = (r) => (r.code & mask) === 0;
  const rows = slice?.rows || [];
  const taken = rows.filter(isTaken);
  const sumPnl = (arr) => arr.reduce((t, r) => t + r.pnl, 0);
  const takenPnl = slice?.fallbackCurve ? (unified.replay?.unified || 0) : sumPnl(taken);
  const allPnl = slice?.fallbackCurve ? (unified.replay?.allOn || 0) : sumPnl(rows);
  const sw = sim1Switch || unified.sim1Switch;
  const p2None = !slice?.fallbackCurve && !slice?.p2Cover;
  const exitNone = exitModelCount(slice) > 0 && !slice?.fallbackCurve && !slice?.exitCoverAny;
  const exitModels = slice?.exitModels || [];
  const activeExit = slice?.activeExit || null;

  const lastRows = rows
    .filter((r) => r.date === slice.lastDate)
    .sort((a, b) => orderKey(a).localeCompare(orderKey(b)));

  const groups = [
    ['TAKEN', MC.green, (r) => isTaken(r)],
    ...UNIFIED_LAYER_META.map(([b, , label]) => [
      label,
      MC.muted,
      (r) => !isTaken(r) && UNIFIED_LAYER_META.find(([bb]) => (r.code & mask & bb) !== 0)?.[0] === b,
    ]),
  ];

  const famMap = {};
  for (const r of rows) {
    const f = famMap[r.unit] || (famMap[r.unit] = { n: 0, t: 0, a: 0, p: 0 });
    f.n += 1;
    f.a += r.pnl;
    if (isTaken(r)) {
      f.t += 1;
      f.p += r.pnl;
    }
  }
  const fams = Object.entries(famMap).sort((a, b) => b[1].p - a[1].p);

  return (
    <div style={cardBox}>
      <CardHead
        title={(
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            One account: all models together
            <button
              type="button"
              onClick={() => setInfoOpen((x) => !x)}
              style={{
                fontSize: 11,
                fontWeight: 600,
                color: '#93c5fd',
                background: 'rgba(147, 197, 253, 0.1)',
                border: '1px solid rgba(147, 197, 253, 0.3)',
                borderRadius: 999,
                padding: '1px 8px',
                cursor: 'pointer',
              }}
            >
              ?
            </button>
          </span>
        )}
      />

      {/* Layer + Exit model chips */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, margin: '2px 0 8px', alignItems: 'center' }}>
        {UNIFIED_LAYER_META.filter(([b]) => !UNIFIED_LIVE_LAYERS.includes(b)).map(([b, name]) => {
          const none = b === 4 && p2None;
          const on = Boolean(layers[b]) && !none;
          return (
            <button
              key={b}
              type="button"
              disabled={none}
              onClick={() => setLayers((prev) => ({ ...prev, [b]: !prev[b] }))}
              style={{ ...chipStyle(on), ...(none ? disabledChip : {}) }}
            >
              {on ? '✓ ' : ''}{name}
            </button>
          );
        })}
        {exitModels.length > 0 && (
          <button
            type="button"
            disabled={exitNone}
            onClick={() => setExitOn((x) => !x)}
            style={{ ...chipStyle(exitOn && !exitNone), ...(exitNone ? disabledChip : {}) }}
          >
            {exitOn && !exitNone ? '✓ ' : ''}Exit model
          </button>
        )}
        {exitModels.length > 1 && (
          <select
            aria-label="Exit model variant"
            value={activeExit ? activeExit.key : (exitKey || exitModels[0].key)}
            onChange={(e) => {
              setExitKey(e.target.value);
              setExitOn(true);
            }}
            style={{
              fontSize: 12,
              padding: '3px 8px',
              borderRadius: 999,
              background: 'rgba(15, 23, 42, 0.85)',
              color: MC.text,
              border: '1px solid rgba(148, 163, 184, 0.35)',
              cursor: 'pointer',
            }}
          >
            {exitModels.map((m) => (
              <option key={m.key} value={m.key}>{m.label}</option>
            ))}
          </select>
        )}
      </div>

      {(p2None || exitNone) && (
        <div style={{ fontSize: 11.5, color: MC.muted, margin: '-4px 0 6px' }}>
          {[
            p2None ? `Phase 2 skip: no scores in this range (scored overnight, ${String(unified.p2Window || 'none yet').replace('..', ' to ')})` : null,
            exitNone ? 'Exit model: no exit variant for these fires (history 07-09 to 11-20 only)' : null,
          ].filter(Boolean).join(' · ')}
        </div>
      )}

      {activeExit && !exitNone && (
        <div style={{ fontSize: 11.5, color: MC.muted, margin: '-4px 0 6px' }}>
          exit variant covers {slice.exitCovered} of {rows.length} fires · {activeExit.label}
        </div>
      )}

      {/* Range + Stream toggles */}
      {Array.isArray(unified.fires) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {RANGE_OPTIONS.map(([val, lab]) => (
              <button
                key={val}
                type="button"
                onClick={() => setRange(val)}
                style={{
                  fontSize: 11.5,
                  fontWeight: 600,
                  padding: '2px 9px',
                  borderRadius: 6,
                  cursor: 'pointer',
                  border: range === val ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.25)',
                  background: range === val ? 'rgba(56, 189, 248, 0.16)' : 'rgba(15, 23, 42, 0.55)',
                  color: range === val ? '#e0f2fe' : MC.muted,
                }}
              >
                {lab}
              </button>
            ))}
          </div>
          <select
            aria-label="Setup stream filter"
            value={stream}
            onChange={(e) => setStream(e.target.value)}
            style={{
              fontSize: 12,
              padding: '3px 8px',
              borderRadius: 6,
              background: 'rgba(15, 23, 42, 0.85)',
              color: MC.text,
              border: '1px solid rgba(148, 163, 184, 0.3)',
              cursor: 'pointer',
            }}
          >
            {STREAM_OPTIONS.map(([val, lab]) => (
              <option key={val} value={val}>{lab}</option>
            ))}
          </select>
        </div>
      )}

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile
          label={mask ? 'With models' : 'No models on'}
          value={money(takenPnl)}
          color={takenPnl >= 0 ? MC.green : MC.red}
          sub={`${taken.length} of ${rows.length} fires taken${slice?.blind ? ` · 🔒 ${slice.blind} blind fwd hidden (real + shadow)` : ''}`}
        />
        <KpiTile
          label="Every setup"
          value={money(allPnl)}
          color={allPnl >= 0 ? MC.green : MC.red}
          sub={`${slice?.label || ''} · one row per touch (no cluster siblings), blind fwd hidden, model P&L (not broker fills)`}
        />
      </div>

      {sw && sw.active && (
        <div style={{ fontSize: 12, color: MC.green, margin: '2px 0 6px', ...numStyle }}>
          Switch gate LIVE on Sim1 since {sw.since || ''}: {sw.promoted || 0} promoted / {sw.benched || 0} benched today
        </div>
      )}

      {unified.parity && (
        <div
          style={{
            fontSize: 12,
            color: unified.parity.status === 'PARITY_OK' ? MC.green : '#f59e0b',
            margin: '2px 0 6px',
            ...numStyle,
          }}
        >
          {unified.parity.status === 'PARITY_OK' && unified.parity.summary
            ? `Sim1 parity (${unified.parity.window || ''}): ${unified.parity.summary.matched} matched, 0 mismatches`
            : unified.parity.summary
              ? (() => {
                const topR = Object.entries(unified.parity.summary.reasonCounts || {})
                  .filter(([k]) => k !== 'BLIND_MASKED_UPSTREAM')
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 3)
                  .map(([k, v]) => `${k} (${v})`)
                  .join(', ');
                return `⚠ Sim1 parity (${unified.parity.window || ''}): ${unified.parity.summary.matched} matched · ${unified.parity.summary.cardOnly} card-only · ${unified.parity.summary.sim1Only} Sim1-only${topR ? ` [${topR}]` : ''}`;
              })()
              : `⚠ Sim1 parity: ${unified.parity.status || 'UNAVAILABLE'}`}
        </div>
      )}

      {infoOpen && (
        <div style={{ fontSize: 12, color: MC.muted, margin: '6px 0', lineHeight: 1.45 }}>
          <b>Day switch</b>: each family x direction x session is ON or benched for the day from its recent days (S2 rate-scaled W5/C5/U7, k=0.75, cap 15/20).<br />
          <b>Always on (live Sim1)</b>: Day switch, $1k daily loss limit, demoted liquidity pulls not taken; AMT tell fires follow their own frozen rules (EXEMPT_FROZEN) under the $1k limit.<br />
          <b>Off for the day</b>: 1 run-over OR 2 losses OR 1 big loss (closed trades only) turns that family off for the rest of the session.<br />
          <b>Phase 2 skip</b>: per-signal model (shadow); only scored from {(unified.p2Window || '').split('..')[0]}. With other models on its effect is approximate.<br />
          {exitModels.length > 0 && (
            <><b>Exit model</b>: swaps covered fires to the selected causal Model T shadow exit variant; uncovered fires keep the designed exit.<br /></>
          )}
          Paper account, 1 MNQ per fire, realistic fills, $2 round trip. Before {unified.forwardStart || ''} is a replay (rules designed on part of it); after is forward
          {unified.forward?.days ? ` (${unified.forward.days} sessions: ${money(unified.forward.unified)})` : ''}. Updates nightly.<br />
          <b>Also live</b>: no opposite-direction stacking; tell LONG orders paused; {unified.l1Gate ? 'no Globex level fades while price holds outside value (L1).' : 'L1 gate off.'}<br />
          {unified.upDown?.all?.n_days ? (
            <><b>Market direction check</b>: up days {money(unified.upDown.all.up_total)}, down days {money(unified.upDown.all.down_total)}; with NQ's direction taken out {money(unified.upDown.all.beta_adjusted_total)}. A real edge should make money on both.</>
          ) : null}
        </div>
      )}

      <div style={{ width: '100%', height: 210, marginTop: 8 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={MC.grid} />
            <XAxis dataKey="date" stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} minTickGap={24} />
            <YAxis stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(v) => money(v)} width={68} />
            <Tooltip
              contentStyle={{ background: '#0f172a', border: '1px solid #334155', fontSize: 12 }}
              labelStyle={{ color: '#e2e8f0' }}
              formatter={(value, name) => [money(value), name]}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <ReferenceLine y={0} stroke={MC.muted} strokeDasharray="3 3" />
            <Line type="monotone" dataKey="allOn" name="Every setup" stroke="#94a3b8" strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Line type="monotone" dataKey="unified" name="With models" stroke="#38bdf8" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <DetailsToggle label={`Session ${slice?.lastDate || ''}: what made it through`}>
        {lastRows.length === 0 ? (
          <div style={{ fontSize: 12.5, color: MC.muted }}>No fires for this filter.</div>
        ) : (
          groups.map(([label, color, pick], gi) => {
            const g = lastRows.filter(pick);
            if (!g.length) return null;
            const gSum = sumPnl(g);
            const head = (
              <div style={{ display: 'flex', justifyContent: 'space-between', margin: '8px 0 2px', fontSize: 12, fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase', ...numStyle }}>
                <span style={{ color }}>{label} · {g.length}</span>
                <span style={{ color: gSum >= 0 ? MC.green : MC.red }}>{money(gSum)}</span>
              </div>
            );
            const items = g.map((r, idx) => (
              <div
                key={`${r.time || ''}-${r.unit || r.setup_type || ''}-${idx}`}
                style={{ display: 'grid', gridTemplateColumns: '108px 1fr auto', gap: 6, alignItems: 'baseline', padding: '4px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13, ...numStyle }}
              >
                <span style={{ color: MC.muted, fontSize: 12, whiteSpace: 'nowrap' }}>{stampRow(r)}</span>
                <span style={{ color: MC.text }}>
                  {niceType(r.setup_type)}
                  {r.b0Reason && (
                    <span style={{ marginLeft: 6, fontSize: 10.5, fontWeight: 600, color: r.b0Reason === 'TAKEN' ? MC.green : (r.b0Reason === 'EXEMPT_FROZEN' ? '#93c5fd' : MC.muted), border: '1px solid rgba(148,163,184,0.3)', borderRadius: 4, padding: '0 4px' }}>
                      {r.b0Reason}
                    </span>
                  )}
                </span>
                <span style={{ color: r.pnl >= 0 ? MC.green : MC.red }}>{money(r.pnl)}</span>
              </div>
            ));
            if (gi === 0) {
              return (
                <div key={label}>
                  {head}
                  {items}
                </div>
              );
            }
            return (
              <details key={label}>
                <summary style={{ listStyle: 'none', cursor: 'pointer' }}>{head}</summary>
                {items}
              </details>
            );
          })
        )}
      </DetailsToggle>

      {fams.length > 0 && (
        <DetailsToggle label="By family">
          {fams.map(([k, f]) => (
            <div
              key={k}
              style={{ display: 'flex', justifyContent: 'space-between', gap: 8, padding: '3px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13, ...numStyle }}
            >
              <span style={{ color: MC.text }}>
                {niceType(prettyUnit(k))} <span style={{ color: MC.muted, fontSize: 12 }}>{f.t}/{f.n}</span>
              </span>
              <span>
                <span style={{ color: f.p >= 0 ? MC.green : MC.red }}>{money(f.p)}</span>{' '}
                <span style={{ color: MC.muted, fontSize: 12 }}>all {money(f.a)}</span>
              </span>
            </div>
          ))}
        </DetailsToggle>
      )}

      {!hideTournament && <TournamentPanel tournament={tournament} range={range} />}

      {unified.note && (
        <div style={{ ...smallText, fontSize: 11.5, marginTop: 6 }}>{unified.note}</div>
      )}
    </div>
  );
}
