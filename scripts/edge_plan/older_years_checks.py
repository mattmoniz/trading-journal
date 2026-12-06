"""Rows 325 and 326: two checks on the older years (2010-03-11..2016-09-08), ONE look each, on the user's go of 2026-12-05 about 19:42 ET ("Go both").
  A (row 325, docs/BREAK_TRADE_OLDER_YEARS_PREREG_20261205.md): the cash-hours break trade. First break of the overnight range (cell ON_BO) and of the first
     hour's range (cell IB_BO) in cash hours, row 322's events unchanged; go WITH the break, target = the range distance beyond the entry, stop = a quarter of
     it, both on the tick grid (row 323's walker), out at the cash close. Counted: the two ranges together as one book, dollars a trade above zero.
  B (row 326, docs/QUIET_NIGHT_FOLLOW_OLDER_YEARS_PREREG_20261205.md): after a QUIET night (night volume rank 1/3 or lower at 09:30, row 324's reading
     unchanged) follow the night's direction from the 09:35 open to the cash close, NQ. BUSY-night sessions are never read here (no go for that look).
Stages: selftest | check A|B (the same code on 2016-2025 must reproduce the saved figures; cv-111) | vault A|B --user-go '<words>' | recount A|B | odds, together, plans (A, after its look)
"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import busy_night_big_day as BN  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import good_list as G  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import range_traverse as RT  # noqa: E402

Q, NAN = V.Q, float('nan')
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'older_years_checks'); SCRIPT = 'scripts/edge_plan/older_years_checks.py'
FAM = {'A': dict(family='break_trade_older_years_20261205', prereg='docs/BREAK_TRADE_OLDER_YEARS_PREREG_20261205.md', row=325,
                 label='the cash-hours break trade (overnight range + IB, with the break, quarter stop on the tick grid), the two ranges as one book, dollars a trade above zero, one-sided 0.05'),
       'B': dict(family='quiet_night_follow_older_years_20261205', prereg='docs/QUIET_NIGHT_FOLLOW_OLDER_YEARS_PREREG_20261205.md', row=326,
                 label='after a quiet night follow the night direction from the 09:35 open to the cash close (NQ), dollars a trade above zero, one-sided 0.05')}
ADR_NOW, ALPHA, F, CELLS, M_OPEN = 910.4, 0.05, 0.25, ('ON_BO', 'IB_BO'), 930
HALF = {'vault': '2013-06-10', 'calib': V.HALVES_AT['calib']}                      # the vault's midpoint by date; the calibration years keep their own split
SAVED_A = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'globex_break_run', 'rigor.json'); SAVED_B = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'busy_night_big_day', 'rigor.json')


def code_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def usd(x):
    return float(2.0 * ADR_NOW * np.mean(x)) if len(x) else NAN


def one(x, days, half):
    """One set of trades (x = share of ADR20 a trade after costs at today's range): dollars on one MNQ at ADR20 910.4, one-sided p, halves, years, concentration."""
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(np.asarray(days))); p, ci, mde = V.p_one(x, d.to_numpy()); hh = (d < pd.Timestamp(half)).to_numpy(); u = np.sort(2 * ADR_NOW * x)[::-1]; yr = d.dt.year.to_numpy()
    return dict(n=int(len(x)), usd=usd(x), ci90=[2 * ADR_NOW * ci[0], 2 * ADR_NOW * ci[1]], p_one=float(p), found_80pct_usd=float(2 * ADR_NOW * mde), se_usd=float(2 * ADR_NOW * mde / 2.80), halves=[usd(x[hh]), usd(x[~hh])],
                win=float((x > 0).mean()), median=float(np.median(2 * ADR_NOW * x)), sd_usd=float(np.std(2 * ADR_NOW * x)), without_best20=float(u[20:].mean()) if len(u) > 20 else NAN,
                top5_share=float(u[:5].sum() / u.sum()) if u.sum() > 0 else NAN, by_year={str(y): [int((yr == y).sum()), round(usd(x[yr == y]), 2)] for y in sorted(set(yr))},
                years_pos=int(sum(usd(x[yr == y]) > 0 for y in set(yr))), years=int(len(set(yr))))


def verdict(r, es_usd, parts=()):
    """CONFIRMED = one-sided p under 0.05, dollars above zero, both halves above zero, the second market above zero, and (A) each range above zero."""
    ok = r['p_one'] < ALPHA and r['usd'] > 0 and r['halves'][0] > 0 and r['halves'][1] > 0 and es_usd > 0 and all(v > 0 for v in parts)
    return 'CONFIRMED' if ok else ('NOT SUPPORTED' if not r['usd'] > 0 else 'SAME DIRECTION, UNDER THE BAR')


# ---------------------------------------------------------------- A: the break trade
def book(B):
    """Row 322's first breaks of the overnight range and the IB (no value-area cells: P = {}), and three walks of each: with the break on the tick grid (the
    counted trade), the opposite side on the grid (the twin), and with the break off the grid (row 322's original fills, a sensitivity)."""
    E, tally = RT.events(B, P={}); E = E[E.cell.str.startswith('ON_') | E.cell.str.startswith('IB_')].reset_index(drop=True); X = E[E.cell.isin(CELLS)].reset_index(drop=True)
    return E, GBR.trades(B, X, F, True), GBR.trades(B, X, F, False), RT.trades(B, X, F, toward=False), tally


def stat_a(Z, T, Zo, half):
    """The book and each range. own_terms = the same trades at their own years' range with a 1-point cost (a share of that day's ADR20), described."""
    out = {}
    for name, m in [('BOOK', np.ones(len(Z), bool))] + [(c, (Z.cell == c).to_numpy()) for c in CELLS]:
        z = Z[m]; r = one(GBR.net(z), z.trade_date.to_numpy(), half); cd = z.code.to_numpy(); u = 2 * ADR_NOW * GBR.net(z); lg = z.side.to_numpy() > 0; t = T[T.cell.isin(z.cell.unique())]; zo = Zo[Zo.cell.isin(z.cell.unique())]
        r.update(exits={k: [float((cd == v).mean()), float(u[cd == v].mean()) if (cd == v).any() else NAN] for k, v in (('target', 1), ('stop', -1), ('time', 0))}, long=[int(lg.sum()), usd(GBR.net(z)[lg])], short=[int((~lg).sum()), usd(GBR.net(z)[~lg])],
                 worse_fill=usd(GBR.net(z, Q.COST + GBR.WORSE)), risk_usd=float(2 * ADR_NOW * (z.risk / z.adr).median()), twin=usd(GBR.net(t)), off_grid=usd((zo.gross / zo.adr).to_numpy(float) - Q.COST / ADR_NOW),
                 own_terms=float(((z.gross - Q.COST) / z.adr).mean()), adr_median=float(z.adr.median()), days=int(z.trade_date.nunique()))
        out[name] = r
    return out


def show_a(tag, R):
    for name in ('BOOK',) + CELLS:
        r = R[name]; e = r['exits']
        print(f"{tag} {name}: n {r['n']} on {r['days']} days | ${r['usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f} | halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | years above zero {r['years_pos']} of {r['years']} | without best 20 {r['without_best20']:+.2f} "
              f"| targets {100 * e['target'][0]:.1f}% (${e['target'][1]:+.0f}), stops {100 * e['stop'][0]:.1f}% (${e['stop'][1]:+.0f}), time {100 * e['time'][0]:.1f}% (${e['time'][1]:+.0f}) | risk ${r['risk_usd']:.0f} | long {r['long'][1]:+.2f} (n {r['long'][0]}), short {r['short'][1]:+.2f} "
              f"| worse fill {r['worse_fill']:+.2f} | off the grid {r['off_grid']:+.2f} | the fade side {r['twin']:+.2f} | own-years terms {100 * r['own_terms']:+.3f}% of a day's range (ADR20 median {r['adr_median']:.1f}) | found-80% ${r['found_80pct_usd']:.2f}, SE ${r['se_usd']:.2f}, spread ${r['sd_usd']:.0f}")
        print('      by year: ' + ', '.join(f'{y} {v[1]:+.1f} (n {v[0]})' for y, v in r['by_year'].items()), flush=True)


# ---------------------------------------------------------------- B: the quiet-night follow
def legs(B, T, groups=('QUIET', 'MID')):
    """Sessions of T (index trade_date; columns g, adr, on_net) in the named groups only: the night's direction and the cash legs from the 09:35 open to the
    10:29 / 11:59 / 15:59 closes, shares of ADR20 in the trade's direction is left to the caller. Row 324's rigor walk, unchanged, minus the unread groups."""
    sm, SS = G.sessions(B); o, c = B.open.to_numpy(float), B.close.to_numpy(float); rows = []
    for s in SS:
        td = pd.Timestamp(s['td'])
        if td not in T.index or T.g[td] not in groups:
            continue
        r = s['r']; m = sm[r]; e = r[m >= 575]
        if not len(e) or sm[e[0]] != 575:
            continue
        px = lambda end: float(c[r[m < end][-1]])                                    # noqa: E731
        rows.append(dict(trade_date=td, g=T.g[td], adr=float(T.adr[td]), rank=float(T['rank'][td]) if 'rank' in T else NAN, sg=float(np.sign(T.on_net[td])), on_abs=abs(float(T.on_net[td])), entry=float(o[e[0]]), exit=px(960),
                         k1030=(px(630) - o[e[0]]) / T.adr[td], k1200=(px(720) - o[e[0]]) / T.adr[td], k1559=(px(960) - o[e[0]]) / T.adr[td]))
    D = pd.DataFrame(rows); return D[D.sg != 0].reset_index(drop=True) if len(D) else D


def follow(D, col='k1559'):
    return (D[col] * D.sg).to_numpy(float) - Q.COST / ADR_NOW


def stat_b(D, half):
    X = D[D.g == 'QUIET']; r = one(follow(X), X.trade_date.to_numpy(), half); x = follow(X); big = (X.on_abs >= X.on_abs.median()).to_numpy(); up = (X.sg > 0).to_numpy()
    r.update(out_1029=usd(follow(X, 'k1030')), out_1159=usd(follow(X, 'k1200')), night_move=dict(larger=[int(big.sum()), usd(x[big])], smaller=[int((~big).sum()), usd(x[~big])]), long=[int(up.sum()), usd(x[up])], short=[int((~up).sum()), usd(x[~up])],
             own_terms=float((X.sg * (X.exit - X.entry) - Q.COST).div(X.adr).mean()), adr_median=float(X.adr.median()), same_way=float(((X.k1559 * X.sg) > 0).mean()))
    M = D[D.g == 'MID']; xa = follow(D); dt = OBQ.diff_test(xa, (D.g == 'QUIET').to_numpy(), (D.g == 'MID').to_numpy(), D.trade_date.to_numpy())
    r['control'] = dict(mid_n=int(len(M)), mid_usd=usd(follow(M)), gap_usd=float(2 * ADR_NOW * dt['diff']), gap_ci90=[float(2 * ADR_NOW * v) for v in dt['ci90']], gap_p_two=float(dt['p_two'])); return r


def show_b(tag, r):
    c = r['control']
    print(f"{tag}: n {r['n']} | ${r['usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f} | wins {100 * r['win']:.1f}%, same way as the night {100 * r['same_way']:.1f}% | halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | years above zero {r['years_pos']} of {r['years']} "
          f"| without best 20 {r['without_best20']:+.2f} | top 5 days {r['top5_share']:.2f} of the total | out 10:29 {r['out_1029']:+.2f}, out 11:59 {r['out_1159']:+.2f} | night up {r['long'][1]:+.2f} (n {r['long'][0]}), night down {r['short'][1]:+.2f} (n {r['short'][0]}) "
          f"| larger night move {r['night_move']['larger'][1]:+.2f}, smaller {r['night_move']['smaller'][1]:+.2f} | middle-volume nights {c['mid_usd']:+.2f} (n {c['mid_n']}), quiet minus middle {c['gap_usd']:+.2f} [{c['gap_ci90'][0]:+.2f}, {c['gap_ci90'][1]:+.2f}] p {c['gap_p_two']:.3f} "
          f"| own-years terms {100 * r['own_terms']:+.3f}% of a day's range (ADR20 median {r['adr_median']:.1f}) | found-80% ${r['found_80pct_usd']:.2f}, SE ${r['se_usd']:.2f}, spread ${r['sd_usd']:.0f}")
    print('      by year: ' + ', '.join(f'{y} {v[1]:+.1f} (n {v[0]})' for y, v in r['by_year'].items()), flush=True)


# ---------------------------------------------------------------- stages
def run_a(root, stage):
    B = V.frame(root, stage); E, Z, T, Zo, tally = book(B); del B
    return E, Z, T, Zo, tally, stat_a(Z, T, Zo, HALF[stage])


def run_b(root, stage):
    B = V.frame(root, stage); T = BN.days_table(B); D = legs(B, T.set_index('trade_date')); del B
    return T, D, stat_b(D, HALF[stage])


def look(fam, name, tests, window, label, notes):
    f = FAM[fam]; mk = os.path.join(OUT, f'look_{fam}_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=f['family'], dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=f['prereg'], claimSlug=f['family'], ref=f"{f['family']}_{name}", notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def power(se, effects):
    """Chance that a one-sided 0.05 test with standard error se finds each true effect (normal approximation; the standard normal cdf by erf)."""
    from math import erf, sqrt
    return {str(round(e, 2)): float(0.5 * (1 + erf((e / se - 1.6449) / sqrt(2)))) for e in effects}


def check(fam):
    """The vault code path on 2016-2025 (already-read years): it must reproduce the saved figures of rows 323 / 324 before the older years are opened."""
    os.makedirs(OUT, exist_ok=True); a, b = V.WINDOWS['calib']; va, vb = V.WINDOWS['vault']; share = (pd.Timestamp(vb) - pd.Timestamp(va)).days / (pd.Timestamp(b) - pd.Timestamp(a)).days
    look(fam, 'check', 0, f'{a}..{b} NQ + ES stitched 1-min bars', f"Row {FAM[fam]['row']} check (no verdict): the older-years code path on 2016-2025 reproduces the saved figures", dict(stage='check'))
    if fam == 'A':
        S0 = json.load(open(SAVED_A)); E, Z, T, Zo, tally, R = run_a('NQ', 'calib'); show_a('2016-2025 NQ', R); R0 = pd.read_parquet(os.path.join(V.ROOT, 'scratch', 'edge_plan', 'range_traverse', 'events_NQ.parquet'))
        ok = all(R[c]['n'] == S0[c]['n'] and abs(R[c]['usd'] - S0[c]['on_grid']) < 1e-6 and abs(R[c]['off_grid'] - S0[c]['off_grid']) < 1e-6 for c in CELLS)
        ok &= all(np.array_equal(np.sort(E[E.cell == c].ns.to_numpy()), np.sort(R0[R0.cell == c].ns.to_numpy())) for c in CELLS)
        _, Ze, Te, Zoe, _, Re = run_a('ES', 'calib'); show_a('2016-2025 ES', Re); Z.to_parquet(os.path.join(OUT, 'calib_trades_NQ.parquet')); se = R['BOOK']['se_usd'] / np.sqrt(share); ref = dict(nq=R, es=Re)
        print(f"expected in the older years: about {int(round(R['BOOK']['n'] * share))} trades, SE about ${se:.2f}; chance to find the seen size / three quarters / half / a quarter of it: {power(se, [R['BOOK']['usd'] * k for k in (1, 0.75, 0.5, 0.25)])}")
    else:
        S0 = json.load(open(SAVED_B)); res = {}; ok = True
        for root in ('NQ', 'ES'):
            T, D, r = run_b(root, 'calib'); show_b(f'2016-2025 {root} quiet-night follow', r); s0 = S0[root]['QUIET']['k1559']; ok &= r['n'] == s0['n'] and abs(r['usd'] - s0['usd']) < 1e-6 and abs(r['out_1029'] - S0[root]['QUIET']['k1030']['usd']) < 1e-6; res[root] = r
        se = res['NQ']['se_usd'] / np.sqrt(share); ref = res
        print(f"expected in the older years: about {int(round(res['NQ']['n'] * share))} quiet nights, SE about ${se:.2f}; chance to find the seen size / three quarters / half / a quarter of it: {power(se, [res['NQ']['usd'] * k for k in (1, 0.75, 0.5, 0.25)])}")
    print('check', 'PASS: the saved figures are reproduced' if ok else 'FAIL', flush=True)
    if ok:
        json.dump(dict(hash=code_hash(), reference=ref, vault_share=share, se_expected=float(se)), open(os.path.join(OUT, f'check_{fam}.json'), 'w'), indent=1, default=float)
    sys.exit(0 if ok else 1)


def vault(fam, user_go):
    f = FAM[fam]; res_p = os.path.join(OUT, f'vault_result_{fam}.json'); chk = os.path.join(OUT, f'check_{fam}.json'); a, b = V.WINDOWS['vault']
    if os.path.exists(res_p):
        sys.exit('2010-2016 was already opened for this family (' + res_p + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    lk = look(fam, 'vault', 1, f'VAULT {a}..{b} NQ + ES 1-min bars (full-history stitched series)', f"Row {f['row']}, the ONE look at the older years: {f['label']}", {'user_go': user_go, 'vault': True}); ref = json.load(open(chk))['reference']
    if fam == 'A':
        E, Z, T, Zo, tally, R = run_a('NQ', 'vault'); E.to_parquet(os.path.join(OUT, 'vault_events_NQ.parquet')); Z.to_parquet(os.path.join(OUT, 'vault_trades_NQ.parquet')); show_a('2010-2016 NQ', R)
        _, Ze, _, _, _, Re = run_a('ES', 'vault'); Ze.to_parquet(os.path.join(OUT, 'vault_trades_ES.parquet')); show_a('2010-2016 ES', Re); v = verdict(R['BOOK'], Re['BOOK']['usd'], [R[c]['usd'] for c in CELLS])
        C = pd.read_parquet(os.path.join(OUT, 'calib_trades_NQ.parquet')); P = pd.concat([Z, C], ignore_index=True); pooled = one(GBR.net(P), P.trade_date.to_numpy(), '2016-09-09')
        print(f"2010-2025 NQ joined (described): n {pooled['n']}, ${pooled['usd']:+.2f} [{pooled['ci90'][0]:+.2f}, {pooled['ci90'][1]:+.2f}] p {pooled['p_one']:.4f}, years above zero {pooled['years_pos']} of {pooled['years']}, without best 20 {pooled['without_best20']:+.2f} | 2016-2025 alone ${ref['nq']['BOOK']['usd']:+.2f}")
        out = dict(nq=R, es=Re, tally=tally, pooled=pooled)
    else:
        T, D, r = run_b('NQ', 'vault'); T.to_parquet(os.path.join(OUT, 'vault_days_NQ.parquet')); D.to_parquet(os.path.join(OUT, 'vault_legs_NQ.parquet')); show_b('2010-2016 NQ quiet-night follow', r)
        Te, De, re_ = run_b('ES', 'vault'); show_b('2010-2016 ES quiet-night follow', re_); v = verdict(r, re_['usd']); out = dict(nq=r, es=re_, groups=T.g.value_counts().to_dict())
        print(f"2016-2025 alone (seen before): NQ ${ref['NQ']['usd']:+.2f}, ES ${ref['ES']['usd']:+.2f}")
    print(f'VERDICT (row {f["row"]}): {v}', flush=True); json.dump(dict(look=lk, verdict=v, user_go=user_go, result=out), open(res_p, 'w'), indent=1, default=float)


def recount(fam, n=200):
    """After the look, the same look: stored rows of the older years against plain bar-by-bar recounts from the raw frame."""
    B = V.frame('NQ', 'vault'); sm = (B.clock.to_numpy() - 1) % 1440; bad = 0
    if fam == 'A':
        ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); Z = pd.read_parquet(os.path.join(OUT, 'vault_trades_NQ.parquet')); E = pd.read_parquet(os.path.join(OUT, 'vault_events_NQ.parquet'))
        for cell in CELLS:
            pk = Z[Z.cell == cell].sample(300, random_state=325_009); good = 0
            for row in pk.itertuples():
                i0 = int(np.searchsorted(ns, row.ns)) + 1; i1 = int(np.searchsorted(ns, row.end_ns)) + 1; r = GBR.plain_trade(o, h, l, c, i0, i1, int(row.d), float(row.H if row.d == 1 else row.L), F, True); good += int(r is not None and r[0] == row.code and abs(r[1] - row.gross) < 1e-9)
            bad += 300 - good; print(f'{cell}: {good} of 300 trades equal the bar-by-bar recount', flush=True)
        Bx = B.assign(sm=sm, row=np.arange(len(B))); close = B.close.to_numpy(float); kk = B.contract.to_numpy(); good = tot = 0
        for td in pd.Series(E.trade_date.unique()).sample(n, random_state=325_007):
            g = Bx[Bx.trade_date == td]; on = g[(g.sm >= 1080) | (g.sm < 570)]; r = g[(g.sm >= 570) & (g.sm < 960)]; ib = r[r.sm < 630]; Ed = E[E.trade_date == td]
            for cell, (w, H, L) in {'ON': (r, on.high.max(), on.low.min()), 'IB': (r[r.sm >= 630], ib.high.max(), ib.low.min())}.items():
                q = Ed[Ed.cell.isin([f'{cell}_BO', f'{cell}_RE'])]; tot += 1
                if not len(w) or H - L < RT.MIN_W or (cell == 'ON' and len(on) < RT.ON_MIN) or (cell == 'IB' and len(ib) != 60):
                    good += int(len(q) == 0); continue
                r0 = int(w.row.iloc[0]); p0 = close[r0 - 1] if (r0 > 0 and kk[r0 - 1] == kk[r0]) else float(w.open.iloc[0]); pf = RT.plain_first(list(zip(w.ns, w.sm, w.open, w.high, w.low, w.close)), H, L, p0)
                if not (pf is not None and pf[3] is not None and pf[0] + 1 < len(w) and pf[2] < RT.CUT_RTH):
                    good += int(len(q) == 0); continue
                good += int(len(q) == 1 and int(q.ns.iloc[0]) == int(pf[1]) and q.cell.iloc[0] == f'{cell}_{pf[3][0]}' and q.edge.iloc[0] == pf[3][1] and abs(q.H.iloc[0] - H) < 1e-9 and abs(q.L.iloc[0] - L) < 1e-9)
        bad += tot - good; print(f'{good} of {tot} session-range checks equal the plain recount ({n} sessions)', flush=True)
    else:
        D = pd.read_parquet(os.path.join(OUT, 'vault_legs_NQ.parquet')); T = pd.read_parquet(os.path.join(OUT, 'vault_days_NQ.parquet')); Bx = B.assign(sm=sm); pk = D[D.g == 'QUIET'].sample(n, random_state=326_008); good = 0
        for row in pk.itertuples():
            g = Bx[Bx.trade_date == row.trade_date]; r = g[(g.sm >= 570) & (g.sm < 960)]; on = g[(g.sm >= 1080) | (g.sm < 570)]; e = float(r[r.sm == 575].open.iloc[0]); x = float(r.close.iloc[-1])
            good += int(np.sign(on.close.iloc[-1] - on.open.iloc[0]) == row.sg and e == row.entry and x == row.exit and abs((x - e) / row.adr - row.k1559) < 1e-12)
        bad += n - good; print(f'{good} of {n} quiet-night trades: direction, entry and exit equal the plain recount', flush=True)
        m = OBQ.sm(B.clock.to_numpy()); ok = (m >= 1) & (m <= 1380); byday = {d: (g.m.to_numpy(), g.volume.to_numpy(float)) for d, g in B[ok].assign(m=m[ok]).groupby('trade_date')}; order = sorted(byday); thin = B.groupby('trade_date').thin.first().to_dict()
        pk = T.sample(n, random_state=326_007); r = np.array([OBQ.plain_rank(byday, order, thin, row.trade_date, M_OPEN, None) for row in pk.itertuples()]); s = pk['rank'].to_numpy(float); eq = int(((np.abs(r - s) < 1e-12) | (np.isnan(r) & np.isnan(s))).sum())
        bad += n - eq; print(f'{eq} of {n} night-volume ranks equal the plain-loop recount', flush=True)
    sys.exit(1 if bad else 0)


def odds():
    """After look 941, description only: the evaluation race (+3,000 before a 2,000 loss limit trailing the best end-of-day balance) on the break book's own
    days, 2010-2025 joined and 2023-25 alone, at today's range. Days are drawn in 20-day blocks (opening_half_hour_prop's race, unchanged). 'no edge' = the same
    days with the gross mean removed and costs still paid. strict = a day is not started when the room left is under that size's median daily stop."""
    import opening_half_hour_prop as PR
    look('A', 'odds', 0, '2010-03-11..2025-05-16 NQ break-book trades (saved)', 'Row 325 pass odds (no verdict): the evaluation race on the break book, 1 to 3 MNQ, joined history and 2023-25', dict(stage='odds'))
    Z = pd.concat([pd.read_parquet(os.path.join(OUT, f)) for f in ('vault_trades_NQ.parquet', 'calib_trades_NQ.parquet')], ignore_index=True).sort_values('ns')
    Z['usd'] = 2.0 * (Z.gross / Z.adr * ADR_NOW - Q.COST); Z['risk_usd'] = 2.0 * Z.risk / Z.adr * ADR_NOW; D = Z.groupby('trade_date').agg(pnl=('usd', 'sum'), risk=('risk_usd', 'sum'), n=('usd', 'size')).sort_index(); res = {}
    eq = D.pnl.cumsum().to_numpy(); dd = float((np.maximum.accumulate(eq) - eq).max()); lose = (D.pnl.to_numpy() < 0).astype(int); run = best = 0
    for v in lose:
        run = run + 1 if v else 0; best = max(best, run)
    print(f"days {len(D)}, trades a day {D.n.mean():.2f}, $ a day {D.pnl.mean():+.2f}, spread a day ${D.pnl.std():.0f}, losing days {100 * lose.mean():.1f}%, longest run of losing days {best}, deepest drawdown on the history ${dd:.0f}, median daily stop ${D.risk.median():.0f} (1 MNQ at ADR20 910.4)")
    for name, X in (('2010-2025', D), ('2023-25', D[D.index >= pd.Timestamp('2023-01-01')])):
        for k in (1, 2, 3):
            pnl = X.pnl.to_numpy(float) * k; stop = float(X.risk.median() * k); none = pnl - pnl.mean() - 2.0 * Q.COST * k * float(X.n.mean()); rng = np.random.default_rng(325_501)
            a, b, c = PR.bootstrap(pnl, stop, False, rng), PR.bootstrap(pnl, stop, True, rng), PR.bootstrap(none, stop, True, rng); res[f'{name}|{k}'] = dict(days=int(len(X)), usd_day=float(pnl.mean()), plain=a, strict=b, no_edge_strict=c, stop=stop)
            print(f"{name}, {k} MNQ: $ a day {pnl.mean():+.2f} | pass {100 * a['passed']:.1f}% (strict {100 * b['passed']:.1f}%) | no edge (strict) {100 * c['passed']:.1f}% | typical days to pass {a['median_trades_to_pass']:.0f} | undecided {100 * a['undecided']:.1f}% | median daily stop ${stop:.0f}", flush=True)
    json.dump(res, open(os.path.join(OUT, 'odds_A.json'), 'w'), indent=1, default=float)


def together(plans=('50K',), name='together'):
    """After look 941, description only: the same race on one calendar (every session 2011-02..2025-05, a no-trade day = 0) for the strong open's registered
    form alone (its saved history, opening_half_hour_prop.sequences), the break book alone, and both at 1 MNQ each, at ADR20 910.4."""
    import opening_half_hour_prop as PR
    import opening_half_hour_prop_plans as PP
    look('A', name, 0, '2011-02..2025-05-16 NQ: saved break-book trades + the saved history of the registered 09:59 opening rule', 'Row 325 (no verdict): the evaluation race for the strong open alone, the break book alone and both together, 1 MNQ each, plans ' + ' / '.join(plans), dict(stage=name, plans=list(plans)))
    Z = pd.concat([pd.read_parquet(os.path.join(OUT, f)) for f in ('vault_trades_NQ.parquet', 'calib_trades_NQ.parquet')], ignore_index=True); Z['usd'] = 2.0 * (Z.gross / Z.adr * ADR_NOW - Q.COST); Z['risk_usd'] = 2.0 * Z.risk / Z.adr * ADR_NOW
    bk = Z.groupby('trade_date').usd.sum(); brisk = float(Z.groupby('trade_date').risk_usd.sum().median()); X = pd.concat(list(PR.sequences().values())).drop_duplicates('trade_date'); X = X[X.fifth]
    so = pd.Series(2.0 * (X.gross.to_numpy(float) / X.adr.to_numpy(float) * ADR_NOW - Q.COST), index=pd.to_datetime(X.trade_date.to_numpy())); srisk = 2.0 * (PR.SPEC['k'] * ADR_NOW + Q.COST)
    cal = bk.index[bk.index >= so.index.min()]; cal = cal.union(so.index); b = bk.reindex(cal).fillna(0.0).to_numpy(); o = so.reindex(cal).fillna(0.0).to_numpy(); res = {}
    print(f"sessions {len(cal)} ({cal.min().date()}..{cal.max().date()}); strong open trades {int((o != 0).sum())}, $ a trade {o[o != 0].mean():+.2f}, stop ${srisk:.0f}; break book days {int((b != 0).sum())}; day-to-day link between the two {np.corrcoef(b, o)[0, 1]:+.3f}")
    for plan, book_, pnl, stop in [(pl, nm, x_, st_) for pl in plans for nm, x_, st_ in (('strong open alone', o, srisk), ('break book alone', b, brisk), ('both, 1 MNQ each', o + b, srisk + brisk))]:
        PR.LIMIT, PR.TARGET = PP.PLANS[plan]
        for per, m in (('2011-2025', np.ones(len(cal), bool)), ('2023-25', np.asarray(cal >= pd.Timestamp('2023-01-01')))):
            x = pnl[m]; rng = np.random.default_rng(325_502); a, c = PR.bootstrap(x, stop, False, rng), PR.bootstrap(x, stop, True, rng); res[f'{plan}|{book_}|{per}'] = dict(usd_day=float(x.mean()), sd_day=float(x.std()), plain=a, strict=c)
            print(f"{plan} plan (limit {PR.LIMIT:.0f}, target {PR.TARGET:.0f}) {book_}, {per}: $ a session {x.mean():+.2f}, spread ${x.std():.0f} | pass {100 * a['passed']:.1f}% (strict {100 * c['passed']:.1f}%) | typical sessions to pass {a['median_trades_to_pass']:.0f} | undecided {100 * a['undecided']:.1f}%", flush=True)
    json.dump(res, open(os.path.join(OUT, f'{name}_A.json'), 'w'), indent=1, default=float)


def selftest():
    ok = []; rng = np.random.default_rng(7); days = pd.date_range('2011-01-03', periods=1200, freq='B'); hf = np.asarray(days < pd.Timestamp('2013-06-10')); e = rng.normal(0.0, 0.2, 1200); e[hf] -= e[hf].mean(); e[~hf] -= e[~hf].mean(); x = 0.02 + e; r = one(x, days, '2013-06-10')
    ok.append(('a planted edge of exactly 0.02 a trade (spread 0.2, 1,200 days) is found: p under 0.05, both halves 0.02, dollars = 2 x 910.4 x 0.02', r['p_one'] < 0.05 and all(abs(v - 2 * ADR_NOW * 0.02) < 1e-9 for v in r['halves'] + [r['usd']])))
    z = one(e, days, '2013-06-10'); ok.append(('the same noise with a mean of exactly zero: p is near one half', 0.35 < z['p_one'] < 0.65))
    base = dict(p_one=0.01, usd=10.0, halves=[5.0, 3.0]); ok.append(('verdict: all conditions met = CONFIRMED', verdict(base, 1.0, [2.0, 3.0]) == 'CONFIRMED'))
    ok.append(('verdict: a negative half, a negative second market, a negative range or p at 0.05 each give UNDER THE BAR', all(v == 'SAME DIRECTION, UNDER THE BAR' for v in (
        verdict({**base, 'halves': [5.0, -1.0]}, 1.0), verdict(base, -1.0), verdict(base, 1.0, [2.0, -3.0]), verdict({**base, 'p_one': 0.05}, 1.0)))))
    ok.append(('verdict: dollars at or under zero (or not a number) = NOT SUPPORTED', verdict({**base, 'usd': -1.0}, 1.0) == 'NOT SUPPORTED' and verdict({**base, 'usd': NAN}, 1.0) == 'NOT SUPPORTED'))
    pw = power(10.0, [16.449, 0.0]); ok.append(('power: an effect of 1.645 SE is found half the time, no effect 5% of the time', abs(pw['16.45'] - 0.5) < 1e-3 and abs(pw['0.0'] - 0.05) < 1e-3))
    over = {(1, 569): (100, 102, 100, 102), (1, 575): (103, 103, 103, 103), (1, 959): (100, 106, 100, 106), (2, 569): (100, 100, 97, 97), (2, 575): (98, 98, 98, 98), (2, 959): (100, 100, 95, 95)}
    B = RT.synth(over); B['trade_date'] = B.trade_date.to_numpy().astype('datetime64[ns]'); T = BN.days_table(B, {pd.Timestamp('2020-01-02').to_datetime64() + np.timedelta64(i, 'D'): 100.0 for i in range(3)}).set_index('trade_date')
    T['g'] = ['BUSY', 'QUIET', 'MID']; D = legs(B, T); d1 = D[D.trade_date == pd.Timestamp('2020-01-03')].iloc[0]; d2 = D[D.trade_date == pd.Timestamp('2020-01-04')].iloc[0]
    ok.append(('a BUSY session is never read; a flat night is dropped', pd.Timestamp('2020-01-02') not in set(D.trade_date) and len(D) == 2))
    ok.append(('night up 2: entry at the 09:35 open 103, out at the 15:59 close 106, 10:29 close 100', d1.sg == 1 and d1.entry == 103 and d1.exit == 106 and abs(d1.k1559 - 0.03) < 1e-12 and abs(d1.k1030 + 0.03) < 1e-12))
    ok.append(('night down 3: following it is short from 98 to 95 = +3 points less costs', d2.sg == -1 and abs(follow(D)[1] - (0.03 - Q.COST / ADR_NOW)) < 1e-12 and abs(follow(D)[0] - (0.03 - Q.COST / ADR_NOW)) < 1e-12))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'{sum(bool(g) for _, g in ok)} of {len(ok)} checks pass'); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    st = sys.argv[1]
    if st == 'selftest':
        selftest()
    elif st == 'vault':
        vault(sys.argv[2], sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == '--user-go' else '')
    elif st == 'odds':
        odds()
    elif st == 'together':
        together()
    elif st == 'plans':
        together(('100K', '150K'), 'plans')
    else:
        {'check': check, 'recount': recount}[st](sys.argv[2])
