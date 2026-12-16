#!/usr/bin/env python3
"""FORWARD paper log of row 494's trade rule: the weekly reset of a bank volatility-target index (MerQube US Tech+ Vol Advantage), NQ, the last 10 minutes of the week's last session
(docs/WEEKLY_VOL_RESET_PREREG_20261213.md section 5 "Money read": "one MNQ with the dose, 15:50 market entry, out at 16:00, on the resets of at least typical size").
The user's standing rule 2026-12-13: "If you find positive setups, save them regardless." No order, no setup row, nothing live reads it.
The SAME functions as row 494 (merqube_friday_reset.build / session_table / dose, imported; hr-022). Store and freeze-at-first-insert logic are row 501's (noise_band_forward.append_frozen).
Stages:
  log       nightly, after scripts/lab/refresh_prices.sh (stitched NQ minutes + the daily panel) and after the VXN ingest: each new COMPLETE reset day from 2026-12-14 whose dose is defined
            (armed) -> sessions.json (frozen at its first insert, a no-trade reset day too), its trade -> log.parquet, then BLIND counts -> public/forward_shadow_counts.json key weeklyVolResetPaper.
  dry       wiring check, nothing stored: (1) the warm-up window before 2026-12-14, entries and sides only; (2) parity of the same pipeline with row 494's stored days on the explore tail.
  read      the ONE read (frozen bar below): a FORWARD look is logged first; a second read is refused.
  counts    rewrite the blind counts.          selftest  synthetic only.
WARM-UP (the one exception to "no bar before 2026-10-01"): the dose needs the trailing 252-session beta of VXN on the future (min 120) and the median size of the previous 52 resets (min 26).
Bars are read from WARM_FROM = the day after the repo's sealed window (opening_half_hour_vault.SEALED ends 2026-06-14); the sealed window is NEVER read (loader asserts). The last-10-minute move
(the outcome) is computed only for dates >= 2026-12-14 (blind_windows below); warm-up and dry dates carry no outcome.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/weekly_vol_reset_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import merqube_friday_reset as MF  # noqa: E402   row 494's frozen rule (also puts vol_control_selling, flow_calendar, panel on the path)
import noise_band_forward as NF  # noqa: E402     row 501's store logic
import vol_control_selling as VC  # noqa: E402
import flow_calendar as FC  # noqa: E402
import panel as P  # noqa: E402
import opening_half_hour_vault as OV  # noqa: E402

FORWARD_FROM, WARM_FROM = '2026-12-14', '2026-06-15'      # WARM_FROM = SEALED end (2026-06-14) + 1; asserted in load_bars
EXPLORE_HI, PARITY_FROM = '2025-05-16', '2023-01-02'      # dry parity only: explore-era bars through the explore cut, enough history for the exact 252-session beta and 52-reset size
# Read rule frozen 2026-12-13 19:11 ET (register row 507; the prereg gave none, so the lead accepted these numbers).
READ_N, READ_BY, NEG_USD = 40, '2029-03-31', -50.0   # frozen: the one read at 40 NQ paper trades (about 25 a year once armed) or 2029-03-31; NEGATIVE if the mean is under -50 USD a trade after cost
FAMILY = CLAIM = 'weekly_vol_reset_forward_20261213'; PREREG = 'docs/WEEKLY_VOL_RESET_PREREG_20261213.md'; ROW = 507
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'weekly_vol_reset_forward'); LOG, SESS, READ_PATH = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json'), os.path.join(OUT, 'read.json')
CODE = ('scripts/edge_plan/weekly_vol_reset_forward.py', 'scripts/edge_plan/merqube_friday_reset.py', 'scripts/edge_plan/vol_control_selling.py', 'scripts/edge_plan/noise_band_forward.py')
KEY = 'weeklyVolResetPaper'
COUNT_KEYS = {'prereg', 'row', 'since', 'events', 'n', 'long', 'short', 'unarmed_resets', 'skipped_data', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_event', 'bars_through', 'vxn_through',
              'panel_through', 'rule_sha', 'updated'}   # counts only
assert pd.Timestamp(WARM_FROM) > pd.Timestamp(OV.SEALED[1]), 'WARM_FROM must sit after the sealed window'
ENTRY_MIN, EXIT_MIN, EXIT_BARS = 950, 960, (951, 960)    # the 15:50 bar's start; 16:00; the bars (clock = END minute) from the 15:50 bar's open to the 15:59 bar's close
IV_PATH = os.path.join(ROOT, 'scratch', 'iv', MF.IVFILE['NQ'])


def today_et():
    return pd.Timestamp.now(tz='America/New_York').normalize().tz_localize(None)


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def load_bars(a, b, warm_from=WARM_FROM, hi=None):
    """Stitched NQ minutes of trade dates a..b as row 494's frame (DA.minutes_frame). Refuses a start before WARM_FROM, and any window touching the sealed window."""
    a, b, warm_from = pd.Timestamp(a), pd.Timestamp(b), pd.Timestamp(warm_from); s0, s1 = (pd.Timestamp(x) for x in OV.SEALED)
    assert a >= warm_from, f'refused: no bar before {warm_from} (warm-up start; the forward log reads nothing earlier)'
    assert b < s0 or a > s1, 'refused: the sealed window is never read here'
    assert hi is None or b <= pd.Timestamp(hi), f'refused: nothing after {hi} in this call'
    d = pd.read_parquet(os.path.join(OV.STITCHED, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    assert len(d), 'no bars in the window'
    return OV.DA.minutes_frame(d)


def blind_windows(orig, B, A, forward_from):
    """row 494's VC.windows (the ten-minute outcome and ADR20) run on forward dates ONLY; every earlier date gets NaN. The dose never reads either column."""
    Bf = B[B.trade_date >= pd.Timestamp(forward_from)]
    if not len(Bf): return pd.DataFrame({'last10': pd.Series(dtype=float), 'adr': pd.Series(dtype=float)}, index=pd.DatetimeIndex([]))
    return orig(Bf, A)


def build_T(B, D, forward_from=FORWARD_FROM, nyse=None, iv=None):
    """row 494's build() with the outcome blinded before `forward_from`. The calendar runs 45 days past the last bar, so a part week is never a reset."""
    td = pd.to_datetime(B.trade_date); nyse = FC.nyse(td.min(), td.max()) if nyse is None else nyse; orig = VC.windows
    VC.windows = lambda Bx, A: blind_windows(orig, Bx, A, forward_from)
    try: return MF.build(B, 'NQ', nyse=nyse, D=D, iv=iv)
    finally: VC.windows = orig


def load_panel():
    D = P.load('NQ', freq='daily'); D = D.set_index('trade_date') if 'trade_date' in D.columns else D; D.index = pd.to_datetime(D.index); return D


def load_vxn():
    return pd.read_csv(IV_PATH, parse_dates=['trade_date']).set_index('trade_date').close.astype(float).sort_index()


def ten_min(B, day):
    """(entry, exit) = the open of the 15:50 bar and the close of the 15:59 bar of `day` (row 494's window, VC.windows)."""
    S = B[(B.trade_date == day) & (B.clock >= EXIT_BARS[0]) & (B.clock <= EXIT_BARS[1])]
    return float(S.open.iloc[0]), float(S.close.iloc[-1])


def complete(B, day):
    """The day's bars run past 16:01 (so the 15:59 bar is closed)."""
    c = B.loc[B.trade_date == day, 'clock']; return bool(len(c)) and int(c.max()) >= EXIT_MIN + 2


def eligible(T, B, iv_real, panel_last, forward_from=FORWARD_FROM):
    """The reset days to freeze tonight: from forward_from, bars complete, dose and typical size defined (armed), outcome window present, the volatility file holds the REAL close of the session
    before the day (an earlier gap is already ffilled into the chain and can never be filled later), and the panel (roll-day returns) reaches the day. Returns (days, trades frame, reasons of the days left for a later night)."""
    rb = T.index[T.reset]; days, rows, why = [], [], {'unarmed': 0, 'incomplete': 0, 'vxn_stale': 0, 'panel_stale': 0, 'no_outcome': 0}
    for t in rb:
        if t < pd.Timestamp(forward_from): continue
        i = T.index.get_loc(t); pv = T.index[i - 1] if i else None
        if not (np.isfinite(T.w.loc[t]) and np.isfinite(T.cut.loc[t])): why['unarmed'] += 1; continue
        if not complete(B, t): why['incomplete'] += 1; continue
        if pv is None or pv not in iv_real.index: why['vxn_stale'] += 1; continue
        if panel_last < t: why['panel_stale'] += 1; continue
        if not np.isfinite(T.last10.loc[t]): why['no_outcome'] += 1; continue
        days.append(t); s = int(T.side.loc[t])
        if s != 0: o, c = ten_min(B, t); rows.append((t, s, ENTRY_MIN, o, EXIT_MIN, c, 'clock', s * (c - o)))
    return days, pd.DataFrame(rows, columns=NF.LOG_COLS[1:9]), why


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=NF.LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess):
    """Counts only (blind): no points, no dollars, no exit reasons."""
    st = sess.get('_status', {}); done = os.path.exists(READ_PATH); due = (len(log) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, events=len(sess.get('NQ', [])), n=int(len(log)), long=int((log.side > 0).sum()), short=int((log.side < 0).sum()), unarmed_resets=st.get('unarmed'),
                skipped_data=st.get('skipped_data'), target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done), last_event=(sess.get('NQ') or [None])[-1], bars_through=st.get('bars_through'),
                vxn_through=st.get('vxn_through'), panel_through=st.get('panel_through'), rule_sha=rule_sha(), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=NF.COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.wvr.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); today = today_et(); B = load_bars(WARM_FROM, today); D = load_panel(); iv = load_vxn()
    T = build_T(B, D); days, TR, why = eligible(T, B, iv, D.index.max()); log, sess, ne, nt = NF.append_frozen(log, sess, 'NQ', TR, days, sha)
    sess['_status'] = dict(unarmed=why['unarmed'], skipped_data=int(why['incomplete'] + why['vxn_stale'] + why['panel_stale'] + why['no_outcome']), bars_through=str(pd.Timestamp(B.trade_date.max()).date()),
                           vxn_through=str(iv.index.max().date()), panel_through=str(D.index.max().date()))
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, sess); write_counts(blk)
    print(f'NQ: bars through {sess["_status"]["bars_through"]}, VXN through {sess["_status"]["vxn_through"]}, panel through {sess["_status"]["panel_through"]}; new reset events {ne}, new paper trades {nt}; left for a later night {why}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def side_word(s, armed):
    return 'unarmed (typical size not yet known)' if not armed else ('flat (dose under the typical size)' if s == 0 else ('long' if s > 0 else 'short') + f'@{ENTRY_MIN // 60:02d}:{ENTRY_MIN % 60:02d}')


def dry_stage(last_n=5):
    """Nothing stored; no price, exit or result printed; the outcome is never computed for these dates (blind_windows)."""
    iv = load_vxn(); D = load_panel(); print(f'VXN file through {iv.index.max().date()}; panel through {D.index.max().date()}')
    B = load_bars(WARM_FROM, pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)); T = build_T(B, D); r = T[T.reset]
    print(f'(1) warm-up window {WARM_FROM}..{B.trade_date.max().date()}: {len(T)} sessions, resets {len(r)}, with a nowcast volatility {int(np.isfinite(r.ivhat).sum())}, with a dose {int(np.isfinite(r.G).sum())}, '
          f'typical size known on {int(np.isfinite(r.cut).sum())}; the size needs {MF.MED_MIN} resets with a dose, the beta {MF.BETA_MIN} sessions')
    for t in r.index[-last_n:]: print(f'   {t.date()}: {side_word(int(r.side.loc[t]), bool(np.isfinite(r.w.loc[t])))}')
    Be = load_bars(PARITY_FROM, EXPLORE_HI, warm_from=PARITY_FROM, hi=EXPLORE_HI); Te = build_T(Be, load_panel(), forward_from='2099-01-01'); R = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'merqube_friday_reset', 'days_NQ.parquet'))
    tail = Te.index[Te.reset & np.isfinite(Te.w)][-8:]; same = int((Te.side.loc[tail].to_numpy() == R.side.reindex(tail).to_numpy()).sum()); gd = float(np.nanmax(np.abs(Te.G.loc[tail].to_numpy() - R.G.reindex(tail).to_numpy())))
    print(f'(2) parity with row 494 on its last {len(tail)} explore resets ({tail[0].date()}..{tail[-1].date()}): sides equal {same} of {len(tail)}, max |dose difference| {gd:.2e}')
    for t in tail[-last_n:]: print(f'   {t.date()}: {side_word(int(Te.side.loc[t]), True)}')


def read_stats(pts, usd_pt=MF.USD_PT, cost=MF.COST):
    x = np.asarray(pts, float)[:READ_N] * usd_pt - cost; n = len(x)
    if not n: return dict(n=0, mean_usd=None, verdict='CONTINUE')
    return dict(n=n, mean_usd=float(x.mean()), total_usd=float(x.sum()), win=float((x > 0).mean()), verdict='NEGATIVE' if x.mean() < NEG_USD else 'CONTINUE')


def read_stage():
    if os.path.exists(READ_PATH): sys.exit(f'refused: the one read is already done ({READ_PATH})')
    log, sess = read_store(); blk = counts_block(log, sess)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n']} NQ paper trades so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, weekly reset trade rule: the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0], prereg=PREREG, claimSlug=CLAIM,
              ref=f'{FAMILY}_read', label=f'The one forward read of the weekly vol-target reset trade rule on paper: dollars a trade on one MNQ after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    nq = log.sort_values(['day']); res = read_stats(nq.pts.to_numpy(float)); res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(nq)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log, sess))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    B, nyse, D, iv = MF.synthetic(); fwd = '2020-09-01'; T = build_T(B, D.copy(), fwd, nyse=nyse, iv=iv); Tr = MF.build(B, 'NQ', nyse=nyse, D=D.copy(), iv=iv); pre, post = T.index < pd.Timestamp(fwd), T.index >= pd.Timestamp(fwd)
    chk('the outcome is NaN before the forward date and defined from it', T.last10[pre].isna().all() and T.last10[post].notna().sum() > 50 and Tr.last10[pre].notna().sum() > 50)
    chk('blinding changes nothing in the dose, size or side (same as row 494 build)', np.allclose(T.G.to_numpy(float), Tr.G.to_numpy(float), equal_nan=True, atol=1e-12) and np.array_equal(T.side.to_numpy(), Tr.side.to_numpy()) and np.allclose(T.cut.to_numpy(float), Tr.cut.to_numpy(float), equal_nan=True))
    ivr, pl = iv, D.index.max(); days, TR, why = eligible(T, B, ivr, pl, fwd); rs = set(T.index[T.reset & post])
    chk('events are reset days from the forward date only, all armed', len(days) > 20 and set(days) <= rs and all(np.isfinite(T.w.loc[d]) for d in days) and min(days) >= pd.Timestamp(fwd))
    sd = {d: int(T.side.loc[d]) for d in days}; chk('a trade only where the dose is of typical size, with the dose side', set(TR.day) == {d for d, s in sd.items() if s != 0} and all(int(r.side) == sd[r.day] for r in TR.itertuples()) and len(TR) > 5)
    chk('paper points = side x the study ten-minute move x ADR20 (row 494 money())', all(abs(r.pts - r.side * T.last10.loc[r.day] * T.adr.loc[r.day]) < 1e-6 for r in TR.itertuples()))
    d0 = days[3]; i0 = T.index.get_loc(d0); d1, _t1, w1 = eligible(T, B, ivr.drop(T.index[i0 - 1]), pl, fwd); chk('a day whose previous-session VXN close is missing is left for a later night', d0 not in d1 and w1['vxn_stale'] >= 1 and len(d1) == len(days) - 1)
    d2, _t2, w2 = eligible(T, B, ivr, d0 - pd.Timedelta(days=1), fwd); chk('a panel that stops before the day leaves it (and the later ones) for a later night', d0 not in d2 and w2['panel_stale'] >= 1)
    Bt = B[~((B.trade_date == d0) & (B.clock > 961))]; Tt = build_T(Bt, D.copy(), fwd, nyse=nyse, iv=iv); d3, _t3, _w3 = eligible(Tt, Bt, ivr, pl, fwd); chk('a day whose bars stop before 16:01 is not frozen', d0 not in d3)
    log, sess, ns, nt = NF.append_frozen(pd.DataFrame(columns=NF.LOG_COLS), {}, 'NQ', TR, days, 'abc'); chk('every event is counted, trades only where a side was taken', ns == len(days) and nt == len(TR) and len(log) == len(TR))
    l2, s2, ns2, nt2 = NF.append_frozen(log, sess, 'NQ', TR.assign(pts=999.0), days, 'zzz'); chk('an event already logged is never rewritten', ns2 == 0 and nt2 == 0 and l2.pts.tolist() == log.pts.tolist())
    blk = counts_block(log, sess); chk('counts carry no outcome field', set(blk) <= COUNT_KEYS and blk['n'] == len(TR) and blk['long'] + blk['short'] == len(TR) and blk['events'] == len(days))
    for nm, f in (('an outcome field in the counts is refused', lambda: write_counts({'pts': 1}, path=os.devnull)),):
        try: f(); chk(nm, False)
        except AssertionError: chk(nm, True)
    for nm, f in (('a window before WARM_FROM is refused', lambda: load_bars('2026-06-01', '2026-12-01')), ('a window inside the sealed window is refused', lambda: load_bars('2026-01-05', '2026-03-01', warm_from='2025-01-01')),
                  ('a call past its own ceiling is refused', lambda: load_bars(PARITY_FROM, '2025-06-02', warm_from=PARITY_FROM, hi=EXPLORE_HI))):
        try: f(); chk(nm, False)
        except AssertionError: chk(nm, True)
    r = read_stats([10.0] * 40); chk('+10 points a trade: +17 dollars (2 per point less 3), CONTINUE', abs(r['mean_usd'] - 17.0) < 1e-9 and r['verdict'] == 'CONTINUE')
    r = read_stats([-40.0] * 40 + [1000.0] * 5); chk('only the first READ_N count; under the bar: NEGATIVE', r['n'] == READ_N and r['verdict'] == 'NEGATIVE')
    chk('the log columns are row 501\'s', list(log.columns) == NF.LOG_COLS)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = counts_block(log, sess); write_counts(b); print(json.dumps(b, indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
