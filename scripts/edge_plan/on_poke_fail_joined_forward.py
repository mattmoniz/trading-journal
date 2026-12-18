#!/usr/bin/env python3
"""Register row 669: FORWARD paper log (no orders) of the overnight high / low poke-and-fail when ES pokes too (row 666's 'joined' arm), with the
deep-poke rule of row 668 (depth >= 0.0965 ADR20) as the PRIMARY line. Prereg docs/ON_POKE_FAIL_JOINED_FORWARD_PREREG_20261217.md.
The user 12-17 chose this over spending the 2010-2016 look ('Go ahead and make a paper log'): 2022-2024 were flat in explore, so the live question is 'does it work NOW'.
Events: the same real code as rows 666-668 (failed_breaks find / refusals / context / score; hr-022); only the bar loader differs (the windows after the held-back year).
Stages (each its own command):
  parity   the loaders here equal screen_lib's on an explore window (frames and events): outcome-free.
  dry      wiring on completed sessions 2026-11-02..2026-12-16: counts only.
  log      nightly: completed sessions from FWD_START -> events.parquet; BLIND counts -> public/forward_shadow_counts.json key onPokeFailJoinedPaper.
  read     the ONE read at READ_N primary trades or READ_BY; logs a FORWARD look first.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_poke_fail_joined_forward.py <stage>"""
import datetime, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402
L, V, GS = FB.L, FB.V, FB.GS
ROOT = V.ROOT
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'on_poke_fail_joined_forward'); COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
KEY = 'onPokeFailJoinedPaper'
CUT = 0.0965                                    # row 668's frozen deep cut (ADR20), unchanged
FWD_START, HIST_FROM, READ_N, READ_BY = '2026-12-18', '2026-09-01', 40, '2027-12-17'
DRY = ('2026-11-02', '2026-12-16')
PREREG, FAMILY, ROW = 'docs/ON_POKE_FAIL_JOINED_FORWARD_PREREG_20261217.md', 'on_poke_fail_joined_forward_20261217', 669
BLIND = {'gross', 'usd', 'pnl', 'mean', 'pnl_why', 'R'}


def _window_ok(a, b):
    s0, s1 = (pd.Timestamp(x) for x in V.SEALED)
    assert pd.Timestamp(b) < s0 or pd.Timestamp(a) > s1, 'refused: the window touches the held-back year'


def load(root, a, b):
    """screen_lib.load's frame for any window outside the held-back year (screen_lib itself stops at 2025-05-16)."""
    _window_ok(a, b); a, b = pd.Timestamp(a), pd.Timestamp(b)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date)); B = L.frame(d, root)
    return B[~B.trade_date.isin(thin)].reset_index(drop=True)


def volumes(root, a, b):
    """grind_shakeout.volumes without its 2025-05-16 cap (same columns, same ns)."""
    _window_ok(a, b); a, b = pd.Timestamp(a), pd.Timestamp(b)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['volume', 'bid_volume', 'ask_volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    return pd.DataFrame({'ns': GS._ns(d.index), 'vol': d.volume.to_numpy(float), 'bid': d.bid_volume.to_numpy(float), 'ask': d.ask_volume.to_numpy(float)})


def build(B, Vv, ES, first_day, scored=True):
    """Rows 666-668's events (same calls, same order) for COMPLETED sessions from first_day."""
    FB.WIN['S1'] = (570, 900)
    done = set(pd.to_datetime(B.loc[B.et == 959, 'trade_date'].unique()))               # bars stamped at their START: 15:59 present = the exit exists
    Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); R = FB.refs(B, Z, T)
    E = FB.find(Z, T, R, 'S1'); Ev = FB.context(Z, FB.refusals(E, R, ES, {}), R)
    Ev = Ev[(Ev.trade_date >= pd.Timestamp(first_day)) & Ev.trade_date.isin(done)].reset_index(drop=True)
    Ev['risk_adr'] = Ev.risk / Ev.adr; Ev['poke_depth_adr'] = (Ev.level - (Ev.stop + 1)) / Ev.adr
    Ev['primary'] = (Ev.arm == 'joined') & (Ev.poke_depth_adr >= CUT)
    if scored and len(Ev):
        Ev = FB.score(Z, Ev)
    return Ev


def window(a, b, first_day, scored=True):
    B = load('NQ', a, b); Vv = volumes('NQ', a, b); ES = load('ES', a, b)
    return build(B, Vv, ES, first_day, scored), pd.Timestamp(B.trade_date.max()).date().isoformat()


def counts(Ev, through):
    j = Ev[Ev.arm == 'joined'] if len(Ev) else Ev; p = Ev[Ev.primary] if len(Ev) else Ev
    n_p = int(len(p)); due = (n_p >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not os.path.exists(os.path.join(OUT, 'read.json'))
    return dict(prereg=PREREG, row=ROW, since=FWD_START, pokes=int(len(Ev)), joined=int(len(j)), primary=n_p, primary_long=int((p.f == 1).sum()) if n_p else 0,
                primary_short=int((p.f == -1).sum()) if n_p else 0, sessions=int(Ev.trade_date.nunique()) if len(Ev) else 0, target=READ_N, read_by=READ_BY, ready_for_read=bool(due),
                bars_through=through, updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block):
    assert not (set(block) & BLIND), 'refused: an outcome field in the blind counts'
    try: cur = json.load(open(COUNTS))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{COUNTS}.opf.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, COUNTS)   # cv-130: merge our key only


def parity():
    """Outcome-free: this file's loaders against screen_lib's on an explore window; the events (no score) must match too."""
    a, b = '2024-01-02', '2024-06-28'
    for root in ('NQ', 'ES'):
        x, y = load(root, a, b), L.load(root, a, b); same = x.shape == y.shape and bool((x.to_numpy() == y.to_numpy()).all()); print(root, 'frame equal:', same); assert same
    x, y = volumes('NQ', a, b), GS.volumes('NQ', a, b); assert x.equals(y); print('NQ volumes equal: True')
    E1, _ = window(a, b, a, scored=False)
    FB.WIN['S1'] = (570, 900); B = L.load('NQ', a, b); Z = GS.cash(B, GS.volumes('NQ', a, b)); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); R = FB.refs(B, Z, T)
    E2 = FB.context(Z, FB.refusals(FB.find(Z, T, R, 'S1'), R, L.load('ES', a, b), {}), R)
    E2 = E2[E2.trade_date.isin(set(pd.to_datetime(B.loc[B.et == 959, 'trade_date'].unique())))].reset_index(drop=True)
    ok = len(E1) == len(E2) and (E1.trade_date.to_numpy() == E2.trade_date.to_numpy()).all() and (E1.arm.to_numpy() == E2.arm.to_numpy()).all() and (E1.level.to_numpy() == E2.level.to_numpy()).all()
    print(f'events equal: {ok} ({len(E1)} pokes, {int((E1.arm == "joined").sum())} joined, {int(E1.primary.sum())} primary)'); assert ok


def dry():
    Ev, through = window(HIST_FROM, DRY[1], DRY[0], scored=False); assert 'gross' not in Ev.columns
    print('dry (no outcomes):', json.dumps({k: v for k, v in counts(Ev, through).items() if k not in ('prereg', 'updated')}))
    print('  sessions with a poke:', sorted({str(d.date()) for d in Ev.trade_date})[-10:])


def log():
    os.makedirs(OUT, exist_ok=True); today = pd.Timestamp(datetime.date.today())
    Ev, through = window(HIST_FROM, today, FWD_START)
    if len(Ev): Ev.to_parquet(os.path.join(OUT, 'events.parquet'))
    blk = counts(Ev, through); write_counts(blk); print('bars through', through, '| counts', json.dumps({k: blk[k] for k in ('pokes', 'joined', 'primary', 'sessions', 'ready_for_read')}))


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def read():
    rp = os.path.join(OUT, 'read.json'); Ev = pd.read_parquet(os.path.join(OUT, 'events.parquet'))
    if os.path.exists(rp): sys.exit('refused: the read was done (' + rp + ')')
    n = int(Ev.primary.sum())
    if n < READ_N and datetime.date.today().isoformat() < READ_BY: sys.exit(f'refused: {n} primary trades, the read is at {READ_N} or {READ_BY}')
    lid = log_look(dict(family=FAMILY, dataWindow=f'NQ+ES forward {FWD_START}..{Ev.trade_date.max().date()}', kind='FORWARD', tests=1, label='Row 669: the one forward read of the joined + deep poke-and-fail',
                        script='scripts/edge_plan/on_poke_fail_joined_forward.py', prereg=PREREG, claimSlug=FAMILY, ref=FAMILY + '_read', notes={'primary_n': n}))
    out = {'look': lid}
    for nm, X in (('primary_joined_deep', Ev[Ev.primary]), ('all_joined', Ev[Ev.arm == 'joined']), ('all_pokes', Ev)):
        usd = 2.0 * (X.gross.to_numpy(float) * X.adr.to_numpy(float) * L.TICK['NQ'] - GS.COST_PTS)          # gross is in ADR20 units, adr in ticks
        out[nm] = dict(n=int(len(X)), usd_trade=float(usd.mean()) if len(X) else None, se=float(usd.std(ddof=1) / np.sqrt(len(X))) if len(X) > 1 else None,
                       target=float((X.pnl_why == 'target').mean()) if len(X) else None)
    p = out['primary_joined_deep']; out['verdict'] = ('KEEP WATCHING' if p['usd_trade'] is not None and p['usd_trade'] > 0 else 'NEGATIVE: retire the deep cut') + (' (n < 20: not decisive, hr-008)' if p['n'] < 20 else '')
    json.dump(out, open(rp, 'w'), indent=1); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    stages = dict(parity=parity, dry=dry, log=log, read=read)
    if len(a) == 1 and a[0] in stages: stages[a[0]]()
    else: print(__doc__)
