"""Test of scripts/tape_state/export_replay_picker.py output (row 454). For 3 random days (seeded):
 1. CAUSALITY: every exported TapeLens field (state s, flow f, bidK bk, askK ak, pull share ps, refill marks ma/mb) of every bar up to a cutoff equals a
    recomputation of classify() on a series TRUNCATED at the cutoff bar (no later bar exists), at 2 random cutoffs per day. A control (no truncation, same
    11-day window) shows the shorter window itself changes nothing.
 2. ROUND TRIP: real = displayed + offset (offset a multiple of 1,000 points) exactly, vs the raw ticks of scratch/tape_state/bars_<date>.json (o,h,l,c); t + session open == t1; levels == tug_of_war.load_days.
    DISGUISE: every displayed price of all 97 days is below the real range (24,980+). BOOK GAP: a bar's book fields (f,bk,ak,ps,ma,mb) are null iff its next-bar gap > 1.0 s; every non-null bar has gap <= 1.0 s.
 3. NO LEAK: no real date / unix time / offset in data.json or data/*.json; a day's "jump" holds only {bar, lv} (lv one of the labels the page draws).
 4. LATER FIGHT JUMP, all 97 days: (a) TIMING with independently computed clocks: the episode start = 18:00 ET of the day before + touch minute (zoneinfo
    wall clock -> unix), the jump bar end = the raw bar t1 of bars_<date>.json (unix us); end <= start - 120 s, the next bar ends after it, start is RTH
    10:00 <= start < 15:30 ET. (b) SELECTION INDEPENDENCE: re-picking with every outcome field of every episode scrambled (and with only t / sess / names
    kept, rows shuffled) gives the same jump; the draw also equals a plain uniform choice over the eligible starts.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/tape_state/test_replay_picker_export.py   (foreground, ~3 min)"""
import os, sys, json, re, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store, states
import tug_of_war as T
import export_replay_picker as E
OUT = E.OUT; fails = 0


def ok(c, m):
    global fails
    print(('PASS ' if c else 'FAIL ') + m)
    if not c: fails += 1


def recompute(days_window, td, cutoff):
    """classify() on bars of days_window with the test day cut after `cutoff` (None = no cut). Returns the test day's bars."""
    S = states.load(days_window, [])['v500']
    keep = []; n = 0
    for b in S:
        if states.trade_date(b['t0']) == td:
            if cutoff is not None and n > cutoff: continue
            n += 1
        keep.append(b)
    return [b for b in states.classify(keep, 'v500') if b['td'] == td]


def fields_of(b, offset, late):
    sh = lambda v: None if v is None else int(v) - offset
    f = (int(b['st']), b.get('flow'), b.get('bidK'), b.get('askK'), None if b.get('pull_share') is None else int(round(b['pull_share'] * 100)), sh(b.get('markA')), sh(b.get('markB')))
    return (None,) * 7 if late else f


def main():
    DM = json.load(open(os.path.join(OUT, 'day_map.json'))); MAN = json.load(open(os.path.join(OUT, 'data.json')))
    ok(len(DM) == len(MAN['days']) == 97, f'97 days exported ({len(DM)})')
    rng = random.Random(7); picks = rng.sample(sorted(DM), 3)
    all_days = store.trading_days(E.BASE_FROM, E.EXP_TO); LV, _ = T.load_days()
    for did in picks:
        td = DM[did]['date']; off = DM[did]['offset_ticks']; d = json.load(open(os.path.join(OUT, 'data', f'{did}.json')))
        n = d['n']; print(f'--- {did} (real date {td}, {n} bars, offset {off} ticks)')
        # 2. round trip against the raw replay file
        raw = json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{td}.json')))['v500']
        raw = [b for b in raw if states.trade_date(b['t0']) == td]; raw.sort(key=lambda b: b['t0'])
        ok(len(raw) == n, f'{did} bar count matches bars_{td}.json ({len(raw)})')
        okpx = all(d[k][i] + off == raw[i][k] for k in 'ohlc' for i in range(n))
        ok(okpx and off % 4000 == 0 and abs(d['o'][0] - DM[did]['base_ticks']) <= 2000 and raw[0]['o'] == DM[did]['first_open_ticks'], f'{did} real = displayed + offset (a multiple of 1,000 pts) for every o,h,l,c bar; first displayed open within +-500 pts of its base')
        gaps = [(raw[i + 1]['t0'] - raw[i]['t1']) / 1e6 if i + 1 < n else 0.0 for i in range(n)]
        late = [g > E.GAP_MAX_S for g in gaps]
        bookcols = [d[k] for k in ('s', 'f', 'bk', 'ak', 'ps', 'ma', 'mb')]
        ok(all((d['s'][i] is None) == late[i] for i in range(n)), f'{did} state is NA (null) on exactly the {sum(late)} nulled bars and a real state on every other bar')
        ok(all(all(c[i] is None for c in bookcols) for i in range(n) if late[i]), f'{did} every bar with next-bar gap > 1.0 s has all book fields AND state null ({sum(late)} bars)')
        ok(all(d['bk'][i] is not None and d['ak'][i] is not None for i in range(n) if not late[i] and raw[i].get('bidK') is not None), f'{did} bars with gap <= 1.0 s keep bidK/askK; max gap among non-null bars {max([g for g, l in zip(gaps, late) if not l] or [0]):.3f} s')
        t0 = E.session_open_us(td)
        ok(all(abs(d['t'][i] + t0 / 1e6 - raw[i]['t1'] / 1e6) < 0.0051 for i in range(n)), f'{did} t = bar END (t1) in seconds from the 18:00 ET open')
        lp, lr = LV[td]['lv_prior'], LV[td]['lv_rth']; L = d['lv']
        ok([L['pH'] + off, L['pL'] + off, L['pC'] + off, L['oH'] + off, L['oL'] + off, L['rO'] + off] == [round(float(v) * 4) for v in lp + lr], f'{did} levels = tug_of_war.load_days (prior H/L/C, overnight H/L, RTH open)')
        # 1. causality by truncation
        win = all_days[max(0, all_days.index(td) - 11): all_days.index(td) + 1]
        exp = list(zip(*[d[k] for k in ('s', 'f', 'bk', 'ak', 'ps', 'ma', 'mb')]))
        full = recompute(win, td, None)
        ok(len(full) == n and [fields_of(b, off, late[i]) for i, b in enumerate(full)] == [tuple(e) for e in exp], f'{did} control: 11-day window, no truncation, reproduces every exported field of all {n} bars')
        for cut in sorted(rng.sample(range(40, n - 1), 2)):
            tr = recompute(win, td, cut)
            same = len(tr) == cut + 1 and [fields_of(b, off, late[i]) for i, b in enumerate(tr)] == [tuple(e) for e in exp[:cut + 1]]
            ok(same, f'{did} truncated at bar {cut} (the later {n - cut - 1} bars removed): all {cut + 1} exported fields identical')
    # disguise range + null counts over ALL days
    allmax = -1e18; nul = {}; tot = 0
    for did, m in DM.items():
        d = json.load(open(os.path.join(OUT, 'data', f'{did}.json')))
        allmax = max(allmax, max(d['h']) / 4); nul[did] = sum(1 for x in d['bk'] if x is None); tot += nul[did]
    ok(allmax < 24980, f'highest displayed price over all 97 days is {allmax:.2f} < 24,980 (the lowest real price in the window): no overlap with the real range')
    ok(sum(1 for v in nul.values() if v > 0) >= 1 and max(nul.values()) > 0, f'book-null bars: {tot} in total; days with some: {sum(1 for v in nul.values() if v)}; most overnight-heavy day {max(nul, key=nul.get)} has {max(nul.values())}')
    # 4. later-fight jump (private episode file written by the exporter, never published)
    JP = json.load(open(E.JUMP_PRIVATE)); ET = E.ET; import datetime as dt
    njump = sum(1 for did in DM if 'jump' in json.load(open(os.path.join(OUT, 'data', f'{did}.json'))))
    ok(set(JP) == set(DM) and njump == sum(1 for v in JP.values() if v['jump'] is not None), f'jump on {njump} of {len(DM)} days; private episode file covers every day')
    OUTC = ('res', 't_res', 'win_dir', 'duration', 'to_cut_min', 'entry', 'stop', 'stop_pts', 'void', 'mfe_pts', 'mfe_adr', 'mfe_end')
    srng = random.Random(11); t_bad = []; s_bad = []; n_el = []
    for did in sorted(DM):
        td = DM[did]['date']; d = json.load(open(os.path.join(OUT, 'data', f'{did}.json'))); jp = JP[did]; eps = jp['eps']
        raw = json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{td}.json')))['v500']
        raw = sorted((b for b in raw if states.trade_date(b['t0']) == td), key=lambda b: b['t0'])
        so_us = E.session_open_us(td); end_us = [b['t1'] - so_us for b in raw]
        # (b) selection independence
        scr = []
        for e in eps:
            x = dict(e)
            for kk in OUTC: x[kk] = srng.choice([None, 'BREAK', 'REJECT', 'NONE', -1, 1, 0, 999.0, True])
            scr.append(x)
        thin = [{'t': e['t'], 'sess': e['sess'], 'names': e['names']} for e in eps]; srng.shuffle(thin)
        j0 = E.pick_jump(eps, did, end_us)[0]; j1 = E.pick_jump(scr, did, end_us)[0]; j2 = E.pick_jump(thin, did, end_us)[0]
        el = sorted(e['t'] for e in eps if e['sess'] == 'RTH' and 960 <= e['t'] < 1290); n_el.append(len(el))
        exp_t = random.Random(f'{E.SEED}-{did}').choice(el) if el else None
        if not (j0 == j1 == j2 == d.get('jump') == jp['jump'] and jp['touch_min'] == exp_t): s_bad.append(did)
        # (a) timing, independent clocks
        if 'jump' in d:
            i = d['jump']['bar']; prev = dt.date.fromisoformat(td) - dt.timedelta(days=1)
            st = dt.datetime(prev.year, prev.month, prev.day, 18, 0, tzinfo=ET) + dt.timedelta(minutes=jp['touch_min'])     # wall clock (no DST change inside a session)
            st_unix = st.timestamp(); end_unix = raw[i]['t1'] / 1e6; nxt_unix = raw[i + 1]['t1'] / 1e6 if i + 1 < len(raw) else 1e18
            good = (end_unix <= st_unix - 120 < nxt_unix and dt.time(10, 0) <= st.timetz().replace(tzinfo=None) < dt.time(15, 30)
                    and abs(d['t'][i] - (end_unix - st_unix + jp['touch_min'] * 60)) < 0.01)
            if not good: t_bad.append((did, i, end_unix - st_unix))
    ok(not t_bad, f'(a) JUMP TIMING: on all {njump} days the jump bar ends >= 120 s before the episode start (independent zoneinfo clock), the next bar ends after that point, start in 10:00-15:30 ET' + (f' BAD {t_bad[:5]}' if t_bad else ''))
    ok(not s_bad, f'(b) SELECTION INDEPENDENCE: scrambled outcomes / thinned + shuffled episodes give the same jump on all {len(DM)} days; draw = uniform choice over the eligible starts (eligible per day min {min(n_el)} median {sorted(n_el)[len(n_el) // 2]} max {max(n_el)})' + (f' BAD {s_bad}' if s_bad else ''))
    jk = [json.load(open(os.path.join(OUT, 'data', f'{did}.json'))).get('jump') for did in DM]
    ok(all(j is None or (set(j) == {'bar'} and isinstance(j['bar'], int)) for j in jk), '(c) jump payload holds only the bar index: no level label, time, outcome or date')
    # 3. no leak of real dates / unix times / offsets
    blob = open(os.path.join(OUT, 'data.json')).read() + ''.join(open(os.path.join(OUT, 'data', f)).read() for f in sorted(os.listdir(os.path.join(OUT, 'data'))))
    html = open(os.path.join(OUT, 'index.html')).read()
    ok(not re.search(r'20\d\d-\d\d-\d\d', blob + html) and 'day_map' not in html and 'offset' not in blob, 'no real date, day_map reference or offset in data files or index.html')
    mx = max(max(json.load(open(os.path.join(OUT, 'data', m['file'].split('/')[-1])))['t']) for m in MAN['days'])
    ok(mx < 86400, f'every t is seconds within one session (max {mx:.0f} s), never a unix time')
    print('\nALL PASSED' if not fails else f'\n{fails} FAILED'); sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
