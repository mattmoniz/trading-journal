"""Row 454 forward test (docs/BOX_BREAK_BOOK_FORWARD_PREREG_20261211.md): Globex box breaks where the broken side PULLED (TapeLens book, 15 min) and
the breaking side printed net BUBBLES (70-lot orders) -> the break trade (stop at the box middle, 1:1). Frozen; anytime-valid scoring through
scripts/mining/outcome_gate.py (counts + verdict only; the e-path is stored hidden).
Usage (scratch/.venv/bin/python scripts/tape_state/box_break_forward.py ...):
  register   log the ONE FORWARD look (once) -> scratch/tape_state/box_break_forward/look.json
  log        catch up every completed session >= FORWARD_FROM (replays the day's .depth if its book bars are missing), then score -> board.json
  parity     a past DISCOVER date: breaks / directions / bubble side from this path == row 453's stored DISCOVER v2 breaks (no outcome printed)
  selftest   synthetic gate + board checks"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'mining')): sys.path.insert(0, p)
import store, states
import back_break as BB
from whole_story import book_feats
import outcome_gate as G

FAMILY = 'box_break_book_forward_20261211'; FORWARD_FROM = '2026-12-11'; N_MAX = 270; BAR = 20.0; SHAPE = 'symmetric_or_right'; WIN_US = 900_000_000
OUTD = os.path.join(ROOT, 'scratch', 'tape_state', 'box_break_forward'); ROWS = os.path.join(OUTD, 'rows.parquet'); DAYS = os.path.join(OUTD, 'days.json')
BOARD = os.path.join(OUTD, 'board.json'); LOOK = os.path.join(OUTD, 'look.json'); PREREG = 'docs/BOX_BREAK_BOOK_FORWARD_PREREG_20261211.md'
BARS = os.path.join(ROOT, 'scratch', 'tape_state', 'bars_{}.json')


def store_dates():
    return sorted(f[:-8] for f in os.listdir(os.path.join(store.TICKS, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())


def complete(d):
    """The trade date's file holds trades through 16:59 ET of d (the msm nightly runs after 17:15)."""
    m = store.day_meta(d)
    return bool(m and m.get('last_ts_us') and m['last_ts_us'] >= store.session_close_utc_us(d) - 60_000_000)


def ensure_bars(d):
    if os.path.exists(BARS.format(d)): return True
    r = subprocess.run([os.path.join(ROOT, 'scripts', 'msm', 'guard.sh'), '1500', os.path.join(ROOT, 'scratch', '.venv', 'bin', 'python'), '-W', 'ignore',
                        os.path.join(HERE, 'replay_tape_state.py'), d], cwd=ROOT, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0: print(f'{d}: replay failed: {(r.stderr or r.stdout).strip()[-300:]}', flush=True)
    return os.path.exists(BARS.format(d))


def day_breaks(d, with_outcome=True, extra=False):
    """All box breaks of trade date d with the frozen FIRE flag (and outcomes when with_outcome). None if d has no context.
    extra=True (row 468 RTH tussle log) also keeps adr, the three print-flow readings and every book feature signed by the break side; the row 454 rule is unchanged."""
    ds = store_dates(); k = ds.index(d); prior = ds[max(0, k - 30):k + 1]
    B = [x for x in (BB.day_basics(x) for x in prior) if x is not None]; ctx = BB.contexts(B)
    if d not in ctx: return None
    b = [x for x in B if x['d'] == d][0]
    _, brks = BB.day_rows((d, {k_: b.get(k_) for k_ in ('o', 'h', 'l', 'c', 'v', 'es_o', 'es_c')}, ctx[d]))
    K = pd.DataFrame(brks)
    if not len(K): return K
    bars = states.load([d], [])['v500']
    for x in bars: x['td'] = d
    t1 = np.array([x['t1'] for x in bars], np.int64); pull = []; feats = []
    for r in K.itertuples():
        Tus = store.session_open_utc_us(d) + (r.j + 1) * 60_000_000
        lo, hi = int(np.searchsorted(t1, Tus - WIN_US)), int(np.searchsorted(t1, Tus)); f = book_feats(bars, max(lo, 1), hi) if hi > lo else None
        pull.append(f['PULL_BAL'] * r.dir if f else np.nan); feats.append({('book_' + k_): (v_ * r.dir if f and np.isfinite(v_) else np.nan) for k_, v_ in (f or {}).items()})
    K['pull_o'] = pull; K['bub_o'] = K.BUB_IMB                     # BUB_IMB of a break row is already multiplied by dir (back_break.day_rows)
    K['fire'] = (K.sess == 'GLX') & (K.pull_o > 0) & (K.bub_o > 0); K['fire_rth_described'] = (K.sess == 'RTH') & (K.pull_o > 0) & (K.bub_o > 0)
    keep = ['td', 'sess', 'j', 'dir', 'lo', 'hi', 'H', 'pull_o', 'bub_o', 'fire', 'fire_rth_described']
    if extra:
        Fx = pd.DataFrame(feats, index=K.index); K = pd.concat([K, Fx], axis=1); keep += ['adr', 'OI_EP', 'ROUNDS', 'EDGE'] + list(Fx.columns)
    if with_outcome:
        D = BB.mk_days(BB.minutes_frame([b]))[d]; mid = (K.lo + K.hi) / 2; u, pl = [], []
        for r, m in zip(K.itertuples(), mid):
            e = r.j + 1
            u.append(BB.trade(D, e, r.dir, m) if e < BB.NS else None)
            pl.append(BB.trade(D, e, -r.dir, D['o'][e] + r.dir * abs(D['o'][e] - m)) if e < BB.NS else None)
        K['usd'] = pd.to_numeric(pd.Series(u, index=K.index), errors='coerce'); K['placebo'] = pd.to_numeric(pd.Series(pl, index=K.index), errors='coerce')
        K['FT'] = BB.ft_label({d: D}, K); keep += ['usd', 'placebo', 'FT']
    return K[keep]


def session_sums(R, days_ok):
    real, plac, fires = [], [], []
    for d in days_ok:
        x = R[(R.td == d) & R.fire] if len(R) else R
        real.append(float(x.usd.fillna(0).sum()) if len(x) else 0.0); plac.append(float(x.placebo.fillna(0).sum()) if len(x) else 0.0); fires.append(int(len(x)))
    return np.array(real), np.array(plac), np.array(fires)


def make_board(R, days, verdict, status='ok', error=None):
    ok = sorted(d for d, s in days.items() if s == 'ok'); g = R[R.sess == 'GLX'] if len(R) else R
    return dict(status=status, error=error, updated=datetime.datetime.now(store.ET).strftime('%Y-%m-%d %H:%M'), forward_from=FORWARD_FROM, family=FAMILY, prereg=PREREG, row=454,
                sessions=len(ok), skipped={d: s for d, s in days.items() if s != 'ok'}, glx_breaks=int(len(g)), fires=int(R.fire.sum()) if len(R) else 0,
                rth_cell_described=int(R.fire_rth_described.sum()) if len(R) else 0, verdict=(verdict or {}).get('verdict', 'NOT_DECIDED'),
                bar=BAR, placebo_bar=G.PLACEBO_BAR, n_max_sessions=N_MAX, note='Paper forward test: counts and the verdict only; the evidence path stays hidden until PASSED or PARKED.')


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = f'{path}.{os.getpid()}.tmp'; json.dump(obj, open(tmp, 'w'), indent=1, default=float); os.replace(tmp, path)


def register():
    if os.path.exists(LOOK): print('already registered:', open(LOOK).read()); return
    look = {'family': FAMILY, 'dataWindow': f'FORWARD {FORWARD_FROM}.. NQ Globex box breaks + TapeLens book + bubbles', 'kind': 'FORWARD', 'tests': 1,
            'label': 'Row 454 forward: Globex box break, broken side pulled + breaking-side bubbles -> break trade; betting_block5 bar 20 + placebo 5, park 270 sessions (anytime-valid, one look)',
            'script': 'scripts/tape_state/box_break_forward.py', 'prereg': PREREG, 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    lid = int(r.stdout.strip().split('\n')[-1]); write_json(LOOK, {'look_id': lid, 'at': datetime.datetime.now(store.ET).isoformat()}); print('registered look', lid)


def log():
    if not os.path.exists(LOOK): raise SystemExit('not registered: run `register` first')
    lid = json.load(open(LOOK))['look_id']; days = json.load(open(DAYS)) if os.path.exists(DAYS) else {}
    R = pd.read_parquet(ROWS) if os.path.exists(ROWS) else pd.DataFrame()
    try:
        for d in [x for x in store_dates() if x >= FORWARD_FROM and days.get(x) != 'ok']:
            if datetime.date.fromisoformat(d).weekday() >= 5: continue
            if not complete(d): print(d, 'not complete yet'); continue
            if store.day_meta(d, 'ES') is None: days[d] = 'skip: no ES ticks'; continue
            if not ensure_bars(d): days[d] = 'skip: no book bars (depth file missing or replay failed)'; continue
            K = day_breaks(d)
            if K is None: days[d] = 'skip: no context'; continue
            R = pd.concat([R[R.td != d] if len(R) else R, K], ignore_index=True); days[d] = 'ok'; print(d, 'breaks', len(K), 'fires', int(K.fire.sum()) if len(K) else 0, flush=True)
        if len(R): R.to_parquet(ROWS + '.tmp'); os.replace(ROWS + '.tmp', ROWS)
        write_json(DAYS, days)
        ok = sorted(d for d, s in days.items() if s == 'ok'); verdict = None
        if ok:
            real, plac, fires = session_sums(R, ok)
            verdict = G.score_arm(G.OutcomeSeries(real, FAMILY, look_id=lid, fires=fires), SHAPE, BAR, N_MAX, placebo=G.OutcomeSeries(plac, FAMILY, look_id=lid))
        board = make_board(R, days, verdict)
    except Exception as e:
        board = make_board(pd.DataFrame(), days, None, status='error', error=f'{type(e).__name__}: {e}'[:300]); write_json(BOARD, board); raise
    write_json(BOARD, board); print(json.dumps({k: board[k] for k in ('status', 'sessions', 'glx_breaks', 'fires', 'verdict')}))


def parity(d='2026-11-12'):
    K = day_breaks(d, with_outcome=False); S = pd.read_parquet(os.path.join(BB.OUT, 'discover_v2_breaks.parquet')); S = S[S.td == d]
    a = K[['j', 'dir', 'sess']].reset_index(drop=True); b = S[['j', 'dir', 'sess']].reset_index(drop=True)
    same = a.equals(b) and np.allclose(K.bub_o.to_numpy(), S.BUB_IMB.to_numpy(), equal_nan=True)
    print(f'parity {d}: forward path {len(K)} breaks, stored DISCOVER v2 {len(S)}; j / dir / sess / bubble side identical: {same}; fires {int(K.fire.sum())}, book bars found for {int(K.pull_o.notna().sum())}')
    return same


def selftest():
    import tempfile
    ok = []; rng = np.random.default_rng(3)
    ser = G.OutcomeSeries(rng.normal(30, 46, 300) * (rng.uniform(size=300) < 0.45), FAMILY, is_synthetic=True); pl = G.OutcomeSeries(np.zeros(300), FAMILY, is_synthetic=True)
    v = G.score_arm(ser, SHAPE, BAR, N_MAX, placebo=pl, hidden_dir=tempfile.mkdtemp()); ok.append(('a strong synthetic edge PASSES and only counts / verdict come out', v['verdict'] == 'PASSED' and 'e_path' not in v))
    ser0 = G.OutcomeSeries(rng.normal(0, 46, 280) * (rng.uniform(size=280) < 0.45), FAMILY, is_synthetic=True)
    v0 = G.score_arm(ser0, SHAPE, BAR, N_MAX, placebo=G.OutcomeSeries(np.zeros(280), FAMILY, is_synthetic=True), hidden_dir=tempfile.mkdtemp())
    ok.append(('a zero edge past n_max is PARKED (or, rarely, a false pass)', v0['verdict'] in ('PARKED', 'PASSED') and v0['sessions'] == 280))
    try: G.OutcomeSeries(np.zeros(5), FAMILY); ok.append(('real series without a look refused', False))
    except PermissionError: ok.append(('real series without a look refused', True))
    R = pd.DataFrame({'td': ['2026-12-11'] * 3, 'sess': ['GLX', 'GLX', 'RTH'], 'fire': [True, False, False], 'fire_rth_described': [False, False, True], 'usd': [10.0, 5.0, 7.0], 'placebo': [-12.0, -7.0, -9.0]})
    r_, p_, f_ = session_sums(R, ['2026-12-11', '2026-12-14']); ok.append(('session sums: fires only, empty session = 0', list(r_) == [10.0, 0.0] and list(p_) == [-12.0, 0.0] and list(f_) == [1, 0]))
    bd = make_board(R, {'2026-12-11': 'ok', '2026-12-14': 'skip: x'}, {'verdict': 'NOT_DECIDED'}); ok.append(('board carries counts only', bd['fires'] == 1 and bd['sessions'] == 1 and 'usd' not in json.dumps(bd)))
    for n, v_ in ok: print('PASS' if v_ else 'FAIL', n)
    print(f'{sum(v_ for _, v_ in ok)}/{len(ok)} checks passed'); return all(v_ for _, v_ in ok)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'register': register()
    elif cmd == 'log': log()
    elif cmd == 'parity': sys.exit(0 if parity(*(sys.argv[2:3])) else 1)
    elif cmd == 'selftest': sys.exit(0 if selftest() else 1)
    else: sys.exit(__doc__)
