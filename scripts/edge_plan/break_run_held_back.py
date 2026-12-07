"""Row 358, the ONE look at break and run (row 325, unchanged) on the months it was never checked on: NQ 2025-05-17..2026-12-04 (FROZEN prereg
docs/BREAK_RUN_HELD_BACK_PREREG_20261206.md; family break_run_held_back_20261206). The trades, the p and the speed test are the functions that made the
earlier figures (older_years_checks.book / stat_a, opening_half_hour_vault.p_one, break_rule_older_years.speed); nothing is re-implemented except the
plain re-walk used as an audit.
Stages:
  selftest       made-up numbers only.
  check          cv-111: the spend's own code path end to end on old data of the same length (2023-10-25..2025-05-16): the book == the saved book, the
                 speed table == row 331's saved table, a plain re-walk == the house walk; prints the power. Records this script's hash.
  run --user-go  the spend: refused without the user's words, without a check of this exact code, or if a result exists. The look is logged first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_held_back.py <stage>"""
import argparse
import hashlib
import json
import os
import sys
from math import erf, sqrt

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import break_rule_older_years as BR  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402     load(root, a, b, held): the registered path for held-back bars
import roster_priority as RP  # noqa: E402

FAMILY = CLAIM = 'break_run_held_back_20261206'; PREREG = 'docs/BREAK_RUN_HELD_BACK_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/break_run_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_held_back'); CHECK = os.path.join(OUT, 'check.json')
SEALED, HELD, WARM, SPLIT = S.V.SEALED, ('2025-05-17', '2026-12-04'), '2024-01-02', '2026-06-15'     # the end is pinned (cv-021); the paper log starts 2026-12-07
CHECK_WIN, CHECK_WARM, CHECK_SPLIT = ('2023-10-25', '2025-05-16'), '2022-06-01', '2024-11-22'       # old data, a window of the same shape
HIST_USD, ALPHA, LADDER, EARLY = 24.66, 0.05, (1.0, 2.5, 4.0), 575                                  # EARLY: entry minute of day before 09:35
ROOTS, USD_PT, TICK, F = BR.ROOTS, 2.0, GBR.TICK, OYC.F
HASHED = ('break_run_held_back.py', 'break_rule_older_years.py', 'older_years_checks.py', 'globex_break_run.py', 'stacked_score.py', 'signal_bench_b2.py', 'opening_half_hour_sealed.py', 'opening_half_hour_vault.py')
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def file_hash():
    h = hashlib.sha256()
    for f in HASHED:
        h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def bars(root, a, b, held):
    """S.load refuses the sealed year unless held; this also refuses the months after it (everything after 2025-05-16) unless held."""
    assert held or pd.Timestamp(b) <= pd.Timestamp(RP.HI), 'refused: only the spend may load bars after 2025-05-16'
    return S.load(root, a, b, held=held)


def cut(X, lo, hi, done):
    """Trades of completed sessions (the 15:59 bar exists) inside [lo, hi]."""
    td = pd.to_datetime(X.trade_date)
    return X[(td >= pd.Timestamp(lo)) & (td <= pd.Timestamp(hi)) & td.isin(done) & np.isfinite(X.gross.to_numpy(float))].reset_index(drop=True)


def rewalk(B, Z):
    """Audit, written from the prereg and not from the house walker: bar by bar from the bar after the break bar to the session's last watched bar.
    Returns (gross, code) per trade."""
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); out_g, out_c = [], []
    for z in Z.itertuples():
        i = int(np.searchsorted(ns, z.ns, 'right')); e = float(o[i]); side = int(z.side); far = z.L if side == 1 else z.H; D = abs(e - far)
        up = np.ceil if side == 1 else np.floor; dn = np.floor if side == 1 else np.ceil
        tgt = TICK * up((e + side * D) / TICK - side * 1e-9); stp = TICK * dn((e - side * F * D) / TICK + side * 1e-9); g, code = None, 0
        while i < len(ns) and ns[i] <= z.end_ns:
            lo_hit = (l[i] <= stp) if side == 1 else (h[i] >= stp); hi_hit = (h[i] >= tgt) if side == 1 else (l[i] <= tgt)
            if lo_hit:                                                           # the stop first, also when the target is inside the same bar
                px = min(stp, o[i]) if side == 1 else max(stp, o[i]); g, code = side * (px - e), -1; break
            if hi_hit:
                px = max(tgt, o[i]) if side == 1 else min(tgt, o[i]); g, code = side * (px - e), 1; break
            i += 1
        if g is None:
            g = side * (c[i - 1] - e)
        out_g.append(g); out_c.append(code)
    return np.array(out_g, float), np.array(out_c, int)


def build(warm, lo, hi, held):
    """Both markets: the counted trades of [lo, hi] with the twin and off-grid walks (stat_a's inputs), row 332's speed table on the same trades, and the
    share of NQ trades a plain re-walk reproduces."""
    books, dense, parity = {}, {}, None
    for root in ROOTS:
        B = bars(root, warm, hi, held); done = pd.DatetimeIndex(pd.to_datetime(B.loc[B.clock == 960, 'trade_date'].unique()))
        _, Z, T, Zo, _ = OYC.book(B); books[root] = tuple(cut(x, lo, hi, done) for x in (Z, T, Zo))
        if root == 'NQ':
            g, cd = rewalk(B, books[root][0]); z = books[root][0]; parity = float(np.mean(np.isclose(g, z.gross.to_numpy(float), atol=1e-9) & (cd == z.code.to_numpy(int))))
        dense[root] = BR.from_bars(B); del B
    Tb = BR.tables_from(dense['NQ'][0], dense['NQ'][1], dense['ES'][0], dense['ES'][1])
    for root in ROOTS:
        z = books[root][0]; t = Tb[root].merge(z[['ns', 'cell']], on=['ns', 'cell'], how='inner', validate='one_to_one').sort_values(['cell', 'ns']).reset_index(drop=True)
        zz = z.sort_values(['cell', 'ns']).reset_index(drop=True); assert len(t) == len(z) and np.allclose(t.y.to_numpy(float), GBR.net(zz), atol=1e-12), f'{root}: the speed table is not the book'
        Tb[root] = t
    return books, Tb, parity


def verdict(p, ci):
    """Prereg section 5: the first true line."""
    if p < ALPHA:
        return 'HELD UP ON ITS OWN'
    if ci[1] < 0:
        return 'CLEARLY NEGATIVE'
    if ci[1] < HIST_USD:
        return 'WEAKER THAN ITS HISTORY'
    return 'NOT TOLD APART'


def beside(Z, split):
    """Described, not counted. As-traded dollars = 2 x (points - cost), no rescaling; today = the house figure at ADR20 910.4 with a 1-point cost."""
    g, adr = Z.gross.to_numpy(float), Z.adr.to_numpy(float); d = pd.to_datetime(Z.trade_date).reset_index(drop=True); x = GBR.net(Z); pnl = USD_PT * (g - 1.0)
    grp = lambda m: [int(m.sum()), float(pnl[m].mean()) if m.any() else float('nan'), OYC.usd(x[m]) if m.any() else float('nan')]    # noqa: E731
    eq = np.cumsum(pnl[np.argsort(Z.ns.to_numpy(), kind='mergesort')]); on = (Z.cell == 'ON_BO').to_numpy(); early = Z.m.to_numpy(int) + 1 < EARLY; q = d.dt.to_period('Q').astype(str).to_numpy()
    return dict(adr_median=float(np.median(adr)), share_gross_pct=float(100 * np.mean(g / adr)), total_usd=float(pnl.sum()), worst_stretch_usd=float((eq - np.maximum.accumulate(np.r_[0.0, eq])[1:]).min()),
                ladder={str(c): dict(usd=float(USD_PT * np.mean(g - c)), share_pct=float(100 * np.mean((g - c) / adr))) for c in LADDER},
                entry_time={'overnight range, in before 09:35': grp(on & early), 'overnight range, in from 09:35': grp(on & ~early)},
                parts={'sealed year': grp((d < pd.Timestamp(split)).to_numpy()), 'months after': grp((d >= pd.Timestamp(split)).to_numpy())},
                by_quarter={k: grp(q == k) for k in sorted(set(q))})


def evaluate(books, Tb, split):
    Z, T, Zo = books['NQ']; A = OYC.stat_a(Z, T, Zo, split); b = A['BOOK']; v = verdict(b['p_one'], b['ci90']); sp = BR.speed(Tb, split); held_up = v == 'HELD UP ON ITS OWN'
    t2 = 'DESCRIBED ONLY' if not held_up else ('CONFIRMED ON NEW DATA' if sp['diff_usd'] > 0 and sp['p_one'] < ALPHA else 'NOT CONFIRMED')
    return dict(T1=dict(n=b['n'], days=b['days'], usd=b['usd'], ci90=b['ci90'], p_one=b['p_one'], se_usd=b['se_usd'], verdict=v), T2=dict(counted=held_up, gap_usd=sp['diff_usd'], ci90=sp.get('ci90'), p_one=sp['p_one'], n=sp['n'], label=t2),
                NQ=A, beside=beside(Z, split), ES=OYC.stat_a(*books['ES'], split), ES_beside=beside(books['ES'][0], split), speed=sp)


def show(res, tag):
    t = res['T1']; b = res['beside']; s = res['speed']
    print(f"{tag} T1 NQ plain book: n {t['n']} on {t['days']} days | ${t['usd']:+.2f} a trade at today's range [{t['ci90'][0]:+.2f}, {t['ci90'][1]:+.2f}] p {t['p_one']:.4f} SE {t['se_usd']:.2f} -> {t['verdict']}")
    OYC.show_a(tag, res['NQ'])
    print(f"{tag} as traded (ADR20 median {b['adr_median']:.1f}; before costs {b['share_gross_pct']:+.3f}% of the day's range): " + ', '.join(f"{c}-pt cost ${v['usd']:+.2f} ({v['share_pct']:+.3f}%)" for c, v in b['ladder'].items())
          + f" | total at 1 pt ${b['total_usd']:+.0f} | worst stretch ${b['worst_stretch_usd']:+.0f}")
    for name in ('entry_time', 'parts', 'by_quarter'):
        print(f'{tag}   {name} (n, as traded at 1 pt, today): ' + '; '.join(f'{k} {v[0]}, {v[1]:+.1f}, {v[2]:+.1f}' for k, v in b[name].items()))
    e = res['ES']['BOOK']; eb = res['ES_beside']
    print(f"{tag} ES book (described): n {e['n']} | ${e['usd']:+.2f} [{e['ci90'][0]:+.2f}, {e['ci90'][1]:+.2f}] p {e['p_one']:.4f} | parts " + '; '.join(f'{k} {v[0]}, {v[2]:+.1f}' for k, v in eb['parts'].items()))
    if 'ci90' in s:
        print(f"{tag} T2 speed ({res['T2']['label']}): fast minus slow ${s['diff_usd']:+.2f} [{s['ci90'][0]:+.2f}, {s['ci90'][1]:+.2f}] p {s['p_one']:.4f} (n {s['n'][0]} / {s['n'][1]}); raw {s['raw'][0]:+.2f} vs {s['raw'][1]:+.2f}; "
              f"NQ {s['by_market']['NQ'][0]:+.1f} (n {s['by_market']['NQ'][1]}), ES {s['by_market']['ES'][0]:+.1f} (n {s['by_market']['ES'][1]}); longs {s['by_side_gap']['long']:+.1f}, shorts {s['by_side_gap']['short']:+.1f}", flush=True)
    else:
        print(f"{tag} T2 speed: too few trades ({s['n']})", flush=True)


def odds(se, truths=(HIST_USD, 16.7, 0.0, -20.0)):
    """Chance of each verdict for a true mean (normal approximation, the interval taken as estimate +- 1.645 se)."""
    cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2))); k = 1.6449 * se; out = {}       # noqa: E731
    for m in truths:
        held = 1 - cdf((k - m) / se); neg = cdf((-k - m) / se); weak = max(0.0, cdf((min(HIST_USD - k, k) - m) / se) - neg); out[str(m)] = [held, 1 - held - neg - weak, weak, neg]
    return out


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ + ES stitched 1-min bars (old data already read; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0,
                                                label='Row 358 check (cv-111): the held-back code path end to end on old data, equality with the saved book and row 331\'s table', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); books, Tb, parity = build(CHECK_WARM, *CHECK_WIN, held=False); ok = True
    Z = books['NQ'][0]; sb = pd.read_parquet(RP.BR_BOOK); ne = int(((sb.cell == 'ON_BO') & (sb.m + 1 < EARLY)).sum()); no = int((sb.cell == 'ON_BO').sum())
    same = ne == 749 and no == 2031; ok &= same; print(f'saved book: overnight-range entries before 09:35: {ne} of {no} (expected 749 of 2031): {same}')
    sw = sb[(sb.trade_date >= CHECK_WIN[0]) & (sb.trade_date <= CHECK_WIN[1])]; M = sw.merge(Z, on=['trade_date', 'cell'], suffixes=('_s', '_w'), how='outer', indicator=True)
    same = bool((M._merge == 'both').all() and np.allclose(M.entry_s, M.entry_w) and np.allclose(M.gross_s, M.gross_w) and (M.side_s == M.side_w).all()); ok &= same
    print(f'NQ break trades {len(Z)}, saved book {len(sw)} in the window, every trade equal: {same}')
    same = parity >= 0.999; ok &= same; print(f'plain re-walk reproduces the house walk on {parity:.2%} of NQ trades: {same}')
    Q = pd.read_parquet(BR.SAVED_B2, columns=['root', 'trade_date', 'ns', 'cell', 'run5', 'p_pd', 'y']); Q = Q[(Q.trade_date >= CHECK_WIN[0]) & (Q.trade_date <= CHECK_WIN[1])]
    for root in ROOTS:
        q = Q[Q.root == root]; M = Tb[root].merge(q, on=['ns', 'cell'], suffixes=('', '_b2'), how='outer', indicator=True); both = bool((M._merge == 'both').all())
        d5, dp, dy = (float(np.nanmax(np.abs(M[k] - M[k + '_b2']))) if both else float('nan') for k in ('run5', 'p_pd', 'y'))
        same = both and d5 < 1e-12 and dp < 1e-12 and dy < 1e-12 and bool((np.isfinite(M.p_pd) == np.isfinite(M.p_pd_b2)).all()); ok &= same
        print(f"{root} speed table {len(Tb[root])} trades, row 331's table {len(q)}: the same trades, run5 / rule reading / result equal: {same} (largest differences {d5:.1e}, {dp:.1e}, {dy:.1e})")
    res = evaluate(books, Tb, CHECK_SPLIT); show(res, 'old data ' + CHECK_WIN[0] + '..' + CHECK_WIN[1]); se = res['T1']['se_usd']; sse = (res['speed']['ci90'][1] - res['speed']['ci90'][0]) / 3.29
    n_held = len(pd.bdate_range(*HELD)); n_chk = len(pd.bdate_range(*CHECK_WIN)); k = sqrt(n_chk / n_held); se_h, sse_h = se * k, sse * k
    print(f'weekdays: check window {n_chk}, held-back window {n_held} | expected standard error on the held-back window: T1 ${se_h:.1f} a trade (finds ${2.487 * se_h:.0f} 4 times in 5), speed gap ${sse_h:.1f}')
    print('odds of HELD UP / NOT TOLD APART / WEAKER / CLEARLY NEGATIVE by the true mean: ' + '; '.join(f"{m}: " + ' / '.join(f'{v:.0%}' for v in o) for m, o in odds(se_h).items()))
    print(f"speed: chance to pass at 0.05 if the true gap is 25: {OYC.power(sse_h, [25.0])['25.0']:.0%}; clearly negative line = an average under ${-1.6449 * se_h:.0f} a trade")
    print('check', 'PASSED on old data (the figures above are years already read, not the held-back months)' if ok else 'FAILED', flush=True)
    if ok:
        open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=len(Z), se_expected=se_h, speed_se_expected=sse_h)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); mk = os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp):
        sys.exit('refused: the held-back months were already opened for this trade (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)             # spent, crashed before a result was saved: no second look
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'row 325 unchanged; T1 plain book, T2 row 332 speed (fixed order)', 'alpha': ALPHA}
        a = S.log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} NQ + ES stitched 1-min bars', kind='SEALED', tests=2, label='Row 358: break and run (row 325, unchanged) on the held-back year; T1 the plain NQ book, T2 the fast-against-slow gap',
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes))
        b = S.log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} NQ + ES stitched 1-min bars (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 358: the same look, the months after the sealed year (read together with it, one result)',
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    books, Tb, parity = build(WARM, *HELD, held=True); res = evaluate(books, Tb, SPLIT)
    res.update(user_go=user_go, code_sha256=file_hash(), window=HELD, looks=open(mk).read().strip(), rewalk_parity=parity, at=pd.Timestamp.now().isoformat())
    for root in ROOTS:
        books[root][0].to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); Tb[root][['root', 'trade_date', 'ns', 'm', 'side', 'cell', 'y', 'p_pd', 'run5']].to_parquet(os.path.join(OUT, f'speed_{root}.parquet'))
    open(rp, 'w').write(jd(res)); print(f'plain re-walk reproduces the house walk on {parity:.2%} of NQ trades'); show(res, 'HELD-BACK ' + HELD[0] + '..' + HELD[1])


def audit():
    """After the spend (added after it, no change to any function above): the saved trades re-derived with plain pandas, the trade stream's sanity and the
    held-back bars' sanity. No new outcome statistic: every figure here is one the result already holds, or a count about the data."""
    R = json.load(open(os.path.join(OUT, 'result.json'))); Z = pd.read_parquet(os.path.join(OUT, 'trades_NQ.parquet')); g, adr = Z.gross.to_numpy(float), Z.adr.to_numpy(float); t = R['T1']
    today = 2 * 910.4 * float(np.mean(g / adr)) - 2.0; traded = 2 * float(np.mean(g)) - 2.0; d = pd.to_datetime(Z.trade_date); day = pd.Series(2 * 910.4 * (g / adr) - 2.0).groupby(d.to_numpy()).sum()
    se = float(day.std(ddof=1) * np.sqrt(len(day)) / len(g)); print(f"plain pandas: n {len(g)} (result {t['n']}) | today's range ${today:+.4f} (result {t['usd']:+.4f}) | as traded at 1 pt ${traded:+.4f} (result {R['beside']['ladder']['1.0']['usd']:+.4f}) "
          f"| mean points {np.mean(g):+.4f}, mean share {100 * np.mean(g / adr):+.4f}% | plain day-level SE ${se:.2f} (result {t['se_usd']:.2f}), normal 90% top ${today + 1.6449 * se:+.2f} (result {t['ci90'][1]:+.2f}; history {HIST_USD})")
    print('  exits (share): ' + ', '.join(f"{k} {float((Z.code == v).mean()):.1%}" for k, v in (('target', 1), ('stop', -1), ('time', 0))) + f" | trades a session {len(g) / d.nunique():.2f} | cells {Z.cell.value_counts().to_dict()} | long {int((Z.side > 0).sum())}, short {int((Z.side < 0).sum())}")
    print(f"  ADR20 of the traded days: min {adr.min():.0f}, quartiles {np.percentile(adr, 25):.0f} / {np.median(adr):.0f} / {np.percentile(adr, 75):.0f}, max {adr.max():.0f} | points a trade by ADR20 half: lower {np.mean(g[adr <= np.median(adr)]):+.2f}, upper {np.mean(g[adr > np.median(adr)]):+.2f}")
    B = bars('NQ', WARM, HELD[1], held=True); B = B[(B.trade_date >= pd.Timestamp(HELD[0]))].reset_index(drop=True); cash = B[(B.clock >= 571) & (B.clock <= 960)]
    per = cash.groupby('trade_date').agg(n=('close', 'size'), k=('contract', 'nunique'), thin=('thin', 'max')); full = B.groupby('trade_date').contract.nunique()
    print(f"  held-back bars: sessions {len(per)}, with the 15:59 bar {int((B.clock == 960).sum())}, cash bars a session min / median {int(per.n.min())} / {int(per.n.median())}, sessions under 380 cash bars {int((per.n < 380).sum())}, "
          f"thin-front sessions {int(per.thin.sum())}, sessions with two contracts {int((full > 1).sum())} (cash hours {int((per.k > 1).sum())})")
    j = cash.assign(j=(cash.close - cash.groupby('trade_date').close.shift()).abs()).nlargest(5, 'j'); a20 = Z.groupby('trade_date').adr.first()
    print('  largest one-minute close-to-close moves in cash hours (date, clock, points, share of ADR20): ' + '; '.join(f"{str(r.trade_date)[:10]} {int(r.clock) // 60:02d}:{int(r.clock) % 60 - 1:02d} {r.j:.0f} ({r.j / a20.get(r.trade_date, np.nan):.2f})" for r in j.itertuples()))
    td = set(pd.to_datetime(Z.trade_date)); two = set(full[full > 1].index); thin = set(per[per.thin.astype(bool)].index)
    print(f"  trades on a two-contract session {len([x for x in pd.to_datetime(Z.trade_date) if x in two])}, on a thin-front session {len([x for x in pd.to_datetime(Z.trade_date) if x in thin])} | sessions with a completed cash day but no trade {len(set(per.index) - td)}")
    w = Z.assign(usd=2 * (g - 1.0)).reindex(Z.assign(a=np.abs(g)).a.sort_values(ascending=False).index[:8])
    print('  largest trades by points (date, range, side, how it ended, points, ADR20): ' + '; '.join(f"{str(r.trade_date)[:10]} {r.cell} {'L' if r.side > 0 else 'S'} {int(r.code):+d} {r.gross:+.1f} ({r.adr:.0f})" for r in w.itertuples()))


def selftest():
    res = []; res.append(('verdict: p under 0.05 = held up', verdict(0.03, [2.0, 60.0]) == 'HELD UP ON ITS OWN'))
    res.append(('verdict: interval wholly below zero = clearly negative', verdict(0.99, [-70.0, -5.0]) == 'CLEARLY NEGATIVE'))
    res.append(('verdict: interval top under history = weaker', verdict(0.60, [-40.0, 20.0]) == 'WEAKER THAN ITS HISTORY'))
    res.append(('verdict: interval holds zero and history = not told apart', verdict(0.20, [-10.0, 50.0]) == 'NOT TOLD APART' and verdict(0.20, [-10.0, 24.66]) == 'NOT TOLD APART'))
    Z = pd.DataFrame(dict(trade_date=pd.to_datetime(['2025-06-02', '2025-06-02', '2026-06-12', '2026-06-15', '2026-09-01']), ns=[1, 2, 3, 4, 5], cell=['ON_BO', 'IB_BO', 'ON_BO', 'ON_BO', 'IB_BO'],
                          m=[572, 630, 574, 573, 700], gross=[41.0, -9.0, -11.0, 101.0, -19.0], adr=[400.0, 400.0, 500.0, 500.0, 500.0], side=[1.0, -1.0, 1.0, 1.0, -1.0]))
    b = beside(Z, SPLIT); e = b['entry_time']; p = b['parts']
    res.append(('as-traded ladder: 2 x (points - cost)', abs(b['ladder']['1.0']['usd'] - 2 * (20.6 - 1)) < 1e-9 and abs(b['ladder']['4.0']['usd'] - 2 * (20.6 - 4)) < 1e-9))
    res.append(('entry before 09:35 = break bar starting 09:33 or earlier', e['overnight range, in before 09:35'][0] == 2 and e['overnight range, in from 09:35'][0] == 1 and abs(e['overnight range, in before 09:35'][1] - 140.0) < 1e-9))
    res.append(('the two parts split at 2026-06-15', p['sealed year'][0] == 3 and p['months after'][0] == 2 and abs(p['months after'][1] - 80.0) < 1e-9))
    res.append(('worst stretch: the deepest fall from a running peak', abs(b['worst_stretch_usd'] - (-44.0)) < 1e-9 and abs(b['total_usd'] - 196.0) < 1e-9))
    done = pd.DatetimeIndex(pd.to_datetime(['2025-06-02', '2026-06-15'])); c = cut(Z.assign(gross=[41.0, np.nan, -11.0, 101.0, -19.0]), '2025-05-17', '2026-12-04', done)
    res.append(('cut: completed sessions inside the window with a result', list(c.ns) == [1, 4]))
    n = 40; ns = np.arange(n) * 60; o = np.full(n, 100.0); h = o + 1; l = o - 1; cl = o.copy()
    h[5] = 111.0; cl[5] = 110.0; o[6] = 110.5; h[6] = 112.0; l[6] = 109.0; cl[6] = 111.0     # break of the high at bar 5; entry 110.5 at bar 6; far edge (low) 90 -> D 20.5, target 131.0, stop 105.25 (grid, away)
    o[7:] = 111.0; h[7:] = 112.0; l[7:] = 110.0; cl[7:] = 111.0; l[9] = 105.0                  # the stop trades at bar 9
    B = pd.DataFrame(dict(ns=ns, open=o, high=h, low=l, close=cl)); T1 = pd.DataFrame(dict(ns=[ns[5]], end_ns=[ns[-1]], H=[110.0], L=[90.0], side=[1.0]))
    g, cd = rewalk(B, T1); res.append(('re-walk: a long stopped a quarter of D back, on the grid away from the entry', abs(g[0] - (105.25 - 110.5)) < 1e-9 and cd[0] == -1))
    B2 = B.copy(); B2.loc[9, 'low'] = 110.0; B2.loc[12, 'open'] = 133.0; B2.loc[12, 'high'] = 134.0; B2.loc[12, 'low'] = 132.0; g, cd = rewalk(B2, T1)
    res.append(('re-walk: a bar that opens beyond the target fills at its open', abs(g[0] - (133.0 - 110.5)) < 1e-9 and cd[0] == 1))
    B3 = B.copy(); B3.loc[9, 'low'] = 110.0; g, cd = rewalk(B3, T1); res.append(('re-walk: neither touched = out at the last close', abs(g[0] - 0.5) < 1e-9 and cd[0] == 0))
    o_ = odds(19.5); res.append(('odds: with no edge, 5% held up and 5% clearly negative; rows sum to 1', abs(o_['0.0'][0] - 0.05) < 2e-3 and abs(o_['0.0'][3] - 0.05) < 2e-3 and all(abs(sum(v) - 1) < 1e-9 for v in o_.values())))
    try:
        bars('NQ', '2024-01-02', '2025-05-17', held=False); res.append(('bars after 2025-05-16 are refused outside the spend', False))
    except AssertionError:
        res.append(('bars after 2025-05-16 are refused outside the spend', True))
    for name, okk in res:
        print('ok  ' if okk else 'FAIL', name)
    print(f'{sum(okk for _, okk in res)} of {len(res)}'); sys.exit(0 if all(okk for _, okk in res) else 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run', 'audit']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go), 'audit': audit}[a.stage]()


if __name__ == '__main__':
    main()
