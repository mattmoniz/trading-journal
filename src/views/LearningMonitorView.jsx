import React, { useEffect, useMemo, useState, useCallback, useRef } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, Legend, CartesianGrid, ReferenceLine } from 'recharts';
import { API_URL } from '../constants/api.js';
import { MC, cardBox, smallText, CardHead, DetailsToggle, numStyle } from '../components/dashboard/MonitorPrimitives.jsx';
import NextSteps from '../components/dashboard/NextSteps.jsx';
import HealthStrip from '../components/dashboard/HealthStrip.jsx';
import DayOutlookLine from '../components/dashboard/DayOutlookLine.jsx';
import UnifiedAccountSection from '../components/dashboard/UnifiedAccountSection.jsx';
import ModelLineupSection from '../components/dashboard/ModelLineupSection.jsx';
import OnOffShadowSection from '../components/dashboard/OnOffShadowSection.jsx';
import SimForwardTestSection from '../components/dashboard/SimForwardTestSection.jsx';
import ModelRShadowSection from '../components/dashboard/ModelRShadowSection.jsx';
import EdgeSearchSection from '../components/dashboard/EdgeSearchSection.jsx';
import EdgeTestsSection from '../components/dashboard/EdgeTestsSection.jsx';
import TournamentPanel from '../components/dashboard/TournamentPanel.jsx';
import TrackingTournamentSection from '../components/dashboard/TrackingTournamentSection.jsx';
import StatBookSection from '../components/dashboard/StatBookSection.jsx';
import FireSimBoardSection from '../components/dashboard/FireSimBoardSection.jsx';
import SetupSituationsPanel from '../components/dashboard/SetupSituationsPanel.jsx';
import VxRegimeTagsSection from '../components/dashboard/VxRegimeTagsSection.jsx';
import StatModelSection from '../components/dashboard/StatModelSection.jsx';
import ModelHistorySection from '../components/dashboard/ModelHistorySection.jsx';
import OvnLockForwardSection from '../components/dashboard/OvnLockForwardSection.jsx';
import TellShadowSection from '../components/dashboard/TellShadowSection.jsx';
import JobHealthSection from '../components/dashboard/JobHealthSection.jsx';
import ExecLedgerSection from '../components/dashboard/ExecLedgerSection.jsx';
import VirtualEvalSection from '../components/dashboard/VirtualEvalSection.jsx';
import DayContextSection from '../components/dashboard/DayContextSection.jsx';
import ResearchBoardSection from '../components/dashboard/ResearchBoardSection.jsx';
import ResearchLab from '../components/lab/ResearchLab.jsx';
import InfoBottomSheet from '../components/dashboard/InfoBottomSheet.jsx';
import ParkedResearchSection, { PARKED_RESEARCH_ITEMS, renderParkedSheetBody } from '../components/dashboard/ParkedResearchSection.jsx';
import { VacuumLiveSummaryCard, TellHealthSummaryCard, SimForwardSummaryCard } from '../components/dashboard/HealthSummaryCards.jsx';

const C = { blue: MC.blue, purple: MC.purple, green: MC.green, red: MC.red, amber: MC.amber, muted: MC.muted, grid: MC.grid };
const money = (v, d = 0) => (v == null ? '--' : `${v < 0 ? '-' : '+'}$${Math.abs(Number(v)).toFixed(d)}`);

const tip = { contentStyle: { background: '#0f172a', border: '1px solid #334155', fontSize: 12 }, labelStyle: { color: '#e2e8f0' } };
const axis = { stroke: C.muted, tick: { fontSize: 11, fill: C.muted } };

const CARD_ROUTE_MAP = {
  'ua-box': ['models', 'now'],
  'oo-box': ['models', 'now'],
  'sft-box': ['models', 'now'],
  'es-box': ['models', 'now'],
  'etw-box': ['models', 'now'],
  'mr-box': ['models', 'now'],
  'ua-tourn-box': ['models', 'tournament'],
  'fs-box': ['models', 'tournament'],
  'tt-box': ['models', 'tournament'],
  'ss-box': ['models', 'fires'],
  'stm-box': ['models', 'history'],
  'vx-box': ['models', 'history'],
  'mh-box': ['models', 'history'],
  'ovnlock-box': ['models', 'history'],
  'tw-box': ['models', 'history'],
  'hs-box': ['health', 'now'],
  'do-box': ['health', 'now'],
  'vl-box': ['health', 'now'],
  'tell-h-box': ['health', 'now'],
  'sft-h-box': ['health', 'now'],
  'jh-box': ['health', 'jobs'],
  'lm-delay': ['health', 'execution'],
  'el-box': ['health', 'execution'],
  've-box': ['health', 'execution'],
  'dc-box': ['health', 'execution'],
  'rb-box': ['health', 'research'],
  'parked-box': ['health', 'research'],
};

const segBarWrap = {
  position: 'sticky',
  top: 0,
  zIndex: 25,
  background: 'rgba(11, 17, 32, 0.94)',
  backdropFilter: 'blur(8px)',
  padding: '6px 0 8px',
  marginBottom: 8,
  borderBottom: '1px solid rgba(148, 163, 184, 0.14)',
};

const segBtnStyle = (active) => ({
  flex: '1 1 0',
  minHeight: 44,
  padding: '6px 10px',
  borderRadius: 9,
  border: active ? '1px solid rgba(56, 189, 248, 0.5)' : '1px solid transparent',
  background: active ? 'rgba(56, 189, 248, 0.16)' : 'transparent',
  color: active ? '#e0f2fe' : MC.light,
  fontSize: 13,
  fontWeight: active ? 700 : 600,
  cursor: 'pointer',
  whiteSpace: 'nowrap',
  textAlign: 'center',
});

const glanceChipStyle = {
  minHeight: 44,
  padding: '6px 12px',
  borderRadius: 999,
  border: '1px solid rgba(148, 163, 184, 0.25)',
  background: 'rgba(15, 23, 42, 0.78)',
  color: MC.text,
  fontSize: 12.5,
  fontWeight: 600,
  display: 'inline-flex',
  alignItems: 'center',
  gap: 7,
  cursor: 'pointer',
  ...numStyle,
};

const dotStyle = (color) => ({
  width: 8,
  height: 8,
  borderRadius: '50%',
  background: color,
  flexShrink: 0,
});

export default function LearningMonitorView({ isActive = true }) {
  const [data, setData] = useState(null);
  const [ms, setMs] = useState(null);
  const [tellStatus, setTellStatus] = useState(null);
  const [err, setErr] = useState(null);
  const [msErr, setMsErr] = useState(null);

  // Two-tab architecture + sub-tabs, in-memory only (defaults cleanly, cv-049)
  const [mainTab, setMainTab] = useState('models');
  const [modelsSub, setModelsSub] = useState('now');
  const [healthSub, setHealthSub] = useState('now');
  const [tournRange, setTournRange] = useState('all');
  const [filter, setFilter] = useState('all');
  const [sheet, setSheet] = useState(null);

  const rootRef = useRef(null);

  const load = useCallback(() => {
    setErr(null);
    setMsErr(null);
    fetch(`/learning_monitor.json?t=${Date.now()}`, { cache: 'no-store' })
      .then((r) => {
        if (!r.ok) throw new Error(`learning_monitor.json ${r.status}`);
        return r.json();
      })
      .then(setData)
      .catch((e) => setErr(e.message));

    fetch(`${API_URL}/setups/monitor-summary`, { cache: 'no-store' })
      .then((r) => {
        if (!r.ok) throw new Error(`monitor-summary ${r.status}`);
        return r.json();
      })
      .then(setMs)
      .catch((e) => setMsErr(e.message));

    fetch(`${API_URL}/setups/amt-tell`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (d) setTellStatus(d); })
      .catch(() => {});
  }, []);

  useEffect(() => { load(); }, [load]);

  const goCard = useCallback((id) => {
    const parked = PARKED_RESEARCH_ITEMS.find((p) => p.id === id);
    if (parked) {
      setSheet({
        title: parked.name,
        subtitle: 'Parked research (off main scroll)',
        body: renderParkedSheetBody(parked, data, ms),
      });
      return;
    }
    const dest = CARD_ROUTE_MAP[id];
    if (dest) {
      setMainTab(dest[0]);
      if (dest[0] === 'models') setModelsSub(dest[1]);
      else setHealthSub(dest[1]);
    }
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
    }, 60);
  }, [data, ms]);

  const lm = data || ms?.learning || null;
  const unified = ms?.learning?.onoffShadow?.unified;
  const tournament = ms?.learning?.onoffShadow?.tournament;
  const sim1Switch = ms?.gates?.sim1Switch || ms?.learning?.onoffShadow?.sim1Switch;

  const latestDelay = (lm?.delay || []).slice(-1)[0];
  const delayBadgeColor = !latestDelay ? C.muted : latestDelay.median <= 15 ? C.green : latestDelay.median <= 90 ? C.amber : C.red;

  const rbCounts = lm?.researchBoard?.counts || {};
  const dueItems = useMemo(() => (lm?.researchBoard?.items || []).filter((x) => x.due), [lm]);
  const upcoming14 = useMemo(() => {
    const horizon = new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
    return (lm?.researchBoard?.items || []).filter((x) => !x.due && x.estDate && x.estDate <= horizon && x.card === 'lc-box');
  }, [lm]);
  const bannerItems = [...dueItems, ...upcoming14];

  const badJobs = (ms?.jobHealth?.failing?.length || 0) + (ms?.jobHealth?.stuck?.length || 0);
  const detDown = (ms?.jobHealth?.detectors?.items || []).filter((i) => i.state === 'DOWN').length;
  const tellAlarms = (tellStatus?.alarms || []).length;

  const sftStreams = lm?.simForwardTest?.streams || [];
  const sftClosed = sftStreams.reduce((a, s) => a + (s.resolved_filled || 0), 0);
  const topStream = useMemo(
    () => sftStreams.slice().sort((a, b) => ((b.resolved_filled || 0) / (b.readAt || 60)) - ((a.resolved_filled || 0) / (a.readAt || 60)))[0],
    [sftStreams],
  );

  const oo = lm?.onoffShadow;
  const lastNet = unified?.lastSession?.unified;
  const tournChals = (tournament?.challengers || []).length;

  if (err && !lm && !msErr) {
    return (
      <div style={{ padding: 24, color: C.red }}>
        Monitor data failed to load ({err}).{' '}
        <button type="button" onClick={load} style={{ color: '#60a5fa', background: 'none', border: '1px solid #60a5fa', borderRadius: 6, padding: '3px 10px', cursor: 'pointer' }}>
          Retry
        </button>
      </div>
    );
  }
  if (!lm && !ms && !msErr && !err) {
    return <div style={{ padding: 40, color: MC.muted }}>Loading Models &amp; Health…</div>;
  }

  return (
    <div ref={rootRef} style={{ padding: '14px 16px 36px', maxWidth: 1160, margin: '0 auto' }}>
      {/* Top 2-tab switcher: Models | Health & Execution */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 10 }}>
        <div
          role="tablist"
          aria-label="Models and Health views"
          style={{
            display: 'flex',
            gap: 4,
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.22)',
            borderRadius: 12,
            padding: 4,
            flex: '1 1 280px',
            maxWidth: 420,
          }}
        >
          <button
            type="button"
            role="tab"
            aria-selected={mainTab === 'models'}
            onClick={() => setMainTab('models')}
            style={segBtnStyle(mainTab === 'models')}
          >
            Models
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mainTab === 'health'}
            onClick={() => setMainTab('health')}
            style={segBtnStyle(mainTab === 'health')}
          >
            Health &amp; Execution
          </button>
        </div>

        <button
          type="button"
          aria-label="Refresh Models and Health"
          onClick={load}
          style={{
            minHeight: 44,
            fontSize: 12.5,
            fontWeight: 600,
            padding: '6px 14px',
            borderRadius: 9,
            border: '1px solid rgba(148, 163, 184, 0.35)',
            background: 'rgba(26, 31, 58, 0.85)',
            color: MC.text,
            cursor: 'pointer',
          }}
        >
          Refresh
        </button>
      </div>

      {(err || msErr) && (
        <div
          style={{
            ...cardBox,
            borderColor: 'rgba(239, 68, 68, 0.55)',
            background: 'rgba(239, 68, 68, 0.1)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 10,
            flexWrap: 'wrap',
          }}
        >
          <span style={{ fontSize: 13, fontWeight: 700, color: '#f87171' }}>
            Data error: {[err, msErr].filter(Boolean).join(' · ')}
          </span>
          <button
            type="button"
            onClick={load}
            style={{
              minHeight: 40,
              padding: '4px 12px',
              borderRadius: 8,
              border: '1px solid rgba(248, 113, 113, 0.45)',
              background: 'rgba(239, 68, 68, 0.18)',
              color: MC.text,
              fontSize: 12.5,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            Retry
          </button>
        </div>
      )}

      {/* ============ MODELS TAB ============ */}
      <div style={{ display: mainTab === 'models' ? 'block' : 'none' }}>
        <div style={segBarWrap}>
          <div style={{ display: 'flex', gap: 4, background: 'rgba(15, 23, 42, 0.85)', border: '1px solid rgba(148, 163, 184, 0.22)', borderRadius: 11, padding: 4 }}>
            {[['now', 'Now'], ['stats', 'Stat book'], ['tournament', 'Tournament'], ['fires', 'Fires'], ['history', 'History']].map(([k, lbl]) => (
              <button key={k} type="button" onClick={() => setModelsSub(k)} style={segBtnStyle(modelsSub === k)}>
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {/* Status-first glance chips */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>
          <button type="button" onClick={() => goCard('ua-box')} style={glanceChipStyle}>
            <span style={dotStyle(lastNet == null ? C.blue : lastNet >= 0 ? C.green : C.red)} />
            <span>B0 / Sim1 {lastNet != null ? money(lastNet) : '--'}</span>
          </button>
          <button type="button" onClick={() => goCard('oo-box')} style={glanceChipStyle}>
            <span style={dotStyle(MC.teal)} />
            <span>Switch {oo?.state === 'OK' ? `${oo.onCount || 0} ON / ${oo.benchedCount || 0} off` : '--'}</span>
          </button>
          <button type="button" onClick={() => goCard('sft-box')} style={glanceChipStyle}>
            <span style={dotStyle(C.blue)} />
            <span>Next: {topStream ? `${topStream.resolved_filled}/${topStream.readAt || 60}` : 'Fwd'} ({sftClosed} cls)</span>
          </button>
          <button type="button" onClick={() => setModelsSub('tournament')} style={glanceChipStyle}>
            <span style={dotStyle(C.purple)} />
            <span>Tournament ({tournChals} chals)</span>
          </button>
        </div>

        <div style={{ display: modelsSub === 'now' ? 'block' : 'none' }}>
          <div id="ua-box">
            <UnifiedAccountSection unified={unified} sim1Switch={sim1Switch} tournament={tournament} hideTournament />
          </div>
          <ModelLineupSection board={lm?.modelLineup} fallbackData={lm} onGo={goCard} />
          <div id="oo-box"><OnOffShadowSection board={lm?.onoffShadow} /></div>
          <div id="etw-box"><EdgeTestsSection board={lm?.edgeTests} /></div>
          <div id="sft-box">
            <SimForwardTestSection board={lm?.simForwardTest} forwardVariants={lm?.forwardVariants} sim1Stepdown={lm?.sim1Stepdown} />
          </div>
          <div id="es-box"><EdgeSearchSection board={lm?.edgeSearch} /></div>
          <div id="mr-box"><ModelRShadowSection board={lm?.modelRShadow} /></div>
        </div>

        <div style={{ display: modelsSub === 'stats' ? 'block' : 'none' }}>
          <div id="sb-box"><StatBookSection slim={lm?.statBook} slimToday={lm?.statBookToday} active={isActive && mainTab === 'models' && modelsSub === 'stats'} /></div>
        </div>

        <div style={{ display: modelsSub === 'tournament' ? 'block' : 'none' }}>
          <div id="ua-tourn-box" style={cardBox}>
            <CardHead
              title="Shadow Tournament"
              status={`${tournChals} challengers vs B0`}
              badge="Live replay + fwd"
              badgeColor={C.purple}
              right={(
                <div style={{ display: 'flex', gap: 4 }}>
                  {[['week', '1W'], ['month', '1M'], ['all', 'All']].map(([k, l]) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => setTournRange(k)}
                      style={{
                        minHeight: 36,
                        padding: '2px 10px',
                        borderRadius: 8,
                        border: tournRange === k ? '1px solid #38bdf8' : '1px solid rgba(148, 163, 184, 0.25)',
                        background: tournRange === k ? 'rgba(56, 189, 248, 0.16)' : 'transparent',
                        color: tournRange === k ? '#e0f2fe' : MC.muted,
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      {l}
                    </button>
                  ))}
                </div>
              )}
            />
            <TournamentPanel tournament={tournament} range={tournRange} />
          </div>
          <div id="tt-box"><TrackingTournamentSection board={lm?.trackingTournament} next={ms?.nextSteps?.trackingTournament} /></div>
          <div id="fs-box"><FireSimBoardSection board={lm?.fireSimBoard} /></div>
        </div>

        <div style={{ display: modelsSub === 'fires' ? 'block' : 'none' }}>
          <div id="ss-box"><SetupSituationsPanel ss={ms?.learning?.setupSituations} /></div>
        </div>

        <div style={{ display: modelsSub === 'history' ? 'block' : 'none' }}>
          <div id="stm-box"><StatModelSection board={lm?.statModel} /></div>
          <div id="vx-box"><VxRegimeTagsSection board={lm?.vxRegimeTags} /></div>
          <div id="mh-box"><ModelHistorySection board={lm?.modelHistory} /></div>
          <div id="ovnlock-box"><OvnLockForwardSection board={lm?.ovnLockForward} /></div>
          <div id="tw-box"><TellShadowSection board={ms?.tellContext} next={ms?.nextSteps?.tellShadow} /></div>
        </div>
      </div>

      {/* ============ HEALTH & EXECUTION TAB ============ */}
      <div style={{ display: mainTab === 'health' ? 'block' : 'none' }}>
        <div style={segBarWrap}>
          <div style={{ display: 'flex', gap: 4, background: 'rgba(15, 23, 42, 0.85)', border: '1px solid rgba(148, 163, 184, 0.22)', borderRadius: 11, padding: 4 }}>
            {[['now', 'Now'], ['jobs', 'Jobs'], ['execution', 'Execution'], ['research', 'Research'], ['lab', 'Lab']].map(([k, lbl]) => (
              <button key={k} type="button" onClick={() => setHealthSub(k)} style={segBtnStyle(healthSub === k)}>
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>
          <button type="button" onClick={() => goCard('hs-box')} style={glanceChipStyle}>
            <span style={dotStyle(detDown ? C.red : C.green)} />
            <span>{detDown ? `${detDown} down` : 'Detectors OK'}</span>
          </button>
          <button type="button" onClick={() => setHealthSub('jobs')} style={glanceChipStyle}>
            <span style={dotStyle(badJobs ? C.red : C.green)} />
            <span>Jobs {badJobs ? `${badJobs} issue` : 'OK'}</span>
          </button>
          <button type="button" onClick={() => setHealthSub('execution')} style={glanceChipStyle}>
            <span style={dotStyle(latestDelay?.median > 15 ? C.amber : C.blue)} />
            <span>Delay {latestDelay ? `${latestDelay.median}s` : 'n/a'}</span>
          </button>
          <button type="button" onClick={() => setHealthSub('research')} style={glanceChipStyle}>
            <span style={dotStyle((rbCounts.due || 0) > 0 ? C.red : MC.muted)} />
            <span>Research ({rbCounts.due || 0} due)</span>
          </button>
        </div>

        <div style={{ display: healthSub === 'now' ? 'block' : 'none' }}>
          {bannerItems.length > 0 && (
            <div style={{ ...cardBox, borderColor: 'rgba(239, 68, 68, 0.5)', background: 'rgba(239, 68, 68, 0.1)' }}>
              <div style={{ fontSize: 13, color: C.red, fontWeight: 700, marginBottom: 4 }}>
                {dueItems.length} due now{upcoming14.length ? ` · ${upcoming14.length} due <=14d` : ''}
              </div>
              {bannerItems.map((x, k) => (
                <div key={k} style={{ fontSize: 13, fontWeight: 600, marginTop: 4, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, color: MC.text }}>
                  <span>
                    &#9656; {x.name}
                    {x.estDate && !x.due && <span style={{ color: C.amber }}> ({x.estDate.slice(5)})</span>}
                  </span>
                  {x.card && (
                    <button
                      type="button"
                      onClick={() => goCard(x.card)}
                      style={{ minHeight: 36, fontSize: 12, fontWeight: 600, color: '#60a5fa', background: 'rgba(96, 165, 250, 0.12)', border: '1px solid rgba(96, 165, 250, 0.35)', borderRadius: 999, cursor: 'pointer', padding: '2px 10px' }}
                    >
                      Open &rarr;
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          <div id="hs-box"><HealthStrip jobHealth={ms?.jobHealth} dataGeneratedAt={lm?.generatedAt} msErr={msErr} /></div>
          <div id="do-box"><DayOutlookLine dayOutlook={ms?.dayOutlook} /></div>
          <VacuumLiveSummaryCard v={lm?.vacuumLive} onInfo={setSheet} />
          <TellHealthSummaryCard tellStatus={tellStatus} tellFw={ms?.forwardTests?.tell} msNext={ms?.nextSteps} onInfo={setSheet} />
          <SimForwardSummaryCard
            simForwardTest={lm?.simForwardTest}
            sim1Stepdown={lm?.sim1Stepdown}
            onOpenModels={() => { setMainTab('models'); setModelsSub('now'); setTimeout(() => goCard('sft-box'), 40); }}
          />
          {tellAlarms > 0 && (
            <div style={{ fontSize: 12, color: C.amber, marginTop: 4 }}>
              Note: {tellAlarms} active AMT Tell alarm{tellAlarms > 1 ? 's' : ''} in last 48h.
            </div>
          )}
        </div>

        <div style={{ display: healthSub === 'jobs' ? 'block' : 'none' }}>
          <div id="jh-box"><JobHealthSection board={ms?.jobHealth} /></div>
        </div>

        <div style={{ display: healthSub === 'execution' ? 'block' : 'none' }}>
          <div id="lm-delay" style={cardBox}>
            <CardHead
              title="Signal-to-order delay"
              status={latestDelay ? `Med ${latestDelay.median}s · p90 ${latestDelay.p90}s` : undefined}
              badge="Target 15 s"
              badgeColor={delayBadgeColor}
            />
            <ResponsiveContainer width="100%" height={155}>
              <LineChart data={lm?.delay || []}>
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
            <DetailsToggle label="Details & next step">
              <div style={smallText}>
                Seconds from signal to Sim1 order (market entries). Realistic target 15s (~2.9 pt RTH drift), stress threshold 90s.
              </div>
              {ms?.nextSteps?.delay && <NextSteps n={ms.nextSteps.delay} />}
            </DetailsToggle>
          </div>
          <div id="el-box"><ExecLedgerSection board={lm?.execLedger} /></div>
          <div id="ve-box"><VirtualEvalSection board={lm?.virtualEval} /></div>
          <div id="dc-box"><DayContextSection board={ms?.dayContext} next={ms?.nextSteps?.dayContext} /></div>
        </div>

        <div style={{ display: healthSub === 'lab' ? 'block' : 'none' }}>
          <ResearchLab visible={mainTab === 'health' && healthSub === 'lab'} board={lm?.researchBoard} onOpenResearch={() => setHealthSub('research')} />
        </div>

        <div style={{ display: healthSub === 'research' ? 'block' : 'none' }}>
          <div id="rb-box">
            <ResearchBoardSection board={lm?.researchBoard} filter={filter} setFilter={setFilter} onGo={goCard} portfolio={lm?.forwardPortfolio} />
          </div>
          <ParkedResearchSection
            onOpenItem={(item) => setSheet({
              title: item.name,
              subtitle: 'Parked research (off main scroll)',
              body: renderParkedSheetBody(item, lm, ms),
            })}
          />
        </div>
      </div>

      <InfoBottomSheet
        open={Boolean(sheet)}
        title={sheet?.title}
        subtitle={sheet?.subtitle}
        onClose={() => setSheet(null)}
      >
        {sheet?.body}
      </InfoBottomSheet>
    </div>
  );
}
