"""Export the BLIND REPLAY PICKER data (register row 454): the 97 TapeLens book days (2026-07-24 .. 2026-12-09, same set as pivot_turn.py EXP_FROM..EXP_TO),
500-volume bars only, shuffled to opaque ids D01.., prices shifted by a per-day secret offset, times as seconds from the session's 18:00 ET open.
Output (scratch/tape_state/replay_picker/): data.json (manifest), data/Dnn.json (one file per day, lazy-loaded by index.html), day_map.json (id -> real date + offset,
NEVER published, never referenced by the page).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/tape_state/export_replay_picker.py     (classify of 107 days takes ~2.5 min)

CAUSALITY AUDIT (hr-020), field by field. "Bar end" = t1, the last trade of the 500-volume bar; a bar is complete exactly then. Read in
scripts/tape_state/replay_tape_state.py (build_bars / replay / snap) and scripts/tape_state/states.py (classify).
  t     KEPT. t1 of the bar (its END), converted to seconds from the 18:00 ET open of its session. Known at the bar's last trade.
  o h l c  KEPT. Trades of the bar only (build_bars). The bar closes on the trade that takes cumulative volume to >= 500, so the bar is complete at t1.
  s (TapeLens state)  KEPT. classify(): move/TR/eff use this bar and the previous bar j only. Percentiles (ActPct, MovePct, AggPct, DepthPct) come from
        Baseline.rank(): values of the SAME 30-min slot over the previous D_DAYS=10 trading days + today's EARLIER bars (a bar joins its baseline only
        AFTER it is ranked: B[m].add(...) is the last statement of the loop), else the last LOOKBACK=300 bars before it. Reference = prior days / prior
        bars only. PULLED/TOOK uses askW_now/buyW/bidW_now/sellW (book now vs the previous bar's windows). A session's first bar gets no state.
  f (flow)  KEPT. (bidW_now + sellW - bidK_j) - (askW_now + buyW - askK_j): this bar's book + the previous bar's book. Same book caveat below.
  bk, ak (bidK, askK)  KEPT only where causal. Resting contracts on the 10 levels at the bar END (snap()). BOOK CAVEAT: snap() takes the book "just before
        the next bar's first trade", i.e. between t1 and the next bar's t0 (no trades in that gap, only book updates). FIX (2026-12-11): when that
        gap is > GAP_MAX_S (1.0 s) the bar's book-derived fields (bk, ak, f, ps, ma, mb) are exported as null and the page draws nothing for them;
        every kept value therefore comes from a book at most 1.0 s after the bar's own end. Over the 107 days the gap has median 4 ms, p99 2.4 s.
        The state s is nulled on the same bars (neutral NA, drawn plain grey, no label), because TOOK/PULLED on big bars and QUIET depend on the book too.
  f (flow)  KEPT where causal: (bidW_now + sellW - bidK_j) - (askW_now + buyW - askK_j): this bar's book + the previous bar's book; nulled with the gap rule.
  ps (pull share)  KEPT where causal. pulled / (pulled + consumed), set only on BIG bars with a book; nulled with the gap rule.
  ma, mb (refill mark prices, ask / bid)  KEPT where causal. classify(): the bar's own refA/refB (price with the most traded-beyond-displayed volume inside the
        bar; max displayed size is tracked from the bar's start) AND traded >= 3 x shown AND traded size ranks >= 97 vs the 300 previous bars' tail (the bar joins
        the tail only after it is judged). Nulled with the gap rule (displayed-size maxima can include updates in the t1..next-t0 gap).
  bub (bubbles)  KEPT. Aggregated orders (bubbles.orders: same-side prints chained at <= 1 ms) of >= 30 lots, assigned to the bar holding the order's LAST
        print; an order whose last print is the bar's own last print is assigned to the NEXT bar (we cannot know it is complete until the next print is more
        than 1 ms later or opposite), at fraction 0, and one at the very end of the day is dropped. So a bubble appears only at the reveal of a bar that
        began after the order was known complete. Truncating the ticks at bar k leaves every bubble of bars <= k identical (tested). Not book data: not nulled.
  lad (DOM ladder)  KEPT where causal. Resting size at best bid - 10 .. best ask + 10 ticks at each bar's end, from ladder_replay.py (same snapshot point and
        book rules as replay_tape_state.py; parity-tested bar by bar against bars_<date>.json bidK/askK/best bid/best ask). Same > 1.0 s null rule as bk/ak.
  shelf  KEPT. level_fight_shelves.day_levels(B, k, ADR20)['RTH']: PDP (prior RTH profile edges, same contract) from the first bar, ONP (overnight 18:00-09:29
        profile edges) frozen at 09:29 and drawn by the page only from 09:30. Same price offset as everything else.
  lh (last time here)  KEPT. picker_lasthere.record(): level_fight_memory.memory() on the minute bars that END BEFORE the bar's first trade (minute index < floor(start/60))
        at the band close +- tol, plus visit volume / delta / 30+ lot orders from the ticks of the visit minutes only. See picker_lasthere.py; truncation-tested.
  refilled  DROPPED (not asked for; the audit found it IS causal, it is (askW_now+buyW-askK_j)>=0 on this bar, but the brief called it suspect and the
        page does not need it).
  pull_tier, dfrac, ActPct/MovePct/AggPct/DepthPct  DROPPED (not on the brief's list; the percentile ones are causal, see s).
  levels  KEPT. Prior RTH high / low / close: complete before the session starts (tug_of_war.load_days lv_prior). Overnight high / low and RTH open
        (lv_rth): complete at 09:30 ET; the page shows them only once the visible clock is >= 09:30:00 (RTH_OPEN_S below). Both from the NQ minute
        parquet, the same function the tug-of-war row uses (hr-022).
  jump ("Later fight" button)  {"bar": i}: one level-fight episode of level_fight.day_episodes(B, k, Ls) whose touch minute STARTS in RTH
        10:00 <= start < 15:30 ET, drawn uniformly by random.Random(f'{SEED}-{id}') from the eligible starts sorted by time (pick_jump reads only each
        episode's touch minute, session and level names, never its outcome / length / anything after its start; tested by scrambling them). Bar i = the
        last picker bar whose END (t1) is <= the episode start - JUMP_LEAD_S, so the cursor lands about 2 min before the touch; the page only moves the
        cursor (same path as Next). No level label (it would tell the user where the fight is; removed in the 12-11 audit). Days with no
        eligible episode get no jump. CAVEAT: day_episodes allows one open episode at a time, so the SET of later starts depends on how earlier
        episodes resolved; the draw itself never reads an outcome.
"""
import os, sys, json, random, datetime, bisect
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store, states
import tug_of_war as T
import bubbles as BUB
import ladder_replay as LR
import picker_lasthere as PL
import level_fight as F
import box_break_location as BL
from zoneinfo import ZoneInfo
ET = ZoneInfo('America/New_York')
BASE_FROM, EXP_FROM, EXP_TO = '2026-07-10', '2026-07-24', '2026-12-09'      # same window as pivot_turn.py (baselines need the 10 days before EXP_FROM)
SEED = 20261211
BUBBLE_MIN = 30                                                               # lots: aggregated same-side orders (bubbles.orders, <= 1 ms chain) of at least this size are drawn
GAP_MAX_S = 1.0                                                               # a bar whose book snapshot is > this long after the bar's own end gets no book fields
BASE_PTS = (12000, 22000)                                                     # displayed price of a day's first bar open: a random multiple of 0.25 in this range
RTH_OPEN_S = 55800                                                           # 09:30 ET in seconds from the 18:00 open (cv-119)
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker')
JUMP_PRIVATE = os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker_jump_private.json')   # every episode per day (with dates / outcomes) for the tests: NEVER published
JUMP_FROM_S, JUMP_TO_S, JUMP_LEAD_S = 57600, 77400, 120                       # 10:00 and 15:30 ET in seconds from the 18:00 open; cursor lands >= 2 min before the touch


LEGACY_OFFSET_DAYS = {f'D{i:02d}' for i in range(1, 16)}   # D01-D08 opened (D01 picked) on 12-11 before the 1,000-pt offset snap, D09-D15 buffer: keep their unsnapped offsets


def session_open_us(td):
    """Unix microseconds of the 18:00 ET open that starts trade date td (the previous calendar day)."""
    d = datetime.date.fromisoformat(td) - datetime.timedelta(days=1)
    return int(datetime.datetime(d.year, d.month, d.day, 18, 0, tzinfo=ET).timestamp() * 1_000_000)


def bar_gaps(bars):
    """Seconds from each bar's own end (t1) to the next bar's first trade (t0), which is when its book was snapshotted; the last bar of the day snaps at t1 + 1 us."""
    return [(bars[j + 1]['t0'] - bars[j]['t1']) / 1e6 if j + 1 < len(bars) else 0.0 for j in range(len(bars))]


def jump_candidates(eps):
    """[(touch minute, zone names)] of the RTH episodes whose touch minute STARTS at 10:00 <= t*60 < 15:30 ET, sorted by start. Minute t is stamped at its START
    (cv-118 / cv-119: t counts minutes from the 18:00 open, 09:30 = 930), so the episode starts at t*60 s from the open. Reads ONLY t, sess and names."""
    return sorted((int(e['t']), str(e['names'])) for e in eps if e['sess'] == 'RTH' and JUMP_FROM_S <= int(e['t']) * 60 < JUMP_TO_S)


def pick_jump(eps, did, end_us):
    """The day's "Later fight" jump: one eligible episode drawn uniformly (seeded by the day id), then the last bar whose END is <= its start - JUMP_LEAD_S.
    end_us = each bar's end (t1) in microseconds from the 18:00 open, ascending. Returns (payload dict or None, chosen touch minute or None)."""
    cand = jump_candidates(eps)
    if not cand: return None, None
    t, names = random.Random(f'{SEED}-{did}').choice(cand)
    j = bisect.bisect_right(end_us, t * 60_000_000 - JUMP_LEAD_S * 1_000_000) - 1
    if j < 0: return None, None
    out = {'bar': j}                                                               # no level label: naming the level would tell the user WHERE the fight is (12-11 audit); they find it
    return out, t


def bubble_rows(ts, px, sz, sd, ids, t0, t1, offset_ticks, nbars):
    """[bar, fraction of the bar at the order's end, VWAP (disguised ticks, 0.01 resolution), lots, side +1/-1] per aggregated order >= BUBBLE_MIN lots, sorted by bar."""
    a0, a1, sdo, q, vw = BUB.orders(ts, px, sz, sd); rows = []; nt = len(ts)
    for i in np.nonzero((q >= BUBBLE_MIN) & (sdo != 0))[0]:
        e = int(a1[i]); bar = int(ids[e]); deferred = e + 1 >= nt or ids[e + 1] != bar
        if deferred:
            bar += 1
            if bar >= nbars: continue                 # the very last print of the day: its completeness is never observed
        fr = 0.0 if deferred else min(1.0, max(0.0, (int(ts[e]) - int(t0[bar])) / max(int(t1[bar]) - int(t0[bar]), 1)))
        rows.append([bar, round(fr, 2), round(float(vw[i]) * 4 - offset_ticks, 2), int(round(q[i])), 1 if sdo[i] > 0 else -1])
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def day_payload(td, bars, offset_ticks, lvmin, lad=None, ticks=None, lh=None, shelf=None):
    """Columnar per-day record. Prices are integer ticks (0.25 pt) MINUS the day's secret offset (offset = first bar open - base, so displayed = real - first_open + base); t is seconds from the 18:00 ET open of the bar's END."""
    t0 = session_open_us(td); sh = lambda v: None if v is None else int(v) - offset_ticks
    lvd = lambda v: None if v is None else int(round(float(v) * 4)) - offset_ticks
    out = {k: [] for k in ('t', 'o', 'h', 'l', 'c', 's', 'f', 'bk', 'ak', 'ps', 'ma', 'mb', 'lad')}
    gaps = bar_gaps(bars); nulled = 0
    for bi, (b, gap) in enumerate(zip(bars, gaps)):
        late = gap > GAP_MAX_S; nulled += late
        out['t'].append(round((b['t1'] - t0) / 1e6, 2))
        for k in 'ohlc': out[k].append(sh(b[k]))
        out['s'].append(None if late else int(b['st']))     # state is book-dependent (TOOK/PULLED/QUIET): neutral NA (null) on a late-book bar
        nb = lambda v: None if late else v                      # book-derived: null when the snapshot came > GAP_MAX_S after the bar's end
        out['f'].append(nb(b.get('flow'))); out['bk'].append(nb(b.get('bidK'))); out['ak'].append(nb(b.get('askK')))
        out['ps'].append(None if late or b.get('pull_share') is None else int(round(b['pull_share'] * 100)))
        out['ma'].append(None if late else sh(b.get('markA'))); out['mb'].append(None if late else sh(b.get('markB')))
        if lad is not None:   # [best bid, spread, bid sizes at bb..bb-10, ask sizes at ba..ba+10] (ticks, disguised); null on a late-book bar like bk/ak
            ok_ = (not late) and lad['valid'][bi]
            out['lad'].append([int(lad['bb'][bi]) - offset_ticks, int(lad['ba'][bi] - lad['bb'][bi])] + [int(x) for x in lad['lev'][bi]] if ok_ else None)
    lp = lvmin['lv_prior']; lr = lvmin['lv_rth']
    out['lv'] = {'pH': lvd(lp[0]) if len(lp) == 3 else None, 'pL': lvd(lp[1]) if len(lp) == 3 else None, 'pC': lvd(lp[2]) if len(lp) == 3 else None,
                 'oH': lvd(lr[0]) if len(lr) == 3 else None, 'oL': lvd(lr[1]) if len(lr) == 3 else None, 'rO': lvd(lr[2]) if len(lr) == 3 else None,
                 'oAt': RTH_OPEN_S}
    if lh is not None: out['lh'] = lh                       # last time here, one entry per bar (None / 0 / [..], see picker_lasthere.record)
    if shelf is not None:                                   # [disguised tick, thin_dir (+1 thin above), fam 0 = PDP (prior RTH) / 1 = ONP (overnight, shown from 09:30)]
        out['shelf'] = [[int(round(px * 4)) - offset_ticks, int(d), 1 if fam == 'ONP' else 0] for px, d, fam in shelf]
    if ticks is not None:
        ts, px, sz, sd, ids = ticks
        t0a = np.array([b['t0'] for b in bars], np.int64); t1a = np.array([b['t1'] for b in bars], np.int64)
        out['bub'] = bubble_rows(ts, px, sz, sd, ids, t0a, t1a, offset_ticks, len(bars))
    out['n'] = len(bars)
    return out, nulled, sum(1 for b, g in zip(bars, gaps) if g > GAP_MAX_S and abs(b['st']) in (1, 2, 4))


def main():
    all_days = store.trading_days(BASE_FROM, EXP_TO)
    days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]
    series = states.classify(states.load(all_days, [])['v500'], 'v500')
    by = {}
    for b in series: by.setdefault(b['td'], []).append(b)
    lvmin, _ = T.load_days()
    B = PL.load_B(EXP_FROM, EXP_TO); Bidx = {b['d']: i for i, b in enumerate(B)}; lh_n = [0, 0, 0]
    Ls = BL.day_levels(B); jpriv = {}; njump = 0                                # level_fight.day_episodes levels (box_break_location.day_levels, hr-022)
    rng = random.Random(SEED); order = list(days); rng.shuffle(order)
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
    day_map, manifest, gaps = {}, [], []; nul_tot = nul_state = nbub_tot = 0; nul_by_day = {}
    for i, td in enumerate(order, 1):
        did = f'D{i:02d}'; bars = sorted(by[td], key=lambda b: b['t0'])
        # displayed = real - offset, offset = the multiple of 1,000 pts nearest (first_open - base), base a multiple of 0.25 pt in [12000, 22000] from a per-day seeded RNG (displayed first open within +-500 of base; no displayed price reaches the real 24,980+ range)
        drng = random.Random(f'{SEED}:{td}'); base_ticks = 4 * BASE_PTS[0] + drng.randrange(0, 4 * (BASE_PTS[1] - BASE_PTS[0]) + 1)
        first_open = int(bars[0]['o'])
        offset_ticks = int(round((first_open - base_ticks) / 4000)) * 4000      # snapped to a multiple of 1,000 points: round numbers (100s / 500s / 1000s) on the page are REAL round numbers
        snap = did not in LEGACY_OFFSET_DAYS
        if not snap: offset_ticks = first_open - base_ticks                       # days the user opened before the 12-11 snap keep their original offset (saved picks / stops stay in the same coordinates)
        lad = np.load(os.path.join(LR.OUT, f'ladder_{td}.npz'))
        assert len(lad['valid']) == len(bars) and all(int(lad['t1'][j]) == bars[j]['t1'] and int(lad['t0'][j]) == bars[j]['t0'] for j in range(len(bars))), f'{td}: ladder bars differ from the replay bars'
        sess = store.load_session(td); sz_ = sess['size'].to_numpy(np.int64)
        ticks = (sess['ts_us'].to_numpy(np.int64), sess['price'].to_numpy(float), sess['size'].to_numpy(float), sess['side'].to_numpy(np.int64), LR.bar_ids(sz_, LR.VOL_BAR))
        k = Bidx[td]; cx = PL.Ctx(B, k, store.load_session(B[k - 1]['d']), sess); so_us = session_open_us(td)
        lh = PL.day_records(cx, [b['c'] / 4 for b in bars], [(b['t0'] - so_us) / 1e6 for b in bars], offset_ticks)
        pay, nul, nul_s = day_payload(td, bars, offset_ticks, lvmin[td], lad, ticks, lh, PL.shelf_lines(B, k)); pay['id'] = did; pay['snap'] = snap
        eps = F.day_episodes(B, k, Ls); jump, tch = pick_jump(eps, did, [b['t1'] - so_us for b in bars])
        if jump is not None: pay['jump'] = jump; njump += 1
        jpriv[did] = {'date': td, 'session_open_us': so_us, 'touch_min': tch, 'jump': jump,
                      'eps': [{kk: (vv.item() if hasattr(vv, 'item') else vv) for kk, vv in e.items()} for e in eps]}
        for x in lh: lh_n[0 if x is None else (1 if x == 0 else 2)] += 1
        nbub_tot += len(pay['bub'])
        nul_tot += nul; nul_state += nul_s; nul_by_day[did] = nul
        assert all(0 <= x < 90000 for x in pay['t']) and pay['t'] == sorted(pay['t']), td
        gaps += [(bars[j + 1]['t0'] - bars[j]['t1']) / 1e6 for j in range(len(bars) - 1)]
        json.dump(pay, open(os.path.join(OUT, 'data', f'{did}.json'), 'w'), separators=(',', ':'))
        day_map[did] = {'date': td, 'first_open_ticks': first_open, 'base_ticks': base_ticks, 'first_open': first_open / 4, 'base': base_ticks / 4, 'offset_ticks': offset_ticks, 'snap': snap, 'bars': len(bars), 'book_nulled': nul}
        manifest.append({'id': did, 'n': len(bars), 'file': f'data/{did}.json'})
    json.dump({'v': 1, 'seed_note': 'order shuffled', 'rth_open_s': RTH_OPEN_S, 'tick': 0.25, 'days': sorted(manifest, key=lambda m: m['id'])},
              open(os.path.join(OUT, 'data.json'), 'w'), separators=(',', ':'))
    json.dump(day_map, open(os.path.join(OUT, 'day_map.json'), 'w'), indent=1)
    json.dump(jpriv, open(JUMP_PRIVATE, 'w'), separators=(',', ':'))
    print('later-fight jump: %d of %d days' % (njump, len(order)))
    g = np.array(gaps); sizes = [os.path.getsize(os.path.join(OUT, 'data', f)) for f in os.listdir(os.path.join(OUT, 'data'))]
    print('days', len(order), 'bars', sum(m['n'] for m in manifest), 'data.json bytes', os.path.getsize(os.path.join(OUT, 'data.json')),
          'per-day bytes total', sum(sizes), 'max', max(sizes))
    print('book gap t1 -> next t0 (s): p50 %.3f p90 %.3f p99 %.3f max %.1f' % tuple(np.percentile(g, [50, 90, 99, 100])))
    print('last-time-here: no memory %d, first visit %d, with a last visit %d bars' % tuple(lh_n))
    print('bubbles >= %d lots: %d in total (%.0f per day)' % (BUBBLE_MIN, nbub_tot, nbub_tot / len(order)))
    print('base range', min(v['base'] for v in day_map.values()), max(v['base'] for v in day_map.values()))
    print('book-null bars (gap > %.1f s): %d of %d (%.2f%%); of those %d had a book-dependent state (TOOK/PULLED/QUIET), now NA; days with any: %d; max per day %d' % (
        GAP_MAX_S, nul_tot, sum(m['n'] for m in manifest), 100 * nul_tot / sum(m['n'] for m in manifest), nul_state, sum(1 for v in nul_by_day.values() if v), max(nul_by_day.values())))
    nolv = [d for d, v in day_map.items() if lvmin[v['date']]['lv_prior'] == [] or len(lvmin[v['date']]['lv_rth']) != 3]
    print('days missing a level set', nolv)


if __name__ == '__main__':
    main()
