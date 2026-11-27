import React, { useEffect, useMemo, useState, useCallback, useRef } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, Legend, CartesianGrid, ReferenceLine } from 'recharts';
import { API_URL } from '../constants/api.js';
import { MC, cardBox, subBox, smallText, CardHead, SectionBand, ProgressBar, DetailsToggle, Pill, numStyle } from '../components/dashboard/MonitorPrimitives.jsx';
import DayContextSection from '../components/dashboard/DayContextSection.jsx';
import NextSteps from '../components/dashboard/NextSteps.jsx';
import ArgonShadowSection from '../components/dashboard/ArgonShadowSection.jsx';
import VacuumLiveSection from '../components/dashboard/VacuumLiveSection.jsx';
import ExecLedgerSection from '../components/dashboard/ExecLedgerSection.jsx';
import VirtualEvalSection from '../components/dashboard/VirtualEvalSection.jsx';
import SimForwardTestSection from '../components/dashboard/SimForwardTestSection.jsx';
import CapitulationShadowSection from '../components/dashboard/CapitulationShadowSection.jsx';
import FireSimBoardSection from '../components/dashboard/FireSimBoardSection.jsx';
import ModelRShadowSection from '../components/dashboard/ModelRShadowSection.jsx';
import VxRegimeTagsSection from '../components/dashboard/VxRegimeTagsSection.jsx';
import ModelHistorySection from '../components/dashboard/ModelHistorySection.jsx';
import MsmH60WatchSection from '../components/dashboard/MsmH60WatchSection.jsx';
import LevelConfluenceSection from '../components/dashboard/LevelConfluenceSection.jsx';
import OvnArmsSection from '../components/dashboard/OvnArmsSection.jsx';
import TellContextSection from '../components/dashboard/TellContextSection.jsx';
import TellShadowSection from '../components/dashboard/TellShadowSection.jsx';
import JobHealthSection from '../components/dashboard/JobHealthSection.jsx';
import ResearchBoardSection from '../components/dashboard/ResearchBoardSection.jsx';
import HealthStrip from '../components/dashboard/HealthStrip.jsx';
import DayOutlookLine from '../components/dashboard/DayOutlookLine.jsx';
import OnOffShadowSection from '../components/dashboard/OnOffShadowSection.jsx';
import UnifiedAccountSection from '../components/dashboard/UnifiedAccountSection.jsx';
import SetupSituationsPanel from '../components/dashboard/SetupSituationsPanel.jsx';
import ModelLineupSection from '../components/dashboard/ModelLineupSection.jsx';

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
const SHADOW_CARD_IDS = ['fs-box', 'mr-box', 'vx-box', 'mh-box', 'h60-box', 'av-box', 'cs-box', 'lc-box', 'tc-box', 'tw-box', 'dc-box', 'oa-box'];
const EXEC_CARD_IDS = ['el-box', 'lm-delay', 'jh-box'];

function mergeCum(series, arms, key) {
  const dates = [...new Set(arms.flatMap((a) => (series[a] || []).map((d) => d.date)))].sort(); const last = {};
  return dates.map((date) => { const row = { date }; arms.forEach((a) => { const hit = (series[a] || []).find((d) => d.date === date); if (hit) last[a] = hit[key]; row[a] = last[a] ?? 0; }); return row; });
}

function buildPulseRows(data, ms) {
  const fs = data.fireSimBoard;
  const mr = data.modelRShadow;
  const vx = data.vxRegimeTags;
  const mh = data.modelHistory;
  const h60 = data.msmH60Watch;
  const av = data.argonShadow;
  const cs = data.capitulationShadow;
  const lc = data.levelConfluence;
  const tc = ms?.tellContext;
  const dc = ms?.dayContext;
  const oa = ms?.ovnArms;

  const fsSimN = fs?.counts?.clean_simulable ?? fs?.counts?.clean_unmasked ?? 0;
  const fsBand = fs?.headlineBand || 'STRESS (LIVE missing)';
  const fsSummary = !fs ? 'not built yet' : fs.state !== 'OK' ? (fs.error || fs.state) : (fs.marketMechanics ? `MM ${fs.marketMechanics.n_fires} fires · ${fsBand} ${money(fs.marketMechanics.grandMean, 2)}` : `${fsSimN} fires · ${fsBand} ${money(fs.grandMean, 2)}`);

  const avDm = av?.daemon;
  const avAge = av?.generatedAt ? Math.max(0, Math.round((Date.now() - Date.parse(av.generatedAt)) / 1000)) : 0;
  const avHb = avDm && avDm.heartbeatAgeSec != null ? avDm.heartbeatAgeSec + avAge : null;
  const avLive = avDm && avHb != null && avHb < 180 && avDm.state === 'LIVE';
  const avCol = !av || av.state !== 'OK' ? C.amber : (avLive ? C.green : (avHb != null && avHb < 900 ? C.amber : C.red));

  const lcTags = (lc?.setups || []).reduce((a, s) => a + (s.n || 0), 0);
  const mrS = mr?.summary || {};
  const mrSummary = !mr || mr.state === 'NO_DATA'
    ? 'not started'
    : mr.state !== 'OK'
      ? (mr.error || mr.state)
      : `${mrS.fires ?? 0} fires · ${mrS.varVetoTotal ?? 0} veto · ${mrS.halts ?? 0} halts`;
  const vxTotal = vx?.total ?? 0;
  const vxUnkPct = vxTotal > 0 ? Math.round((100 * (vx?.unknownCount || 0)) / vxTotal) : 0;
  const vxSummary = !vx || vx.state === 'NO_DATA'
    ? 'not started'
    : vx.state !== 'OK'
      ? (vx.error || vx.state)
      : `${vxTotal} tagged · ${vxUnkPct}% UNKNOWN`;

  return [
    {
      id: 'fs-box',
      name: 'All-Setups Scoreboard',
      summary: fsSummary,
      badge: !fs || fs.state !== 'OK' ? 'Pending' : 'Watch only',
      color: !fs || fs.state !== 'OK' ? C.amber : C.purple,
    },
    {
      id: 'mr-box',
      name: 'Position Size & Halts (shadow)',
      summary: mrSummary,
      badge: !mr || mr.state !== 'OK' ? 'Not started' : 'Counts only',
      color: !mr || mr.state !== 'OK' ? C.amber : ((mrS.breaches || 0) > 0 || mrS.haltedFinal ? C.red : C.purple),
    },
    {
      id: 'vx-box',
      name: 'VX Calm/Stress Tags',
      summary: vxSummary,
      badge: !vx || vx.state !== 'OK' ? 'Not started' : 'Counts only',
      color: !vx || vx.state !== 'OK' ? C.amber : MC.teal,
    },
    {
      id: 'mh-box',
      name: 'Past Model Tests',
      summary: !mh ? 'not built yet' : (mh.state && mh.state !== 'OK' ? (mh.error || mh.state) : `${(mh.charts || []).length} read tests`),
      badge: !mh || (mh.state && mh.state !== 'OK') ? 'Pending' : 'Read history',
      color: C.amber,
    },
    {
      id: 'h60-box',
      name: '60-minute model',
      summary: !h60 ? 'not built yet' : (h60.state === 'OK' ? `${h60.sessions}d · ${h60.fires} fires (${h60.long}▲ / ${h60.short}▼)` : 'UNPROVEN · awaiting close'),
      badge: 'P&L sealed',
      color: C.amber,
    },
    {
      id: 'av-box',
      name: 'Argon vacuum pullback',
      summary: !av ? 'no shadow data yet' : (av.state !== 'OK' ? (av.error || av.state) : `Setup ${av.forward?.cand?.n || 0} (${av.forward?.cand?.days || 0}d) · Ctrl ${av.forward?.ffc?.n || 0}`),
      badge: !av || av.state !== 'OK' ? 'Pending' : (avDm ? avDm.state : 'NO HEARTBEAT'),
      color: avCol,
    },
    {
      id: 'cs-box',
      name: 'Capitulation exit overlay',
      summary: !cs ? 'no overlay data yet' : (cs.state !== 'OK' ? (cs.error || cs.state) : `${cs.totals?.sig || 0} signalled of ${cs.totals?.fwd || 0} fwd`),
      badge: !cs || cs.state !== 'OK' ? 'Pending' : 'Shadow',
      color: !cs || cs.state !== 'OK' ? C.amber : C.green,
    },
    {
      id: 'lc-box',
      name: 'Level confluence tags',
      summary: !lc ? 'no confluence data yet' : (lc.state !== 'OK' ? (lc.error || lc.state) : `${lcTags} tagged (floor ${lc.floor})`),
      badge: !lc || lc.state !== 'OK' ? 'Pending' : 'Tag logger',
      color: !lc || lc.state !== 'OK' ? C.amber : C.purple,
    },
    {
      id: 'tc-box',
      name: 'Tell context',
      summary: !tc ? 'awaiting summary' : (tc.state !== 'OK' ? (tc.error || tc.state) : `${tc.span?.rows || 0} fires · ${tc.span?.days || 0}d`),
      badge: !tc || tc.state !== 'OK' ? 'Pending' : (tc.reader?.childAlive ? 'Reader running' : 'Shadow'),
      color: !tc || tc.state !== 'OK' ? C.amber : (tc.reader?.problem ? C.amber : (tc.reader?.childAlive ? C.green : C.muted)),
    },
    {
      id: 'tw-box',
      name: 'Watcher & shadow books',
      summary: !tc || tc.state !== 'OK' || !tc.shadow ? 'not reported' : `${tc.watcher?.current || 'no data yet'} · ${tc.shadow.control?.fires || 0} fires`,
      badge: 'Shadow books',
      color: !tc || tc.state !== 'OK' || !tc.shadow ? C.muted : C.purple,
    },
    {
      id: 'dc-box',
      name: 'Day context',
      summary: !dc ? 'awaiting summary' : (dc.state !== 'OK' ? (dc.error || dc.state) : `ADR ${dc.adr != null ? Math.round(Number(dc.adr)) : 'n/a'} pts · ${dc.unfilledTotal ?? 0} unfilled`),
      badge: !dc || dc.state !== 'OK' ? 'Pending' : (dc.stale ? 'STALE' : (dc.price != null ? Number(dc.price).toFixed(2) : 'OK')),
      color: !dc || dc.state !== 'OK' || dc.stale ? C.amber : C.blue,
    },
    {
      id: 'oa-box',
      name: 'Overnight order-flow race',
      summary: !oa ? 'awaiting summary' : (oa.state !== 'OK' ? (oa.error || oa.state) : `Research ${oa.research?.completeNights || 0}/15 · Live ${oa.live?.completeNights || 0}`),
      badge: !oa || oa.state !== 'OK' ? 'Pending' : 'Shadow race',
      color: !oa || oa.state !== 'OK' ? C.amber : C.purple,
    },
  ];
}

export default function LearningMonitorView() {
  const [data, setData] = useState(null); const [ms, setMs] = useState(null); const [err, setErr] = useState(null); const [msErr, setMsErr] = useState(null); const [hc, setHc] = useState(true);
  const [filter, setFilter] = useState('all');   // in-memory only, 'all' on every load (cv-049)
  const shadowRef = useRef(null);
  const execRef = useRef(null);
  const researchRef = useRef(null);

  const load = useCallback(() => {
    setErr(null); setMsErr(null);
    fetch(`/learning_monitor.json?t=${Date.now()}`, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(`learning_monitor.json ${r.status}`); return r.json(); }).then(setData).catch((e) => setErr(e.message));
    fetch(`${API_URL}/setups/monitor-summary`, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(`monitor-summary ${r.status}`); return r.json(); }).then(setMs).catch((e) => setMsErr(e.message));
  }, []);
  useEffect(() => { load(); }, [load]);

  const key = hc ? 'cumHaircut' : 'cum';
  const tellRows = useMemo(() => (data ? mergeCum(data.series || {}, ['AMT_TELL_STAGE2'], key) : []), [data, key]);
  const keep = useMemo(() => new Set((data?.researchBoard?.items || []).filter((i) => i.card && i.color === filter).map((i) => i.card)), [data, filter]);
  const latestDelay = (data?.delay || []).slice(-1)[0];

  useEffect(() => {
    if (filter !== 'all' && shadowRef.current && SHADOW_CARD_IDS.some((id) => keep.has(id))) {
      shadowRef.current.open = true;
    }
  }, [filter, keep]);

  useEffect(() => {
    const execAlert = (latestDelay?.median > 15 || latestDelay?.p90 > 90 || (ms?.jobHealth?.failing?.length || 0) > 0 || (ms?.jobHealth?.stuck?.length || 0) > 0);
    const filterMatch = filter !== 'all' && EXEC_CARD_IDS.some((id) => keep.has(id));
    if (execRef.current && (execAlert || filterMatch)) {
      execRef.current.open = true;
    }
  }, [latestDelay, ms, filter, keep]);

  useEffect(() => {
    const dueCount = data?.researchBoard?.counts?.due || 0;
    if (researchRef.current && (filter !== 'all' || dueCount > 0)) {
      researchRef.current.open = true;
    }
  }, [filter, data]);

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
  const delayBadgeColor = !latestDelay ? C.muted : latestDelay.median <= 15 ? C.green : latestDelay.median <= 90 ? C.amber : C.red;

  const rbCounts = data.researchBoard?.counts || {};
  const dueCount = rbCounts.due || 0;
  const dueItems = (data.researchBoard?.items || []).filter((x) => x.due);

  const failingN = ms?.jobHealth?.failing?.length || 0;
  const stuckN = ms?.jobHealth?.stuck?.length || 0;
  const jobsBad = failingN + stuckN;
  const execAlert = (latestDelay?.median > 15 || latestDelay?.p90 > 90 || jobsBad > 0);
  const jobsStatusText = !ms?.jobHealth
    ? 'loading'
    : ms.jobHealth.state !== 'OK'
      ? ms.jobHealth.state
      : jobsBad > 0
        ? `${failingN} fail, ${stuckN} stuck`
        : `${ms.jobHealth.jobsTracked ?? 0} ok`;
  const execSummary = `Delay Med ${latestDelay ? `${latestDelay.median}s` : 'n/a'} / p90 ${latestDelay ? `${latestDelay.p90}s` : 'n/a'} · Tell ${data.execLedger?.tell?.n ?? 0} · Pull ${data.execLedger?.vacuum?.n ?? 0} · Jobs ${jobsStatusText}`;
  const pulseRows = buildPulseRows(data, ms);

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

      <DayOutlookLine dayOutlook={ms?.dayOutlook} />
      <div id="ua-box">
        <UnifiedAccountSection
          unified={ms?.learning?.onoffShadow?.unified}
          sim1Switch={ms?.gates?.sim1Switch || ms?.learning?.onoffShadow?.sim1Switch}
          tournament={ms?.learning?.onoffShadow?.tournament}
        />
      </div>
      <div id="ss-box"><SetupSituationsPanel ss={ms?.learning?.setupSituations} /></div>
      <div id="oo-box"><OnOffShadowSection board={data.onoffShadow} /></div>
      <HealthStrip jobHealth={ms?.jobHealth} dataGeneratedAt={data.generatedAt} msErr={msErr} />

      {dueCount > 0 && (
        <div style={{ fontSize: 13, color: MC.red, fontWeight: 700, margin: '0 0 12px', padding: '9px 12px', borderRadius: 10, background: 'rgba(239, 68, 68, 0.12)', border: '1px solid rgba(239, 68, 68, 0.4)' }}>
          <div>{dueCount} read{dueCount > 1 ? 's or steps' : ' or step'} due now:</div>
          {dueItems.map((x, k) => (
            <div key={k} style={{ fontWeight: 600, marginLeft: 8, marginTop: 4, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', color: MC.text }}>
              <span>▸ {x.name}</span>
              {x.dueText && <span style={{ fontSize: 12, color: MC.red, fontWeight: 500 }}>({x.dueText})</span>}
              {x.card && (
                <button
                  type="button"
                  onClick={() => goCard(x.card)}
                  style={{ fontSize: 11.5, fontWeight: 600, color: '#60a5fa', background: 'rgba(96, 165, 250, 0.12)', border: '1px solid rgba(96, 165, 250, 0.35)', borderRadius: 999, cursor: 'pointer', padding: '1px 8px' }}
                >
                  card ↓
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      <ModelLineupSection board={data.modelLineup} fallbackData={data} onGo={goCard} />

      <SectionBand title="Now" sub="active Sim1 engines & forward-test counts" accent={C.blue} />
      {show('ve-box', <VirtualEvalSection board={data.virtualEval} />)}
      {show('vl-box', <VacuumLiveSection board={data.vacuumLive} />)}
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
      {show('sft-box', <SimForwardTestSection board={data.simForwardTest} forwardVariants={data.forwardVariants} sim1Stepdown={data.sim1Stepdown} />)}

      <details ref={execRef} style={{ ...cardBox, borderLeft: `3px solid ${execAlert ? C.red : C.green}`, marginTop: 14 }}>
        <summary style={{ cursor: 'pointer', fontSize: 14.5, fontWeight: 700, color: MC.text, listStylePosition: 'inside' }}>
          Execution health
          <span style={{ fontSize: 12.5, fontWeight: 500, color: execAlert ? C.amber : C.muted, marginLeft: 10, ...numStyle }}>
            {execSummary}
          </span>
        </summary>
        <div style={{ marginTop: 12 }}>
          {show('el-box', <ExecLedgerSection board={data.execLedger} />)}
          {show('lm-delay', (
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
          {show('jh-box', <JobHealthSection board={ms?.jobHealth} />)}
        </div>
      </details>

      <SectionBand title="Background pulse" sub="1-line health & progress across all 12 folded monitors (click any row to inspect)" accent={C.purple} />
      <div style={{ ...cardBox, padding: '8px 12px', marginBottom: 10 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {pulseRows.map((row, idx) => (
            <button
              key={row.id}
              type="button"
              onClick={() => goCard(row.id)}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                width: '100%',
                textAlign: 'left',
                padding: '6px 8px',
                borderRadius: 6,
                border: 'none',
                borderTop: idx > 0 ? '1px solid rgba(148, 163, 184, 0.1)' : 'none',
                background: 'rgba(11, 17, 32, 0.35)',
                color: MC.text,
                cursor: 'pointer',
                flexWrap: 'wrap',
                ...numStyle,
              }}
            >
              <span style={{ fontSize: 13, fontWeight: 600, minWidth: 185, color: MC.text }}>{row.name}</span>
              <span style={{ fontSize: 12.5, color: MC.light, flex: '1 1 200px' }}>{row.summary}</span>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, marginLeft: 'auto' }}>
                <Pill color={row.color}>{row.badge}</Pill>
                <span style={{ fontSize: 11.5, color: '#60a5fa', fontWeight: 600 }}>open ↓</span>
              </span>
            </button>
          ))}
        </div>
      </div>

      <details ref={shadowRef} style={{ ...cardBox, borderLeft: `3px solid ${C.purple}` }}>
        <summary style={{ cursor: 'pointer', fontSize: 15, fontWeight: 700, color: MC.text, listStylePosition: 'inside' }}>
          Shadow &amp; background monitors <span style={{ fontSize: 12.5, fontWeight: 400, color: C.muted, marginLeft: 6 }}>12 folded detail cards</span>
        </summary>
        <div style={{ marginTop: 12 }}>
          {show('fs-box', <FireSimBoardSection board={data.fireSimBoard} />)}
          {show('mr-box', <ModelRShadowSection board={data.modelRShadow} />)}
          {show('vx-box', <VxRegimeTagsSection board={data.vxRegimeTags} />)}
          {show('mh-box', <ModelHistorySection board={data.modelHistory} />)}
          {show('h60-box', <MsmH60WatchSection board={data.msmH60Watch} />)}
          {show('av-box', <ArgonShadowSection board={data.argonShadow} />)}
          {show('cs-box', <CapitulationShadowSection board={data.capitulationShadow} />)}
          {show('lc-box', <LevelConfluenceSection board={data.levelConfluence} />)}
          {show('tc-box', <TellContextSection board={ms?.tellContext} next={ms?.nextSteps?.tellContext} />)}
          {show('tw-box', <TellShadowSection board={ms?.tellContext} next={ms?.nextSteps?.tellShadow} />)}
          {show('dc-box', <DayContextSection board={ms?.dayContext} next={ms?.nextSteps?.dayContext} />)}
          {show('oa-box', <OvnArmsSection board={ms?.ovnArms} />)}
        </div>
      </details>

      <details ref={researchRef} style={{ ...cardBox, borderLeft: `3px solid ${dueCount > 0 ? C.red : C.blue}` }}>
        <summary style={{ cursor: 'pointer', fontSize: 15, fontWeight: 700, color: MC.text, listStylePosition: 'inside' }}>
          Research register
          <span style={{ fontSize: 12.5, fontWeight: 500, color: dueCount > 0 ? C.red : C.muted, marginLeft: 8, ...numStyle }}>
            {rbCounts.green || 0} Green · {rbCounts.yellow || 0} Yellow · {rbCounts.red || 0} Red · {dueCount} Due
          </span>
        </summary>
        <div style={{ marginTop: 12 }}>
          <ResearchBoardSection board={data.researchBoard} filter={filter} setFilter={setFilter} onGo={goCard} portfolio={data.forwardPortfolio} />
        </div>
      </details>
    </div>
  );
}
