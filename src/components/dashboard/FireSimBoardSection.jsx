import React, { useMemo, useState } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine } from 'recharts';
import NextSteps from './NextSteps.jsx';
import { MC, cardBox, subBox, smallText, CardHead, KpiTile, KvRow, Pill, ProgressBar, DetailsToggle, ShowAllList, numStyle } from './MonitorPrimitives.jsx';

// Every-fire tick simulation + hierarchical EB shrinkage leaderboard (cv-110, cv-112 tolerant of absent key).
// Display / telemetry only: places no orders, changes no stops/sizing/roster. Blind SIM_FORWARD_TEST streams show counts only.
const usd = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Number(v)).toFixed(2)}`);
const usd0 = (v) => (v == null ? 'n/a' : `${v >= 0 ? '+$' : '-$'}${Math.abs(Number(v)).toFixed(0)}`);
const tone = (v) => (v == null ? MC.text : Number(v) >= 0 ? MC.green : MC.red);
const ciStr = (ci) => (Array.isArray(ci) && ci.length === 2 ? `[${usd(ci[0])}, ${usd(ci[1])}]` : null);
const fmtTau2 = (t) => {
  if (!t || typeof t !== 'object') return null;
  const parts = ['family', 'level', 'setup']
    .filter((k) => t[k] != null)
    .map((k) => `${k} ${Number(t[k]).toFixed(2)}`);
  return parts.length ? `τ²: ${parts.join(' · ')}` : null;
};

const FAM_PALETTE = [
  '#22c55e', '#3b82f6', '#f59e0b', '#a78bfa', '#14b8a6',
  '#ec4899', '#38bdf8', '#eab308', '#fb7185', '#4ade80',
  '#60a5fa', '#f97316', '#c084fc', '#2dd4bf', '#f43f5e',
];
const TOP5_COLORS = ['#22c55e', '#10b981', '#14b8a6', '#38bdf8', '#a3e635'];
const BOT5_COLORS = ['#ef4444', '#f97316', '#f43f5e', '#fb7185', '#eab308'];

function toggleBtnStyle(active) {
  return {
    fontSize: 11.5,
    fontWeight: active ? 700 : 500,
    padding: '3px 9px',
    borderRadius: 999,
    border: `1px solid ${active ? '#60a5fa' : 'rgba(148, 163, 184, 0.28)'}`,
    background: active ? 'rgba(59, 130, 246, 0.22)' : 'transparent',
    color: active ? MC.text : MC.muted,
    cursor: 'pointer',
  };
}

function CumPnlTooltip({ active, payload, label, highlightSet }) {
  if (!active || !payload || !payload.length) return null;
  const shown = (highlightSet ? payload.filter((p) => highlightSet.has(p.dataKey)) : payload)
    .slice()
    .sort((a, b) => Number(b.value) - Number(a.value));
  return (
    <div style={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 6, padding: '6px 9px', fontSize: 11.5, ...numStyle }}>
      <div style={{ color: '#e2e8f0', fontWeight: 700, marginBottom: 3 }}>{label}</div>
      {shown.slice(0, 12).map((p) => (
        <div key={p.dataKey} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, color: p.color }}>
          <span>{p.name}</span>
          <b>{usd0(p.value)}</b>
        </div>
      ))}
    </div>
  );
}

const ZOOM_RANGES = [
  { key: '1w', label: '1W', count: 5 },
  { key: '1m', label: '1M', count: 22 },
  { key: '3m', label: '3M', count: 65 },
  { key: 'all', label: 'All', count: null },
];

function CumPnlChart({ cumPnl }) {
  const hasLive = Boolean(cumPnl?.live);
  const defaultBand = hasLive ? 'live' : (cumPnl?.headline_band || (cumPnl?.stress ? 'stress' : 'realistic'));
  const [mode, setMode] = useState('kinds'); // 'kinds' | 'families' | 'setups'
  const [band, setBand] = useState(defaultBand); // 'live' | 'realistic' | 'stress'
  const [range, setRange] = useState('all'); // '1w' | '1m' | '3m' | 'all' (in-memory only)
  const activeBand = band === 'live' && !hasLive ? (cumPnl?.stress ? 'stress' : 'realistic') : band;

  const { rows, lines, legendItems, topSetups, botSetups, totalSetups, highlightSet } = useMemo(() => {
    if (!cumPnl || !Array.isArray(cumPnl.dates) || !cumPnl.dates.length) {
      return { rows: [], lines: [], legendItems: [], topSetups: [], botSetups: [], totalSetups: 0, highlightSet: null };
    }
    const allDates = cumPnl.dates;
    const zoomCount = ZOOM_RANGES.find((z) => z.key === range)?.count ?? null;
    const startIdx = zoomCount && allDates.length > zoomCount ? allDates.length - zoomCount : 0;
    const dates = startIdx > 0 ? allDates.slice(startIdx) : allDates;
    const rebase = (arr) => {
      if (!Array.isArray(arr) || !arr.length) return [];
      if (startIdx <= 0) return arr;
      const base = Number(arr[startIdx - 1] ?? 0);
      return arr.slice(startIdx).map((v) => Number(v ?? 0) - base);
    };

    const bObj = cumPnl[activeBand] || cumPnl.live || cumPnl.stress || cumPnl.realistic || {};
    const lastVal = (arr) => (Array.isArray(arr) && arr.length ? Number(arr[arr.length - 1]) : 0);

    if (mode === 'kinds') {
      const kinds = bObj.kinds || {};
      const specs = [
        { key: 'All', arr: rebase(bObj.all || []), color: MC.text, width: 2.5 },
        { key: 'MARKET_MECHANICS', arr: rebase(kinds.MARKET_MECHANICS || []), color: MC.green, width: 2.1 },
        { key: 'LEVEL', arr: rebase(kinds.LEVEL || []), color: MC.blue, width: 2.0 },
        { key: 'STRUCTURE', arr: rebase(kinds.STRUCTURE || []), color: MC.amber, width: 2.0 },
      ];
      const data = dates.map((date, i) => {
        const r = { date };
        for (const s of specs) r[s.key] = s.arr[i] ?? 0;
        return r;
      });
      const leg = specs.map((s) => ({ key: s.key, color: s.color, finalVal: lastVal(s.arr) }));
      return { rows: data, lines: specs, legendItems: leg, topSetups: [], botSetups: [], totalSetups: 0, highlightSet: null };
    }

    if (mode === 'families') {
      const fams = bObj.families || {};
      const rebased = Object.entries(fams).map(([key, arr]) => [key, rebase(arr)]);
      const sorted = rebased.sort((a, b) => lastVal(b[1]) - lastVal(a[1]) || a[0].localeCompare(b[0]));
      const specs = sorted.map(([key, arr], idx) => ({
        key,
        arr,
        color: FAM_PALETTE[idx % FAM_PALETTE.length],
        width: idx < 5 || idx >= sorted.length - 3 ? 2.0 : 1.4,
      }));
      const data = dates.map((date, i) => {
        const r = { date };
        for (const s of specs) r[s.key] = s.arr[i] ?? 0;
        return r;
      });
      const leg = specs.map((s) => ({ key: s.key, color: s.color, finalVal: lastVal(s.arr) }));
      return { rows: data, lines: specs, legendItems: leg, topSetups: [], botSetups: [], totalSetups: 0, highlightSet: null };
    }

    // 'setups': all setups as thin grey lines; top 5 / bottom 5 by final value highlighted and named
    const setups = bObj.setups || {};
    const rebased = Object.entries(setups).map(([key, arr]) => [key, rebase(arr)]);
    const sorted = rebased.sort((a, b) => lastVal(b[1]) - lastVal(a[1]) || a[0].localeCompare(b[0]));
    const top5 = sorted.slice(0, 5);
    const topKeys = new Set(top5.map(([k]) => k));
    const bot5 = sorted.slice(-5).filter(([k]) => !topKeys.has(k)).reverse();
    const colorMap = new Map();
    top5.forEach(([k], i) => colorMap.set(k, TOP5_COLORS[i % TOP5_COLORS.length]));
    bot5.forEach(([k], i) => colorMap.set(k, BOT5_COLORS[i % BOT5_COLORS.length]));

    const greySpecs = [];
    const hiSpecs = [];
    for (const [key, arr] of sorted) {
      if (colorMap.has(key)) {
        hiSpecs.push({ key, arr, color: colorMap.get(key), width: 2.0 });
      } else {
        greySpecs.push({ key, arr, color: 'rgba(148, 163, 184, 0.22)', width: 1.0 });
      }
    }
    const specs = [...greySpecs, ...hiSpecs];
    const data = dates.map((date, i) => {
      const r = { date };
      for (const s of specs) r[s.key] = s.arr[i] ?? 0;
      return r;
    });
    return {
      rows: data,
      lines: specs,
      legendItems: [],
      topSetups: top5.map(([key, arr]) => ({ key, color: colorMap.get(key), finalVal: lastVal(arr) })),
      botSetups: bot5.map(([key, arr]) => ({ key, color: colorMap.get(key), finalVal: lastVal(arr) })),
      totalSetups: sorted.length,
      highlightSet: new Set(hiSpecs.map((s) => s.key)),
    };
  }, [cumPnl, mode, activeBand, range]);

  if (!cumPnl || !rows.length) return null;

  return (
    <div style={{ ...subBox, marginBottom: 8, padding: '8px 10px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 12.5, fontWeight: 700, color: MC.text }}>Simulated cumulative P&amp;L (1 MNQ)</span>
          <button type="button" onClick={() => setMode('kinds')} style={toggleBtnStyle(mode === 'kinds')}>Kinds</button>
          <button type="button" onClick={() => setMode('families')} style={toggleBtnStyle(mode === 'families')}>Families</button>
          <button type="button" onClick={() => setMode('setups')} style={toggleBtnStyle(mode === 'setups')}>Every setup</button>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            {ZOOM_RANGES.map((z) => (
              <button key={z.key} type="button" onClick={() => setRange(z.key)} style={toggleBtnStyle(range === z.key)}>{z.label}</button>
            ))}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            {hasLive && (
              <button
                type="button"
                onClick={() => setBand('live')}
                style={toggleBtnStyle(activeBand === 'live')}
                title="LIVE: measured family/source p50 submit lag, 1-tick slip"
              >
                LIVE
              </button>
            )}
            <button
              type="button"
              onClick={() => setBand('realistic')}
              style={toggleBtnStyle(activeBand === 'realistic')}
              title="REALISTIC (fast fill): 15s delay, 1-tick slip"
            >
              Fast fill
            </button>
            <button
              type="button"
              onClick={() => setBand('stress')}
              style={toggleBtnStyle(activeBand === 'stress')}
              title="STRESS (slow fill): 90s delay, 3/4-tick slip"
            >
              Slow fill
            </button>
          </div>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={rows} margin={{ top: 4, right: 8, left: 2, bottom: 0 }}>
          <CartesianGrid stroke={MC.grid} strokeDasharray="3 3" />
          <XAxis dataKey="date" stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(d) => String(d).slice(5)} minTickGap={24} />
          <YAxis stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} width={58} tickFormatter={(v) => (v < 0 ? `-$${Math.abs(v)}` : `$${v}`)} />
          <Tooltip content={<CumPnlTooltip highlightSet={highlightSet} />} />
          <ReferenceLine y={0} stroke={MC.muted} />
          {lines.map((l) => (
            <Line
              key={l.key}
              type="linear"
              dataKey={l.key}
              stroke={l.color}
              strokeWidth={l.width}
              dot={false}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>

      {legendItems.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', marginTop: 6, fontSize: 11.5, ...numStyle }}>
          {legendItems.map((it) => (
            <span key={it.key} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: MC.light }}>
              <span style={{ width: 10, height: 2.5, background: it.color, display: 'inline-block' }} />
              <span>{it.key}</span>
              <b style={{ color: it.color }}>{usd0(it.finalVal)}</b>
            </span>
          ))}
        </div>
      )}

      {mode === 'setups' && (
        <div style={{ marginTop: 6, fontSize: 11.5, display: 'flex', flexDirection: 'column', gap: 3, ...numStyle }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px 10px', alignItems: 'center' }}>
            <b style={{ color: MC.green }}>Top 5:</b>
            {topSetups.map((it) => (
              <span key={it.key} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: MC.light }}>
                <span style={{ width: 10, height: 2.5, background: it.color, display: 'inline-block' }} />
                <span>{it.key}</span>
                <b style={{ color: it.color }}>{usd0(it.finalVal)}</b>
              </span>
            ))}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '3px 10px', alignItems: 'center' }}>
            <b style={{ color: MC.red }}>Bottom 5:</b>
            {botSetups.map((it) => (
              <span key={it.key} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: MC.light }}>
                <span style={{ width: 10, height: 2.5, background: it.color, display: 'inline-block' }} />
                <span>{it.key}</span>
                <b style={{ color: it.color }}>{usd0(it.finalVal)}</b>
              </span>
            ))}
            <span style={{ color: MC.muted }}>({totalSetups} setups total; rest in grey)</span>
          </div>
        </div>
      )}

      <div style={{ fontSize: 11.5, color: MC.muted, marginTop: 5 }}>
        simulated with each fire&apos;s own stop / target / expiry or designed timer exit; live Sim1 forward-test fires excluded until their read
      </div>
    </div>
  );
}

function ciDomain(tree) {
  let lo = 0;
  let hi = 0;
  for (const f of tree || []) {
    if (Array.isArray(f.ci80) && f.ci80.length === 2) {
      lo = Math.min(lo, Number(f.ci80[0]));
      hi = Math.max(hi, Number(f.ci80[1]));
    }
    if (f.shrunk_mean != null) {
      lo = Math.min(lo, Number(f.shrunk_mean));
      hi = Math.max(hi, Number(f.shrunk_mean));
    }
  }
  if (lo === hi) {
    lo -= 10;
    hi += 10;
  }
  return [lo, hi];
}

function Ci80Bar({ ci, mean, domain }) {
  if (!Array.isArray(ci) || ci.length !== 2) return null;
  const [minX, maxX] = domain;
  const span = maxX - minX || 1;
  const pct = (v) => Math.max(0, Math.min(100, ((Number(v) - minX) / span) * 100));
  const loP = pct(ci[0]);
  const hiP = pct(ci[1]);
  const zeroP = pct(0);
  const meanP = mean != null ? pct(mean) : (loP + hiP) / 2;
  const barCol = ci[0] > 0 ? MC.green : ci[1] < 0 ? MC.red : MC.blue;
  return (
    <div
      title={`CI80 ${ciStr(ci)}`}
      style={{
        position: 'relative',
        height: 6,
        flex: '1 1 76px',
        minWidth: 64,
        maxWidth: 140,
        background: 'rgba(148, 163, 184, 0.16)',
        borderRadius: 999,
      }}
    >
      <div style={{ position: 'absolute', left: `${zeroP}%`, top: -2, bottom: -2, width: 1.5, background: 'rgba(148, 163, 184, 0.55)' }} />
      <div style={{ position: 'absolute', left: `${loP}%`, width: `${Math.max(2, hiP - loP)}%`, top: 0, bottom: 0, background: barCol, borderRadius: 999, opacity: 0.85 }} />
      <div style={{ position: 'absolute', left: `calc(${meanP}% - 2px)`, top: -1, width: 4, height: 8, background: MC.text, borderRadius: 2 }} />
    </div>
  );
}

function FamilyList({ tree, limit = 4 }) {
  const domain = ciDomain(tree);
  return (
    <ShowAllList
      items={tree || []}
      limit={limit}
      noun="families"
      renderItem={(f) => {
        const name = f.family || f.bet_class;
        return (
          <div key={name} style={{ ...subBox, padding: '5px 9px' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', ...numStyle }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                <b style={{ color: MC.text, fontSize: 12.5 }}>{name}</b>
                {f.approximate && <Pill color={MC.amber}>approximate</Pill>}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 230px', justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                <span style={{ fontSize: 12, color: MC.muted }}>n={f.n} ({f.days}d)</span>
                <Ci80Bar ci={f.ci80} mean={f.shrunk_mean} domain={domain} />
                <b style={{ fontSize: 12.5, color: tone(f.shrunk_mean) }}>{usd(f.shrunk_mean)}</b>
                {ciStr(f.ci80) && <span style={{ fontSize: 11.5, color: MC.muted }}>{ciStr(f.ci80)}</span>}
              </div>
            </div>
            {f.approximate && f.approximate_reason && (
              <div style={{ fontSize: 11.5, color: MC.amber, marginTop: 2 }}>{f.approximate_reason}</div>
            )}
            {(f.fastFill || f.slowFill) && (
              <div style={{ fontSize: 11, color: MC.muted, marginTop: 2, ...numStyle }}>
                {f.fastFill && <span>fast fill (REALISTIC) <b style={{ color: tone(f.fastFill.shrunk_mean) }}>{usd(f.fastFill.shrunk_mean)}</b></span>}
                {f.fastFill && f.slowFill && ' · '}
                {f.slowFill && <span>slow fill (STRESS) <b style={{ color: tone(f.slowFill.shrunk_mean) }}>{usd(f.slowFill.shrunk_mean)}</b></span>}
              </div>
            )}
            {(f.top?.length > 0 || f.bottom?.length > 0) && (
              <details style={{ marginTop: 2 }}>
                <summary style={{ cursor: 'pointer', fontSize: 11.5, color: MC.muted, listStylePosition: 'inside' }}>
                  raw {usd(f.raw_mean)}{ciStr(f.raw_day_block_ci) ? ` ${ciStr(f.raw_day_block_ci)}` : ''} · setups
                </summary>
                {f.top?.length > 0 && (
                  <div style={{ fontSize: 12, color: MC.muted, marginTop: 3, lineHeight: 1.45, ...numStyle }}>
                    <span style={{ color: MC.green, fontWeight: 700 }}>Top:</span>{' '}
                    {f.top.map((s) => `${s.setup_type}${s.approximate ? ' [approx]' : ''} ${usd(s.shrunk_mean)} ${ciStr(s.ci80) || ''} (n=${s.n})`).join(' · ')}
                  </div>
                )}
                {f.bottom?.length > 0 && (
                  <div style={{ fontSize: 12, color: MC.muted, marginTop: 2, lineHeight: 1.45, ...numStyle }}>
                    <span style={{ color: MC.red, fontWeight: 700 }}>Bottom:</span>{' '}
                    {f.bottom.map((s) => `${s.setup_type}${s.approximate ? ' [approx]' : ''} ${usd(s.shrunk_mean)} ${ciStr(s.ci80) || ''} (n=${s.n})`).join(' · ')}
                  </div>
                )}
              </details>
            )}
          </div>
        );
      }}
    />
  );
}

function LevelConvictionDetails({ lc }) {
  if (!lc || !lc.pooled) return null;
  const p = lc.pooled;
  const c = lc.counts || {};
  const fmtCell = (cell) => {
    if (!cell || cell.n === 0) return <span style={{ color: MC.muted }}>n=0 (thin)</span>;
    return (
      <span>
        <b style={{ color: tone(cell.mean) }}>{usd(cell.mean)}</b>
        {ciStr(cell.ci80) && <span style={{ color: MC.muted }}> {ciStr(cell.ci80)}</span>}
        <span style={{ color: MC.muted }}> (n={cell.n}, {cell.days}d{cell.thin ? ', thin' : ''})</span>
      </span>
    );
  };
  const renderRow = (label, mapObj, keys) => (
    <div style={{ ...subBox, padding: '5px 8px', fontSize: 12, ...numStyle }}>
      <div style={{ fontWeight: 700, color: MC.text, marginBottom: 3 }}>{label}</div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px' }}>
        {keys.map((k) => (
          <span key={k}>
            <span style={{ color: MC.muted }}>{k}:</span> {fmtCell(mapObj?.[k])}
          </span>
        ))}
      </div>
    </div>
  );
  const famRows = lc.families || [];

  return (
    <details style={{ marginTop: 6 }}>
      <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
        Level conviction (MM · {c.n_mm || p.overall?.n || 0} fires · {lc.label || 'history: hypotheses only, judged forward'})
      </summary>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5, marginTop: 6 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <Pill color={MC.amber}>{lc.label || 'history: hypotheses only, judged forward'}</Pill>
          <span style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>
            skip-only · blind masked {c.blind_masked_mm || 0} · pooled {usd(p.overall?.mean)} {ciStr(p.overall?.ci80) || ''}
          </span>
        </div>
        {renderRow('Proximity (<=0.1 range / <=0.3 / >0.3)', p.proximity, ['AT_LEVEL', 'NEAR', 'OPEN'])}
        {renderRow('Confluence (levels within 0.1 x range)', p.confluence, ['0', '1', '2+'])}
        {renderRow('Prior-30m LEVEL fire agreement (within 0.1 x range)', p.level_fade_agree, ['YES', 'NO', 'NONE'])}
        {famRows.length > 0 && (
          <details>
            <summary style={{ cursor: 'pointer', fontSize: 11.5, color: MC.muted, listStylePosition: 'inside' }}>
              By market-mechanics family ({famRows.length} families)
            </summary>
            <div style={{ overflowX: 'auto', marginTop: 4 }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11.5, ...numStyle }}>
                <thead>
                  <tr style={{ color: MC.muted, textAlign: 'left', borderBottom: '1px solid rgba(148,163,184,0.2)' }}>
                    <th style={{ padding: '3px 6px' }}>Family</th>
                    <th style={{ padding: '3px 6px' }}>AT_LEVEL</th>
                    <th style={{ padding: '3px 6px' }}>NEAR</th>
                    <th style={{ padding: '3px 6px' }}>Conf 2+</th>
                    <th style={{ padding: '3px 6px' }}>Fade YES</th>
                    <th style={{ padding: '3px 6px' }}>Fade NO</th>
                  </tr>
                </thead>
                <tbody>
                  {famRows.map((f) => (
                    <tr key={f.family} style={{ borderBottom: '1px solid rgba(148,163,184,0.08)' }}>
                      <td style={{ padding: '3px 6px', color: MC.text, fontWeight: 600 }}>{f.family}{f.approximate ? ' [approx]' : ''}</td>
                      <td style={{ padding: '3px 6px' }}>{fmtCell(f.proximity?.AT_LEVEL)}</td>
                      <td style={{ padding: '3px 6px' }}>{fmtCell(f.proximity?.NEAR)}</td>
                      <td style={{ padding: '3px 6px' }}>{fmtCell(f.confluence?.['2+'])}</td>
                      <td style={{ padding: '3px 6px' }}>{fmtCell(f.level_fade_agree?.YES)}</td>
                      <td style={{ padding: '3px 6px' }}>{fmtCell(f.level_fade_agree?.NO)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
        {(lc.hypotheses || []).length > 0 && (
          <div style={{ ...subBox, padding: '5px 8px', fontSize: 11.5, color: MC.light }}>
            <div style={{ fontWeight: 700, color: MC.amber, marginBottom: 2 }}>Candidate skip-only hypotheses (judged forward, not active)</div>
            {lc.hypotheses.map((h, i) => (
              <div key={i} style={{ marginTop: 2 }}>{i + 1}. {h}</div>
            ))}
          </div>
        )}
      </div>
    </details>
  );
}

export default function FireSimBoardSection({ board }) {
  const title = 'Every-fire tick sim & shrinkage';
  if (!board) return <div style={cardBox}><CardHead title={title} badge="Watch only" /><div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no fire-sim board yet (fills at the nightly build).</div></div>;
  if (board.state !== 'OK') return <div style={cardBox}><CardHead title={title} badge="Watch only" badgeColor={MC.amber} /><div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div></div>;

  const c = board.counts || {};
  const g = board.liveGap;
  const ov = g?.overall;
  const simCount = c.clean_simulable ?? c.clean_unmasked ?? 0;
  const exclList = board.excludedNonSimulable || [];
  const mm = board.marketMechanics;
  const lv = board.level;
  const st = board.structure;
  const oth = board.other;
  const otherTypes = board.otherTypes || [];
  const approxList = board.approximateFamilies || [];
  const bandLabel = board.headlineBand || 'STRESS (LIVE missing)';
  const primaryTree = mm?.familyTree ?? board.familyTree ?? [];
  const primaryMean = mm ? mm.grandMean : board.grandMean;
  const fastMean = mm ? mm.fastFillMean : board.fastFillMean;
  const slowMean = mm ? mm.slowFillMean : board.slowFillMean;
  const primaryFires = mm ? mm.n_fires : simCount;
  const mmTau = fmtTau2(mm?.tau2 || board.tau2);
  const lvTau = fmtTau2(lv?.tau2);
  const stTau = fmtTau2(st?.tau2);
  const othTau = fmtTau2(oth?.tau2);

  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={mm ? `Market mechanics ${mm.n_fires} fires · ${bandLabel} ${usd(mm.grandMean)}` : `${simCount.toLocaleString('en-US')} fires · ${bandLabel} ${usd(board.grandMean)}`}
        badge="Watch only"
        badgeColor={MC.purple}
      />

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        <KpiTile label="Market mechanics" value={primaryFires} sub={mm ? `${mm.n_setups} setups · ${primaryTree.length} families` : `${board.rthCount || 0} RTH · ${board.globexCount || 0} Globex`} />
        <KpiTile
          label={`MM mean (${bandLabel})`}
          value={usd(primaryMean)}
          color={tone(primaryMean)}
          sub={fastMean != null || slowMean != null ? `fast fill ${usd(fastMean)} · slow fill ${usd(slowMean)}` : `${c.session_min || '--'}..${c.session_max || '--'}`}
        />
        <KpiTile label="Total simulable" value={simCount} sub={`${board.rthCount || 0} RTH · ${board.globexCount || 0} Globex · ${c.session_min || '--'}..${c.session_max || '--'}`} />
        <KpiTile label="Blind masked" value={c.blind_masked || 0} sub={`${c.excluded_non_simulable || 0} non-simulable`} />
        {g && ov && (
          <KpiTile
            label={`Live gap (n=${ov.n})`}
            value={`${usd(ov.median_gap)}/tr`}
            color={tone(ov.median_gap)}
            sub={g.fillAgreement ? `fill agree ${Math.round((g.fillAgreement.agreement_rate || 0) * 100)}%` : undefined}
          />
        )}
      </div>

      <CumPnlChart cumPnl={board.cumPnl} />

      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, flexWrap: 'wrap', marginTop: 2 }}>
          <span style={{ ...smallText, fontWeight: 700, color: MC.text }}>
            Market-mechanics setups (primary{mm ? ` · ${mm.n_fires} fires · ${mm.n_setups} setups` : ''})
          </span>
          {mmTau && <span style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>{mmTau}</span>}
        </div>
        <FamilyList tree={primaryTree} limit={20} />
      </div>

      {lv && (lv.familyTree?.length > 0 || lv.n_fires > 0) && (
        <details style={{ marginTop: 8 }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
            Level — secondary context ({lv.n_fires} fires · {lv.n_setups} setups · mean {usd(lv.grandMean)}{lvTau ? ` · ${lvTau}` : ''})
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6 }}>
            {lvTau && <div style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>{lvTau}</div>}
            <FamilyList tree={lv.familyTree} limit={4} />
          </div>
        </details>
      )}

      {st && (st.familyTree?.length > 0 || st.n_fires > 0) && (
        <details style={{ marginTop: 6 }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
            Structure — secondary context ({st.n_fires} fires · {st.n_setups} setups · mean {usd(st.grandMean)}{stTau ? ` · ${stTau}` : ''})
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6 }}>
            {stTau && <div style={{ fontSize: 11.5, color: MC.muted, ...numStyle }}>{stTau}</div>}
            <FamilyList tree={st.familyTree} limit={4} />
          </div>
        </details>
      )}

      {oth && (oth.n_fires > 0 || otherTypes.length > 0) && (
        <details style={{ marginTop: 6 }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, color: MC.muted, fontWeight: 600, listStylePosition: 'inside' }}>
            OTHER — classification pending the user ({oth.n_fires} fires · {oth.n_setups} types · mean {usd(oth.grandMean)}{othTau ? ` · ${othTau}` : ''})
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5, marginTop: 6 }}>
            <div style={{ fontSize: 12, color: MC.amber, fontWeight: 600 }}>
              Classification pending the user ({oth.n_fires} fires across {oth.n_setups} types{othTau ? ` · ${othTau}` : ''}).
            </div>
            {oth.familyTree?.length > 0 && <FamilyList tree={oth.familyTree} limit={4} />}
            {otherTypes.length > 0 && (
              <div style={{ ...subBox, fontSize: 12, color: MC.muted, display: 'flex', flexWrap: 'wrap', gap: '4px 12px', ...numStyle }}>
                {otherTypes.map((o) => (
                  <span key={o.setup_type}>{o.setup_type}: <b style={{ color: MC.text }}>{o.n}</b></span>
                ))}
              </div>
            )}
          </div>
        </details>
      )}

      <LevelConvictionDetails lc={board.levelConviction} />

      <DetailsToggle label="Details, tau², live gap, blind streams & next step">
        <div style={{ ...smallText, color: MC.light }}>
          {board.simModelNote || "Simulated with each fire's own stop / target / expiry; breakeven moves, trails and placeholder-target setups are NOT modeled."}
        </div>
        <div style={{ ...subBox, fontSize: 12, color: MC.muted, ...numStyle }}>
          <div><b style={{ color: MC.text }}>tau² per level per kind:</b></div>
          {mm && <div>MARKET_MECHANICS ({mm.hierarchy || 'kind -> setup_family -> setup_type'}): {mmTau}</div>}
          {lv && <div>LEVEL ({lv.hierarchy || 'bet_class -> base_level -> setup_type'}): {lvTau}</div>}
          {st && <div>STRUCTURE ({st.hierarchy || 'bet_class -> base_level -> setup_type'}): {stTau}</div>}
          {oth && <div>OTHER ({oth.hierarchy || 'bet_class -> base_level -> setup_type'}): {othTau}</div>}
        </div>
        {approxList.length > 0 && (
          <div style={{ ...subBox, fontSize: 12, color: MC.amber }}>
            {approxList.map((a) => (
              <div key={a.family}><b>{a.family} [approximate]:</b> {a.reason}</div>
            ))}
          </div>
        )}
        {g && ov && (
          <div style={subBox}>
            <KvRow k={`Live-vs-sim gap (Sim1 ${g.start}+, live minus simulated, per trade, n=${ov.n})`}>
              <span>
                med <b style={{ color: tone(ov.median_gap) }}>{usd(ov.median_gap)}</b>/tr{ciStr(ov.median_day_block_ci) ? ` (CI ${ciStr(ov.median_day_block_ci)})` : ''}
                {ov.trimmed_mean_gap != null ? ` · trim10 ${usd(ov.trimmed_mean_gap)}${ciStr(ov.trimmed_day_block_ci) ? ` (CI ${ciStr(ov.trimmed_day_block_ci)})` : ''}` : ''}
                {` · mean ${usd(ov.mean_gap)}${ciStr(ov.day_block_ci) ? ` (CI ${ciStr(ov.day_block_ci)})` : ''}`}
                {g.fillAgreement ? ` · fill agree ${Math.round((g.fillAgreement.agreement_rate || 0) * 100)}%` : ''}
              </span>
            </KvRow>
          </div>
        )}
        {exclList.length > 0 && (
          <div style={subBox}>
            <div style={{ ...smallText, marginBottom: 4 }}>Not simulable here (placeholder targets / unmodeled):</div>
            <div style={{ fontSize: 12, color: MC.muted, display: 'flex', flexWrap: 'wrap', gap: '4px 12px', ...numStyle }}>
              {exclList.map((e) => (
                <span key={`${e.setup_type}-${e.sim_exit_model}`}>
                  {e.setup_type}: <b style={{ color: MC.text }}>{e.n}</b> ({e.sim_exit_model})
                </span>
              ))}
            </div>
          </div>
        )}
        {(board.blindStreams || []).length > 0 && (
          <div style={subBox}>
            <div style={{ ...smallText, marginBottom: 6 }}>Blind SIM_FORWARD_TEST streams (all 12, counts only, P&amp;L masked)</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 6 }}>
              {board.blindStreams.map((b) => (
                <div key={b.setup_type} style={{ background: 'rgba(26, 31, 58, 0.55)', border: '1px solid rgba(148, 163, 184, 0.14)', borderRadius: 6, padding: '5px 8px', fontSize: 12, ...numStyle }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, marginBottom: 3 }}>
                    <span style={{ color: MC.light, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{b.setup_type}</span>
                    <b style={{ color: MC.text, whiteSpace: 'nowrap' }}>sealed {b.forward_fires}/{b.read_at}</b>
                  </div>
                  <ProgressBar value={b.forward_fires} max={b.read_at} height={3} />
                </div>
              ))}
            </div>
          </div>
        )}
        {board.next && <NextSteps n={board.next} label={null} />}
        {(board.notes || []).length > 0 && <div style={smallText}>{(board.notes || []).join(' ')}</div>}
      </DetailsToggle>
    </div>
  );
}
