import React, { useEffect, useMemo, useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, cardBox, subBox, smallText, CardHead, Pill, KpiTile, DetailsToggle, numStyle } from '../dashboard/MonitorPrimitives.jsx';
import ConfirmButton from './ConfirmButton.jsx';
import SetupSandbox from './SetupSandbox.jsx';
import MultiYearGauntlet from './MultiYearGauntlet.jsx';

// Strategy Builder (Research Lab P5, design v2 section 3e). Bounded: B0 (the live book with every live gate, hr-073) plus ONE skip rule
// built from a factor, replayed through the tournament's own simulate_book. Always shown against B0, against the same rule at shifted
// times, and against the $100-a-day target. Every run is a counted try (logged before any outcome is read). Numbers only from the engine.
const VERDICT = { 'WORTH TESTING': MC.green, 'COULD BE LUCK': MC.amber, 'NO EDGE': '#f87171', 'TOO FEW TRADES': MC.muted };
const usd0 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`);
const usd2 = (v) => (v == null ? '--' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);
const NONE = [];
const pct = (v) => (v == null ? '--' : `${Math.round(v * 100)}%`);

function Curves({ a, b }) {
  if (!a?.length) return null;
  const W = 640, H = 150, all = [...a, ...(b || [])].map((p) => p[1]);
  const lo = Math.min(0, ...all), hi = Math.max(0, ...all), n = a.length;
  const x = (i) => 6 + (i / Math.max(1, n - 1)) * (W - 12), y = (v) => 6 + (hi - v) / ((hi - lo) || 1) * (H - 12);
  const path = (c) => c.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join('');
  return (
    <div>
      <div style={{ fontSize: 11, color: MC.muted, fontWeight: 600, textTransform: 'uppercase' }}>Running total: B0 (grey) vs B0 + your rule (teal)</div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', marginTop: 4 }} role="img" aria-label="Running total of B0 and of B0 with the rule">
        <line x1="6" x2={W - 6} y1={y(0)} y2={y(0)} stroke="rgba(148,163,184,0.35)" strokeDasharray="4 4" />
        <path d={path(a)} fill="none" stroke={MC.muted} strokeWidth="1.6" />
        {b && <path d={path(b)} fill="none" stroke={MC.teal} strokeWidth="2" />}
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: MC.muted }}><span>{a[0][0]}</span><span>{a[n - 1][0]}</span></div>
    </div>
  );
}

function BookRow({ label, w }) {
  if (!w) return null;
  return (
    <tr>
      <td style={{ padding: '3px 8px 3px 0', color: MC.light }}>{label}</td>
      {['b0', 'rule'].map((k) => (
        <td key={k} style={{ padding: '3px 8px', ...numStyle, color: (w[k].net ?? 0) >= 0 ? MC.green : MC.red }}>
          {usd0(w[k].net)} <span style={{ color: MC.muted }}>· {w[k].trades} trades · worst run {usd0(-w[k].max_trailing_dd)}</span>
        </td>
      ))}
    </tr>
  );
}

export default function StrategyBuilder({ visible }) {
  const [builderMode, setBuilderMode] = useState('gauntlet');
  const [list, setList] = useState(null);
  const [factor, setFactor] = useState('vix_level');
  const [mode, setMode] = useState('skip');
  const [picked, setPicked] = useState(['High third']);
  const [scope, setScope] = useState('ALL');
  const [run, setRun] = useState(null);
  const [st, setSt] = useState({ busy: false, err: null });
  useEffect(() => {
    if (!visible || builderMode !== 'b0' || list) return;
    fetch(`${API_URL}/lab/q/factors`, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`))))
      .then(setList).catch((e) => setSt({ busy: false, err: e.message }));
  }, [visible, builderMode, list]);
  const offered = useMemo(() => (list?.factors || []).filter((f) => f.domains.includes('setups_recent')), [list]);
  const chosen = offered.find((f) => f.id === factor && !f.pending);
  const labels = chosen?.buckets || NONE;
  useEffect(() => {   // keep only buckets this factor has; nothing to do until the factor list has loaded
    if (labels === NONE) return;
    setPicked((p) => (p.every((b) => labels.includes(b)) ? p : p.filter((b) => labels.includes(b))));
  }, [labels]);
  const canRun = chosen && picked.length > 0 && picked.length < labels.length && !st.busy;

  async function go() {
    setSt({ busy: true, err: null });
    try {
      const q = `factor=${encodeURIComponent(factor)}&mode=${mode}&scope=${scope}&buckets=${encodeURIComponent(picked.join('|'))}`;
      const r = await fetch(`${API_URL}/lab/q/strategy?${q}`, { cache: 'no-store' });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || (r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`));
      setRun(j); setSt({ busy: false, err: null });
    } catch (e) { setSt({ busy: false, err: e.message }); }
  }
  const chip = (on, dis) => ({ minHeight: 34, padding: '3px 12px', borderRadius: 999, fontSize: 12.5, fontWeight: 700, cursor: dis ? 'default' : 'pointer',
    color: on ? MC.text : MC.light, background: on ? 'rgba(20,184,166,0.22)' : 'transparent', border: `1px solid ${on ? 'rgba(20,184,166,0.6)' : 'rgba(148,163,184,0.3)'}`, opacity: dis ? 0.5 : 1 });
  const sel = { minHeight: 34, fontSize: 13, borderRadius: 8, background: 'rgba(15,23,42,0.85)', color: MC.text, border: '1px solid rgba(148,163,184,0.3)', padding: '0 8px', maxWidth: '100%' };
  const R = run, rl = R?.reality;

  return (
    <div style={cardBox}>
      <CardHead
        title="Strategy Builder"
        status={builderMode === 'gauntlet'
          ? '9-Year Gauntlet (2016–25 EXPLORE) · 8-gate shoot-down scorecard + 200× coin-flip placebo'
          : builderMode === 'sandbox'
            ? 'Recent Setups Sandbox (~5m, 285 live setups) · instant multi-dial filter'
            : 'B0 + one rule · PROP (Lucid, 1 MNQ) · every run is a counted try'}
        right={(
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button type="button" onClick={() => setBuilderMode('gauntlet')} style={chip(builderMode === 'gauntlet')}>9-Year Gauntlet</button>
            <button type="button" onClick={() => setBuilderMode('sandbox')} style={chip(builderMode === 'sandbox')}>Recent Setups (5m)</button>
            <button type="button" onClick={() => setBuilderMode('b0')} style={chip(builderMode === 'b0')}>B0 Replay</button>
          </div>
        )}
      />
      {builderMode === 'gauntlet' ? (
        <MultiYearGauntlet visible={visible && builderMode === 'gauntlet'} />
      ) : builderMode === 'sandbox' ? (
        <SetupSandbox visible={visible && builderMode === 'sandbox'} />
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            <button type="button" style={chip(true)}>PROP (Lucid)</button>
            <button type="button" disabled style={chip(false, true)} title="Not trading the personal bucket for now (12-03); the builder judges everything as PROP">PERSONAL (off: not trading it)</button>
          </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', marginTop: 8 }}>
        <button type="button" onClick={() => setMode('skip')} style={chip(mode === 'skip')}>Skip fires when</button>
        <button type="button" onClick={() => setMode('take_only')} style={chip(mode === 'take_only')}>Take fires only when</button>
        <select value={factor} onChange={(e) => setFactor(e.target.value)} aria-label="Factor" style={sel}>
          {offered.map((f) => <option key={f.id} value={f.id} disabled={!!f.pending}>{f.label}{f.pending ? ` (${f.pending})` : ''}</option>)}
        </select>
        <span style={{ fontSize: 13, color: MC.muted }}>is</span>
        {labels.map((b) => (
          <button key={b} type="button" aria-pressed={picked.includes(b)} onClick={() => setPicked((p) => (p.includes(b) ? p.filter((x) => x !== b) : [...p, b]))} style={chip(picked.includes(b))}>{b}</button>
        ))}
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', marginTop: 8 }}>
        <span style={{ fontSize: 13, color: MC.muted }}>applies to</span>
        <select value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Applies to" style={sel}>
          {(list?.families || ['ALL']).map((f) => <option key={f} value={f}>{f === 'ALL' ? 'all setup fires' : f.replace(/_/g, ' ').toLowerCase()}</option>)}
        </select>
        <button type="button" onClick={go} disabled={!canRun} style={{ ...chip(true), opacity: canRun ? 1 : 0.5 }}>{st.busy ? 'Replaying B0… about a minute' : 'Run'}</button>
      </div>
      {chosen && <div style={{ ...smallText, marginTop: 6 }}>What is known about {chosen.label}: {chosen.role}. Pick some buckets, not all.</div>}
      {st.err && <div style={{ fontSize: 13, color: MC.red, marginTop: 6 }}>Could not run: {st.err}</div>}
      {R && (
        <div style={{ ...subBox, marginTop: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <Pill color={VERDICT[R.verdict] || MC.muted}>{R.verdict}</Pill>
            <span style={{ fontSize: 13.5, fontWeight: 600, color: MC.text }}>
              B0 {R.config.mode === 'skip' ? 'skipping' : 'taking only'} {R.config.scope === 'ALL' ? 'fires' : R.config.scope.replace(/_/g, ' ').toLowerCase() + ' fires'} when {R.factor.label} is {R.config.buckets.join(' or ').toLowerCase()}
            </span>
          </div>
          <div style={{ fontSize: 13, color: MC.light, marginTop: 4 }}>{R.why}.</div>
          <div style={{ ...smallText, marginTop: 2 }}>{R.window.from} .. {R.window.to} · {R.window.days} days · {R.changed_trades} of B0&apos;s trades changed · {R.cached ? 'same run as before (not counted again)' : `try counted (${R.k_choices} choices)`} · {R.n_trials.toLocaleString()} tries on this data</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            <KpiTile label="Gain over B0" value={usd0(R.gain)} sub={`${usd2(R.gain / R.window.days)} a day; ${R.halves.labels[0]} ${usd2(R.halves.per_day[0])} / ${R.halves.labels[1]} ${usd2(R.halves.per_day[1])} a day`} color={R.gain > 0 ? MC.green : MC.red} />
            <KpiTile label="Edge over shifted timing" value={usd0(R.placebo.edge_over_random)} sub={`the same pattern at shifted times does as well ${pct(R.placebo.p)} of the time (${R.placebo.n} replays)`} color={R.placebo.edge_over_random > 0 ? MC.green : MC.red} />
            <KpiTile label="Luck check" value={pct(R.dsr)} sub={`chance it beats the luckiest of ${R.n_trials.toLocaleString()} tries (needs 90%)`} color={R.dsr >= 0.9 ? MC.green : MC.amber} />
            <KpiTile label="$100 a day?" value={`${usd2(rl.rule_per_day)} / day`} sub={`with Lucid's $1 fee ${usd2(rl.lucid_per_day)} · B0 ${usd2(rl.b0_per_day)} · smallest edge this sample can see ${usd2(rl.mde_per_day)} a day`} color={rl.rule_per_day >= rl.target_per_day ? MC.green : MC.amber} />
          </div>
          <div style={{ marginTop: 10 }}><Curves a={R.books.all.b0.curve} b={R.books.all.rule.curve} /></div>
          <table style={{ fontSize: 12.5, marginTop: 8, borderCollapse: 'collapse' }}>
            <thead><tr><th style={{ textAlign: 'left', color: MC.muted, fontWeight: 600 }} /><th style={{ textAlign: 'left', color: MC.muted, fontWeight: 600, padding: '0 8px' }}>B0</th><th style={{ textAlign: 'left', color: MC.muted, fontWeight: 600, padding: '0 8px' }}>B0 + rule</th></tr></thead>
            <tbody>
              <BookRow label="All days" w={R.books.all} />
              <BookRow label={`Replay (to ${R.window.forward_start})`} w={R.books.replay} />
              <BookRow label="Forward" w={R.books.forward} />
              <tr>
                <td style={{ padding: '3px 8px 3px 0', color: MC.light }}>Lucid evaluations ($2k trailing / $3k target)</td>
                {['b0', 'rule'].map((k) => <td key={k} style={{ padding: '3px 8px', color: MC.light, ...numStyle }}>{R.prop_eval[k].passes} passed · {R.prop_eval[k].busts} busted</td>)}
              </tr>
            </tbody>
          </table>
          <DetailsToggle label="Details">
            <div style={{ ...smallText, ...numStyle }}>
              Tournament score vs B0 (same function the tournament uses): change {usd0(R.comparison.delta)} on {R.comparison.n_disagreed} disagreeing fires over {R.comparison.n_disagreed_sessions} days,
              bootstrap p {R.comparison.p_boot ?? '--'}, without the best day {usd0(R.comparison.jackknife_delta)}, up / down days both helped: {String(R.comparison.passes_both_directions ?? '--')}.
              Shifted-timing replays: median {usd0(R.placebo.median_net)}, 10-90% {usd0(R.placebo.p10)} .. {usd0(R.placebo.p90)} vs the rule {usd0(R.books.all.rule.net)}.
              {R.grey_reasons.length > 0 && ` Caveats: ${R.grey_reasons.join('; ')}.`} {R.basis}. Fires skipped by the rule: {R.skipped_fires}. Engine {R.config.engine} · B0 inputs built {String(R.config.context_built_at).slice(0, 16)} · config {R.config_hash.slice(0, 10)}.
            </div>
          </DetailsToggle>
          <div style={{ marginTop: 8 }}>
            <ConfirmButton kind="strategy" verdict={R.verdict} config={R.config} configHash={R.config_hash} summary={R.why} />
          </div>
        </div>
      )}
      <div style={{ ...smallText, marginTop: 8 }}>
        The rule can only remove trades from B0 (the live book with every live gate); the replay lets the day switch, off-for-the-day and the
        $1k daily loss limit react to it exactly as they would live. Because B0 has been losing, skipping almost anything looks better than
        B0, so the verdict rests on the shifted-timing comparison, not on beating B0. CONFIRM freezes the rule; Claude tests it once on days the
        Lab has not shown, after you say go.
      </div>
        </>
      )}
    </div>
  );
}
