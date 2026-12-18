import React, { useState } from 'react';
import {
  ResponsiveContainer, ComposedChart, Line, BarChart, Bar, Cell, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine,
} from 'recharts';
import { MC, subBox, smallText, Pill, numStyle } from '../dashboard/MonitorPrimitives.jsx';

const usd0 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);
const usd2 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);

const tabBtn = (on) => ({
  minHeight: 30,
  padding: '3px 11px',
  borderRadius: 8,
  fontSize: 12,
  fontWeight: 700,
  cursor: 'pointer',
  color: on ? MC.text : MC.muted,
  background: on ? 'rgba(20,184,166,0.2)' : 'transparent',
  border: `1px solid ${on ? 'rgba(20,184,166,0.55)' : 'rgba(148,163,184,0.22)'}`,
});

const TT_STYLE = { background: '#0f172a', border: '1px solid #334155', borderRadius: 8, fontSize: 12, color: MC.text };

function BreakdownBars({ rows, metric, onBarClick, height = 210, emptyMsg = 'No trades match the current dials.' }) {
  if (!rows?.length) return <div style={{ ...smallText, padding: 12 }}>{emptyMsg}</div>;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: MC.muted }} />
        <YAxis tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(v) => (metric === 'wr' ? `${v}%` : `$${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}`)} width={56} />
        <Tooltip
          contentStyle={TT_STYLE}
          formatter={(v, name, item) => {
            const p = item?.payload;
            if (!p) return [v, name];
            return [`${usd0(p.net)} total · ${usd2(p.avg)}/tr · ${p.wr}% WR · PF ${p.pf ?? '--'} · N=${p.n}`, p.label];
          }}
          labelFormatter={() => ''}
        />
        <ReferenceLine y={metric === 'wr' ? 50 : 0} stroke="#475569" strokeDasharray="3 3" />
        <Bar dataKey={metric} radius={[4, 4, 0, 0]} cursor={onBarClick ? 'pointer' : 'default'} onClick={(d) => onBarClick && d?.label && onBarClick(d.label)}>
          {rows.map((r, i) => {
            const val = r[metric];
            const good = metric === 'wr' ? val >= 50 : val >= 0;
            return <Cell key={i} fill={good ? MC.green : MC.red} fillOpacity={0.82} />;
          })}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function VolMiniGrid({ title, rows, activeBuckets, onPick }) {
  return (
    <div style={{ ...subBox, flex: '1 1 220px', minWidth: 200 }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: MC.light, marginBottom: 6 }}>{title}</div>
      {(!rows || !rows.length) ? (
        <div style={smallText}>No data</div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
          {rows.map((r) => {
            const on = activeBuckets?.includes(r.label);
            const col = r.net >= 0 ? MC.green : MC.red;
            return (
              <button
                key={r.label}
                type="button"
                onClick={() => onPick && onPick(r.label)}
                style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8,
                  padding: '5px 8px', borderRadius: 6, cursor: onPick ? 'pointer' : 'default',
                  background: on ? 'rgba(139,92,246,0.22)' : 'rgba(15,23,42,0.5)',
                  border: `1px solid ${on ? 'rgba(139,92,246,0.65)' : 'rgba(148,163,184,0.16)'}`,
                  color: MC.text, fontSize: 12, textAlign: 'left', ...numStyle,
                }}
              >
                <span style={{ color: MC.light }}>{r.label.replace(' third', ' ⅓')}</span>
                <span style={{ color: col, fontWeight: 700 }}>{usd0(r.net)}</span>
                <span style={{ color: MC.muted, fontSize: 11.5 }}>{usd2(r.avg)}/tr · {r.wr}% · N={r.n}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function SandboxCharts({ data, dials, onQuickFilter }) {
  const [curveMode, setCurveMode] = useState('equity');
  const [bdTab, setBdTab] = useState('dow');
  const [metric, setMetric] = useState('net');
  const [periodGrain, setPeriodGrain] = useState('week');

  const curve = data?.curve || [];
  const bd = data?.breakdowns || {};
  const trades = data?.trades || [];

  const periodRows = periodGrain === 'day'
    ? curve.map((c) => ({ label: c.date.slice(5), net: c.dial_day, avg: c.dial_n ? +(c.dial_day / c.dial_n).toFixed(2) : 0, wr: c.dial_day >= 0 ? 100 : 0, n: c.dial_n, pf: null }))
    : periodGrain === 'month' ? (bd.by_month || []) : (bd.by_week || []);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* EQUITY CURVE / DRAWDOWN */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
          <div>
            <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>
              {curveMode === 'equity' ? 'Cumulative P&L Curve' : 'Underwater Drawdown'}
            </span>
            <span style={{ ...smallText, marginLeft: 8 }}>
              Baseline (dashed grey) vs Your Dials (solid teal)
            </span>
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            <button type="button" onClick={() => setCurveMode('equity')} style={tabBtn(curveMode === 'equity')}>Equity ($)</button>
            <button type="button" onClick={() => setCurveMode('dd')} style={tabBtn(curveMode === 'dd')}>Drawdown ($)</button>
          </div>
        </div>

        {curve.length === 0 ? (
          <div style={{ ...smallText, padding: 16 }}>No trades in this window.</div>
        ) : curveMode === 'equity' ? (
          <ResponsiveContainer width="100%" height={235}>
            <ComposedChart data={curve} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(d) => d.slice(5)} minTickGap={22} />
              <YAxis tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(v) => `$${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}`} width={56} />
              <Tooltip
                contentStyle={TT_STYLE}
                formatter={(v, name) => [usd0(v), name]}
                labelFormatter={(d, payload) => {
                  const p = payload?.[0]?.payload;
                  return p ? `${d} · Dialed day ${usd0(p.dial_day)} (${p.dial_n} tr) · Base day ${usd0(p.base_day)} (${p.base_n} tr)` : d;
                }}
              />
              <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
              <Line type="monotone" dataKey="base_cum" name="Baseline" stroke={MC.muted} strokeWidth={1.6} strokeDasharray="5 4" dot={false} />
              <Line type="monotone" dataKey="dial_cum" name="Your Dials" stroke={MC.teal} strokeWidth={2.4} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height={235}>
            <AreaChart data={curve} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(51,65,85,0.4)" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(d) => d.slice(5)} minTickGap={22} />
              <YAxis tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(v) => `$${Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}`} width={56} />
              <Tooltip contentStyle={TT_STYLE} formatter={(v, name) => [usd0(v), name]} />
              <ReferenceLine y={0} stroke="#475569" />
              <Area type="monotone" dataKey="base_dd" name="Baseline DD" stroke={MC.muted} fill="rgba(148,163,184,0.12)" strokeDasharray="4 4" />
              <Area type="monotone" dataKey="dial_dd" name="Dialed DD" stroke={MC.red} fill="rgba(239,68,68,0.22)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* BREAKDOWN EXPLORER */}
      <div style={subBox}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {[
              ['dow', 'Day of Week'],
              ['hour', 'Hour of Day'],
              ['vol', 'Volatility Regimes'],
              ['period', 'Timeframe (D/W/M)'],
              ['sess', 'Session × Dir'],
              ['setup', `Setups (${(bd.by_setup || []).length})`],
              ['trades', `Trades (${data?.trades_total?.toLocaleString() ?? 0})`],
            ].map(([k, label]) => (
              <button key={k} type="button" onClick={() => setBdTab(k)} style={tabBtn(bdTab === k)}>{label}</button>
            ))}
          </div>
          {['dow', 'hour', 'period', 'sess'].includes(bdTab) && (
            <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
              <span style={{ fontSize: 11.5, color: MC.muted }}>Metric:</span>
              {[['net', 'Total $'], ['avg', '$/Trade'], ['wr', 'Win %']].map(([m, label]) => (
                <button key={m} type="button" onClick={() => setMetric(m)} style={{ ...tabBtn(metric === m), minHeight: 26, fontSize: 11.5, padding: '2px 8px' }}>{label}</button>
              ))}
            </div>
          )}
        </div>

        {bdTab === 'dow' && (
          <>
            <div style={{ ...smallText, marginBottom: 4 }}>Click any day bar to isolate/toggle it in your dials.</div>
            <BreakdownBars rows={bd.by_dow} metric={metric} onBarClick={(day) => onQuickFilter('dow', day)} />
          </>
        )}

        {bdTab === 'hour' && (
          <>
            <div style={{ ...smallText, marginBottom: 4 }}>ET hour of entry. Click any hour bar to isolate that 1-hour window.</div>
            <BreakdownBars rows={bd.by_hour} metric={metric} onBarClick={(hr) => onQuickFilter('hour', hr)} height={225} />
          </>
        )}

        {bdTab === 'vol' && (
          <div>
            <div style={{ ...smallText, marginBottom: 8 }}>Causal volatility regimes (known before entry). Click any bucket row to toggle that filter.</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <VolMiniGrid title="VIX (prior close)" rows={bd.by_vix} activeBuckets={dials.vix_buckets} onPick={(b) => onQuickFilter('vix_buckets', b)} />
              <VolMiniGrid title="VIX1D / VIX Ratio" rows={bd.by_vix1d} activeBuckets={dials.vix1d_buckets} onPick={(b) => onQuickFilter('vix1d_buckets', b)} />
              <VolMiniGrid title="Prior-Day Range / 20d Med" rows={bd.by_pdr} activeBuckets={dials.pdr_buckets} onPick={(b) => onQuickFilter('pdr_buckets', b)} />
              <VolMiniGrid title="NQ ADR20 (pts)" rows={bd.by_adr} activeBuckets={dials.adr_buckets} onPick={(b) => onQuickFilter('adr_buckets', b)} />
            </div>
            {bd.by_va_mig?.length > 0 && (
              <div style={{ marginTop: 10 }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: MC.light, marginBottom: 4 }}>4H Value Area Migration</div>
                <BreakdownBars rows={bd.by_va_mig} metric="avg" height={165} onBarClick={(v) => onQuickFilter('va_mig', v)} />
              </div>
            )}
          </div>
        )}

        {bdTab === 'period' && (
          <div>
            <div style={{ display: 'flex', gap: 4, marginBottom: 6 }}>
              {[['day', 'Daily'], ['week', 'Weekly'], ['month', 'Monthly']].map(([g, label]) => (
                <button key={g} type="button" onClick={() => setPeriodGrain(g)} style={{ ...tabBtn(periodGrain === g), minHeight: 26, fontSize: 11.5 }}>{label}</button>
              ))}
            </div>
            <BreakdownBars rows={periodRows} metric={periodGrain === 'day' ? 'net' : metric} height={220} />
          </div>
        )}

        {bdTab === 'sess' && (
          <div>
            <div style={{ ...smallText, marginBottom: 6 }}>RTH and Globex always shown side by side. Click a bar to filter by Session + Direction.</div>
            <BreakdownBars rows={bd.by_session_dir} metric={metric} onBarClick={(sd) => onQuickFilter('sess_dir', sd)} height={200} />
          </div>
        )}

        {bdTab === 'setup' && (
          <div style={{ overflowX: 'auto', maxHeight: 340 }}>
            <div style={{ ...smallText, marginBottom: 6 }}>Top 30 setups by trade count inside your current selection. Click any setup name to isolate it.</div>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5, ...numStyle }}>
              <thead>
                <tr style={{ color: MC.muted, borderBottom: '1px solid rgba(148,163,184,0.2)', textAlign: 'left' }}>
                  <th style={{ padding: '5px 8px' }}>Setup</th>
                  <th style={{ padding: '5px 8px', textAlign: 'right' }}>N</th>
                  <th style={{ padding: '5px 8px', textAlign: 'right' }}>Win %</th>
                  <th style={{ padding: '5px 8px', textAlign: 'right' }}>PF</th>
                  <th style={{ padding: '5px 8px', textAlign: 'right' }}>$/Trade</th>
                  <th style={{ padding: '5px 8px', textAlign: 'right' }}>Net $</th>
                </tr>
              </thead>
              <tbody>
                {(bd.by_setup || []).map((r) => (
                  <tr key={r.label} onClick={() => onQuickFilter('setup', r.label)} style={{ borderBottom: '1px solid rgba(148,163,184,0.08)', cursor: 'pointer' }}>
                    <td style={{ padding: '5px 8px', color: '#60a5fa', fontWeight: 600 }}>{r.label}</td>
                    <td style={{ padding: '5px 8px', textAlign: 'right', color: MC.light }}>{r.n}</td>
                    <td style={{ padding: '5px 8px', textAlign: 'right', color: r.wr >= 50 ? MC.green : MC.light }}>{r.wr}%</td>
                    <td style={{ padding: '5px 8px', textAlign: 'right', color: (r.pf ?? 0) >= 1.2 ? MC.green : MC.light }}>{r.pf ?? '--'}</td>
                    <td style={{ padding: '5px 8px', textAlign: 'right', color: r.avg >= 0 ? MC.green : MC.red }}>{usd2(r.avg)}</td>
                    <td style={{ padding: '5px 8px', textAlign: 'right', fontWeight: 700, color: r.net >= 0 ? MC.green : MC.red }}>{usd0(r.net)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {bdTab === 'trades' && (
          <div style={{ overflowX: 'auto', maxHeight: 360 }}>
            <div style={{ ...smallText, marginBottom: 6 }}>Showing newest {trades.length} of {data?.trades_total?.toLocaleString() ?? 0} matching trades.</div>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, ...numStyle }}>
              <thead>
                <tr style={{ color: MC.muted, borderBottom: '1px solid rgba(148,163,184,0.2)', textAlign: 'left' }}>
                  <th style={{ padding: '4px 6px' }}>Date</th>
                  <th style={{ padding: '4px 6px' }}>ET</th>
                  <th style={{ padding: '4px 6px' }}>Setup</th>
                  <th style={{ padding: '4px 6px' }}>Sess</th>
                  <th style={{ padding: '4px 6px' }}>Dir</th>
                  <th style={{ padding: '4px 6px' }}>Outcome</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>Net $</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>MFE</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>MAE</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>VIX</th>
                  <th style={{ padding: '4px 6px', textAlign: 'right' }}>ADR20</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t) => (
                  <tr key={t.id} style={{ borderBottom: '1px solid rgba(148,163,184,0.08)' }}>
                    <td style={{ padding: '4px 6px', color: MC.light, whiteSpace: 'nowrap' }}>{t.date} {t.dow}</td>
                    <td style={{ padding: '4px 6px', color: MC.muted }}>{t.time}</td>
                    <td style={{ padding: '4px 6px', color: MC.text, maxWidth: 210, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={t.setup}>{t.setup}</td>
                    <td style={{ padding: '4px 6px', color: MC.muted }}>{t.session}</td>
                    <td style={{ padding: '4px 6px', color: t.dir === 'LONG' ? MC.green : MC.red, fontWeight: 600 }}>{t.dir}</td>
                    <td style={{ padding: '4px 6px' }}>
                      <Pill color={t.outcome === 'TARGET_HIT' ? MC.green : t.outcome === 'STOP_HIT' ? MC.red : MC.amber}>
                        {t.outcome.replace('_HIT', '').replace('TIME_', '')}
                      </Pill>
                    </td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', fontWeight: 700, color: t.net >= 0 ? MC.green : MC.red }}>{usd2(t.net)}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.green }}>{t.mfe ?? '--'}</td>
                    <td style={{ padding: '4px 6px', textAlign: 'right', color: MC.red }}>{t.mae ?? '--'}</td>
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
