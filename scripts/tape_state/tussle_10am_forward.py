"""Row 471 paper forward log (docs/TUSSLE_10AM_PAPER_LOG_PREREG_20261212.md): NQ inside-the-tussle entry (row 467), entry minute 10:00-10:59 ET,
skipped when a news-shock minute (row 470's flag) ended in the 60 min before the signal. Stop past the far box side, target 0.30 ADR20, out at 15:58.
Every RTH inside entry is stored (hour, news flag, $, placebo), described only. Anytime-valid gate on the 10:00 no-news arm; the board shows counts
and the verdict only. Paper only: no orders.
Usage (scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_10am_forward.py ...):
  register   freeze the quantiles + log the ONE FORWARD look (once)
  log        catch up every completed session >= FORWARD_FROM, then score -> board.json
  selftest   rule, news flag, session sums and board checks"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'mining')): sys.path.insert(0, p)
import store  # noqa: E402
import back_break as BB, box_break_forward as BF, tussle_10am_es as X, tussle_news_minute as TN  # noqa: E402
import outcome_gate as G  # noqa: E402

FAMILY = 'tussle_10am_forward_20261212'; FORWARD_FROM = '2026-12-14'; N_MAX = 2500; BAR = 20.0; SHAPE = 'symmetric_or_right'; ROW = 471
OUTD = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_10am_forward'); ROWS = os.path.join(OUTD, 'rows.parquet'); DAYS = os.path.join(OUTD, 'days.json')
BOARD = os.path.join(OUTD, 'board.json'); LOOK = os.path.join(OUTD, 'look.json'); QF = os.path.join(OUTD, 'quantiles.json'); VOLF = os.path.join(OUTD, 'vol_forward.parquet')
PREREG = 'docs/TUSSLE_10AM_PAPER_LOG_PREREG_20261212.md'; HOUR = X.HOUR; USD_PT = 2.0
COLS = ['td', 'ep', 't', 'em', 'side', 'px', 'stop', 'adr', 'net', 'why', 'placebo', 'after', 'hour10', 'fire', 'usd', 'placebo_usd']


def day_volume(d):
    """RTH minute volume of trade date d from the tick store (front contract), ET minute of day (cv-118 start stamps)."""
    s = store.load_session(d)
    if s is None or len(s) < 1000: return None
    m = store.minute_bars(s); mod = TN.et_mod(m.index.to_numpy()); k = (mod >= TN.RTH0) & (mod < TN.RTH1)
    return pd.DataFrame({'td': d, 'mod': mod[k], 'v': m.v.to_numpy(float)[k]})


def shocks_for(d, vol_d):
    """Shock-minute starts on d, with history = the stamp-checked cache + earlier forward days + d itself (d is never in its own reference)."""
    H = TN.load_volume(); F = pd.read_parquet(VOLF) if os.path.exists(VOLF) else H.iloc[0:0]
    V = pd.concat([H[H.td < d], F[(F.td > H.td.max()) & (F.td < d)], vol_d], ignore_index=True)
    S, sidx = TN.shock_table(V)
    return sorted(S[S.td == d]['mod'].tolist()), sidx.get(d, -1) >= TN.MINREF


def news_flag(T_, H, D, shocks):
    t0 = H.groupby('ep').t.min()
    return [TN.flag(int(TN.et_mod(D['sec'][int(r.t)])), int(TN.et_mod((int(t0[r.ep]) - 19) * 60)), shocks) for r in T_.itertuples()]


def mark(T_):
    T_['hour10'] = (T_.em >= HOUR[0]) & (T_.em < HOUR[1]); T_['fire'] = T_.hour10 & ~T_.after
    T_['usd'] = T_.net * USD_PT; T_['placebo_usd'] = T_.placebo * USD_PT
    return T_


def day_rows(d, q):
    ds = BF.store_dates(); k = ds.index(d); prior = ds[max(0, k - 30):k + 1]
    B = [x for x in (BB.day_basics(x) for x in prior) if x is not None]; ctx = BB.contexts(B)
    if d not in ctx: return None, None
    b = [x for x in B if x['d'] == d][0]
    rows, _ = BB.day_rows((d, {k_: b.get(k_) for k_ in ('o', 'h', 'l', 'c', 'v', 'es_o', 'es_c')}, ctx[d]))
    vol_d = day_volume(d)
    if vol_d is None: return None, None
    if not rows: return pd.DataFrame(columns=COLS), vol_d
    H = pd.DataFrame(rows); D = BB.mk_days(BB.minutes_frame([b]))[d]
    T_ = X.trades_from(H, {d: D}, q, X.MKT['NQ']['cost'])
    if not len(T_): return pd.DataFrame(columns=COLS), vol_d
    shocks, ref_ok = shocks_for(d, vol_d)
    if not ref_ok: raise RuntimeError(f'{d}: fewer than {TN.MINREF} prior volume sessions')
    T_['after'] = news_flag(T_, H, D, shocks)
    return mark(T_)[COLS], vol_d


def session_sums(R, days_ok):
    real, plac, fires = [], [], []
    for d in days_ok:
        x = R[(R.td == d) & R.fire.astype(bool)] if len(R) else R
        real.append(float(x.usd.sum()) if len(x) else 0.0); plac.append(float(x.placebo_usd.sum()) if len(x) else 0.0); fires.append(int(len(x)))
    return np.array(real), np.array(plac), np.array(fires)


def make_board(R, days, verdict, status='ok', error=None):
    ok = sorted(d for d, s in days.items() if s == 'ok'); n = lambda m: int(m.sum()) if len(R) else 0  # noqa: E731
    return dict(status=status, error=error, updated=datetime.datetime.now(store.ET).strftime('%Y-%m-%d %H:%M'), forward_from=FORWARD_FROM, family=FAMILY, prereg=PREREG, row=ROW,
                sessions=len(ok), skipped={d: s for d, s in days.items() if s != 'ok'}, inside_entries=int(len(R)),
                hour10=n(R.hour10.astype(bool)) if len(R) else 0, news_skipped=n(R.hour10.astype(bool) & R.after.astype(bool)) if len(R) else 0,
                fires=n(R.fire.astype(bool)) if len(R) else 0, verdict=(verdict or {}).get('verdict', 'NOT_DECIDED'), bar=BAR, placebo_bar=G.PLACEBO_BAR,
                n_max_sessions=N_MAX, note='Paper forward test: counts and the verdict only; the evidence path stays hidden until PASSED or PARKED.')


def register():
    if os.path.exists(LOOK): print('already registered:', open(LOOK).read()); return
    os.makedirs(OUTD, exist_ok=True)
    q = X.quantiles('NQ'); BF.write_json(QF, {'frozen': datetime.datetime.now(store.ET).isoformat(), 'source': 'tussle_10am_es.quantiles(NQ): row-453 v2 in-box rows 2016-2026, sealed out', 'q': q})
    look = {'family': FAMILY, 'dataWindow': f'FORWARD {FORWARD_FROM}.. NQ RTH inside-the-tussle entries', 'kind': 'FORWARD', 'tests': 1,
            'label': 'Row 471 forward: NQ inside-the-tussle entry 10:00-10:59 ET, no news shock in the prior hour, far-side stop / 0.30 ADR target / 15:58; betting_block5 bar 20 + placebo 5, park 2,500 sessions (one look)',
            'script': 'scripts/tape_state/tussle_10am_forward.py', 'prereg': PREREG, 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    lid = int(r.stdout.strip().split('\n')[-1]); BF.write_json(LOOK, {'look_id': lid, 'at': datetime.datetime.now(store.ET).isoformat()}); print('registered look', lid)


def log():
    if not os.path.exists(LOOK): raise SystemExit('not registered: run `register` first')
    lid = json.load(open(LOOK))['look_id']; q = json.load(open(QF))['q']; days = json.load(open(DAYS)) if os.path.exists(DAYS) else {}
    R = pd.read_parquet(ROWS) if os.path.exists(ROWS) else pd.DataFrame(columns=COLS)
    try:
        for d in [x for x in BF.store_dates() if x >= FORWARD_FROM and days.get(x) != 'ok']:
            if datetime.date.fromisoformat(d).weekday() >= 5: continue
            if not BF.complete(d): print(d, 'not complete yet'); continue
            K, vol_d = day_rows(d, q)
            if K is None: days[d] = 'skip: no context or no ticks'; continue
            F = pd.read_parquet(VOLF) if os.path.exists(VOLF) else vol_d.iloc[0:0]
            F = pd.concat([F[F.td != d], vol_d], ignore_index=True); F.to_parquet(VOLF + '.tmp'); os.replace(VOLF + '.tmp', VOLF)
            R = pd.concat([R[R.td != d] if len(R) else R, K], ignore_index=True); days[d] = 'ok'
            print(d, 'inside entries', len(K), '10:00', int(K.hour10.sum()) if len(K) else 0, 'fires', int(K.fire.sum()) if len(K) else 0, flush=True)
        if len(R): R.to_parquet(ROWS + '.tmp'); os.replace(ROWS + '.tmp', ROWS)
        BF.write_json(DAYS, days)
        ok = sorted(d for d, s in days.items() if s == 'ok'); verdict = None
        if ok:
            real, plac, fires = session_sums(R, ok)
            verdict = G.score_arm(G.OutcomeSeries(real, FAMILY, look_id=lid, fires=fires), SHAPE, BAR, N_MAX, placebo=G.OutcomeSeries(plac, FAMILY, look_id=lid))
        board = make_board(R, days, verdict)
    except Exception as e:
        board = make_board(pd.DataFrame(columns=COLS), days, None, status='error', error=f'{type(e).__name__}: {e}'[:300]); BF.write_json(BOARD, board); raise
    BF.write_json(BOARD, board); print(json.dumps({k: board[k] for k in ('status', 'sessions', 'inside_entries', 'hour10', 'news_skipped', 'fires', 'verdict')}))


def selftest():
    ok = []
    T_ = pd.DataFrame({'em': [600, 659, 660, 599, 630], 'after': [False, False, False, False, True], 'net': [10.0, -5.0, 3.0, 4.0, 8.0], 'placebo': [-1.0, 2.0, 0.0, 0.0, 1.0]})
    m = mark(T_.copy())
    ok.append(('fire = entry 10:00-10:59 and no news; 11:00, 09:59 and after-news never fire', list(m.fire) == [True, True, False, False, False] and list(m.hour10) == [True, True, False, False, True]))
    ok.append(('dollars at 1 MNQ = pts x 2', list(m.usd) == [20.0, -10.0, 6.0, 8.0, 16.0]))
    m['td'] = ['2026-12-14'] * 3 + ['2026-12-15'] * 2
    r_, p_, f_ = session_sums(m, ['2026-12-14', '2026-12-15', '2026-12-16'])
    ok.append(('session sums: fires only; a session with none = 0', list(r_) == [10.0, 0.0, 0.0] and list(f_) == [2, 0, 0] and list(p_) == [2.0, 0.0, 0.0]))
    H = pd.DataFrame({'ep': ['a', 'a', 'a'], 't': [940, 950, 960]}); D = {'sec': np.arange(1380) * 60}
    Tt = pd.DataFrame({'ep': ['a'], 't': [960]})                      # slot s -> ET minute (1080 + s) % 1440
    sig = int(TN.et_mod(960 * 60)); box0 = int(TN.et_mod((940 - 19) * 60))
    ok.append(('news flag uses the signal minute and the box start (row 470 rule)', news_flag(Tt, H, D, [sig - 30]) == [True] and news_flag(Tt, H, D, [sig]) == [False] and news_flag(Tt, H, D, [box0 - 31]) == [False]))
    bd = make_board(m, {'2026-12-14': 'ok', '2026-12-15': 'ok', '2026-12-16': 'skip: x'}, {'verdict': 'NOT_DECIDED'})
    ok.append(('board carries counts only', bd['fires'] == 2 and bd['hour10'] == 3 and bd['news_skipped'] == 1 and bd['sessions'] == 2 and 'usd' not in json.dumps(bd)))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def history_replay(dates):
    """Check: the nightly path on past dates must reproduce the explorer's trades on those dates (same entries, same $)."""
    q = X.quantiles('NQ'); out = []
    for d in dates:
        K, _ = day_rows(d, q); out.append(K)
    return pd.concat([k for k in out if k is not None and len(k)], ignore_index=True)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'register': register()
    elif cmd == 'log': log()
    elif cmd == 'selftest': sys.exit(0 if selftest() else 1)
    else: sys.exit(__doc__)
