import React, { useMemo, useState } from 'react';
import { MC, subBox, smallText, numStyle } from '../dashboard/MonitorPrimitives.jsx';

const TIME_PRESETS = [
  { id: 'all', label: 'All Hours', from: '', to: '' },
  { id: 'rth_open', label: 'Open 9:30–10:30', from: '09:30', to: '10:30' },
  { id: 'rth_am', label: 'Morning 9:30–12:00', from: '09:30', to: '12:00' },
  { id: 'rth_mid', label: 'Midday 12–14', from: '12:00', to: '14:00' },
  { id: 'rth_pm', label: 'Afternoon 14–16', from: '14:00', to: '16:00' },
  { id: 'gbx_asia', label: 'Asia 18–02', from: '18:00', to: '02:00' },
  { id: 'gbx_lon', label: 'London 02–08:30', from: '02:00', to: '08:30' },
  { id: 'gbx_pre', label: 'Pre-Mkt 8:30–9:30', from: '08:30', to: '09:30' },
];

const VOL_SIZING = [
  { id: 'flat', label: 'Flat 1x' },
  { id: 'half_hv', label: '0.5x High Vol' },
  { id: 'inv_adr', label: 'Inverse ADR' },
  { id: 'double_lv', label: '2x Low Vol' },
];

const chipStyle = (on, accent = MC.teal) => ({
  minHeight: 30,
  padding: '3px 10px',
  borderRadius: 999,
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  color: on ? MC.text : MC.muted,
  background: on ? `${accent}33` : 'transparent',
  border: `1px solid ${on ? `${accent}99` : 'rgba(148,163,184,0.28)'}`,
  whiteSpace: 'nowrap',
});

const inputStyle = {
  height: 30,
  fontSize: 12.5,
  borderRadius: 7,
  background: 'rgba(15,23,42,0.85)',
  color: MC.text,
  border: '1px solid rgba(148,163,184,0.3)',
  padding: '0 8px',
  ...numStyle,
};

const lbl = { fontSize: 11, fontWeight: 700, color: MC.muted, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 4 };

function shiftDate(iso, days) {
  if (!iso) return '';
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

function toggleInList(arr, val) {
  return arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val];
}

function BucketRow({ title, hint, selected, onToggle, minVal, maxVal, onMin, onMax, thirds }) {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, padding: '5px 0', borderTop: '1px solid rgba(148,163,184,0.1)' }}>
      <div style={{ minWidth: 165 }}>
        <div style={{ fontSize: 12.5, fontWeight: 600, color: MC.light }}>{title}</div>
        {hint && <div style={{ fontSize: 11, color: MC.muted }}>{hint}</div>}
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
        {thirds.map((b) => (
          <button key={b} type="button" onClick={() => onToggle(b)} style={chipStyle(selected.includes(b), MC.purple)}>
            {b.replace(' third', ' ⅓')}
          </button>
        ))}
      </div>
      {onMin && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginLeft: 'auto' }}>
          <input type="number" step="any" placeholder="Min" value={minVal} onChange={(e) => onMin(e.target.value)} style={{ ...inputStyle, width: 72 }} aria-label={`${title} min`} />
          <span style={{ fontSize: 11, color: MC.muted }}>–</span>
          <input type="number" step="any" placeholder="Max" value={maxVal} onChange={(e) => onMax(e.target.value)} style={{ ...inputStyle, width: 72 }} aria-label={`${title} max`} />
        </div>
      )}
    </div>
  );
}

export default function SandboxDials({ meta, dials, setDial, onReset }) {
  const [setupSearch, setSetupSearch] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);

  const visibleSetups = useMemo(() => {
    const all = meta?.setups || [];
    const byFam = dials.family === 'ALL' ? all : all.filter((s) => s.family === dials.family);
    const q = setupSearch.trim().toLowerCase();
    if (!q) return byFam;
    return byFam.filter((s) => s.id.toLowerCase().includes(q) || s.family.toLowerCase().includes(q));
  }, [meta, dials.family, setupSearch]);

  const dows = meta?.dows || ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri'];
  const thirds = meta?.thirds || ['Low third', 'Middle third', 'High third'];
  const rng = meta?.ranges || {};
  const maxD = meta?.date_max || '';
  const minD = meta?.date_min || '';

  const applyDatePreset = (from, to) => {
    setDial({ date_from: from, date_to: to });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* 1. SETUP & UNIVERSE */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
          <div style={lbl}>1. Pick Setup &amp; Universe</div>
          <button type="button" onClick={onReset} style={{ ...chipStyle(false), fontSize: 11.5, minHeight: 26, padding: '2px 10px' }}>Reset all dials</button>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          {[
            ['all', `All Real Fires (${meta?.total_fires?.toLocaleString() ?? '…'})`],
            ['b0', `B0 Live Book (${meta?.b0_fires?.toLocaleString() ?? '…'})`],
            ['active', 'Active Only'],
            ['shadow', 'Shadow Only'],
          ].map(([id, label]) => (
            <button key={id} type="button" onClick={() => setDial({ book: id })} style={chipStyle(dials.book === id)}>
              {label}
            </button>
          ))}
          <span style={{ width: 8 }} />
          <span style={{ fontSize: 12, color: MC.muted }}>Fill band:</span>
          {[['LIVE', 'LIVE'], ['S', 'Strict'], ['R', 'Relaxed']].map(([id, label]) => (
            <button key={id} type="button" onClick={() => setDial({ band: id })} style={chipStyle(dials.band === id, MC.blue)}>
              {label}
            </button>
          ))}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 8, marginTop: 8 }}>
          <div>
            <div style={{ fontSize: 11.5, color: MC.muted, marginBottom: 3 }}>Setup Family</div>
            <select value={dials.family} onChange={(e) => setDial({ family: e.target.value, setup: 'ALL' })} style={{ ...inputStyle, width: '100%' }}>
              {(meta?.families || [{ id: 'ALL', count: 0 }]).map((f) => (
                <option key={f.id} value={f.id}>{f.id === 'ALL' ? `All families (${f.count})` : `${f.id.replace(/_/g, ' ')} (${f.count})`}</option>
              ))}
            </select>
          </div>
          <div>
            <div style={{ fontSize: 11.5, color: MC.muted, marginBottom: 3 }}>Specific Setup ({visibleSetups.length} matching)</div>
            <div style={{ display: 'flex', gap: 4 }}>
              <input type="text" placeholder="Search setup…" value={setupSearch} onChange={(e) => setSetupSearch(e.target.value)} style={{ ...inputStyle, width: 115 }} aria-label="Search setups" />
              <select value={dials.setup} onChange={(e) => setDial({ setup: e.target.value })} style={{ ...inputStyle, flex: 1, minWidth: 140 }}>
                <option value="ALL">All setups in family</option>
                {visibleSetups.map((s) => (
                  <option key={s.id} value={s.id}>{s.id} ({s.count})</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <div style={{ fontSize: 11.5, color: MC.muted, marginBottom: 3 }}>Session &amp; Direction</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {['ALL', 'RTH', 'GLOBEX'].map((s) => (
                <button key={s} type="button" onClick={() => setDial({ session: s })} style={chipStyle(dials.session === s, MC.teal)}>
                  {s === 'ALL' ? 'Both' : s}
                </button>
              ))}
              <span style={{ width: 4 }} />
              {['ALL', 'LONG', 'SHORT'].map((d) => (
                <button key={d} type="button" onClick={() => setDial({ direction: d })} style={chipStyle(dials.direction === d, d === 'LONG' ? MC.green : d === 'SHORT' ? MC.red : MC.teal)}>
                  {d === 'ALL' ? 'L+S' : d}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* 2. TIMEFRAME, DAYS & TIME OF DAY */}
      <div style={subBox}>
        <div style={lbl}>2. Timeframe, Days of Week &amp; Time of Day (ET)</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center' }}>
          <span style={{ fontSize: 12, color: MC.muted }}>Window:</span>
          {[
            ['All', '', ''],
            ['30d', shiftDate(maxD, 30), maxD],
            ['60d', shiftDate(maxD, 60), maxD],
            ['90d', shiftDate(maxD, 90), maxD],
            ['Pre 10-12', minD, '2026-10-11'],
            ['Post 10-12', '2026-10-12', maxD],
            ['Forward', meta?.forward_start || '2026-11-16', maxD],
          ].map(([label, f, t]) => {
            const on = dials.date_from === f && dials.date_to === t;
            return (
              <button key={label} type="button" onClick={() => applyDatePreset(f, t)} style={chipStyle(on, MC.blue)}>
                {label}
              </button>
            );
          })}
          <input type="date" value={dials.date_from} onChange={(e) => setDial({ date_from: e.target.value })} style={{ ...inputStyle, marginLeft: 'auto' }} aria-label="Start date" />
          <span style={{ fontSize: 11, color: MC.muted }}>to</span>
          <input type="date" value={dials.date_to} onChange={(e) => setDial({ date_to: e.target.value })} style={inputStyle} aria-label="End date" />
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center', marginTop: 8 }}>
          <span style={{ fontSize: 12, color: MC.muted }}>Days:</span>
          {dows.map((d) => {
            const on = dials.dows.includes(d);
            return (
              <button key={d} type="button" onClick={() => setDial({ dows: toggleInList(dials.dows, d) })} style={chipStyle(on)}>
                {d}
              </button>
            );
          })}
          <button type="button" onClick={() => setDial({ dows: [...dows] })} style={{ ...chipStyle(false), fontSize: 11, minHeight: 26, padding: '2px 8px' }}>All</button>
          <span style={{ width: 8 }} />
          <span style={{ fontSize: 12, color: MC.muted }}>ET Time:</span>
          <input type="time" value={dials.time_from} onChange={(e) => setDial({ time_from: e.target.value })} style={inputStyle} aria-label="Time from ET" />
          <span style={{ fontSize: 11, color: MC.muted }}>to</span>
          <input type="time" value={dials.time_to} onChange={(e) => setDial({ time_to: e.target.value })} style={inputStyle} aria-label="Time to ET" />
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 6 }}>
          {TIME_PRESETS.map((p) => {
            const on = dials.time_from === p.from && dials.time_to === p.to;
            return (
              <button key={p.id} type="button" onClick={() => setDial({ time_from: p.from, time_to: p.to })} style={{ ...chipStyle(on, MC.teal), fontSize: 11.5, minHeight: 26, padding: '2px 9px' }}>
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 3. VOLATILITY REGIME & MARKET CONTEXT */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
          <div style={lbl}>3. Volatility &amp; Regime Filters (causal — known before entry)</div>
          <button type="button" onClick={() => setShowAdvanced((v) => !v)} style={{ ...chipStyle(showAdvanced, MC.purple), fontSize: 11.5, minHeight: 24, padding: '1px 9px' }}>
            {showAdvanced ? 'Hide 4H VA & VIX 5d' : '+ 4H Value Area & VIX 5d'}
          </button>
        </div>

        <BucketRow
          title="VIX (prior close)"
          hint={rng.vix_level ? `${rng.vix_level.min} – ${rng.vix_level.max} (med ${rng.vix_level.p50})` : ''}
          thirds={thirds}
          selected={dials.vix_buckets}
          onToggle={(b) => setDial({ vix_buckets: toggleInList(dials.vix_buckets, b) })}
          minVal={dials.vix_min} maxVal={dials.vix_max}
          onMin={(v) => setDial({ vix_min: v })} onMax={(v) => setDial({ vix_max: v })}
        />
        <BucketRow
          title="VIX1D / VIX Ratio"
          hint={rng.vix1d_vix ? `${rng.vix1d_vix.min} – ${rng.vix1d_vix.max} (med ${rng.vix1d_vix.p50})` : ''}
          thirds={thirds}
          selected={dials.vix1d_buckets}
          onToggle={(b) => setDial({ vix1d_buckets: toggleInList(dials.vix1d_buckets, b) })}
          minVal={dials.vix1d_min} maxVal={dials.vix1d_max}
          onMin={(v) => setDial({ vix1d_min: v })} onMax={(v) => setDial({ vix1d_max: v })}
        />
        <BucketRow
          title="Prior-Day Range / 20d Med"
          hint={rng.prior_day_range ? `${rng.prior_day_range.min}x – ${rng.prior_day_range.max}x` : ''}
          thirds={thirds}
          selected={dials.pdr_buckets}
          onToggle={(b) => setDial({ pdr_buckets: toggleInList(dials.pdr_buckets, b) })}
          minVal={dials.pdr_min} maxVal={dials.pdr_max}
          onMin={(v) => setDial({ pdr_min: v })} onMax={(v) => setDial({ pdr_max: v })}
        />
        <BucketRow
          title="NQ ADR20 (pts)"
          hint={rng.adr20 ? `${Math.round(rng.adr20.min)} – ${Math.round(rng.adr20.max)} pt (med ${Math.round(rng.adr20.p50)})` : ''}
          thirds={thirds}
          selected={dials.adr_buckets}
          onToggle={(b) => setDial({ adr_buckets: toggleInList(dials.adr_buckets, b) })}
          minVal={dials.adr_min} maxVal={dials.adr_max}
          onMin={(v) => setDial({ adr_min: v })} onMax={(v) => setDial({ adr_max: v })}
        />

        {showAdvanced && (
          <div style={{ marginTop: 6, paddingTop: 6, borderTop: '1px solid rgba(148,163,184,0.15)' }}>
            <BucketRow
              title="VIX 5-Day Change"
              hint="Falling vs Spiking"
              thirds={thirds}
              selected={dials.vix5d_buckets}
              onToggle={(b) => setDial({ vix5d_buckets: toggleInList(dials.vix5d_buckets, b) })}
            />
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center', marginTop: 6 }}>
              <span style={{ fontSize: 12, color: MC.light, minWidth: 165 }}>4H Value Migration:</span>
              {(meta?.va_migrations || []).map((v) => (
                <button key={v} type="button" onClick={() => setDial({ va_mig: toggleInList(dials.va_mig, v) })} style={{ ...chipStyle(dials.va_mig.includes(v), MC.purple), fontSize: 11.5, minHeight: 26 }}>
                  {v.replace(/_/g, ' ')}
                </button>
              ))}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center', marginTop: 6 }}>
              <span style={{ fontSize: 12, color: MC.light, minWidth: 165 }}>4H Value Acceptance:</span>
              {(meta?.va_acceptances || []).map((v) => (
                <button key={v} type="button" onClick={() => setDial({ va_acc: toggleInList(dials.va_acc, v) })} style={{ ...chipStyle(dials.va_acc.includes(v), MC.purple), fontSize: 11.5, minHeight: 26 }}>
                  {v}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* 4. VOLATILITY EXECUTION ASSUMPTIONS, SIZING & DAILY RISK */}
      <div style={subBox}>
        <div style={lbl}>4. Volatility Assumptions, Execution Costs &amp; Daily Risk Rules</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Fee ($/RT)
            <select value={dials.fee_rt} onChange={(e) => setDial({ fee_rt: e.target.value })} style={inputStyle}>
              <option value="1.0">Lucid ($1)</option>
              <option value="2.0">Sim1 ($2)</option>
              <option value="0">Zero ($0)</option>
            </select>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Contracts
            <input type="number" min="0.25" max="20" step="1" value={dials.contracts} onChange={(e) => setDial({ contracts: e.target.value })} style={{ ...inputStyle, width: 58 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Extra Slippage (ticks/side)
            <select value={dials.slip_ticks} onChange={(e) => setDial({ slip_ticks: e.target.value })} style={inputStyle}>
              {[0, 1, 2, 4, 6].map((t) => <option key={t} value={String(t)}>{t}t (${t}/RT)</option>)}
            </select>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.amber }}>
            High-Vol Extra Slip
            <select value={dials.hv_slip_ticks} onChange={(e) => setDial({ hv_slip_ticks: e.target.value })} style={inputStyle}>
              {[0, 1, 2, 4, 6].map((t) => <option key={t} value={String(t)}>+{t}t in High Vol</option>)}
            </select>
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 12, color: MC.light }}>Vol Sizing:</span>
            {VOL_SIZING.map((v) => (
              <button key={v.id} type="button" onClick={() => setDial({ vol_sizing: v.id })} style={{ ...chipStyle(dials.vol_sizing === v.id, MC.amber), fontSize: 11.5, minHeight: 26 }}>
                {v.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginTop: 8, paddingTop: 8, borderTop: '1px solid rgba(148,163,184,0.1)' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Max Trades/Day
            <input type="number" min="1" placeholder="Off" value={dials.max_trades_day} onChange={(e) => setDial({ max_trades_day: e.target.value })} style={{ ...inputStyle, width: 66 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Stop After Losses
            <input type="number" min="1" placeholder="Off" value={dials.stop_after_losses} onChange={(e) => setDial({ stop_after_losses: e.target.value })} style={{ ...inputStyle, width: 66 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Daily Loss Limit ($)
            <input type="number" min="50" step="50" placeholder="Off" value={dials.dll} onChange={(e) => setDial({ dll: e.target.value })} style={{ ...inputStyle, width: 78 }} />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: MC.light }}>
            Profit Lock ($)
            <input type="number" min="50" step="50" placeholder="Off" value={dials.profit_lock} onChange={(e) => setDial({ profit_lock: e.target.value })} style={{ ...inputStyle, width: 78 }} />
          </label>
          <span style={{ ...smallText, fontSize: 11.5, marginLeft: 'auto' }}>1 MNQ tick = $0.50/side ($1.00/RT) · Inverse ADR scales vs causal 250d median ADR20</span>
        </div>
      </div>
    </div>
  );
}
