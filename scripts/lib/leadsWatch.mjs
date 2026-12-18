// Leads to watch (user 2026-12-02: "What else has looked promising ... That's what I wanna watch, sort of keep an eye on").
// A short curated list of the promising leads (memory project_leads_map_tie_in_20261202), each with its research status, its live /
// forward COUNTS (never P&L: forward reads stay blind until their pre-registered read, hr-019 / cv-006) and the date or count of its next
// read. Built nightly into public/learning_monitor.json .leadsWatch by scripts/learning_monitor_build.mjs, rendered at the top of the
// phone page's Health > Research section. Every part fails soft (a missing source shows "no data", never a guessed number).
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../../server/db.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const readJson = (rel) => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, rel), 'utf8')); } catch { return null; } };

function findById(obj, id, depth = 0) {             // the tournament nests its books; find the entry with this id anywhere inside
  if (!obj || typeof obj !== 'object' || depth > 8) return null;
  if (!Array.isArray(obj) && obj.id === id) return obj;
  for (const v of Object.values(obj)) { const r = findById(v, id, depth + 1); if (r) return r; }
  return null;
}

// V1 "VIX down-trend" exactly as scripts/grind_up/vix_exit_read.py vix_flags (register row 224): the prior close below the mean of the
// last 5 closes (that close included), known before the session.
async function vixDownByDate(dates, queryFn) {
  if (!dates.length) return {};
  const r = await queryFn(`SELECT trade_date::text AS d, close::float AS c FROM iv_daily_history WHERE symbol = 'VIX' AND close > 0
                           AND trade_date >= $1::date - 20 AND trade_date < $2 ORDER BY trade_date`, [dates[0], dates[dates.length - 1]]);
  const rows = r.rows, out = {};
  for (const d of dates) {
    const prior = rows.filter((x) => x.d < d);
    if (prior.length < 5) { out[d] = null; continue; }
    const last5 = prior.slice(-5), prev = last5[4].c, mean = last5.reduce((a, x) => a + x.c, 0) / 5;
    out[d] = prev < mean;
  }
  return out;
}

export async function leadsWatch(out, { queryFn = query } = {}) {
  const leads = [];
  const safe = async (fn) => { try { return await fn(); } catch (e) { return { error: e.message }; } };

  // 1. VIX1D / VIX -> bigger day (CONFIRMED, row 163) + the tournament challenger that stands B0 down on high-ratio days
  const ch = findById(out?.onoffShadow?.tournament, 'vix1d_regime_standdown');
  leads.push({ key: 'vix1d', status: 'PROVEN', row: 163, name: 'Big-day flag: 0DTE demand (VIX1D / VIX)',
    what: 'High prior-close VIX1D / VIX = a clearly bigger NQ range (confirmed on the sealed year). Size only, no direction. Shown live as the 0DTE Day / Tomorrow chips; arms the 0DTE breakout.',
    counts: [{ label: 'B0 + stand down on high-ratio days (tournament challenger): sessions', count: ch?.forward?.sessions ?? null },
      { label: 'its trades', count: ch?.forward?.trades ?? null }],
    next: 'Tournament promote rule (slow clock); P&L hidden until then' });

  // 2. T5A 2-hour move size (rows 233 / 240): the live scorer's state
  const t5 = readJson('scratch/stat_model/v3/live/NQ_t5a_live.json');
  leads.push({ key: 't5a', status: 'PROVEN', row: 240, name: 'Next-2-hours move size (T5 forecast)',
    what: 'Beats a strong baseline at forecasting how big the next 2 hours will be. Not direction, no profit on its own, does not pick winning setup fires (row 241). Shown live as the 2H Move chip.',
    counts: [{ label: 'live forecasts today', count: t5?.events ? t5.events.length : null }],
    live: t5 ? (t5.state === 'OK' && t5.latest ? `latest ~${Math.round(t5.latest.pred_pts)} pts (${Math.round((t5.latest.pct60 ?? 0) * 100)}th pct)` : t5.state) : 'scorer not running',
    next: 'Used as a regime input in the next pre-registered tests' });

  // 3 + 4. Grind-up long (SHADOW) and the falling-VIX split, counts only
  const g = await safe(async () => {
    const r = await queryFn(`SELECT trade_date::text AS d, COUNT(*)::int AS n FROM active_setups WHERE setup_type = 'GRIND_UP_LONG'
                             AND trade_date >= '2026-11-30' GROUP BY 1 ORDER BY 1`);
    const days = r.rows.map((x) => x.d), down = await vixDownByDate(days, queryFn);
    const total = r.rows.reduce((a, x) => a + x.n, 0);
    const onDown = r.rows.reduce((a, x) => a + (down[x.d] === true ? x.n : 0), 0);
    const onUp = r.rows.reduce((a, x) => a + (down[x.d] === false ? x.n : 0), 0);
    return { total, onDown, onUp };
  });
  leads.push({ key: 'grind', status: 'WATCHING', row: 221, name: 'Grind-up long (your idea, SHADOW)',
    what: 'Held up on the sealed year; the 10-year history (row 247) was only weakly positive, so the live record decides. No Sim1 orders.',
    counts: [{ label: 'live fires since 2026-11-30', count: g.total ?? null, target: 120 }],
    next: 'Harm check at 60 fires; read at 120 fires or 2027-05-30, whichever first' });
  leads.push({ key: 'grind_vix', status: 'LEAD', row: 224, name: 'Grind-up on falling-VIX days (your "falling VIX = calm = up")',
    what: 'Pointed the right way in both history windows, just short of the strict bar. Read on the live grind fires with the same VIX definition.',
    counts: [{ label: 'grind fires on falling-VIX days', count: g.onDown ?? null }, { label: 'on rising-VIX days', count: g.onUp ?? null }],
    next: 'Reported with the grind-up read' });

  // 5. v2 Globex timing (forward shadow), counts only
  const v2 = readJson('scratch/stat_model/forward/forward_summary.json');
  leads.push({ key: 'v2', status: 'WATCHING', row: 228, name: 'Stat model v2: Globex timing (forward shadow)',
    what: 'Borderline positive on ES history. Logged forward on new sessions only, no orders.',
    counts: [{ label: 'forward sessions', count: v2?.sessions ?? null }, { label: 'forward trades', count: v2?.trades ?? null, target: 100 }],
    next: 'Kill check at 100 trades; full read after 2 years' });

  // 6. Failed sweep reversal contango skip (row 136), counts only
  const fc = out?.forwardVariants?.fsrContango;
  leads.push({ key: 'fsr_contango', status: 'WATCHING', row: 136, name: 'Skip failed-sweep reversals in VX contango (forward shadow)',
    what: 'The one properly powered VX finding: those fires did poorly in contango. A skip rule is logged forward, no orders.',
    counts: [{ label: 'forward fires', count: fc?.fires ?? null, target: fc?.targetFires ?? 150 }],
    next: `Read at ${fc?.targetFires ?? 150} fires` });

  // 7. Higher-timeframe lean (row 238): forward summary once written
  const htf = readJson('scratch/stat_model/htf_dir/forward/NQ_forward_summary.json');
  leads.push({ key: 'htf', status: 'CONTEXT', row: 238, name: 'Bigger-picture lean (4-hour / multi-day inputs)',
    what: 'Small positive on NQ history, did not pass on ES. Context only.',
    counts: [{ label: 'forward sessions', count: htf?.sessions ?? null }],
    live: htf ? null : 'no forward summary written yet',
    next: 'Context for the next tests; no read scheduled' });

  // 8. ES agreement at NQ floor turns: no forward log exists (hr-001: flagged here, not hidden)
  leads.push({ key: 'es_floor', status: 'CONTEXT', row: null, name: 'ES agreeing at NQ floor turns',
    what: 'Pointed the right way, interval still touches zero. Context only.',
    counts: [], live: 'no forward log yet: needs one before it can be watched',
    next: 'Add a forward log, or fold into the next pre-registered regime test' });

  // 9. Ease-of-movement ratio, US session (row 290, look 853). User 2026-12-04: "I do think that the ratio makes sense and we should keep
  // that lead warm because it might be cumulative to the next one". Seen below the pre-set size bar, so a LEAD only; the count is the
  // frozen rule's history events from the runner's own counts file (no result number is typed here, hr-019).
  const ea = readJson('scratch/edge_plan/ease_asym/counts.json');
  leads.push({ key: 'ease_ratio', status: 'LEAD', row: 290, name: 'Ease-of-movement ratio, US session (your idea)',
    what: 'Over 30 minutes: how far price rose per contract bought against how far it fell per contract sold. At its extremes the next two hours leaned the same way a little, in every period tested and on ES. Real but small: under the size bar and no bigger than plain momentum. Follow-up (row 294): built up over four hours before a break it did not call the side, and with the four-hour total behind it the trade improved only a little, overnight. Most of its money came from its first reading of the day, at 10:00 (the opening half hour).',
    counts: [{ label: 'history events, US session, 2016 to 2025', count: ea?.NQ?.RTH?.ER?.n ?? null }],
    live: 'no forward log yet',
    next: 'Opening-half-hour test (pre-registered, wider trigger) and a forward log, both on your go' });

  // 10. Cumulative bought-at-ask vs sold-at-bid (row 293, look 856). User 2026-12-04: "Look at it cumulatively all the cumulative aggregate bid
  // size vs ask sizes before it breaks". Two parts cleared the frozen bar on history only; counts come from the runner's counts file (hr-019).
  // Amendment A1 (look 858): the before-the-break reading is taken 30 minutes before the break bar (15 carried a built-in bias); at that
  // read time the overnight side call no longer clears the pass bar, so the wording below says "lean", and the count is the amended one.
  const cb = readJson('scratch/edge_plan/cum_before_break/counts.json');
  const cbA = readJson('scratch/edge_plan/cum_before_break/result_amend.json');
  leads.push({ key: 'cum_flow', status: 'LEAD', row: 293, name: 'Cumulative bought vs sold before a break (your idea)',
    what: 'Before a break, the running total of buying against selling leans the way it then breaks somewhat more often than not: overnight over the last four hours or the whole session, in the US session over the last one to two hours. After a measurement correction this is a modest lean, below the pass bar: a lead only. Separately, an extreme four-hour total in a quiet US-session market tended to keep going for two hours, mostly in the morning; that part is unchanged. History only so far; small per trade.',
    counts: [{ label: 'overnight breaks with a one-sided 4-hour total, 2016 to 2025', count: cbA?.H240_GLX?.n ?? cb?.NQ?.GLX?.one_sided?.CD240 ?? null },
      { label: 'US-session ride events, 2016 to 2025', count: cb?.NQ?.RTH?.ride_events_quiet ?? null }],
    live: 'no forward log yet',
    next: 'One held-back-year check (at the corrected read time) and a forward log, both on your go' });

  // 11. One-sided opening half hour (row 295, look 860; audit looks 861 / 862). User 2026-12-04: "There is something to that ratio idea".
  // The ratio at its first reading of the US session, registered and tested on days not looked at before. Counts from the runner's own
  // counts file (hr-019); row 296 (2026-12-04): the in-before form confirmed on 2011-2016; the first-second move is a clock effect, not a report effect.
  const oh = readJson('scratch/edge_plan/opening_half_hour/counts.json');
  const ohv = readJson('scratch/edge_plan/opening_half_hour_vault/vault_result.json')?.registered?.IN_BEFORE;   // row 296, look 865 (counts from the result file, hr-019)
  const ohf = readJson('public/forward_shadow_counts.json')?.openHalfHour;   // row 297 forward paper log: BLIND counts only (no outcome field exists in it)
  const ohp = readJson('public/forward_shadow_counts.json')?.openHalfHourPush;   // row 309: the 10:00 push health count (with / against the open on forward trade days)
  const ohs = readJson('scratch/edge_plan/opening_half_hour_sealed/sealed_result.json');   // row 298, looks 888 / 889: the held-back data, one look (numbers from the result file, hr-019)
  const oha = readJson('scratch/edge_plan/opening_half_hour_sealed/autopsy/autopsy.json')?.NQ;   // look 891: is the 10:00 push still there
  const ohHeld = ohs?.primary?.zone
    ? ` Held-back check (May 2025 to Dec 2026, one look, ${ohs.primary.n} trades): the regular form came out ${String(ohs.primary.zone).toLowerCase()} (${ohs.primary.barriers[0]} targets, ${ohs.primary.barriers[1]} stops, ${ohs.primary.barriers[2]} neither): positive but too small to count as a pass.`
      + (ohs.tight?.zone ? ` The tight stop-and-target form came out ${String(ohs.tight.zone).toLowerCase()} (${ohs.tight.barriers[0]} targets, ${ohs.tight.barriers[1]} stops) and is dropped.` : '')
      + (oha?.verdict ? ` The push at 10:00 itself is ${oha.verdict === 'INTACT' ? 'still there' : oha.verdict === 'GONE' ? 'gone' : 'weaker'} (${oha.held.with_} mornings with the opening, ${oha.held.against} against). Confirmed on 2011 to 2016, unproven on today's market.` : '')
    : ' Not yet checked on the held-back year or forward.';
  leads.push({ key: 'open_half_hour', status: 'LEAD', row: 296, name: 'One-sided opening half hour carries on (your ratio, in before 10:00)',
    what: 'At 09:59, when the opening so far has been one-sided by your ratio (top or bottom fifth of the last 60 openings), enter with it and hold up to two hours with the standard stop and target. First seen on 2016 to 2025, then confirmed on 2011 to 2016, history never used for this idea: every year positive, both halves, long and short against their baselines, ES the same way. Why the entry has to be before 10:00: part of the gain is a jump at exactly 10:00:00 that usually goes the way the opening went. It happens on ordinary days (a clock effect, not news). Entering a minute after 10:00 is still positive but did not clear the bar alone. The most one-sided tenth of openings carries most of it.' + ohHeld,
    counts: [{ label: 'trades in the 2011 to 2016 check', count: ohv?.n ?? null }, { label: 'targets', count: ohv?.barriers?.[0] ?? null }, { label: 'stops', count: ohv?.barriers?.[1] ?? null },
      { label: 'history test days 2016 to 2025', count: oh?.NQ?.RTH?.test_events ?? null }, { label: 'held-back trades, May 2025 to Dec 2026', count: ohs?.primary?.n ?? null }],
    live: `Nightly paper log on since 2026-12-05 (row 297; counts only until a read): ${ohf?.sessions ?? 0} sessions, ${ohf?.n ?? 0} trades (${ohf?.long ?? 0} long, ${ohf?.short ?? 0} short); next read at ${ohf?.target ?? 40}. Also places Sim1 orders as STRONG_OPEN_LONG / _SHORT (row 304). Health count (row 309): on ${ohp?.days ?? 0} trade days the first second after 10:00 went with the open ${ohp?.with ?? 0} times, against ${ohp?.against ?? 0}${ohp?.history_share != null ? ` (history about ${Math.round(ohp.history_share * 100)} in 100)` : ''}; one reading at ${ohp?.target ?? 40} days.`,
    next: 'The paper log decides. Its first read at 40 trades (about 4 to 5 months) can flag a collapse; proving it takes years. Sim1 shows whether the fills land before 10:00.' });

  // 12. Break and run (row 325, look 941: confirmed on 2010-2016; on Sim1 + paper log as row 328, user 2026-12-05: "Yea lets build it for sim 1").
  // History numbers from the result file (hr-019). Forward counts from the paper log's BLIND counts (no outcome field exists in them).
  const readJsonNaN = (rel) => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, rel), 'utf8').replace(/\bNaN\b/g, 'null')); } catch { return null; } };   // Python wrote bare NaN in this file
  const brv = readJsonNaN('scratch/edge_plan/older_years_checks/vault_result_A.json')?.result;
  const brf = readJson('public/forward_shadow_counts.json')?.breakRun;
  const brUsd = (x) => (x == null || !Number.isFinite(Number(x)) ? '?' : `${Number(x) >= 0 ? '+' : '-'}${Math.abs(Math.round(Number(x)))}`);
  const brPct = (x) => (x == null || !Number.isFinite(Number(x)) ? '?' : `${Math.round(100 * Number(x))}%`);
  const brBook = brv?.nq?.BOOK, brAll = brv?.pooled;
  const brRecent = brAll?.by_year ? ['2023', '2024', '2025'].filter((y) => brAll.by_year[y]).map((y) => `${y} ${brUsd(brAll.by_year[y][1])}`).join(', ') : null;
  leads.push({ key: 'break_run', status: 'LEAD', row: 325, name: 'Break and run (first break of the overnight range or of the first hour, cash hours)',
    what: `The first time price breaks the overnight range (watched from 09:30) or the first hour's range (watched from 10:30), before 15:00, enter with the break on the next bar. Target = the range's size beyond the entry, stop = a quarter of it, out at 15:59. Most trades stop out (${brPct(brBook?.exits?.stop?.[0])} on 2010 to 2016); about ${brPct(brBook?.exits?.target?.[0])} reach the target and carry the result. Chosen on 2016 to 2025, then confirmed on 2010 to 2016, years it was not chosen on: ${brUsd(brBook?.usd)} dollars a trade on one MNQ at the 2026-12-04 range. Joined 2010 to 2025: ${brUsd(brAll?.usd)} a trade, ${brAll?.years_pos ?? '?'} of ${brAll?.years ?? '?'} years above zero${brRecent ? `; recent years ${brRecent}` : ''}. It is not an evaluation passer at one MNQ: the day-to-day swings are large against the gain.`,
    counts: [{ label: 'trades in the 2010 to 2016 check', count: brBook?.n ?? null }, { label: 'trades 2010 to 2025', count: brAll?.n ?? null }, { label: 'paper trades since 2026-12-07', count: brf?.n ?? 0 },
      { label: 'picker tag TAKEN', count: brf?.taken ?? 0 }, { label: 'picker tag SKIPPED', count: brf?.skipped ?? 0 },
      { label: 'plain rule: near half', count: brf?.rule_true ?? 0 }, { label: 'plain rule: far half', count: brf?.rule_false ?? 0 }],
    live: `On Sim1 as BREAK_RUN_ since 2026-12-05 (row 328). Paper log from 2026-12-07, counts only until its one read: ${brf?.sessions ?? 0} sessions with a trade, ${brf?.n ?? 0} trades (${brf?.on ?? 0} overnight range, ${brf?.ib ?? 0} first hour; ${brf?.long ?? 0} long, ${brf?.short ?? 0} short). ${brf?.read_done ? 'The read is done.' : brf?.ready_for_read ? 'READ DUE: it needs a run of the read stage.' : `One read at ${brf?.target ?? '?'} trades or on ${brf?.read_by ?? '?'}.`}`,
    next: 'One read of the paper log (60 trades or six weeks). NEGATIVE (under -100 dollars a trade): it leaves the Sim1 roster and keeps logging, with an autopsy in register row 328. Anything else: it keeps its seat to the six-week cap, then you decide. Sixty trades can only catch a breakdown; the evidence is the sixteen years of history. The picker tag (row 327) and the plain rule (row 329: the break bar closed in the half of the previous cash range that is on the side of the break) are logged beside each trade and decide nothing: the one look at 2010-2016 (row 332) did not confirm the picker, and the plain rule only leaned the same way.' });

  // 13-16. Positive setups from the 2026-12-13 edge hunt. User 2026-12-13: "If you find positive setups, save them regardless." Every number below is read
  // from the runner's own result file (hr-019); a missing file shows "?" (fail soft). Forward counts are BLIND (no outcome field exists in them).
  const fx = (x, d = 2) => (x == null || !Number.isFinite(Number(x)) ? '?' : Number(x).toFixed(d));
  const usd = (x) => (x == null || !Number.isFinite(Number(x)) ? '?' : `${Number(x) >= 0 ? '+' : '-'}$${Math.abs(Number(x)).toFixed(2)}`);
  const pct = (x) => (x == null || !Number.isFinite(Number(x)) ? '?' : `${Math.round(100 * Number(x))}%`);
  const nbr = readJson('scratch/edge_plan/noise_band_momentum/result.json')?.NQ;
  const nbf = readJson('public/forward_shadow_counts.json')?.noiseBandPaper;
  const nbh = readJson('scratch/edge_plan/noise_band_held_back/result.json')?.NQ;      // row 502: the one held-back look
  const nbRace = nbh?.race_63?.['1 contract(s)'];
  const nb0 = readJson('scratch/edge_plan/noise_band_stop/basis.json')?.['no stop'];      // row 505: the 200-dollar stop
  const nbb = readJson('scratch/edge_plan/noise_band_stop/basis.json'); const nbt = nbb?.['true 200'];      // prereg 11.3: a real 200-dollar stop on the rule's own cash-hours range
  const nbs = readJson('scratch/edge_plan/noise_band_stop/stage2.json'); const nbq = nbs?.['0.25']; const nbq2 = nbs?.['0.25 cap 2'];      // prereg 11.7: the seat's stop (0.25 x cash-hours ADR20), its 2-stop-out cap, the time check
  const nbWord = { 'HELD UP ON ITS OWN': 'held up on its own', 'NOT TOLD APART': 'not confirmed on its own, and not shown dead', 'WEAKER THAN ITS HISTORY': 'weaker than its history', 'CLEARLY NEGATIVE': 'clearly negative' }[nbh?.verdict] ?? '?';
  leads.push({ key: 'noise_band', status: 'LEAD', row: 500, name: 'Whole-day trend rule: price leaves its usual range around the open (published rule, NQ)',
    what: `On each half hour from 10:00, if NQ is outside the band of its usual move from the open for that time of day (14-session average), go with it; out when price comes back through the band or VWAP; flat at 16:00. Run exactly as published (Zarattini, Aziz, Barbon) on 2016 to 2025: ${usd(nbr?.mean)} a session on one MNQ after costs (t ${fx(nbr?.t)}), ${pct(nbr?.hit)} of trades win, both halves positive (${usd(nbr?.halves?.[0])} / ${usd(nbr?.halves?.[1])}), deepest drawdown $${fx(nbr?.max_drawdown, 0)}. Every trade was re-derived by separate code. Most of the profit comes from a few big one-way days. Those years overlap the paper's own sample, so it is not yet proven on a fresh period.`
      + (nb0?.today ? ` In-sample at today's cash-hours range one MNQ with no stop passes the 50K evaluation within 3 months ${pct(nb0.today['race 3 months, as measured']?.[0])} of the time and fails ${pct(nb0.today['race 3 months, as measured']?.[1])}, against ${pct(nb0.today['race 3 months, no edge']?.[0])} / ${pct(nb0.today['race 3 months, no edge']?.[1])} with no edge.` : '')
      + (nbh ? ` FRESH MONTHS, one look (May 2025 to Dec 2026, ${nbh.n_days} sessions, row 502): ${usd(nbh.mean)} a session (t ${fx(nbh.t)}): ${nbWord}. The first year averaged ${usd(nbh.parts?.['sealed year']?.[1])} a session, the six months after ${usd(nbh.parts?.['months after']?.[1])}; deepest fall $${fx(nbh.max_drawdown, 0)} on one MNQ. In the real order of those months a 3-month evaluation on one MNQ passed ${pct(nbRace?.passed)} of the time and failed ${pct(nbRace?.failed)}, so the in-sample pass figure above is not supported.` : '')
      + (nbq ? ` WITH A STOP (row 505, the same 2016 to 2025 years, so in-sample): no stop size from about $${fx(nbs?.['0.2']?.stop_usd_today, 0)} to $${fx(nbs?.['0.35']?.stop_usd_today, 0)} at today's range is told apart from no stop (a real 200-dollar stop ${usd(nbt?.mean)} a session, the seat's stop of a quarter of the usual cash-hours range ${usd(nbq.mean)}, no stop ${usd(nb0?.mean)}); much tighter stops clearly cost. The seat's stop is about $${fx(nbq.stop_usd_today, 0)} at today's range and ${pct(nbq.hard_stopped)} of trades end at it. The rule enters again after a stop-out, so the seat takes no new entry after 2 stop-outs in a session: ${usd(nbq2?.mean)} a session (t ${fx(nbq2?.t)}), worst session ${usd(nbq2?.today?.worst)} at today's range; taking the in-sample edge at face value that version passes a 3-month evaluation ${pct(nbq2?.today?.['race 3 months, as measured']?.[0])} of the time and fails ${pct(nbq2?.today?.['race 3 months, as measured']?.[1])}. An exit for trades still losing 15 minutes after entry was tested and did not help (${usd(nbs?.counted?.mean)} a session against the plain version).` : ''),
    counts: [{ label: 'trades 2016 to 2025', count: nbr?.trades ?? null }, { label: 'sessions tested', count: nbr?.n_days ?? null },
      { label: 'paper trades since 2026-12-14', count: nbf?.n ?? 0, target: nbf?.target ?? 60 }, { label: 'paper sessions', count: nbf?.sessions ?? 0 }],
    live: `Nightly paper log from 2026-12-14 (row 501; counts only until its one read): ${nbf?.sessions ?? 0} sessions, ${nbf?.n ?? 0} trades (${nbf?.long ?? 0} long, ${nbf?.short ?? 0} short). No orders.`,
    next: nbh ? 'A Sim1 order seat is built at your word (one MNQ, stop a quarter of the usual cash-hours range from the fill, no new entry after 2 stop-outs); its tests and an independent review passed and it is ON with real Sim1 orders since the 2026-12-14 16:58 ET flat restart (the user said yes after a clean rehearsal on 12-14); first possible order Tue 12-15 10:00. A replay beside the opening-range seat (row 508) found the two almost never collide, but one micro at the current range is large against the 2,000-dollar evaluation limit, so Claude recommends log-only on Sim1 until the paper log reads: your call (decision noise_band_seat_orders_or_log_only_20261213). The fresh-months look is spent (no second look). Not for the prop account and no added contracts. The paper log is read once at 60 trades or 2027-03-31; under -100 dollars a trade = NEGATIVE, with an autopsy in the register.'
      : 'Your go on the one look at the held-back months (May 2025 to Dec 2026). The paper log is read once at 60 trades or 2027-03-31; under -100 dollars a trade = NEGATIVE, with an autopsy in the register.' });

  const nbv9 = readJson('public/forward_shadow_counts.json')?.noiseBandVix9dPaper;
  leads.push({ key: 'noise_band_vix9d', status: 'LEAD', row: 505, name: 'Noise-band calm-day half-size tilt (prior-close VIX9D / VIX)',
    what: 'Same frozen NQ whole-day noise-band seat rule (quarter-ADR20 stop, max two stop-outs a day), scaled causal prior-close: full size (1.0x) when yesterday’s VIX9D / VIX exceeded its trailing 252-day median, and half size (0.5x) on calm days at or below that median. Paper forward log only from 2026-12-14 (leaves the frozen noiseBandPaper stream untouched).',
    counts: [
      { label: 'forward sessions', count: nbv9?.sessions ?? 0, target: nbv9?.target_sessions ?? 60 },
      { label: 'high VIX9D/VIX sessions (1.0x)', count: nbv9?.high_sessions ?? 0 },
      { label: 'calm sessions (0.5x)', count: nbv9?.low_sessions ?? 0 },
      { label: 'paper trades', count: nbv9?.n ?? 0 },
      { label: 'sessions waiting IV', count: nbv9?.waiting_iv ?? 0 },
    ],
    live: `Nightly paper log from 2026-12-14 (counts only until its one read): ${nbv9?.sessions ?? 0} sessions (${nbv9?.high_sessions ?? 0} high 1.0x, ${nbv9?.low_sessions ?? 0} calm 0.5x), ${nbv9?.n ?? 0} trades, ${nbv9?.waiting_iv ?? 0} waiting IV. No orders.`,
    next: `Paper log reads once at ${nbv9?.target_sessions ?? 60} sessions or ${nbv9?.read_by ?? '2027-03-31'}, whichever comes first (compares tilted vs flat 1.0x paired daily performance and HIGH minus LOW spread).` });

  const ao = readJson('scratch/edge_plan/authors_other_rules/result.json')?.NQ;                 // row 503: two more published rules by the same authors
  const fsc = readJson('public/forward_shadow_counts.json');
  const paperLine = (b) => `Nightly paper log from 2026-12-14 (row 504; counts only until its one read): ${b?.sessions ?? 0} sessions, ${b?.n ?? 0} trades (${b?.long ?? 0} long, ${b?.short ?? 0} short). No orders.`;
  const paperCounts = (r, b) => [{ label: 'trades 2016 to 2025', count: r?.trades ?? null }, { label: 'sessions tested', count: r?.n_days ?? null },
    { label: 'paper trades since 2026-12-14', count: b?.n ?? 0, target: b?.target ?? 60 }, { label: 'paper sessions', count: b?.sessions ?? 0 }];
  const ab = ao?.BAND;
  leads.push({ key: 'atr_band', status: 'LEAD', row: 503, name: 'ATR-band breakout from the open (published rule, NQ)',
    what: `On each quarter hour from 09:45, if NQ is more than half its 14-day average range above the open go long, below go short; out when price is back at the open; flat at 16:00. Run as published (Zarattini, Pagani 2026) on 2016 to 2025: ${usd(ab?.mean)} a session on one MNQ after costs (t ${fx(ab?.t)}), ${pct(ab?.hit)} of trades win, halves ${usd(ab?.halves?.[0])} / ${usd(ab?.halves?.[1])}, deepest drawdown $${fx(ab?.max_drawdown, 0)}. Every trade re-derived by separate code. It is close kin to the whole-day trend rule above (session results ${fx(ao?.corr_sessions?.BAND?.NOISE_BAND)} correlated), and that rule came back at a quarter of its history on fresh months, so treat this one the same way until its own fresh record exists.`,
    counts: paperCounts(ab, fsc?.atrBandPaper), live: paperLine(fsc?.atrBandPaper),
    next: 'Paper log reads once at 60 trades or 2027-03-31; under -100 dollars a trade = NEGATIVE, with an autopsy in the register. A fresh-months look is not asked for: it would have about a 4-in-10 chance to confirm even a real edge.' });
  const ob = ao?.ORB5;
  leads.push({ key: 'orb5', status: 'LEAD', row: 503, name: '5-minute opening-range break (published rule, NQ)',
    what: `Trade the direction of the first 5-minute candle at 09:35, stop at that candle's far end, target 10 times the risk, else out at the close. Run as published (Zarattini, Aziz 2023) on 2016 to 2025: ${usd(ob?.mean)} a session on one MNQ after costs (t ${fx(ob?.t)}), a thin pass: ${pct(ob?.hit)} of trades win, ${pct(ob?.r_multiple?.reached_target)} reach the target, deepest drawdown $${fx(ob?.max_drawdown, 0)}. A control with a random direction earned about half as much, so much of it is the small-stop, big-target shape and not the candle's direction. Days with a small stop earned nothing, so it does not fit a 200-dollar prop stop.`,
    counts: paperCounts(ob, fsc?.orb5Paper), live: paperLine(fsc?.orb5Paper),
    next: 'Paper log reads once at 60 trades or 2027-03-31; under -100 dollars a trade = NEGATIVE, with an autopsy in the register.' });
  const gr = readJson('scratch/edge_plan/authors_gap_reversal/result.json'); const grn = gr?.NQ, gre = gr?.ES, gr3 = gr?.NQ?.T3; const grf = fsc?.gapReversalPaper;
  leads.push({ key: 'gap_reversal', status: 'LEAD', row: 519, name: 'Trade against a big overnight gap, out at 10:00 (published rule, NQ and ES)',
    what: `If the 09:30 open is more than 2% away from the prior close, trade against the gap (long after a gap down, short after a gap up) and be out at 10:00. Run as published (Zarattini et al.) on 2016 to 2025: NQ ${usd(grn?.mean)} a trade on one MNQ after costs (t ${fx(grn?.t)}, ${grn?.n ?? '?'} trades), ES ${usd(gre?.mean)} a trade on one MES (${gre?.n ?? '?'} trades), and a range-sized version on NQ (gap above the 95th percentile of its recent size against the 20-day range) ${usd(gr3?.mean)} a trade (${gr3?.n ?? '?'} trades). The catch: most of the gain is made between 09:30 and 09:35, and the live system takes no entry before 09:35. Entering at 09:35 instead gives NQ ${usd(grn?.beside?.entry_0935?.mean)} a trade, ES ${usd(gre?.beside?.entry_0935?.mean)} and the range-sized version ${usd(gr3?.entry_0935?.mean)} (t ${fx(gr3?.entry_0935?.t)}, not distinguishable from zero).`,
    counts: [{ label: 'NQ trades 2016 to 2025', count: grn?.n ?? null }, { label: 'ES trades 2016 to 2025', count: gre?.n ?? null }, { label: 'range-sized NQ trades 2016 to 2025', count: gr3?.n ?? null },
      { label: 'paper sessions since 2026-12-14', count: grf?.sessions ?? 0 }, { label: 'paper NQ trades', count: grf?.n_t1 ?? 0 }, { label: 'paper ES trades', count: grf?.n_t2 ?? 0 }, { label: 'paper range-sized trades', count: grf?.n_t3 ?? 0, target: grf?.target ?? 30 }],
    live: `Nightly paper log from 2026-12-14 (row 520; counts only until its one read, each trade also logged at the 09:35 entry): ${grf?.sessions ?? 0} sessions, NQ ${grf?.n_t1 ?? 0} trades (${grf?.long_t1 ?? 0} long, ${grf?.short_t1 ?? 0} short), ES ${grf?.n_t2 ?? 0} (${grf?.long_t2 ?? 0} long, ${grf?.short_t2 ?? 0} short), range-sized ${grf?.n_t3 ?? 0}. No orders.`,
    next: 'Paper log reads once at 30 range-sized trades or 2027-12-31. Two questions are yours: a look at the held-back months (May 2025 on), and whether this one seat may enter at 09:30, inside the opening no-entry window.' });

  const wv = readJson('scratch/edge_plan/merqube_friday_reset/result.json')?.NQ;
  const wvf = fsc?.weeklyVolResetPaper;
  leads.push({ key: 'weekly_vol_reset', status: 'LEAD', row: 494, name: 'Weekly reset of a bank volatility-target index (NQ, last 10 minutes of the week)',
    what: `A published index must resize its Nasdaq position between 15:50 and 16:00 on the week's last session, by an amount its rulebook lets us compute beforehand. NQ leaned with that forced trade: t ${fx(wv?.primary?.t)} on all resets, and the simple rule won ${pct(wv?.trade_rule?.win)} of its trades. A lean, not a clear find, and small (about 25 trades a year).`,
    counts: [{ label: 'weekly resets since the product went live', count: wv?.primary?.n ?? null }, { label: 'rule trades', count: wv?.trade_rule?.n ?? null },
      { label: 'paper trades since 2026-12-14', count: wvf?.n ?? 0, target: wvf?.target ?? null }, { label: 'paper reset days', count: wvf?.events ?? 0 }, { label: 'resets not yet armed', count: wvf?.unarmed_resets ?? null }],
    live: `Nightly paper log from 2026-12-14 (row 507; counts only until its one read): ${wvf?.events ?? 0} reset days, ${wvf?.n ?? 0} trades (${wvf?.long ?? 0} long, ${wvf?.short ?? 0} short). ${wvf ? `Resets waiting for the dose to be defined: ${wvf.unarmed_resets ?? '?'}; waiting for data: ${wvf.skipped_data ?? '?'}; bars through ${wvf.bars_through ?? '?'}, VXN through ${wvf.vxn_through ?? '?'}.` : 'The log has not written its counts yet.'} No orders.`,
    next: `Paper log reads once at ${wvf?.target ?? '?'} trades or ${wvf?.read_by ?? '?'}; under the bar = NEGATIVE, with an autopsy in the register. The log stays unarmed until about 2027-06 unless you allow sealed-month prices as dose-only warm-up. The held-back look is yours to call (decision weekly_vol_reset_held_back_go_20261213).` });

  const mf = readJson('scratch/edge_plan/month_end_fx_fix/result.json');
  const mef = fsc?.monthEndEuroPaper;
  leads.push({ key: 'month_end_euro', status: 'LEAD', row: 498, name: 'Euro slips after the month-end London fix (6E, last weekday, 16:00 to 18:00 London)',
    what: `Tested as a trade against the direction of the US stock month in the two hours after the 16:00 London benchmark on the last weekday: ${usd(mf?.P2?.usd_after)} a trade on one 6E after costs (t ${fx(mf?.P2?.gross_t)}), ${pct(mf?.P2?.win)} of months, both halves positive, nothing like it on ordinary days. The audit showed the euro simply tends to fall in those two hours whatever stocks did, so it is a plain pattern with no proven cause. Twelve trades a year.`,
    counts: [{ label: 'month-ends 2016 to 2025', count: mf?.P2?.n ?? null }, { label: 'paper trades since 2026-12-14', count: mef?.n ?? 0, target: mef?.target ?? null }, { label: 'paper month-ends', count: mef?.months ?? 0 }, { label: 'month-ends waiting for data', count: mef?.waiting_months ?? null }],
    live: mef ? `Nightly paper log from 2026-12-14 (row 507; counts only until its one read): ${mef.months ?? 0} month-ends, ${mef.n ?? 0} trades (${mef.long ?? 0} long, ${mef.short ?? 0} short), ${mef.waiting_months ?? '?'} waiting for data; 6E bars through ${mef.bars_through ?? '?'}. No orders.` : 'Paper log wired (row 507); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${mef?.target ?? '?'} monthly trades or ${mef?.read_by ?? '?'}; under the bar = NEGATIVE, with an autopsy in the register. It waits while Sierra writes no 6E bars (stopped 2026-12-03). One look at the euro years before 2016 on your go (decision month_end_fx_fix_vault_go_20261213).` });

  const zn = readJson('scratch/quant/pubflows/modern.json')?.M?.ZN;
  const mzf = fsc?.monthEndZnPaper;
  leads.push({ key: 'month_end_zn', status: 'LEAD', row: 492, name: 'Month-end Treasury long (ZN, last 3 sessions of the month; personal account only)',
    what: `Bond index funds must buy to match the month-end index extension. Long the 10-year note over the month's last three sessions leaned positive (placebo p ${fx(zn?.placebo_p, 4)}). Treasuries are not on the prop firm's list, so this is for the personal account only.`,
    counts: [{ label: 'month-end windows 2016 to 2025', count: zn?.windows ?? null }, { label: 'paper windows since 2026-12-14', count: mzf?.n ?? 0, target: mzf?.target ?? null }, { label: 'windows waiting for data', count: mzf?.waiting_windows ?? null }],
    live: mzf ? `Nightly paper log from 2026-12-14 (row 507; counts only until its one read): ${mzf.windows ?? 0} windows, ${mzf.n ?? 0} logged, ${mzf.waiting_windows ?? '?'} waiting for data; panel through ${mzf.panel_through ?? '?'}. No orders.` : 'Paper log wired (row 507); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${mzf?.target ?? '?'} windows or ${mzf?.read_by ?? '?'}; under the bar = NEGATIVE, with an autopsy in the register. It waits while Sierra writes no ZN bars (stopped 2026-12-03). One look at 2010 to 2016 on your go (decision published_flows_m_vault_go_20261213).` });

  const gcc = readJson('scratch/gold_crude/clock_confirm/result.json');      // row 513 (look 1414): the confirm years; the described 5-minute profile and the last-10-minute slip
  const gcd = readJson('scratch/gold_crude/clock_times/result.json')?.london_am_1030?.['2011-03..2018-12'];      // row 497 (look 1380): the discovery years
  const gs10 = gcc?.described?.london_am_1030?.slip10; const gstep = gcc?.described?.london_am_1030?.profile?.['0']; const gstep0 = gcd?.profile?.['0'];
  const gaf = fsc?.goldAuctionPaper;
  leads.push({ key: 'gold_auction_last5', status: 'LEAD', row: 514, name: 'Gold falls in the last five minutes before the London morning auction (micro gold, 10:25 to 10:30 London = 05:25 to 05:30 New York)',
    what: `In two periods that share no day, gold fell by nearly the same share of its daily range in the five minutes before the 10:30 London auction: ${fx(gstep0?.mean != null ? -gstep0.mean * 100 : null)}% of the 20-day range in 2011 to 2018 (t ${fx(gstep0?.t)}) and ${fx(gstep?.mean != null ? -gstep.mean * 100 : null)}% in 2019 to May 2025 (t ${fx(gstep?.t)}). It is a lean, not a confirmed rule: the test that was counted on the second period was the 30-minute slip, and that failed; this step was picked from the two profiles afterwards. At today's range it is about the size of a market order's cost (worked out in the plan, section 3).`,
    counts: [{ label: 'days 2011 to 2018', count: gcd?.n_days ?? null }, { label: 'days 2019 to May 2025', count: gs10?.n ?? null }, { label: 'paper trades since 2026-12-14', count: gaf?.n ?? 0, target: gaf?.target ?? null }, { label: 'paper days with a measured spread', count: gaf?.with_spread ?? 0 }],
    live: gaf ? `Nightly paper log from 2026-12-14 (row 514; counts only until its one read): ${gaf.n ?? 0} trades, ${gaf.with_spread ?? 0} with that day's measured spread; gold bars through ${gaf.bars_through ?? '?'}. No orders.` : 'Paper log wired (row 514); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${gaf?.target ?? '?'} trades or ${gaf?.read_by ?? '?'}; under the bar = NEGATIVE, with an autopsy in the register. The quick check is one look at the held-back gold months (2025-05-17 on), which is yours to call (decision gold_auction_last5_held_back_go_20261214). If it holds there and clears the measured cost: a design note for a Sim1 gold seat, and your word before any order.` });

  const sar = readJson('scratch/gold_crude/silver_auction_last5/result.json');      // row 557 (look 1486): counted 2011-06..2025-05-16
  const sac = sar?.counted; const sau = sar?.beside?.usd_per_sil; const saf = fsc?.silverAuctionPaper;
  const sah = readJson('scratch/gold_crude/silver_auction_held_back/result.json');      // row 568 (sealed 1499 + 1500): held-back months 2025-05-17..2026-12-14
  const sahq = sah?.beside?.usd_quote_filled;
  leads.push({ key: 'silver_auction_last5', status: 'LEAD', row: 557, name: 'Silver falls in the last five minutes before the 12:00 London silver auction (micro silver, 11:55 to 12:00 London = 06:55 to 07:00 New York)',
    what: `Gold's last-five-minutes fall before its London auction was carried over to silver's 12:00 London auction, side fixed by gold with no pick: short. In 2011 to May 2025 silver slipped ${fx(sac?.mean != null ? sac.mean * 100 : null, 2)}% of its 20-day average range in those five minutes (${sac?.n ?? '?'} days, t ${fx(sac?.t)}, ${pct(sac?.win)} of days down), positive in both halves (${fx(sar?.beside?.halves?.['2011-2018']?.mean != null ? sar.beside.halves['2011-2018'].mean * 100 : null, 2)}% and ${fx(sar?.beside?.halves?.['2019-2025']?.mean != null ? sar.beside.halves['2019-2025'].mean * 100 : null, 2)}%) and the same clocks an hour before and after showed nothing (t ${fx(sar?.beside?.placebo_clocks?.plc_1100?.t)} and ${fx(sar?.beside?.placebo_clocks?.plc_1300?.t)}). MONEY CAVEAT: it does NOT pay with market orders: about ${usd(sau?.gross)} a micro silver before a ${usd(sau?.cost).replace('+', '')} round-trip cost (the fee is assumed, not confirmed), so ${usd(sau?.net)} after it. Real, independent of gold (same-day correlation ${fx(sar?.beside?.corr_with_gold_same_day?.r)}), but smaller than the cost of crossing the spread.`,
    counts: [{ label: 'days 2011 to May 2025', count: sac?.n ?? null }, { label: 'paper days since 2026-12-15', count: saf?.n ?? 0, target: saf?.target ?? null }],
    live: saf ? `Nightly paper log from 2026-12-15 (row 557; counts only until its one read): ${saf.n ?? 0} days; silver bars through ${saf.bars_through ?? '?'}. No orders.` : 'Paper log wired (row 557); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${saf?.target ?? '?'} days or ${saf?.read_by ?? '?'}; under the bar (average above zero, one-sided p 0.10) = NEGATIVE, with an autopsy in the register. Held-back months (row 568, your go): ${sah ? `${sah.verdict} on the statistic (${fx(sah.counted?.mean != null ? sah.counted.mean * 100 : null, 2)}% of the range, ${sah.counted?.n ?? '?'} days, p ${fx(sah.counted?.p_one, 4)}), BUT at the real bid / ask the price itself moves only ${usd(sahq?.mid_gross)} a micro and nets ${usd(sahq?.net)} after the spread: the bar 'slip' is mostly trades switching from the ask to the bid before the auction (bid-ask bounce), so this paper log's bar dollars overstate it` : 'result not written yet'}. No seat unless a cheaper way in is shown (a resting order on the listed spread would be its own test); a market round trip loses money.` });

  const smr = readJsonNaN('scratch/gold_crude/stage_m_si/result.json');      // row 560 (look 1488): counted 2011-07..2025-05-16
  const smf = smr?.market?.fresh; const smt = smr?.market?.test; const smo = smr?.gold_overlap; const smp = fsc?.silverMonthPaper;
  const smh = readJsonNaN('scratch/gold_crude/silver_month_held_back/result.json');      // row 569 (sealed 1503 + 1504): trades 2025-05-17..2026-07-31
  leads.push({ key: 'silver_month_level', status: 'LEAD', row: 560, name: "Silver at its fresh monthly level, with the move to the 13:25 settlement (gold's rule on micro silver)",
    what: `Gold's rule, unchanged, tried on silver: each month, the first time price touches one of that month's seven levels (monthly pivot, R1/S1, R2/S2, prior month high / low) during silver's main session (08:25 to 13:25 New York), if the level had not traded earlier in the month, go with the move and get out at the 13:25 settlement. In 2011 to May 2025 that made ${usd(smf?.net_a_trade)} a micro after cost on ${smf?.trades ?? '?'} trades (${smf?.trades_a_year ?? '?'} a year; one-sided p ${fx(smt?.p, 3)}, passed the one test). CAVEAT: it pays on days GOLD also breaks a fresh level the same way (${usd(smo?.net_on_gold_days)} a trade on ${smo?.n_on_gold_days ?? '?'} trades) and not alone (${usd(smo?.net_on_other_days)} on ${smo?.n_other ?? '?'}), so it may be gold's edge seen twice, not a second one. The ${usd(smr?.spec?.cost).replace('+', '')} cost is the house convention and the fee is UNCONFIRMED. Micro silver (SIL) is NOT confirmed on the prop firm's list (Lucid): ask before any seat. Worst trade ${usd(smf?.worst)}, deepest fall ${usd(smf?.deepest_drop)}.`,
    counts: [{ label: 'trades 2011 to May 2025', count: smf?.trades ?? null }, { label: 'paper trades since 2026-12-15', count: smp?.n ?? 0, target: smp?.target ?? null }],
    live: smp ? `Nightly paper log from 2026-12-15 (row 560; counts only until its one read): ${smp.n ?? 0} counted trades; silver bars through ${smp.bars_through ?? '?'}. Each row also records whether gold's own paper log had a fresh-level trade that day and its side. No orders.` : 'Paper log wired (row 560); it has not written its counts yet. No orders.',
    next: `1. Paper log reads once at ${smp?.target ?? '?'} counted trades or ${smp?.read_by ?? '?'} (mean above zero, one-sided p 0.10): under the bar = NEGATIVE, with an autopsy in the register; at the study's size that read passes only about 1 time in 3. 2. Held-back months spent (row 569, your go): ${smh ? `${smh.verdict}: ${smh.fresh?.trades ?? '?'} trades ${usd(smh.fresh?.net_a_trade)} a micro (p ${fx(smh.test?.p, 3)}; power was about 13%), without the 3 best trades ${usd(smh.fresh?.net_without_3_best_trades)}: same sign, no proof` : 'result not written yet'}. 3. No seat without a stop design (the deepest fall and worst trade above are far past a small stop) and a confirmed fee and prop-firm listing.` });

  const cir = readJson('scratch/gold_crude/index_roll/result.json');      // row 515 (look 1415): counted 2015-01..2025-04
  const c1 = cir?.confirm?.T1; const c2 = cir?.confirm?.T2; const crp = fsc?.crudeRollPaper;
  leads.push({ key: 'crude_index_roll', status: 'LEAD', row: 515, name: 'Crude oil during the commodity-index roll: sell the front contract, buy the second (micro crude, business days 5-9 of each month)',
    what: `Index funds must move their crude from the expiring contract to the next on business days 5 to 9 at the 14:30 settlement. In 2015 to April 2025 the front weakened against the second by ${usd(c1?.mean)} a spread per roll day from 13:30 to 14:30 (${c1?.n_days ?? '?'} days, both halves positive, beyond ordinary days) and by ${usd(c2?.mean)} a month from day 4 to day 9 (${c2?.n_months ?? '?'} months). Real, but the hour is a quarter of the 4.00 cost of crossing two legs, and the day-4-to-day-9 version (personal account only) was negative in 2024 and 2025.`,
    counts: [{ label: 'roll days 2015 to April 2025', count: c1?.n_days ?? null }, { label: 'roll months 2015 to April 2025', count: c2?.n_months ?? null }, { label: 'paper roll months since 2027-01', count: crp?.n_t2_months ?? 0, target: crp?.target_months ?? null }],
    live: crp ? `Nightly paper log from the January 2027 roll (row 515; counts only until its one read): ${crp.n_t2_months ?? 0} months, ${crp.n_t1_days ?? 0} roll days; crude bars through ${crp.bars_through ?? '?'}. No orders.` : 'Paper log registered (row 515); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${crp?.target_months ?? '?'} roll months or ${crp?.read_by ?? '?'}. Not tradeable at a market round trip; it becomes a seat only if a cheaper way in exists (a resting order on the listed spread), which would be its own test.` });

  const cao = readJson('scratch/gold_crude/crude_api_overnight/result.json');      // row 542 (look 1458): counted 2019-01..2025-05-16
  const cac = cao?.counted; const caw = cao?.beside?.placebo_monday_same_clocks; const cap = fsc?.crudeApiPaper;
  const cah = readJson('scratch/gold_crude/crude_api_held_back/result.json');      // row 542 held-back look (sealed 1460 + 1461)
  leads.push({ key: 'crude_api_overnight', status: 'LEAD', row: 542, name: 'Crude oil after the Tuesday 16:30 inventory report: go with the first reaction, hold overnight to Wednesday 10:25 (one micro crude)',
    what: `The oil industry's weekly inventory survey comes out Tuesday at 16:30 New York, when crude is thinly traded. The idea: the thin first reaction (16:30 to 17:00) is not finished, and the full market finishes it overnight before the government report at 10:30 Wednesday. Go the same way as that reaction at 18:05 and get out at 10:25. In 2019 to May 2025 that made ${fx(cac?.mean != null ? cac.mean * 100 : null, 1)}% of the 20-day average range per trade (${cac?.n ?? '?'} trades, ${pct(cac?.win)} winners, t ${fx(cac?.t)}); the same clocks on Mondays, with no report, made ${fx(caw?.mean != null ? caw.mean * 100 : null, 1)}%. Real but small: about ${usd(cao?.beside?.usd_per_mcl?.net)} a micro after the ${usd(cao?.beside?.usd_per_mcl?.cost).replace('+', '')} cost (t ${fx(cao?.beside?.usd_per_mcl?.t_net)}), and in 2025 (${cao?.beside?.by_year?.['2025']?.n ?? '?'} trades) it averaged ${fx(cao?.beside?.by_year?.['2025']?.mean != null ? cao.beside.by_year['2025'].mean * 100 : null, 1)}%.`,
    counts: [{ label: 'trades 2019 to May 2025', count: cac?.n ?? null }, { label: 'paper trades since 2026-12-15', count: cap?.n ?? 0, target: cap?.target ?? null }, { label: 'paper Tuesdays with a weak 16:30 spike (still counted)', count: cap?.n_clock_fail ?? 0 }],
    live: cap ? `Nightly paper log from Tuesday 2026-12-15 (row 542; counts only until its one read): ${cap.n ?? 0} trades, ${cap.n_clock_fail ?? 0} Tuesdays with a weak 16:30 report-volume spike (logged beside, still counted); crude bars through ${cap.bars_through ?? '?'}. No orders.` : 'Paper log wired (row 542); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${cap?.target ?? '?'} trades or ${cap?.read_by ?? '?'}; below the watch bar (average above zero) = NEGATIVE, with an autopsy in the register. ${cah?.counted ? `The held-back months (2025-05-17 on) were looked at once: ${fx(cah.counted.mean * 100, 1)}% a trade on ${cah.counted.n} trades (${pct(cah.counted.win)} winners, p ${fx(cah.counted.p_one)}): ${String(cah.verdict ?? '').toLowerCase()}, the same sign as before. ` : ''}A Sim1 seat is your call.` });

  const naz = readJson('scratch/edge_plan/nq_auction_reaction/result.json');      // row 544 (look 1465): the study picked AGAINST, so every WITH figure below is the sign-flipped result
  const nac = naz?.counted; const nap = naz?.pick; const nab = naz?.beside; const nal = fsc?.nqAuctionPaper;
  const nsn = readJson('scratch/edge_plan/nq_auction_short_notes/result.json');
  const nWith = (v) => (v == null || !Number.isFinite(Number(v)) ? null : -Number(v)); const nUsdG = nWith(nab?.usd_per_mnq?.gross); const nCost = nab?.usd_per_mnq ? nab.usd_per_mnq.gross - nab.usd_per_mnq.net : null;
  leads.push({ key: 'nq_auction_reaction', status: 'LEAD', row: 544, name: 'Nasdaq futures after the 13:00 Treasury auction result: go with the first 15-minute reaction, hold to 15:49 (one micro)',
    what: `The 10-, 20- and 30-year Treasury auctions close at 13:00 New York and the result moves yields at once. The idea: the first 15 minutes of the Nasdaq futures' reaction (13:00 to 13:15) is not finished, and the afternoon finishes it. Go the same way as that reaction at 13:16 and get out at 15:49. HONEST STATUS: this is a post-hoc lead, not a pass. The study picked its side on 2016 to 2019, and there the same way (with the reaction) lost: ${fx(nWith(nap?.mean) != null ? nWith(nap.mean) * 100 : null, 1)}% of the 20-day average range per trade on ${nap?.n ?? '?'} trades, so 2016 to 2019 pointed the OTHER way. In 2020 to May 2025 going with the reaction made ${fx(nWith(nac?.mean) != null ? nWith(nac.mean) * 100 : null, 1)}% per trade on ${nac?.n ?? '?'} trades (t ${fx(nWith(nac?.t))}), ${nab?.by_year && Object.values(nab.by_year).every((y) => y.mean < 0) ? 'positive in every year, ' : ''}about ${usd(nUsdG)} a micro before the ${usd(nCost).replace('+', '')} cost. The same clocks on ${nab?.placebo_non_auction_days?.n ?? '?'} days with no auction made ${fx(nWith(nab?.placebo_non_auction_days?.mean) != null ? nWith(nab.placebo_non_auction_days.mean) * 100 : null, 1)}%. The plausible reason (stocks have traded with rates since 2020 to 2022) was thought of after seeing the numbers.`,
    counts: [{ label: 'auction days 2020 to May 2025', count: nac?.n ?? null }, { label: 'paper trades since 2026-12-15', count: nal?.n ?? 0, target: nal?.target ?? null }, { label: 'auction days announced ahead', count: nal?.dates_known ?? 0 }],
    live: nal ? `Nightly paper log from 2026-12-15 (row 544; counts only until its one read): ${nal.n ?? 0} trades, ${nal.dates_known ?? 0} auction days known ahead, next ${nal.next_date ?? 'not announced yet'}; Nasdaq bars through ${nal.bars_through ?? '?'}. No orders.` : 'Paper log wired (row 544); it has not written its counts yet. No orders.',
    next: `Paper log reads once at ${nal?.target ?? '?'} trades or ${nal?.read_by ?? '?'}; below the watch bar (average above zero) = NEGATIVE, with an autopsy in the register. Row 547 checked the same rule on the 2/3/5/7-year note auctions it never saw: ${nsn ? `${(nsn.counted.mean * 100).toFixed(1)}% a trade on ${nsn.counted.n} days (p ${nsn.counted.p_one.toFixed(2)}), ${nsn.verdict}` : 'result file missing'}, so the lead is weakened and the held-back months are left unread (decision resolved to paper only; you can still ask for the look).` });

  const dwa = readJson('scratch/edge_plan/down_week_all_seats/result.json');   // row 652 (look 1736, explore, 2026-12-17)
  const dwm = dwa?.main; const dws = dwa?.per_seat || {};
  const dwSeat = (k, lab) => (dws[k] && Number.isFinite(dws[k].diff) ? `${lab} ${dws[k].diff >= 0 ? '+' : ''}$${dws[k].diff.toFixed(0)}` : `${lab} no data`);
  leads.push({ key: 'down_week_all_seats', status: 'LEAD', row: 652, name: 'The with-the-move Sim1 seats (noise band, strong open, opening-range breakout, close rule) earn more in the week after a DOWN week',
    what: `Row 647 confirmed on held-back 2010-2016 that cash days are more one-way after a down week. Row 652 asked whether every seat that rides the day's move gains from it, not only break and run. On the book's 2016-2025 sessions (explore, in-sample: these sessions built the book) the four seats pooled made ${dwm ? `$${dwm.after_down.toFixed(0)} a trade after a down week vs $${dwm.after_up.toFixed(0)} after an up week (side taken out: +$${dwm.diff.toFixed(0)}, 90% ${dwm.ci90[0].toFixed(0)} to ${dwm.ci90[1].toFixed(0)}, p ${dwm.p_one.toFixed(3)}; both halves ahead)` : 'result not loaded'}. Every seat points the same way: ${[dwSeat('nb', 'noise band'), dwSeat('so', 'strong open'), dwSeat('oob', 'opening-range breakout'), dwSeat('vcc', 'close rule')].join(', ')}. The gap reversal (against the move) shows nothing. HONEST STATUS: passed its one explore test; not yet checked on years it never saw.`,
    counts: [{ label: 'seat trades 2016 to May 2025', count: dwm?.n ?? null }, { label: 'after a down week', count: dwm?.n_down ?? null }],
    live: 'No orders change. The seats already trade every week on Sim1; their own trades after down vs up weeks are the forward record from 2026-12-21.',
    next: 'Next: (1) a sizing test in the 50K race (lean size on the week, its own prereg); (2) a held-back look at 2010-2016 if the seats can be rebuilt there. Retire if the held-back look is negative.' });

  const odw = readJson('scratch/edge_plan/odte_orb_down_week/result.json');   // row 661 (look 1746, explore, 2026-12-17)
  const odm = odw?.main;
  leads.push({ key: 'odte_orb_down_week', status: 'LEAD', row: 661, name: "The 0DTE opening-range breakout (ODTE_ORB) earns in the week after a DOWN week, loses after an up week",
    what: `ODTE_ORB never showed an edge on its own (row 174: the 0DTE flag predicts a big day, not its direction). Row 661 ran its exact breakout (range 09:30-09:59, first close beyond it, stop at the other side, out 15:55) on every NQ cash day 2016 to May 2025 (explore): ${odm ? `${odm.after_down >= 0 ? '+' : ''}${odm.after_down.toFixed(1)} points a trade after a down week (${odm.n_down} trades) vs ${odm.after_up.toFixed(1)} after an up week; difference +${odm.diff.toFixed(1)} points (90% ${odm.ci90[0].toFixed(1)} to ${odm.ci90[1].toFixed(1)}, p ${odm.p_pos.toFixed(3)})` : 'result not loaded'}. In range units both halves and all three thirds are ahead (about +0.065 ADR20 a trade, ~$85 an MNQ at today's range). BUT after a down week it is mostly the SAME trade as break and run (same day, same side 89%), which Sim1 already takes in down weeks only. HONEST STATUS: passed one explore test; overlaps a seat already live.`,
    counts: [{ label: 'NQ breakouts 2016 to May 2025', count: odm?.n ?? null }, { label: 'after a down week', count: odm?.n_down ?? null }, { label: 'row 663 paper trades (4 with-the-move SHADOW setups) since 2026-12-18', count: fsc?.withMoveDownWeekPaper?.n ?? 0 }],
    live: `No orders change. ODTE_ORB stays SHADOW (its forward rows are blind-masked); break and run already trades the down-week breakout on Sim1. Row 663 paper log (bracket breakout, open drive, stacked-volume break, major-pivot break; counts only): ${fsc?.withMoveDownWeekPaper ? `${fsc.withMoveDownWeekPaper.after_down ?? 0} trades after down weeks, ${fsc.withMoveDownWeekPaper.after_up ?? 0} after up weeks, ${fsc.withMoveDownWeekPaper.weeks ?? 0} weeks; one read ${fsc.withMoveDownWeekPaper.read_by}` : 'not written yet'}.`,
    next: 'Next: (1) does the 0DTE flag mark the BIGGER down-week break-and-run days (a size question, 2023 on only, thin); (2) a held-back 2010-2016 look on the user\'s go. Retire if the held-back look is negative.' });

  const opf = readJson('scratch/edge_plan/on_poke_fail_all_day/result.json');   // row 666 (look 1749, explore, 2026-12-17)
  const opj = opf?.desc?.joined;
  leads.push({ key: 'on_poke_fail_joined', status: 'LEAD', row: 666, name: 'Overnight high / low poke-and-fail when ES pokes too (both indices break their overnight extreme, NQ closes back inside)',
    what: `The user's poke-and-fail on ten years of NQ (2016 to May 2025), whole cash session: enter against the poke on the bar after the first close back inside, stop one tick past the poke, target twice the risk. On its own it is about break-even (${opf?.main ? `${(opf.main.usd_at_910 >= 0 ? '+' : '')}$${opf.main.usd_at_910.toFixed(0)} a trade, p ${opf.main.p_one.toFixed(2)}` : 'result not loaded'}: NOT SHOWN). The described lean: when ES ALSO poked its own overnight extreme, the NQ fail made ${opj ? `+$${opj.usd_at_910.toFixed(0)} a trade over ${opj.n} trades` : 'n/a'} (the same on later-in-the-day pokes never scored before). HONEST STATUS: a described split, not a test, and 2021 onward is about zero.`,
    counts: [{ label: 'pokes 2016 to May 2025', count: opf?.main?.n ?? null }, { label: 'ES also poked', count: opj?.n ?? null }, { label: 'row 669 paper trades since 2026-12-18 (joined + deep poke)', count: fsc?.onPokeFailJoinedPaper?.primary ?? 0 }],
    live: `No orders. Row 669 paper log (counts only): ${fsc?.onPokeFailJoinedPaper ? `${fsc.onPokeFailJoinedPaper.primary ?? 0} joined + deep trades, ${fsc.onPokeFailJoinedPaper.joined ?? 0} joined, ${fsc.onPokeFailJoinedPaper.pokes ?? 0} pokes; one read at ${fsc.onPokeFailJoinedPaper.target} trades or ${fsc.onPokeFailJoinedPaper.read_by}` : 'starts 2026-12-18'}. Row 667/668: the deepest third of the joined pokes (>= 0.0965 of a day's range) made about +$86 a trade 2016-2025 but was flat 2022-2024.`,
    next: 'Next: the forward read (40 trades, about mid-2027). The 2010-2016 look is still unspent (171 events; 25% to pass if the effect is half its explore size). Retire the deep cut if the forward read is negative.' });

  const btr = readJson('scratch/edge_plan/book_thickness_range/result.json');   // row 670 (look 1753, explore, 2026-12-17)
  leads.push({ key: 'book_thickness_range', status: 'LEAD', row: 670, name: 'Thin order book = a bigger next hour (NQ depth forecasts the range, not the side)',
    what: `When the NQ book (size within 40 ticks each side, the 15 minutes before 10:00-15:00) is thin for the time of day, the next hour travels further, beyond what the recent range and volume already say. Thinnest fifth vs thickest fifth: next hour x${btr?.described?.thin_fifth_over_thick_fifth_next_hour?.toFixed(2) ?? '?'} after the baseline; ${btr?.sessions ?? '?'} sessions July-December 2026, every hour of the day, both halves. It does not say which way.`,
    counts: [{ label: 'hours tested (2026-07-23..12-16)', count: btr?.rows ?? null }, { label: 'forward sessions logged since 2026-12-17', count: fsc?.bookThicknessRangePaper?.sessions ?? 0 }],
    live: `No orders. Forward paper log of the frozen forecast (read at ${fsc?.bookThicknessRangePaper?.target ?? 60} sessions or ${fsc?.bookThicknessRangePaper?.read_by ?? '2027-06-30'}). Cash hours only so far.`,
    next: 'Row 671 (lean, not shown): break and run entered in a thin book made about +$72 a trade vs -$43 in a thick book (132 trades) but the first half went the other way; read again at 60 forward entries. Next: a Globex extract. Retire if the forward read does not beat the forecast without depth.' });

  const ots = readJson('scratch/statbook/oob_tight_stop/result.json')?.results?.V3;   // row 684 (look 1801, explore, 2026-12-17)
  leads.push({ key: 'oob_tight_stop', status: 'LEAD', row: 684, name: 'Out-of-balance opening-range breakout with a stop that fits the $200 cap (0.14 x the day range, hold to 15:54)',
    what: `The Sim1 OOB ORB seat stops at the full 30-minute opening range, which today never fits the $200 cap, so it almost never fires. With a stop of 0.14 x the 20-day cash range from the fill (about 94 points today), no target and out at 15:54, the same breakout made ${ots ? `${ots.usd >= 0 ? '+' : ''}$${ots.usd.toFixed(0)} a trade (today's dollars, 1 MNQ, after costs) over ${ots.n} trades 2016 to May 2025, p ${ots.p_one.toFixed(2)}, both halves positive` : 'result not loaded'}. A lean, not a proven trade: it beat a random-direction copy only weakly, and it stops out about 7 times in 10.`,
    counts: [{ label: 'trades 2016 to May 2025', count: ots?.n ?? null }, { label: 'forward paper trades since 2026-12-18', count: fsc?.oobTightStopPaper?.trades ?? 0 }],
    live: `No orders. Forward paper log (read at ${fsc?.oobTightStopPaper?.target ?? 60} trades or ${fsc?.oobTightStopPaper?.read_by ?? '2027-09-30'}). The live seat still uses the full-range stop.`,
    next: 'Next: the forward read. It can only catch a broken trade (it sees about $110 a trade), not confirm a $20 one. Switching the Sim1 seat to this stop is the user\'s call. Retire if the forward read is negative.' });

  // Row 590 (overnight floor-pivot shorts) was on this card for a few minutes on 2026-12-15 and was WITHDRAWN the same evening: ten years of bars (row 310, cell FLOOR_O) are flat
  // for the same idea and its 8 weeks fell inside a 4,600-point drop. Its forward count still runs (forward_shadow_counts key ovnFloorPivotShortPaper); it is not a lead.

  return { state: 'OK', generatedAt: new Date().toISOString(), leads };
}
