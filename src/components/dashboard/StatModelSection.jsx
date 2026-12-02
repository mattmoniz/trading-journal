import React, { useMemo, useState } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, Legend, CartesianGrid, ReferenceLine } from 'recharts';
import { MC, cardBox, smallText, CardHead } from './MonitorPrimitives.jsx';

// Statistical Edge Model (register row 226, docs/STAT_MODEL_ENGINE_PREREG_20261130.md): 10-year out-of-sample walk-forward.
// Data: learning_monitor.json `statModel`, written by scripts/stat_model/results_page.py (same card as quick-check.html statModelBox).
const VIEWS = [['R', 'Net R'], ['USD', 'Dollars'], ['B0', 'Since Jul vs B0'], ['V2', 'v2 Globex'], ['CMP', 'Compare models']];
// Compare view (user 2026-12-01: a chart with all the models, each toggled on / off): board.compare from results_page.compare_block (same as quick-check.html).
const CMP_COLORS = ['#38bdf8', '#22c55e', '#a78bfa', '#f59e0b', '#f87171', '#e2e8f0', '#14b8a6', '#eab308', '#ec4899', '#84cc16', '#fb923c', '#60a5fa', '#c084fc', '#2dd4bf', '#fda4af'];
const fUsd = v => (v < 0 ? '-$' : '$') + Math.abs(Math.round(v || 0)).toLocaleString();
const fR = v => `${v >= 0 ? '+' : ''}${Number(v || 0).toFixed(1)} R`;

function verdict(g, s) {
  const a = g?.discovery?.[s] || {}, b = g?.seen?.[s] || {};
  if (a.PASS !== true) return a.PASS === false ? 'not passed' : 'n/a';
  return 'passed' + (b.SEEN_CONFIRMS === true ? ', 2023-26 confirms' : b.SEEN_CONFIRMS === false ? ', 2023-26 does not confirm' : '');
}

function v2Rows(m) {
  const v2 = m.v2 || {}, es = (v2.es || {}).weekly || [], nq = (v2.nq || {}).weekly || [];
  const dates = [...new Set(es.map(r => r.date).concat(nq.map(r => r.date)))].sort();
  const a = {};
  return dates.map(date => {
    const e = es.find(x => x.date === date), q = nq.find(x => x.date === date);
    if (e) { a.esR = e.cumR; a.esRand = e.cumRandom; }
    if (q) { a.nqR = q.cumR; a.nqRand = q.cumRandom; }
    return { date, ...a };
  });
}

function v2Line(x, name) {
  if (!x || !x.trades) return null;
  const sg = v => `${v >= 0 ? '+' : ''}${v.toFixed(3)}`;
  const pf = v => (v == null ? '' : ` (p ${v < 0.001 ? '<0.001' : v.toFixed(3)})`);
  return <div style={smallText}><b>{name}:</b> {x.trades} trades, ranking skill IC {x.ic.toFixed(3)}{x.ic_cells === 'hour' ? ' (hour cells)' : ''}{pf(x.p_gateA)}, beats random timing by {sg(x.gain_vs_random)} R{pf(x.p_gateB)}; net {sg(x.mean_R_stress)} R/trade at stress fills, {sg(x.mean_R_realistic)} realistic.</div>;
}

function cmpRows(list, on) {
  const shown = list.filter(x => on.has(x.id) && !x.disabled && (x.weekly || []).length);
  const dates = [...new Set(shown.flatMap(x => x.weekly.map(r => r.date)))].sort();
  const idx = Object.fromEntries(shown.map(x => [x.id, new Map(x.weekly.map(r => [r.date, r.cumUsd]))]));
  const cur = {};
  return dates.map(date => {
    const r = { date };
    shown.forEach(x => {
      if (idx[x.id].has(date)) cur[x.id] = idx[x.id].get(date);
      r[x.id] = date >= x.weekly[0].date && date <= x.weekly[x.weekly.length - 1].date ? cur[x.id] : null;
    });
    return r;
  });
}

function b0Rows(m) {
  const b0 = m.b0 || [];
  if (!b0.length) return [];
  const start = b0[0].date;
  const before = (m.weekly || []).filter(r => r.date < start);
  const base = before.length ? before[before.length - 1].cumUsd : 0;
  const wk = (m.weekly || []).filter(r => r.date >= start);
  const dates = [...new Set(b0.map(r => r.date).concat(wk.map(r => r.date)))].sort();
  let lb = null, lmv = null;
  return dates.map(date => {
    const a = b0.find(x => x.date === date); if (a) lb = a.cumUsd;
    const w = wk.find(x => x.date === date); if (w) lmv = w.cumUsd - base;
    return { date, b0: lb, model: lmv };
  });
}

export default function StatModelSection({ board }) {
  const [view, setView] = useState('R');
  const [cmpOn, setCmpOn] = useState(() => new Set(['v1', 'v2_es', 'v2_nq']));
  const toggleCmp = id => setCmpOn(prev => { const n = new Set(prev); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const title = 'Statistical Edge Model (10-year walk-forward)';
  const rowsB0 = useMemo(() => (board && board.state === 'OK' ? b0Rows(board) : []), [board]);
  const rowsV2 = useMemo(() => (board && board.state === 'OK' ? v2Rows(board) : []), [board]);
  const cmpList = useMemo(() => (board && board.compare) || [], [board]);
  const rowsCmp = useMemo(() => cmpRows(cmpList, cmpOn), [cmpList, cmpOn]);
  if (!board || board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="research" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>{!board ? 'Not run yet: the 10-year build is in progress.' : (board.note || board.state)}</div>
      </div>
    );
  }
  const t = board.totals || {}, l9 = board.last90 || {};
  const cmpColor = Object.fromEntries(cmpList.map((x, i) => [x.id, CMP_COLORS[i % CMP_COLORS.length]]));
  const lines = view === 'CMP'
    ? cmpList.filter(x => cmpOn.has(x.id) && !x.disabled && (x.weekly || []).length).map(x => ({ k: x.id, c: cmpColor[x.id], n: x.name }))
    : view === 'V2'
    ? [{ k: 'nqR', c: '#38bdf8', n: 'NQ v2 (description, not a test)' }, { k: 'nqRand', c: '#38bdf8', n: 'NQ random timing', d: '4 3', w: 1.2 },
       { k: 'esR', c: '#22c55e', n: 'ES v2 (the skill test)' }, { k: 'esRand', c: '#22c55e', n: 'ES random timing', d: '4 3', w: 1.2 }]
    : view === 'B0'
    ? [{ k: 'model', c: '#38bdf8', n: "Stat model ($, today's size)" }, { k: 'b0', c: '#f59e0b', n: 'B0 = what Sim1 trades ($)' }]
    : view === 'USD'
      ? [{ k: 'cumUsd', c: '#38bdf8', n: "Model, $ at today's size (1 MNQ)" }]
      : [{ k: 'cumR', c: '#38bdf8', n: 'Model (net R)' }, { k: 'cumRth', c: '#22c55e', n: 'RTH', w: 1.2 }, { k: 'cumGlobex', c: '#a78bfa', n: 'Globex', w: 1.2 },
         { k: 'cumRandom', c: '#94a3b8', n: 'Random time, same direction', d: '4 3', w: 1.2 }, { k: 'cumPlacebo', c: '#f87171', n: 'Same trades flipped', d: '2 3', w: 1.2 }];
  const data = view === 'CMP' ? rowsCmp : view === 'V2' ? rowsV2 : view === 'B0' ? rowsB0 : board.weekly || [];
  const fmtUsd = v => (v == null ? '' : `${v < 0 ? '-$' : '+$'}${Math.abs(Number(v)).toFixed(2)}`);
  return (
    <div style={cardBox}>
      <CardHead title={title} badge={board.dry ? 'DRY' : 'research'} badgeColor={MC.blue} />
      <div style={smallText}><b>RTH:</b> {verdict(board.gates, 'RTH')} &nbsp; <b>Globex:</b> {verdict(board.gates, 'GLOBEX')}</div>
      <div style={smallText}>
        {t.trades} trades out of sample (2018 to now), {fR(t.R)} = {fUsd(t.usd)} at today's size; win rate {Math.round((t.win_rate || 0) * 100)}%.
        Last 90 days: {l9.trades} trades, {fUsd(l9.usd)}.
      </div>
      <div style={{ display: 'flex', gap: 6, margin: '8px 0' }}>
        {VIEWS.map(([k, lbl]) => (
          <button key={k} type="button" onClick={() => setView(k)}
            style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid #334155', fontSize: 12.5, cursor: 'pointer',
                     background: view === k ? '#1e3a5f' : 'transparent', color: view === k ? '#e2e8f0' : '#94a3b8' }}>{lbl}</button>
        ))}
      </div>
      {view === 'V2' && (
        <div style={{ marginBottom: 6 }}>
          {board.v2?.forward && (
            <div style={smallText}><b>NQ forward shadow (no orders) since {board.v2.forward.forward_start}:</b> {board.v2.forward.sessions} sessions, {board.v2.forward.trades} trades
              {board.v2.forward.trades ? `, mean ${board.v2.forward.mean_R_STRESS >= 0 ? '+' : ''}${board.v2.forward.mean_R_STRESS.toFixed(3)} R (stress fills)` : ''}
              {board.v2.forward.kill ? ' — KILL RULE HIT' : ''}. Read after 2 years; kill at 100 trades if mean &lt; -0.10 R.
              {(board.v2.forward.data_warnings || []).length > 0 && (
                <div style={{ color: '#fbbf24' }}>Data warning: {board.v2.forward.data_warnings.join('; ')}</div>
              )}</div>
          )}
          {v2Line(board.v2?.es, 'ES skill test (passed)')}
          {v2Line(board.v2?.nq, 'NQ description')}
          <div style={{ ...smallText, color: '#94a3b8' }}>{board.v2?.note}</div>
        </div>
      )}
      {view === 'CMP' && cmpList.length === 0 && (
        <div style={{ ...smallText, color: '#94a3b8', margin: '8px 0' }}>No comparison data yet.</div>
      )}
      {view === 'CMP' && cmpList.length > 0 && lines.length === 0 && (
        <div style={{ ...smallText, margin: '8px 0' }}>Every line is switched off: click a model below to show it.</div>
      )}
      <div style={{ width: '100%', height: 260 }}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 6, right: 12, left: 4, bottom: 4 }}>
            <CartesianGrid stroke="#334155" strokeDasharray="2 3" />
            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={d => (view === 'B0' ? String(d).slice(5) : String(d).slice(0, 4))} minTickGap={30} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} width={56} />
            <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', fontSize: 12 }} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <ReferenceLine y={0} stroke="#94a3b8" />
            {lines.map(l => <Line key={l.k} type="monotone" dataKey={l.k} name={l.n} stroke={l.c} dot={false} strokeWidth={l.w || 2} strokeDasharray={l.d} connectNulls />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
      {view === 'CMP' && (
        <div style={{ marginTop: 6 }}>
          <div style={{ ...smallText, color: '#94a3b8' }}>Cumulative dollars of a 1-MNQ trade at stress fills (one unit for every model; R differs by model). History is out of sample but already read; only the forward shadow is new data. Click a model to show or hide its line; grey ones have not been run yet.</div>
          {cmpList.map(x => {
            const dis = !!x.disabled, act = cmpOn.has(x.id) && !dis, c = cmpColor[x.id];
            return (
              <div key={x.id}>
                <button type="button" disabled={dis} title={dis ? x.disabled : ''} onClick={() => toggleCmp(x.id)}
                  style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%', textAlign: 'left', padding: '5px 8px', margin: '3px 0', borderRadius: 6, fontSize: 12.5,
                           cursor: dis ? 'not-allowed' : 'pointer', border: `1px solid ${act ? c : '#334155'}`, background: act ? '#1e293b' : 'transparent', color: dis ? '#64748b' : '#e2e8f0' }}>
                  <span style={{ width: 10, height: 10, borderRadius: 2, flex: 'none', background: dis ? '#475569' : act ? c : 'transparent', border: `1px solid ${dis ? '#475569' : c}` }} />
                  <span style={{ flex: 1 }}><b>{x.name}</b>{' '}
                    <span style={{ color: '#94a3b8' }}>{dis ? `(${x.disabled})` : `${x.n} trades, ${fmtUsd(x.meanUsd)}/trade`}</span></span>
                  <span style={{ color: '#94a3b8', fontSize: 11.5 }}>{x.status}</span>
                </button>
                {act && x.note && (
                  <div className="stm-cmp-note" data-id={x.id} style={{ fontSize: 11.5, lineHeight: 1.35, color: '#94a3b8', padding: '1px 8px 4px 24px', whiteSpace: 'normal', overflowWrap: 'anywhere' }}>{x.note}</div>
                )}
              </div>
            );
          })}
        </div>
      )}
      <div style={{ overflowX: 'auto', marginTop: 8 }}>
        <table style={{ width: '100%', fontSize: 12.5, borderCollapse: 'collapse', color: '#e2e8f0' }}>
          <thead><tr style={{ color: '#94a3b8', textAlign: 'right' }}>
            <th style={{ textAlign: 'left' }}>Year</th><th style={{ textAlign: 'left' }}>Window</th><th>Trades</th><th>Net R</th><th>$ today</th><th>RTH</th><th>Globex</th>
          </tr></thead>
          <tbody>
            {(board.yearly || []).map(y => (
              <tr key={y.year} style={{ textAlign: 'right', borderTop: '1px solid #1e293b' }}>
                <td style={{ textAlign: 'left' }}>{y.year}</td>
                <td style={{ textAlign: 'left', color: '#94a3b8' }}>{y.phase === 'seen' ? '2023-26 check' : 'walk-forward'}</td>
                <td>{y.trades}</td><td style={{ color: y.R >= 0 ? MC.green : MC.red }}>{fR(y.R)}</td><td>{fUsd(y.usd)}</td><td>{fR(y.R_rth)}</td><td>{fR(y.R_globex)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(board.next || []).length > 0 && (
        <div style={{ ...smallText, marginTop: 6 }}><b>Next:</b>
          <ul style={{ margin: '2px 0 0 16px', padding: 0 }}>{board.next.map(x => <li key={x}>{x}</li>)}</ul>
        </div>
      )}
      <div style={{ ...smallText, color: '#94a3b8', marginTop: 6 }}>
        Every trade is out of sample: each year is predicted by trees trained only on earlier years (2016-17 training only). Size 1 MNQ,
        STRESS fills on ticks, one position at a time, no daily stop. {board.costNote} {board.forwardNote}
        What it leans on most: {(board.topFeatures || []).slice(0, 8).map(x => x[0]).join(', ')}.
      </div>
    </div>
  );
}
