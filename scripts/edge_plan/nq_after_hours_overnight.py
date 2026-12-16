#!/usr/bin/env python3
"""NQ after an after-hours news reaction, held 18:05 -> 09:25 next morning (register row 546, prereg docs/NQ_AFTER_HOURS_OVERNIGHT_PREREG_20261214.md).
Event days, loading, spec, stat, context flags and season are row 534's own functions (after_hours_reaction; hr-022).
r = close(16:58 bar) - close(15:59 bar) on D; trade sign(side x r) from the OPEN of the 18:05 bar on D to the CLOSE of the 09:24 bar of the same session.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_after_hours_overnight.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import after_hours_reaction as AH  # noqa: E402

FAMILY = CLAIM = 'nq_after_hours_overnight_20261214'
PREREG, SCRIPT = 'docs/NQ_AFTER_HOURS_OVERNIGHT_PREREG_20261214.md', 'scripts/edge_plan/nq_after_hours_overnight.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_after_hours_overnight')
PICK_END, CHECK_START, ALPHA, SEED, N_PLACEBO = AH.PICK_END, AH.CHECK_START, 0.10, 7, 2000
SIG0, SIG1, ENTRY, EXIT = (15, 59), (16, 58), (18, 5), (9, 24)   # bar START times; exit bar is on the next calendar day of the session
at = AH.at


def sstat(x):
    """AH.stat for beside cells; a cell under 10 trades gets n and mean only (the block bootstrap fails on tiny cells)."""
    x = np.asarray(x, float); return AH.stat(x) if len(x) >= 10 else dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None)


def table(d, days, usd, cost, side_mode='with', exit_hm=EXIT):
    """One row per event day: reaction, entry open (18:05 bar, day D), exit close (exit_hm bar on the session's own date), ok flag, reason."""
    days = pd.DatetimeIndex(days); t0, t1, te = at(days, SIG0), at(days, SIG1), at(days, ENTRY)
    sess = pd.DatetimeIndex(pd.to_datetime(d['trade_date'].reindex(te).to_numpy()))       # session the entry bar belongs to
    tx = at(sess.fillna(days[0]), exit_hm)                                                # exit clock (03:00 / 09:24 / 09:59) on the session's own calendar day
    c0, c1 = d['close'].reindex(t0).to_numpy(float), d['close'].reindex(t1).to_numpy(float)
    eo, xc = d['open'].reindex(te).to_numpy(float), d['close'].reindex(tx).to_numpy(float)
    ke, kx = d['contract'].reindex(te).astype(object).to_numpy(), d['contract'].reindex(tx).astype(object).to_numpy()
    k0 = d['contract'].reindex(t1).astype(object).to_numpy(); sx = d['trade_date'].reindex(tx).to_numpy()
    T = pd.DataFrame(dict(day=days, move=c1 - c0, entry=eo, exit=xc))
    miss = np.isnan(c0) | np.isnan(c1) | np.isnan(eo) | np.isnan(xc) | sess.isna()
    chg = ~miss & ((k0 != ke) | (ke != kx) | (pd.to_datetime(sx) != sess))
    zero = ~miss & ~chg & (T.move.to_numpy() == 0)
    T['reason'] = np.where(miss, 'missing_bar', np.where(chg, 'contract_or_session_change', np.where(zero, 'zero_move', ''))); T['ok'] = T.reason == ''
    T['side'] = np.sign(T.move) if side_mode == 'with' else -np.sign(T.move)
    T['pts'] = T.exit - T.entry; T['gross'] = T.side * T.pts * usd; T['net'] = T.gross - cost; return T


def counts():
    os.makedirs(OUT, exist_ok=True); usd, cost = AH.spec(); d = AH.load(); ws = AH.window_stats(d); E = AH.events(ws); ev = E[E.event].index
    T = table(d, ev, usd, cost); F = T[T.ok]; pk, ck = F[F.day <= PICK_END], F[F.day >= CHECK_START]; sd = float((ck.pts * usd).std(ddof=1))
    res = dict(events=int(len(ev)), tradeable=int(len(F)), dropped={k: int(v) for k, v in T[~T.ok].reason.value_counts().items()},
               per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()}, pick_n=int(len(pk)), check_n=int(len(ck)),
               usd_per_point=usd, cost_usd=cost, check_sd_usd_unsigned=round(sd, 2), check_finds_80pct_usd=round(2.12 * sd / np.sqrt(len(ck)), 2),
               weekday={int(k): int(v) for k, v in F.day.dt.dayofweek.value_counts().sort_index().items()})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow='2016-09-12..2025-05-16 NQ stitched 1-min (pick ..2021-12 described; check 2022-01..2025-05-16 counted)',
                            label="Row 546: NQ after a big 16:00-16:14 after-hours reaction, 1 MNQ 18:05 -> 09:24 close with / against the 16:00-16:58 move; side picked 2016-21, 1 counted test 2022-25"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    usd, cost = AH.spec(); d = AH.load(); ws = AH.window_stats(d); E = AH.events(ws); ev = E[E.event].index
    W = table(d, ev, usd, cost, 'with'); W = W[W.ok]; A = table(d, ev, usd, cost, 'against'); A = A[A.ok]
    pw, pa = W[W.day <= PICK_END].net.mean(), A[A.day <= PICK_END].net.mean(); side = 'with' if pw > pa else 'against'
    S = W if side == 'with' else A; ck = S[S.day >= CHECK_START].copy(); c = AH.stat(ck.net); ok = c.get('p_one', 1) <= ALPHA and c['mean'] > 0
    rng = np.random.default_rng(SEED); draws = np.array([(rng.choice([-1.0, 1.0], len(ck)) * ck.pts.to_numpy(float) * usd - cost).mean() for _ in range(N_PLACEBO)])
    nonev = E[~E.event & E.thr.notna()].index; NW = table(d, nonev, usd, cost, side); NW = NW[NW.ok]
    ex = {nm: (lambda X: AH.stat(X[X.ok & (X.day >= CHECK_START)].net))(table(d, ev, usd, cost, side, hm)) for nm, hm in (('exit_0300', (3, 0)), ('exit_0959', (9, 59)))}
    am = (ck.move.abs() * 1.0); half = am > am.median(); cf = AH.context_flags(ws, ck.day); sea = AH.season(ck.day)
    res = dict(look=int(open(mk).read().strip()), picked_side=side, pick=dict(with_net=float(pw), against_net=float(pa), stat=AH.stat(S[S.day <= PICK_END].net)),
               COUNTED_CHECK=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(check_gross=AH.stat(ck.gross), placebo_share_at_or_above=float((draws >= ck.net.mean()).mean()), other_exits_check=ex,
                           non_event_same_side_check=AH.stat(NW[NW.day >= CHECK_START].net), reaction_halves=dict(big=sstat(ck.net[half]), small=sstat(ck.net[~half])),
                           by_year={int(y): dict(n=int(len(g)), mean_net=round(float(g.net.mean()), 2)) for y, g in S.groupby(S.day.dt.year)},
                           season=dict(reporting=sstat(ck.net[sea == 1]), other=sstat(ck.net[sea == 0])),
                           context_check_described={k: {nm: sstat(ck.net[f == v]) for nm, v in (('high', 1.0), ('low', 0.0))} for k, f in cf.items()}))
    ck.to_parquet(os.path.join(OUT, 'check_days.parquet')); open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []
    def chk(nm, cnd): ok.append(bool(cnd)); print(('PASS ' if cnd else 'FAIL ') + nm)
    D = pd.Timestamp('2023-01-24'); nxt = pd.Timestamp('2023-01-25')   # a Tuesday event; session of the 18:05 bar = Wednesday
    idx = pd.date_range(at([D], (15, 0))[0], at([nxt], (10, 30))[0], freq='min'); n = len(idx)
    et = idx.tz_convert(AH.TZ); td = np.where((et.hour >= 18) | (et.normalize().tz_localize(None) == nxt), nxt, D)
    d = pd.DataFrame(dict(open=np.arange(n, dtype=float), high=np.arange(n) + 0.5, low=np.arange(n) - 0.5, close=np.arange(n) + 0.25, volume=1.0,
                          trade_date=pd.to_datetime(td), contract='NQH3'), index=idx)
    gap = (et.hour == 17); d = d[~gap]
    T = table(d, [D], 2.0, 2.0).iloc[0]; pos = lambda h, m, day: int(np.where(idx == at([day], (h, m))[0])[0][0])   # noqa: E731
    chk('reaction = close(16:58) - close(15:59) on D', T.move == (pos(16, 58, D) + 0.25) - (pos(15, 59, D) + 0.25))
    chk('entry = OPEN of the 18:05 bar on D', T.entry == pos(18, 5, D))
    chk('exit = CLOSE of the 09:24 bar on the next morning', T.exit == pos(9, 24, nxt) + 0.25)
    chk('row ok, side with = +1 on a rising series', T.ok and T.side == 1)
    chk('net = side x pts x 2 - 2', abs(T.net - (T.pts * 2 - 2)) < 1e-9)
    X = table(d, [D], 2.0, 2.0, exit_hm=(3, 0)).iloc[0]; chk('exit 03:00 on the next morning', X.exit == pos(3, 0, nxt) + 0.25)
    d2 = d.copy(); d2.loc[d2.index >= at([nxt], (0, 0))[0], 'contract'] = 'NQM3'; chk('contract change dropped', not table(d2, [D], 2.0, 2.0).iloc[0].ok)
    F = pd.Timestamp('2023-01-27'); chk('Friday event with no 18:05 bar dropped', not table(d, [F], 2.0, 2.0).iloc[0].ok)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
