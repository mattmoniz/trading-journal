import React from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import { MC, smallText, numStyle, DetailsToggle, Pill } from './MonitorPrimitives.jsx';

// Shadow Tournament v2 panel (J106 + Claude Amendment 2, 2026-11-26). React parity with the
// quick-check.html tournament panel: books table, challengers vs B0 (forward only scores),
// benchmarks never promoted, queue / promotions / autopsies. Shadow only, places no orders.
// Tolerates the field being absent or partial (cv-112).

const money = (v) => {
  if (v == null || !Number.isFinite(Number(v))) return '—';
  const n = Number(v);
  return `${n >= 0 ? '+$' : '-$'}${Math.abs(Math.round(n)).toLocaleString()}`;
};
const pnlColor = (v) => (Number(v) >= 0 ? MC.green : MC.red);

const BOOK_COLORS = {
  B0: '#38bdf8', B1: '#f59e0b', B2: '#22c55e', B3: '#e879f9', B4: '#a78bfa', B5: '#fb923c',
  B_ALLON: '#94a3b8', B_RAND: '#cbd5e1', B_PROP_EVAL: '#64748b',
};

// Same range rules as quick-check.html renderTournamentChart (KEEP IN SYNC): 1D = per-fire curves of the last
// completed session from tournament.fireTape (books are scored nightly); 1W / 1M / 1Y = daily curves sliced to the
// window with every book starting at $0 (B_PROP_EVAL is its own resetting eval balance, kept as is); All = full curves.
function stitch(b, field) {
  const rep = Array.isArray(b.replay?.[field]) ? b.replay[field] : [];
  const fwd = Array.isArray(b.forward?.[field]) ? b.forward[field] : [];
  const off = b.book === 'B_PROP_EVAL' ? 0 : (rep.length ? rep[rep.length - 1][1] : 0);
  return rep.concat(fwd.map(([d, v]) => [d, v + off]));
}

function buildChart(tournament, books, range) {
  if (range === '1d') {
    const tape = tournament.fireTape || {};
    const dates = Array.isArray(tape.dates) ? tape.dates : [];
    const tb = Array.isArray(tape.books) ? tape.books : [];
    if (!dates.length) return { data: [], keys: [], caption: '' };
    const di = dates.length - 1;
    const day = dates[di];
    const cum = tb.map(() => 0);
    const data = (tape.rows || []).filter((r) => r[0] === di).map((r) => {
      const row = { date: r[1] };
      tb.forEach((bk, k) => { if ((r[3] >> k) & 1) cum[k] += r[2]; row[bk] = cum[k]; });
      return row;
    });
    return { data, keys: tb, caption: `Session ${day} (books are scored nightly) · each book from $0 · B_RAND / B_PROP_EVAL are daily-only` };
  }
  const pts = books.map((b) => ({ b, pts: stitch(b, 'curve') }));
  const b0 = pts.find((x) => x.b.book === 'B0') || pts.find((x) => x.pts.length);
  const allDates = b0 ? b0.pts.map((p) => p[0]) : [];
  const last = allDates[allDates.length - 1] || '';
  const back = (n) => { const t = new Date(`${last}T12:00:00Z`); t.setUTCDate(t.getUTCDate() - n); return t.toISOString().slice(0, 10); };
  const from = range === 'week' ? back(7) : range === 'month' ? back(31) : range === 'year' ? back(366) : '';
  let start = from ? allDates.findIndex((d) => d >= from) : 0;
  if (start < 0) start = allDates.length;
  const data = allDates.slice(start).map((d) => ({ date: d }));
  const keys = [];
  for (const { b, pts: p } of pts) {
    if (p.length !== allDates.length) continue;
    keys.push(b.book);
    const base = (from && start > 0 && b.book !== 'B_PROP_EVAL') ? p[start - 1][1] : 0;
    data.forEach((row, i) => { row[b.book] = p[start + i][1] - base; });
  }
  const caption = from ? `From ${data[0]?.date || from} to ${last} · each book from $0 at the start` : `All: ${allDates[0] || ''} to ${last}`;
  return { data, keys, caption };
}

function benchmarkExtra(b) {
  const r = b.replay || {};
  if (b.book === 'B_RAND' && r.b0_net_pct != null) {
    return `median of ${r.seeds || 200} random-day draws · band ${money(r.net_p10)}..${money(r.net_p90)} · B0 at ${r.b0_net_pct}th pct`;
  }
  if (b.book === 'B_PROP_EVAL' && r.busts != null) {
    return `$2k trailing / $3k target: ${r.busts} busts, ${r.passes} passes`;
  }
  return null;
}

export default function TournamentPanel({ tournament, range = 'all' }) {
  if (!tournament) return null;
  if (tournament.error) {
    return <div style={{ ...smallText, color: MC.red }}>Tournament file error: {tournament.error}</div>;
  }
  const books = Array.isArray(tournament.books) ? tournament.books : [];
  const challengers = Array.isArray(tournament.challengers) ? tournament.challengers : [];
  const queueItems = Array.isArray(tournament.queueItems) ? tournament.queueItems : [];
  const promotions = Array.isArray(tournament.promotions) ? tournament.promotions : [];
  const autopsies = Array.isArray(tournament.autopsies) ? tournament.autopsies : [];
  const { data: chart, keys: chartKeys, caption } = buildChart(tournament, books, range);
  const fwdLabel = tournament.forwardWindow
    ? `forward ${tournament.forwardWindow}`
    : `forward starts ${tournament.forwardStart || ''} (no forward sessions yet)`;

  return (
    <DetailsToggle label={`Shadow tournament (${books.length} books, no orders)`} defaultOpen={false}>
      <div style={{ ...smallText, marginBottom: 6 }}>
        Replay {tournament.replayWindow || ''} · {fwdLabel}. Only forward sessions can promote a challenger; replay is context.
      </div>

      {caption && <div style={{ ...smallText, fontSize: 11.5 }}>{caption}</div>}
      {chart.length > 1 && (
        <div style={{ width: '100%', height: 220 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chart} margin={{ top: 6, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={MC.grid} />
              <XAxis dataKey="date" stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} minTickGap={24} />
              <YAxis stroke={MC.muted} tick={{ fontSize: 11, fill: MC.muted }} tickFormatter={(v) => money(v)} width={68} />
              <Tooltip
                contentStyle={{ background: '#0f172a', border: '1px solid #334155', fontSize: 12 }}
                labelStyle={{ color: '#e2e8f0' }}
                formatter={(value, name) => [money(value), name]}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <ReferenceLine y={0} stroke={MC.muted} strokeDasharray="3 3" />
              {tournament.forwardStart && range !== '1d' && <ReferenceLine x={tournament.forwardStart} stroke="#f59e0b" strokeDasharray="4 4" />}
              {books.filter((b) => chartKeys.includes(b.book)).map((b) => (
                <Line
                  key={b.book}
                  type="monotone"
                  dataKey={b.book}
                  name={b.book}
                  stroke={BOOK_COLORS[b.book] || '#94a3b8'}
                  strokeWidth={b.book === 'B0' ? 2.6 : (b.role === 'benchmark' ? 1 : 1.5)}
                  strokeDasharray={b.role === 'benchmark' && b.book !== 'B1' ? '4 3' : undefined}
                  dot={false}
                  isAnimationActive={false}
                  connectNulls
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      <div style={{ marginTop: 6 }}>
        {books.map((b) => {
          const r = b.replay || {};
          const f = b.forward || {};
          const extra = benchmarkExtra(b);
          return (
            <div
              key={b.book}
              style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 6, padding: '4px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13, ...numStyle }}
            >
              <span style={{ color: MC.text }}>
                <b style={{ color: BOOK_COLORS[b.book] || MC.text }}>{b.book}</b> {String(b.name || '').startsWith(b.book) ? String(b.name).slice(b.book.length).trim() : String(b.name || '')}
                {b.role === 'benchmark' && <span style={{ color: MC.muted, fontSize: 11.5 }}> · benchmark</span>}
                <div style={{ color: MC.muted, fontSize: 12 }}>
                  replay {money(r.net)} · DD {money(r.max_trailing_dd)} · {r.trades ?? 0} tr
                  {extra ? ` · ${extra}` : ''}
                </div>
              </span>
              <span style={{ color: pnlColor(f.net), textAlign: 'right' }}>
                fwd {money(f.net || 0)}
                <div style={{ color: MC.muted, fontSize: 12 }}>{f.trades || 0} tr</div>
              </span>
            </div>
          );
        })}
      </div>

      {challengers.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: MC.muted, letterSpacing: '0.04em', textTransform: 'uppercase' }}>
            Challengers vs B0 (forward only scores)
          </div>
          {challengers.map((c) => {
            const f = c.forward || {};
            const r = c.replay || {};
            return (
              <div key={c.slot} style={{ padding: '5px 0', borderTop: '1px solid rgba(148,163,184,0.1)', fontSize: 13, ...numStyle }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, alignItems: 'baseline' }}>
                  <span style={{ color: MC.text }}>
                    <b>{c.slot}</b> {c.name} <span style={{ color: MC.muted, fontSize: 11.5 }}>{c.clock} ~{c.expected_dis_per_day}/day</span>
                  </span>
                  <Pill color={c.status === 'PROMOTE_READY' ? MC.green : (c.status === 'KILL' ? MC.red : '#7dd3fc')}>{c.status}</Pill>
                </div>
                <div style={{ color: MC.muted, fontSize: 12 }}>
                  forward: {f.n_disagreed || 0}/25 disagreed fires, {f.n_disagreed_sessions || 0}/10 days, {money(f.delta || 0)} vs B0
                  {' · '}replay ctx (not scored): {money(r.delta)} on {r.n_disagreed ?? 0}, best day dropped {money(r.jackknife_delta)}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div style={{ ...smallText, marginTop: 8 }}>
        Queue: {queueItems.length ? queueItems.map((q) => `${q.name}${q.implemented === false ? ' (not built)' : ''}`).join(' → ') : 'empty'}
        {' · '}{promotions.length} promotions · {autopsies.length} autopsies
      </div>
      {autopsies.map((a, i) => (
        <div key={`aut-${i}`} style={{ ...smallText, color: MC.red }}>
          Killed {a.slot} {a.challenger_name || a.challenger_id || ''} ({a.start_date || ''}..{a.kill_date || ''}): {a.n_disagreed || 0} disagreed, {money(a.delta || 0)}{a.reason ? ` · ${a.reason}` : ''}
        </div>
      ))}
    </DetailsToggle>
  );
}
