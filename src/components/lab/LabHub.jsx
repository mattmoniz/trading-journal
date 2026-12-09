import React, { useMemo } from 'react';
import { MC, cardBox, smallText, CardHead, KpiTile, ProgressBar, Pill, ShowAllList } from '../dashboard/MonitorPrimitives.jsx';
import { CHIP_META, fmtPts, fmtPct } from './labShared.js';

// Research Lab hub (design v2 section 3a): TODAY (each live model's reading), ALIVE (things being checked forward, counts only, from the
// research board), RECENT RESULTS (latest register verdicts). Display only; every number comes from a fetched payload (hr-019).

const etTime = (iso) => {
  if (!iso) return '--';
  try { return new Date(iso).toLocaleString('en-US', { timeZone: 'America/New_York', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); } catch { return String(iso).slice(0, 16); }
};

function TodayCard({ today, err }) {
  const leans = today?.dailyLean || [];
  const t5 = today?.moveOutlook?.t5;
  const L = t5?.state === 'OK' ? t5.latest : null;
  const odte = today?.moveOutlook?.odte;
  return (
    <div style={cardBox}>
      <CardHead title="Today: what the models say" status={today ? `as of ${etTime(today.generatedAt)} ET` : undefined} />
      {err && <div style={{ fontSize: 13, color: MC.red, marginBottom: 6 }}>Readings failed to load ({err}).</div>}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {leans.map((l) => (
          <KpiTile
            key={l.root}
            label={`${l.root} daily lean`}
            value={l.status === 'OK' ? (l.side === 'UP' ? 'Up' : l.side === 'DOWN' ? 'Down' : 'None') : (l.status === 'STALE' || l.status === 'STALLED' ? 'Stalled' : 'n/a')}
            color={l.side === 'UP' ? MC.green : l.side === 'DOWN' ? MC.red : MC.muted}
            sub={l.status === 'OK' ? `Stronger than ${l.strengthPct ?? '--'}% of the last ${l.refBlocks} readings · block ${etTime(l.asOf)}` : <span style={{ color: MC.red }}>{`${l.status || 'NO DATA'}${l.reason ? `: ${l.reason}` : ''}`}</span>}
          />
        ))}
        <KpiTile
          label="Next 2 hours: size"
          value={L ? fmtPts(L.pred_pts) : 'no forecast'}
          sub={L ? `Usual ~${fmtPts(L.usual_pts)} · made ${String(L.decision_ts || '').slice(11, 16)} ET` : (t5?.reason || 'outside forecast hours')}
        />
        <KpiTile
          label="Today's range outlook"
          value={odte?.state === 'OK' ? String(odte.label || '').replace('_', ' ').toLowerCase() : 'n/a'}
          sub={odte?.state === 'OK' ? `VIX1D / VIX at ${fmtPct(odte.pct)} of its last 60 days` : (odte?.reason || '')}
        />
      </div>
      <div style={{ ...smallText, marginTop: 8 }}>
        Daily lean: direction skill confirmed on never-scored 2013-19 data (register row 279); money not proven yet. Size and range readings
        say how big, never which way (rows 163, 233, 267). Display only: nothing here places or sizes a trade.
      </div>
    </div>
  );
}

function AliveCard({ board, onOpenResearch }) {
  const items = useMemo(() => (board?.items || [])
    .filter((x) => (x.color === 'green' || x.color === 'yellow') && x.target > 0 && x.count != null && !x.readDone)
    .map((x) => ({ ...x, prog: Math.min(1, x.count / x.target) }))
    .sort((a, b) => (b.due === true) - (a.due === true) || b.prog - a.prog), [board]);
  return (
    <div style={cardBox}>
      <CardHead
        title="Alive: being checked on new data"
        status={board ? `${items.length} with a count · ${board.counts?.due || 0} read due` : 'loading'}
        right={<button type="button" onClick={onOpenResearch} style={linkBtn}>Full board &rarr;</button>}
      />
      <ShowAllList
        items={items}
        limit={8}
        noun="forward tests"
        empty={<div style={smallText}>No forward counts yet.</div>}
        renderItem={(x, i) => (
          <div key={`${x.name}-${i}`} style={{ padding: '6px 0', borderTop: i ? '1px solid rgba(148,163,184,0.12)' : undefined }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13, color: MC.text }}>
              <span>{x.name}{x.row ? <span style={{ color: MC.muted }}> · row {x.row}</span> : null}</span>
              <span style={{ color: x.due ? MC.red : MC.light, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
                {x.due ? 'READ DUE · ' : ''}{x.count} / {x.target}{x.estDate ? ` · ~${x.estDate}` : ''}
              </span>
            </div>
            <div style={{ marginTop: 4 }}><ProgressBar value={x.count} max={x.target} color={x.due ? MC.red : undefined} /></div>
          </div>
        )}
      />
      <div style={{ ...smallText, marginTop: 8 }}>Counts only: no result is shown before each test's own pre-registered read.</div>
    </div>
  );
}

function RecentCard({ rows, onOpen }) {
  const recent = useMemo(() => [...(rows || [])]
    .filter((r) => r.dates?.last)
    .sort((a, b) => String(b.dates.last).localeCompare(String(a.dates.last)) || b.row - a.row)
    .slice(0, 10), [rows]);
  return (
    <div style={cardBox}>
      <CardHead title="Recent results" status="latest register updates" />
      {recent.map((r, i) => {
        const m = CHIP_META[r.chip] || CHIP_META.OPEN;
        return (
          <button key={r.id} type="button" onClick={() => onOpen(r.id)} style={{ ...rowBtn, borderTop: i ? '1px solid rgba(148,163,184,0.12)' : 'none' }}>
            <Pill color={m.color}>{m.label}</Pill>
            <span style={{ flex: 1, textAlign: 'left' }}>{r.title}</span>
            <span style={{ color: MC.muted, fontSize: 12 }}>#{r.id} · {String(r.dates.last).slice(5)}</span>
          </button>
        );
      })}
    </div>
  );
}

export default function LabHub({ today, todayErr, board, rows, onOpenResearch, onOpenRow }) {
  return (
    <>
      <TodayCard today={today} err={todayErr} />
      <AliveCard board={board} onOpenResearch={onOpenResearch} />
      <RecentCard rows={rows} onOpen={onOpenRow} />
    </>
  );
}

const linkBtn = { minHeight: 32, fontSize: 12, fontWeight: 600, color: '#60a5fa', background: 'rgba(96,165,250,0.1)', border: '1px solid rgba(96,165,250,0.3)', borderRadius: 999, padding: '2px 10px', cursor: 'pointer' };
const rowBtn = { display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '7px 0', background: 'none', border: 'none', color: MC.text, fontSize: 13, cursor: 'pointer' };
