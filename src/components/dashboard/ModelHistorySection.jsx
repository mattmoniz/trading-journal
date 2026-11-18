import React, { useMemo } from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine } from 'recharts';
import { MC, cardBox, subBox, smallText, CardHead, Pill, DetailsToggle, numStyle } from './MonitorPrimitives.jsx';

// History of already-read model tests (cv-112 tolerant of absent key).
// Read-only display of public/model_history.json; verdicts are final and next steps live on result docs.
const BASELINE_COLORS = [MC.green, MC.amber, MC.purple, MC.teal];
const usd0 = (v) => (v == null ? '--' : `${v < 0 ? '-$' : '+$'}${Math.abs(Number(v)).toFixed(0)}`);

function verdictColor(v) {
  if (!v) return MC.muted;
  if (/NOT PASSED|FAIL/i.test(v)) return MC.red;
  if (/PASS/i.test(v)) return MC.green;
  return MC.amber;
}

function classifyLines(lineMap) {
  const names = Object.keys(lineMap || {});
  let baseIdx = 0;
  let foundModel = false;
  const styled = names.map((name) => {
    const isRandom = /random/i.test(name);
    const isModel = !isRandom && /^(full model \(|head 3 \(full\))/i.test(name);
    if (isModel) foundModel = true;
    return { name, isRandom, isModel };
  });
  if (!foundModel) {
    const firstNonRandom = styled.find((x) => !x.isRandom);
    if (firstNonRandom) firstNonRandom.isModel = true;
  }
  return styled.map((x) => {
    if (x.isRandom) {
      return { ...x, color: MC.muted, width: 1.4, dash: '4 4' };
    }
    if (x.isModel) {
      return { ...x, color: MC.blue, width: 2.6, dash: undefined };
    }
    const color = BASELINE_COLORS[baseIdx % BASELINE_COLORS.length];
    baseIdx += 1;
    return { ...x, color, width: 1.4, dash: undefined };
  });
}

function ModelChartCard({ chart }) {
  const { rows, lines } = useMemo(() => {
    const lm = chart?.lines || {};
    const styled = classifyLines(lm);
    const dateSet = new Set();
    const byLine = {};
    for (const s of styled) {
      const m = new Map();
      for (const pt of lm[s.name] || []) {
        dateSet.add(pt.date);
        m.set(pt.date, pt.v);
      }
      byLine[s.name] = m;
    }
    const dates = [...dateSet].sort();
    const last = {};
    const merged = dates.map((date) => {
      const row = { date };
      for (const s of styled) {
        const hit = byLine[s.name].get(date);
        if (hit != null) last[s.name] = hit;
        row[s.name] = last[s.name] ?? null;
      }
      return row;
    });
    return { rows: merged, lines: styled };
  }, [chart]);

  const lastRow = rows[rows.length - 1] || {};
  return (
    <div style={{ ...subBox, padding: '10px 12px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
        <span style={{ fontSize: 13, fontWeight: 700, color: MC.text }}>{chart.title}</span>
        {chart.verdict && <Pill color={verdictColor(chart.verdict)}>{chart.verdict}</Pill>}
      </div>
      {chart.unit && <div style={{ fontSize: 11.5, color: MC.muted, marginBottom: 6 }}>{chart.unit}</div>}
      {rows.length > 0 ? (
        <ResponsiveContainer width="100%" height={165}>
          <LineChart data={rows} margin={{ top: 4, right: 8, left: 2, bottom: 0 }}>
            <CartesianGrid stroke={MC.grid} strokeDasharray="3 3" />
            <XAxis dataKey="date" stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(d) => String(d).slice(2, 7)} minTickGap={28} />
            <YAxis stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} width={54} tickFormatter={(v) => (v < 0 ? `-$${Math.abs(v)}` : `$${v}`)} />
            <Tooltip
              contentStyle={{ background: '#0f172a', border: '1px solid #334155', fontSize: 12 }}
              labelStyle={{ color: '#e2e8f0' }}
              formatter={(v) => usd0(v)}
            />
            <ReferenceLine y={0} stroke={MC.muted} />
            {lines.map((l) => (
              <Line
                key={l.name}
                type="linear"
                dataKey={l.name}
                stroke={l.color}
                strokeWidth={l.width}
                strokeDasharray={l.dash}
                dot={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <div style={smallText}>No points in series.</div>
      )}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', marginTop: 6, fontSize: 11.5, ...numStyle }}>
        {lines.map((l) => (
          <span key={l.name} style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: l.isModel ? MC.text : MC.muted, fontWeight: l.isModel ? 700 : 500 }}>
            <span
              style={{
                width: 14,
                height: 0,
                borderTop: `${l.isModel ? 3 : 2}px ${l.dash ? 'dashed' : 'solid'} ${l.color}`,
                display: 'inline-block',
              }}
            />
            <span>{l.name}</span>
            <span style={{ color: l.color }}>{usd0(lastRow[l.name])}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

export default function ModelHistorySection({ board }) {
  const title = 'Tested models (history)';
  if (!board) {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="Read history" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>learning_monitor.json has no model history yet (fills at the nightly build).</div>
      </div>
    );
  }
  if (board.state && board.state !== 'OK') {
    return (
      <div style={cardBox}>
        <CardHead title={title} badge="Read history" badgeColor={MC.amber} />
        <div style={{ ...smallText, color: MC.amber }}>Unavailable: {board.error || board.state}</div>
      </div>
    );
  }

  const charts = board.charts || [];
  return (
    <div style={cardBox}>
      <CardHead
        title={title}
        status={`${charts.length} read tests`}
        badge="Read history"
        badgeColor={MC.amber}
      />
      {charts.length === 0 ? (
        <div style={smallText}>No model history charts available.</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 360px), 1fr))', gap: 10 }}>
          {charts.map((c) => <ModelChartCard key={c.title} chart={c} />)}
        </div>
      )}
      <DetailsToggle label="Details & result docs">
        <div style={smallText}>
          {board.note || 'History of tests already read (no live or blind forward data).'} Verdicts are final; next steps live on the result docs (<code>docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md</code>, Head 3 DEV look 420).
        </div>
      </DetailsToggle>
    </div>
  );
}
