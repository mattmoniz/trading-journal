import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, subBox, smallText, Pill, KpiTile, numStyle } from '../dashboard/MonitorPrimitives.jsx';
import SendToClaude from './SendToClaude.jsx';
import GauntletCharts from './GauntletCharts.jsx';

const ALL_DOWS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'];
const THIRDS = ['Low third', 'Middle third', 'High third'];
const VERDICT_COLOR = { 'SURVIVES GAUNTLET': MC.green, 'FRAGILE — NEEDS WORK': MC.amber, 'SHOT DOWN': MC.red };
const GATE_COLOR = { PASS: MC.green, WARN: MC.amber, FAIL: MC.red };

const DEFAULT_DIALS = {
  root: 'NQ',
  setup: 'PD_VAH',
  play: 'fade',
  direction: 'ALL',
  session: 'RTH',
  tf_min: '5',
  entry_mode: 'touch',
  size_unit: 'adr',
  stop_val: '0.15',
  tgt_val: '0.25',
  be_frac: '0',
  hold_min: '120',
  max_fires_day: '1',
  date_from: '2016-09-09',
  date_to: '2025-05-16',
  dows: ALL_DOWS,
  time_from: '',
  time_to: '',
  vix_buckets: [],
  vix_min: '',
  vix_max: '',
  pdr_buckets: [],
  adr_buckets: [],
  va_mig: [],
  slip_ticks: '1',
  hv_slip_ticks: '0',
  fee_rt: '',
};

const chip = (on, accent = MC.teal) => ({
  minHeight: 28,
  padding: '2px 10px',
  borderRadius: 999,
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  color: on ? MC.text : MC.muted,
  background: on ? `${accent}33` : 'transparent',
  border: `1px solid ${on ? `${accent}99` : 'rgba(148,163,184,0.28)'}`,
  whiteSpace: 'nowrap',
});

const inp = {
  height: 30,
  fontSize: 12.5,
  borderRadius: 7,
  background: 'rgba(15,23,42,0.85)',
  color: MC.text,
  border: '1px solid rgba(148,163,184,0.3)',
  padding: '0 8px',
  ...numStyle,
};

const lbl = { fontSize: 11, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 5 };
const rFmt = (v) => (v == null ? '--' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(4)} R`);
const usd0 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);

function toggleArr(arr, val) {
  return arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val];
}

function buildQs(d) {
  const p = new URLSearchParams();
  const add = (k, v) => { if (v !== '' && v != null) p.set(k, String(v)); };
  const addArr = (k, arr) => { if (arr?.length) p.set(k, arr.join('|')); };
  add('root', d.root); add('setup', d.setup); add('play', d.play);
  add('direction', d.direction); add('session', d.session);
  add('tf_min', d.tf_min); add('entry_mode', d.entry_mode);
  add('size_unit', d.size_unit); add('stop_val', d.stop_val); add('tgt_val', d.tgt_val);
  add('be_frac', d.be_frac); add('hold_min', d.hold_min); add('max_fires_day', d.max_fires_day);
  add('date_from', d.date_from); add('date_to', d.date_to);
  if (d.dows.length < ALL_DOWS.length) addArr('dows', d.dows);
  add('time_from', d.time_from); add('time_to', d.time_to);
  addArr('vix_buckets', d.vix_buckets); add('vix_min', d.vix_min); add('vix_max', d.vix_max);
  addArr('pdr_buckets', d.pdr_buckets); addArr('adr_buckets', d.adr_buckets);
  addArr('va_mig', d.va_mig);
  add('slip_ticks', d.slip_ticks); add('hv_slip_ticks', d.hv_slip_ticks); add('fee_rt', d.fee_rt);
  return p.toString();
}

export default function MultiYearGauntlet({ visible }) {
  const [meta, setMeta] = useState(null);
  const [dials, setDials] = useState(DEFAULT_DIALS);
  const [data, setData] = useState(null);
  const [unit, setUnit] = useState('r');
  const [st, setSt] = useState({ busy: false, err: null });
  const abortRef = useRef(null);

  const setDial = useCallback((patch) => setDials((prev) => ({ ...prev, ...patch })), []);

  useEffect(() => {
    if (!visible) return;
    if (meta && meta.root === dials.root) return;
    fetch(`${API_URL}/lab/q/gauntlet_meta?root=${dials.root}`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status === 404 ? 'Gauntlet API waiting on Express server restart (once flat)' : `HTTP ${r.status}`))))
      .then(setMeta)
      .catch((e) => setSt({ busy: false, err: e.message }));
  }, [visible, dials.root, meta]);

  const runNow = useCallback((curDials) => {
    if (abortRef.current) abortRef.current.abort();
    const ctl = new AbortController();
    abortRef.current = ctl;
    setSt({ busy: true, err: null });
    fetch(`${API_URL}/lab/q/gauntlet?${buildQs(curDials)}`, { cache: 'no-store', signal: ctl.signal })
      .then(async (r) => {
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.error || (r.status === 404 ? 'Gauntlet API waiting on Express server restart (once flat)' : `HTTP ${r.status}`));
        return j;
      })
      .then((j) => { setData(j); setSt({ busy: false, err: null }); })
      .catch((e) => {
        if (e.name === 'AbortError') return;
        setSt({ busy: false, err: e.message });
      });
  }, []);

  useEffect(() => {
    if (!visible || !meta) return undefined;
    const t = setTimeout(() => runNow(dials), 240);
    return () => clearTimeout(t);
  }, [visible, meta, dials, runNow]);

  const groupedSetups = useMemo(() => {
    const out = {};
    for (const s of (meta?.setups || [])) {
      (out[s.group] = out[s.group] || []).push(s);
    }
    return Object.entries(out);
  }, [meta]);

  const curSetup = useMemo(() => (meta?.setups || []).find((s) => s.id === dials.setup), [meta, dials.setup]);

  const onQuickFilter = useCallback((kind, val) => {
    setDials((prev) => {
      if (kind === 'dow') return { ...prev, dows: prev.dows.length === 1 && prev.dows[0] === val ? ALL_DOWS : [val] };
      if (kind === 'hour') {
        const hh = parseInt(val.slice(0, 2), 10);
        const from = `${String(hh).padStart(2, '0')}:00`;
        const to = `${String((hh + 1) % 24).padStart(2, '0')}:00`;
        return prev.time_from === from && prev.time_to === to ? { ...prev, time_from: '', time_to: '' } : { ...prev, time_from: from, time_to: to };
      }
      if (kind === 'direction') return { ...prev, direction: prev.direction === val ? 'ALL' : val };
      if (['vix_buckets', 'pdr_buckets', 'adr_buckets', 'va_mig'].includes(kind)) {
        return { ...prev, [kind]: toggleArr(prev[kind] || [], val) };
      }
      return prev;
    });
  }, []);

  const S = data?.summary;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* DIALS */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
          <div style={lbl}>1. Market, Setup, Bar Timeframe &amp; Entry</div>
          <button type="button" onClick={() => setDials(DEFAULT_DIALS)} style={{ ...chip(false), fontSize: 11.5 }}>Reset</button>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          {(meta?.roots || [{ root: 'NQ', symbol: 'MNQ' }, { root: 'ES', symbol: 'MES' }, { root: 'RTY', symbol: 'M2K' }, { root: 'GC', symbol: 'MGC' }, { root: 'CL', symbol: 'MCL' }]).map((r) => (
            <button key={r.root} type="button" onClick={() => setDial({ root: r.root })} style={chip(dials.root === r.root)}>
              {r.root} ({r.symbol})
            </button>
          ))}
          <select value={dials.setup} onChange={(e) => setDial({ setup: e.target.value })} style={{ ...inp, minWidth: 210 }} aria-label="Setup">
            {groupedSetups.map(([grp, items]) => (
              <optgroup key={grp} label={grp}>
                {items.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </optgroup>
            ))}
          </select>
          {(!curSetup || curSetup.kind === 'level' || curSetup.kind === 'vwap') && (
            <>
              <button type="button" onClick={() => setDial({ play: 'fade' })} style={chip(dials.play === 'fade', MC.purple)}>Fade</button>
              <button type="button" onClick={() => setDial({ play: 'breakout' })} style={chip(dials.play === 'breakout', MC.purple)}>Breakout</button>
            </>
          )}
          {['ALL', 'LONG', 'SHORT'].map((d) => (
            <button key={d} type="button" onClick={() => setDial({ direction: d })} style={chip(dials.direction === d, d === 'LONG' ? MC.green : d === 'SHORT' ? MC.red : MC.teal)}>
              {d === 'ALL' ? 'L+S' : d}
            </button>
          ))}
          {curSetup?.globex_ok && ['RTH', 'GLOBEX', 'BOTH'].map((s) => (
            <button key={s} type="button" onClick={() => setDial({ session: s })} style={chip(dials.session === s, MC.blue)}>{s}</button>
          ))}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', marginTop: 8 }}>
          <span style={{ fontSize: 12, color: MC.muted }}>Bar TF:</span>
          {[['1', '1m'], ['5', '5m'], ['15', '15m'], ['60', '1h']].map(([v, l]) => (
            <button key={v} type="button" onClick={() => setDial({ tf_min: v })} style={chip(dials.tf_min === v, MC.blue)}>{l}</button>
          ))}
          <span style={{ fontSize: 12, color: MC.muted, marginLeft: 4 }}>Trigger:</span>
          <button type="button" onClick={() => setDial({ entry_mode: 'touch' })} style={chip(dials.entry_mode === 'touch')}>Level Touch</button>
          <button type="button" onClick={() => setDial({ entry_mode: 'close' })} style={chip(dials.entry_mode === 'close')}>Bar Close Confirm</button>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light, marginLeft: 'auto' }}>
            Max/Day
            <select value={dials.max_fires_day} onChange={(e) => setDial({ max_fires_day: e.target.value })} style={inp}>
              {[1, 2, 3].map((n) => <option key={n} value={String(n)}>{n}</option>)}
            </select>
          </label>
        </div>
      </div>

      {/* BRACKET, VOL SCALING & COSTS */}
      <div style={subBox}>
        <div style={lbl}>2. Stop / Target (Vol-Scaled or Fixed), Hold Time &amp; Volatility Stress</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          <button type="button" onClick={() => setDial({ size_unit: 'adr', stop_val: '0.15', tgt_val: '0.25' })} style={chip(dials.size_unit === 'adr', MC.amber)}>% of ADR20 (Recommended)</button>
          <button type="button" onClick={() => setDial({ size_unit: 'pts', stop_val: '25', tgt_val: '40' })} style={chip(dials.size_unit === 'pts', MC.amber)}>Fixed Points</button>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light }}>
            Stop {dials.size_unit === 'adr' ? '(×ADR)' : '(pts)'}
            <input type="number" step={dials.size_unit === 'adr' ? '0.05' : '5'} value={dials.stop_val} onChange={(e) => setDial({ stop_val: e.target.value })} style={{ ...inp, width: 68 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light }}>
            Target {dials.size_unit === 'adr' ? '(×ADR)' : '(pts)'}
            <input type="number" step={dials.size_unit === 'adr' ? '0.05' : '5'} value={dials.tgt_val} onChange={(e) => setDial({ tgt_val: e.target.value })} style={{ ...inp, width: 68 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light }}>
            Hold (m)
            <input type="number" step="15" min="5" max="600" value={dials.hold_min} onChange={(e) => setDial({ hold_min: e.target.value })} style={{ ...inp, width: 66 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light }}>
            Breakeven
            <select value={dials.be_frac} onChange={(e) => setDial({ be_frac: e.target.value })} style={inp}>
              <option value="0">Off</option>
              <option value="0.5">At 50% Tgt</option>
              <option value="0.75">At 75% Tgt</option>
            </select>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.light }}>
            Slip/Side
            <select value={dials.slip_ticks} onChange={(e) => setDial({ slip_ticks: e.target.value })} style={inp}>
              {[0, 1, 2, 4].map((t) => <option key={t} value={String(t)}>{t}t</option>)}
            </select>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: MC.amber }}>
            Hi-Vol Slip
            <select value={dials.hv_slip_ticks} onChange={(e) => setDial({ hv_slip_ticks: e.target.value })} style={inp}>
              {[0, 1, 2, 4].map((t) => <option key={t} value={String(t)}>+{t}t</option>)}
            </select>
          </label>
        </div>
      </div>

      {/* CALENDAR, TIME OF DAY & VOL REGIMES */}
      <div style={subBox}>
        <div style={lbl}>3. Era, Day of Week, Time of Day &amp; Volatility Filters (EXPLORE 2016–2025 · SEALED &amp; VAULT protected)</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center' }}>
          {[
            ['Full 9Y', '2016-09-09', '2025-05-16'],
            ['16–19', '2016-09-09', '2019-12-31'],
            ['20–22', '2020-01-01', '2022-12-31'],
            ['23–25', '2023-01-01', '2025-05-16'],
          ].map(([l, f, t]) => (
            <button key={l} type="button" onClick={() => setDial({ date_from: f, date_to: t })} style={chip(dials.date_from === f && dials.date_to === t, MC.blue)}>{l}</button>
          ))}
          <span style={{ width: 6 }} />
          {ALL_DOWS.map((d) => (
            <button key={d} type="button" onClick={() => setDial({ dows: toggleArr(dials.dows, d) })} style={chip(dials.dows.includes(d))}>{d}</button>
          ))}
          <span style={{ width: 6 }} />
          <span style={{ fontSize: 12, color: MC.muted }}>ET:</span>
          <input type="time" value={dials.time_from} onChange={(e) => setDial({ time_from: e.target.value })} style={inp} aria-label="Time from" />
          <span style={{ fontSize: 11, color: MC.muted }}>–</span>
          <input type="time" value={dials.time_to} onChange={(e) => setDial({ time_to: e.target.value })} style={inp} aria-label="Time to" />
          {[
            ['All', '', ''], ['Open 9:35–10:30', '09:35', '10:30'], ['AM 9:35–12', '09:35', '12:00'], ['PM 13–16', '13:00', '16:00'],
          ].map(([l, f, t]) => (
            <button key={l} type="button" onClick={() => setDial({ time_from: f, time_to: t })} style={{ ...chip(dials.time_from === f && dials.time_to === t), fontSize: 11.5 }}>{l}</button>
          ))}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginTop: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ fontSize: 12, color: MC.light }}>VIX:</span>
            {THIRDS.map((b) => <button key={b} type="button" onClick={() => setDial({ vix_buckets: toggleArr(dials.vix_buckets, b) })} style={chip(dials.vix_buckets.includes(b), MC.purple)}>{b.replace(' third', ' ⅓')}</button>)}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ fontSize: 12, color: MC.light }}>Prior Range:</span>
            {THIRDS.map((b) => <button key={b} type="button" onClick={() => setDial({ pdr_buckets: toggleArr(dials.pdr_buckets, b) })} style={chip(dials.pdr_buckets.includes(b), MC.purple)}>{b.replace(' third', ' ⅓')}</button>)}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ fontSize: 12, color: MC.light }}>ADR20:</span>
            {THIRDS.map((b) => <button key={b} type="button" onClick={() => setDial({ adr_buckets: toggleArr(dials.adr_buckets, b) })} style={chip(dials.adr_buckets.includes(b), MC.purple)}>{b.replace(' third', ' ⅓')}</button>)}
          </div>
          <span style={{ ...smallText, marginLeft: 'auto', fontSize: 11.5 }}>
            {st.busy ? 'Replaying 9 years…' : data ? `${data.window.from}..${data.window.to} · ${data.window.days_eligible} days · ${data.ms} ms` : ''}
          </span>
        </div>
      </div>

      {st.err && <div style={{ fontSize: 13, color: MC.red }}>{st.err}</div>}

      {/* GAUNTLET VERDICT + 8-GATE SCORECARD */}
      {data && S && (
        <>
          <div style={{ ...subBox, borderColor: `${VERDICT_COLOR[data.verdict] || MC.muted}66` }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <Pill color={VERDICT_COLOR[data.verdict] || MC.muted}>{data.verdict}</Pill>
              <span style={{ fontSize: 13.5, fontWeight: 700, color: MC.text }}>
                {data.root} {data.setup.label} ({dials.play}) · {dials.tf_min}m {dials.entry_mode} · {dials.stop_val}/{dials.tgt_val} {dials.size_unit === 'adr' ? '×ADR' : 'pts'}
              </span>
            </div>
            <div style={{ fontSize: 13, color: MC.light, marginTop: 4 }}>{data.why}</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 6, marginTop: 8 }}>
              {data.gates.map((g) => (
                <div key={g.id} style={{ padding: '6px 8px', borderRadius: 6, background: 'rgba(15,23,42,0.55)', border: `1px solid ${GATE_COLOR[g.status]}33` }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontSize: 12, fontWeight: 700, color: MC.text }}>{g.label}</span>
                    <Pill color={GATE_COLOR[g.status]}>{g.status}</Pill>
                  </div>
                  <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 2, ...numStyle }}>{g.detail}</div>
                </div>
              ))}
            </div>
          </div>

          {/* KPI STRIP */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <KpiTile label="Net Expectancy" value={rFmt(S.mean_r)} color={(S.mean_r ?? 0) > 0 ? MC.green : MC.red} sub={`${usd0(S.net_usd)} total · ${S.per_trade_usd != null ? `$${S.per_trade_usd}/tr` : '--'} (${data.symbol})`} />
            <KpiTile label="vs Coin-Flip Placebo" value={rFmt(S.placebo?.edge_r)} color={(S.placebo?.p_value ?? 1) <= 0.05 && (S.placebo?.edge_r ?? 0) > 0 ? MC.green : MC.red} sub={`Placebo median ${rFmt(S.placebo?.median_r)} · p=${S.placebo?.p_value ?? '--'}`} />
            <KpiTile label="Trades & Win Rate" value={`${S.n.toLocaleString()} · ${S.win_rate ?? '--'}%`} sub={`PF ${S.profit_factor ?? '--'} · Sharpe ${S.sharpe_ann ?? '--'} · Max DD ${unit === 'usd' ? usd0(-S.max_dd_usd) : `-${S.max_dd_r} R`}`} />
            <KpiTile label="9-Year Stability" value={`${S.years_pos} / ${S.years_n} yrs`} color={S.years_n && S.years_pos / S.years_n >= 0.6 ? MC.green : MC.amber} sub={`1st ${rFmt(S.halves?.h1_r)} · 2nd ${rFmt(S.halves?.h2_r)} · ex-top5 ${S.ex_top5_r >= 0 ? '+' : ''}${S.ex_top5_r} R`} />
          </div>

          <GauntletCharts data={data} unit={unit} setUnit={setUnit} dials={dials} onQuickFilter={onQuickFilter} />

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={smallText}>
              EXPLORE 1-min history only (2016-09-09..2025-05-16). SEALED year (2025-05-17..2026-06-14) and VAULT (2010–2016) are never read here.
            </div>
            <SendToClaude
              prefill={{
                question: `Gauntlet ${data.verdict}: ${data.root} ${data.setup.label} (${dials.play}, ${dials.tf_min}m ${dials.entry_mode}, ${dials.stop_val}/${dials.tgt_val} ${dials.size_unit})`,
                details: `${data.why} N=${S.n}, WR=${S.win_rate}%, Mean=${rFmt(S.mean_r)}, Placebo edge=${rFmt(S.placebo?.edge_r)} (p=${S.placebo?.p_value}), Years=${S.years_pos}/${S.years_n}, ex-top5=${S.ex_top5_r}R.`,
                source: 'multi-year-gauntlet',
                config: dials,
              }}
            />
          </div>
        </>
      )}
    </div>
  );
}
