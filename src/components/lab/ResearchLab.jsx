import React, { useCallback, useEffect, useRef, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, SectionBand, smallText } from '../dashboard/MonitorPrimitives.jsx';
import LabHub from './LabHub.jsx';
import TestLibrary from './TestLibrary.jsx';
import SendToClaude from './SendToClaude.jsx';

// Research Lab, P1 (docs/RESEARCH_LAB_DESIGN_20261204.md v2): hub (today / alive / recent) + Test Library. Lives inside Health & Execution
// (cv-110) as the "Lab" sub-tab. Stays mounted; fetches only while visible (cv-047): catalog on first show and every 15 min, readings every
// 2 min. Factor Explorer, Data Browser and Strategy Builder arrive in P2-P5.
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
    setOpenId(id);
    setTimeout(() => document.getElementById(`lab-row-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
  }, []);

  return (
    <div>
      <SectionBand title="Research Lab" sub="what is alive, what the models say today, and every test you have asked for" accent={MC.teal} />
      <LabHub today={today} todayErr={todayErr} board={board} rows={catalog?.rows} onOpenResearch={onOpenResearch} onOpenRow={openRow} />
      <SendToClaude />
      <TestLibrary catalog={catalog} err={catErr} openId={openId} setOpenId={setOpenId} />
      <div style={{ ...smallText, margin: '4px 2px 0', color: engine && !engine.ok ? MC.red : MC.muted }}>
        Lab engine: {engine == null ? 'checking…' : engine.ok ? `up · data built ${String(engine.built_at || '').slice(0, 16).replace('T', ' ')} UTC (build ${engine.build_id})` : `down (${engine.error})`}
      </div>
      <div style={{ ...smallText, margin: '4px 2px 0' }}>
        Coming next (design v2 phases P2-P5): the data browser back to 2010, the factor explorer with built-in luck checks, and a bounded
        strategy builder. The sealed year never loads; blind forward tests stay counts only.
      </div>
    </div>
  );
}
