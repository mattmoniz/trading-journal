"""Row 468 forward paper log (docs/TUSSLE_BOOK_FORWARD_PREREG_20261211.md): RTH tussle breakouts where the print flow agrees and the book was
EATEN THROUGH (the broken side did not pull, TapeLens PULL_BAL <= 0 over 15 min) -> the row-466 ADR-sized trade (0.10 / 0.10 ADR20, 90 min).
Anytime-valid scoring through scripts/mining/outcome_gate.py (counts + verdict only; the e-path is stored hidden). The PULLED arm, the gold
bracket and every book feature are stored per breakout, described only. Paper only: no orders.
Usage (scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_book_forward.py ...):
  register   log the ONE FORWARD look (once) -> scratch/tape_state/tussle_book_forward/look.json
  log        catch up every completed session >= FORWARD_FROM (box_break_forward's checks + book replay), then score -> board.json
  selftest   synthetic gate, rule and board checks"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'mining')): sys.path.insert(0, p)
import store
import back_break as BB, box_break_forward as BF, tussle_scaled_bracket as TS
import outcome_gate as G

FAMILY = 'tussle_book_forward_20261211'; FORWARD_FROM = '2026-12-14'; N_MAX = 305; BAR = 20.0; SHAPE = 'symmetric_or_right'
OUTD = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_book_forward'); ROWS = os.path.join(OUTD, 'rows.parquet'); DAYS = os.path.join(OUTD, 'days.json')
EMPTY_COLS = ['td', 'sess', 'j', 'dir', 'rth', 'agree', 'no_book', 'fire', 'pulled', 'usd', 'placebo', 'gold_usd', 'gold_placebo']
BOARD = os.path.join(OUTD, 'board.json'); LOOK = os.path.join(OUTD, 'look.json'); PREREG = 'docs/TUSSLE_BOOK_FORWARD_PREREG_20261211.md'


def flags(K):
    """Frozen rule: RTH, print flow agrees (all three > 0, signed by the breakout side), book eaten through (PULL_BAL <= 0); NaN book = no fire."""
    rth = K.sess == 'RTH'; agree = (K.OI_EP > 0) & (K.ROUNDS > 0) & (K.EDGE > 0); pb = K.book_PULL_BAL if 'book_PULL_BAL' in K else pd.Series(np.nan, index=K.index)
    return pd.DataFrame({'rth': rth, 'agree': rth & agree, 'no_book': rth & agree & pb.isna(), 'fire': rth & agree & (pb <= 0), 'pulled': rth & agree & (pb > 0)}, index=K.index)


def outcomes(K, D):
    cols = {c: [] for c in ('usd', 'placebo', 'gold_usd', 'gold_placebo')}
    for r in K.itertuples():
        e = int(r.j) + 1; ok = e < BB.NS and D['sec'][e] <= BB.T.cut_sec(D['sec'][int(r.j)]) and np.isfinite(D['o'][e]) and r.adr > 0
        for c, side, kt, mode in (('usd', r.dir, .10, 'hold90'), ('placebo', -r.dir, .10, 'hold90'), ('gold_usd', r.dir, .30, 'cut'), ('gold_placebo', -r.dir, .30, 'cut')):
            cols[c].append(2.0 * TS.trade(D, e, int(side), float(r.adr), .10, kt, mode)[0] if ok else np.nan)
    for c, v in cols.items(): K[c] = v
    return K


def day_rows(d):
    K = BF.day_breaks(d, with_outcome=False, extra=True)
    if K is None: return None
    K = K[K.sess == 'RTH'].copy() if len(K) else K
    if not len(K): return pd.DataFrame(columns=EMPTY_COLS)        # a session with no RTH breakout still counts (as 0) and keeps the columns
    K = pd.concat([K.drop(columns=['fire', 'fire_rth_described'], errors='ignore'), flags(K)], axis=1)   # row 454's own flags would shadow this rule's
    assert not K.columns.duplicated().any(), 'duplicate columns'
    b = BB.day_basics(d); D = BB.mk_days(BB.minutes_frame([b]))[d]
    return outcomes(K, D)


def session_sums(R, days_ok):
    real, plac, fires = [], [], []
    for d in days_ok:
        x = R[(R.td == d) & R.fire] if len(R) else R
        real.append(float(x.usd.fillna(0).sum()) if len(x) else 0.0); plac.append(float(x.placebo.fillna(0).sum()) if len(x) else 0.0); fires.append(int(len(x)))
    return np.array(real), np.array(plac), np.array(fires)


def make_board(R, days, verdict, status='ok', error=None):
    ok = sorted(d for d, s in days.items() if s == 'ok'); n = lambda c: int(R[c].sum()) if len(R) and c in R else 0
    return dict(status=status, error=error, updated=datetime.datetime.now(store.ET).strftime('%Y-%m-%d %H:%M'), forward_from=FORWARD_FROM, family=FAMILY, prereg=PREREG, row=468,
                sessions=len(ok), skipped={d: s for d, s in days.items() if s != 'ok'}, rth_breaks=int(len(R)), flow_agrees=n('agree'), fires=n('fire'),
                pulled_described=n('pulled'), no_book=n('no_book'), verdict=(verdict or {}).get('verdict', 'NOT_DECIDED'), bar=BAR, placebo_bar=G.PLACEBO_BAR,
                n_max_sessions=N_MAX, note='Paper forward test: counts and the verdict only; the evidence path stays hidden until PASSED or PARKED.')


def register():
    if os.path.exists(LOOK): print('already registered:', open(LOOK).read()); return
    look = {'family': FAMILY, 'dataWindow': f'FORWARD {FORWARD_FROM}.. NQ RTH tussle breakouts + TapeLens book', 'kind': 'FORWARD', 'tests': 1,
            'label': 'Row 468 forward: RTH tussle breakout, print flow agrees, book eaten through (not pulled) -> ADR-sized 0.10/0.10 trade; betting_block5 bar 20 + placebo 5, park 305 sessions (anytime-valid, one look)',
            'script': 'scripts/tape_state/tussle_book_forward.py', 'prereg': PREREG, 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    lid = int(r.stdout.strip().split('\n')[-1]); BF.write_json(LOOK, {'look_id': lid, 'at': datetime.datetime.now(store.ET).isoformat()}); print('registered look', lid)


def log():
    if not os.path.exists(LOOK): raise SystemExit('not registered: run `register` first')
    lid = json.load(open(LOOK))['look_id']; days = json.load(open(DAYS)) if os.path.exists(DAYS) else {}
    R = pd.read_parquet(ROWS) if os.path.exists(ROWS) else pd.DataFrame()
    try:
        for d in [x for x in BF.store_dates() if x >= FORWARD_FROM and days.get(x) != 'ok']:
            if datetime.date.fromisoformat(d).weekday() >= 5: continue
            if not BF.complete(d): print(d, 'not complete yet'); continue
            if store.day_meta(d, 'ES') is None: days[d] = 'skip: no ES ticks'; continue
            if not BF.ensure_bars(d): days[d] = 'skip: no book bars (depth file missing or replay failed)'; continue
            K = day_rows(d)
            if K is None: days[d] = 'skip: no context'; continue
            R = pd.concat([R[R.td != d] if len(R) else R, K], ignore_index=True); days[d] = 'ok'
            print(d, 'RTH breaks', len(K), 'fires', int(K.fire.sum()) if len(K) else 0, flush=True)
        if len(R): R.to_parquet(ROWS + '.tmp'); os.replace(ROWS + '.tmp', ROWS)
        BF.write_json(DAYS, days)
        ok = sorted(d for d, s in days.items() if s == 'ok'); verdict = None
        if ok:
            real, plac, fires = session_sums(R, ok)
            verdict = G.score_arm(G.OutcomeSeries(real, FAMILY, look_id=lid, fires=fires), SHAPE, BAR, N_MAX, placebo=G.OutcomeSeries(plac, FAMILY, look_id=lid))
        board = make_board(R, days, verdict)
    except Exception as e:
        board = make_board(pd.DataFrame(), days, None, status='error', error=f'{type(e).__name__}: {e}'[:300]); BF.write_json(BOARD, board); raise
    BF.write_json(BOARD, board); print(json.dumps({k: board[k] for k in ('status', 'sessions', 'rth_breaks', 'fires', 'pulled_described', 'verdict')}))


def selftest():
    import tempfile
    ok = []; rng = np.random.default_rng(5)
    ser = G.OutcomeSeries(rng.normal(30, 52, 320) * (rng.uniform(size=320) < 0.5), FAMILY, is_synthetic=True)
    v = G.score_arm(ser, SHAPE, BAR, N_MAX, placebo=G.OutcomeSeries(np.zeros(320), FAMILY, is_synthetic=True), hidden_dir=tempfile.mkdtemp())
    ok.append(('a strong synthetic edge PASSES and only counts / verdict come out', v['verdict'] == 'PASSED' and 'e_path' not in v))
    try: G.OutcomeSeries(np.zeros(5), FAMILY); ok.append(('real series without a look refused', False))
    except PermissionError: ok.append(('real series without a look refused', True))
    K = pd.DataFrame({'sess': ['RTH', 'RTH', 'RTH', 'RTH', 'GLX'], 'OI_EP': [.1, .1, .1, -.1, .1], 'ROUNDS': [.1, .1, .1, .1, .1], 'EDGE': [.1, .1, .1, .1, .1],
                      'book_PULL_BAL': [-.2, .3, np.nan, -.5, -.5]})
    F = flags(K)
    ok.append(('fire = RTH + flow agrees + not pulled; pulled / no book / Globex / flow disagrees never fire',
               list(F.fire) == [True, False, False, False, False] and list(F.pulled) == [False, True, False, False, False] and list(F.no_book) == [False, False, True, False, False]))
    D = {'o': np.array([100., 100, 100]), 'h': np.array([100., 101, 112]), 'l': np.array([100., 99, 100]), 'c': np.array([100., 100, 111]), 'sec': np.array([55800, 55860, 55920])}
    Kt = pd.DataFrame({'j': [0], 'dir': [1], 'adr': [100.0]}); Kt = outcomes(Kt, D)
    ok.append(('trade: long hits the 0.10 ADR target: (10 - 0.25 - 1) pts x $2; placebo short stops', abs(Kt.usd[0] - 2 * (10 - .25 - 1)) < 1e-9 and Kt.placebo[0] < 0))
    R = pd.DataFrame({'td': ['2026-12-14'] * 3, 'fire': [True, False, True], 'usd': [10.0, 5.0, np.nan], 'placebo': [-12.0, -7.0, np.nan], 'agree': [True] * 3, 'pulled': [False, True, False], 'no_book': [False] * 3})
    r_, p_, f_ = session_sums(R, ['2026-12-14', '2026-12-15']); ok.append(('session sums: fires only, empty session = 0', list(r_) == [10.0, 0.0] and list(p_) == [-12.0, 0.0] and list(f_) == [2, 0]))
    E = pd.concat([R, pd.DataFrame(columns=EMPTY_COLS)], ignore_index=True); r2_, _, f2_ = session_sums(E.astype({'fire': bool}), ['2026-12-14'])
    ok.append(('an empty session frame keeps the rule columns', list(f2_) == [2] and set(['fire', 'usd', 'placebo']) <= set(pd.DataFrame(columns=EMPTY_COLS).columns)))
    bd = make_board(R, {'2026-12-14': 'ok', '2026-12-15': 'skip: x'}, {'verdict': 'NOT_DECIDED'})
    ok.append(('board carries counts only', bd['fires'] == 2 and bd['pulled_described'] == 1 and bd['sessions'] == 1 and 'usd' not in json.dumps(bd)))
    for n, v_ in ok: print('PASS' if v_ else 'FAIL', n)
    print(f'{sum(v_ for _, v_ in ok)}/{len(ok)} checks passed'); return all(v_ for _, v_ in ok)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'register': register()
    elif cmd == 'log': log()
    elif cmd == 'selftest': sys.exit(0 if selftest() else 1)
    else: sys.exit(__doc__)
