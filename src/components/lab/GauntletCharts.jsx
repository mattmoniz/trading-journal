import React, { useState } from 'react';
import {
  ResponsiveContainer, ComposedChart, Line, BarChart, Bar, Cell, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine,
} from 'recharts';
import { MC, subBox, smallText, Pill, numStyle } from '../dashboard/MonitorPrimitives.jsx';

const rFmt = (v) => (v == null ? '--' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(3)} R`);
const usd0 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);

const tabBtn = (on) => ({
  minHeight: 28,
  padding: '2px 10px',
  borderRadius: 8,
  fontSize: 12,
  fontWeight: 700,
  cursor: 'pointer',
  color: on ? MC.text : MC.muted,
  background: on ? 'rgba(20,184,166,0.2)' : 'transparent',
  border: `1px solid ${on ? 'rgba(20,184,166,0.55)' : 'rgba(148,163,184,0.22)'}`,
});

const TT = { background: '#0f172a', border: '1px solid #334155', borderRadius: 8, fontSize: 12, color: MC.text };

function BdChart({ rows, unit, onPick, height = 205 }) {
  if (!rows?.length) return <div style={{ ...smallText, padding: 12 }}>No trades in this slice.</div>;
  const key = unit === 'usd' ? 'net_usd' : 'sum_r';
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: MC.muted }} />
        <YAxis
          tick={{ fontSize: 11, fill: MC.muted }}
          width={56}
          tickFormatter={(v) => (unit === 'usd' ? `$${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}` : `${v}R`)}
        />
        <Tooltip
          contentStyle={TT}
          formatter={(v, name, item) => {
            const p = item?.payload;
            if (!p) return [v, name];
            const pl = p.placebo_r != null ? ` · placebo ${rFmt(p.placebo_r)}/tr` : '';
            return [`${p.sum_r >= 0 ? '+' : ''}${p.sum_r} R (${rFmt(p.mean_r)}/tr) · ${usd0(p.net_usd)} · ${p.wr}% WR · N=${p.n}${pl}`, p.label];
          }}
          labelFormatter={() => ''}
        />
        <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
        <Bar dataKey={key} radius={[4, 4, 0, 0]} cursor={onPick ? 'pointer' : 'default'} onClick={(d) => onPick && d?.label && onPick(d.label)}>
          {rows.map((r, i) => <Cell key={i} fill={(r[key] ?? 0) >= 0 ? MC.green : MC.red} fillOpacity={0.82} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function VolCard({ title, rows, active, onPick, unit }) {
  return (
    <div style={{ ...subBox, flex: '1 1 220px', minWidth: 200 }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: MC.light, marginBottom: 6 }}>{title}</div>
      {!rows?.length ? <div style={smallText}>No data</div> : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
          {rows.map((r) => {
            const on = active?.includes(r.label);
            const val = unit === 'usd' ? usd0(r.net_usd) : `${r.sum_r >= 0 ? '+' : ''}${r.sum_r} R`;
            return (
              <button
                key={r.label}
                type="button"
                onClick={() => onPick && onPick(r.label)}
                style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6,
                  padding: '5px 8px', borderRadius: 6, cursor: onPick ? 'pointer' : 'default',
                  background: on ? 'rgba(139,92,246,0.22)' : 'rgba(15,23,42,0.5)',
                  border: `1px solid ${on ? 'rgba(139,92,246,0.65)' : 'rgba(148,163,184,0.16)'}`,
                  color: MC.text, fontSize: 12, ...numStyle,
                }}
              >
                <span style={{ color: MC.light }}>{r.label.replace(' third', ' ⅓')}</span>
                <span style={{ color: r.sum_r >= 0 ? MC.green : MC.red, fontWeight: 700 }}>{val}</span>
                <span style={{ color: MC.muted, fontSize: 11 }}>{rFmt(r.mean_r)} · {r.wr}% · N={r.n}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function GauntletCharts({ data, unit, setUnit, dials, onQuickFilter }) {
  const [curveMode, setCurveMode] = useState('equity');
  const [bdTab, setBdTab] = useState('year');

  const curve = data?.curve || [];
  const bd = data?.breakdowns || {};
  const trades = data?.trades || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* 9-YEAR EQUITY CURVE vs PLACEBO */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
          <div>
            <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>
              {curveMode === 'equity' ? '9-Year Cumulative Curve (Monthly)' : '9-Year Underwater Drawdown'}
            </span>
            <span style={{ ...smallText, marginLeft: 8 }}>
              {unit === 'r' ? 'Your Setup (teal, in R = pts/ADR20) vs Coin-Flip Placebo (dashed grey)' : `Your Setup (teal, $ per 1 ${data?.symbol || 'micro'})`}
            </span>
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            <button type="button" onClick={() => setUnit('r')} style={tabBtn(unit === 'r')}>R (Vol-Norm)</button>
            <button type="button" onClick={() => setUnit('usd')} style={tabBtn(unit === 'usd')}>$ Micro</button>
            <span style={{ width: 4 }} />
            <button type="button" onClick={() => setCurveMode('equity')} style={tabBtn(curveMode === 'equity')}>Curve</button>
            <button type="button" onClick={() => setCurveMode('dd')} style={tabBtn(curveMode === 'dd')}>Drawdown</button>
          </div>
        </div>

        {curve.length === 0 ? (
          <div style={{ ...smallText, padding: 14 }}>No trades triggered with these settings.</div>
        ) : curveMode === 'equity' ? (
          <ResponsiveContainer width="100%" height={235}>
            <ComposedChart data={curve} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
              <XAxis dataKey="month" tick={{ fontSize: 11, fill: MC.muted }} minTickGap={26} />
              <YAxis
                tick={{ fontSize: 11, fill: MC.muted }}
                width={56}
                tickFormatter={(v) => (unit === 'usd' ? `$${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}` : `${v}R`)}
              />
              <Tooltip
                contentStyle={TT}
                formatter={(v, name) => [unit === 'usd' ? usd0(v) : `${Number(v).toFixed(2)} R`, name]}
                labelFormatter={(m, pl) => {
                  const p = pl?.[0]?.payload;
                  return p ? `${m} · Month: ${p.month_r >= 0 ? '+' : ''}${p.month_r} R (${usd0(p.month_usd)}) · ${p.n} tr` : m;
                }}
              />
              <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
              {unit === 'r' && <Line type="monotone" dataKey="pl_cum_r" name="Coin-Flip Placebo" stroke={MC.muted} strokeWidth={1.6} strokeDasharray="5 4" dot={false} />}
              <Line type="monotone" dataKey={unit === 'usd' ? 'cum_usd' : 'cum_r'} name="Your Setup" stroke={MC.teal} strokeWidth={2.4} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height={225}>
            <AreaChart data={curve} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
              <XAxis dataKey="month" tick={{ fontSize: 11, fill: MC.muted }} minTickGap={26} />
              <YAxis tick={{ fontSize: 11, fill: MC.muted }} width={56} tickFormatter={(v) => (unit === 'usd' ? `$${(v / 1000).toFixed(1)}k` : `${v}R`)} />
              <Tooltip contentStyle={TT} formatter={(v) => [unit === 'usd' ? usd0(v) : `${Number(v).toFixed(2)} R`, 'Drawdown']} />
              <ReferenceLine y={0} stroke="#475569" />
              <Area type="monotone" dataKey={unit === 'usd' ? 'dd_usd' : 'dd_r'} stroke={MC.red} fill="rgba(239,68,68,0.22)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* BREAKDOWNS */}
      <div style={subBox}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
          {[
            ['year', 'By Year (16–25)'],
            ['dow', 'Day of Week'],
            ['hour', 'Hour of Day'],
            ['vol', 'Volatility Regimes'],
            ['side', 'Long vs Short'],
            ['trades', `Sample Trades (${trades.length})`],
          ].map(([k, label]) => (
            <button key={k} type="button" onClick={() => setBdTab(k)} style={tabBtn(bdTab === k)}>{label}</button>
          ))}
        </div>

        {bdTab === 'year' && (
          <>
            <div style={{ ...smallText, marginBottom: 4 }}>Every year in EXPLORE (2016–2025). An edge that only works in 1–2 years gets shot down.</div>
            <BdChart rows={bd.by_year} unit={unit} height={215} />
          </>
        )}
        {bdTab === 'dow' && (
          <>
            <div style={{ ...smallText, marginBottom: 4 }}>Click any day bar to isolate/toggle that weekday.</div>
            <BdChart rows={bd.by_dow} unit={unit} onPick={(d) => onQuickFilter('dow', d)} />
          </>
        )}
        {bdTab === 'hour' && (
          <>
            <div style={{ ...smallText, marginBottom: 4 }}>ET hour of entry. Click any bar to isolate that 1-hour window.</div>
            <BdChart rows={bd.by_hour} unit={unit} onPick={(h) => onQuickFilter('hour', h)} />
          </>
        )}
        {bdTab === 'vol' && (
          <div>
            <div style={{ ...smallText, marginBottom: 8 }}>Causal daily volatility regimes. Click any third to toggle that filter.</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <VolCard title="VIX (prior close)" rows={bd.by_vix} active={dials.vix_buckets} onPick={(b) => onQuickFilter('vix_buckets', b)} unit={unit} />
              <VolCard title="Prior-Day Range / 20d Med" rows={bd.by_pdr} active={dials.pdr_buckets} onPick={(b) => onQuickFilter('pdr_buckets', b)} unit={unit} />
              <VolCard title={`${data?.root || 'NQ'} ADR20`} rows={bd.by_adr} active={dials.adr_buckets} onPick={(b) => onQuickFilter('adr_buckets', b)} unit={unit} />
            </div>
            {bd.by_va_mig?.length > 0 && (
              <div style={{ marginTop: 8 }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: MC.light, marginBottom: 4 }}>4H Value Area Migration</div>
                <BdChart rows={bd.by_va_mig} unit={unit} height={165} onPick={(v) => onQuickFilter('va_mig', v)} />
              </div>
            )}
          </div>
        )}
        {bdTab === 'side' && <BdChart rows={bd.by_side} unit={unit} onPick={(s) => onQuickFilter('direction', s)} height={185} />}
        {bdTab === 'trades' && (
          <div style={{ overflowX: 'auto', maxHeight: 330 }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, ...numStyle }}>
              <thead>
                <tr style={{ color: MC.muted, borderBottom: '1px solid rgba(148,163,184,0.2)', textAlign: 'left' }}>
                  <th style={{ padding: '4px 6px' }}>Date</th>
                  <th style={{ padding: '4px 6px' }}>ET</th>
                  <th style={{ padding: '4px 6px' }}>Dir</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>Entry</th>
                  <th style={{ padding: '4px 6px' }}>Exit</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>Net R</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>Net $</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>MFE</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>MAE</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>VIX</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>ADR20</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t, i) => (
                  <tr key={`${t.date}-${t.time}-${i}`} style={{ borderBottom: '1px solid rgba(148,163,184,0.08)' }}>
                    <td style={{ padding: '4px 6px', color: MC.light }}>{t.date} {t.dow}</td>
                    <td style={{ padding: '4px 6px', color: MC.muted }}>{t.time}</td>
                    <td style={{ padding: '4px 6px', color: t.dir === 'LONG' ? MC.green : MC.red, fontWeight: 600 }}>{t.dir}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.light }}>{t.entry}</td>
                    <td style={{ padding: '4px 6px' }}>
                      <Pill color={t.outcome === 'TARGET' ? MC.green : t.outcome === 'STOP' ? MC.red : MC.amber}>{t.outcome}</Pill>
                    </td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: t.net_r >= 0 ? MC.green : MC.red, fontWeight: 700 }}>{rFmt(t.net_r)}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: t.net_usd >= 0 ? MC.green : MC.red }}>{usd0(t.net_usd)}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.green }}>{t.mfe}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.red }}>{t.mae}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.muted }}>{t.vix ?? '--'}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.muted }}>{t.adr20 ?? '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
