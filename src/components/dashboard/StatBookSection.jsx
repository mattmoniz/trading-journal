import React, { useEffect, useMemo, useState } from 'react';
import { MC, cardBox, subBox, smallText, CardHead, DetailsToggle, Pill, numStyle } from './MonitorPrimitives.jsx';

// Stat book (register row 475, FROZEN prereg docs/STATBOOK_PREREG_20261212.md; cv-110: Models tab, its own sub-tab, no new top-level tab).
// Popular trader stats on NQ / ES / RTY / ZN since 2010, each beside the rate a RANDOM day gives at the same distance, day size and clock.
// Data (every number from scratch/statbook/results.json, hr-019):
//   /statbook.json        the book, rebuilt nightly by `scripts/statbook/stats.py nightly` (run_daily_calibration.sh); falls back to the
//                         slim learning_monitor.json key statBook (all-days lines only) when the file is missing.
//   /statbook_today.json  today's readings, written every 5 min on weekdays by `scripts/statbook/today.py --nq-only` (cron) and nightly.
// Polls today's file every 60 s only while this sub-tab is visible (cv-047). Every field tolerates being absent (cv-112).

const VERDICT = {
  HOLDS: { word: 'real lean', color: MC.green },
  PARTLY: { word: 'small lean', color: MC.amber },
  'DISTANCE ONLY': { word: 'just distance', color: MC.muted },
  'TOO FEW': { word: 'too few', color: MC.muted },
  ERROR: { word: 'error', color: MC.red },
};
const vinfo = (v) => (v && v.startsWith('REFERENCE') ? { word: 'reference', color: MC.blue } : VERDICT[v] || { word: v || '—', color: MC.muted });
const isSize = (label) => /ADR20/.test(label || '') && !/share/.test(label || '');
const fmt = (label, x) => (x == null ? '—' : isSize(label) ? `${Number(x).toFixed(2)}×` : `${Math.round(100 * x)}%`);
const strip = (label) => (label || '').replace(/^(S\d\d|I\d\d)\s+/, '');
const code = (label) => ((label || '').match(/^(S\d\d|I\d\d)/) || [''])[0];
const MARKETS = ['NQ', 'ES', 'RTY', 'ZN'];
const VIXWORD = { lowVIX: 'low VIX', midVIX: 'middle VIX', highVIX: 'high VIX' };
const ERAWORD = { all: 'all years', E1: '2010-16', E2: '2017-22', E3: '2023 on' };

function Odds({ label, b, prefix = 'On days like this' }) {
  if (!b) return null;
  if (b.values) {
    return <div style={{ ...smallText, color: MC.light }}>{prefix}: {Object.entries(b.values).map(([k, v]) => `${ERAWORD[k] || k} ${typeof v === 'number' && v <= 1 ? `${Math.round(100 * v)}%` : v}`).join(', ')}</div>;
  }
  const vi = vinfo(b.verdict);
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginTop: 2 }}>
      <span style={{ fontSize: 13, color: MC.light, ...numStyle }}>
        {prefix}: <b style={{ color: MC.text }}>{fmt(label, b.real)}</b> (random {fmt(label, b.base)}, n {b.n})
      </span>
      <Pill color={vi.color}>{vi.word}</Pill>
    </div>
  );
}

function Reading({ r }) {
  const bk = r.book;
  return (
    <div style={{ ...subBox, marginTop: 6 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>{r.title}</span>
        {r.state && <span style={{ fontSize: 11.5, color: MC.muted }}>{r.state}</span>}
      </div>
      <div style={{ fontSize: 13, color: MC.light, lineHeight: 1.45, marginTop: 2, ...numStyle }}>{r.now}</div>
      {bk && (
        <>
          <div style={{ ...smallText, marginTop: 4 }}>{strip(bk.label)}</div>
          <Odds label={bk.label} b={bk.all} />
          {bk.vix && <Odds label={bk.label} b={bk.vix} prefix={`With ${VIXWORD[bk.vix.group] || bk.vix.group} (today's group)`} />}
        </>
      )}
    </div>
  );
}

// Day outlook (register row 476, prereg docs/STATBOOK_OUTLOOK_PREREG_20261212.md, scripts/statbook/outlook.py): 'days like today' matched on
// several readings at once at 09:30 and 10:30, vs all prior days; every live outlook frozen in statbook_outlook and graded nightly.
const pc = (x) => (x == null || Number.isNaN(x) ? '—' : `${Math.round(100 * x)}%`);
const DIST_KEYS = new Set(['onh', 'onl', 'pdh', 'pdl', 'gf']); // touch lines: their history skill comes mostly from distance (the open's place)

function OutlookLine({ l }) {
  const tag = l.hist === 'skill' ? 'history: better than usual' : l.hist === 'none' ? 'history: no better than usual' : '';
  if (Array.isArray(l.classes)) {
    return (
      <div style={{ borderTop: `1px solid ${MC.grid}`, padding: '5px 0' }}>
        <div style={{ fontSize: 13, color: MC.text }}>{l.label} <span style={{ fontSize: 11.5, color: MC.muted }}>{tag}</span></div>
        <div style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>
          {l.classes.map((c, i) => `${c} ${pc(l.p?.[i])} (usually ${pc(l.base?.[i])})`).join(' · ')} &middot; n {l.n}
        </div>
      </div>
    );
  }
  const arrow = l.lean > 0 ? '▲ more than usual' : l.lean < 0 ? '▼ less than usual' : 'about usual';
  return (
    <div style={{ borderTop: `1px solid ${MC.grid}`, padding: '5px 0' }}>
      <div style={{ fontSize: 13, color: MC.text }}>{l.label} <span style={{ fontSize: 11.5, color: MC.muted }}>{tag}{DIST_KEYS.has(l.key) ? ' · mostly distance' : ''}</span></div>
      <div style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>{pc(l.p)} vs usually {pc(l.base)} &middot; n {l.n} &middot; {arrow}</div>
    </div>
  );
}

function OutlookPanel({ o }) {
  const cps = Array.isArray(o?.checkpoints) ? o.checkpoints : [];
  const [pick, setPick] = useState(null);
  if (!o) return null;
  if (o.error) return <div style={{ ...smallText, color: MC.red, marginTop: 6 }}>Day outlook failed: {o.error}</div>;
  if (cps.length === 0) return null;
  const x = cps.find((c) => c.cp === pick) || cps[cps.length - 1];
  const h = o.history?.[x.cp]?.dt;
  const fw = o.forward?.cps?.[x.cp];
  const fdt = fw?.lines?.dt;
  const chip = (on) => ({ fontSize: 12, padding: '3px 9px', borderRadius: 8, cursor: 'pointer', border: `1px solid ${on ? MC.blue : MC.border}`, background: on ? 'rgba(59,130,246,0.18)' : 'transparent', color: on ? MC.text : MC.light });
  const dt = x.dayType || {};
  return (
    <div style={{ ...subBox, marginTop: 8, borderColor: MC.blue }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>Day outlook at {x.clock}</span>
        {o.provisional && <Pill color={MC.amber}>preview: last price as the open</Pill>}
        {cps.length > 1 && cps.map((c) => <button key={c.cp} type="button" style={chip(c.cp === x.cp)} onClick={() => setPick(c.cp)}>{c.clock}</button>)}
      </div>
      <div style={{ ...smallText, marginTop: 2 }}>Today: {(x.today || []).join(', ') || '—'}</div>
      <ul style={{ margin: '6px 0 4px 18px', padding: 0 }}>
        {(x.narrative || []).map((t) => <li key={t} style={{ fontSize: 13.5, color: MC.text, lineHeight: 1.5 }}>{t}</li>)}
      </ul>
      {Array.isArray(dt.p) && (
        <div style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>
          Day type: quiet {pc(dt.p[0])} · normal {pc(dt.p[1])} · big {pc(dt.p[2])} (all days {pc(dt.base?.[0])} / {pc(dt.base?.[1])} / {pc(dt.base?.[2])})
        </div>
      )}
      <div style={{ ...smallText, marginTop: 2 }}>
        {x.n} days like this out of {x.nBase}, matched on {(x.matchedOn || []).join(', ') || 'nothing (all days)'}{x.dropped?.length ? `; dropped (too few days): ${x.dropped.join(', ')}` : ''}.
      </div>
      <DetailsToggle label="Every line, and how well this has worked">
        {(x.lines || []).map((l) => <OutlookLine key={l.key} l={l} />)}
        <div style={{ fontSize: 12.5, color: MC.light, marginTop: 8, lineHeight: 1.5 }}>
          {h?.bss != null ? (
            <>History check ({o.historyWindow?.[0]} to {o.historyWindow?.[1]}, each day built only from earlier days, n {h.n}): the day-type call at {x.clock} was {Math.round(100 * h.bss)}% better than the all-days rate
              {h.byEra ? ` (2017-22 ${pc(h.byEra.E2?.bss)}, 2023 on ${pc(h.byEra.E3?.bss)}${h.byEra.E3?.passed === false ? ', not clearly better since 2023' : ''})` : ''}.
              {h.calib && ` When it gave quiet 50%+, quiet happened ${pc(h.calib.quiet?.hit)} (n ${h.calib.quiet?.n}); big 50%+, big happened ${pc(h.calib.big?.hit)} (n ${h.calib.big?.n}).`}</>
          ) : 'History check not run yet.'}
        </div>
        <div style={{ fontSize: 12.5, color: MC.light, marginTop: 4, lineHeight: 1.5 }}>
          {fw && fw.days > 0
            ? `Live record: ${fw.days} graded day${fw.days === 1 ? '' : 's'}${fw.early ? ` (early: first read at ${o.forward.firstRead})` : ''}; day type ${fdt?.bss != null ? `${Math.round(100 * fdt.bss)}% vs the all-days rate` : 'not enough days for a score yet'}.`
            : 'Live record: no graded days yet. Each checkpoint is frozen the first time it is written and graded that night.'}
        </div>
        <div style={{ ...smallText, marginTop: 4 }}>Information only: nothing trades on it. Look {o.wfLook ?? '—'}, prereg docs/STATBOOK_OUTLOOK_PREREG_20261212.md.</div>
      </DetailsToggle>
    </div>
  );
}

// Headlines (user 2026-12-12): the few items that move today's odds most, ranked and worded by scripts/statbook/today.py headlines().
function Headlines({ hs, err }) {
  if (err) return <div style={{ ...smallText, color: MC.red, marginTop: 6 }}>Headlines failed: {err}</div>;
  if (!Array.isArray(hs)) return null;
  return (
    <div style={{ ...subBox, marginTop: 8, borderColor: MC.amber }}>
      <div style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>Headlines</div>
      {hs.length === 0 ? (
        <div style={{ ...smallText, marginTop: 2 }}>Nothing moves today&apos;s odds much from an ordinary day (no item at least 5 points from usual).</div>
      ) : (
        <ol style={{ margin: '4px 0 0 18px', padding: 0 }}>
          {hs.map((h) => (
            <li key={h.text} style={{ marginTop: 4 }}>
              <div style={{ fontSize: 14, color: MC.text, lineHeight: 1.45 }}>{h.text}</div>
              <div style={{ fontSize: 11.5, color: MC.muted }}>{h.src}</div>
            </li>
          ))}
        </ol>
      )}
      <div style={{ ...smallText, marginTop: 4 }}>Ranked by how far each moves the odds from usual; only items that beat their baseline; played-out items drop off.</div>
    </div>
  );
}

// Morning edition (user 2026-12-12 'It should be published at 8am'): frozen by today.py at the first run after 08:00 ET; never changes during the day.
function MorningEdition({ e }) {
  if (!e) return null;
  if (e.error) return <div style={{ ...smallText, color: MC.red, marginTop: 6 }}>Morning edition failed: {e.error}</div>;
  const hs = Array.isArray(e.headlines) ? e.headlines : [];
  const pv = e.preview;
  return (
    <div style={{ ...subBox, marginTop: 8, borderColor: MC.green }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 14, fontWeight: 700, color: MC.text }}>Morning edition</span>
        <span style={{ fontSize: 11.5, color: MC.muted }}>published {(e.published || '').slice(11, 16)} ET, fixed for the day</span>
        {e.stale && <Pill color={MC.red}>price feed was stale</Pill>}
      </div>
      {hs.length === 0 ? <div style={{ ...smallText, marginTop: 2 }}>Nothing moved the odds much from an ordinary day.</div> : (
        <ol style={{ margin: '4px 0 0 18px', padding: 0 }}>
          {hs.map((h) => <li key={h.text} style={{ fontSize: 13.5, color: MC.text, lineHeight: 1.45, marginTop: 3 }}>{h.text}</li>)}
        </ol>
      )}
      {pv && Array.isArray(pv.dayType?.p) && (
        <div style={{ fontSize: 12.5, color: MC.light, marginTop: 4, ...numStyle }}>
          Pre-open match ({pv.n} days, last price as the open): quiet {pc(pv.dayType.p[0])} · normal {pc(pv.dayType.p[1])} · big {pc(pv.dayType.p[2])}
        </div>
      )}
      <div style={{ ...smallText, marginTop: 4 }}>{e.push?.ok ? 'Sent to your phone.' : `Not sent to the phone (${e.push?.note || 'no push'}).`} The live headlines below keep updating.</div>
    </div>
  );
}

function TodayPanel({ m, morning }) {
  if (!m) return <div style={smallText}>No readings for this market yet (they fill on the next run).</div>;
  if (m.error) return <div style={{ ...smallText, color: MC.red }}>Readings failed: {m.error}</div>;
  const head = m.live
    ? `Live, ${m.tradeDate} (${m.contract || '—'}), bars through ${m.lastBar ? m.lastBar.slice(11, 16) : '—'} ET${m.vixGroup && m.vixGroup !== 'na' ? `, ${VIXWORD[m.vixGroup] || m.vixGroup}` : ''}`
    : `Context for the ${m.forSession || 'next'} session, from the day ending ${m.basedOn || '—'}${m.vixGroup && m.vixGroup !== 'na' ? `, ${VIXWORD[m.vixGroup] || m.vixGroup}` : ''}`;
  const rs = Array.isArray(m.readings) ? m.readings : [];
  return (
    <div>
      <div style={{ fontSize: 13, color: MC.light, fontWeight: 600 }}>{head}</div>
      {m.stale && (
        <div style={{ fontSize: 13, color: MC.red, fontWeight: 600, marginTop: 2 }}>
          {m.live ? `Price feed is ${m.ageMin ?? '?'} min old: readings may be out of date.` : `This market's data is ${m.daysBehind} days behind: its minute bars are not refreshed nightly.`}
        </div>
      )}
      {m.note && <div style={{ ...smallText, marginTop: 2 }}>{m.note}</div>}
      {m.live && morning && morning.tradeDate === m.tradeDate && <MorningEdition e={morning} />}
      <Headlines hs={m.headlines} err={m.headlineError} />
      <OutlookPanel o={m.outlook} />
      {rs.length === 0 ? <div style={{ ...smallText, marginTop: 4 }}>Nothing to read yet.</div> : rs.map((r) => <Reading key={r.key} r={r} />)}
    </div>
  );
}

function BookLine({ l, vix }) {
  const vi = vinfo(l.verdict);
  return (
    <div style={{ borderTop: `1px solid ${MC.grid}`, padding: '6px 0' }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <span style={{ fontSize: 11.5, color: MC.muted }}>{code(l.label)}</span>
        <span style={{ fontSize: 13, color: MC.text, flex: 1, minWidth: 200 }}>{strip(l.label)}</span>
        <Pill color={vi.color}>{vi.word}</Pill>
      </div>
      {l.values ? (
        <div style={{ ...smallText, color: MC.light, ...numStyle }}>{Object.entries(l.values).map(([k, v]) => `${ERAWORD[k] || k} ${v <= 1 ? `${Math.round(100 * v)}%` : v}`).join(' · ')}{l.expect ? ` (expect ${l.expect})` : ''}</div>
      ) : l.real != null ? (
        <div style={{ fontSize: 13, color: MC.light, ...numStyle }}>{fmt(l.label, l.real)} vs random {fmt(l.label, l.base)} &middot; n {l.n}</div>
      ) : (
        <div style={smallText}>n {l.n ?? 0}</div>
      )}
      {(l.eras || vix.length > 0) && (
        <DetailsToggle label="By era and by VIX">
          {l.eras && !l.values && Object.entries(l.eras).map(([e, v]) => (
            <div key={e} style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>
              {{ E1: '2010-2016', E2: '2017-2022', E3: '2023 on' }[e] || e}: {Array.isArray(v) ? `${fmt(l.label, v[0])} vs ${fmt(l.label, v[1])} (n ${v[2]})` : JSON.stringify(v)}
            </div>
          ))}
          {l.eras && l.values && <div style={{ fontSize: 12.5, color: MC.light }}>{JSON.stringify(l.eras)}</div>}
          {vix.map((v) => (
            <div key={v.split} style={{ fontSize: 12.5, color: MC.light, ...numStyle }}>
              {VIXWORD[v.split.replace('vix_t=', '')] || v.split}: {fmt(l.label, v.real)} vs {fmt(l.label, v.base)} (n {v.n}) &middot; {vinfo(v.verdict).word}
            </div>
          ))}
        </DetailsToggle>
      )}
    </div>
  );
}

export default function StatBookSection({ slim, slimToday, active }) {
  const [book, setBook] = useState(null);
  const [today, setToday] = useState(null);
  const [mkt, setMkt] = useState('NQ');
  const [grp, setGrp] = useState('IB');
  const [only, setOnly] = useState('all');

  useEffect(() => {
    if (!active || book) return;
    fetch(`/statbook.json?t=${Date.now()}`, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).then((d) => d && setBook(d)).catch(() => {});
  }, [active, book]);

  useEffect(() => {
    if (!active) return undefined;
    const load = () => {
      if (document.visibilityState !== 'visible') return;
      fetch(`/statbook_today.json?t=${Date.now()}`, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).then((d) => d && setToday(d)).catch(() => {});
    };
    load();
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, [active]);

  const B = book || slim || null;
  const T = today || slimToday || null;
  const root = B?.roots?.[mkt];
  const lines = useMemo(() => {
    const all = Array.isArray(root?.lines) ? root.lines : [];
    const base = all.filter((l) => (l.split || 'all') === 'all' && l.group === grp);
    return base
      .filter((l) => only === 'all' || (only === 'lean' ? ['HOLDS', 'PARTLY'].includes(l.verdict) : l.verdict === 'DISTANCE ONLY'))
      .map((l) => ({ l, vix: all.filter((x) => x.label === l.label && (x.split || '').startsWith('vix_t=')) }));
  }, [root, grp, only]);

  if (!B) {
    return (
      <div style={cardBox}>
        <CardHead title="Stat book" badge="row 475" />
        <div style={smallText}>The stat book has not been built yet (it fills at the next nightly run).</div>
      </div>
    );
  }
  const chip = (on) => ({ fontSize: 12.5, padding: '4px 10px', borderRadius: 8, cursor: 'pointer', border: `1px solid ${on ? MC.blue : MC.border}`, background: on ? 'rgba(59,130,246,0.18)' : 'transparent', color: on ? MC.text : MC.light });
  const groups = Array.isArray(B.groups) ? B.groups : [];

  return (
    <div style={cardBox}>
      <CardHead title="Stat book" badge="row 475" right={<span style={{ fontSize: 11.5, color: MC.muted }}>book {B.built || '—'}</span>} />
      <div style={{ ...smallText, marginBottom: 8 }}>
        Popular trader stats since 2010, each beside what a random day does at the same distance, day size and time of day.
        &ldquo;Real lean&rdquo; = beats random in every era; &ldquo;just distance&rdquo; = true, but random price gets there as often.
      </div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        {MARKETS.filter((r) => B.roots?.[r]).map((r) => (
          <button key={r} type="button" style={chip(mkt === r)} onClick={() => setMkt(r)}>{r}{T?.markets?.[r]?.live ? ' · live' : ''}</button>
        ))}
      </div>

      <div style={{ fontSize: 14, fontWeight: 700, color: MC.text, marginTop: 4 }}>Today</div>
      <TodayPanel m={T?.markets?.[mkt]} morning={T?.morning} />
      {T?.generated && <div style={{ ...smallText, marginTop: 4 }}>Readings written {T.generated} ET.</div>}

      <div style={{ fontSize: 14, fontWeight: 700, color: MC.text, marginTop: 14 }}>The book: {mkt} ({root?.days ?? '—'} sessions, {root?.first} to {root?.last})</div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', margin: '6px 0' }}>
        {groups.map(([k, name]) => <button key={k} type="button" style={chip(grp === k)} onClick={() => setGrp(k)}>{name}</button>)}
      </div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
        {[['all', 'All'], ['lean', 'Real or small lean'], ['dist', 'Just distance']].map(([k, n]) => <button key={k} type="button" style={chip(only === k)} onClick={() => setOnly(k)}>{n}</button>)}
      </div>
      {lines.length === 0 ? <div style={smallText}>No lines in this group{only !== 'all' ? ' with that verdict' : ''} for {mkt}.</div> : lines.map(({ l, vix }) => <BookLine key={l.label} l={l} vix={vix} />)}
      <div style={{ ...smallText, marginTop: 8 }}>
        Sealed test year (2025-05-17 to 2026-06-14) left out. Size lines are in 20-day-range units: 1.00× = the average full 24-hour range of the last 20 days; a normal 09:30-16:00 day is smaller, so compare each line with its own random-day number. Internals cover 2016-04 to 2025-05.
        Look {B.look ?? '—'}, prereg {B.prereg || 'docs/STATBOOK_PREREG_20261212.md'}.
      </div>
    </div>
  );
}
