"""The opening half hour on the 2010-2016 history (register row 296; FROZEN prereg docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md; family
opening_half_hour_20261204). Row 295 (look 860) found on 2016-2025: when the opening half hour is one-sided by the user's ratio, riding its
side from 10:00 gave targets minus stops +0.085; looks 861 / 862 / the row 296 exploration found the gain sits around 10:00:00 itself.
The older history has one-minute bars only (with bid / ask volume per minute), so the rule is rebuilt from minute bars and first shown on
2016-2025 (calib) to match the trade-level version, then taken ONCE to 2010-03-11..2016-09-08 on the user's go ("Do it", 2026-12-04).
Reading at the decision time (bars from 09:30 to the last closed bar):
  er = log((up movement / contracts at the ask) / (down movement / contracts at the bid)); up / down movement = the sum of the one-minute
       closes' rises / falls; mv = log(up / down movement) (travel alone).
  Percentile among the prior 60 sessions' readings at the same time (>= 30; hr-003). Event = top fifth (long) / bottom fifth (short).
Registered rules (RULES): decision clock, extra minutes waited after the decision bar, barrier, horizon. Ride = row 284's first passage.
Stages: selftest | calib (2016-2025, logs a look) | run --user-go "<words>" (2010-2016: ONE look logged before anything is loaded).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_vault.py <stage>"""
import argparse
import gc
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402
import opening_half_hour as OH  # noqa: E402

FAMILY = OH.FAMILY                                                              # the same idea, the same family (one ledger count)
CLAIM = 'opening_half_hour_vault_20261204'
GATE_EFFECT, GATE_MATCH = 0.04, 0.70                                             # calib gate: the minute-bar rule must be the same rule
PREREG = 'docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md'
STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll')                       # full-history stitched minutes (2010-03-11 on)
WINDOWS = {'calib': ('2016-09-09', '2025-05-16'), 'vault': ('2010-03-11', '2016-09-08')}
SEALED = ('2025-05-17', '2026-06-14')
CFG = json.load(open(os.path.join(HERE, 'opening_half_hour_vault_rules.json')))    # frozen with the prereg
RULES, ORDER, DESCRIPTIVE, ADR_TODAY, HALVES_AT = CFG['rules'], CFG['order'], CFG['descriptive'], float(CFG['adr_today_pts']), CFG['halves_at']
NS, FLOOR, ALPHA, SEED = DA.NS_MIN, 0.05, 0.05, 296_101
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_vault')
NAN = float('nan')


# ---------------------------------------------------------------- frame and readings (no outcome)
def frame_from(d, thin_dates=()):
    """stitched_1m rows (bid_volume / ask_volume kept) -> DA.minutes_frame's research frame + askv / bidv; thin-front sessions flagged."""
    ts = pd.DatetimeIndex(d['ts_utc'] if 'ts_utc' in d.columns else d.index); ts = ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')
    side = pd.DataFrame({'ns': ts.as_unit('ns').asi8, 'askv': d['ask_volume'].to_numpy(float), 'bidv': d['bid_volume'].to_numpy(float)})
    B = DA.minutes_frame(d).merge(side, on='ns', how='left', validate='one_to_one')
    B['thin'] = B.trade_date.isin(pd.to_datetime(list(thin_dates)))
    return B


def frame(root, stage):
    a, b = (pd.Timestamp(x) for x in WINDOWS[stage])
    d = pd.read_parquet(os.path.join(STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
                        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date)
    assert len(d) and td.min() >= a and td.max() <= b and not ((td >= pd.Timestamp(SEALED[0])) & (td <= pd.Timestamp(SEALED[1]))).any()
    cal = pd.read_parquet(os.path.join(STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    return frame_from(d, cal[cal.thin_front.astype(bool)].trade_date)


def table(B, clock, reading='er', keep_all=False):
    """One row per RTH session with every bar from 09:30 to the decision time (decision clock `clock`: 600 = 10:00 ET, bars 09:30-09:59):
    the readings, the percentile of `reading` among the prior 60 sessions at this time, the side and the fifth."""
    R = Q.readings(B); g = R._g.to_numpy(); r = R._r.to_numpy(float); n = clock - 570
    S = lambda x: W.roll(x, n, g)                                                # noqa: E731
    with np.errstate(invalid='ignore', divide='ignore'):
        up, dn, av, bv = S(np.where(np.isfinite(r), np.maximum(r, 0.0), np.nan)), S(np.where(np.isfinite(r), np.maximum(-r, 0.0), np.nan)), S(R.askv.to_numpy(float)), S(R.bidv.to_numpy(float))
        er, mv, fl = np.log((up / av) / (dn / bv)), np.log(up / dn), np.log(av / bv)
    m = ((R.part == 'RTH') & (R.clock == clock) & ~R.thin).to_numpy()
    E = R.loc[m, ['ns', 'trade_date', 'contract']].copy(); E['er'], E['mv'], E['fl'] = er[m], mv[m], fl[m]
    E['adr'] = Q.adr20(B).reindex(E.trade_date).to_numpy(float)
    E = E.replace([np.inf, -np.inf], np.nan); E = E[E[reading].notna() & (E.adr > 0)].sort_values('ns')
    E['p'] = OH.prior_pct(E[reading].to_numpy(float))
    if keep_all:                                                                 # selftest: the table before the warm-up rows are dropped
        return E.reset_index(drop=True)
    E = E[E.p.notna() & (E.p != 0.5)].reset_index(drop=True)
    E['s'] = np.where(E.p > 0.5, 1, -1); E['fifth'] = (E.p >= 1 - OH.FIFTH) | (E.p <= OH.FIFTH)
    return E


def rides(B, E, delay=0, k=DA.K, horizon=DA.HORIZON):
    """Entry at the open of the bar `delay` minutes after the bar that follows the decision bar; row 284's first passage. Adds ride (+1 target,
    -1 stop, 0 neither), gross (points, the trade's direction, before costs) and entry. Rows without an entry bar or bars after it are dropped."""
    start = E.ns.to_numpy() + (1 + delay) * NS
    o = pd.Series(B.open.to_numpy(float), index=B.ns.to_numpy()); entry = o.reindex(start).to_numpy(float); ok0 = np.isfinite(entry)
    a, pnl_s, _ = DA.first_passage(B, start, np.where(ok0, entry, 0.0), np.where(ok0, E.adr.to_numpy(float), np.nan), horizon=horizon, k=k)
    ok = ok0 & np.isfinite(pnl_s); s = E.s.to_numpy()
    gs = pnl_s + Q.COST                                                          # the short's points before costs
    Z = E.assign(entry=entry, ride=np.where(ok, -s * a, np.nan), gross=np.where(ok, np.where(s == -1, gs, -gs), np.nan), start_ns=start)
    return Z[Z.ride.notna()].reset_index(drop=True)


def rule_events(B, spec):
    """All sessions of a registered rule with rides (the side of the median for every session; `fifth` marks the events)."""
    return rides(B, table(B, spec['clock'], spec['reading']), spec['delay'], spec['k'], spec['horizon'])


# ---------------------------------------------------------------- statistics
def p_one(x, days):
    """One-sided p of mean <= 0: the larger of the day-block and the month-block bootstrap."""
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(days))
    m, mm = Q.boot_mean(x, d.to_numpy(), seed=SEED), Q.boot_mean(x, d.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    return max(float((m <= 0).mean()), float((mm <= 0).mean()), 1.0 / len(m)), [float(np.percentile(m, 5)), float(np.percentile(m, 95))], 2.80 * float(np.std(m))


def trio(Z, adr_today):
    if not len(Z):
        return [0, NAN, NAN]
    return [int(len(Z)), float(Z.ride.mean()), float(2 * ((Z.gross / Z.adr).mean() * adr_today - Q.COST))]


def stat(X, Y, stage, adr_today):
    """X: a rule's NQ sessions with rides, Y: the same on ES. The test = the mean ride of the events (top / bottom fifth)."""
    Z, Zy = X[X.fifth], Y[Y.fifth]; p, ci, mde = p_one(Z.ride, Z.trade_date); h = pd.Timestamp(HALVES_AT[stage]); dist = (X.p - 0.5).abs()
    rng = np.random.default_rng(SEED + 7); pl = np.array([(Z.ride.to_numpy() * rng.choice([-1.0, 1.0], len(Z))).mean() for _ in range(2000)])
    d = Z.groupby('trade_date').gross.sum().sort_values(ascending=False)
    return dict(effect=float(Z.ride.mean()), ci90=ci, p=p, n=int(len(Z)), mde=mde, barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                usd_today=trio(Z, adr_today)[2], usd_era=float(2 * (Z.gross.mean() - Q.COST)), halves={'first': trio(Z[Z.trade_date <= h], adr_today), 'second': trio(Z[Z.trade_date > h], adr_today)},
                es=trio(Zy, adr_today)[:2], by_side={'long': trio(Z[Z.s == 1], adr_today), 'short': trio(Z[Z.s == -1], adr_today)},
                by_year={str(y): trio(q, adr_today) for y, q in Z.groupby(Z.trade_date.dt.year)},
                bands={'outer tenth': trio(X[dist >= 0.4], adr_today), 'next tenth': trio(X[(dist >= 0.3) & (dist < 0.4)], adr_today), 'middle three fifths': trio(X[dist < 0.3], adr_today)},
                without_5_best_days=trio(Z[~Z.trade_date.isin(d.index[:5])], adr_today), placebo_share_at_or_above=float((pl >= Z.ride.mean()).mean()),
                every_session={'always long': float(np.where(X.s == 1, X.ride, -X.ride).mean()), 'ratio side of its median': float(X.ride.mean())})


def seq_adjust(ps):
    """Fixed-sequence testing in the registered order: a rule's adjusted p is the largest p up to and including it (a later rule can only be
    tested if every earlier one passed), so the first rule keeps the whole 0.05."""
    return [float(max(ps[:i + 1])) for i in range(len(ps))]


def verdicts(res):
    """CONFIRMED = sequence-adjusted one-sided p < 0.05, effect >= the floor, both halves and ES positive, today's dollars positive."""
    for name, a in zip(ORDER, seq_adjust([res[n]['p'] for n in ORDER])):
        r = res[name]; r['p_seq'] = a
        r['confirmed'] = bool(a < ALPHA and r['effect'] >= FLOOR and r['halves']['first'][1] > 0 and r['halves']['second'][1] > 0 and r['es'][1] > 0 and r['usd_today'] > 0)
        r['verdict'] = 'CONFIRMED' if r['confirmed'] else ('NOT SUPPORTED' if r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR')
    return res


def show(name, r):
    print(f"{name}: targets minus stops {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] one-sided p {r['p']:.4f} sequence-adjusted {r.get('p_seq', NAN):.4f} n {r['n']} | target / stop / neither {r['barriers']} | "
          f"$ per trade at today's size {r['usd_today']:+.2f}, at the era's prices {r['usd_era']:+.2f} | halves {r['halves']} | ES [n, ride] {r['es']} | {r['by_side']} | bands {r['bands']} | "
          f"without 5 best days {r['without_5_best_days']} | coin-flip direction at or above: {r['placebo_share_at_or_above']:.4f} | every session {r['every_session']} | MDE {r['mde']:.3f} | {r.get('verdict', '')}")
    print('   by year [n, ride, $ today]: ' + json.dumps({y: [v[0], round(v[1], 3), round(v[2], 1)] for y, v in r['by_year'].items()}), flush=True)


# ---------------------------------------------------------------- stages
def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def log_look(stage, tests, label, notes):
    a, b = WINDOWS[stage]
    lk = dict(family=FAMILY, dataWindow=('VAULT ' if stage == 'vault' else '') + f'{a}..{b} NQ+ES' + ('+RTY' if stage == 'calib' else '') + ' 1-min bars with bid / ask volume (full-history stitched series)',
              kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/opening_half_hour_vault.py', prereg=PREREG, claimSlug=CLAIM,
              ref=f'opening_half_hour_20261204_{stage}1', notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def evaluate(stage, roots=('NQ', 'ES')):
    """Every registered and descriptive rule on every root of the stage's window: {root: {rule: sessions with rides}}."""
    X = {}
    for root in roots:
        B = frame(root, stage); X[root] = {n: rule_events(B, sp) for n, sp in {**RULES, **DESCRIPTIVE}.items()}
        X[root]['_bidask'] = float((B.askv.fillna(0) + B.bidv.fillna(0) > 0)[(B.clock >= 571) & (B.clock <= 600)].mean())
        del B; gc.collect()
    return X


def report(X, stage):
    res = verdicts({n: stat(X['NQ'][n], X['ES'][n], stage, ADR_TODAY) for n in ORDER})
    desc = {n: stat(X['NQ'][n], X['ES'][n], stage, ADR_TODAY) for n in DESCRIPTIVE}
    for n in ORDER:
        show(n + ' (' + RULES[n]['plain'] + ')', res[n])
    for n, r in desc.items():
        show('descriptive ' + n, r)
    return res, desc


def calib():
    """2016-2025 (already read by rows 290-296): does the minute-bar rule match the trade-level one? Logs a look; RTY is a first read."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_calib.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look('calib', len(RULES) + len(DESCRIPTIVE) + 1, 'Row 296 calibration: the opening-half-hour rule rebuilt from one-minute bars (bid / ask volume per minute) on the history rows 290-296 already read, both registered entry forms + 3 descriptive forms; RTY read for the first time',
                                         {'rules': RULES, 'descriptive': DESCRIPTIVE})) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    X = evaluate('calib', ('NQ', 'ES', 'RTY')); match = {}
    for root in ('NQ', 'ES'):                                                    # outcome-free: the minute-bar ratio against the trade-level ratio
        T = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour', f'sessions_{root}.parquet'), columns=['trade_date', 'part', 'er', 'p_er', 'fifth', 's'])
        M = T[T.part == 'RTH'].merge(X[root]['ROW295_FORM'][['trade_date', 'er', 'p', 'fifth', 's']], on='trade_date', suffixes=('_t', '_m'))
        print(f'{root}: sessions in both {len(M)}; rank correlation of the minute-bar ratio with the trade-level ratio {M[["er_t", "er_m"]].corr(method="spearman").iloc[0, 1]:.3f}; '
              f'trade-level events {int(M.fifth_t.sum())}, minute-bar events {int(M.fifth_m.sum())}, both and the same side {int((M.fifth_t & M.fifth_m & (M.s_t == M.s_m)).sum())}; bars 09:30-09:59 with bid / ask volume {X[root]["_bidask"]:.3f}')
        match[root] = float((M.fifth_t & M.fifth_m & (M.s_t == M.s_m)).sum() / max(int(M.fifth_t.sum()), 1))
    res, desc = report(X, 'calib')
    gate = bool(res[ORDER[0]]['effect'] >= GATE_EFFECT and match['NQ'] >= GATE_MATCH)
    print(f"GATE for the 2010-2016 look (prereg section 4): {ORDER[0]} on 2016-2025 {res[ORDER[0]]['effect']:+.3f} (needs >= {GATE_EFFECT}), trade-level events matched {match['NQ']:.3f} (needs >= {GATE_MATCH}): {'OPEN' if gate else 'CLOSED'}")
    for n in list(RULES) + list(DESCRIPTIVE):
        Z = X['RTY'][n]; Z = Z[Z.fifth]; h = pd.Timestamp(HALVES_AT['calib'])
        print(f'RTY {n}: n {len(Z)} / targets minus stops {Z.ride.mean():+.3f} | to 2020 {Z[Z.trade_date <= h].ride.mean():+.3f}, from 2021 {Z[Z.trade_date > h].ride.mean():+.3f} | long {Z[Z.s == 1].ride.mean():+.3f} short {Z[Z.s == -1].ride.mean():+.3f}')
    json.dump({'registered': res, 'descriptive': desc, 'match': match, 'gate_open': gate}, open(os.path.join(OUT, 'calib.json'), 'w'), indent=1, default=str)


def run(user_go):
    """The 2010-2016 history, ONCE: the look is logged before a single bar is loaded."""
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(rp):
        sys.exit('the 2010-2016 history was already opened for this rule (' + rp + ')')
    if not user_go:
        sys.exit('refused: needs --user-go with the user\'s words')
    if not os.path.exists(os.path.join(OUT, 'calib.json')):
        sys.exit('refused: run calib first')
    if not json.load(open(os.path.join(OUT, 'calib.json')))['gate_open']:
        sys.exit('refused: the calibration gate is closed (the minute-bar rule did not reproduce the trade-level rule on 2016-2025)')
    code = {p: sha(p) for p in ('scripts/edge_plan/opening_half_hour_vault.py', 'scripts/edge_plan/opening_half_hour_vault_rules.json', 'scripts/edge_plan/opening_half_hour.py', PREREG)}
    if os.path.exists(mk):
        print('resuming under look', open(mk).read().strip(), flush=True)       # logged, crashed before any result was saved: no second look
    else:
        open(mk, 'w').write(str(log_look('vault', len(RULES), 'Row 296: the opening half hour by the ratio on the 2010-2016 history, minute-bar rule, two registered entry forms in a fixed sequence (in before 10:00, then a minute after)',
                                         {'user_go': user_go, 'vault': True, 'code_sha256_16': code, 'rules': RULES, 'order': ORDER})) + '\n')
        print('look', open(mk).read().strip(), flush=True)
    X = evaluate('vault')
    for root in ('NQ', 'ES'):
        for n in list(RULES) + list(DESCRIPTIVE):
            X[root][n].to_parquet(os.path.join(OUT, f'vault_{root}_{n}.parquet'))
        Z = X[root][ORDER[0]]
        print(f'{root}: sessions with a reading {len(Z)} ({Z.trade_date.min().date()} .. {Z.trade_date.max().date()}), events {int(Z.fifth.sum())}; bars 09:30-09:59 with bid / ask volume {X[root]["_bidask"]:.3f}', flush=True)
    res, desc = report(X, 'vault')
    json.dump({'registered': res, 'descriptive': desc, 'user_go': user_go, 'code_sha256_16': code, 'adr_today': ADR_TODAY}, open(rp, 'w'), indent=1, default=str)


# ---------------------------------------------------------------- selftest (synthetic only)
def vsynth(n_days, seed, plant=False):
    """stitched_1m-like RTH minutes 09:29-15:58 (390 a day), pure noise. plant: on ~40% of days the bars 09:30-09:58 drift one way and the
    following 90 minutes drift the same way."""
    rng = np.random.default_rng(seed); n = 390; days = pd.bdate_range('2012-01-03', periods=n_days); r = rng.normal(0, 1.0, n_days * n)
    for d in range(n_days if plant else 0):
        if rng.random() < 0.4:
            h = rng.choice([-1.0, 1.0]); r[d * n + 1:d * n + 30] += h * 0.35; r[d * n + 30:d * n + 120] += h * 0.12
    c = 3000.0 + np.cumsum(r); o = np.r_[3000.0, c[:-1]]
    t0 = np.repeat([pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:29', tz=DA.ET).tz_convert('UTC').as_unit('ns').value for d in days], n)
    av, bv = rng.integers(40, 160, len(r)).astype(float), rng.integers(40, 160, len(r)).astype(float)
    return pd.DataFrame({'ts_utc': pd.to_datetime(t0 + np.tile(np.arange(n), n_days) * NS, utc=True), 'contract': 'NQH12', 'open': o, 'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25,
                         'close': c, 'volume': av + bv, 'bid_volume': bv, 'ask_volume': av, 'trade_date': np.repeat(days, n)})


def selftest():
    d = vsynth(80, 1); B = frame_from(d); day = B.trade_date.iloc[-1]; D = B[B.trade_date == day]
    for clock in (599, 600):
        E = table(B, clock); row = E.iloc[-1]; M = D[(D.clock >= 571) & (D.clock <= clock)]; dc = M.close.to_numpy() - D[(D.clock >= 570) & (D.clock <= clock - 1)].close.to_numpy()
        up, dn = dc[dc > 0].sum(), -dc[dc < 0].sum()
        assert len(M) == clock - 570 and row.trade_date == day and abs(row.er - np.log((up / M.askv.sum()) / (dn / M.bidv.sum()))) < 1e-9 and abs(row.mv - np.log(up / dn)) < 1e-9
        x = table(B, clock, keep_all=True).er.to_numpy(float); i = len(x) - 1; ref = x[max(0, i - OH.REF_N):i]
        assert x[i] == row.er and len(ref) >= OH.REF_MIN and abs(row.p - ((ref < x[i]).mean() + 0.5 * (ref == x[i]).mean())) < 1e-12
    Z = rides(B, table(B, 599), 0); z = Z.iloc[-1]; assert z.start_ns == int(D[D.clock == 600].ns.iloc[0]) and z.entry == float(D[D.clock == 600].open.iloc[0])     # the 09:59 bar
    Z1 = rides(B, table(B, 600), 1); z1 = Z1.iloc[-1]; assert z1.start_ns == int(D[D.clock == 602].ns.iloc[0]) and z1.entry == float(D[D.clock == 602].open.iloc[0])  # the 10:01 bar
    print('S1 readings exact against a brute-force recount (bars 09:30 to the decision; percentile against the prior 60); IN_BEFORE enters at the 09:59 bar open, AFTER at the 10:01 bar open')
    B2 = B.copy(); late = (B2.trade_date == day) & (B2.clock > 599)
    B2.loc[late, ['open', 'high', 'low', 'close']] += 30; B2.loc[late, ['askv', 'bidv']] *= 3
    a, b = table(B, 599), table(B2, 599); assert np.allclose(a[['er', 'mv', 'p']].to_numpy(float), b[['er', 'mv', 'p']].to_numpy(float)) and (a.fifth == b.fifth).all()
    Bt = frame_from(d, thin_dates=[day]); assert day not in set(table(Bt, 599).trade_date) and len(table(Bt, 599)) == len(a) - 1
    print('S2 causal ok (nothing after the decision moves a reading); a thin-front session is dropped')
    pool = {n: [] for n in ORDER}
    for seed in range(11, 35):                                                  # 24 no-signal seeds of each test statistic
        Bn = frame_from(vsynth(150, seed))
        for n in ORDER:
            Zn = rule_events(Bn, RULES[n]); pool[n].append(Zn[Zn.fifth].ride.to_numpy(float))
    for n in ORDER:
        allr = np.concatenate(pool[n]); se = allr.std() / np.sqrt(len(allr))
        print('S3 no signal, 24 seeds pooled, %s: targets minus stops %+.4f (n %d, se %.4f)' % (n, allr.mean(), len(allr), se)); assert len(allr) > 800 and abs(allr.mean()) < 3 * se
    Bp, Bq = frame_from(vsynth(400, 3, plant=True)), frame_from(vsynth(400, 4, plant=True))
    global HALVES_AT
    keep = HALVES_AT; HALVES_AT = {'vault': '2012-11-01'}
    res = verdicts({n: stat(rule_events(Bp, RULES[n]), rule_events(Bq, RULES[n]), 'vault', 600.0) for n in ORDER}); HALVES_AT = keep
    print('S4 planted (a one-sided opening, then 90 minutes the same way): ' + ' | '.join('%s %+.3f p %.4f %s' % (n, res[n]['effect'], res[n]['p'], res[n]['verdict']) for n in ORDER))
    assert all(res[n]['confirmed'] and res[n]['effect'] > 0.15 for n in ORDER)
    assert seq_adjust([0.03, 0.01]) == [0.03, 0.03] and seq_adjust([0.2, 0.001]) == [0.2, 0.2] and seq_adjust([0.01, 0.04]) == [0.01, 0.04]
    T = pd.DataFrame({'ns': [0, 0], 'trade_date': pd.to_datetime(['2012-01-03'] * 2), 'adr': [40.0, 40.0], 's': [1, -1]})
    Bh = pd.DataFrame({'ns': np.arange(1, 6) * NS, 'open': [100.0, 101, 105, 112, 112], 'high': [101.0, 105, 112, 113, 113], 'low': [99.5, 100, 104, 111, 111], 'close': [101.0, 105, 112, 112, 112], 'contract': 'X'})
    Zh = rides(Bh, T, 0); assert list(Zh.ride) == [1.0, -1.0] and list(Zh.gross) == [10.0, -10.0], Zh[['ride', 'gross']]
    assert abs(trio(Zh.iloc[:1], 600.0)[2] - 2 * (10.0 / 40.0 * 600.0 - Q.COST)) < 1e-9
    print('S5 bookkeeping ok (a long that reaches +0.25 ADR20 scores +1 and +10 points, the short on the same bars -1 and -10; today\'s dollars = points / ADR20 x today\'s ADR20 x $2 less costs; fixed-sequence p)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'calib', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'calib': calib, 'run': lambda: run(a.user_go)}[a.stage]()


if __name__ == '__main__':
    main()
