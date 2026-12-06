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

  return { state: 'OK', generatedAt: new Date().toISOString(), leads };
}
