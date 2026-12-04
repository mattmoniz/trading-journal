import React, { useEffect, useMemo, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, cardBox, subBox, smallText, CardHead, Pill, KpiTile, DetailsToggle, numStyle } from '../dashboard/MonitorPrimitives.jsx';
import SendToClaude from './SendToClaude.jsx';

// Factor Explorer (Research Lab P4, design v2 sections 3d / 5). "When this factor is in bucket B at the decision, does going long / short
// for the session pay beyond random timing?" Every Run is a counted try on the EXPLORE window (logged as a Lab trial by the sidecar before
// it reads any price move). RTH and Globex always side by side (hr-002). Numbers come only from the engine (hr-019); nothing is hand-typed.
const VERDICT = {
  'WORTH TESTING': { color: MC.green, help: 'Beats random timing and survives the number of tries on this data. Still only a candidate: it needs a pre-registered CONFIRM on data it has not seen.' },
  'COULD BE LUCK': { color: MC.amber, help: 'Looks better than random timing, but with this many tries on the same data a result like this turns up by luck.' },
  'NO EDGE': { color: '#f87171', help: 'Loses after costs, or random timing does as well.' },
  'TOO FEW TRADES': { color: MC.muted, help: 'Under 10 trades or 5 days: not scored.' },
};
const r3 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : ''}${v.toFixed(3)} R`);
const usd = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);
const pct = (v) => (v == null ? '--' : `${Math.round(v * 100)}%`);

function BucketBars({ buckets }) {
  const max = Math.max(0.01, ...buckets.map((b) => Math.abs(b.mean_r)));
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 3, margin: '4px 0 8px' }}>
      {buckets.map((b) => (
        <div key={b.bucket} style={{ display: 'grid', gridTemplateColumns: '108px 1fr 120px', alignItems: 'center', gap: 6, fontSize: 12.5 }}>
          <span style={{ color: MC.light }}>{b.bucket}</span>
          <div style={{ position: 'relative', height: 12, background: 'rgba(148,163,184,0.08)', borderRadius: 3 }}>
            <div style={{ position: 'absolute', left: '50%', top: 0, bottom: 0, width: 1, background: 'rgba(148,163,184,0.4)' }} />
            <div style={{ position: 'absolute', top: 1, bottom: 1, borderRadius: 2, background: b.mean_r >= 0 ? MC.green : MC.red,
              left: b.mean_r >= 0 ? '50%' : `${50 - (Math.abs(b.mean_r) / max) * 50}%`, width: `${(Math.abs(b.mean_r) / max) * 50}%` }} />
          </div>
          <span style={{ color: MC.muted, ...numStyle }}>{r3(b.mean_r)} · N {b.n}</span>
        </div>
      ))}
    </div>
  );
}

function YearBars({ years }) {
  if (!years?.length) return null;
  const max = Math.max(0.02, ...years.flatMap((y) => [Math.abs(y.net_r), Math.abs(y.random_net_r ?? 0)]));
  const H = 46;
  return (
    <div>
      <div style={{ fontSize: 11, color: MC.muted, fontWeight: 600, textTransform: 'uppercase' }}>By year: net R a trade (bar) vs random timing (line)</div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, height: 2 * H + 4, marginTop: 4 }}>
        {years.map((y) => {
          const h = (Math.abs(y.net_r) / max) * H; const rh = y.random_net_r == null ? null : (y.random_net_r / max) * H;
          return (
            <div key={y.year} title={`${y.year}: ${r3(y.net_r)} over ${y.n} trades; random timing ${r3(y.random_net_r)}`} style={{ flex: 1, position: 'relative', height: 2 * H }}>
              <div style={{ position: 'absolute', left: '15%', right: '15%', background: y.net_r >= 0 ? MC.green : MC.red, borderRadius: 2,
                top: y.net_r >= 0 ? H - h : H, height: Math.max(1, h) }} />
              {rh != null && <div style={{ position: 'absolute', left: 0, right: 0, height: 2, background: MC.light, top: H - rh }} />}
            </div>
          );
        })}
      </div>
      <div style={{ display: 'flex', gap: 4, fontSize: 11, color: MC.muted }}>{years.map((y) => <span key={y.year} style={{ flex: 1, textAlign: 'center' }}>{String(y.year).slice(2)}</span>)}</div>
    </div>
  );
}

function RuleCard({ rule, run, session }) {
  const v = VERDICT[rule.verdict] || VERDICT['NO EDGE'];
  const ruleText = `${run.factor.label} in its ${rule.bucket.toLowerCase()}: go ${rule.direction} at ${session.label}`;
  if (rule.tier === 'HIDDEN') return <div style={{ ...subBox, ...smallText }}>{rule.why}.</div>;
  const greyed = rule.tier === 'GREY';
  return (
    <div style={{ ...subBox, marginTop: 6, opacity: greyed ? 0.85 : 1 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Pill color={v.color}>{rule.verdict}</Pill>
        <span style={{ fontSize: 13.5, color: MC.text, fontWeight: 600 }}>{ruleText}</span>
      </div>
      <div style={{ fontSize: 13, color: MC.light, marginTop: 4, lineHeight: 1.45 }}>{rule.why}.</div>
      {greyed && <div style={{ ...smallText, color: MC.amber, marginTop: 2 }}>Greyed: {rule.grey_reasons.join('; ')}.</div>}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
        <KpiTile label="Net a trade after costs" value={r3(rule.net_r)} sub={`${usd(rule.net_usd)} per ${run.cost.symbol} (sum / N)`} color={rule.net_r > 0 ? MC.green : MC.red} />
        <KpiTile label="Edge over random timing" value={r3(rule.edge_over_random_r)} sub={`random timing beats it ${pct(rule.placebo_p)} of the time`} color={rule.edge_over_random_r > 0 ? MC.green : MC.red} />
        <KpiTile label="Consistency" value={`${rule.years_positive} / ${rule.years_n} years`} sub={`${rule.n} trades · halves ${r3(rule.halves_net_r[0])} / ${r3(rule.halves_net_r[1])}`} />
        <KpiTile label="Luck check" value={rule.dsr == null ? '--' : pct(rule.dsr)} sub={`chance it beats the luckiest of ${run.n_trials.toLocaleString()} tries (needs 90%)`} color={rule.dsr >= 0.9 ? MC.green : MC.amber} />
      </div>
      <div style={{ marginTop: 8 }}><YearBars years={rule.years} /></div>
      <DetailsToggle label="Details">
        <div style={{ ...smallText, ...numStyle }}>
          90% day-block range of the net: {r3(rule.ci90_net_r[0])} to {r3(rule.ci90_net_r[1])} · gross {r3(rule.gross_r)} vs random {r3(rule.random_gross_r)} ·
          best 5 days = {rule.top5_share == null ? '--' : pct(rule.top5_share)} of the total · days {rule.days}<br />
          R = the session move as a share of the prior 20-day average range (ADR20), so 2016 and 2025 weigh alike; $ is per micro at each
          trade&apos;s own price level, so later years weigh more. Costs: {run.cost.basis}. Tries on this data: {run.n_trials.toLocaleString()} (the
          ledger&apos;s count for this history + Lab runs; this run added {run.k_choices}). Engine {run.config.engine} · config {run.config_hash.slice(0, 10)}.
        </div>
      </DetailsToggle>
      <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        <button type="button" disabled title="The one-shot CONFIRM on held-back data arrives with the Strategy Builder (P5)"
          style={{ minHeight: 34, padding: '3px 12px', borderRadius: 8, fontSize: 12.5, fontWeight: 700, color: MC.muted, background: 'transparent', border: '1px solid rgba(148,163,184,0.3)', opacity: 0.6 }}>
          CONFIRM (arrives in P5)
        </button>
      </div>
      {!greyed && rule.verdict !== 'NO EDGE' && (
        <div style={{ marginTop: 8 }}>
          <SendToClaude prefill={{ question: `Is this real? ${ruleText} (${run.config.root}, Factor Explorer: ${rule.verdict})`,
            details: `${rule.why}. Net ${r3(rule.net_r)} a trade, edge over random ${r3(rule.edge_over_random_r)}, ${rule.years_positive}/${rule.years_n} years, ${rule.n} trades, luck check ${pct(rule.dsr)} after ${run.n_trials} tries.`,
            source: 'factor-explorer', config: { ...run.config, bucket: rule.bucket, direction: rule.direction, session: session.key } }} />
        </div>
      )}
    </div>
  );
}

function SessionPanel({ sk, s, run }) {
  const [open, setOpen] = useState(null);
  return (
    <div style={{ ...subBox, flex: '1 1 420px', minWidth: 300 }}>
      <div style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>{s.label}</div>
      <div style={smallText}>{s.with_bucket.toLocaleString()} of {s.decisions.toLocaleString()} sessions have a reading. Average move by bucket:</div>
      <BucketBars buckets={s.buckets} />
      {s.rules.map((x) => {
        const k = `${x.bucket}|${x.direction}`; const v = VERDICT[x.verdict] || VERDICT['NO EDGE'];
        return (
          <div key={k} style={{ borderTop: '1px solid rgba(148,163,184,0.12)', padding: '5px 0' }}>
            <button type="button" onClick={() => setOpen(open === k ? null : k)} aria-expanded={open === k}
              style={{ display: 'flex', width: '100%', gap: 8, alignItems: 'center', background: 'none', border: 'none', padding: 0, cursor: 'pointer', color: MC.text, textAlign: 'left', flexWrap: 'wrap' }}>
              <Pill color={v.color}>{x.verdict}</Pill>
              <span style={{ fontSize: 13, opacity: x.tier === 'GREY' ? 0.75 : 1 }}>{x.bucket} · {x.direction}</span>
              <span style={{ fontSize: 12.5, color: MC.muted, ...numStyle }}>{x.tier === 'HIDDEN' ? `N ${x.n}` : `${r3(x.net_r)} net · ${r3(x.edge_over_random_r)} vs random · N ${x.n}`}</span>
            </button>
            {open === k && <RuleCard rule={x} run={run} session={{ ...s, key: sk }} />}
          </div>
        );
      })}
    </div>
  );
}

export default function FactorExplorer({ visible }) {
  const [list, setList] = useState(null);
  const [root, setRoot] = useState('NQ');
  const [factor, setFactor] = useState('vix_level');
  const [run, setRun] = useState(null);
  const [state, setState] = useState({ busy: false, err: null });
  useEffect(() => {
    if (!visible || list) return;
    fetch(`${API_URL}/lab/q/factors`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : r.json().then((j) => Promise.reject(new Error(j.error || `HTTP ${r.status}`)), () => Promise.reject(new Error(r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`)))))
      .then(setList).catch((e) => setState({ busy: false, err: e.message }));
  }, [visible, list]);
  const offered = useMemo(() => (list?.factors || []).filter((f) => f.domains.includes('market_explore')), [list]);
  const chosen = offered.find((f) => f.id === factor && !f.pending);

  async function go() {
    setState({ busy: true, err: null });
    try {
      const r = await fetch(`${API_URL}/lab/q/explore?root=${root}&factor=${encodeURIComponent(factor)}`, { cache: 'no-store' });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || (r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`));
      setRun(j); setState({ busy: false, err: null });
    } catch (e) { setState({ busy: false, err: e.message }); }
  }
  const chip = (on) => ({ minHeight: 34, padding: '3px 12px', borderRadius: 999, fontSize: 12.5, fontWeight: 700, cursor: 'pointer',
    color: on ? MC.text : MC.light, background: on ? 'rgba(20,184,166,0.22)' : 'transparent', border: `1px solid ${on ? 'rgba(20,184,166,0.6)' : 'rgba(148,163,184,0.3)'}` });

  return (
    <div style={cardBox}>
      <CardHead title="Factor Explorer" status="market history 2016 - May 2025 · every run is a counted try" />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
        {['NQ', 'ES'].map((r) => <button key={r} type="button" onClick={() => setRoot(r)} style={chip(root === r)}>{r}</button>)}
        <select value={factor} onChange={(e) => setFactor(e.target.value)} aria-label="Factor"
          style={{ minHeight: 34, fontSize: 13, borderRadius: 8, background: 'rgba(15,23,42,0.85)', color: MC.text, border: '1px solid rgba(148,163,184,0.3)', padding: '0 8px', maxWidth: '100%' }}>
          {offered.map((f) => <option key={f.id} value={f.id} disabled={!!f.pending}>{f.label}{f.pending ? ` (${f.pending})` : ''}</option>)}
        </select>
        <button type="button" onClick={go} disabled={state.busy || !chosen} style={{ ...chip(true), opacity: state.busy ? 0.6 : 1 }}>{state.busy ? 'Running…' : 'Run'}</button>
      </div>
      {chosen && <div style={{ ...smallText, marginTop: 6 }}>{chosen.source}. What is known about it: {chosen.role}.</div>}
      {state.err && <div style={{ fontSize: 13, color: MC.red, marginTop: 6 }}>Could not run: {state.err}</div>}
      {run && (
        <div style={{ marginTop: 10 }}>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            <Pill color={MC.blue}>{run.window.name} {run.window.from} .. {run.window.to}</Pill>
            <Pill color={MC.muted}>sealed year and vault never read</Pill>
            <span style={{ ...smallText }}>{run.config.root} · {run.factor.label} · {run.cached ? 'same run as before (not counted again)' : `try counted (${run.k_choices} choices)`} · {run.n_trials.toLocaleString()} tries on this data</span>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
            {Object.entries(run.sessions).map(([sk, s]) => <SessionPanel key={`${run.config_hash}${sk}`} sk={sk} s={s} run={run} />)}
          </div>
        </div>
      )}
      <div style={{ ...smallText, marginTop: 8 }}>
        A rule here = go long or short for the whole session when the factor sits in that bucket at the decision time (10:00 ET for RTH,
        18:00 ET for Globex). Buckets are thirds of the factor&apos;s own past 250 sessions, so no future data sorts today. The headline is the edge
        over random timing (the same number of trades at shuffled times), not raw profit. CONFIRMED only ever comes from a one-shot test on data
        the Lab has not shown.
      </div>
    </div>
  );
}
