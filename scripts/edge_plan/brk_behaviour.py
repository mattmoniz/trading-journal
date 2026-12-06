"""Row 355 (docs/BRK_BEHAVIOUR_PREREG_20261206.md): how the phone's Brk reading behaves at 100 and at its low, and whether it helps the two proven trades.
User 2026-12-06: "Could the brk indicator help us? How long it spends at 100? Does it retrace back offen to 100... how does it behave at the low poing?"
Brk = register row 249: the chance that the next 2 hours trade beyond the high / low made so far in the part of the session (cash hours or the night). Every
historical reading to 2025-05-16 is rebuilt by the research script's own functions (t5a_break_inside.load / population / design) and scored with the frozen
model B as the phone does. Rows after 2025-05-16 are dropped before anything is computed.
Stages: selftest | probe (readings and counts, no outcome) | run (logs its look first) | audit (readings re-scored by the live function; trade timing recounted).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import roster_priority as RP  # noqa: E402
import target_extender as TE  # noqa: E402

sys.path.insert(0, os.path.join(RP.ROOT, 'scripts', 'stat_model')); sys.path.insert(0, os.path.join(RP.ROOT, 'scripts', 'stat_model', 'next_tests'))
import break_inside_live as BL  # noqa: E402
import t5a_break_inside as TB  # noqa: E402

FAMILY = CLAIM = 'brk_behaviour_20261206'; PREREG = 'docs/BRK_BEHAVIOUR_PREREG_20261206.md'; OUT = os.path.join(RP.ROOT, 'scratch', 'edge_plan', 'brk_behaviour')
HI, HALF, TH, NS, NAN = pd.Timestamp(RP.HI), '2023-01-01', 0.995, RP.NS, float('nan')
MIN_T1, MIN_T23 = 100, 200
EDGES = (0.0, 0.40, 0.60, 0.80, 0.95, TH, 1.0001); EDGE_NAMES = ('under 40', '40-60', '60-80', '80-95', '95-99', '100')


# ---------------------------------------------------------------- the readings (no outcome)
def score(X, F, k):
    mm = F['models'][k]; Z = X.reindex(columns=mm['cols'], fill_value=0.0).to_numpy(float); z = (Z - np.array(mm['mean'])) / np.array(mm['scale'])
    return 1.0 / (1.0 + np.exp(-(mm['intercept'] + z @ np.array(mm['coef']))))


def raw():
    """The research population up to 2025-05-16 with the frozen readings p (model B, the phone's) and pA; plus the bars (for the 2-hour labels only)."""
    m, st = TB.load('NQ'); m = m[m.trade_date <= HI].copy(); st = st[st.trade_date <= HI].copy()        # nothing after 2025-05-16 goes any further
    m, why = TB.population(m, st); X, _ = TB.design(m); F = json.load(open(BL.FROZEN)); cols = F['models']['B']['cols']
    extra = [c for c in X.columns if c.startswith('h_') and c not in cols]; bad = (X[extra].sum(1) > 0).to_numpy() if extra else np.zeros(len(X), bool)
    m['p'] = score(X, F, 'B'); m['pA'] = score(X, F, 'A'); bad |= ~np.isfinite(m.p.to_numpy(float)); why['hour_not_in_model_or_no_forecast'] = int(bad.sum())
    return m[~bad].reset_index(drop=True), st, X[~bad].reset_index(drop=True), F, why


KEEP = ['trade_date', 'contract', 'part', 'bar_ts', 'decision_ts', 'close', 'adr20', 'H', 'L', 'part_last_bar', 'pred_model', 'p', 'pA']


def readings():
    p = os.path.join(OUT, 'readings.parquet')
    if not os.path.exists(p):
        m, _, _, _, why = raw(); os.makedirs(OUT, exist_ok=True); m[KEEP].to_parquet(p); json.dump(why, open(os.path.join(OUT, 'readings_info.json'), 'w'))
    return pd.read_parquet(p)


def mins(x):
    return pd.DatetimeIndex(x).as_unit('ns').asi8 // NS


def behaviour(t, p, cut, clock):
    """One part of one day. t = decision minutes (sorted), p = readings, cut = the 2-hours-left minute, clock = ET minute of each reading.
    Returns (readings, share at 100, shown minutes at 100, shown minutes), spells [(minutes, ended, start clock)], comebacks [(wait or NaN, room, clock)], low (p, clock, wait or NaN, room)."""
    n = len(p); hot = p >= TH; end = np.r_[t[1:], max(cut, t[-1])]; dur = np.maximum(end - t, 0); spells, back = [], []; i = 0
    while i < n:
        if not hot[i]:
            i += 1; continue
        j = i
        while j + 1 < n and hot[j + 1]:
            j += 1
        ended = j + 1 < n; spells.append((float((t[j + 1] if ended else max(cut, t[j])) - t[i]), ended, int(clock[i])))
        if ended:
            nx = np.flatnonzero(hot[j + 1:]); back.append((float(t[j + 1 + nx[0]] - t[j + 1]) if len(nx) else NAN, float(cut - t[j + 1]), int(clock[j + 1])))
        i = j + 1
    k = int(np.argmin(p)); nx = np.flatnonzero(hot[k + 1:])
    return (n, float(hot.mean()), float(dur[hot].sum()), float(dur.sum())), spells, back, (float(p[k]), int(clock[k]), float(t[k + 1 + nx[0]] - t[k]) if len(nx) else NAN, float(cut - t[k]))


def describe(R, part):
    G = R[R.part == part]; day, SP_, BK, LW = [], [], [], []
    et = pd.DatetimeIndex(G.decision_ts).tz_convert('America/New_York'); G = G.assign(tm=mins(G.decision_ts), ck=np.asarray(et.hour * 60 + et.minute), cutm=mins(G.part_last_bar) + 1 - 120)
    for _, g in G.groupby('trade_date', sort=True):
        g = g.sort_values('tm'); a, s, b, lw = behaviour(g.tm.to_numpy(), g.p.to_numpy(float), int(g.cutm.iloc[0]), g.ck.to_numpy()); day.append(a); SP_ += s; BK += b; LW.append(lw)
    D = np.array(day, float); sp = np.array([x[0] for x in SP_]); bk = np.array(BK, float).reshape(-1, 3); lw = np.array(LW, float); q = lambda x, k: float(np.nanpercentile(x, k))   # noqa: E731
    within = lambda A, w: float((A[A[:, 1] >= w, 0] <= w).mean()) if (A[:, 1] >= w).any() else NAN   # noqa: E731   NaN wait (never back) counts as not back
    lk = lw[:, [2, 3]]
    return dict(days=int(len(D)), readings=int(D[:, 0].sum()), readings_a_day=q(D[:, 0], 50), share_readings_100=float((G.p >= TH).mean()), shown_100_share=float(D[:, 2].sum() / D[:, 3].sum()),
                shown_100_min_a_day=[q(D[:, 2], 25), q(D[:, 2], 50), q(D[:, 2], 75)], shown_min_a_day=q(D[:, 3], 50), days_never_100=float((D[:, 2] == 0).mean()),
                spells_a_day=float(len(sp) / len(D)), spell_min=[q(sp, 50), q(sp, 75), q(sp, 90)],
                comebacks=int(len(bk)), back_30=within(bk, 30), back_60=within(bk, 60), back_120=within(bk, 120), back_ever=float(np.isfinite(bk[:, 0]).mean()), back_wait_med=q(bk[:, 0], 50),
                low=[q(lw[:, 0], 25), q(lw[:, 0], 50), q(lw[:, 0], 75)], low_clock=[q(lw[:, 1], 25), q(lw[:, 1], 50), q(lw[:, 1], 75)], low_back_60=within(lk, 60), low_back_120=within(lk, 120),
                low_back_ever=float(np.isfinite(lk[:, 0]).mean()), p_quart=[q(G.p, 10), q(G.p, 25), q(G.p, 50), q(G.p, 75)])


# ---------------------------------------------------------------- the two trades against the readings
def trades(R):
    """Each trade of the two books inside the readings' window, with its latest cash-hours reading at the entry and (break and run) the first reading under 100 /
    under the usual rate while the trade is open. The remainder columns (u1, u2) and usd are OUTCOMES: only `run` and the self-test read them."""
    B = RP.bars(); ns, cl, op = B.ns.to_numpy(), B.close.to_numpy(float), B.open.to_numpy(float); lo_day = R.trade_date.min(); base = json.load(open(BL.FROZEN))['base_rate']['RTH']
    return _trades(R, ns, cl, op, pd.read_parquet(RP.BR_BOOK), pd.read_parquet(RP.SO_BOOK), lo_day, base)


def _trades(R, ns, cl, op, Z, E, lo_day, base):
    RT = R[R.part == 'RTH'].copy(); RT['r_ns'] = pd.DatetimeIndex(RT.bar_ts).as_unit('ns').asi8; i = np.minimum(np.searchsorted(ns, RT.r_ns.to_numpy()), len(ns) - 1)
    RT['same'] = (ns[i] == RT.r_ns.to_numpy()) & (np.abs(cl[i] - RT.close.to_numpy(float)) < 1e-9); info = dict(rth_readings=int(len(RT)), on_the_books_contract=float(RT.same.mean()))
    by = {pd.Timestamp(d): (g.r_ns.to_numpy(), g.p.to_numpy(float), g.close.to_numpy(float)) for d, g in RT[RT.same].sort_values('r_ns').groupby('trade_date')}
    Z = Z.copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= lo_day) & (Z.day <= HI)].reset_index(drop=True)
    i0 = np.searchsorted(ns, Z.ns.to_numpy()) + 1; ix = i0 + Z.held.to_numpy(int) - 1; info['br_entry_is_next_open'] = float((np.abs(op[i0] - Z.entry.to_numpy(float)) < 1e-9).mean())
    rows = []
    for n in range(len(Z)):
        z = Z.iloc[n]; t_in, t_out = int(ns[i0[n]]), int(ns[ix[n]]); g = by.get(pd.Timestamp(z.day)); r = dict(day=z.day, cell=z.cell, usd=2.0 * (z.gross / z.adr * RP.ADR_NOW - RP.COST), p_in=NAN, age_in=NAN, n_open=0, u1=NAN, m1=NAN, back1=NAN, u2=NAN, m2=NAN, back2=NAN, held=int(z.held))
        if g is not None:
            rn, p, c = g; a = np.searchsorted(rn, t_in - NS, 'right') - 1
            if a >= 0:
                r['p_in'], r['age_in'] = float(p[a]), float((t_in - NS - rn[a]) // NS)
            w = np.flatnonzero((rn >= t_in) & (rn < t_out)); r['n_open'] = int(len(w)); xp = float(z.entry + z.side * z.gross)
            for tag, lim in (('1', TH), ('2', base)):
                k = w[p[w] < lim]
                if len(k):
                    k0 = k[0]; r['u' + tag] = float(z.side * (xp - c[k0]) / z.adr); r['m' + tag] = float((rn[k0] + NS - t_in) // NS); r['back' + tag] = float((p[w[w > k0]] >= TH).any())
        rows.append(r)
    T = pd.DataFrame(rows)
    E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= lo_day) & (E.day <= HI)].reset_index(drop=True); rows = []
    for n in range(len(E)):
        e = E.iloc[n]; g = by.get(pd.Timestamp(e.day)); r = dict(day=e.day, usd=2.0 * (e.gross / e.adr * RP.ADR_NOW - RP.COST), p_in=NAN, age_in=NAN)
        if g is not None:
            rn, p, _ = g; a = np.searchsorted(rn, int(e.start_ns) - NS, 'right') - 1
            if a >= 0:
                r['p_in'], r['age_in'] = float(p[a]), float((int(e.start_ns) - NS - rn[a]) // NS)
        rows.append(r)
    return T, pd.DataFrame(rows), info


def counts(T, Es):
    c = dict(br=int(len(T)), br_with_reading=int(T.p_in.notna().sum()), br_in_100=float((T.p_in >= TH).mean()), br_in_100_of_read=float((T.p_in[T.p_in.notna()] >= TH).mean()), br_age_med=float(T.age_in.median()),
             br_any_open=int((T.n_open > 0).sum()), t2=int(T.m1.notna().sum()), t3=int(T.m2.notna().sum()), t2_halves=[int((T.m1.notna() & (T.day < HALF)).sum()), int((T.m1.notna() & (T.day >= HALF)).sum())],
             t3_halves=[int((T.m2.notna() & (T.day < HALF)).sum()), int((T.m2.notna() & (T.day >= HALF)).sum())], so=int(len(Es)), so_with_reading=int(Es.p_in.notna().sum()),
             so_100=int((Es.p_in >= TH).sum()), so_under=int((Es.p_in < TH).sum()), so_age_med=float(Es.age_in.median()))
    c['counted'] = [k for k, ok in (('t1', min(c['so_100'], c['so_under']) >= MIN_T1), ('t2', c['t2'] >= MIN_T23), ('t3', c['t3'] >= MIN_T23)) if ok]
    return c


# ---------------------------------------------------------------- stages
def probe():
    R = readings(); why = json.load(open(os.path.join(OUT, 'readings_info.json'))); print(f'readings {len(R)} | {R.trade_date.min().date()}..{R.trade_date.max().date()} | days {R.trade_date.nunique()} | dropped {why}')
    for part in ('RTH', 'GLOBEX'):
        G = R[R.part == part]; print(f'  {part}: {len(G)} readings on {G.trade_date.nunique()} days, median {G.groupby("trade_date").size().median():.0f} a day; at 100: {100 * (G.p >= TH).mean():.1f}% of readings; model A at 100 where B is: {100 * (G.pA[G.p >= TH] >= TH).mean():.1f}%')
    T, Es, info = trades(R); c = counts(T, Es); print('trade timing:', info); print('counts:', c)
    q = T.p_in.dropna(); print(f'break and run, the reading at the entry: quartiles {q.quantile(0.10):.3f} / {q.quantile(0.25):.3f} / {q.quantile(0.5):.3f}; minutes after the entry of the first reading under 100: median {T.m1.median():.0f}, under the usual rate: {T.m2.median():.0f}')
    q = Es.p_in.dropna(); print(f'strong open, the reading at the entry: quartiles {q.quantile(0.10):.3f} / {q.quantile(0.25):.3f} / {q.quantile(0.5):.3f} / {q.quantile(0.75):.3f}')
    json.dump(c, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)


def two(r):
    p = float(r['p_one']); return float(min(1.0, 2.0 * min(p, 1.0 - p)))


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt'); R = readings(); T, Es, info = trades(R); c = counts(T, Es)
    if not os.path.exists(mk):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{R.trade_date.min().date()}..{RP.HI} NQ: frozen Brk readings (row 249), their 2-hour labels, the two saved books', kind='EXPLORE', tests=len(c['counted']),
                                                 label='row 355: how the Brk reading behaves at 100 and at its low; does it help the two proven trades (' + ', '.join(c['counted']) + ' counted, two-sided, Holm)',
                                                 script='scripts/edge_plan/brk_behaviour.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{CLAIM}_run', notes='in-sample window; the formula weights were fitted through 2026-11-30'))) + '\n')
    out = dict(look=int(open(mk).read().strip()), counts=c, behaviour={}, calibration={}, tests={}); print(f"look {out['look']} | counted {c['counted']}")
    for part in ('RTH', 'GLOBEX'):
        d = out['behaviour'][part] = describe(R, part)
        print(f"{part}: {d['days']} days, {d['readings_a_day']:.0f} readings a day | at 100: {100 * d['share_readings_100']:.0f}% of readings, {100 * d['shown_100_share']:.0f}% of shown time; minutes a day shown at 100 (quartiles) {d['shown_100_min_a_day'][0]:.0f} / {d['shown_100_min_a_day'][1]:.0f} / {d['shown_100_min_a_day'][2]:.0f} of {d['shown_min_a_day']:.0f}; days never at 100: {100 * d['days_never_100']:.0f}%")
        print(f"   spells at 100: {d['spells_a_day']:.1f} a day, lasting {d['spell_min'][0]:.0f} / {d['spell_min'][1]:.0f} / {d['spell_min'][2]:.0f} min (median / upper quartile / 90th) | after a spell ends ({d['comebacks']}): back at 100 within 30 min {100 * d['back_30']:.0f}%, 60 min {100 * d['back_60']:.0f}%, 120 min {100 * d['back_120']:.0f}%, at all before the cut-off {100 * d['back_ever']:.0f}%; typical wait {d['back_wait_med']:.0f} min")
        print(f"   the day's low point: {100 * d['low'][0]:.0f}% / {100 * d['low'][1]:.0f}% / {100 * d['low'][2]:.0f}% (quartiles) at clock minute {d['low_clock'][0]:.0f} / {d['low_clock'][1]:.0f} / {d['low_clock'][2]:.0f}; back at 100 within 60 min {100 * d['low_back_60']:.0f}%, 120 min {100 * d['low_back_120']:.0f}%, at all {100 * d['low_back_ever']:.0f}% | all readings: 10th / 25th / 50th / 75th pct {d['p_quart'][0]:.2f} / {d['p_quart'][1]:.2f} / {d['p_quart'][2]:.2f} / {d['p_quart'][3]:.2f}")
    m, st, _, _, _ = raw(); brk, up, dn, first = TB.labels_fast(m, st); m = m.assign(brk=brk, fst=first, near=np.where(m.dH <= m.dL, 1, -1))
    for part in ('RTH', 'GLOBEX'):
        g = m[m.part == part]; b = np.digitize(g.p.to_numpy(float), EDGES[1:-1]); rows = {}
        for k, nm in enumerate(EDGE_NAMES):
            x = g[b == k]; rows[nm] = dict(n=int(len(x)), share=float(len(x) / len(g)), said=float(x.p.mean()) if len(x) else NAN, broke=float(x.brk.mean()) if len(x) else NAN, near_first=float((x.fst[x.brk == 1] == x.near[x.brk == 1]).mean()) if (x.brk == 1).any() else NAN)
        out['calibration'][part] = rows; print(f'{part} next 2 hours by the reading: ' + ' | '.join(f"{nm}: {100 * r['share']:.0f}% of readings, broke {100 * r['broke']:.0f}%" for nm, r in rows.items()))
    hp_in = []
    if 't1' in c['counted']:
        y = Es.usd.to_numpy(float); a = (Es.p_in >= TH).to_numpy(); b = (Es.p_in < TH).to_numpy(); t = OBQ.diff_test(y, a, b, Es.day); d = pd.DatetimeIndex(Es.day); f = lambda mm: float(y[a & mm].mean() - y[b & mm].mean())   # noqa: E731
        out['tests']['t1'] = dict(diff=t['diff'], ci90=t['ci90'], p=t['p_two'], n=t['n'], mean=[float(y[a].mean()), float(y[b].mean())], h1=f(np.asarray(d < HALF)), h2=f(np.asarray(d >= HALF)), found=t['mde80']); hp_in.append(('t1', t['p_two']))
    for tag, col, mcol, bcol in (('t2', 'u1', 'm1', 'back1'), ('t3', 'u2', 'm2', 'back2')):
        X = T[T[mcol].notna()]
        if len(X) < 10:
            continue
        r = OYC.one(X[col].to_numpy(float), X.day, HALF); bk = X[bcol].to_numpy(float) > 0; u = 2.0 * RP.ADR_NOW * X[col].to_numpy(float); rule = T.usd.to_numpy(float).copy(); rule[T[mcol].notna().to_numpy()] -= u
        out['tests'][tag] = dict(n=r['n'], usd=r['usd'], ci90=r['ci90'], p=two(r), halves=r['halves'], found=r['found_80pct_usd'], win=r['win'], median=r['median'], minutes_after_entry=float(X[mcol].median()), came_back=float(bk.mean()),
                                 rem_if_back=float(u[bk].mean()) if bk.any() else NAN, rem_if_not=float(u[~bk].mean()) if (~bk).any() else NAN, book_as_is=float(T.usd.mean()), book_with_rule=float(rule.mean()), by_year=r['by_year'])
        if tag in c['counted']:
            hp_in.append((tag, two(r)))
    hp = dict(zip([k for k, _ in hp_in], TE.holm([p for _, p in hp_in]))) if hp_in else {}
    for tag, r in out['tests'].items():
        r['holm'] = float(hp[tag]) if tag in hp else NAN; h = (r['h1'], r['h2']) if tag == 't1' else tuple(r['halves']); v = r['diff'] if tag == 't1' else r['usd']; same = np.sign(h[0]) == np.sign(v) and np.sign(h[1]) == np.sign(v)
        r['verdict'] = 'not counted' if tag not in hp else ('SHOWN' if r['holm'] < 0.05 and same else ('LEAN' if r['p'] < 0.05 and same else 'NOT SHOWN'))
        if tag == 't1':
            print(f"t1 strong open, the reading at the entry: at 100 {r['mean'][0]:+.1f} ({r['n'][0]}) under 100 {r['mean'][1]:+.1f} ({r['n'][1]}) | gap {r['diff']:+.1f} [{r['ci90'][0]:+.0f}, {r['ci90'][1]:+.0f}] p {r['p']:.3f} Holm {r['holm']:.3f} | halves {r['h1']:+.0f} / {r['h2']:+.0f} | found 4 in 5 at {r['found']:.0f} -> {r['verdict']}")
        else:
            print(f"{tag} break and run, dollars from the first reading {'under 100' if tag == 't2' else 'under the usual rate'} to the trade's own exit: {r['usd']:+.1f} a trade ({r['n']}; {r['minutes_after_entry']:.0f} min after the entry; later up {100 * r['win']:.0f}%, median {r['median']:+.0f}) [{r['ci90'][0]:+.0f}, {r['ci90'][1]:+.0f}] p {r['p']:.3f} Holm {r['holm']:.3f} | halves {r['halves'][0]:+.0f} / {r['halves'][1]:+.0f} | found 4 in 5 at {r['found']:.0f} -> {r['verdict']}")
            print(f"     Brk came back to 100 before the exit: {100 * r['came_back']:.0f}% (those went on to make {r['rem_if_back']:+.0f}; the rest {r['rem_if_not']:+.0f}) | the book a trade as it is {r['book_as_is']:+.2f}, getting out at that reading {r['book_with_rule']:+.2f} | by year {r['by_year']}")
    json.dump(out, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


def audit(n=300, seed=355_001):
    """No outcome. The frozen reading re-scored row by row with the live scoring function; trade timing recounted from the bars."""
    m, _, X, F, _ = raw(); bs = BL.BreakScorer.__new__(BL.BreakScorer); bs.m = F; rng = np.random.default_rng(seed); pick = rng.choice(len(m), n, replace=False); cols = F['models']['B']['cols']; bad = 0
    for i in pick:
        x = {c: float(X[c].iloc[i]) if c in X.columns else 0.0 for c in cols}; bad += int(abs(bs._p('B', x) - float(m.p.iloc[i])) > 1e-12)
    R = readings(); same = bool(len(R) == len(m) and np.allclose(R.p.to_numpy(float), m.p.to_numpy(float)))
    B = RP.bars(); Z = pd.read_parquet(RP.BR_BOOK); Z = Z[pd.to_datetime(Z.trade_date) >= R.trade_date.min()].reset_index(drop=True); ns, h, l = B.ns.to_numpy(), B.high.to_numpy(float), B.low.to_numpy(float); bad_t = 0
    for j in rng.choice(len(Z), min(n, len(Z)), replace=False):
        z = Z.iloc[j]; i0 = int(np.searchsorted(ns, z.ns)) + 1; ix = i0 + int(z.held) - 1; xp = z.entry + z.side * z.gross
        bad_t += int(not (l[ix] - 1e-9 <= xp <= h[ix] + 1e-9)) + int(z.code != 0 and np.sign(z.gross) != z.code)   # the exit price lies inside the exit bar; a stop loses, a target wins
    print(f'audit: {n} readings re-scored by the live function, mismatches {bad}; saved readings equal a fresh build: {same}; {min(n, len(Z))} break trades, exit bar and exit sign mismatches {bad_t}'); assert bad == 0 and same and bad_t == 0


def shape():
    """Added after the result, readings only (no outcome): the reading by the clock, and a plain recount of test 2's remainder from the bars."""
    R = readings(); et = pd.DatetimeIndex(R.decision_ts).tz_convert('America/New_York'); R = R.assign(ck=np.asarray(et.hour * 60 + et.minute)); G = R[R.part == 'RTH']; out = {}
    for a in range(570, 840, 30):
        x = G[(G.ck >= a) & (G.ck < a + 30)]; out[f'{a // 60:02d}:{a % 60:02d}'] = d = dict(n=int(len(x)), median=float(x.p.median()), at_100=float((x.p >= TH).mean()), under_40=float((x.p < 0.40).mean()), under_usual=float((x.p < 0.783).mean()))
        print(f"  {a // 60:02d}:{a % 60:02d}  {d['n']:5d} readings | median {100 * d['median']:3.0f}% | at 100: {100 * d['at_100']:3.0f}% | under the usual rate: {100 * d['under_usual']:3.0f}% | under 40: {100 * d['under_40']:3.0f}%")
    first = G.sort_values('decision_ts').groupby('trade_date').first(); late = G[G.ck >= 600]; byday = late.assign(hot=late.p >= TH).groupby('trade_date').hot.any()
    out['first_reading_at_100'] = float((first.p >= TH).mean()); out['days_at_100_after_10'] = float(byday.reindex(first.index).fillna(False).mean())
    print(f"  the first cash-hours reading of the day is at 100 on {100 * out['first_reading_at_100']:.0f}% of days; days with a reading at 100 from 10:00 on: {100 * out['days_at_100_after_10']:.0f}%")
    Gm = G.assign(tm=mins(G.decision_ts), cutm=mins(G.part_last_bar) + 1 - 120); SPL, BCK = [], []
    for _, g in Gm.groupby('trade_date', sort=True):
        g = g.sort_values('tm'); _, sp_, bk_, _ = behaviour(g.tm.to_numpy(), g.p.to_numpy(float), int(g.cutm.iloc[0]), g.ck.to_numpy()); SPL += sp_; BCK += bk_
    sp = np.array([(a, c) for a, _, c in SPL], float); bk = np.array(BCK, float); wi = lambda A, w: float((A[A[:, 1] >= w, 0] <= w).mean()) if (A[:, 1] >= w).any() else NAN   # noqa: E731
    for nm, m1, m2 in (('starting before 10:00', sp[:, 1] < 600, bk[:, 2] < 630), ('starting 10:00 or later', sp[:, 1] >= 600, bk[:, 2] >= 630)):
        a, b = sp[m1, 0], bk[m2]; out['spells ' + nm] = dict(n=int(len(a)), minutes=[float(np.percentile(a, k)) for k in (50, 75, 90)], ends=int(len(b)), back_30=wi(b, 30), back_60=wi(b, 60), back_ever=float(np.isfinite(b[:, 0]).mean()))
        print(f"  spells at 100 {nm}: {len(a)} ({len(a) / Gm.trade_date.nunique():.1f} a day), lasting {np.percentile(a, 50):.0f} / {np.percentile(a, 75):.0f} / {np.percentile(a, 90):.0f} min | spell ends {'before 10:30' if 'before' in nm else 'from 10:30'} ({len(b)}): back at 100 within 30 min {100 * wi(b, 30):.0f}%, 60 min {100 * wi(b, 60):.0f}%, at all before 14:00 {100 * np.isfinite(b[:, 0]).mean():.0f}%")
    T, _, _ = trades(R); B = RP.bars(); ns, cl = B.ns.to_numpy(), B.close.to_numpy(float); Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= R.trade_date.min()) & (Z.day <= HI)].reset_index(drop=True)
    G = G.assign(r_ns=pd.DatetimeIndex(G.bar_ts).as_unit('ns').asi8); bad = 0; rng = np.random.default_rng(355_002); pick = rng.choice(len(Z), 400, replace=False)
    for j in pick:
        z = Z.iloc[j]; i0 = int(np.searchsorted(ns, z.ns)) + 1; ix = i0 + int(z.held) - 1; g = G[(G.trade_date == z.day) & (G.r_ns >= ns[i0]) & (G.r_ns < ns[ix]) & (G.p < TH)].sort_values('r_ns'); want = NAN
        if len(g):
            want = float(z.side * ((z.entry + z.side * z.gross) - cl[int(np.searchsorted(ns, g.r_ns.iloc[0]))]) / z.adr)
        got = float(T.u1.iloc[j]); bad += int(not ((np.isnan(want) and np.isnan(got)) or abs(want - got) < 1e-12))
    print(f'  recount of the remainder after the first reading under 100, 400 trades by a plain filter on the bars: mismatches {bad}'); assert bad == 0
    json.dump(out, open(os.path.join(OUT, 'shape.json'), 'w'), indent=1)


def selftest():
    T_ = []; ok = lambda nm, c: T_.append((nm, bool(c)))   # noqa: E731
    t = np.array([0, 10, 20, 30, 50, 60, 90]); p = np.array([1.0, 1.0, 0.9, 0.5, 1.0, 0.8, 0.999]); a, sp, bk, lw = behaviour(t, p, 120, np.arange(7) + 600)
    ok('shown time and share at 100', a == (7, 4 / 7, 20.0 + 10.0 + 30.0, 120.0)); ok('spells: 20 min ended, 10 min ended, 30 min to the cut-off', sp == [(20.0, True, 600), (10.0, True, 604), (30.0, False, 606)])
    ok('comebacks: 30 min wait with 100 min of room; 30 min wait with 60 of room', bk == [(30.0, 100.0, 602), (30.0, 60.0, 605)]); ok('the low: 0.5 at clock 603, back at 100 after 20 min, 90 min of room', lw == (0.5, 603, 20.0, 90.0))
    F = json.load(open(BL.FROZEN)); cols = F['models']['B']['cols']; rg = np.random.default_rng(1); X = pd.DataFrame(rg.normal(0, 1, (5, len(cols))), columns=cols); bs = BL.BreakScorer.__new__(BL.BreakScorer); bs.m = F
    ok('the vector scoring equals the live scoring function', all(abs(bs._p('B', X.iloc[i].to_dict()) - score(X, F, 'B')[i]) < 1e-12 for i in range(5)))
    day = pd.Timestamp('2024-03-05'); ns = (pd.Timestamp('2024-03-05 14:30', tz='UTC').value + np.arange(60) * NS); cl = 100.0 + np.arange(60) * 0.0; cl[12] = 101.0; cl[20] = 99.0; op = np.full(60, 100.0); op[6] = 100.5
    R = pd.DataFrame(dict(trade_date=day, part='RTH', bar_ts=pd.to_datetime(ns[[2, 5, 12, 20, 30]], utc=True), p=[0.9, 0.999, 0.99, 0.6, 0.999], close=cl[[2, 5, 12, 20, 30]]))
    Z = pd.DataFrame(dict(trade_date=[day], ns=[ns[5]], held=[30], entry=[100.5], side=[1], gross=[3.5], adr=[100.0], cell=['ON_BO'], code=[1]))
    E = pd.DataFrame(dict(trade_date=[day], start_ns=[ns[6]], fifth=[True], gross=[2.0], adr=[100.0]))
    T, Es, info = _trades(R, ns, cl, op, Z, E, day, 0.78); r = T.iloc[0]
    ok('break trade: the reading at the entry is the break bar\'s own (0.999, age 0)', r.p_in == 0.999 and r.age_in == 0 and info['br_entry_is_next_open'] == 1.0 and r.n_open == 3)
    ok('first reading under 100 while open: bar 12, 7 min after the entry, remainder (104 - 101) / 100, Brk came back', abs(r.u1 - 0.03) < 1e-12 and r.m1 == 7 and r.back1 == 1.0)
    ok('first reading under the usual rate: bar 20, remainder (104 - 99) / 100', abs(r.u2 - 0.05) < 1e-12 and r.m2 == 15 and r.back2 == 1.0)
    ok('strong open: the latest reading at or before its entry bar', Es.p_in.iloc[0] == 0.999 and Es.age_in.iloc[0] == 0)
    for nm, c in T_:
        print('PASS' if c else 'FAIL', nm)
    print(f'selftest {sum(c for _, c in T_)} of {len(T_)}'); assert all(c for _, c in T_)


if __name__ == '__main__':
    dict(selftest=selftest, probe=probe, run=run, audit=audit, shape=shape)[sys.argv[1]]()
