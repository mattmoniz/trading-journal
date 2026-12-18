// Parity report for acd_candidates_replay.mjs: replay rows vs live active_setups rows (OPEN_DRIVE_%, BRACKET_BREAKOUT_%), is_rth, COALESCE(is_cluster_primary,true).
// Reads only identity / timing / entry / stop / target / provenance / stored input columns of live rows. Never actual_pnl, broker_pnl, resolution*, mae/mfe.
import fs from 'fs';
import path from 'path';
const hm = (s) => { const m = /(\d\d):(\d\d)/.exec(s.slice(11)); return +m[1] * 60 + +m[2]; };
const st = (n) => (n > 9 ? 'BULLISH' : n < -9 ? 'BEARISH' : 'RANGING');
export async function runParity({ query, days, allEvents, meta, OUT, FROM, TO, inForbidden }) {
  const live = (await query(`
    SELECT id, trade_date::text AS d, setup_type, fired_at::text AS fa, entry_zone_low::float AS entry, stop_level::float AS stop, t1_level::float AS target,
           origin_status, suppression_reason, nl30_at_detection, or_range_at_detection::float AS or_range, is_cluster_primary
    FROM active_setups
    WHERE (setup_type LIKE 'OPEN_DRIVE\\_%' OR setup_type LIKE 'BRACKET_BREAKOUT\\_%') AND is_rth AND COALESCE(is_cluster_primary, true)
      AND trade_date >= $1 AND trade_date <= $2 ORDER BY fired_at`, [FROM, TO])).rows.filter((r) => !inForbidden(r.d)).map((r) => ({ ...r, t: hm(r.fa) }));
  const anyLive = {}; for (const r of (await query(`SELECT trade_date::text AS d, count(*)::int AS n FROM active_setups WHERE is_rth AND trade_date >= $1 AND trade_date <= $2 GROUP BY 1`, [FROM, TO])).rows) anyLive[r.d] = r.n;
  const byDay = Object.fromEntries(days.map((x) => [x.D, x]));
  const ev = {}; for (const e of allEvents) (ev[e.trade_date + '|' + e.setup_type] ??= []).push({ ...e, t: hm(e.fired_at), used: false });
  const validFor = (D, type) => { const v = byDay[D]?.valid; if (!v) return false; return type.startsWith('OPEN_DRIVE') ? v.nl30_full : (v.nl30_full && v.lt && v.pdva); };
  const rows = [];
  for (const r of live) {
    const list = ev[r.d + '|' + r.setup_type] ?? [];
    let best = null; for (const e of list) if (!e.used && Math.abs(e.t - r.t) <= 2 && (!best || Math.abs(e.t - r.t) < Math.abs(best.t - r.t))) best = e;
    const cand = (byDay[r.d]?.candMin ?? []).some((c) => c.type === r.setup_type && Math.abs(c.t - r.t) <= 2);
    const o = { id: r.id, d: r.d, type: r.setup_type, live_t: r.t, valid: validFor(r.d, r.setup_type), origin: r.origin_status, cand_present: cand };
    if (best) { best.used = true; Object.assign(o, { cls: 'matched', dt: best.t - r.t, d_entry: best.entry - r.entry, d_stop: best.stop - r.stop, d_target: best.target == null || r.target == null ? null : best.target - r.target }); }
    else {
      o.cls = 'live_only';
      const tr = byDay[r.d]?.trace?.[r.t] ?? byDay[r.d]?.trace?.[r.t + 1];
      if (cand) o.cause = 'CANDIDATE_PRESENT_ROW_GATED (replay open-row/lifecycle rule differs)';
      else if (!tr) o.cause = 'NO_REPLAY_TRACE_AT_MINUTE';
      else if (Math.abs(tr.c - r.entry) > 1.5) o.cause = `PRICE_DIFF (replay bar close ${tr.c} vs live entry ${r.entry})`;
      else if (r.nl30_at_detection != null && st(Number(r.nl30_at_detection)) !== tr.s) o.cause = `NL30_STATE_DIFF (live ${r.nl30_at_detection} vs replay ${tr.n}/${tr.s})`;
      else o.cause = `OTHER_INPUT_OR_RULE (replay opening_call=${tr.k}, nl30=${tr.n}/${tr.s}; live nl30=${r.nl30_at_detection})`;
    }
    rows.push(o);
  }
  const replayOnly = [];
  for (const k of Object.keys(ev)) for (const e of ev[k]) if (!e.used) {
    const [D, type] = k.split('|');
    const liveSame = live.filter((r) => r.d === D && r.setup_type === type);
    let cause;
    if (liveSame.length) cause = `LIVE_HAD_${liveSame.length}_ROW(S)_SAME_TYPE_DAY (open-row / re-fire timing)`;
    else if (!anyLive[D]) cause = 'NO_LIVE_ROWS_AT_ALL_THAT_DAY (poller outage or no data)';
    else cause = 'LIVE_ACTIVE_THAT_DAY_BUT_NO_ROW_OF_THIS_TYPE';
    replayOnly.push({ d: D, type, t: e.t, entry: e.entry, refire: e.refire_after_prior_row, valid: validFor(D, type), cause });
  }
  const tab = (filter) => {
    const o = {};
    for (const t of ['OPEN_DRIVE_LONG', 'OPEN_DRIVE_SHORT', 'BRACKET_BREAKOUT_LONG', 'BRACKET_BREAKOUT_SHORT']) {
      const l = rows.filter((r) => r.type === t && filter(r)), ro = replayOnly.filter((r) => r.type === t && filter(r));
      o[t] = { matched: l.filter((r) => r.cls === 'matched').length, replay_only: ro.length, live_only: l.filter((r) => r.cls === 'live_only').length, live_rows: l.length, live_rows_with_replay_candidate_present: l.filter((r) => r.cand_present).length };
    }
    return o;
  };
  const count = (arr, f) => { const o = {}; for (const x of arr) { const k = f(x); o[k] = (o[k] ?? 0) + 1; } return o; };
  const matched = rows.filter((r) => r.cls === 'matched');
  const diff = (k) => count(matched, (r) => (r[k] == null ? 'null' : Math.abs(r[k]) <= 1 ? 'within_1pt' : 'off'));
  const firstLive = {}; for (const r of live) { const k = r.d + '|' + r.setup_type; if (!firstLive[k]) firstLive[k] = r; }
  const firstEv = {}; for (const e of allEvents) { const k = e.trade_date + '|' + e.setup_type; if (!firstEv[k]) firstEv[k] = e; }
  const keys = new Set([...Object.keys(firstLive), ...Object.keys(firstEv)]);
  let fm = 0, fro = 0, flo = 0; for (const k of keys) { const a = firstLive[k], b = firstEv[k]; if (a && b) (Math.abs(hm(b.fired_at) - a.t) <= 2 ? fm++ : (fro++, flo++)); else if (b) fro++; else flo++; }
  // input-level checks against what live stored (identity of inputs, not of rows)
  const orTab = Object.fromEntries((await query(`SELECT trade_date::text AS d, or_high::float AS h, or_low::float AS l FROM acd_daily_log WHERE trade_date >= $1 AND trade_date <= $2`, [FROM, TO])).rows.map((r) => [r.d, r]));
  const orCmp = count(days.filter((d) => d.orH != null), (d) => (orTab[d.D] && Math.abs(orTab[d.D].h - d.orH) < 0.01 && Math.abs(orTab[d.D].l - d.orL) < 0.01 ? 'OR_equal' : 'OR_differs'));
  const nlRows = (await query(`SELECT trade_date::text AS d, fired_at::text AS fa, nl30_at_detection AS n FROM active_setups WHERE is_rth AND nl30_at_detection IS NOT NULL AND trade_date >= $1 AND trade_date <= $2`, [FROM, TO])).rows;
  const nlCmp = {}; for (const r of nlRows) { const dd = byDay[r.d]; if (!dd?.valid?.nl30_full) continue; const tr = dd.trace?.[hm(r.fa)] ?? dd.trace?.[hm(r.fa) + 1]; if (!tr) continue; const k = tr.n === Number(r.n) ? 'nl30_equal' : (st(tr.n) === st(Number(r.n)) ? 'nl30_differs_same_state' : 'nl30_differs_state'); nlCmp[k] = (nlCmp[k] ?? 0) + 1; }
  const out = {
    input_check_or_vs_acd_daily_log: orCmp, input_check_nl30_vs_live_nl30_at_detection_valid_days: nlCmp,
    meta, window: [FROM, TO], match_rule: 'same trade_date + setup_type + fired_at minute within 2 minutes, greedy nearest',
    table_all_days: tab(() => true), table_valid_input_days: tab((r) => r.valid),
    note_valid: 'valid = replay inputs fully rebuildable inside the allowed date range: nl30 needs 30 prior acd_daily_log rows >= 2026-07-01; BRACKET_BREAKOUT also needs 3+ prior sessions and the prior-day VA',
    first_row_of_day_vs_first_event: { matched: fm, replay_only_or_diff: fro, live_only_or_diff: flo },
    matched_entry_diff: diff('d_entry'), matched_stop_diff: diff('d_stop'), matched_target_diff: diff('d_target'),
    matched_dt_minutes: count(matched, (r) => String(r.dt)),
    live_only_causes_valid: count(rows.filter((r) => r.cls === 'live_only' && r.valid), (r) => r.cause.split(' (')[0]),
    live_only_causes_all: count(rows.filter((r) => r.cls === 'live_only'), (r) => r.cause.split(' (')[0]),
    replay_only_causes_valid: count(replayOnly.filter((r) => r.valid), (r) => r.cause.replace(/\d+_ROW/, 'N_ROW')),
    replay_only_causes_all: count(replayOnly, (r) => r.cause.replace(/\d+_ROW/, 'N_ROW')),
    days_valid: { nl30_full: days.filter((d) => d.valid?.nl30_full).length, total: days.length },
    live_rows_detail: rows, replay_only_detail: replayOnly,
  };
  const f = path.join(OUT, 'parity.json'); fs.writeFileSync(f, JSON.stringify(out));
  const { live_rows_detail, replay_only_detail, ...short } = out; console.log(JSON.stringify(short, null, 1)); console.log('wrote', f);
}
