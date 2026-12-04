import React, { useEffect, useMemo, useRef, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, cardBox, smallText, CardHead } from '../dashboard/MonitorPrimitives.jsx';
import { buildSlots, asofIndex, draw } from './candleCanvas.js';

// Research Lab Data Browser (P3, design v2 section 3c): any market back to its first year at daily / 4-hour / hourly, with the 4-hour value
// area (NQ / ES, UNTESTED factor) and a lower pane of implied vol or CFTC positioning. Rules kept by the server, shown here:
// the sealed year is not in the data (hatched gap); vault years are tinted and carry no factor overlay; prices only, no statistics.
const ROOTS = ['NQ', 'ES', 'RTY', 'ZN', '6E', 'VX'];
const GRAINS = [['1d', 'Daily'], ['4h', '4-hour'], ['1h', 'Hourly']];
const PRESETS = { '1d': [['3M', 92], ['1Y', 366], ['5Y', 1830], ['All', 6000]], '4h': [['1M', 31], ['3M', 92], ['6M', 183], ['1Y', 366]], '1h': [['1W', 8], ['1M', 31], ['3M', 92]] };
const LOWER = [['none', 'None'], ['VIX', 'VIX'], ['VIX1D', 'VIX1D'], ['VIX9D', 'VIX9D'], ['VVIX', 'VVIX'], ['VXN', 'VXN'],
  ['COT_LEV', 'COT: leveraged funds net % OI'], ['COT_AM', 'COT: asset managers net % OI'], ['COT_DEALER', 'COT: dealers net % OI']];
const COT_SERIES = { NQ: 'NQ_CONSOL', ES: 'ES_CONSOL', VX: 'VX' };
const COT_FIELD = { COT_LEV: 'lev_money_net_pct', COT_AM: 'asset_mgr_net_pct', COT_DEALER: 'dealer_net_pct' };
const COLORS = { up: '#22c55e', down: '#ef4444', line: '#60a5fa', axis: '#94a3b8', grid: 'rgba(148,163,184,0.14)', vaultBg: 'rgba(139,92,246,0.10)',
  gapBg: 'rgba(148,163,184,0.06)', gapLine: 'rgba(148,163,184,0.25)', gapText: '#94a3b8', vaBand: 'rgba(20,184,166,0.16)', poc: '#f59e0b', lower: '#a78bfa', cross: '#cbd5e1' };

const iso = (d) => d.toISOString().slice(0, 10);
const dayMs = (s) => Date.parse(`${String(s).slice(0, 10)}T00:00:00Z`);
async function q(path) {
  const r = await fetch(`${API_URL}/lab/q/${path}`, { cache: 'no-store' });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}
const chip = (on, disabled) => ({ minHeight: 32, fontSize: 12.5, fontWeight: 600, padding: '2px 10px', borderRadius: 999, cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.45 : 1,
  color: on ? MC.text : '#60a5fa', background: on ? 'rgba(96,165,250,0.25)' : 'transparent', border: `1px solid rgba(96,165,250,${on ? 0.7 : 0.35})` });

export default function DataBrowser({ visible }) {
  const [root, setRoot] = useState('NQ');
  const [grain, setGrain] = useState('1d');
  const [preset, setPreset] = useState('1Y');
  const [to, setTo] = useState(iso(new Date()));
  const [showVa, setShowVa] = useState(true);
  const [lower, setLower] = useState('VIX');
  const [data, setData] = useState({ bars: [], va: null, lower: null, note: null });
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hover, setHover] = useState(null);
  const canvasRef = useRef(null);
  const wrapRef = useRef(null);
  const [width, setWidth] = useState(900);

  const presets = PRESETS[grain];
  const days = (presets.find(([k]) => k === preset) || presets[1] || presets[0])[1];
  const from = iso(new Date(Date.parse(to) - days * 86400000));
  const vaAllowed = (root === 'NQ' || root === 'ES') && grain !== '1d';
  const vaWhy = !(root === 'NQ' || root === 'ES') ? 'NQ and ES only' : grain === '1d' ? 'switch to 4-hour or hourly' : null;
  const cotAllowed = Boolean(COT_SERIES[root]);

  useEffect(() => { if (!PRESETS[grain].some(([k]) => k === preset)) setPreset(PRESETS[grain][1][0]); }, [grain, preset]);
  useEffect(() => { if (lower.startsWith('COT') && !cotAllowed) setLower('VIX'); }, [lower, cotAllowed]);

  useEffect(() => {
    if (!visible) return undefined;
    let live = true;
    setBusy(true); setErr(null);
    const jobs = [q(`bars?root=${root}&grain=${grain}&from=${from}&to=${to}`)];
    // The value area is optional: if it fails (e.g. the API predates it, cv-112) the prices still draw and the reason is shown.
    jobs.push(vaAllowed && showVa ? q(`va?root=${root}&from=${from}&to=${to}`).catch((e) => ({ rows: [], error: e.message })) : Promise.resolve(null));
    if (lower === 'none') jobs.push(Promise.resolve(null));
    else if (lower.startsWith('COT')) jobs.push(cotAllowed ? q(`cot?series=${COT_SERIES[root]}&from=${iso(new Date(Date.parse(from) - 14 * 86400000))}&to=${to}`) : Promise.resolve(null));
    else jobs.push(q(`iv?symbol=${lower}&from=${iso(new Date(Date.parse(from) - 7 * 86400000))}&to=${to}`));
    Promise.all(jobs).then(([b, v, lw]) => {
      if (!live) return;
      const tcol = grain === '1d' ? 'trade_date' : grain === '4h' ? 'start_utc' : 'hour_utc';
      const bars = b.rows.map((r) => ({ t: grain === '1d' ? dayMs(r.trade_date) : Date.parse(r[tcol]), d: dayMs(r.trade_date), o: r.open, h: r.high, l: r.low, c: r.close, win: r.win, raw: r }));
      const notes = [b.truncated ? 'Showing the first 6,000 bars: pick a shorter range or a coarser grain.' : null, v && v.error ? `Value area not available: ${v.error}` : null].filter(Boolean);
      setData({ bars, va: v, lower: lw, note: notes.join(' ') || null, from: dayMs(from) });
    }).catch((e) => { if (live) setErr(e.message); }).finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [visible, root, grain, from, to, showVa, vaAllowed, lower, cotAllowed]);

  const prepared = useMemo(() => {
    const bars = data.bars;
    const slots = buildSlots(bars, data.from ?? null);
    let va = null;
    if (data.va && data.va.rows.length) {
      const pts = data.va.rows.map((r) => ({ s: Date.parse(r.start_utc), ...r }));
      const starts = pts.map((p) => p.s);
      va = { points: pts, at: (t) => { const j = asofIndex(starts, t); return j >= 0 && t < starts[j] + 4 * 3600000 ? pts[j] : null; } };
    }
    let low = null;
    if (data.lower && data.lower.rows.length) {
      const isCot = lower.startsWith('COT');
      const rows = data.lower.rows.map((r) => ({ t: dayMs(isCot ? r.avail_date : r.trade_date), v: isCot ? r[COT_FIELD[lower]] : r.close }));
      const ts = rows.map((r) => r.t);
      low = { label: LOWER.find(([k]) => k === lower)[1] + (isCot ? ' (at publication)' : ' (daily close)'), zeroLine: isCot,
        values: bars.map((b) => { const j = asofIndex(ts, b.d); return j >= 0 ? rows[j].v : null; }) };
    }
    return { bars, slots, va, low };
  }, [data, lower]);

  useEffect(() => {
    const el = wrapRef.current; if (!el) return undefined;
    const ro = new ResizeObserver(() => setWidth(Math.max(320, el.clientWidth)));
    ro.observe(el); return () => ro.disconnect();
  }, []);

  const height = prepared.low ? 470 : 360;
  useEffect(() => {
    const c = canvasRef.current; if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    c.width = width * dpr; c.height = height * dpr; c.style.width = `${width}px`; c.style.height = `${height}px`;
    const ctx = c.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw(ctx, { width, height, bars: prepared.bars, slots: prepared.slots, va: prepared.va, lower: prepared.low, hover, colors: COLORS });
  }, [prepared, width, height, hover]);

  const onMove = (e) => {
    const n = prepared.slots.length; if (!n) return;
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setHover(Math.max(0, Math.min(n - 1, Math.floor((x - 8) / ((width - 70) / n)))));
  };
  const hs = hover != null ? prepared.slots[hover] : null;
  const hb = hs && hs.kind === 'bar' ? prepared.bars[hs.i] : null;
  const hv = hb && prepared.va ? prepared.va.at(hb.t) : null;
  const hl = hb && prepared.low ? prepared.low.values[hs.i] : null;
  const vaultShown = prepared.bars.some((b) => b.win === 'VAULT');

  return (
    <div style={cardBox}>
      <CardHead title="Data Browser" status={busy ? 'loading…' : `${prepared.bars.length.toLocaleString()} bars · ${from} .. ${to}`} />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
        {ROOTS.map((r) => <button key={r} type="button" onClick={() => setRoot(r)} style={chip(root === r)}>{r}</button>)}
        <span style={{ width: 8 }} />
        {GRAINS.map(([k, l]) => <button key={k} type="button" onClick={() => setGrain(k)} style={chip(grain === k)}>{l}</button>)}
        <span style={{ width: 8 }} />
        {presets.map(([k]) => <button key={k} type="button" onClick={() => setPreset(k)} style={chip(preset === k)}>{k}</button>)}
        <label style={{ fontSize: 12.5, color: MC.muted, display: 'flex', alignItems: 'center', gap: 4 }}>
          ending
          <input type="date" value={to} min="2010-03-01" max={iso(new Date())} onChange={(e) => e.target.value && setTo(e.target.value)}
            style={{ minHeight: 30, fontSize: 12.5, background: 'rgba(15,23,42,0.85)', color: MC.text, border: '1px solid rgba(148,163,184,0.3)', borderRadius: 6, padding: '0 6px' }} />
        </label>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8, alignItems: 'center' }}>
        <button type="button" disabled={!vaAllowed} title={vaWhy || '4-hour value area and POC (untested factor)'} onClick={() => setShowVa((x) => !x)} style={chip(vaAllowed && showVa, !vaAllowed)}>
          4-hour value area{vaWhy ? ` (${vaWhy})` : ''}
        </button>
        <select value={lower} onChange={(e) => setLower(e.target.value)} aria-label="Lower pane"
          style={{ minHeight: 32, fontSize: 12.5, borderRadius: 8, background: 'rgba(15,23,42,0.85)', color: MC.text, border: '1px solid rgba(148,163,184,0.3)', padding: '0 8px' }}>
          {LOWER.map(([k, l]) => <option key={k} value={k} disabled={k.startsWith('COT') && !cotAllowed}>{`Lower pane: ${l}${k.startsWith('COT') && !cotAllowed ? ' (NQ / ES / VX only)' : ''}`}</option>)}
        </select>
      </div>
      {err && <div style={{ fontSize: 13, color: MC.red, marginBottom: 6 }}>Could not load: {err}</div>}
      {data.note && <div style={{ fontSize: 12.5, color: MC.amber, marginBottom: 6 }}>{data.note}</div>}
      <div style={{ minHeight: 40, fontSize: 12.5, color: MC.light, fontVariantNumeric: 'tabular-nums', marginBottom: 4 }}>
        {hb ? (
          <>
            <b>{grain === '1d' ? String(hb.raw.trade_date).slice(0, 10) : new Date(hb.t).toLocaleString('en-US', { timeZone: 'America/New_York', month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' }) + ' ET'}</b>
            {` · O ${hb.o} H ${hb.h} L ${hb.l} C ${hb.c}`}{hb.win === 'VAULT' ? ' · vault year (no overlays)' : ''}
            {hv && ` · value ${hv.val}–${hv.vah}, POC ${hv.poc} · ${String(hv.migration || 'n/a').replace('_', ' ').toLowerCase()} · close ${String(hv.acceptance || 'n/a').toLowerCase()} prior value`}
            {hl != null && ` · ${lower.startsWith('COT') ? `${hl.toFixed(1)}% OI` : hl.toFixed(2)}`}
          </>
        ) : hs && hs.kind === 'gap' ? <span>Not loaded here ({new Date(hs.from).toISOString().slice(0, 10)} .. {new Date(hs.to).toISOString().slice(0, 10)}): the sealed year or a data gap.</span>
          : <span style={{ color: MC.muted }}>Hover the chart for prices{showVa && vaAllowed ? ', the 4-hour value area' : ''}{lower !== 'none' ? ' and the lower pane' : ''}.</span>}
      </div>
      <div ref={wrapRef} style={{ width: '100%' }}>
        <canvas ref={canvasRef} onMouseMove={onMove} onMouseLeave={() => setHover(null)} style={{ display: 'block', cursor: 'crosshair' }} />
      </div>
      <div style={{ ...smallText, marginTop: 6 }}>
        Teal band = the 4-hour value area, amber = its POC (built with the app&apos;s own profile method; an untested factor, for looking, not
        trading). {vaultShown ? 'Purple tint = vault years (2010-16): price, VIX and COT only, no factor overlays. ' : ''}Hatched = not loaded:
        the sealed year 2025-05-17..2026-06-14 never enters the Lab. Charts are for looking; counting how often something worked belongs in the
        Factor Explorer (next phase), which counts every try.
      </div>
    </div>
  );
}
