import React, { useEffect, useMemo, useState, useCallback, useRef } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, Legend, CartesianGrid, ReferenceLine } from 'recharts';
import { API_URL } from '../constants/api.js';
import { MC, cardBox, subBox, smallText, CardHead, SectionBand, ProgressBar, DetailsToggle, numStyle } from '../components/dashboard/MonitorPrimitives.jsx';
import DayContextSection from '../components/dashboard/DayContextSection.jsx';
import NextSteps from '../components/dashboard/NextSteps.jsx';
import ArgonShadowSection from '../components/dashboard/ArgonShadowSection.jsx';
import VacuumLiveSection from '../components/dashboard/VacuumLiveSection.jsx';
import ExecLedgerSection from '../components/dashboard/ExecLedgerSection.jsx';
import VirtualEvalSection from '../components/dashboard/VirtualEvalSection.jsx';
import SimForwardTestSection from '../components/dashboard/SimForwardTestSection.jsx';
import CapitulationShadowSection from '../components/dashboard/CapitulationShadowSection.jsx';
import FireSimBoardSection from '../components/dashboard/FireSimBoardSection.jsx';
import ModelHistorySection from '../components/dashboard/ModelHistorySection.jsx';
import MsmH60WatchSection from '../components/dashboard/MsmH60WatchSection.jsx';
import LevelConfluenceSection from '../components/dashboard/LevelConfluenceSection.jsx';
import OvnArmsSection from '../components/dashboard/OvnArmsSection.jsx';
import TellContextSection from '../components/dashboard/TellContextSection.jsx';
import TellShadowSection from '../components/dashboard/TellShadowSection.jsx';
import JobHealthSection from '../components/dashboard/JobHealthSection.jsx';
import ResearchBoardSection from '../components/dashboard/ResearchBoardSection.jsx';
import HealthStrip from '../components/dashboard/HealthStrip.jsx';

// Learning Monitor (2026-11-03, compacted 2026-11-18 job 36b, dormant group removed job 37).
// Read-only. All P&L is MODEL P&L from bars unless labelled broker.
const C = { blue: MC.blue, purple: MC.purple, green: MC.green, red: MC.red, amber: MC.amber, muted: MC.muted, grid: MC.grid };
const money = (v, d = 0) => (v == null ? '--' : `${v < 0 ? '-' : '+'}$${Math.abs(v).toFixed(d)}`);

function Card({ title, status, children, note, next, badge, badgeColor }) {
  const steps = (next || []).filter(([, n]) => n);
  return (
    <div style={cardBox}>
      <CardHead title={title} status={status} badge={badge} badgeColor={badgeColor} />
      {children}
      {(note || steps.length > 0) && (
        <DetailsToggle label="Details & next step">
          {note && <div style={smallText}>{note}</div>}
          {steps.map(([label, n]) => <NextSteps key={label} n={n} label={steps.length > 1 ? label : null} />)}
        </DetailsToggle>
      )}
    </div>
  );
}

const tip = { contentStyle: { background: '#0f172a', border: '1px solid #334155', fontSize: 12 }, labelStyle: { color: '#e2e8f0' } };
const axis = { stroke: C.muted, tick: { fontSize: 11, fill: C.muted } };
const SHADOW_CARD_IDS = ['vl-box', 'cs-box', 'lc-box', 'tc-box'];

function mergeCum(series, arms, key) {
  const dates = [...new Set(arms.flatMap((a) => (series[a] || []).map((d) => d.date)))].sort(); const last = {};
  return dates.map((date) => { const row = { date }; arms.forEach((a) => { const hit = (series[a] || []).find((d) => d.date === date); if (hit) last[a] = hit[key]; row[a] = last[a] ?? 0; }); return row; });
}

export default function LearningMonitorView() {
  const [data, setData] = useState(null); const [ms, setMs] = useState(null); const [err, setErr] = useState(null); const [msErr, setMsErr] = useState(null); const [hc, setHc] = useState(true);
  const [filter, setFilter] = useState('all');   // in-memory only, 'all' on every load (cv-049)
  const shadowRef = useRef(null);

  const load = useCallback(() => {
    setErr(null); setMsErr(null);
    fetch(`/learning_monitor.json?t=${Date.now()}`, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(`learning_monitor.json ${r.status}`); return r.json(); }).then(setData).catch((e) => setErr(e.message));
    fetch(`${API_URL}/setups/monitor-summary`, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(`monitor-summary ${r.status}`); return r.json(); }).then(setMs).catch((e) => setMsErr(e.message));
  }, []);
  useEffect(() => { load(); }, [load]);

  const key = hc ? 'cumHaircut' : 'cum';
  const tellRows = useMemo(() => (data ? mergeCum(data.series || {}, ['AMT_TELL_STAGE2'], key) : []), [data, key]);
  const keep = useMemo(() => new Set((data?.researchBoard?.items || []).filter((i) => i.card && i.color === filter).map((i) => i.card)), [data, filter]);

  useEffect(() => {
    if (filter !== 'all' && shadowRef.current && SHADOW_CARD_IDS.some((id) => keep.has(id))) {
      shadowRef.current.open = true;
    }
  }, [filter, keep]);

  const goCard = (id) => {
    setFilter('all');
    setTimeout(() => {
      const el = document.getElementById(id);
      if (!el) return;
      let p = el.parentElement;
      while (p) {
        if (p.tagName === 'DETAILS') p.open = true;
        p = p.parentElement;
      }
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 50);
  };

  const show = (id, node) => <div id={id || undefined} style={filter === 'all' || keep.has(id) ? undefined : { display: 'none' }}>{node}</div>;
  if (err) return <div style={{ padding: 24, color: C.red }}>Learning Monitor data is missing: {err}. Run <code>node scripts/learning_monitor_build.mjs</code>.</div>;
  if (!data) return <div style={{ padding: 40, color: 'var(--text-muted)' }}>Loading…</div>;

  const age = Math.round((Date.now() - new Date(data.generatedAt).getTime()) / 3600000);
  const tellFw = ms?.forwardTests?.tell; const fcFw = ms?.forwardTests?.forecast; const rgFw = ms?.forwardTests?.regime;
  const latestDelay = (data.delay || []).slice(-1)[0];
  const delayBadgeColor = !latestDelay ? C.muted : latestDelay.median <= 15 ? C.green : latestDelay.median <= 90 ? C.amber : C.red;

  return (
    <div style={{ padding: '16px 20px 32px', maxWidth: 1200, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <h2 style={{ margin: 0, fontSize: 21, fontWeight: 700, color: MC.text, letterSpacing: '-0.02em' }}>Learning Monitor</h2>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <label style={{ fontSize: 12.5, color: MC.light, display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
            <input type="checkbox" checked={hc} onChange={(e) => setHc(e.target.checked)} />
            after ${data.haircutUsd}/tr slippage
          </label>
          <button
            type="button"
            onClick={load}
            style={{ fontSize: 12.5, fontWeight: 600, padding: '5px 12px', borderRadius: 8, border: '1px solid rgba(148, 163, 184, 0.35)', background: 'rgba(26, 31, 58, 0.8)', color: MC.text, cursor: 'pointer' }}
          >
            Refresh
          </button>
        </div>
      </div>
      <div style={{ fontSize: 12, color: MC.muted, margin: '4px 0 8px' }}>
        Built {age < 1 ? '<1h' : `${age}h`} ago (nightly) · Model P&amp;L unless labelled broker · Window {(data.scoreboardStart || '').slice(0, 10)}+
        {msErr && <span style={{ color: C.red }}> · Live summary error: {msErr}</span>}
      </div>

      <HealthStrip jobHealth={ms?.jobHealth} dataGeneratedAt={data.generatedAt} msErr={msErr} />
      <ResearchBoardSection board={data.researchBoard} filter={filter} setFilter={setFilter} onGo={goCard} />

      <SectionBand title="Now" sub="running and counting toward a read" accent={C.blue} />
      {show('sft-box', <SimForwardTestSection board={data.simForwardTest} />)}
      {show('fs-box', <FireSimBoardSection board={data.fireSimBoard} />)}
      {show('mh-box', <ModelHistorySection board={data.modelHistory} />)}
      {show('h60-box', <MsmH60WatchSection board={data.msmH60Watch} />)}
      {show('ve-box', <VirtualEvalSection board={data.virtualEval} />)}
      {show('lm-bots', (
        <Card
          next={[['AMT tell Stage 2', ms?.nextSteps?.tell], ['Forecast service', ms?.nextSteps?.forecast], ['Regime gauge', ms?.nextSteps?.regime]]}
          title="AMT tell Stage 2 & forecast"
          status={tellFw && fcFw ? `${tellFw.trades}/${tellFw.floor} tr · ${fcFw.days}/${fcFw.daysNeeded}d` : undefined}
          badge="Sim orders · running"
          badgeColor={C.green}
          note="AMT tell Stage 2 is trading Sim1 (rules frozen until 150 trades); the forecast service and regime gauge count toward their pre-registered reads."
        >
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 6, marginBottom: 8 }}>
            <div style={{ ...subBox, padding: '6px 10px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, fontWeight: 600, marginBottom: 4, ...numStyle }}>
                <span style={{ color: C.green }}>AMT tell Stage 2</span>
                <span>{tellFw ? `${tellFw.trades}/${tellFw.floor}` : '…'}</span>
              </div>
              {tellFw && <ProgressBar value={tellFw.trades} max={tellFw.floor || 150} color={C.green} height={4} />}
              <div style={{ fontSize: 11.5, color: C.muted, marginTop: 3, ...numStyle }}>
                {tellFw ? `${tellFw.days}d · ${money(tellFw.pnl, 0)}` : 'loading…'}
              </div>
            </div>
            <div style={{ ...subBox, padding: '6px 10px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, fontWeight: 600, marginBottom: 4, ...numStyle }}>
                <span style={{ color: MC.text }}>Forecast service</span>
                <span>{fcFw ? `${fcFw.days}/${fcFw.daysNeeded}d` : '…'}</span>
              </div>
              {fcFw && <ProgressBar value={fcFw.days} max={fcFw.daysNeeded || 40} height={4} />}
              <div style={{ fontSize: 11.5, color: C.muted, marginTop: 3, ...numStyle }}>
                {fcFw ? `${fcFw.points} pts logged` : 'loading…'}
              </div>
            </div>
            <div style={{ ...subBox, padding: '6px 10px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, fontWeight: 600, marginBottom: 4, ...numStyle }}>
                <span style={{ color: MC.text }}>Regime gauge</span>
                <span>{rgFw ? `${rgFw.realized}/${rgFw.needed}` : '…'}</span>
              </div>
              {rgFw && <ProgressBar value={rgFw.realized} max={rgFw.needed || 30} height={4} />}
              <div style={{ fontSize: 11.5, color: C.muted, marginTop: 3, ...numStyle }}>
                {rgFw ? `${rgFw.outlooks ?? 0} outlooks` : 'loading…'}
              </div>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={95}>
            <LineChart data={tellRows}>
              <CartesianGrid stroke={C.grid} strokeDasharray="3 3" />
              <XAxis dataKey="date" {...axis} />
              <YAxis {...axis} width={44} />
              <Tooltip {...tip} formatter={(v) => money(v)} />
              <ReferenceLine y={0} stroke={C.muted} />
              <Line type="linear" dataKey="AMT_TELL_STAGE2" name="Tell cumulative" stroke={C.green} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </Card>
      ))}

      <SectionBand title="Live execution" sub="fills, slippage, order delay & jobs" accent={C.green} />
      {show(null, <ExecLedgerSection board={data.execLedger} />)}
      {show(null, (
        <Card
          next={[['Delay', ms?.nextSteps?.delay]]}
          title="Signal-to-order delay"
          status={latestDelay ? `Med ${latestDelay.median}s · p90 ${latestDelay.p90}s` : undefined}
          badge="Target 15 s"
          badgeColor={delayBadgeColor}
          note="Median and 90th percentile seconds from signal to order (market entries). Realistic assumption 15 s, stress 90 s (docs/FILL_MODEL_SCOPE_20261103.md). Delay costs ~2.9 pt drift at 15 s in RTH, ~5.8 at 60 s."
        >
          <ResponsiveContainer width="100%" height={165}>
            <LineChart data={data.delay}>
              <CartesianGrid stroke={C.grid} strokeDasharray="3 3" />
              <XAxis dataKey="date" {...axis} />
              <YAxis {...axis} width={36} />
              <Tooltip {...tip} />
              <Legend />
              <ReferenceLine y={15} stroke={C.green} strokeDasharray="4 4" label={{ value: '15s', fill: C.green, fontSize: 11 }} />
              <ReferenceLine y={90} stroke={C.red} strokeDasharray="4 4" label={{ value: '90s', fill: C.red, fontSize: 11 }} />
              <Line type="linear" dataKey="median" name="Median s" stroke={C.blue} strokeWidth={2} />
              <Line type="linear" dataKey="p90" name="p90 s" stroke={C.amber} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </Card>
      ))}
      {show(null, <JobHealthSection board={ms?.jobHealth} />)}

      <details ref={shadowRef} style={{ ...cardBox, borderLeft: `3px solid ${C.purple}` }}>
        <summary style={{ cursor: 'pointer', fontSize: 15, fontWeight: 700, color: MC.text, listStylePosition: 'inside' }}>
          Shadow logs <span style={{ fontSize: 12.5, fontWeight: 400, color: C.muted, marginLeft: 6 }}>8 monitors counting toward reads</span>
        </summary>
        <div style={{ marginTop: 12 }}>
          {show('vl-box', <VacuumLiveSection board={data.vacuumLive} />)}
          {show(null, <ArgonShadowSection board={data.argonShadow} />)}
          {show('cs-box', <CapitulationShadowSection board={data.capitulationShadow} />)}
          {show('lc-box', <LevelConfluenceSection board={data.levelConfluence} />)}
          {show('tc-box', <TellContextSection board={ms?.tellContext} next={ms?.nextSteps?.tellContext} />)}
          {show(null, <TellShadowSection board={ms?.tellContext} next={ms?.nextSteps?.tellShadow} />)}
          {show(null, <DayContextSection board={ms?.dayContext} next={ms?.nextSteps?.dayContext} />)}
          {show(null, <OvnArmsSection board={ms?.ovnArms} />)}
        </div>
      </details>
    </div>
  );
}
