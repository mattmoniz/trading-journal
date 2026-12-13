"""Register row 395 (family gold_crude_study_20261208; plan docs/GOLD_CRUDE_STAGE_E_PREREG_20261208.md section 10). The user 2026-12-08: "Do the gold paper log".
A forward paper WATCH log, no orders: gold's fresh monthly level traded WITH the move to the pit close (stage E's confirmed rule, unchanged), computed by
stage H's OWN function (stage_h.process_market; hr-022) on a separate forward bar store, so the study's own files are never rewritten. Rebuilt from bars on
every run (deterministic). Not blind: at about 18 trades a year it is plumbing and a watch, never a second test.
  selftest  synthetic: the row arithmetic (side, entry / exit, dollars, the counted flag, nothing kept for sessions before the start)
  build     Sierra's current gold contract files -> minute bars, front-month roll and stitched series in scratch/gold_crude/forward (ingest_scid / roll.py imported)
  log       after gold's pit close (13:30 ET): build, then rebuild the log; prints the month's levels and counts
  show      the log: the month's levels, the rows and the totals
Counted = the first pit-hours touch of a FRESH level on or after FORWARD_FROM. Sessions of the month before that are read only to know which levels are already
used: their touches are kept as dates with no price and no dollars.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_month_forward.py selftest|build|log|show"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
import stage_ab, stage_c, stage_h  # noqa: E402
import ingest_scid as ISCID  # noqa: E402
import roll as ROLL  # noqa: E402

ROOT, MICRO = 'GC', 'MGC'
FORWARD_FROM, MONTH_FROM, WARM_FROM = pd.Timestamp('2026-12-09'), pd.Timestamp('2026-12-01'), pd.Timestamp('2026-10-01')
FIRST_CONTRACT = (2026, 12)                                    # GCZ26 and every later gold contract Sierra holds
STORE_FROM = pd.Timestamp('2026-09-01')                         # the roll latch starts here, with GCZ26 the true front (from June, when both files are thin back months, it flips on noise)
FAMILY = CLAIM = 'gold_crude_study_20261208'; PREREG = 'docs/GOLD_CRUDE_STAGE_E_PREREG_20261208.md'; SCRIPT = 'scripts/gold_crude/gold_month_forward.py'
SIERRA = os.environ.get('GOLD_SCID_DIR', '/mnt/c/SierraChart-DTC/Data')
FWD = f'{REPO}/scratch/gold_crude/forward'; BARS = f'{FWD}/bars_1m'; LOG, LEVELS, MARK = f'{FWD}/log.parquet', f'{FWD}/levels.json', f'{FWD}/look.txt'
CODE = [f'{REPO}/scripts/gold_crude/{f}' for f in ('gold_month_forward.py', 'stage_h.py', 'stage_d.py', 'stage_c.py', 'stage_ab.py')] + [f'{REPO}/scripts/quant/contract_specs.json']
COLS = ['date', 'contract', 'level', 'level_px', 'side', 'fresh', 'touch_et', 'entry', 'exit', 'pts', 'gross', 'net', 'forward', 'counted']
SNAP_TICK = 0.1   # 2026-12-13 (design docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md s.11, cv-142): GC bars are float32 off the 0.10 grid; bars are snapped to the tick
                  # before any touch test, here AND in the live reader (gold_month_live.py), so the paper log and the Sim1 orders judge the same touches.


def snap(x):
    return stage_h.round_tick(np.asarray(x, dtype=float), SNAP_TICK)


def rule_sha():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()[:12]


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def contract_files():
    out = []
    for p in glob.glob(f'{SIERRA}/{ROOT}*.scid'):
        m = re.fullmatch(rf'{ROOT}([FGHJKMNQUVXZ])(\d\d)\.scid', os.path.basename(p))
        if m and (2000 + int(m.group(2)), ROLL.MONTH_CODE[m.group(1)]) >= FIRST_CONTRACT:
            out.append(p)
    return sorted(out, key=lambda p: ROLL.expiry_key(os.path.basename(p)[:-5], ROOT))


def build():
    os.makedirs(BARS, exist_ok=True)
    files = contract_files(); assert files, f'no gold contract file from {FIRST_CONTRACT} on in {SIERRA}'
    saved = (ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root); real_load = ROLL.load_root
    try:
        ISCID.MIN_FILE_AGE_S = 0                               # the front month's file is written all day: read what is there
        st = [ISCID.ingest(p, BARS, True) for p in files]
        bad = [s for s in st if s.get('status') != 'OK']; assert not bad, f'a contract file did not convert: {bad}'
        ROLL.BARS, ROLL.OUT = BARS, FWD
        ROLL.load_root = lambda root: (lambda x: x[x.trade_date >= STORE_FROM])(real_load(root))
        summ = ROLL.build(ROOT, True)
    finally:
        ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root = saved
    assert summ['first'] >= str(STORE_FROM.date()) and summ['rolls'] <= 1 + (pd.Timestamp.now().year - 2026) * 5 + 5, f'the forward roll table looks wrong: {summ}'
    return dict(contracts={s['contract']: [s['first_utc'][:16], s['last_utc'][:16]] for s in st}, roll_last=summ['last'], rolls=summ['rolls'], thin_front_sessions=summ['thin_front_sessions'])


def pit():
    return next((a, b) for name, a, b in stage_c.C2_BLOCKS[ROOT] if name == 'pit')


def last_complete_session(before=None):
    """The latest trade date whose bars reach the end of pit hours (a bar at or after 13:30 ET); with `before`, the latest one strictly before that date."""
    flt = [('trade_date', '>=', MONTH_FROM - pd.Timedelta(days=10))] + ([('trade_date', '<', pd.Timestamp(before))] if before is not None else [])
    d = pd.read_parquet(f'{FWD}/stitched_1m_{ROOT}.parquet', columns=['trade_date'], filters=flt)
    _, of = stage_ab.clock(d.index); mx = pd.Series(of, index=d.trade_date.to_numpy()).groupby(level=0).max()
    done = mx[mx >= pit()[1]]
    assert len(done), 'no complete pit session in the forward store'
    return pd.Timestamp(done.index.max())


def first_touches(d1):
    """stage H's own process_market on the forward store, through session d1. Returns its monthly first-touch rows, the session grid, the roll map, the
    per-contract daily tables and the spec. Only dates, the store and the per-contract reader are swapped; the summary tables are skipped (stage E's hook)."""
    cap = {}

    def hook(df_r, df_p, cuts, horizons, dates, sp, adr20, counts, family, min_events=1):
        if family == 'H2_monthly' and 'rows' not in cap:
            cap.update(rows=df_r.copy(), sp=dict(sp))
        return []

    real_grid = stage_h.build_grid

    def grid(*a, **k):
        a = list(a); a[2:6] = [snap(x) for x in a[2:6]]          # o, h, l, c snapped to the tick (SNAP_TICK)
        cap['g'] = real_grid(*a, **k); return cap['g']

    def contracts_daily(contracts, settle_off):
        out = {}
        for con in sorted(set(contracts)):
            assert ROLL.expiry_key(con, ROOT) >= FIRST_CONTRACT, f'contract out of the forward range: {con}'
            b = pd.read_parquet(f'{BARS}/{con}.parquet', columns=['high', 'low', 'close']); b[['high', 'low', 'close']] = snap(b[['high', 'low', 'close']].to_numpy())
            out[con] = stage_h.daily_from_bars(b, settle_off)
        cap['cdaily'] = out; return out

    saved = (stage_ab.SC, stage_ab.CUT, stage_c.D0, stage_c.D1, stage_h.D_REP, stage_h.load_contracts_daily, stage_h.excess_table, stage_h.build_grid)
    try:
        stage_ab.SC, stage_ab.CUT = FWD, d1
        stage_c.D0, stage_c.D1, stage_h.D_REP = WARM_FROM, d1, MONTH_FROM
        stage_h.load_contracts_daily, stage_h.excess_table, stage_h.build_grid = contracts_daily, hook, grid
        res = stage_h.process_market(ROOT)
    finally:
        stage_ab.SC, stage_ab.CUT, stage_c.D0, stage_c.D1, stage_h.D_REP, stage_h.load_contracts_daily, stage_h.excess_table, stage_h.build_grid = saved
    assert 'g' in cap and 'sp' in cap, 'stage H did not reach its monthly table'
    g = cap['g']; assert g['dates'].max() <= d1, f"a session after {d1.date()} was loaded: {g['dates'].max()}"
    r = pd.read_parquet(f'{FWD}/roll_{ROOT}.parquet', columns=['trade_date', 'contract']); rmap = r.set_index('trade_date')['contract']
    return cap['rows'], g, [rmap[dt] for dt in g['dates']], cap.get('cdaily', {}), cap['sp'], res['counts']


def month_levels(g, contracts, cdaily, sp):
    """The month's seven levels per (year, month, front contract), by stage H's own period_hlc and calc_seven."""
    out = {}
    for u, dt in enumerate(g['dates']):
        if dt >= MONTH_FROM and (dt.year, dt.month, contracts[u]) not in out:
            hlc, why = stage_h.period_hlc(cdaily[contracts[u]], dt, False, 12)
            ok = why is None and not (np.isnan(g['adr20'][u]) or g['adr20'][u] <= 0)
            out[(dt.year, dt.month, contracts[u])] = dict(first=dt, hlc=hlc, why=why if why else (None if ok else 'nan_adr20'), levels=stage_h.calc_seven(*hlc, sp['tick'], 'M') if ok else None)
    return out


def rows_to_log(rows, dates, contracts, P, H, L, levels, sp, pit1, forward_from=FORWARD_FROM):
    """stage H's first-touch rows -> log rows. With the move = long when the level is met from below. Entry = the touch minute's close, exit = the last pit
    minute's close. Sessions before forward_from keep the date, level and fresh flag only (no price, no dollars)."""
    out = []
    for z in (rows.itertuples(index=False) if len(rows) else []):
        u, k, s = int(z.u), int(z.k), int(z.s); dt = dates[u]; con = contracts[u]
        px = levels[(dt.year, dt.month, con)]['levels'][z.level]
        assert L[u, k] - 1e-9 <= px <= H[u, k] + 1e-9, f'{dt.date()} {z.level}: the level {px} is not inside its touch minute'
        fwd, fresh = bool(dt >= forward_from), not bool(z.tbp)
        e, x = float(P[u, k]), float(P[u, pit1 - 1]); pts = s * (x - e)
        assert abs(pts + float(z.rej_close)) < 1e-6, 'the with-the-move points do not equal stage H\'s own outcome'
        hh, mm = divmod((18 * 60 + k) % 1440, 60)
        row = dict(date=dt, contract=con, level=z.level, level_px=px, side=s, fresh=fresh, touch_et=f'{hh:02d}:{mm:02d}', forward=fwd, counted=fwd and fresh)
        row.update(dict(entry=e, exit=x, pts=pts, gross=pts * sp['usd'], net=pts * sp['usd'] - sp['cost']) if fwd else dict(entry=np.nan, exit=np.nan, pts=np.nan, gross=np.nan, net=np.nan))
        out.append(row)
    return pd.DataFrame(out, columns=COLS).sort_values(['date', 'touch_et', 'level']).reset_index(drop=True) if out else pd.DataFrame(columns=COLS)


def level_board(g, contracts, levels, T, d1):
    """For the current month's front contract: each level, used (its first pit touch is in the log) or open; an open level that has traded at any hour this
    month is no longer fresh."""
    cur = [(k, v) for k, v in levels.items() if (k[0], k[1]) == (d1.year, d1.month)]
    if not cur:
        return None
    key, v = cur[-1]
    if v['levels'] is None:
        return dict(month=f'{key[0]}-{key[1]:02d}', contract=key[2], levels=None, why=v['why'])
    us = [u for u, dt in enumerate(g['dates']) if (dt.year, dt.month, contracts[u]) == key]
    used = {r.level: r for r in T[(T.contract == key[2]) & (pd.to_datetime(T.date).dt.month == key[1])].itertuples(index=False)}
    board = []
    for name, px in sorted(v['levels'].items(), key=lambda kv: -kv[1]):
        if name in used:
            board.append(dict(level=name, px=px, state='used', on=str(pd.Timestamp(used[name].date).date()), counted=bool(used[name].counted)))
        else:
            traded = bool(any(np.any((g['L'][u] <= px) & (px <= g['H'][u])) for u in us))
            board.append(dict(level=name, px=px, state='open', fresh=not traded))
    return dict(month=f'{key[0]}-{key[1]:02d}', contract=key[2], prior_month_high_low_close=[float(x) for x in v['hlc']], last_close=float(g['P'][us[-1], -1]), through=str(d1.date()), levels=board)


def log():
    os.makedirs(FWD, exist_ok=True)
    b = build(); d1 = last_complete_session()
    if not os.path.exists(MARK):
        lk = log_look(dict(family=FAMILY, dataWindow=f'{FORWARD_FROM.date()}.. GC front month, forward paper watch log (no orders); {MONTH_FROM.date()}..{(FORWARD_FROM - pd.Timedelta(days=1)).date()} read for level state only',
                           kind='FORWARD', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='register row 395',
                           label="row 395: gold's fresh monthly level with the move to the pit close, a forward paper watch log (the user: 'Do the gold paper log'); not a test, decides nothing",
                           notes={'reads': 'Sierra GC contract files from GCZ26 on -> scratch/gold_crude/forward'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(MARK, 'w').write(str(lk))
    rows, g, contracts, cdaily, sp, counts = first_touches(d1)
    assert sp['usd'] == 10 and sp['cost'] == 3.6, f'dollars a point / cost are not the frozen ones: {sp}'
    levels = month_levels(g, contracts, cdaily, sp)
    T = rows_to_log(rows, g['dates'], contracts, g['P'], g['H'], g['L'], levels, sp, pit()[1])
    T.to_parquet(LOG)
    board = level_board(g, contracts, levels, T, d1)
    json.dump(dict(look=int(open(MARK).read().strip()), rule_sha=rule_sha(), built=b, through=str(d1.date()), forward_from=str(FORWARD_FROM.date()), board=board,
                   months={f'{k[0]}-{k[1]:02d} {k[2]}': (v['levels'] if v['levels'] else {'no_levels': v['why']}) for k, v in levels.items()}), open(LEVELS, 'w'), indent=1)
    C = T[T.counted]
    print(json.dumps(dict(bars=b['contracts'], through=str(d1.date()), front=contracts[-1], sessions_in_month=int(sum(dt >= MONTH_FROM for dt in g['dates'])),
                          touches_before_the_start=int((~T.forward).sum()), forward_touches=int(T.forward.sum()), counted_trades=int(len(C)), monthly_groups=counts.get('m_groups_total'),
                          groups_without_levels={k: counts[k] for k in counts if k.startswith('m_no_levels') and counts[k]})))
    show()


def show():
    assert os.path.exists(LOG) and os.path.exists(LEVELS), 'no log yet: run the log stage after a pit close'
    J, T = json.load(open(LEVELS)), pd.read_parquet(LOG); bd = J['board']
    print(f"gold monthly levels, paper watch log | through {J['through']} | counted from {J['forward_from']} | not a test")
    if bd and bd.get('levels'):
        h, l, c = bd['prior_month_high_low_close']; print(f"  {bd['month']} on {bd['contract']}: last month high {h:.1f} low {l:.1f} close {c:.1f} | last price {bd['last_close']:.1f}")
        for z in bd['levels']:
            tag = (f"used {z['on']}" + (' (counted)' if z['counted'] else '')) if z['state'] == 'used' else ('OPEN, fresh' if z['fresh'] else 'open, already traded this month')
            print(f"    {z['level']:4s} {z['px']:8.1f}  {tag}")
    elif bd:
        print(f"  {bd['month']} on {bd['contract']}: NO LEVELS ({bd['why']})")
    F = T[T.forward]
    for z in F.itertuples(index=False):
        print(f"  {pd.Timestamp(z.date).date()} {z.level:4s} {'long ' if z.side == 1 else 'short'} at {z.touch_et} in {z.entry:.1f} out {z.exit:.1f} {z.net:+.0f} dollars on one {MICRO}" + ('' if z.fresh else '  [level already traded: described only]'))
    C = T[T.counted]
    print(f"counted (fresh level): {len(C)} trades" + (f", {C.net.sum():+.0f} dollars, {C.net.mean():+.1f} a trade" if len(C) else '') + f" | already-traded levels: {int((T.forward & ~T.fresh).sum())} | history: +19.31 a trade on 110 (2019-01..2025-05)")


def selftest():
    sp = dict(usd=10, cost=3.6, tick=0.1); dates = pd.DatetimeIndex(['2026-12-08', '2026-12-09', '2026-12-10']); con = ['GCG27'] * 3
    P = np.full((3, 1380), 100.0); H, L = P + 0.5, P - 0.5; pit1 = 1170; k = 900
    P[1, k], P[1, pit1 - 1] = 101.0, 104.0; P[2, k], P[2, pit1 - 1] = 99.0, 97.5; H[:, k], L[:, k] = 102.0, 98.0
    lv = {(2026, 12, 'GCG27'): dict(levels={'MR1': 101.0, 'MS1': 99.0, 'MP': 100.0})}
    rows = pd.DataFrame([dict(u=0, level='MP', k=k, s=1, tbp=False, rej_close=-(P[0, pit1 - 1] - P[0, k])),
                         dict(u=1, level='MR1', k=k, s=1, tbp=False, rej_close=-(104.0 - 101.0)),
                         dict(u=2, level='MS1', k=k, s=-1, tbp=True, rej_close=-(-1) * (97.5 - 99.0))])
    T = rows_to_log(rows, dates, con, P, H, L, lv, sp, pit1, forward_from=pd.Timestamp('2026-12-09'))
    a, b, c = (T.iloc[i] for i in range(3))
    ok = [('a session before the start keeps no price and no dollars and is not counted', bool(np.isnan(a.entry) and np.isnan(a.net) and not a.forward and not a.counted)),
          ('long from below: +3.0 points = +30.0 gross, +26.4 net, counted', bool(abs(b.pts - 3.0) < 1e-9 and abs(b.gross - 30.0) < 1e-9 and abs(b.net - 26.4) < 1e-9 and b.counted and b.side == 1)),
          ('short from above: +1.5 points = +11.4 net', bool(abs(c.pts - 1.5) < 1e-9 and abs(c.net - 11.4) < 1e-9 and c.side == -1)),
          ('a level already traded this month is logged but not counted', bool(c.forward and not c.fresh and not c.counted)),
          ('the touch clock is 18:00 plus the minute index (minute 900 = 09:00)', bool(b.touch_et == '09:00')),
          ('no rows gives an empty log with the same columns', list(rows_to_log(pd.DataFrame(), dates, con, P, H, L, lv, sp, pit1).columns) == COLS)]
    bad = None
    try:
        rows_to_log(pd.DataFrame([dict(u=1, level='MP', k=5, s=1, tbp=False, rej_close=0.0)]), dates, con, P, H, L, lv, sp, pit1)
    except AssertionError as e:
        bad = str(e)
    ok.append(('a wrong outcome sign or a level outside its touch minute is refused', bad is not None))
    for name, v in ok:
        print('PASS' if v else 'FAIL', name)
    sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'build': lambda: print(json.dumps(build())), 'log': log, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
