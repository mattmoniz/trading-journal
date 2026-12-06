"""Row 339, the ONE look at the held-back year plus the months after it (FROZEN prereg docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md section 6;
family brk_underwater_flush_20261206). R1 exactly as look 978: one MNQ with an open, under-water break and run trade at its first pull fire.
Pull fires of the window are rebuilt OUTCOME-BLIND with the live detector's own batch script (scripts/vacuum_sim/history_10y_fires.py) on a folder
of links: the 10-year 500-contract bars before and after the held-back year, and for the held-back year the bars already built on 2026-11-03 under
an earlier approved look (scratch/volbars500_holdout_20261103). Reading those bars is part of this spend, so the spend is logged first.
Stages:
  selftest       synthetic only.
  check          cv-111: the spend's own code path end to end on explore rows (2024-09-03..2025-05-16): rebuilt fires == the saved fires, the fire
                 clock == the registered loader's, the break book == the saved book, R1 == look 978's rows; the two bar builders compared on dates
                 outside the held-back year. Records this script's hash.
  run --user-go  the spend: refused without the user's words, without a check of this exact script, or if a result exists.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/brk_underwater_sealed.py <stage>"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import brk_underwater_flush as BF  # noqa: E402
import guided_orderflow as GO  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402     load(root, a, b, held): the only path that may open the held-back year
import roster_priority as RP  # noqa: E402

FAMILY, PREREG = BF.FAMILY, RP.PREREG
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_underwater_sealed'); CHECK = os.path.join(OUT, 'check.json')
CACHE, HOLD = os.path.join(ROOT, 'scratch', 'volbars500_10y'), os.path.join(ROOT, 'scratch', 'volbars500_holdout_20261103')
SAVED_FIRES = os.path.join(ROOT, 'scratch', 'vacuum_10y', 'expansion_fires.parquet'); FIRE_SCRIPT = os.path.join(ROOT, 'scripts', 'vacuum_sim', 'history_10y_fires.py')
SEALED, HELD = ('2025-05-17', '2026-06-14'), ('2025-05-17', '2026-11-30')        # the end is pinned (cv-021); the forward log starts 2026-12-07
WARM_BARS, WARM_FIRES = '2025-01-02', '2025-03-03'                               # explore history: minute bars for the book's references, 500V bars for the detector's 24 prior files
CHECK_WIN, CHECK_BARS, CHECK_FIRES = ('2024-09-03', '2025-05-16'), '2024-05-01', '2024-06-17'
ALPHA = 0.05
# Roll-week sessions (Monday to Wednesday after the second Friday of March / June / September / December) inside the held-back year: the 10-year cache
# flags its own roll-week sessions as not live-comparable (another contract); the 2026-11-03 build has no flags, so the same sessions are left out by rule.
ROLL_SKIP = {'2025-06-16', '2025-06-17', '2025-06-18', '2025-09-15', '2025-09-16', '2025-09-17', '2025-12-15', '2025-12-16', '2025-12-17', '2026-03-16', '2026-03-17', '2026-03-18'}
TWIN_SEC, TWIN_MIN = 60.0, 0.85                                                  # the two bar builds must give the same pull fires: a twin within 60 s for at least 85%
OVERLAP = ('2026-06-15', '2026-10-19')                                           # dates both builds hold outside the held-back year


def file_hash():
    h = hashlib.sha256()
    for p in (os.path.abspath(__file__), BF.__file__, GO.__file__, RP.__file__):
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def link_bars(dst, spans):
    """A fresh folder of links to <date>.bars.tsv / .vap.tsv for each (source folder, first day, last day), plus a manifest: the 10-year cache's own
    rows, and live_comparable = True for held-back-year dates (their bars come from the 2026-11-03 build, which has no manifest)."""
    shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst); man = pd.read_csv(os.path.join(CACHE, 'manifest.csv')); rows = []
    for src, a, b in spans:
        for f in sorted(glob.glob(os.path.join(src, '*.bars.tsv'))):
            d = os.path.basename(f)[:10]
            if a <= d <= b:
                for ext in ('.bars.tsv', '.vap.tsv'):
                    if os.path.exists(os.path.join(src, d + ext)):
                        os.symlink(os.path.join(src, d + ext), os.path.join(dst, d + ext))
                rows.append(dict(date=d, live_comparable=bool(man.live_comparable[man.date == d].iloc[0]) if (man.date == d).any() else d not in ROLL_SKIP))
    pd.DataFrame(rows).to_csv(os.path.join(dst, 'manifest.csv'), index=False)
    return len(rows)


def build_fires(bars_dir, out_dir, to):
    shutil.rmtree(out_dir, ignore_errors=True); os.makedirs(out_dir)
    r = subprocess.run([sys.executable, '-W', 'ignore', FIRE_SCRIPT, '--bars-dir', bars_dir, '--to', to, '--out-dir', out_dir], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('fire rebuild failed: ' + (r.stderr or r.stdout)[-600:])
    X = pd.read_parquet(os.path.join(out_dir, 'expansion_fires.parquet')); X['date'] = X['date'].astype(str)
    return X[X.taken.astype(bool) & X.live_comparable.astype(bool)].reset_index(drop=True)


def fire_ns(X):
    """Fire time = the session's 18:00 ET open (the evening before the trade date) + the signal bar's end second."""
    op = (pd.to_datetime(X['date']) - pd.Timedelta(days=1) + pd.Timedelta(hours=18)).dt.tz_localize('America/New_York').dt.tz_convert('UTC')
    return op.dt.tz_localize(None).dt.as_unit('ns').astype('int64').to_numpy() + np.round(X.bar_end_sec.to_numpy(float) * 1e9).astype(np.int64)


def entry_bars(B, f):
    ns, clock = B.ns.to_numpy(), B.clock.to_numpy(); ei = np.searchsorted(ns, f, 'left'); ok = ei < len(ns); ei = np.where(ok, ei, 0)
    ok &= (ns[ei] - f < 2 * RP.NS) & (clock[ei] >= GO.CLOCK_LO) & (clock[ei] <= GO.CLOCK_HI)
    return np.unique(ei[ok])


def book(B, lo, hi):
    """Row 325's counted break trades (the same functions as the saved book) for completed sessions in [lo, hi], as roster_priority trades."""
    _, Z, _, _, _ = OYC.book(B); td = pd.to_datetime(Z.trade_date); done = pd.DatetimeIndex(pd.to_datetime(B.loc[B.clock == 960, 'trade_date'].unique()))
    Z = Z[(td >= lo) & (td <= hi) & td.isin(done) & np.isfinite(Z.gross.to_numpy(float))].reset_index(drop=True)
    T, parity = RP.br_trades(B, book=Z); assert parity >= 0.99, parity
    return T.reset_index(drop=True), Z


def r1_entries(B, T, X):
    return r1_from(B, T, entry_bars(B, fire_ns(X)))


def r1_from(B, T, fire_ei):
    """R1 with the tie rule written out (prereg section 6, amendment 2): one entry a fire minute and side; when two break trades of that side are open
    and under water at the same fire, the entry belongs to the one entered FIRST (look 978 left this to row order: 4 of 137 entries in the check window)."""
    A = BF.minutes(B, T, fire_ei); U = A[(A.mark < 0) & A.fire]
    R = U.sort_values('j', kind='mergesort').groupby('tid').head(1)
    R = R.assign(t_in=T.t_in.reindex(R.tid).to_numpy()).sort_values(['j', 'side', 't_in'], kind='mergesort').drop_duplicates(['j', 'side']).reset_index(drop=True)
    R['ns'] = B.ns.to_numpy()[R.j.to_numpy()]
    return R


def one(R, col):
    v = R[col].dropna(); d = v.groupby(R.loc[v.index].day).sum()
    many = len(d) >= 20                                                          # the kit's block bootstrap needs a real sample
    lo, hi = RP.VAL.block_ci(d.to_numpy(), 0.90) if many else (float('nan'), float('nan')); k = len(d) / max(1, len(v))
    return dict(entries=int(len(v)), sessions=int(len(d)), usd=RP.usd(float(v.mean())), win=float((v > 0).mean()), p=RP.VAL.stationary_boot_p(d.to_numpy()) if many else float('nan'),
                ci90=[RP.usd(lo) * k, RP.usd(hi) * k], usd_spread=RP.usd(float(v.std())), usd_total=RP.usd(float(v.sum())))


def evaluate(R):
    res = dict(primary_to_exit=one(R, 'zexit'), thirty_minutes=one(R, 'z30'))
    for name, m in (('held_back_year', R.day <= SEALED[1]), ('months_after', R.day > SEALED[1])):
        res[name] = dict(to_exit=one(R[m], 'zexit'), thirty_minutes=one(R[m], 'z30')) if int(m.sum()) >= 10 else dict(entries=int(m.sum()))
    res['PASS'] = bool(res['primary_to_exit']['usd'] > 0 and res['primary_to_exit']['p'] < ALPHA and res['thirty_minutes']['usd'] > 0)
    return res


def show(res):
    for name in ('primary_to_exit', 'thirty_minutes'):
        r = res[name]; print(f"  {name:16s} entries {r['entries']:4d} sess {r['sessions']:4d} | $ an entry {r['usd']:+8.2f} | win {r['win']:.1%} | p {r['p']:.4f} | 90% [{r['ci90'][0]:+.1f}, {r['ci90'][1]:+.1f}] | spread {r['usd_spread']:.0f} | total {r['usd_total']:+.0f}")
    for name in ('held_back_year', 'months_after'):
        r = res[name]
        if 'to_exit' in r:
            print(f"  {name:16s} entries {r['to_exit']['entries']:4d} | to exit {r['to_exit']['usd']:+8.2f} | 30 minutes {r['thirty_minutes']['usd']:+8.2f}")
    print('  PASS (to exit above zero at p under 0.05, and the 30-minute mean above zero):', res['PASS'])


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def builders_agree():
    """The 2026-11-03 build against the 10-year cache on the dates both hold OUTSIDE the held-back year: the pull fires each gives (outcome-free).
    Returns (cache fires, fires of the other build, cache fires with a twin of the same track and side within TWIN_SEC on the same date)."""
    out = {}
    for name, src in (('cache', CACHE), ('other', HOLD)):
        link_bars(os.path.join(OUT, 'bars_twin_' + name), [(src, OVERLAP[0], OVERLAP[1])]); out[name] = build_fires(os.path.join(OUT, 'bars_twin_' + name), os.path.join(OUT, 'fires_twin_' + name), OVERLAP[1])
    a, b = out['cache'], out['other']; twins = 0
    for (d, tr, sd), g in a.groupby(['date', 'track', 'dir']):
        h = b[(b.date == d) & (b.track == tr) & (b['dir'] == sd)].bar_end_sec.to_numpy(float)
        twins += int(sum(len(h) > 0 and np.abs(h - t).min() <= TWIN_SEC for t in g.bar_end_sec.to_numpy(float)))
    return len(a), len(b), twins


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ (explore history already read by look 978; end-to-end check of the held-back-year code path)', kind='EXPLORE', tests=0,
                                              label='Row 339 check (cv-111): the held-back-year code path end to end on explore rows, equality with look 978', script='scripts/edge_plan/brk_underwater_sealed.py',
                                              prereg=PREREG, claimSlug=FAMILY, ref='brk_underwater_flush_20261206_sealed_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    na, nb, tw = builders_agree(); print(f'the two bar builds on {OVERLAP[0]}..{OVERLAP[1]}: pull fires {na} (cache) / {nb} (the 2026-11-03 build), cache fires with a twin within {TWIN_SEC:.0f} s: {tw} ({tw / max(1, na):.1%})')
    assert na >= 200 and tw / na >= TWIN_MIN and abs(nb - na) / na <= 0.10, 'the two bar builds give different pull fires'
    n_files = link_bars(os.path.join(OUT, 'bars_check'), [(CACHE, CHECK_FIRES, CHECK_WIN[1])]); X = build_fires(os.path.join(OUT, 'bars_check'), os.path.join(OUT, 'fires_check'), CHECK_WIN[1])
    X = X[(X.date >= CHECK_WIN[0]) & (X.date <= CHECK_WIN[1])].reset_index(drop=True)
    sv = pd.read_parquet(SAVED_FIRES); sv['date'] = sv['date'].astype(str); sv = sv[sv.taken.astype(bool) & sv.live_comparable.astype(bool) & (sv.date >= CHECK_WIN[0]) & (sv.date <= CHECK_WIN[1])]
    key = lambda d: set(zip(d.date, d.track.astype(str), d.bar_idx.astype(int), d['dir'].astype(int)))       # noqa: E731
    print(f'bar files linked {n_files} | rebuilt pull fires {len(X)}, saved {len(sv)}, the same set: {key(X) == key(sv)}'); assert key(X) == key(sv), 'rebuilt fires differ from the saved fires'
    B = S.load('NQ', CHECK_BARS, CHECK_WIN[1], held=False); mine = set(B.ns.to_numpy()[entry_bars(B, fire_ns(X))].tolist())
    F0 = GO.fires(); f = F0.f_ns[F0.kind == 'PULL'].to_numpy(); f = f[(f >= B.ns[B.trade_date >= CHECK_WIN[0]].min()) & (f <= B.ns.max())]
    ref = set(B.ns.to_numpy()[entry_bars(B, f)].tolist()); day0 = int(B.ns[B.trade_date >= CHECK_WIN[0]].min()); mine = {x for x in mine if x >= day0}; ref = {x for x in ref if x >= day0}
    print(f'pull entry bars: mine {len(mine)}, the registered loader {len(ref)}, the same set: {mine == ref}'); assert mine == ref, 'fire clock differs from the registered loader'
    T, Z = book(B, *CHECK_WIN); sb = pd.read_parquet(RP.BR_BOOK); sb = sb[(sb.trade_date >= CHECK_WIN[0]) & (sb.trade_date <= CHECK_WIN[1])]
    M = sb.merge(Z, on=['trade_date', 'cell'], suffixes=('_s', '_w'), how='outer', indicator=True)
    ok = bool((M._merge == 'both').all() and np.allclose(M.entry_s, M.entry_w) and np.allclose(M.gross_s, M.gross_w) and (M.side_s == M.side_w).all())
    print(f'break trades {len(Z)}, saved {len(sb)}, every trade equal: {ok}'); assert ok, 'the break book differs from the saved book'
    R = r1_entries(B, T, X); sr = pd.read_parquet(os.path.join(BF.OUT, 'r1.parquet')); sr = sr[(sr.day >= CHECK_WIN[0]) & (sr.day <= CHECK_WIN[1])]
    M = sr.merge(R, on=['day', 'clock', 'side'], suffixes=('_s', '_w'), how='outer', indicator=True)
    ties = int((~np.isclose(M.zexit_s, M.zexit_w, atol=1e-9)).sum()) if (M._merge == 'both').all() else -1
    ok = bool((M._merge == 'both').all() and np.allclose(M.z30_s, M.z30_w, atol=1e-9, equal_nan=True) and 0 <= ties <= 0.05 * len(M))
    print(f'R1 entries {len(R)}, look 978 has {len(sr)} in the window: the same minutes and sides, 30-minute results equal, {ties} entries follow another trade under the tie rule: {ok}'); assert ok, 'R1 differs from look 978'
    Bf = RP.bars(); Tf, _ = RP.book(Bf); Tf = Tf[Tf.type.isin(['BR_ON', 'BR_IB']) & (Tf.day >= BF.FROM)].reset_index(drop=True); Rf = r1_from(Bf, Tf, BF.pull_entry_bars(Bf)); del Bf
    print(f"look 978's R1 on its whole window under the written tie rule: entries {len(Rf)}, to exit ${RP.usd(float(Rf.zexit.mean())):+.2f} (was +46.84), 30 minutes ${RP.usd(float(Rf.z30.mean())):+.2f} (was +20.77)")
    res = evaluate(R.assign(day=R.day)); show(res)
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=len(R)), open(CHECK, 'w'))
    print('check PASSED on explore rows (the numbers above are explore history already read, not the held-back data); script hash recorded')


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'sealed_result.json'); mk = os.path.join(OUT, 'look_sealed.txt')
    if os.path.exists(rp):
        sys.exit('refused: the held-back data was already opened for this rule (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)             # spent, crashed before a result was saved: no second look
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'R1 of look 978, frozen', 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} NQ: 500V bars (pull fires rebuilt outcome-blind) and 1-min bars', kind='SEALED', tests=1,
                          label='Row 339: R1 (one MNQ with an open, under-water break and run trade at its first pull fire, held to the trade\'s exit) on the held-back year, frozen rule of look 978',
                          script='scripts/edge_plan/brk_underwater_sealed.py', prereg=PREREG, claimSlug=FAMILY, ref='brk_underwater_flush_20261206_sealed', notes=notes))
        b = log_look(dict(family=FAMILY, dataWindow=f'2026-06-15..{HELD[1]} NQ 500V and 1-min bars (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 339: the same look, the months after the sealed year (read together with it, one result)',
                          script='scripts/edge_plan/brk_underwater_sealed.py', prereg=PREREG, claimSlug=FAMILY, ref='brk_underwater_flush_20261206_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    n_files = link_bars(os.path.join(OUT, 'bars_held'), [(CACHE, WARM_FIRES, '2025-05-16'), (HOLD, SEALED[0], SEALED[1]), (CACHE, '2026-06-15', HELD[1])])
    X = build_fires(os.path.join(OUT, 'bars_held'), os.path.join(OUT, 'fires_held'), HELD[1]); X = X[(X.date >= HELD[0]) & (X.date <= HELD[1])].reset_index(drop=True)
    B = S.load('NQ', WARM_BARS, HELD[1], held=True); T, _ = book(B, *HELD); R = r1_entries(B, T, X)
    print(f'bar files linked {n_files} | pull fires in the window {len(X)} on {X.date.nunique()} sessions | break trades {len(T)} | R1 entries {len(R)}')
    res = evaluate(R); res.update(user_go=user_go, code_sha256=file_hash(), window=HELD, pull_fires=int(len(X)), fire_sessions=int(X.date.nunique()), break_trades=int(len(T)))
    json.dump(res, open(rp, 'w'), indent=1, default=str); R.to_parquet(os.path.join(OUT, 'r1_held.parquet')); show(res)


def selftest():
    X = pd.DataFrame(dict(date=['2024-07-08', '2024-12-02'], bar_end_sec=[55800.0, 55800.5]))       # 55,800 s after 18:00 ET = 09:30 ET, in summer and in winter time
    t = pd.to_datetime(fire_ns(X), utc=True).tz_convert('America/New_York'); res = []
    res.append(('fire clock: 18:00 ET the evening before + the bar end second', [(x.hour, x.minute) for x in t] == [(9, 30), (9, 30)] and str(t[0].date()) == '2024-07-08'))
    rng = np.random.default_rng(3); days = list(pd.bdate_range('2025-06-02', periods=40)) + list(pd.bdate_range('2026-07-01', periods=30))
    R = pd.DataFrame(dict(day=days, zexit=rng.normal(0.02, 0.01, 70), z30=rng.normal(0.01, 0.01, 70)))
    out = evaluate(R); res.append(('the two parts are split at the end of the held-back year', out['held_back_year']['to_exit']['entries'] == 40 and out['months_after']['to_exit']['entries'] == 30))
    res.append(('a clearly positive sample passes the frozen bar', out['PASS'] is True and out['primary_to_exit']['p'] < 0.01))
    for name, ok in res:
        print('ok  ' if ok else 'FAIL', name)
    sys.exit(0 if all(ok for _, ok in res) else 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()


if __name__ == '__main__':
    main()
