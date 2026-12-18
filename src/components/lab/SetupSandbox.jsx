import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, subBox, smallText, Pill, KpiTile, numStyle } from '../dashboard/MonitorPrimitives.jsx';
import SendToClaude from './SendToClaude.jsx';
import SandboxDials from './SandboxDials.jsx';
import SandboxCharts from './SandboxCharts.jsx';

const ALL_DOWS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri'];

const DEFAULT_DIALS = {
  book: 'all',
  family: 'ALL',
  setup: 'ALL',
  band: 'LIVE',
  session: 'ALL',
  direction: 'ALL',
  date_from: '',
  date_to: '',
  dows: ALL_DOWS,
  time_from: '',
  time_to: '',
  vix_buckets: [],
  vix_min: '',
  vix_max: '',
  vix1d_buckets: [],
  vix1d_min: '',
  vix1d_max: '',
  vix5d_buckets: [],
  pdr_buckets: [],
  pdr_min: '',
  pdr_max: '',
  adr_buckets: [],
  adr_min: '',
  adr_max: '',
  va_mig: [],
  va_acc: [],
  fee_rt: '1.0',
  contracts: '1',
  slip_ticks: '0',
  hv_slip_ticks: '0',
  vol_sizing: 'flat',
  max_trades_day: '',
  stop_after_losses: '',
  dll: '',
  profit_lock: '',
};

const usd0 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);
const usd2 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);

function buildQuery(d) {
  const p = new URLSearchParams();
  const add = (k, v) => { if (v !== '' && v != null) p.set(k, String(v)); };
  const addArr = (k, arr) => { if (arr && arr.length) p.set(k, arr.join('|')); };

  add('book', d.book);
  add('family', d.family);
  add('setup', d.setup);
  add('band', d.band);
  add('session', d.session);
  add('direction', d.direction);
  add('date_from', d.date_from);
  add('date_to', d.date_to);
  if (d.dows.length < ALL_DOWS.length) addArr('dows', d.dows);
  add('time_from', d.time_from);
  add('time_to', d.time_to);
  addArr('vix_buckets', d.vix_buckets);
  add('vix_min', d.vix_min);
  add('vix_max', d.vix_max);
  addArr('vix1d_buckets', d.vix1d_buckets);
  add('vix1d_min', d.vix1d_min);
  add('vix1d_max', d.vix1d_max);
  addArr('vix5d_buckets', d.vix5d_buckets);
  addArr('pdr_buckets', d.pdr_buckets);
  add('pdr_min', d.pdr_min);
  add('pdr_max', d.pdr_max);
  addArr('adr_buckets', d.adr_buckets);
  add('adr_min', d.adr_min);
  add('adr_max', d.adr_max);
  addArr('va_mig', d.va_mig);
  addArr('va_acc', d.va_acc);
  add('fee_rt', d.fee_rt);
  add('contracts', d.contracts);
  add('slip_ticks', d.slip_ticks);
  add('hv_slip_ticks', d.hv_slip_ticks);
  add('vol_sizing', d.vol_sizing);
  add('max_trades_day', d.max_trades_day);
  add('stop_after_losses', d.stop_after_losses);
  add('dll', d.dll);
  add('profit_lock', d.profit_lock);
  return p.toString();
}

function activeTags(d) {
  const tags = [];
  if (d.book !== 'all') tags.push({ k: 'book', label: `Book: ${d.book.toUpperCase()}`, clear: { book: 'all' } });
  if (d.family !== 'ALL') tags.push({ k: 'family', label: `Family: ${d.family.replace(/_/g, ' ')}`, clear: { family: 'ALL', setup: 'ALL' } });
  if (d.setup !== 'ALL') tags.push({ k: 'setup', label: `Setup: ${d.setup}`, clear: { setup: 'ALL' } });
  if (d.session !== 'ALL') tags.push({ k: 'session', label: `Session: ${d.session}`, clear: { session: 'ALL' } });
  if (d.direction !== 'ALL') tags.push({ k: 'dir', label: `Dir: ${d.direction}`, clear: { direction: 'ALL' } });
  if (d.date_from || d.date_to) tags.push({ k: 'dates', label: `Dates: ${d.date_from || 'start'}..${d.date_to || 'end'}`, clear: { date_from: '', date_to: '' } });
  if (d.dows.length < ALL_DOWS.length) tags.push({ k: 'dows', label: `Days: ${d.dows.join(', ') || 'none'}`, clear: { dows: ALL_DOWS } });
  if (d.time_from || d.time_to) tags.push({ k: 'time', label: `ET: ${d.time_from || '00:00'}–${d.time_to || '24:00'}`, clear: { time_from: '', time_to: '' } });
  if (d.vix_buckets.length) tags.push({ k: 'vixb', label: `VIX: ${d.vix_buckets.map((x) => x.replace(' third', '⅓')).join('/')}`, clear: { vix_buckets: [] } });
  if (d.vix_min || d.vix_max) tags.push({ k: 'vixr', label: `VIX ${d.vix_min || '–'}..${d.vix_max || '–'}`, clear: { vix_min: '', vix_max: '' } });
  if (d.vix1d_buckets.length) tags.push({ k: 'v1b', label: `VIX1D/VIX: ${d.vix1d_buckets.map((x) => x.replace(' third', '⅓')).join('/')}`, clear: { vix1d_buckets: [] } });
  if (d.vix1d_min || d.vix1d_max) tags.push({ k: 'v1r', label: `VIX1D/VIX ${d.vix1d_min || '–'}..${d.vix1d_max || '–'}`, clear: { vix1d_min: '', vix1d_max: '' } });
  if (d.pdr_buckets.length) tags.push({ k: 'pdrb', label: `PriorRange: ${d.pdr_buckets.map((x) => x.replace(' third', '⅓')).join('/')}`, clear: { pdr_buckets: [] } });
  if (d.pdr_min || d.pdr_max) tags.push({ k: 'pdrr', label: `PriorRange ${d.pdr_min || '–'}..${d.pdr_max || '–'}x`, clear: { pdr_min: '', pdr_max: '' } });
  if (d.adr_buckets.length) tags.push({ k: 'adrb', label: `ADR20: ${d.adr_buckets.map((x) => x.replace(' third', '⅓')).join('/')}`, clear: { adr_buckets: [] } });
  if (d.adr_min || d.adr_max) tags.push({ k: 'adrr', label: `ADR20 ${d.adr_min || '–'}..${d.adr_max || '–'}pt`, clear: { adr_min: '', adr_max: '' } });
  if (d.vix5d_buckets.length) tags.push({ k: 'v5d', label: `VIX 5d: ${d.vix5d_buckets.map((x) => x.replace(' third', '⅓')).join('/')}`, clear: { vix5d_buckets: [] } });
  if (d.va_mig.length) tags.push({ k: 'vam', label: `4H VA: ${d.va_mig.join('/')}`, clear: { va_mig: [] } });
  if (d.va_acc.length) tags.push({ k: 'vaa', label: `4H Acc: ${d.va_acc.join('/')}`, clear: { va_acc: [] } });
  if (Number(d.slip_ticks) > 0) tags.push({ k: 'slip', label: `Slip +${d.slip_ticks}t`, clear: { slip_ticks: '0' } });
  if (Number(d.hv_slip_ticks) > 0) tags.push({ k: 'hvslip', label: `HiVol Slip +${d.hv_slip_ticks}t`, clear: { hv_slip_ticks: '0' } });
  if (d.vol_sizing !== 'flat') tags.push({ k: 'vs', label: `Sizing: ${d.vol_sizing}`, clear: { vol_sizing: 'flat' } });
  if (d.max_trades_day) tags.push({ k: 'mtd', label: `Max ${d.max_trades_day}/day`, clear: { max_trades_day: '' } });
  if (d.stop_after_losses) tags.push({ k: 'sal', label: `Stop after ${d.stop_after_losses}L`, clear: { stop_after_losses: '' } });
  if (d.dll) tags.push({ k: 'dll', label: `DLL $${d.dll}`, clear: { dll: '' } });
  if (d.profit_lock) tags.push({ k: 'pl', label: `Lock +$${d.profit_lock}`, clear: { profit_lock: '' } });
  return tags;
}

export default function SetupSandbox({ visible }) {
  const [meta, setMeta] = useState(null);
  const [dials, setDials] = useState(DEFAULT_DIALS);
  const [data, setData] = useState(null);
  const [st, setSt] = useState({ busy: false, err: null });
  const abortRef = useRef(null);

  const setDial = useCallback((patch) => {
    setDials((prev) => ({ ...prev, ...patch }));
  }, []);

  useEffect(() => {
    if (!visible || meta) return;
    fetch(`${API_URL}/lab/q/sandbox_meta`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status === 404 ? 'Sandbox API not live yet: needs a server & lab-query restart' : `HTTP ${r.status}`))))
      .then(setMeta)
      .catch((e) => setSt({ busy: false, err: e.message }));
  }, [visible, meta]);

  useEffect(() => {
    if (!visible || !meta) return undefined;
    const t = setTimeout(() => {
      if (abortRef.current) abortRef.current.abort();
      const ctl = new AbortController();
      abortRef.current = ctl;
      setSt((s) => ({ ...s, busy: true, err: null }));
      const qs = buildQuery(dials);
      fetch(`${API_URL}/lab/q/sandbox?${qs}`, { cache: 'no-store', signal: ctl.signal })
        .then(async (r) => {
          const j = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
          return j;
        })
        .then((j) => setData(j))
        .then(() => setSt({ busy: false, err: null }))
        .catch((e) => {
          if (e.name === 'AbortError') return;
          setSt({ busy: false, err: e.message });
        });
    }, 180);
    return () => clearTimeout(t);
  }, [visible, meta, dials]);

  const onQuickFilter = useCallback((kind, val) => {
    setDials((prev) => {
      if (kind === 'dow') {
        const onlyThis = prev.dows.length === 1 && prev.dows[0] === val;
        return { ...prev, dows: onlyThis ? ALL_DOWS : [val] };
      }
      if (kind === 'hour') {
        const hh = parseInt(val.slice(0, 2), 10);
        const from = `${String(hh).padStart(2, '0')}:00`;
        const to = `${String((hh + 1) % 24).padStart(2, '0')}:00`;
        const same = prev.time_from === from && prev.time_to === to;
        return { ...prev, time_from: same ? '' : from, time_to: same ? '' : to };
      }
      if (kind === 'setup') return { ...prev, setup: prev.setup === val ? 'ALL' : val };
      if (kind === 'sess_dir') {
        const [sess, dir] = val.split(' ');
        const same = prev.session === sess && prev.direction === dir;
        return { ...prev, session: same ? 'ALL' : sess, direction: same ? 'ALL' : dir };
      }
      if (['vix_buckets', 'vix1d_buckets', 'pdr_buckets', 'adr_buckets', 'va_mig'].includes(kind)) {
        const cur = prev[kind] || [];
        return { ...prev, [kind]: cur.includes(val) ? cur.filter((x) => x !== val) : [...cur, val] };
      }
      return prev;
    });
  }, []);

  const tags = useMemo(() => activeTags(dials), [dials]);
  const B = data?.baseline;
  const D = data?.dialed;
  const sp = data?.splits;
  const dl = data?.delta;

  const summaryTitle = `${dials.setup !== 'ALL' ? dials.setup : (dials.family !== 'ALL' ? dials.family.replace(/_/g, ' ') : 'All Setups')} (${dials.book.toUpperCase()})`;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <SandboxDials meta={meta} dials={dials} setDial={setDial} onReset={() => setDials(DEFAULT_DIALS)} />

      {/* ACTIVE DIALS STRIP */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', minHeight: 28 }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: MC.text }}>{summaryTitle}</span>
        {tags.map((t) => (
          <button
            key={t.k}
            type="button"
            onClick={() => setDial(t.clear)}
            title="Click to remove this filter"
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 5, padding: '2px 9px', borderRadius: 999,
              fontSize: 11.5, fontWeight: 600, cursor: 'pointer', color: MC.text,
              background: 'rgba(20,184,166,0.18)', border: '1px solid rgba(20,184,166,0.45)',
            }}
          >
            {t.label} <span style={{ color: MC.muted }}>×</span>
          </button>
        ))}
        <span style={{ ...smallText, marginLeft: 'auto', fontSize: 11.5 }}>
          {st.busy ? 'Updating…' : data ? `${data.window.from} .. ${data.window.to} · ${data.window.days} days · ${data.ms} ms` : ''}
        </span>
      </div>

      {st.err && <div style={{ fontSize: 13, color: MC.red }}>Sandbox error: {st.err}</div>}

      {/* HEADLINE KPI STRIP (BASELINE vs DIALED) */}
      {D && B && (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <KpiTile
              label="Net P&L (Dialed)"
              value={usd0(D.net)}
              color={D.net >= 0 ? MC.green : MC.red}
              sub={`Base ${usd0(B.net)} · Δ ${usd0(dl.net)} (${usd2(D.per_day)}/day)`}
            />
            <KpiTile
              label="Trades Kept"
              value={`${D.n.toLocaleString()} / ${B.n.toLocaleString()}`}
              color={D.low_n ? MC.amber : MC.text}
              sub={D.low_n ? `${dl.kept_pct}% kept · Low N (<20, not decisive)` : `${dl.kept_pct}% kept across ${D.days} days`}
            />
            <KpiTile
              label="Win Rate & Avg W/L"
              value={D.win_rate != null ? `${D.win_rate}%` : '--'}
              color={(D.win_rate ?? 0) >= 50 ? MC.green : MC.light}
              sub={`Base ${B.win_rate ?? '--'}% · W ${usd0(D.avg_win)} / L ${usd0(D.avg_loss)}`}
            />
            <KpiTile
              label="Expectancy ($/Trade)"
              value={usd2(D.per_trade)}
              color={(D.per_trade ?? 0) >= 0 ? MC.green : MC.red}
              sub={D.boot?.ci90_lo != null ? `90% CI ${usd2(D.boot.ci90_lo)}..${usd2(D.boot.ci90_hi)} · p=${D.boot.p_value}` : `Base ${usd2(B.per_trade)}`}
            />
            <KpiTile
              label="Profit Factor & Max DD"
              value={D.profit_factor != null ? `PF ${D.profit_factor}` : '--'}
              color={(D.profit_factor ?? 0) >= 1.2 ? MC.green : (D.profit_factor ?? 0) >= 1 ? MC.amber : MC.red}
              sub={`Max DD ${usd0(-D.max_dd)} (Base ${usd0(-B.max_dd)}) · Sharpe ${D.sharpe_ann ?? '--'}`}
            />
            <KpiTile
              label="Lucid Eval ($2k / $3k)"
              value={`${D.prop_eval.passes}P / ${D.prop_eval.busts}B`}
              color={D.prop_eval.passes > D.prop_eval.busts ? MC.green : D.prop_eval.busts > 0 ? MC.red : MC.muted}
              sub={`Base ${B.prop_eval.passes}P / ${B.prop_eval.busts}B · w/o best day ${usd0(D.jackknife_net)}`}
            />
          </div>

          {/* STABILITY & RTH/GLOBEX CHECK STRIP */}
          <div style={{ ...subBox, display: 'flex', flexWrap: 'wrap', gap: 14, alignItems: 'center', fontSize: 12, ...numStyle }}>
            <span>
              <b style={{ color: MC.muted }}>1st / 2nd Half: </b>
              <span style={{ color: (sp.first_half.net ?? 0) >= 0 ? MC.green : MC.red }}>{usd0(sp.first_half.net)} ({sp.first_half.n})</span>
              {' / '}
              <span style={{ color: (sp.second_half.net ?? 0) >= 0 ? MC.green : MC.red }}>{usd0(sp.second_half.net)} ({sp.second_half.n})</span>
            </span>
            <span>
              <b style={{ color: MC.muted }}>Pre / Post 10-12: </b>
              <span style={{ color: (sp.pre_confound.net ?? 0) >= 0 ? MC.green : MC.red }}>{usd0(sp.pre_confound.net)} ({sp.pre_confound.n})</span>
              {' / '}
              <span style={{ color: (sp.post_confound.net ?? 0) >= 0 ? MC.green : MC.red }}>{usd0(sp.post_confound.net)} ({sp.post_confound.n})</span>
            </span>
            <span>
              <b style={{ color: MC.muted }}>RTH / Globex: </b>
              <span style={{ color: (sp.rth.net ?? 0) >= 0 ? MC.green : MC.red }}>RTH {usd0(sp.rth.net)} ({sp.rth.n})</span>
              {' · '}
              <span style={{ color: (sp.globex.net ?? 0) >= 0 ? MC.green : MC.red }}>GBX {usd0(sp.globex.net)} ({sp.globex.n})</span>
            </span>
            <span style={{ marginLeft: 'auto', color: MC.muted }}>
              Avg MFE <b style={{ color: MC.green }}>{D.avg_mfe ?? '--'}pt</b> · MAE <b style={{ color: MC.red }}>{D.avg_mae ?? '--'}pt</b>
            </span>
            {dl.boot?.p_value != null && (
              <Pill color={dl.net > 0 && dl.boot.p_value <= 0.10 ? MC.green : MC.muted}>
                Δ vs Base p={dl.boot.p_value}
              </Pill>
            )}
          </div>

          <SandboxCharts data={data} dials={dials} onQuickFilter={onQuickFilter} />

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={smallText}>
              Explore sandbox over non-blind RECENT fires (no sealed year, no blind forward outcomes). Any edge spotted here is a hypothesis — test it formally before trading it.
            </div>
            <SendToClaude
              prefill={{
                question: `Test this setup rule from Setup Sandbox: ${summaryTitle} (${tags.map((t) => t.label).join(', ') || 'baseline'})`,
                details: `Sandbox read (${data.window.from}..${data.window.to}): Net ${usd0(D.net)} vs Base ${usd0(B.net)}, N=${D.n}/${B.n}, WR ${D.win_rate}%, Expectancy ${usd2(D.per_trade)} (90% CI ${usd2(D.boot?.ci90_lo)}..${usd2(D.boot?.ci90_hi)}, p=${D.boot?.p_value}), PF ${D.profit_factor}, Max DD ${usd0(-D.max_dd)}.`,
                source: 'setup-sandbox',
                config: dials,
              }}
            />
          </div>
        </>
      )}
    </div>
  );
}
