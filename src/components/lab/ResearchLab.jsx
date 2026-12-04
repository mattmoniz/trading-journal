import React, { useCallback, useEffect, useRef, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, SectionBand, smallText } from '../dashboard/MonitorPrimitives.jsx';
import LabHub from './LabHub.jsx';
import TestLibrary from './TestLibrary.jsx';
import SendToClaude from './SendToClaude.jsx';
import DataBrowser from './DataBrowser.jsx';
import FactorExplorer from './FactorExplorer.jsx';
import StrategyBuilder from './StrategyBuilder.jsx';

// Research Lab, P1 (docs/RESEARCH_LAB_DESIGN_20261204.md v2): hub (today / alive / recent) + Test Library. Lives inside Health & Execution
// (cv-110) as the "Lab" sub-tab. Stays mounted; fetches only while visible (cv-047): catalog on first show and every 15 min, readings every
// 2 min. Data Browser (P3), Factor Explorer (P4), Strategy Builder + CONFIRM (P5).
const CATALOG_MS = 15 * 60 * 1000;
const TODAY_MS = 2 * 60 * 1000;

async function getJson(path) {
  const r = await fetch(`${API_URL}${path}`, { cache: 'no-store' });
  if (r.status === 404) throw new Error('the Lab API is not live yet: it needs a server restart (cv-112)');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export default function ResearchLab({ visible, board, onOpenResearch }) {
  const [catalog, setCatalog] = useState(null);
  const [catErr, setCatErr] = useState(null);
  const [today, setToday] = useState(null);
  const [todayErr, setTodayErr] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [engine, setEngine] = useState(null);
  const [section, setSection] = useState('hub');   // in-memory only (cv-049)
  const last = useRef({ cat: 0, today: 0 });

  const refresh = useCallback(async (force = false) => {
    const now = Date.now();
    if (force || now - last.current.cat > CATALOG_MS) {
      last.current.cat = now;
      getJson('/lab/catalog').then((j) => { setCatalog(j); setCatErr(null); }).catch((e) => setCatErr(e.message));
    }
    if (force || now - last.current.today > TODAY_MS) {
      last.current.today = now;
      getJson('/lab/today').then((j) => { setToday(j); setTodayErr(null); }).catch((e) => setTodayErr(e.message));
      getJson('/lab/q/health').then((j) => setEngine({ ok: true, ...j })).catch((e) => setEngine({ ok: false, error: e.message }));
    }
  }, []);

  useEffect(() => {
    if (!visible) return undefined;
    refresh(false);
    const t = setInterval(() => refresh(false), 30 * 1000);
    return () => clearInterval(t);
  }, [visible, refresh]);

  const openRow = useCallback((id) => {
    setSection('library');
    setOpenId(id);
    setTimeout(() => document.getElementById(`lab-row-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
  }, []);

  const tab = (k, label) => (
    <button key={k} type="button" onClick={() => setSection(k)} aria-pressed={section === k}
      style={{ minHeight: 36, padding: '4px 14px', borderRadius: 9, fontSize: 13, fontWeight: 700, cursor: 'pointer', color: section === k ? MC.text : MC.muted,
        background: section === k ? 'rgba(20,184,166,0.22)' : 'transparent', border: `1px solid ${section === k ? 'rgba(20,184,166,0.6)' : 'rgba(148,163,184,0.25)'}` }}>
      {label}
    </button>
  );
  return (
    <div>
      <SectionBand title="Research Lab" sub="what is alive, what the models say today, every test you have asked for, and the data back to 2010" accent={MC.teal} />
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 10 }}>
        {tab('hub', 'Hub')}{tab('library', `Test Library${catalog ? ` (${catalog.rows.length})` : ''}`)}{tab('data', 'Data Browser')}{tab('factors', 'Factor Explorer')}{tab('strategy', 'Strategy Builder')}
      </div>
      <div style={{ display: section === 'hub' ? 'block' : 'none' }}>
        <LabHub today={today} todayErr={todayErr} board={board} rows={catalog?.rows} onOpenResearch={onOpenResearch} onOpenRow={openRow} />
        <SendToClaude />
      </div>
      <div style={{ display: section === 'library' ? 'block' : 'none' }}>
        <TestLibrary catalog={catalog} err={catErr} openId={openId} setOpenId={setOpenId} />
      </div>
      <div style={{ display: section === 'data' ? 'block' : 'none' }}>
        <DataBrowser visible={visible && section === 'data'} />
      </div>
      <div style={{ display: section === 'factors' ? 'block' : 'none' }}>
        <FactorExplorer visible={visible && section === 'factors'} />
      </div>
      <div style={{ display: section === 'strategy' ? 'block' : 'none' }}>
        <StrategyBuilder visible={visible && section === 'strategy'} />
      </div>
      <div style={{ ...smallText, margin: '4px 2px 0', color: engine && !engine.ok ? MC.red : MC.muted }}>
        Lab engine: {engine == null ? 'checking…' : engine.ok ? `up · data built ${String(engine.built_at || '').slice(0, 16).replace('T', ' ')} UTC (build ${engine.build_id})` : `down (${engine.error})`}
      </div>
      <div style={{ ...smallText, margin: '4px 2px 0' }}>
        Strategy Builder (P5): B0 plus one rule, judged against B0, shifted timing and $100 a day; CONFIRM freezes a rule for a one-shot test. The sealed year
        never loads; blind forward tests stay counts only.
      </div>
    </div>
  );
}
