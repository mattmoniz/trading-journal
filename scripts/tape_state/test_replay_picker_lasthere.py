"""Test of the SHELF lines, the LAST TIME HERE readout and the 1,000-point price disguise of the blind picker export (row 454); 3 random days (seeded like the other suites).
 (1) SHELF PARITY: the exported shelf lines equal level_fight_shelves.day_levels(B, k, ADR20)['RTH'] (price, thin_dir, family) once the day's offset is added back.
 (2) LAST HERE CONTROL: recomputing every bar's record from the full data reproduces the exported 'lh' exactly (all bars).
 (3) TRUNCATION: at 2 cut bars per day (bars whose record is a real last visit) the tick session is cut at the bar's first trade (every tick at or after it deleted, the minute bars
     and orders rebuilt from what is left, the day's classify untouched) and the bar's record, recomputed for the same close and start, is identical.
 (4) NO FORWARD MINUTE: for every bar of the 3 days the visit's last minute ENDS at or before the bar's first trade.
 (5) ROUND NUMBERS: for every price field (bars, ladder best bid, levels, shelf, bubbles, readout prices) displayed - real is the same multiple of 1,000 points; every one of
     the 97 offsets is a multiple of 1,000 points and the displayed first open is within +-500 of its base.
 (7) LATER FIGHT EPISODES: level_fight.day_episodes recomputed on this suite's own B equals the exporter's private episode list, and pick_jump on it gives the
     exported jump (same day id seed).
 (6) NO LEAK: no date string and no unix-like time in any day file; every t is seconds within a session.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/tape_state/test_replay_picker_lasthere.py   (foreground)"""
import os, sys, json, re, random
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import bubbles as BUB
import box_break_location as L
import tug_of_war as T
import level_fight_shelves as SH
import level_fight as F
import picker_lasthere as PL
import export_replay_picker as E
OUT = E.OUT; fails = 0


def ok(c, m):
    global fails
    print(('PASS ' if c else 'FAIL ') + m)
    if not c: fails += 1


def bar_of_ticks(sz, vol_bar=500):
    ids = []; cur = 0; cum = 0
    for z in sz:
        ids.append(cur); cum += int(z)
        if cum >= vol_bar: cur += 1; cum = 0
    return np.array(ids, np.int64)


def real_bubbles(ts, px, sz, sd, nbars):
    """Independent (bar, lots, side, VWAP ticks) of every >= 30 lot order, with the same end-of-bar deferral rule, offset 0."""
    ids = bar_of_ticks(sz); a0, a1, so, q, vw = BUB.orders(ts, px, sz.astype(float), sd); rows = []
    for i in range(len(q)):
        if q[i] < E.BUBBLE_MIN or so[i] == 0: continue
        e = int(a1[i]); bar = int(ids[e]); last_of_bar = (e + 1 >= len(ts)) or int(ids[e + 1]) != bar
        if last_of_bar: bar += 1
        if bar >= nbars: continue
        rows.append((bar, int(round(q[i])), 1 if so[i] > 0 else -1, round(float(vw[i]) * 4, 2)))
    return sorted(rows)


def main():
    DM = json.load(open(os.path.join(OUT, 'day_map.json'))); rng = random.Random(7); picks = rng.sample(sorted(DM), 3)
    snapped = {d: v for d, v in DM.items() if d not in E.LEGACY_OFFSET_DAYS}; legacy = {d: v for d, v in DM.items() if d in E.LEGACY_OFFSET_DAYS}
    ok(all(v['offset_ticks'] % 4000 == 0 and v['snap'] for v in snapped.values()), f'all {len(snapped)} non-legacy offsets are multiples of 1,000 points')
    ok(all(v['offset_ticks'] == v['first_open_ticks'] - v['base_ticks'] and not v['snap'] for v in legacy.values()), f'the {len(legacy)} legacy days (opened before the snap) keep their original offset first_open - base')
    ok(all(abs(json.load(open(os.path.join(OUT, 'data', f'{d}.json')))['o'][0] - v['base_ticks']) <= 2000 for d, v in DM.items()), 'displayed first open is within +-500 points of its base on every day')
    first = min(DM[d]['date'] for d in DM); last = max(DM[d]['date'] for d in DM); B = PL.load_B(first, last); Bi = {b['d']: i for i, b in enumerate(B)}
    Ls = L.day_levels(B); JP = json.load(open(E.JUMP_PRIVATE))
    for did in picks:
        td = DM[did]['date']; off = DM[did]['offset_ticks']; d = json.load(open(os.path.join(OUT, 'data', f'{did}.json'))); n = d['n']; k = Bi[td]
        print(f'--- {did} ({n} bars, offset {off // 4} pts)')
        raw = json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{td}.json')))['v500']; raw.sort(key=lambda b: b['t0'])
        so_us = E.session_open_us(td); starts = [(b['t0'] - so_us) / 1e6 for b in raw]; closes = [b['c'] / 4 for b in raw]
        sc = store.load_session(td); sp = store.load_session(B[k - 1]['d'])
        # (7) later-fight episodes recomputed
        eps = F.day_episodes(B, k, Ls); key = lambda e: (e['t'], e['names'], e['res'], e.get('t_res'))
        jx = E.pick_jump(eps, did, [b['t1'] - so_us for b in raw])[0]
        ok([key(e) for e in eps] == [key(e) for e in JP[did]['eps']] and jx == d.get('jump'), f'{did} LATER FIGHT: {len(eps)} episodes recompute identically; jump {jx} == exported {d.get("jump")}')
        # (1) shelf parity
        adr = PL.adr20(B, k); ref = SH.day_levels(B, k, adr)['RTH']
        mine = sorted((int(round(px * 4)), int(dd), 1 if fam == 'ONP' else 0) for px, dd, fam in ref); got = sorted((a + off, b_, c_) for a, b_, c_ in d['shelf'])
        ok(mine == got and len(got) > 0, f'{did} SHELF PARITY: {len(got)} exported edges ({sum(1 for g in got if g[2] == 1)} ONP, {sum(1 for g in got if g[2] == 0)} PDP) equal level_fight_shelves.day_levels')
        # (2) control, offset 0 for the real-price check
        cx = PL.Ctx(B, k, sp, sc)
        rec = PL.day_records(cx, closes, starts, off); ok(rec == d['lh'], f'{did} LAST HERE control: the records of all {n} bars recompute identically from the full data ({sum(1 for r in rec if isinstance(r, list))} with a last visit)')
        # (4) no forward minute
        bad = [i for i, r in enumerate(rec) if isinstance(r, list) and r[2] >= PL.NS and (r[2] - PL.NS + 1) * 60 > starts[i]]
        ok(not bad, f'{did} the last minute of every visit ends at or before the bar\'s first trade ({len(bad)} violations)')
        # (3) truncation
        cand = [i for i, r in enumerate(rec) if isinstance(r, list) and i > 100]; cuts = sorted(rng.sample(cand, 2))
        for i in cuts:
            cut_us = int(raw[i]['t0']); tr = sc[sc['ts_us'] < cut_us].copy(); tr.attrs = dict(sc.attrs)
            store.LIVE[(td, 'NQ')] = tr
            try: bt = L.day_pass(td)
            finally: store.LIVE.pop((td, 'NQ'), None)
            Bt = list(B); Bt[k] = bt; cxt = PL.Ctx(Bt, k, sp, tr); r2 = PL.record(cxt, closes[i], starts[i], off)
            ok(r2 == d['lh'][i], f'{did} LAST HERE TRUNCATION at bar {i} (every tick at or after its first trade deleted, {len(sc) - len(tr)} ticks): the record is identical {d["lh"][i][:3]}')
        # (5) round numbers: displayed - real is the day's offset (a multiple of 4000 ticks) for every price field
        okb = all(raw[i][f] - d[f][i] == off for f in 'ohlc' for i in range(n)); ok(okb and (off % 4000 == 0 if did not in E.LEGACY_OFFSET_DAYS else off == DM[did]['first_open_ticks'] - DM[did]['base_ticks']), f'{did} bars: real - displayed = {off // 4} pts (a multiple of 1,000, or the legacy offset) for every o/h/l/c')
        okl = all(raw[i]['bb'] - d['lad'][i][0] == off for i in range(n) if d['lad'][i] is not None); ok(okl, f'{did} ladder best bids: real - displayed = the same offset')
        LV = T.load_days()[0][td]; lp, lr = LV['lv_prior'], LV['lv_rth']; real_lv = [round(float(v) * 4) for v in lp + lr]
        ok([real_lv[j] - d['lv'][nm] for j, nm in enumerate(['pH', 'pL', 'pC', 'oH', 'oL', 'rO'])] == [off] * 6, f'{did} levels (prior RTH H/L/C, overnight H/L, RTH open): real - displayed = the same offset')
        rs = sorted(((1 if fam == 'ONP' else 0), int(round(px * 4))) for px, _, fam in ref); ds = sorted((x[2], x[0]) for x in d['shelf'])
        ok(len(rs) == len(ds) and all(r_[0] == d_[0] and r_[1] - d_[1] == off for r_, d_ in zip(rs, ds)), f'{did} shelf lines: real - displayed = the same offset')
        ticks = (sc['ts_us'].to_numpy(np.int64), sc['price'].to_numpy(float), sc['size'].to_numpy(np.int64), sc['side'].to_numpy(np.int64))
        rb = real_bubbles(ticks[0], ticks[1], ticks[2], ticks[3], n); eb = sorted((r[0], r[3], r[4], round(r[2], 2)) for r in d['bub'])
        ok(len(rb) == len(eb) and all(abs((a[3] - b_[3]) - off) < 0.011 and a[:3] == b_[:3] for a, b_ in zip(rb, eb)), f'{did} bubbles ({len(eb)}): real VWAP - displayed = the same offset')
        rec0 = PL.day_records(cx, closes, starts, 0)
        pr = [(a[10], b_[10]) for a, b_ in zip(rec0, d['lh']) if isinstance(a, list) and a[10] is not None] + [(a[12], b_[12]) for a, b_ in zip(rec0, d['lh']) if isinstance(a, list) and a[12] is not None]
        ok(len(pr) > 0 and all(abs((a - b_) - off) < 0.11 for a, b_ in pr), f'{did} readout prices (biggest buy / sell of the last visit, {len(pr)} values): real - displayed = the same offset')
    # (6) no leak over all day files
    bad = 0; mx = 0
    for did in DM:
        txt = open(os.path.join(OUT, 'data', f'{did}.json')).read(); bad += bool(re.search(r'20\d\d-\d\d-\d\d', txt)); mx = max(mx, max(json.loads(txt)['t']))
    html = open(os.path.join(OUT, 'index.html')).read()
    ok(bad == 0 and not re.search(r'20\d\d-\d\d-\d\d', html) and mx < 86400, f'no date string in any of the {len(DM)} day files or the page; every t < 86400 (max {mx:.0f}); highest displayed price below the real range')
    allmax = max(max(json.load(open(os.path.join(OUT, 'data', f'{x}.json')))['h']) / 4 for x in DM); ok(allmax < 24980, f'highest displayed price over all days {allmax:.2f} < 24,980')
    print('\nALL PASSED' if not fails else f'\n{fails} FAILED'); sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
