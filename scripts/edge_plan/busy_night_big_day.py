"""Row 324 (docs/BUSY_NIGHT_BIG_DAY_PREREG_20261205.md): does a busier night lead to a bigger cash session, and does the day's break trade pay more after one?
User 2026-12-05 about 19:30: "I just wish we could figure out a pattern of events prove. A higher probability that lead to large up or down moves. We just
dont have it. Also the busier overnight may lead to busier rth / But using it effectively".

Reading, known at 09:30: the night's volume (18:00-09:29) ranked against the same span of the prior 60 traded, non-thin sessions (row 321's rank, unchanged).
BUSY = rank 2/3 or higher, QUIET = 1/3 or lower (fixed in advance, no cut taken from the data).
T1 (size): the cash session's range as a share of ADR20, BUSY minus QUIET.     T2, T3 (use): dollars a trade of row 322's with-the-break quarter-stop trade
(overnight range broken in cash hours; IB broken), on-grid fills as in row 323, BUSY minus QUIET.
Stages: selftest | describe (counts only) | audit (ranks by plain loops, no outcome) | screen (logs its look first) | recount (ranges and trades by plain loops).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import globex_break_run as GBR  # noqa: E402
import good_list as G  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import range_traverse as RT  # noqa: E402

Q, NAN = V.Q, float('nan')
FAMILY = CLAIM = 'busy_night_big_day_20261205'; PREREG = 'docs/BUSY_NIGHT_BIG_DAY_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'busy_night_big_day')
WINDOW = V.WINDOWS['calib']; HALF, LATE, ADR_NOW = V.HALVES_AT['calib'], '2023-01-01', 910.4
M_OPEN, CUTS, BIG_Q, CELLS, SD_USD, ALPHA = 930, (1 / 3, 2 / 3), 0.75, ('ON_BO', 'IB_BO'), {'ON_BO': 500.0, 'IB_BO': 432.0}, 0.10
RT_EVENTS = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'range_traverse', 'events_{r}.parquet')


def grp(rank):
    r = np.asarray(rank, float); return np.where(r >= CUTS[1], 'BUSY', np.where(r <= CUTS[0], 'QUIET', np.where(np.isfinite(r), 'MID', 'NONE')))


def days_table(B, adr=None):
    """One row per full session (row 322's session filter): the night's volume rank at 09:30 (no cash bar used), and the outcomes: the cash range, the first
    hour's range, the night's range, the night's and the cash session's net move, all as shares of ADR20."""
    sm, SS = G.sessions(B); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    if adr is None:
        a20 = Q.adr20(B); adr = dict(zip(a20.index.to_numpy(), a20.to_numpy(float)))
    rows = []
    for s in SS:
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not s['ok'] or s['thin'] or len(r) < RT.FULL or len(on) < RT.ON_MIN or not (np.isfinite(A) and A > 0):
            continue
        ib = r[sm[r] < 630]
        rows.append(dict(trade_date=pd.Timestamp(s['td']), adr=float(A), rr=float((h[r].max() - l[r].min()) / A), onr=float((h[on].max() - l[on].min()) / A), ibr=float((h[ib].max() - l[ib].min()) / A) if len(ib) else NAN,
                         on_net=float((c[on[-1]] - o[on[0]]) / A), rth_net=float((c[r[-1]] - o[r[0]]) / A)))
    T = pd.DataFrame(rows); days, cum, thin = OBQ.volume_table(B)
    T['rank'] = OBQ.busy_rank(days, cum, thin, T.trade_date, np.full(len(T), M_OPEN), None)[0]; T['prev_rr'] = T.rr.shift(1); T['g'] = grp(T['rank'])
    return T


def third(x):
    x = np.asarray(x, float); q = np.nanquantile(x, [1 / 3, 2 / 3]); return np.where(x >= q[1], 'HIGH', np.where(x <= q[0], 'LOW', np.where(np.isfinite(x), 'MID', 'NONE')))


def break_trades(B, root, T):
    """Row 322's events (overnight range and IB broken in cash hours), traded with the break at the quarter stop with row 323's on-grid fills."""
    R = pd.read_parquet(RT_EVENTS.format(r=root)); R = R[R.cell.isin(CELLS)]; Z = GBR.trades(B, R)
    return Z.merge(T[['trade_date', 'rank', 'g', 'onr']], on='trade_date', how='inner')


def describe():
    """COUNTS ONLY: sessions in each group and the power of the three tests. No range after 09:30 and no trade result is printed or saved here."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); T = days_table(B); T[['trade_date', 'adr', 'rank', 'g']].to_parquet(os.path.join(OUT, f'ranks_{root}.parquet')); R = pd.read_parquet(RT_EVENTS.format(r=root)); del B
        n = T.g.value_counts().to_dict(); late = T[T.trade_date >= pd.Timestamp(LATE)].g.value_counts().to_dict(); ev = {c: R[R.cell == c].merge(T[['trade_date', 'g']], on='trade_date').g.value_counts().to_dict() for c in CELLS}
        res[root] = dict(sessions=int(len(T)), groups=n, late=late, events=ev); print(f'{root}: {len(T)} sessions | groups {n} | 2023-25 {late} | events {ev}', flush=True)
        if root == 'NQ':
            for c in CELLS:
                se = SD_USD[c] * np.sqrt(1 / ev[c]['BUSY'] + 1 / ev[c]['QUIET']); res[f'power_{c}'] = dict(se=float(se), found_80pct_usd=float(2.80 * se)); print(f'POWER {c}: a busy-minus-quiet gap of ${2.80 * se:.0f} a trade is found 80% of the time (spread a trade about ${SD_USD[c]:.0f})')
    json.dump(res, open(os.path.join(OUT, 'describe.json'), 'w'), indent=1)


def audit(n=200):
    """No outcome: the stored night-volume ranks of random sessions against the plain-loop recount."""
    bad = 0
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); T = pd.read_parquet(os.path.join(OUT, f'ranks_{root}.parquet')); m = OBQ.sm(B.clock.to_numpy()); ok = (m >= 1) & (m <= 1380)
        byday = {d: (g.m.to_numpy(), g.volume.to_numpy(float)) for d, g in B[ok].assign(m=m[ok]).groupby('trade_date')}; order = sorted(byday); thin = B.groupby('trade_date').thin.first().to_dict(); pick = T.sample(n, random_state=324_007)
        r = np.array([OBQ.plain_rank(byday, order, thin, row.trade_date, M_OPEN, None) for row in pick.itertuples()]); s = pick['rank'].to_numpy(float); eq = int(((np.abs(r - s) < 1e-12) | (np.isnan(r) & np.isnan(s))).sum())
        bad += n - eq; print(f'{root}: {eq} of {n} night-volume ranks equal the plain-loop recount', flush=True); del B
    sys.exit(1 if bad else 0)


def look_once(name, tests, label, notes):
    mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/busy_night_big_day.py', prereg=PREREG,
                                                 claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def size_block(T):
    """The size outcomes by group. big = a cash range in the top quarter of all sessions (as a share of ADR20)."""
    b, q = (T.g == 'BUSY').to_numpy(), (T.g == 'QUIET').to_numpy(); late = (T.trade_date >= pd.Timestamp(LATE)).to_numpy(); cut = float(T.rr.quantile(BIG_Q)); big = (T.rr >= cut).to_numpy(); out = dict(big_cut=cut, base_big=float(big.mean()))
    for name, col in (('cash range', 'rr'), ('first hour range', 'ibr')):
        x = T[col].to_numpy(float); ok = np.isfinite(x); t = OBQ.diff_test(x[ok], b[ok], q[ok], T.trade_date.to_numpy()[ok])
        out[name] = dict(busy=float(x[b & ok].mean()), mid=float(x[(T.g == 'MID').to_numpy() & ok].mean()), quiet=float(x[q & ok].mean()), diff=t['diff'], ci90=t['ci90'], p_two=t['p_two'], ratio=float(x[b & ok].mean() / x[q & ok].mean()),
                         late=[float(x[b & ok & late].mean()), float(x[q & ok & late].mean())], n=t['n'])
    out['p_big'] = {g: [int((T.g == g).sum()), float(big[(T.g == g).to_numpy()].mean())] for g in ('BUSY', 'MID', 'QUIET')}; out['p_big_late'] = {g: float(big[(T.g == g).to_numpy() & late].mean()) for g in ('BUSY', 'MID', 'QUIET')}
    pv = third(T.prev_rr); out['by_prior_day'] = {p: {g: [int(((pv == p) & (T.g == g)).sum()), float(T.rr[(pv == p) & (T.g == g)].mean()), float(big[(pv == p) & (T.g == g).to_numpy()].mean())] for g in ('BUSY', 'MID', 'QUIET')} for p in ('HIGH', 'MID', 'LOW')}
    ov = third(T.onr); out['by_night_range'] = {p: [int((ov == p).sum()), float(T.rr[ov == p].mean()), float(big[ov == p].mean())] for p in ('HIGH', 'MID', 'LOW')}
    sg = np.sign(T.on_net.to_numpy()); carry = (T.rth_net.to_numpy() * sg); okc = sg != 0; out['direction'] = {}
    for g in ('BUSY', 'MID', 'QUIET', 'ALL'):
        k = okc & ((T.g == g).to_numpy() if g != 'ALL' else True); p, ci, _ = V.p_one(carry[k], T.trade_date.to_numpy()[k]); out['direction'][g] = dict(n=int(k.sum()), same_way=float((carry[k] > 0).mean()), carry_adr=float(carry[k].mean()), ci90=ci, p_one=float(p))
    return out


def trade_block(Z):
    out = {}
    for cell in CELLS:
        X = Z[Z.cell == cell]; x = GBR.net(X); b, q, m = (X.g == 'BUSY').to_numpy(), (X.g == 'QUIET').to_numpy(), (X.g == 'MID').to_numpy(); late = (X.trade_date >= pd.Timestamp(LATE)).to_numpy(); t = OBQ.diff_test(x, b, q, X.trade_date.to_numpy()); u = 2 * ADR_NOW * x
        f = lambda k: dict(n=int(k.sum()), usd=GBR.usd(x[k]), target=float((X.code.to_numpy()[k] > 0).mean()), stop=float((X.code.to_numpy()[k] < 0).mean()), late=GBR.usd(x[k & late]), n_late=int((k & late).sum()), median=float(np.median(u[k])))   # noqa: E731
        hh = (X.trade_date < pd.Timestamp(HALF)).to_numpy(); ov = third(X.onr)
        out[cell] = dict(all=f(np.ones(len(X), bool)), busy=f(b), mid=f(m), quiet=f(q), diff_usd=2 * ADR_NOW * t['diff'], ci90=[2 * ADR_NOW * v for v in t['ci90']], p_two=t['p_two'], found_80pct_usd=2 * ADR_NOW * t['mde80'],
                         halves_diff=[GBR.usd(x[b & hh]) - GBR.usd(x[q & hh]), GBR.usd(x[b & ~hh]) - GBR.usd(x[q & ~hh])], late_diff=GBR.usd(x[b & late]) - GBR.usd(x[q & late]), share_of_total_from_busy=float(u[b].sum() / u.sum()) if u.sum() > 0 else NAN,
                         by_night_range={p: [int((ov == p).sum()), GBR.usd(x[ov == p])] for p in ('HIGH', 'MID', 'LOW')})
    return out


def screen():
    res = {}; look_once('screen', 3, 'Row 324: the night volume rank at 09:30 against the cash session range (size), and against the with-the-break quarter-stop trade of row 322 (overnight range, IB), busy third minus quiet third', dict(cuts=list(CUTS), m_open=M_OPEN, cells=list(CELLS)))
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); T = days_table(B); Z = break_trades(B, root, T); T.to_parquet(os.path.join(OUT, f'days_{root}.parquet')); Z.to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); res[root] = dict(size=size_block(T), trades=trade_block(Z)); del B
    hp = GBR.holm([res['NQ']['trades'][c]['p_two'] for c in CELLS])
    for root in ('NQ', 'ES'):
        s = res[root]['size']; r = s['cash range']; print(f"\n=== {root} SIZE: cash range / ADR20 BUSY {r['busy']:.3f}, MID {r['mid']:.3f}, QUIET {r['quiet']:.3f} | diff {r['diff']:+.3f} [{r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p_two']:.4f} | ratio {r['ratio']:.2f} | 2023-25 {r['late'][0]:.3f} vs {r['late'][1]:.3f} | n {r['n']}")
        h1 = s['first hour range']; print(f"   first hour: BUSY {h1['busy']:.3f} vs QUIET {h1['quiet']:.3f} (ratio {h1['ratio']:.2f}, p {h1['p_two']:.4f}) | big day = cash range >= {s['big_cut']:.3f} ADR20 (top quarter): " + ', '.join(f'{g} {100 * v[1]:.1f}% (n {v[0]})' for g, v in s['p_big'].items()) + ' | 2023-25 ' + ', '.join(f'{g} {100 * v:.1f}%' for g, v in s['p_big_late'].items()))
        for p, d in s['by_prior_day'].items():
            print(f'   prior day {p}: ' + ', '.join(f'{g} range {v[1]:.3f}, big {100 * v[2]:.0f}% (n {v[0]})' for g, v in d.items()))
        print('   by the night RANGE third: ' + ', '.join(f'{p} range {v[1]:.3f}, big {100 * v[2]:.0f}% (n {v[0]})' for p, v in s['by_night_range'].items()))
        print('   direction, cash move in the way of the night move: ' + ', '.join(f"{g} same way {100 * v['same_way']:.1f}%, carry {v['carry_adr']:+.4f} [{v['ci90'][0]:+.4f}, {v['ci90'][1]:+.4f}] (n {v['n']})" for g, v in s['direction'].items()))
        for k, c in enumerate(CELLS):
            t = res[root]['trades'][c]; g = lambda a: f"${t[a]['usd']:+.2f} (n {t[a]['n']}, target {100 * t[a]['target']:.1f}%, stop {100 * t[a]['stop']:.1f}%, median {t[a]['median']:+.0f}, 2023-25 {t[a]['late']:+.2f} n {t[a]['n_late']})"   # noqa: E731
            print(f"   {c}: BUSY {g('busy')} | MID {g('mid')} | QUIET {g('quiet')} | ALL {g('all')}")
            print(f"      diff ${t['diff_usd']:+.2f} [{t['ci90'][0]:+.2f}, {t['ci90'][1]:+.2f}] p {t['p_two']:.3f}" + (f' Holm {hp[k]:.3f}' if root == 'NQ' else '') + f" | found 80% from ${t['found_80pct_usd']:.0f} | halves {t['halves_diff'][0]:+.2f} / {t['halves_diff'][1]:+.2f} | 2023-25 {t['late_diff']:+.2f} | busy third's share of the total {t['share_of_total_from_busy']:.2f} | by night range " + ', '.join(f'{p} {v[1]:+.2f} (n {v[0]})' for p, v in t['by_night_range'].items()))
    res['holm'] = dict(zip(CELLS, hp)); json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def rigor():
    """After look 935, description only: how solid the direction lean is (the cash session against the night's move after a busy night, with it after a
    quiet one). Entry at the 09:35 open (after the app's opening dead zone), out at 10:29 / 11:59 / 15:59 closes; halves, 2023-25, years, concentration."""
    look_once('rigor', 0, 'Row 324 rigor (no verdict): the cash session move in the direction of the night move by busy / quiet group, entry 09:35, three exits, halves, years, concentration', dict(groups=['BUSY', 'QUIET'], exits=[630, 720, 960]))
    res = {}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); T = pd.read_parquet(os.path.join(OUT, f'days_{root}.parquet')).set_index('trade_date'); sm, SS = G.sessions(B); o, c = B.open.to_numpy(float), B.close.to_numpy(float); rows = []
        for s in SS:
            td = pd.Timestamp(s['td'])
            if td not in T.index:
                continue
            r = s['r']; m = sm[r]; e = r[m >= 575]
            if not len(e) or sm[e[0]] != 575:
                continue
            px = lambda end: float(c[r[m < end][-1]])                                # noqa: E731
            rows.append(dict(trade_date=td, g=T.g[td], adr=T.adr[td], sg=np.sign(T.on_net[td]), on_abs=abs(T.on_net[td]), k1030=(px(630) - o[e[0]]) / T.adr[td], k1200=(px(720) - o[e[0]]) / T.adr[td], k1559=(px(960) - o[e[0]]) / T.adr[td]))
        D = pd.DataFrame(rows); D = D[D.sg != 0]; del B; res[root] = {}
        for g, side, name in (('BUSY', -1.0, 'fade the night after a BUSY night'), ('QUIET', 1.0, 'follow the night after a QUIET night')):
            X = D[D.g == g]; d = X.trade_date; hh = (d < pd.Timestamp(HALF)).to_numpy(); lt = (d >= pd.Timestamp(LATE)).to_numpy(); out = {}
            for col in ('k1030', 'k1200', 'k1559'):
                x = side * (X[col] * X.sg).to_numpy(float) - Q.COST / ADR_NOW; p, ci, _ = V.p_one(x, d.to_numpy()); u = np.sort(2 * ADR_NOW * x)[::-1]; yr = d.dt.year.to_numpy()
                out[col] = dict(n=int(len(x)), usd=GBR.usd(x), ci90=[2 * ADR_NOW * ci[0], 2 * ADR_NOW * ci[1]], p_one=float(p), win=float((x > 0).mean()), halves=[GBR.usd(x[hh]), GBR.usd(x[~hh])], late=[int(lt.sum()), GBR.usd(x[lt])],
                                years_pos=int(sum(GBR.usd(x[yr == y]) > 0 for y in sorted(set(yr)))), years=int(len(set(yr))), top5_share=float(u[:5].sum() / u.sum()) if u.sum() > 0 else NAN, without_best20=float(u[20:].mean()), sd_usd=float(np.std(2 * ADR_NOW * x)),
                                by_year={str(y): round(GBR.usd(x[yr == y]), 1) for y in sorted(set(yr))})
            big = (X.on_abs >= X.on_abs.median()).to_numpy(); x = side * (X.k1559 * X.sg).to_numpy(float) - Q.COST / ADR_NOW; out['by_night_move'] = dict(larger=[int(big.sum()), GBR.usd(x[big])], smaller=[int((~big).sum()), GBR.usd(x[~big])]); res[root][g] = out
            print(f'\n{root} {name} (entry 09:35 open, 1 MNQ at ADR20 910.4, after costs):')
            for col, lab in (('k1030', 'out 10:29'), ('k1200', 'out 11:59'), ('k1559', 'out 15:59')):
                r = out[col]; print(f"   {lab}: ${r['usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.3f} | wins {100 * r['win']:.1f}% | halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | 2023-25 {r['late'][1]:+.2f} (n {r['late'][0]}) | years above zero {r['years_pos']} of {r['years']} "
                                 f"| top 5 days {r['top5_share']:.2f} of the total | without best 20 {r['without_best20']:+.2f} | spread ${r['sd_usd']:.0f} | n {r['n']}")
            print('   by year (15:59): ' + ', '.join(f'{y} {v:+.0f}' for y, v in out['k1559']['by_year'].items()) + f" | night move larger half {out['by_night_move']['larger'][1]:+.2f} (n {out['by_night_move']['larger'][0]}), smaller half {out['by_night_move']['smaller'][1]:+.2f}", flush=True)
    json.dump(res, open(os.path.join(OUT, 'rigor.json'), 'w'), indent=1, default=float)


def split():
    """After looks 935 / 936, description only: is the direction lean about the night's direction, or only the market's drift? The cash session's own move
    (09:30 open to 15:59 close, LONG, one MNQ at ADR20 910.4 before costs) by group and by whether the night was up or down."""
    look_once('split', 0, 'Row 324 (no verdict): cash session move long, by busy / quiet group and by the direction of the night move; always-long benchmark per group', dict(groups=['BUSY', 'MID', 'QUIET']))
    for root in ('NQ', 'ES'):
        T = pd.read_parquet(os.path.join(OUT, f'days_{root}.parquet')); late = T.trade_date >= pd.Timestamp(LATE); u = 2 * ADR_NOW * T.rth_net; print(f'\n{root}: cash session move, LONG, dollars on one MNQ at ADR20 910.4 before costs')
        for g in ('BUSY', 'MID', 'QUIET'):
            k = T.g == g; up, dn = k & (T.on_net > 0), k & (T.on_net < 0); p, ci, _ = V.p_one(u[k].to_numpy(), T.trade_date[k].to_numpy()); f = lambda m: f"{u[m].mean():+.0f} (n {int(m.sum())}, up {100 * (u[m] > 0).mean():.0f}%; 2023-25 {u[m & late].mean():+.0f})"   # noqa: E731
            dt = OBQ.diff_test(u.to_numpy(), up.to_numpy(), dn.to_numpy(), T.trade_date.to_numpy())
            print(f"   {g}: always long {f(k)} [{2 * ADR_NOW * 0 + ci[0]:+.0f}, {ci[1]:+.0f}] | night UP {100 * up.sum() / k.sum():.0f}% of nights -> {f(up)} | night DOWN -> {f(dn)} | up minus down {dt['diff']:+.0f} [{dt['ci90'][0]:+.0f}, {dt['ci90'][1]:+.0f}] p {dt['p_two']:.3f}", flush=True)


def equal_risk():
    """After look 935, description only: the same break trades sized so every trade risks the same dollars (result in R = the entry-to-stop distance, costs
    scaled to the day's own range), against the fixed one-contract dollars. Says whether sizing by the range is a use of the size reading."""
    look_once('equal_risk', 0, 'Row 324 (no verdict): the cash-hours break trades in R multiples (equal dollars risked a trade) by busy / quiet night, against one-contract dollars', dict(cells=list(CELLS)))
    for root in ('NQ', 'ES'):
        Z = pd.read_parquet(os.path.join(OUT, f'trades_{root}.parquet')); print(f'\n{root}:')
        for cell in CELLS:
            X = Z[Z.cell == cell]; R = ((X.gross - Q.COST * X.adr / ADR_NOW) / X.risk).to_numpy(float); x = GBR.net(X); d = X.trade_date; p, ci, _ = V.p_one(R, d.to_numpy()); hh = (d < pd.Timestamp(HALF)).to_numpy(); lt = (d >= pd.Timestamp(LATE)).to_numpy()
            srt = np.sort(R)[::-1]; yr = d.dt.year.to_numpy(); line = f"   {cell}: mean {R.mean():+.3f} R [{ci[0]:+.3f}, {ci[1]:+.3f}] p {p:.4f} | per-trade ratio mean / spread: R {R.mean() / R.std():.3f} vs one-contract dollars {x.mean() / x.std():.3f} | halves {R[hh].mean():+.3f} / {R[~hh].mean():+.3f} | 2023-25 {R[lt].mean():+.3f} "
            line += f"| years above zero {int(sum(R[yr == y].mean() > 0 for y in set(yr)))} of {len(set(yr))} | without best 20 {srt[20:].mean():+.3f} | median risk today ${2 * ADR_NOW * (X.risk / X.adr).median():.0f}"; print(line)
            print('      by night: ' + ', '.join(f"{g} {R[(X.g == g).to_numpy()].mean():+.3f} R (risk ${2 * ADR_NOW * (X.risk / X.adr)[X.g == g].median():.0f}, n {int((X.g == g).sum())}; 2023-25 {R[(X.g == g).to_numpy() & lt].mean():+.3f})" for g in ('BUSY', 'MID', 'QUIET')), flush=True)


def recount(n=200):
    """After the look: the cash and night ranges of random sessions from the raw bars, and the trades bar by bar."""
    B = V.frame('NQ', 'calib'); T = pd.read_parquet(os.path.join(OUT, 'days_NQ.parquet')); sm = (B.clock.to_numpy() - 1) % 1440; Bx = B.assign(sm=sm); good = 0; pick = T.sample(n, random_state=324_008)
    for row in pick.itertuples():
        g = Bx[Bx.trade_date == row.trade_date]; r = g[(g.sm >= 570) & (g.sm < 960)]; on = g[(g.sm >= 1080) | (g.sm < 570)]; ib = r[r.sm < 630]
        good += int(abs((r.high.max() - r.low.min()) / row.adr - row.rr) < 1e-9 and abs((on.high.max() - on.low.min()) / row.adr - row.onr) < 1e-9 and abs((ib.high.max() - ib.low.min()) / row.adr - row.ibr) < 1e-9
                    and abs((r.close.iloc[-1] - r.open.iloc[0]) / row.adr - row.rth_net) < 1e-9 and abs((on.close.iloc[-1] - on.open.iloc[0]) / row.adr - row.on_net) < 1e-9)
    print(f'{good} of {n} sessions: ranges and net moves equal the plain recount', flush=True); bad = n - good
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); Z = pd.read_parquet(os.path.join(OUT, 'trades_NQ.parquet'))
    for cell in CELLS:
        pk = Z[Z.cell == cell].sample(300, random_state=324_009); ok = 0
        for row in pk.itertuples():
            a = int(np.searchsorted(ns, row.ns)) + 1; b = int(np.searchsorted(ns, row.end_ns)) + 1; r = GBR.plain_trade(o, h, l, c, a, b, int(row.d), float(row.H if row.d == 1 else row.L), GBR.F, True); ok += int(r is not None and r[0] == row.code and abs(r[1] - row.gross) < 1e-9)
        bad += 300 - ok; print(f'{cell}: {ok} of 300 trades equal the bar-by-bar recount', flush=True)
    sys.exit(1 if bad else 0)


def selftest():
    ok = []; ok.append(('groups: 2/3 and above BUSY, 1/3 and below QUIET, no rank NONE', list(grp([0.9, 2 / 3, 0.5, 1 / 3, 0.1, np.nan])) == ['BUSY', 'BUSY', 'MID', 'QUIET', 'QUIET', 'NONE']))
    days = pd.DatetimeIndex(pd.date_range('2020-01-01', periods=40)); vol = np.zeros((40, 1381)); vol[:, 100] = 100.0; vol[39, 100] = 200.0; vol[38, 1000] = 1e9; vol[37, 100] = 50.0; cum = np.cumsum(vol, axis=1); thin = np.zeros(40, bool)
    r = OBQ.busy_rank(days, cum, thin, days[[39, 37, 38, 10]], np.full(4, M_OPEN), None)[0]
    ok.append(('the busiest night of the last 60 ranks 1.0; volume after 09:30 is not counted', r[0] == 1.0 and abs(r[2] - 19.5 / 38) < 1e-9))
    ok.append(('the quietest night ranks 0.0; under 30 reference sessions gives no rank', r[1] == 0.0 and np.isnan(r[3])))
    over = {(1, 1200): (100, 110, 100, 101), (1, 600): (101, 103, 99, 102), (1, 800): (102, 102, 96, 97)}; B = RT.synth(over); B['trade_date'] = B.trade_date.to_numpy().astype('datetime64[ns]')
    T = days_table(B, {pd.Timestamp('2020-01-02').to_datetime64() + np.timedelta64(i, 'D'): 100.0 for i in range(3)}); t = T[T.trade_date == pd.Timestamp('2020-01-03')].iloc[0]
    ok.append(('cash range uses 09:30-15:59 only (103 - 96), the night range uses the night only (110 - 100)', abs(t.rr - 0.07) < 1e-12 and abs(t.onr - 0.10) < 1e-12))
    ok.append(('first hour range 09:30-10:29 (103 - 99); net moves: night flat, cash 0', abs(t.ibr - 0.04) < 1e-12 and abs(t.on_net) < 1e-12 and abs(t.rth_net - 0.0) < 1e-12))
    ok.append(('thirds of a reading', list(third([1, 2, 3, 4, 5, 6, np.nan])) == ['LOW', 'LOW', 'MID', 'MID', 'HIGH', 'HIGH', 'NONE']))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'{sum(bool(g) for _, g in ok)} of {len(ok)} checks pass'); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'audit': audit, 'screen': screen, 'recount': recount, 'rigor': rigor, 'split': split, 'equal_risk': equal_risk}[sys.argv[1]]()
