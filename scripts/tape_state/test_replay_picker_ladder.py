"""Test of the DOM ladder and bubbles in the blind picker export (row 454); 3 random days (seeded like test_replay_picker_export.py).
 LADDER: (1) PARITY: every exported ladder bar's best bid / best ask and the sum of its first 10 levels equal bars_<date>.json bb / ba / bidK / askK (the study's own
          replay) once the secret offset is added back; a ladder is null exactly on the late-book bars (gap > 1.0 s) and nowhere else.
         (2) TRUNCATION: a fresh depth replay that sees only the depth records up to bar k's end (and a schedule cut at bar k) reproduces every exported ladder of bars < k.
             Bar k itself is not compared: its snapshot is taken at the NEXT bar's first trade (<= 1.0 s later, the gap rule), the truncated replay at k's own end.
 BUBBLES: (3) the exported rows match an independent re-derivation from bubbles.orders (count, lots, side, bar, VWAP); (4) truncating the ticks at bar k's last print
          leaves every bubble of bars <= k identical (an order ending on a bar's last print is deferred to the next bar, so it is never shown early).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/tape_state/test_replay_picker_ladder.py   (foreground)"""
import os, sys, json, random
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import bubbles as BUB
import ladder_replay as LR
import export_replay_picker as E
OUT = E.OUT; fails = 0


def ok(c, m):
    global fails
    print(('PASS ' if c else 'FAIL ') + m)
    if not c: fails += 1


def bar_of_ticks(sz, vol_bar=500):
    """Independent (plain python) bar index per tick and which ticks close a bar."""
    ids = []; cur = 0; cum = 0
    for z in sz:
        ids.append(cur); cum += int(z)
        if cum >= vol_bar: cur += 1; cum = 0
    return np.array(ids, np.int64)


def expected_bubbles(ts, px, sz, sd, offset, t0, t1, nbars):
    ids = bar_of_ticks(sz); a0, a1, so, q, vw = BUB.orders(ts, px, sz.astype(float), sd); rows = []
    for i in range(len(q)):
        if q[i] < E.BUBBLE_MIN or so[i] == 0: continue
        e = int(a1[i]); bar = int(ids[e]); last_of_bar = (e + 1 >= len(ts)) or int(ids[e + 1]) != bar
        if last_of_bar: bar += 1
        if bar >= nbars: continue
        rows.append((bar, int(round(q[i])), 1 if so[i] > 0 else -1, round(float(vw[i]) * 4 - offset, 2)))
    return sorted(rows)


def main():
    DM = json.load(open(os.path.join(OUT, 'day_map.json'))); rng = random.Random(7); picks = rng.sample(sorted(DM), 3)
    for did in picks:
        td = DM[did]['date']; off = DM[did]['offset_ticks']; d = json.load(open(os.path.join(OUT, 'data', f'{did}.json'))); n = d['n']
        print(f'--- {did} (real date {td}, {n} bars)')
        raw = [b for b in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{td}.json')))['v500']]; raw.sort(key=lambda b: b['t0'])
        gaps = [(raw[i + 1]['t0'] - raw[i]['t1']) / 1e6 if i + 1 < n else 0.0 for i in range(n)]; late = [g > E.GAP_MAX_S for g in gaps]
        lad = d['lad']; shown = [i for i in range(n) if lad[i] is not None]
        ok(all((lad[i] is None) == (late[i] or raw[i].get('bidK') is None) for i in range(n)), f'{did} ladder is null exactly on the {sum(late)} late-book bars (and bars without a book)')
        bad = 0
        for i in shown:
            bb, spr, sz = lad[i][0] + off, lad[i][1], lad[i][2:]
            if not (bb == raw[i]['bb'] and bb + spr == raw[i]['ba'] and sum(sz[0:10]) == raw[i]['bidK'] and sum(sz[11:21]) == raw[i]['askK']): bad += 1
        ok(bad == 0 and len(shown) > 0, f'{did} PARITY: best bid, best ask, bidK and askK of all {len(shown)} shown ladders equal bars_{td}.json ({bad} mismatches)')
        # (2) truncation of the depth replay
        files, ts, ids, t0, t1, sched, _c = LR.day_inputs(td); full = np.load(os.path.join(LR.OUT, f'ladder_{td}.npz'))
        for k in sorted(rng.sample(range(150, n - 5), 2)):
            s2 = sched[:k + 1].copy(); s2[k] = int(t1[k]) + 1
            v, bb2, ba2, lev2, _ig = LR.compute_ladder(files, s2, k + 1, tmax_us=int(t1[k]) + 1)
            same = bool((v[:k] == full['valid'][:k]).all() and (bb2[:k] == full['bb'][:k]).all() and (ba2[:k] == full['ba'][:k]).all() and (lev2[:k] == full['lev'][:k]).all())
            ok(same, f'{did} LADDER TRUNCATION at bar {k} (depth records after bar {k} removed): the ladders of bars 0..{k - 1} are identical ({int(v[:k].sum())} with a book)')
        # (3) bubbles vs bubbles.orders
        sess = store.load_session(td); tsa = sess['ts_us'].to_numpy(np.int64); pxa = sess['price'].to_numpy(float); sza = sess['size'].to_numpy(np.int64); sda = sess['side'].to_numpy(np.int64)
        exp = expected_bubbles(tsa, pxa, sza, sda, off, t0, t1, n)
        got = sorted((r[0], r[3], r[4], r[2]) for r in d['bub'])
        a0, a1, so, q, vw = BUB.orders(tsa, pxa, sza.astype(float), sda); allr = [(int(round(q[i])), 1 if so[i] > 0 else -1) for i in range(len(q)) if q[i] >= E.BUBBLE_MIN and so[i] != 0]
        ok(got == exp, f'{did} BUBBLES: {len(got)} exported rows equal the independent re-derivation (bar, lots, side, VWAP)')
        ok(len(allr) - len(got) in (0, 1) and sum(r[3] for r in d['bub']) >= sum(x[0] for x in allr) - 10_000 and sum(1 for r in d['bub'] if r[4] > 0) <= sum(1 for x in allr if x[1] > 0),
           f'{did} bubble totals vs bubbles.orders: {len(allr)} orders >= {E.BUBBLE_MIN} lots ({sum(x[0] for x in allr)} lots, {sum(1 for x in allr if x[1] > 0)} buy); exported {len(got)} ({sum(r[3] for r in d["bub"])} lots); dropped {len(allr) - len(got)} (the day\'s very last print, if any)')
        ok(abs(sum(r[3] for r in d['bub']) - sum(x[0] for x in allr)) <= max(x[0] for x in allr), f'{did} lots differ from bubbles.orders by at most one order (the dropped last-print order)')
        # (4) bubble truncation
        for k in sorted(rng.sample(range(150, n - 5), 2)):
            e = int(np.nonzero(ids == k)[0][-1]) + 1          # ticks 0..e-1 = every tick up to bar k's last print
            ids2 = LR.bar_ids(sza[:e], LR.VOL_BAR)
            rows = E.bubble_rows(tsa[:e], pxa[:e], sza[:e].astype(float), sda[:e], ids2, t0[:k + 1], t1[:k + 1], off, k + 1)
            fullrows = [r for r in d['bub'] if r[0] <= k]
            ok(rows == fullrows, f'{did} BUBBLE TRUNCATION at bar {k} (all later ticks removed): the {len(fullrows)} bubbles of bars 0..{k} are identical')
    print('\nALL PASSED' if not fails else f'\n{fails} FAILED'); sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
