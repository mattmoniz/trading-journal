import React, { useMemo, useState } from 'react';
import { MC, cardBox, smallText, CardHead, numStyle } from './MonitorPrimitives.jsx';

// Setups by situation (2026-11-26, user: "compare setups ... best setups and situations when setups fire"; J108 Part C).
// React parity with quick-check.html renderSetupSituations. Data: learning.setupSituations (scripts/lib/setupSituationsSummary.mjs,
// weekly refresh). Every fire (not only what the model took), realistic fills; blind forward-test fires hidden upstream.
// Tolerates the key being absent (cv-112).

const DIM_LABEL = {
  session: 'Session', tod_bucket: 'Time of day', range_so_far_z: 'Range so far vs usual',
  vix1d_vix_pct: 'VIX1D/VIX (prior close)', vix1d_vix_pct_v2: 'VIX1D/VIX (prior close)', prior_day_type: 'Prior day type',
  bar_speed: 'Bar speed (500V)', bar_accel: 'Bar acceleration (500V)', velocity_30m_z: '30m price velocity', volume_rel_z: 'Session participation (trades)',
};
// KEEP IN SYNC with quick-check.html SS_VALUE_LABEL.
const VALUE_LABEL = {
  HIGH_GT67: 'high (top third of 60 days)', MID_33_67: 'middle third', LOW_LT33: 'low (bottom third)',
  HIGH_GT_P05: 'bigger than usual (> +0.5 sigma)', NORMAL: 'usual', LOW_LT_N05: 'smaller than usual (< -0.5 sigma)',
  FAST_LE_N1: 'fast bar (<= -1 sigma)', NORMAL_1SD: 'usual bar speed (-1 to +1 sigma)', SLOW_GE_P1: 'slow bar (>= +1 sigma)',
  SPEEDING_UP: 'speeding up (faster than 3 bars ago)', SLOWING_DOWN: 'slowing down (slower than 3 bars ago)',
  VEL_LOW_LT_N05: 'slow 30m path (< -0.5 sigma)', VEL_NORMAL: 'usual 30m path (-0.5 to +0.5 sigma)', VEL_HIGH_GT_P05: 'fast 30m path (> +0.5 sigma)',
  VOL_LOW_LT_N05: 'low participation (< -0.5 sigma)', VOL_NORMAL: 'normal participation (-0.5 to +0.5 sigma)', VOL_HIGH_GT_P05: 'high participation (> +0.5 sigma)',
  GLX_ASIA: 'Globex Asia', GLX_EUROPE: 'Globex Europe', GLX_PRE_RTH: 'Globex pre-open', RTH_OPEN_IB: 'RTH open / first hour',
  RTH_MID_AM: 'RTH late morning', RTH_MIDDAY: 'RTH midday', RTH_PM: 'RTH afternoon',
  BALANCE: 'balance day', TREND: 'trend day', TURBULENT: 'turbulent day', GLX: 'Globex', RTH: 'RTH',
};

const money = (v) => (v == null ? '—' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Math.round(v)).toLocaleString()}`);
const col = (v) => (v == null ? MC.muted : v >= 0 ? MC.green : MC.red);
const pretty = (x) => String(x || '')
  .replace('LEVEL|VALUE_FADE|', 'Level fades ').replace('LEVEL|GLOBEX_LEVEL|', 'Globex level fades ')
  .replace(/\|/g, ' ').replace(/_/g, ' ').replace(/\bGLX\b/, 'Globex').toLowerCase().replace(/^./, (c) => c.toUpperCase());
const sessOf = (r) => r.sess || (String(r.unit || '').endsWith('|GLX') ? 'GLX' : (String(r.unit || '').endsWith('|RTH') ? 'RTH' : ''));

function Badge({ v }) {
  const map = {
    CONSISTENT_GAIN: ['steady gain', MC.green],
    CONSISTENT_LOSS: ['steady loss', MC.red],
  };
  const [label, color] = map[v] || ['mixed', MC.muted];
  return <span style={{ fontSize: 10.5, color, border: `1px solid ${color}55`, borderRadius: 4, padding: '0 4px', marginLeft: 4 }}>{label}</span>;
}

const pill = (active) => ({
  fontSize: 12, fontWeight: 600, padding: '3px 10px', borderRadius: 999, cursor: 'pointer',
  border: active ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.3)',
  background: active ? 'rgba(56, 189, 248, 0.16)' : 'rgba(15, 23, 42, 0.75)', color: active ? '#e0f2fe' : MC.muted,
});

function Row({ r, isUnit }) {
  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13, ...numStyle }}>
        <span style={{ color: MC.text }}>
          {isUnit ? pretty(r.unit) : `${pretty(r.setup)}${r.sess ? ` (${r.sess})` : ''}`}
          <Badge v={r.verdict} />
          {r.propRisk && <span title="95th-percentile loss above $400" style={{ fontSize: 10.5, color: '#f59e0b', marginLeft: 4 }}>big-loss risk</span>}
        </span>
        <span style={{ color: col(r.net) }}>{money(r.net)}</span>
      </div>
      <div style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>
        {r.n} trades / {r.days} days · {money(r.perTrade)}/trade · win {Math.round(r.winPct)}% · avg win {money(r.avgWin)} / loss {money(r.avgLoss)} · worst {money(r.worst)} · 95% loss {money(-(r.p95Loss || 0))} · {Math.round(r.holdMin || 0)} min
      </div>
    </>
  );
}

export default function SetupSituationsPanel({ ss }) {
  const [view, setView] = useState('unit');
  const [sess, setSess] = useState('all');
  const [sort, setSort] = useState('net');

  const rows = useMemo(() => {
    if (!ss || ss.state !== 'OK') return [];
    const src = (view === 'unit' ? ss.units : ss.setups) || [];
    const key = {
      net: (r) => r.net,
      per: (r) => r.perTrade,
      risk: (r) => -(r.p95Loss || 0),
      steady: (r) => (r.verdict === 'CONSISTENT_GAIN' ? 2 : r.verdict === 'MIXED' ? 1 : 0) * 1e6 + r.net,
    }[sort];
    return src.filter((r) => sess === 'all' || sessOf(r) === sess).slice().sort((a, b) => key(b) - key(a));
  }, [ss, view, sess, sort]);

  if (!ss || ss.state !== 'OK') return null;
  const win = Array.isArray(ss.window) ? ss.window.join(' to ') : String(ss.window || '').replace('..', ' to ');
  const cellsFor = (unit) => {
    const byDim = {};
    for (const c of (ss.cells || []).filter((x) => x.unit === unit)) (byDim[c.dim] = byDim[c.dim] || []).push(c);
    const dims = Object.entries(byDim);
    if (!dims.length) return <div style={{ ...smallText, paddingLeft: 8 }}>No situation with 20+ trades yet.</div>;
    return dims.map(([dim, list]) => (
      <div key={dim} style={{ padding: '4px 0 2px 8px' }}>
        <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase', color: MC.muted }}>{DIM_LABEL[dim] || dim}</div>
        {list.slice().sort((a, b) => b.net - a.net).map((c) => (
          <div key={`${dim}-${c.value}`} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 12.5, padding: '1px 0', ...numStyle }}>
            <span style={{ color: MC.text }}>
              {VALUE_LABEL[c.value] || String(c.value).replace(/_/g, ' ').toLowerCase()}
              <Badge v={c.verdict} />
              <span style={{ color: MC.muted, fontSize: 11.5, marginLeft: 4 }}>{c.n} tr · {money(c.perTrade)}/tr · win {Math.round(c.winPct)}%</span>
            </span>
            <span style={{ color: col(c.net) }}>{money(c.net)}</span>
          </div>
        ))}
      </div>
    ));
  };

  return (
    <div style={cardBox}>
      <CardHead title="Setups by situation" />
      <div style={{ ...smallText, fontSize: 11.5, marginBottom: 4 }}>
        Every fire, realistic fills, {win} · updated {String(ss.generatedAt || '').slice(0, 10)} (weekly) · open a family for its situations
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, margin: '4px 0 8px' }}>
        {[['unit', 'Families'], ['setup', 'Setups']].map(([v, l]) => <button key={v} type="button" style={pill(view === v)} onClick={() => setView(v)}>{l}</button>)}
        <span style={{ width: 8 }} />
        {[['all', 'All'], ['RTH', 'RTH'], ['GLX', 'Globex']].map(([v, l]) => <button key={v} type="button" style={pill(sess === v)} onClick={() => setSess(v)}>{l}</button>)}
        <span style={{ width: 8 }} />
        {[['net', 'Sort $'], ['per', '$/trade'], ['steady', 'Steady first'], ['risk', 'Lowest risk']].map(([v, l]) => <button key={v} type="button" style={pill(sort === v)} onClick={() => setSort(v)}>{l}</button>)}
      </div>
      {rows.length === 0 ? (
        <div style={smallText}>No setups with 20+ trades for this filter.</div>
      ) : rows.map((r) => (view === 'unit' ? (
        <details key={r.unit} style={{ padding: '5px 0', borderTop: '1px solid rgba(148,163,184,0.1)' }}>
          <summary style={{ listStyle: 'none', cursor: 'pointer' }}><Row r={r} isUnit /></summary>
          {cellsFor(r.unit)}
        </details>
      ) : (
        <div key={`${r.setup}-${r.sess}`} style={{ padding: '5px 0', borderTop: '1px solid rgba(148,163,184,0.1)' }}><Row r={r} isUnit={false} /></div>
      )))}
      <div style={{ ...smallText, fontSize: 11, marginTop: 8 }}>{ss.note || ''}</div>
    </div>
  );
}
