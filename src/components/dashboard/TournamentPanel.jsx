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

function buildChart(books) {
  const byDate = {};
  for (const b of books) {
    for (const [d, v] of (b.replay?.curve || [])) {
      (byDate[d] = byDate[d] || { date: d })[b.book] = v;
    }
    for (const [d, v] of (b.forward?.curve || [])) {
      (byDate[d] = byDate[d] || { date: d })[b.book] = v;
    }
  }
  return Object.values(byDate).sort((a, b) => a.date.localeCompare(b.date));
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

export default function TournamentPanel({ tournament }) {
  if (!tournament) return null;
  if (tournament.error) {
    return <div style={{ ...smallText, color: MC.red }}>Tournament file error: {tournament.error}</div>;
  }
  const books = Array.isArray(tournament.books) ? tournament.books : [];
  const challengers = Array.isArray(tournament.challengers) ? tournament.challengers : [];
  const queueItems = Array.isArray(tournament.queueItems) ? tournament.queueItems : [];
  const promotions = Array.isArray(tournament.promotions) ? tournament.promotions : [];
  const autopsies = Array.isArray(tournament.autopsies) ? tournament.autopsies : [];
  const chart = buildChart(books);
  const fwdLabel = tournament.forwardWindow
    ? `forward ${tournament.forwardWindow}`
    : `forward starts ${tournament.forwardStart || ''} (no forward sessions yet)`;

  return (
    <DetailsToggle label={`Shadow tournament (${books.length} books, no orders)`} defaultOpen={false}>
      <div style={{ ...smallText, marginBottom: 6 }}>
        Replay {tournament.replayWindow || ''} · {fwdLabel}. Only forward sessions can promote a challenger; replay is context.
      </div>

      {chart.length > 0 && (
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
              {tournament.forwardStart && <ReferenceLine x={tournament.forwardStart} stroke="#f59e0b" strokeDasharray="4 4" />}
              {books.map((b) => (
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
