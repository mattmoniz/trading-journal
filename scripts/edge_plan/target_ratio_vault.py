"""Register row 350: break and run with the target at 1.5 x D on every trade, the ONE look at 2010-2016
(docs/TARGET_RATIO_OLDER_YEARS_PREREG_20261206.md).

Stages: check (the same code on 2016-2025 must reproduce row 349's saved figures; cv-111) | vault --user-go '<words>' | recount
"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import older_years_checks as OYC  # noqa: E402       book(), one(), HALF
import globex_break_run as GBR  # noqa: E402
import target_extender as TE  # noqa: E402            last_same_contract()
import target_ratio_sweep as TR  # noqa: E402         walk(), plain_walk(), the saved result of row 349
import size_on_proven as SP  # noqa: E402             deepest()

FAMILY = CLAIM = 'target_ratio_older_years_20261206'; PREREG = 'docs/TARGET_RATIO_OLDER_YEARS_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/target_ratio_vault.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'target_ratio_vault'); SAVED = os.path.join(OYC.OUT, 'vault_trades_NQ.parquet'); REF = os.path.join(TR.OUT, 'result.json')
M, ALPHA, TICK, ADR_NOW, COST = 1.5, 0.05, 0.25, TR.ADR_NOW, TR.COST


def code_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def frame_book(stage):
    """Bars and the break book of the house function for one window (calib is cut to row 349's dates)."""
    B = V.frame('NQ', stage).sort_values('ns').reset_index(drop=True); Z = OYC.book(B)[1].copy(); Z['day'] = pd.to_datetime(Z.trade_date)
    if stage == 'calib':
        Z = Z[(Z.day >= TR.LO) & (Z.day <= TR.HI)]
    return B, Z.sort_values('ns').reset_index(drop=True)


def sweep(B, Z, ratios, through=False):
    """Every trade walked with row 349's walker at each ratio. through = a target counts only when traded one tick through (filled at the target)."""
    ns, o, h, l, c, k = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract')); a_ = np.searchsorted(ns, Z.ns.to_numpy()) + 1; e_ = np.searchsorted(ns, Z.end_ns.to_numpy())
    G = {m: np.zeros(len(Z)) for m in ratios}; C = {m: np.zeros(len(Z), int) for m in ratios}
    for n in range(len(Z)):
        a, side, entry, D, risk = int(a_[n]), int(Z.side[n]), float(Z.entry[n]), float(Z.dist[n]), float(Z.risk[n]); e = min(int(e_[n]), TE.last_same_contract(k, a, int(e_[n]) + 1))
        for m in ratios:
            tg = GBR.grid(entry + side * m * D, side == 1); px, cd = TR.walk(o, h, l, c, a, e, side, entry - side * risk, tg + (side * TICK if through else 0.0))
            G[m][n] = side * ((tg if (through and cd == 1) else px) - entry); C[m][n] = cd
    return G, C


def parity(G, Z):
    return float(np.isclose(G[1.0], Z.gross.to_numpy(float)).mean())


def stats(B, Z, G, C, stage):
    half = OYC.HALF[stage]; adr = Z.adr.to_numpy(float); days = Z.day.to_numpy(); d = (G[M] - G[1.0]) / adr; r = OYC.one(d, days, half); u = 2 * ADR_NOW * d
    cal = pd.DatetimeIndex(sorted(pd.to_datetime(pd.Series(B.trade_date.unique())))); cal = cal[(cal >= Z.day.min()) & (cal <= Z.day.max())]
    out = dict(stage=stage, n=int(len(Z)), half=half, diff=r, changed=int((d != 0).sum()), worst_diff=float(u.min()), best_diff=float(u.max()), verdict=verdict(r), books={})
    for m in (1.0, M):
        x = G[m] / adr - COST / ADR_NOW; b = OYC.one(x, days, half); day = pd.Series(2 * ADR_NOW * x, index=pd.to_datetime(days)).groupby(level=0).sum().reindex(cal).fillna(0.0).to_numpy()
        out['books'][f'{m:g}'] = dict(usd=b['usd'], ci90=b['ci90'], halves=b['halves'], win=b['win'], without_best20=b['without_best20'], by_year=b['by_year'],
                                      ends=[float((C[m] == 1).mean()), float((C[m] == -1).mean()), float((C[m] == 0).mean())], ratio=float(day.mean() / day.std() * np.sqrt(252)), deepest=SP.deepest(day), usd_session=float(day.mean()))
    return out


def verdict(r):
    ok = r['p_one'] < ALPHA and r['usd'] > 0 and r['halves'][0] > 0 and r['halves'][1] > 0
    return 'CONFIRMED' if ok else ('NOT SUPPORTED' if not r['usd'] > 0 else 'SAME DIRECTION, UNDER THE BAR')


def show(tag, R):
    d = R['diff']; print(f"{tag}: {R['n']} trades, target 1.5 x D minus 1 x D: {d['usd']:+.2f} a trade (90% {d['ci90'][0]:+.1f} to {d['ci90'][1]:+.1f}), p {d['p_one']:.4f}, halves {d['halves'][0]:+.1f} / {d['halves'][1]:+.1f} (split {R['half']}), "
                         f"years above zero {d['years_pos']} of {d['years']}, without the 20 largest {d['without_best20']:+.2f}, best 5 = {100 * d['top5_share']:.0f}% of the gain, trades changed {R['changed']}, worst {R['worst_diff']:+.0f}, se {d['se_usd']:.2f}")
    print('   by year (n, $):', d['by_year'])
    for k, b in R['books'].items():
        print(f"   book at {k} x D: {b['usd']:+.2f} a trade (90% {b['ci90'][0]:+.0f} to {b['ci90'][1]:+.0f}), halves {b['halves'][0]:+.0f} / {b['halves'][1]:+.0f}, ends target / stop / time {100 * b['ends'][0]:.0f}% / {100 * b['ends'][1]:.0f}% / {100 * b['ends'][2]:.0f}%, "
              f"win {100 * b['win']:.0f}%, without best 20 {b['without_best20']:+.1f}, reward per swing {b['ratio']:.2f}, deepest {b['deepest']:,.0f}")
    print('   VERDICT:', R['verdict'], flush=True)


def check():
    """The vault code path on 2016-2025 (already-read years): it must reproduce row 349's saved figures before the older years are opened."""
    os.makedirs(OUT, exist_ok=True); B, Z = frame_book('calib'); G, C = sweep(B, Z, (1.0, M)); par = parity(G, Z); R = stats(B, Z, G, C, 'calib'); show('2016-2025 (check)', R)
    ref = json.load(open(REF))['BR']; rd = ref['ratios']['1.5']['diff']; d = R['diff']; n_v = len(pd.read_parquet(SAVED, columns=['ns'])); se_v = d['se_usd'] * np.sqrt(R['n'] / n_v)
    tests = [('4,007 trades', R['n'] == ref['trades'] == 4007), ('1 x D equals the book on 100%', par == 1.0), ('difference equals row 349', abs(d['usd'] - rd['usd']) < 0.005),
             ('band equals row 349', abs(d['ci90'][0] - rd['ci90'][0]) < 0.3 and abs(d['ci90'][1] - rd['ci90'][1]) < 0.3), ('p equals row 349', abs(d['p_one'] - rd['p_one']) < 0.003),
             ('halves equal row 349', max(abs(a - b) for a, b in zip(d['halves'], rd['halves'])) < 0.01), ('book at 1.5 equals row 349', abs(R['books']['1.5']['usd'] - ref['ratios']['1.5']['usd']) < 0.005),
             ('book at 1 equals row 349', abs(R['books']['1']['usd'] - ref['ratios']['1']['usd']) < 0.005), ('end mix at 1.5 equals row 349', max(abs(a - b) for a, b in zip(R['books']['1.5']['ends'], ref['ends']['1.5'])) < 1e-9),
             ('deepest drawdown at 1.5 equals row 349', abs(R['books']['1.5']['deepest'] - ref['ratios']['1.5']['deepest']) < 0.5)]
    for name, ok in tests:
        print('PASS' if ok else 'FAIL', name)
    from statistics import NormalDist
    nd = NormalDist(); pw = {f: float(1 - nd.cdf(1.645 - f * rd['usd'] / se_v)) for f in (1.0, 0.5)}
    print(f"older years: {n_v} trades on file, expected se {se_v:.2f}; the one-sided 5% test alone finds the gain as seen {100 * pw[1.0]:.0f}% of the time, half of it {100 * pw[0.5]:.0f}%")
    if all(ok for _, ok in tests):
        json.dump(dict(hash=code_hash(), reference=dict(usd=d['usd'], se=d['se_usd']), n_vault=n_v, se_expected=float(se_v), power=pw), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=float)
    print('check', 'PASSED' if all(ok for _, ok in tests) else 'FAILED', flush=True)


def vault(user_go):
    res_p = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); mk = os.path.join(OUT, 'look_vault.txt'); a, b = V.WINDOWS['vault']
    if os.path.exists(res_p):
        sys.exit('2010-2016 was already opened for this family (' + res_p + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'VAULT {a}..{b} NQ 1-min bars (full-history stitched series)', kind='EXPLORE', tests=1,
                                                 label='Row 350, the ONE look at the older years: break and run with the target at 1.5 x D on every trade, paired against 1 x D', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                 ref=f'{FAMILY}_vault', notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B, Z = frame_book('vault'); saved = pd.read_parquet(SAVED).sort_values('ns').reset_index(drop=True)
    if len(Z) != len(saved) or not np.allclose(Z.gross.to_numpy(float), saved.gross.to_numpy(float)) or not np.array_equal(Z.ns.to_numpy(), saved.ns.to_numpy()):
        sys.exit(f'stopped before any result: the rebuilt book ({len(Z)}) is not the saved 2010-2016 book ({len(saved)})')
    G1, C1 = sweep(B, Z, (1.0,)); par = parity(G1, Z); print(f'book rebuilt = saved on {len(Z)} trades; the walker at 1 x D equals it on {100 * par:.2f}%', flush=True)
    if par != 1.0:
        sys.exit('stopped before any result: the walker at 1 x D does not reproduce the book')
    G, C = sweep(B, Z, (1.0, M)); R = stats(B, Z, G, C, 'vault'); show('2010-2016', R)
    Gh, _ = sweep(B, Z, (1.0, M), through=True); h = OYC.one((Gh[M] - Gh[1.0]) / Z.adr.to_numpy(float), Z.day.to_numpy(), OYC.HALF['vault']); R['harsher'] = dict(usd=h['usd'], ci90=h['ci90'], p_one=h['p_one'], halves=h['halves'])
    print(f"   harsher fills (a target counts only when traded one tick through): {h['usd']:+.2f} (90% {h['ci90'][0]:+.1f} to {h['ci90'][1]:+.1f}), p {h['p_one']:.4f}, halves {h['halves'][0]:+.1f} / {h['halves'][1]:+.1f}")
    pd.DataFrame({'ns': Z.ns, 'day': Z.day, 'adr': Z.adr, 'g_1': G[1.0], 'g_1.5': G[M], 'c_1': C[1.0], 'c_1.5': C[M]}).to_parquet(os.path.join(OUT, 'vault_sweep_NQ.parquet'))
    R['look'] = open(mk).read().strip(); R['user_go'] = user_go; R['parity'] = par; json.dump(R, open(res_p, 'w'), indent=1, default=float); print('saved', res_p, flush=True)


def recount():
    """After the read: every trade at both targets recounted with the plain rewrite of the sweep's audit (written from the document, not from walk())."""
    B, Z = frame_book('vault'); W = pd.read_parquet(os.path.join(OUT, 'vault_sweep_NQ.parquet')); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kk = B.contract.to_numpy()
    at = {int(v): i for i, v in enumerate(B.ns.to_numpy())}; assert len(Z) == len(W); bad = tot = 0
    for n, r in enumerate(Z.itertuples()):
        a = at[int(r.ns)] + 1; e = at[int(r.end_ns)]; side = int(r.side); entry = float(r.entry); stop = entry - side * float(r.risk)
        while kk[e] != kk[a]:
            e -= 1
        rows = [(o[j], h[j], l[j], c[j]) for j in range(a, e + 1)]
        for m, col in ((1.0, 'g_1'), (M, 'g_1.5')):
            px = TR.plain_walk(rows, side, stop, float(TR.away(entry + side * m * float(r.dist), side)))
            px = c[e] if px is None else px; tot += 1; bad += int(abs(side * (px - entry) - float(W[col][n])) > 1e-9)
    print(f'{tot - bad} of {tot} trade-by-target results equal a plain recount', flush=True)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'check':
        check()
    elif st == 'vault':
        vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
    elif st == 'recount':
        recount()
    else:
        sys.exit('stages: check | vault --user-go "<words>" | recount')
